import json
import uuid
from datetime import UTC, datetime

import httpx
from app.assistant import NO_INFO, AssistantService, Chunk, build_chunks, retrieve, tokenize, verdict_for
from app.llm import GrokClient
from app.schemas import PropertyDetail
from sqlalchemy import text

from tests.conftest import DWARKA, NOIDA

# ---- pure functions --------------------------------------------------------------------------------


def test_verdict_thresholds():
    assert verdict_for(-30) == "below_market"
    assert verdict_for(-10) == "below_market"
    assert verdict_for(-9.9) == "fair"
    assert verdict_for(9.9) == "fair"
    assert verdict_for(10) == "above_market"
    assert verdict_for(25) == "above_market"
    assert verdict_for(25.1) == "well_above_market"


def test_tokenizer_maps_everyday_words():
    assert "price" in tokenize("How much does it cost?")
    assert "swimming" in tokenize("is there a pool")
    assert "bedroom" in tokenize("how many BHK")
    assert tokenize("what is the") == []


CHUNKS = [
    Chunk("Overview", "A 2 BHK apartment in Dwarka. Area 900 sq ft.", "bedroom area"),
    Chunk("Pricing", "Asking price is ₹50.00 lakh.", "price cost"),
    Chunk("Amenities", "Amenities listed: Swimming Pool, Gym.", "amenity"),
]


def test_retrieval_finds_the_right_chunk_and_refuses_unknowns():
    assert retrieve("how much does it cost", CHUNKS)[0][0].label == "Pricing"
    assert retrieve("is there a pool", CHUNKS)[0][0].label == "Amenities"
    assert retrieve("how many bedrooms", CHUNKS)[0][0].label == "Overview"
    assert retrieve("does the building allow dogs", CHUNKS) == []
    assert retrieve("???", CHUNKS) == []


def test_chunks_cover_the_listing_facts():
    detail = PropertyDetail.model_validate(
        {
            "id": str(uuid.uuid4()),
            "title": "Sunny 2 BHK",
            "property_type": "APARTMENT",
            "listing_type": "SALE",
            "price": "5000000",
            "area_sqft": 900,
            "bedrooms": 2,
            "bathrooms": 2,
            "furnishing_status": "FURNISHED",
            "locality": {
                "id": str(DWARKA),
                "name": "Dwarka",
                "slug": "dwarka",
                "city": "Delhi NCR",
                "state": "India",
                "latitude": 28.59,
                "longitude": 77.04,
            },
            "address": "1 Road",
            "latitude": 28.59,
            "longitude": 77.04,
            "status": "ACTIVE",
            "is_demo": True,
            "favorite_count": 3,
            "created_at": datetime.now(UTC),
            "images": [],
            "description": "Nice flat. Bright rooms.",
            "agent_id": str(uuid.uuid4()),
            "agent_name": "Asha",
            "view_count": 10,
            "updated_at": datetime.now(UTC),
            "amenities": [],
            "price_history": [],
        }
    )
    labels = {c.label for c in build_chunks(detail)}
    assert {"Overview", "Pricing", "Description", "Amenities", "Location", "Listing info"} <= labels


# ---- endpoints -----------------------------------------------------------------------------------


async def usage(app):
    async with app.state.engine.connect() as conn:
        return (await conn.execute(text("SELECT feature, outcome FROM llm_usage ORDER BY created_at"))).all()


def use_model(app, settings, handler) -> None:
    settings.xai_api_key = "test-key"
    client = GrokClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    app.state.assistant = AssistantService(settings, client, app.state.sessionmaker)


def chat(content: str, tokens: int = 100) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": tokens, "completion_tokens": 20, "total_tokens": tokens + 20},
        },
    )


async def test_ask_without_a_model_answers_from_the_listing_with_citations(client, make_property):
    pid = await make_property(description="Close to the metro. The society has 24x7 security.")
    r = await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "How much does it cost?"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "extractive" and body["grounded"] is True
    assert "50.00 lakh" in body["answer"] and body["citations"][0]["label"] == "Pricing"


async def test_ask_refuses_when_the_listing_does_not_say(client, make_property):
    pid = await make_property()
    body = (await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "Are dogs allowed?"})).json()
    assert body["answer"] == NO_INFO and body["citations"] == []


async def test_ask_uses_the_model_and_keeps_only_cited_sources(client, app, settings, make_property):
    pid = await make_property()
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["prompt"] = json.loads(request.content)["messages"][1]["content"]
        return chat("It costs ₹50 lakh [1].")

    use_model(app, settings, handler)
    body = (await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "What is the price?"})).json()
    assert body["source"] == "model" and body["answer"] == "It costs ₹50 lakh [1]."
    assert [c["n"] for c in body["citations"]] == [1]
    assert "Sources:" in seen["prompt"] and "50.00 lakh" in seen["prompt"]
    assert (await usage(app))[0] == ("ask_property", "ok")


async def test_ask_rejects_an_ungrounded_model_answer(client, app, settings, make_property):
    pid = await make_property()
    use_model(app, settings, lambda request: chat("It is a lovely place with a rooftop pool."))  # cites nothing
    body = (await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "What is the price?"})).json()
    assert body["source"] == "extractive" and "rooftop" not in body["answer"]
    assert (await usage(app))[0] == ("ask_property", "fallback")


async def test_ask_survives_a_model_outage(client, app, settings, make_property):
    pid = await make_property()
    use_model(app, settings, lambda request: httpx.Response(503))
    r = await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "What is the price?"})
    assert r.status_code == 200 and r.json()["source"] == "extractive"


async def test_ask_is_limited_to_public_listings_and_validates_input(client, make_property):
    draft = await make_property(status="DRAFT")
    assert (await client.post(f"/api/v1/properties/{draft}/ask", json={"question": "price?"})).status_code == 404
    pid = await make_property()
    assert (await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "x"})).status_code == 422
    missing = uuid.uuid4()
    assert (await client.post(f"/api/v1/properties/{missing}/ask", json={"question": "price?"})).status_code == 404


async def test_price_check_needs_enough_comparables(client, make_property):
    pid = await make_property()
    body = (await client.get(f"/api/v1/properties/{pid}/price-check")).json()
    assert body["verdict"] == "insufficient_data" and body["comparables"] == []


async def test_price_check_verdicts_come_from_the_numbers(client, make_property):
    for _ in range(5):  # five comparables at about ₹5,000 per sq ft in Dwarka
        await make_property(price=4_500_000, area_sqft=900)
    cheap = await make_property(price=3_600_000, area_sqft=900)  # ₹4,000/sqft: -20%
    fair = await make_property(price=4_550_000, area_sqft=900)
    dear = await make_property(price=6_300_000, area_sqft=900)  # ₹7,000/sqft: +40%
    for pid, verdict in ((cheap, "below_market"), (fair, "fair"), (dear, "well_above_market")):
        body = (await client.get(f"/api/v1/properties/{pid}/price-check")).json()
        assert body["verdict"] == verdict, body
        assert body["scope"] == "locality" and body["comparables_count"] >= 5
        assert body["explanation_source"] == "template" and "per sq ft" in body["explanation"]
        assert float(body["typical_price_low"]) <= float(body["typical_price_high"])
        assert all(c["id"] != str(pid) for c in body["comparables"])


async def test_price_check_widens_to_nearby_listings_but_not_other_listing_types(client, make_property):
    for _ in range(4):  # another locality, within 5 km of the subject
        await make_property(locality_id=NOIDA, latitude=28.5925, longitude=77.0465, price=4_500_000)
    for _ in range(4):  # rentals never count as sale comparables
        await make_property(listing_type="RENT", price=40_000)
    pid = await make_property(locality_id=DWARKA, latitude=28.5921, longitude=77.046, price=4_500_000)
    body = (await client.get(f"/api/v1/properties/{pid}/price-check")).json()
    assert body["scope"] == "within_5km" and body["comparables_count"] == 4 and body["verdict"] == "fair"


async def test_price_check_falls_back_to_a_wider_radius(client, make_property):
    far = dict(locality_id=NOIDA, latitude=28.67, longitude=77.046)  # about 8.5 km north of the subject
    for _ in range(4):
        await make_property(price=4_500_000, **far)
    pid = await make_property(locality_id=DWARKA, latitude=28.5921, longitude=77.046, price=4_500_000)
    body = (await client.get(f"/api/v1/properties/{pid}/price-check")).json()
    assert body["scope"] == "within_15km" and body["comparables_count"] == 4


async def test_price_check_model_only_narrates(client, app, settings, make_property):
    for _ in range(4):
        await make_property(price=4_500_000)
    pid = await make_property(price=6_300_000)
    use_model(app, settings, lambda request: chat("It is priced well above similar homes nearby."))
    body = (await client.get(f"/api/v1/properties/{pid}/price-check")).json()
    assert body["verdict"] == "well_above_market" and body["explanation_source"] == "model"
    assert body["explanation"].startswith("It is priced well above")


async def test_ask_can_answer_from_the_market_comparison(client, make_property):
    for _ in range(4):
        await make_property(price=4_500_000)
    pid = await make_property(price=6_300_000)
    for question in ("Is it overpriced?", "Is the price fair?"):
        body = (await client.post(f"/api/v1/properties/{pid}/ask", json={"question": question})).json()
        assert body["citations"][0]["label"] == "Market comparison", question


async def test_ai_calls_do_not_count_as_page_views(client, app, make_property):
    pid = await make_property()
    await client.post(f"/api/v1/properties/{pid}/ask", json={"question": "price?"})
    await client.get(f"/api/v1/properties/{pid}/price-check")
    async with app.state.engine.connect() as conn:
        assert (await conn.execute(text("SELECT view_count FROM properties"))).scalar_one() == 0


async def test_enquiry_assist_requires_an_agent_and_returns_a_reply(
    client, app, settings, make_property, agent, consumer
):
    pid = await make_property()
    body = {
        "property_id": str(pid),
        "buyer_name": "Rahul Verma",
        "message": "Is it available? I would like to visit this weekend.",
        "lead_level": "hot",
        "signals": ["Asked to visit"],
    }
    url = "/api/v1/properties/ai/enquiry-assist"
    assert (await client.post(url, json=body)).status_code == 401
    assert (await client.post(url, json=body, headers=consumer)).status_code == 403
    r = await client.post(url, json=body, headers=agent)
    assert r.status_code == 200
    out = r.json()
    assert out["source"] == "template" and "Rahul" in out["suggested_reply"] and "Demo Agent" in out["suggested_reply"]

    reply = json.dumps(
        {"summary": "Rahul wants a weekend visit.", "suggested_reply": "Hi Rahul, Saturday works. Demo Agent"}
    )
    use_model(app, settings, lambda request: chat(reply))
    out = (await client.post(url, json=body, headers=agent)).json()
    assert out["source"] == "model" and out["summary"] == "Rahul wants a weekend visit."
    use_model(app, settings, lambda request: chat("not json"))
    assert (await client.post(url, json=body, headers=agent)).json()["source"] == "template"
