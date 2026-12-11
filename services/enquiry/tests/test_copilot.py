import httpx
from app.copilot import score_lead

from tests.conftest import enquire

# ---- scoring (pure) ---------------------------------------------------------------------------------


def test_short_vague_message_is_cold():
    lead = score_lead("Is it available?", has_phone=False, prefers_phone=False, has_appointment=False)
    assert lead.level == "cold" and lead.score < 40 and "Very short message" in lead.reasons


def test_visit_timeline_budget_and_phone_make_a_hot_lead():
    msg = "I want to visit this weekend. My budget is 80 lakh and I have a home loan pre-approved. Is parking included?"
    lead = score_lead(msg, has_phone=True, prefers_phone=True, has_appointment=False)
    assert lead.level == "hot" and lead.score >= 65
    assert {"Asked to visit the property", "Has a move-in timeline", "Mentions budget or financing"} <= set(
        lead.reasons
    )


def test_score_is_clamped_and_deterministic():
    msg = "visit asap budget 50 lakh? price? " * 10
    a = score_lead(msg, has_phone=True, prefers_phone=True, has_appointment=True)
    b = score_lead(msg, has_phone=True, prefers_phone=True, has_appointment=True)
    assert a == b and 0 <= a.score <= 100


def test_a_scheduled_visit_raises_the_score():
    base = score_lead(
        "Tell me more about this flat please.", has_phone=False, prefers_phone=False, has_appointment=False
    )
    more = score_lead(
        "Tell me more about this flat please.", has_phone=False, prefers_phone=False, has_appointment=True
    )
    assert more.score == base.score + 20


# ---- endpoint ----------------------------------------------------------------------------------------


async def test_agent_gets_score_summary_and_reply(client, fake_properties, consumer, agent):
    created = (await enquire(client, consumer, message="I would like to visit this weekend. Budget is 60 lakh.")).json()
    r = await client.post(f"/api/v1/enquiries/{created['id']}/copilot", headers=agent)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lead"]["level"] in ("hot", "warm") and "Asked to visit the property" in body["lead"]["reasons"]
    assert body["summary"] == "A short summary." and body["source"] == "template"
    sent = fake_properties.assist_requests[-1]
    assert sent.headers["authorization"] == agent["authorization"]  # the caller's identity is forwarded
    assert b"visit this weekend" in sent.content and b'"lead_level"' in sent.content


async def test_copilot_still_returns_the_score_when_the_ai_host_is_down(client, fake_properties, consumer, agent):
    created = (await enquire(client, consumer)).json()
    fake_properties.assist_response = httpx.ConnectError("down")
    body = (await client.post(f"/api/v1/enquiries/{created['id']}/copilot", headers=agent)).json()
    assert body["source"] == "unavailable" and body["summary"] is None and body["lead"]["score"] >= 0
    fake_properties.assist_response = httpx.Response(500)
    assert (await client.post(f"/api/v1/enquiries/{created['id']}/copilot", headers=agent)).json()[
        "source"
    ] == "unavailable"


async def test_copilot_access_control(client, consumer, consumer2, agent, other_agent, admin):
    created = (await enquire(client, consumer)).json()
    url = f"/api/v1/enquiries/{created['id']}/copilot"
    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=consumer)).status_code == 403  # even the enquiry's own consumer
    assert (await client.post(url, headers=other_agent)).status_code == 404  # someone else's enquiry
    assert (await client.post(url, headers=admin)).status_code == 200
