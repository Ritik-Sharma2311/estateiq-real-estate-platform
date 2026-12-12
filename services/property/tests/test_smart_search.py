import json

import httpx
from app.llm import GrokClient, SmartSearchService, parse_with_rules
from sqlalchemy import text

LOCALITIES = [("Dwarka", "dwarka"), ("Greater Noida", "greater-noida"), ("Noida", "noida")]


def test_rules_parser_extracts_budget_bhk_and_locality():
    f = parse_with_rules("2bhk flat for rent in Greater Noida under 25k furnished", LOCALITIES)
    assert f.listing_type == "RENT" and f.bedrooms == [2] and f.property_type == ["APARTMENT"]
    assert f.locality == ["greater-noida"] and str(f.max_price) == "25000" and f.furnishing_status == "FURNISHED"


def test_rules_parser_handles_crore_and_ranges():
    f = parse_with_rules("buy 3 BHK villa in Dwarka between 1.5 cr and 2.5 crore", LOCALITIES)
    assert f.listing_type == "SALE" and f.bedrooms == [3] and f.property_type == ["VILLA"]
    assert str(f.min_price) == "15000000.0" and str(f.max_price) == "25000000.0"
    assert parse_with_rules("above 80 lakh in noida", LOCALITIES).min_price == 8_000_000


async def usage_rows(app):
    async with app.state.engine.connect() as conn:
        return (
            await conn.execute(
                text("SELECT outcome, total_tokens, prompt_tokens, error FROM llm_usage ORDER BY created_at")
            )
        ).all()


async def test_endpoint_falls_back_to_rules_without_api_key(client, app, admin):
    response = await client.post(
        "/api/v1/properties/smart-search", json={"query": "2 bhk apartment in Dwarka under 80 lakh"}
    )
    assert response.status_code == 200
    body = response.json()
    assert (
        body["source"] == "rules" and body["filters"]["bedrooms"] == [2] and body["filters"]["locality"] == ["dwarka"]
    )
    assert (await usage_rows(app))[0][0] == "fallback"
    stats = (await client.get("/api/v1/properties/admin/smart-search-usage", headers=admin)).json()
    assert stats["configured"] is False and stats["total_requests"] == 1 and stats["fallback_requests"] == 1


def grok_with(app, settings, handler) -> None:
    settings.xai_api_key = "test-key"
    client = GrokClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    app.state.smart_search = SmartSearchService(settings, client, app.state.sessionmaker)


async def test_model_response_is_validated_and_usage_recorded(client, app, settings):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        content = json.dumps(
            {
                "listing_type": "SALE",
                "bedrooms": [3],
                "max_price": 9000000,
                "locality": ["dwarka", "atlantis"],
                "summary": "3 BHK homes in Dwarka",
            }
        )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 210, "completion_tokens": 40, "total_tokens": 250},
            },
        )

    grok_with(app, settings, handler)
    response = await client.post("/api/v1/properties/smart-search", json={"query": "family home in dwarka"})
    body = response.json()
    assert body["source"] == "model" and body["filters"]["locality"] == ["dwarka"]  # unknown slug dropped
    assert body["summary"] == "3 BHK homes in Dwarka"
    assert seen["auth"] == "Bearer test-key" and seen["body"]["response_format"] == {"type": "json_object"}
    rows = await usage_rows(app)
    assert rows[0][0] == "ok" and rows[0][1] == 250 and rows[0][2] == 210


async def test_malformed_or_failing_model_output_falls_back(client, app, settings):
    outputs = iter(
        [
            httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}),
            httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"bedrooms": "many"})}}]}),
            httpx.Response(500, json={"error": "boom"}),
        ]
    )
    grok_with(app, settings, lambda request: next(outputs))
    for _ in range(3):
        response = await client.post("/api/v1/properties/smart-search", json={"query": "2bhk rent in noida"})
        assert response.status_code == 200 and response.json()["source"] == "rules"
    assert [r[0] for r in await usage_rows(app)] == ["fallback"] * 3


async def test_timeout_falls_back(client, app, settings):
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    grok_with(app, settings, handler)
    response = await client.post("/api/v1/properties/smart-search", json={"query": "villa in gurugram"})
    assert response.status_code == 200 and response.json()["source"] == "rules"
    assert "ReadTimeout" in (await usage_rows(app))[0][3]


async def test_usage_stats_are_admin_only(client, agent, consumer):
    assert (await client.get("/api/v1/properties/admin/smart-search-usage")).status_code == 401
    assert (await client.get("/api/v1/properties/admin/smart-search-usage", headers=agent)).status_code == 403
    assert (await client.get("/api/v1/properties/admin/smart-search-usage", headers=consumer)).status_code == 403


def test_rules_parser_understands_aliases_and_regions():
    from app.places import Place, PlaceIndex

    idx = PlaceIndex(
        [
            Place("Gurugram", "gurugram", "Haryana"),
            Place("Faridabad", "faridabad", "Haryana"),
            Place("Dwarka", "dwarka", "Delhi"),
            Place("Rohini", "rohini", "Delhi"),
            Place("Noida", "noida", "Uttar Pradesh"),
            Place("Greater Noida", "greater-noida", "Uttar Pradesh"),
        ]
    )
    assert parse_with_rules("3 bhk gurgaon", idx).locality == ["gurugram"]
    assert parse_with_rules("2bhk delhi under 50 lakh", idx).locality == ["dwarka", "rohini"]
    assert parse_with_rules("flat in noida", idx).locality == ["noida"]
    assert parse_with_rules("flat in greater noida", idx).locality == ["greater-noida"]


async def test_unknown_place_and_unsupported_terms_are_reported(client):
    r = await client.post("/api/v1/properties/smart-search", json={"query": "1bhk in Mumbai ready to move"})
    body = r.json()
    assert body["filters"]["locality"] == [] and body["unknown_locations"] == ["Mumbai"]
    assert any("Ready to move" in n for n in body["notes"])
    r = await client.post("/api/v1/properties/smart-search", json={"query": "2 bhk in Noida"})
    assert r.json()["filters"]["locality"] == ["noida"] and r.json()["unknown_locations"] == []
