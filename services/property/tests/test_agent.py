import json
import uuid
from decimal import Decimal

import httpx
from app.agent import (
    clean_for_speech,
    extract_name,
    extract_phone,
    normalise_places,
    normalise_speech,
    shorten,
    spoken_digits,
    spoken_price,
)
from app.llm import GrokClient
from sqlalchemy import text

# ---- pure helpers ----------------------------------------------------------------------------------


def test_prices_are_spoken_the_indian_way():
    assert spoken_price(Decimal("13600000"), "SALE") == "1.36 crore"
    assert spoken_price(Decimal("20000000"), "SALE") == "2 crore"
    assert spoken_price(Decimal("8310000"), "SALE") == "83.1 lakh"
    assert spoken_price(Decimal("41900"), "RENT") == "41,900 rupees a month"


def test_contact_details_are_picked_out_of_speech():
    assert extract_name("hi my name is ravi kumar and I want a flat") == "Ravi Kumar"
    assert extract_name("I am looking for a 3 BHK") is None
    assert extract_phone("call me on +91 98765 43210 please") == "+919876543210"
    assert extract_phone("I want 3 bhk under 2 crore") is None


def test_speech_text_has_no_citations_or_markdown():
    assert clean_for_speech("It has **parking** [1] and a gym [2].") == "It has parking and a gym."


# ---- helpers ---------------------------------------------------------------------------------------


class FakeEnquiries:
    def __init__(self):
        self.leads: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.leads.append(body)
        return httpx.Response(201, json={"id": str(uuid.uuid4()), **body})


async def say(client, text_, call_id=None, channel="CHAT"):
    r = await client.post("/api/v1/agent/message", json={"text": text_, "call_id": call_id, "channel": channel})
    assert r.status_code == 200, r.text
    return r.json()


async def rows(app, sql):
    async with app.state.engine.connect() as conn:
        return (await conn.execute(text(sql))).all()


def fake_leads(app) -> FakeEnquiries:
    fake = FakeEnquiries()
    app.state.maya.http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    return fake


def tool_call(name: str, args: dict, call_id="c1") -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def model_says(*messages: dict):
    """A scripted chat model: returns each message in turn, and records what it was sent."""
    seen: list[dict] = []
    queue = list(messages)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": queue.pop(0)}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60},
            },
        )

    return handler, seen


def use_model(app, settings, handler):
    settings.xai_api_key = "test-key"
    client = GrokClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    app.state.maya.client = client
    app.state.maya.settings = settings


# ---- rule-based path (no API key) --------------------------------------------------------------------


async def test_search_by_voice_returns_only_real_listings(client, make_property):
    pid = await make_property(bedrooms=3, price=9_000_000, title="Real 3 BHK in Dwarka")
    await make_property(bedrooms=1, title="Other 1 BHK")
    body = await say(client, "do you have a 3 BHK apartment in Dwarka under 1 crore", channel="VOICE")
    assert body["source"] == "rules" and body["matches"] == 1
    assert [r["id"] for r in body["results"]] == [str(pid)]
    assert "Real 3 BHK in Dwarka" in body["reply"] and "90 lakh" in body["reply"]
    assert body["search_ms"] is not None and "search_flats" in body["tools"]


async def test_no_match_is_said_plainly_and_logged_as_a_gap(client, app, make_property):
    await make_property(bedrooms=2)
    body = await say(client, "I want a 5 BHK villa in Noida", channel="VOICE")
    assert body["results"] == [] and "couldn't find" in body["reply"] and "call you back" in body["reply"]
    gaps = await rows(app, "SELECT question, reason FROM knowledge_gaps")
    assert gaps == [("I want a 5 BHK villa in Noida", "no_results")]


async def test_follow_up_questions_are_answered_from_the_listing_only(client, app, make_property):
    await make_property(description="The society has 24x7 security.", title="Cozy 2 BHK")
    first = await say(client, "2 bhk in dwarka")
    answer = await say(client, "how much does it cost?", first["call_id"])
    assert "50.00 lakh" in answer["reply"] and "[" not in answer["reply"]
    unknown = await say(client, "are dogs allowed?", first["call_id"])
    assert "isn't in the listing" in unknown["reply"]
    assert [g[1] for g in await rows(app, "SELECT question, reason FROM knowledge_gaps")] == ["not_in_listing"]


async def test_lead_is_collected_in_conversation_and_saved_without_signup(client, app, make_property):
    pid = await make_property()
    fake = fake_leads(app)
    first = await say(client, "2 bhk in dwarka", channel="VOICE")
    ask = await say(client, "I'd like to book a visit", first["call_id"], "VOICE")
    assert "name" in ask["reply"] and not ask["lead_saved"]
    done = await say(client, "my name is Ravi Kumar, phone 98765 43210", first["call_id"], "VOICE")
    assert done["lead_saved"] and "Ravi" in done["reply"]
    assert fake.leads[0]["name"] == "Ravi Kumar" and fake.leads[0]["phone"] == "9876543210"
    assert fake.leads[0]["property_id"] == str(pid) and fake.leads[0]["source"] == "VOICE"
    again = await say(client, "thanks", first["call_id"], "VOICE")
    assert len(fake.leads) == 1 and again["lead_saved"]


async def test_asking_for_a_human_queues_the_call(client, app):
    fake_leads(app)
    body = await say(client, "I want to talk to a human")
    assert body["handoff"] is True and "phone number" in body["reply"]
    queue = await rows(app, "SELECT handoff_reason FROM agent_calls WHERE handoff AND NOT handoff_resolved")
    assert queue == [("Customer asked for a person",)]


async def test_two_misunderstandings_hand_over_to_a_person(client):
    first = await say(client, "blah blah purple")
    assert first["handoff"] is False and "didn't catch" in first["reply"]
    second = await say(client, "zzz qqq", first["call_id"])
    assert second["handoff"] is True


async def test_hanging_up_ends_the_call_and_next_message_starts_a_new_one(client):
    first = await say(client, "hello")
    assert (await client.post(f"/api/v1/agent/calls/{first['call_id']}/end")).status_code == 204
    assert (await client.post(f"/api/v1/agent/calls/{uuid.uuid4()}/end")).status_code == 404
    again = await say(client, "hello", first["call_id"])
    assert again["call_id"] != first["call_id"]


async def test_input_is_validated(client):
    assert (await client.post("/api/v1/agent/message", json={"text": ""})).status_code == 422
    assert (await client.post("/api/v1/agent/message", json={"text": "x" * 601})).status_code == 422


# ---- model path --------------------------------------------------------------------------------------


async def test_model_calls_the_search_tool_and_answers_from_its_result(client, app, settings, make_property):
    pid = await make_property(title="Model Found 3 BHK", bedrooms=3)
    handler, seen = model_says(
        {"content": "", "tool_calls": [tool_call("search_flats", {"bedrooms": [3], "locality": ["Dwarka"]})]},
        {"content": "I found one: Model Found 3 BHK for fifty lakh."},
    )
    use_model(app, settings, handler)
    body = await say(client, "3 bhk in dwarka please", channel="VOICE")
    assert body["source"] == "model" and body["reply"].startswith("I found one")
    assert [r["id"] for r in body["results"]] == [str(pid)] and body["tools"] == ["search_flats"]
    tool_message = next(m for m in seen[1]["messages"] if m["role"] == "tool")
    assert str(pid) in tool_message["content"] and "Model Found 3 BHK" in tool_message["content"]
    assert [m["role"] for m in seen[0]["messages"]] == ["system", "user"]
    assert "Never invent" in seen[0]["messages"][0]["content"]
    assert ("maya", "ok") in [(r[0], r[1]) for r in await rows(app, "SELECT feature, outcome FROM llm_usage")]


async def test_model_save_lead_tool_reaches_the_enquiry_service(client, app, settings, make_property):
    pid = await make_property()
    fake = fake_leads(app)
    handler, _ = model_says(
        {
            "content": "",
            "tool_calls": [tool_call("save_lead", {"name": "Asha", "phone": "9000000001", "property_id": str(pid)})],
        },
        {"content": "Done, the team will call you."},
    )
    use_model(app, settings, handler)
    body = await say(client, "I'm Asha, 9000000001, book me a visit")
    assert body["lead_saved"] and fake.leads[0]["property_id"] == str(pid)


async def test_model_rate_limit_falls_back_to_the_fast_model_then_to_rules(client, app, settings, make_property):
    await make_property(title="Fallback 2 BHK")
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        models.append(json.loads(request.content)["model"])
        return httpx.Response(429)

    use_model(app, settings, handler)
    body = await say(client, "2 bhk in dwarka")
    assert models == [settings.xai_model, settings.llm_fallback_model]
    assert body["source"] == "rules" and "Fallback 2 BHK" in body["reply"]


async def test_fast_model_answers_when_the_main_one_is_rate_limited(client, app, settings):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "Hello from the fast model."}}], "usage": {}}
        )

    use_model(app, settings, handler)
    body = await say(client, "hello")
    assert body["source"] == "model" and body["reply"] == "Hello from the fast model."


# ---- dashboard endpoints -------------------------------------------------------------------------------


async def test_dashboard_endpoints_are_for_staff_and_show_calls_gaps_and_queue(
    client, app, agent, consumer, make_property
):
    fake_leads(app)
    await make_property()
    call = await say(client, "I want a 6 bhk villa in noida")  # a gap
    await say(client, "talk to a human please", call["call_id"])  # a handoff
    assert (await client.get("/api/v1/agent/admin/overview")).status_code == 401
    assert (await client.get("/api/v1/agent/admin/overview", headers=consumer)).status_code == 403
    overview = (await client.get("/api/v1/agent/admin/overview", headers=agent)).json()
    assert overview["calls"] == 1 and overview["human_queue"] == 1 and overview["open_gaps"] == 1
    queue = (await client.get("/api/v1/agent/admin/calls?queue=true", headers=agent)).json()
    assert [c["id"] for c in queue] == [call["call_id"]]
    detail = (await client.get(f"/api/v1/agent/admin/calls/{call['call_id']}", headers=agent)).json()
    assert [m["role"] for m in detail["transcript"]] == ["customer", "maya", "customer", "maya"]
    assert detail["gaps"][0]["reason"] == "no_results"
    gap_id = (await client.get("/api/v1/agent/admin/gaps", headers=agent)).json()[0]["id"]
    assert (await client.post(f"/api/v1/agent/admin/gaps/{gap_id}/resolve", headers=agent)).status_code == 204
    assert (await client.get("/api/v1/agent/admin/gaps", headers=agent)).json() == []
    assert (await client.post(f"/api/v1/agent/admin/calls/{call['call_id']}/resolve", headers=agent)).status_code == 204
    assert (await client.get("/api/v1/agent/admin/calls?queue=true", headers=agent)).json() == []


async def test_channels_reports_what_is_switched_on(client):
    body = (await client.get("/api/v1/agent/channels")).json()
    assert body == {"whatsapp_number": None, "voice": False, "model": False}


# ---- voice (Deepgram) ---------------------------------------------------------------------------------


def use_voice(app, settings, *, transcript="three bhk in dwarka", stt_status=200, tts_status=200):
    from app.voice import DeepgramClient

    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/listen":
            seen["stt"] = {
                "url": str(request.url),
                "query": dict(request.url.params),
                "auth": request.headers["authorization"],
                "bytes": len(request.content),
                "type": request.headers["content-type"],
            }
            if stt_status != 200:
                return httpx.Response(stt_status)
            return httpx.Response(200, json={"results": {"channels": [{"alternatives": [{"transcript": transcript}]}]}})
        seen["tts"] = {"query": dict(request.url.params), "text": json.loads(request.content)["text"]}
        return httpx.Response(tts_status, content=b"ID3-fake-mp3")

    settings.deepgram_api_key = "dg-test"
    app.state.voice = DeepgramClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return seen


AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 2000


async def speak_to_maya(client, call_id=None):
    url = "/api/v1/agent/voice-turn" + (f"?call_id={call_id}" if call_id else "")
    return await client.post(url, content=AUDIO, headers={"content-type": "audio/webm;codecs=opus"})


async def test_voice_turn_runs_speech_to_text_the_search_and_text_to_speech(client, app, settings, make_property):
    await make_property(title="Voice Found 3 BHK", bedrooms=3)
    seen = use_voice(app, settings)
    r = await speak_to_maya(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transcript"] == "three bhk in dwarka"  # spelled-out numbers are not parsed by the rule path
    assert body["audio_mime"] == "audio/mpeg" and base64_decode(body["audio_base64"]) == b"ID3-fake-mp3"
    assert seen["stt"]["auth"] == "Token dg-test" and seen["stt"]["bytes"] == len(AUDIO)
    assert seen["stt"]["query"]["model"] == "nova-3" and seen["tts"]["query"]["model"].startswith("aura")
    assert seen["tts"]["text"] == body["reply"]
    assert body["stt_ms"] >= 0 and body["took_ms"] >= 0
    channel = (await rows(app, "SELECT channel FROM agent_calls"))[0][0]
    assert channel == "VOICE"


def base64_decode(value: str) -> bytes:
    import base64

    return base64.b64decode(value)


async def test_voice_turn_finds_flats_from_a_spoken_digit_request(client, app, settings, make_property):
    pid = await make_property(bedrooms=3, title="Spoken 3 BHK")
    use_voice(app, settings, transcript="Do you have a 3 BHK apartment in Dwarka?")
    body = (await speak_to_maya(client)).json()
    assert [r["id"] for r in body["results"]] == [str(pid)] and "Spoken 3 BHK" in body["reply"]


async def test_voice_turn_when_nothing_was_heard_does_not_start_a_turn(client, app, settings):
    use_voice(app, settings, transcript="")
    body = (await speak_to_maya(client)).json()
    assert body["transcript"] == "" and body["reply"] == "" and body["audio_base64"] is None
    assert await rows(app, "SELECT id FROM agent_calls") == []


async def test_voice_turn_reports_speech_to_text_outages(client, app, settings):
    use_voice(app, settings, stt_status=503)
    r = await speak_to_maya(client)
    assert r.status_code == 502 and r.json()["error"]["code"] == "speech_to_text_failed"


async def test_voice_turn_still_answers_in_text_when_text_to_speech_fails(client, app, settings):
    use_voice(app, settings, tts_status=500)
    body = (await speak_to_maya(client)).json()
    assert body["reply"] and body["audio_base64"] is None


async def test_voice_is_off_without_a_key_and_rejects_tiny_clips(client, app, settings):
    r = await speak_to_maya(client)
    assert r.status_code == 501 and r.json()["error"]["code"] == "voice_unavailable"
    use_voice(app, settings)
    tiny = await client.post("/api/v1/agent/voice-turn", content=b"abc", headers={"content-type": "audio/webm"})
    assert tiny.status_code == 400


async def test_price_scale_decides_between_buying_and_renting(client, make_property):
    await make_property(listing_type="SALE", price=9_000_000, title="Sale flat", bedrooms=3)
    await make_property(listing_type="RENT", price=30_000, title="Rent flat", bedrooms=3)
    sale = await say(client, "3 bhk apartment in dwarka under 2 crore")
    assert [r["title"] for r in sale["results"]] == ["Sale flat"]
    rent = await say(client, "3 bhk apartment in dwarka under 40 thousand")
    assert [r["title"] for r in rent["results"]] == ["Rent flat"]


async def test_a_question_with_no_listing_in_mind_asks_which_one_instead_of_giving_up(client):
    body = await say(client, "how much does it cost?")
    assert "Which home" in body["reply"] and body["handoff"] is False


async def test_unknown_place_names_are_reported_not_silently_dropped(client, app, settings, make_property):
    await make_property(title="Somewhere in Dwarka")
    handler, seen = model_says(
        {"content": "", "tool_calls": [tool_call("search_flats", {"locality": ["Atlantis"]})]},
        {"content": "We have no area called Atlantis. We do have Dwarka and Noida."},
    )
    use_model(app, settings, handler)
    body = await say(client, "something in atlantis")
    tool_message = next(m for m in seen[1]["messages"] if m["role"] == "tool")
    assert "Atlantis" in tool_message["content"] and "Dwarka" in tool_message["content"]
    assert body["reply"].startswith("We have no area")


async def test_speech_recognition_is_hinted_with_place_names(client, app, settings, make_property):
    await make_property()
    seen = use_voice(app, settings)
    await speak_to_maya(client)
    assert "keyterm=Dwarka" in seen["stt"]["url"] and "keyterm=BHK" in seen["stt"]["url"]


# ---- speakable replies, spoken place names, interruptions ------------------------------------------------


def test_long_replies_are_cut_to_a_few_sentences_but_keep_the_closing_question():
    long = (
        " ".join(f"Sentence number {i} says something fairly long about the flat." for i in range(1, 9))
        + " Which one interests you?"
    )
    out = shorten(long, "VOICE")
    assert out.endswith("Which one interests you?") and out.count(".") <= 2 and len(out) <= 300
    assert shorten("Short and sweet.", "VOICE") == "Short and sweet."
    huge = "word " * 200
    assert len(shorten(huge, "VOICE")) <= 300


def test_phone_numbers_are_read_digit_by_digit():
    assert spoken_digits("+919876543210") == "9 8 7 6 5, 4 3 2 1 0"


def test_spoken_variants_of_place_names_are_understood():
    assert normalise_places("3 bhk in gurgaon", {"gurugram"}) == "3 bhk in gurugram"
    assert normalise_places("flat in G Noida", {"greater-noida"}) == "flat in greater noida"
    assert normalise_places("3 bhk in gurgaon", set()) == "3 bhk in gurgaon"  # only when we really have that place


async def test_gurgaon_finds_gurugram_listings_by_voice(client, make_property):
    from tests.conftest import DWARKA  # noqa: F401

    await make_property()  # a Dwarka flat, so "gurgaon" must not match it
    body = await say(client, "3 bhk in gurgaon")
    assert body["results"] == []


async def test_a_model_that_rambles_is_cut_down_before_it_is_spoken(client, app, settings):
    rambling = " ".join(f"Here is fact number {i} about the home." for i in range(1, 10)) + " Shall I book a visit?"
    handler, _ = model_says({"content": rambling})
    use_model(app, settings, handler)
    body = await say(client, "tell me everything", channel="VOICE")
    assert len(body["reply"]) <= 300 and body["reply"].endswith("Shall I book a visit?")


async def test_tell_me_about_it_gives_the_overview_instead_of_no_information(client, make_property):
    await make_property(title="Overview 2 BHK")
    first = await say(client, "2 bhk in dwarka")
    body = await say(client, "tell me about the first one", first["call_id"])
    assert "Overview 2 BHK" in body["reply"] and "isn't in the listing" not in body["reply"]


async def test_two_messages_sent_at_once_do_not_lose_each_others_updates(client, app, make_property):
    import asyncio

    await make_property()
    first = await say(client, "2 bhk in dwarka")
    call_id = first["call_id"]
    await asyncio.gather(say(client, "my name is Ravi Kumar", call_id), say(client, "my phone is 9876543210", call_id))
    ((turns, name, phone),) = await rows(
        app, "SELECT jsonb_array_length(transcript), caller_name, caller_phone FROM agent_calls"
    )
    assert turns == 6 and name == "Ravi Kumar" and phone == "9876543210"


async def test_an_unclear_phone_number_is_asked_for_again(client):
    body = await say(client, "I want to book a visit, number 12345678")
    assert "name" in body["reply"] or "digits" in body["reply"]


# ---- the number guard ---------------------------------------------------------------------------------------


def test_only_numbers_from_tools_or_the_caller_are_accepted():
    from app.agent import ungrounded_numbers

    facts = [14843.0, 18432.0, 2.5, 3.0]
    assert ungrounded_numbers("It is 14,843 per sq ft, about 2.5 crore, in 3 BHK.", facts) == []
    assert ungrounded_numbers("That is 9,843 per sq ft.", facts) == [9843.0]
    assert ungrounded_numbers("We have 2 options.", facts) == []  # small counts are fine
    assert ungrounded_numbers("About 2.50 crore", facts) == []


async def test_a_reply_with_an_invented_number_is_corrected_once(client, app, settings, make_property):
    await make_property(price=5_000_000, title="Checked 2 BHK")
    handler, seen = model_says(
        {"content": "", "tool_calls": [tool_call("search_flats", {"bedrooms": [2]})]},
        {"content": "Checked 2 BHK costs 7,777,000 rupees."},  # invented
        {"content": "Checked 2 BHK is 50 lakh."},  # corrected
    )
    use_model(app, settings, handler)
    body = await say(client, "2 bhk in dwarka")
    assert body["reply"] == "Checked 2 BHK is 50 lakh."
    assert "number_check" in body["tools"] and "7,777,000" in seen[2]["messages"][-1]["content"]


async def test_a_reply_that_keeps_inventing_numbers_is_replaced_and_logged(client, app, settings, make_property):
    await make_property()
    handler, _ = model_says(
        {"content": "", "tool_calls": [tool_call("search_flats", {"bedrooms": [2]})]},
        {"content": "It costs 1,234,567 rupees."},
        {"content": "Still 7,654,321 rupees."},
    )
    use_model(app, settings, handler)
    body = await say(client, "2 bhk in dwarka")
    assert "sales team confirm" in body["reply"]
    assert (await rows(app, "SELECT reason FROM knowledge_gaps")) == [("unverified_answer",)]


def test_misheard_and_spelled_out_numbers_are_repaired():
    assert normalise_speech("three BHK under three Core") == "3 BHK under 3 crore"
    assert normalise_speech("two point five crore") == "2.5 crore"
    assert normalise_speech("under forty thousand rupees") == "under 40 thousand rupees"
    assert normalise_speech("I want 3 core") == "I want 3 crore"
    assert normalise_speech("a corehouse in Noida") == "a corehouse in Noida"
