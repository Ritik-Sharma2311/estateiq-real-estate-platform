from sqlalchemy import text

from tests.conftest import AGENT_ID, payload


async def outbox_types(app) -> list[str]:
    async with app.state.engine.connect() as conn:
        rows = await conn.execute(text("SELECT event_type FROM property_outbox ORDER BY created_at"))
        return [r[0] for r in rows]


async def test_agent_creates_property_and_outbox_event_is_atomic(client, app, agent):
    response = await client.post("/api/v1/properties", json=payload(), headers=agent)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["agent_id"] == str(AGENT_ID)
    assert body["price"] == "8500000.00"  # money stays decimal, never float
    assert [a["slug"] for a in body["amenities"]] == ["pool"]
    assert len(body["price_history"]) == 1
    assert await outbox_types(app) == ["property.created"]


async def test_consumer_and_anonymous_cannot_create(client, consumer):
    assert (await client.post("/api/v1/properties", json=payload(), headers=consumer)).status_code == 403
    assert (await client.post("/api/v1/properties", json=payload())).status_code == 401


async def test_validation_rejects_bad_input(client, agent):
    bad = [payload(price="-5"), payload(latitude=95), payload(property_type="CASTLE"), payload(title="x")]
    for body in bad:
        response = await client.post("/api/v1/properties", json=body, headers=agent)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


async def test_unknown_locality_is_rejected(client, agent):
    response = await client.post(
        "/api/v1/properties", json=payload(locality_id="00000000-0000-4000-8000-000000000000"), headers=agent
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_locality"


async def test_update_records_price_history_and_event(client, app, agent):
    pid = (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]
    response = await client.patch(
        f"/api/v1/properties/{pid}", json={"price": "9000000.00", "bedrooms": 4}, headers=agent
    )
    assert response.status_code == 200
    body = response.json()
    assert body["bedrooms"] == 4
    assert [h["price"] for h in body["price_history"]] == ["8500000.00", "9000000.00"]
    assert await outbox_types(app) == ["property.created", "property.updated"]


async def test_agent_cannot_modify_another_agents_listing(client, agent, other_agent, admin):
    pid = (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]
    assert (
        await client.patch(f"/api/v1/properties/{pid}", json={"title": "Hijacked title"}, headers=other_agent)
    ).status_code == 403
    assert (await client.delete(f"/api/v1/properties/{pid}", headers=other_agent)).status_code == 403
    assert (
        await client.patch(f"/api/v1/properties/{pid}", json={"title": "Admin edited title"}, headers=admin)
    ).status_code == 200


async def test_empty_update_is_rejected(client, agent):
    pid = (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]
    assert (await client.patch(f"/api/v1/properties/{pid}", json={}, headers=agent)).status_code == 400


async def test_delete_removes_listing_and_emits_event(client, app, agent):
    pid = (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]
    assert (await client.delete(f"/api/v1/properties/{pid}", headers=agent)).status_code == 204
    assert (await client.get(f"/api/v1/properties/{pid}")).status_code == 404
    assert (await outbox_types(app))[-1] == "property.deleted"


async def test_draft_listing_visible_only_to_owner_and_admin(client, agent, other_agent, admin):
    pid = (await client.post("/api/v1/properties", json=payload(status="DRAFT"), headers=agent)).json()["id"]
    assert (await client.get(f"/api/v1/properties/{pid}")).status_code == 404
    assert (await client.get(f"/api/v1/properties/{pid}", headers=other_agent)).status_code == 404
    assert (await client.get(f"/api/v1/properties/{pid}", headers=agent)).status_code == 200
    assert (await client.get(f"/api/v1/properties/{pid}", headers=admin)).status_code == 200


async def test_expired_or_forged_token_is_rejected(client):
    response = await client.post("/api/v1/properties", json=payload(), headers={"authorization": "Bearer not.a.token"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_compare_returns_requested_properties(client, make_property):
    ids = [str(await make_property(title=f"Comparable home {i}")) for i in range(3)]
    response = await client.get("/api/v1/properties/compare", params={"ids": ",".join(ids)})
    assert response.status_code == 200
    assert [p["id"] for p in response.json()] == ids
    assert (await client.get("/api/v1/properties/compare", params={"ids": ids[0]})).status_code == 400


async def test_health_and_metrics_endpoints(client):
    assert (await client.get("/health/live")).json()["status"] == "alive"
    ready = (await client.get("/health/ready")).json()
    assert ready["checks"]["postgres"] == "up"
    assert "http_requests_total" in (await client.get("/metrics")).text


async def test_error_responses_carry_correlation_id(client):
    response = await client.get("/api/v1/properties/not-a-uuid", headers={"x-correlation-id": "abc-123"})
    assert response.status_code == 422
    assert response.json()["error"]["correlation_id"] == "abc-123"
    assert response.headers["x-correlation-id"] == "abc-123"
