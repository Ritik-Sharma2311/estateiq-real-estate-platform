import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import text

from tests.conftest import PROPERTY_ID, enquire, property_body


async def outbox(app):
    async with app.state.engine.connect() as conn:
        return [
            (r[0], r[1]["payload"])
            for r in await conn.execute(text("SELECT event_type, payload FROM enquiry_outbox ORDER BY created_at"))
        ]


async def test_consumer_creates_enquiry_with_snapshot_history_and_events(client, app, consumer):
    response = await enquire(client, consumer)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (
        body["status"] == "PENDING"
        and body["property_title"] == "Test 2 BHK Apartment"
        and body["property_locality"] == "Dwarka"
    )
    assert [h["to_status"] for h in body["history"]] == ["PENDING"]
    types = sorted(t for t, _ in await outbox(app))
    assert types == ["enquiry.created", "notification.requested", "notification.requested"]
    recipients = {p["recipient_user_id"] for t, p in await outbox(app) if t == "notification.requested"}
    assert str(body["agent_id"]) in recipients and str(body["consumer_id"]) in recipients


async def test_only_consumers_can_enquire_and_login_is_required(client, agent, admin):
    assert (await enquire(client, {})).status_code == 401
    assert (await enquire(client, agent)).status_code == 403
    assert (await enquire(client, admin)).status_code == 403


async def test_validation(client, consumer):
    assert (
        await client.post(
            "/api/v1/enquiries", json={"property_id": str(PROPERTY_ID), "message": "short"}, headers=consumer
        )
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/enquiries", json={"property_id": "nope", "message": "long enough message"}, headers=consumer
        )
    ).status_code == 422


async def test_duplicate_open_enquiry_is_conflict_until_closed(client, consumer):
    first = (await enquire(client, consumer)).json()
    dup = await enquire(client, consumer)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_enquiry"
    # same property from a *different* consumer is fine; cancelling re-opens the slot
    await client.patch(f"/api/v1/enquiries/{first['id']}/status", json={"status": "CANCELLED"}, headers=consumer)
    assert (await enquire(client, consumer)).status_code == 201


async def test_listing_not_accepting_enquiries(client, consumer, fake_properties):
    pid = uuid.uuid4()
    fake_properties.responses[str(pid)] = httpx.Response(200, json=property_body(pid, status="SOLD"))
    response = await enquire(client, consumer, pid)
    assert response.status_code == 400 and response.json()["error"]["code"] == "listing_unavailable"
    missing = uuid.uuid4()
    fake_properties.responses[str(missing)] = httpx.Response(404, json={})
    assert (await enquire(client, consumer, missing)).status_code == 404


async def test_property_service_failures_surface_as_gateway_errors(client, consumer, fake_properties):
    down, slow = uuid.uuid4(), uuid.uuid4()
    request = httpx.Request("GET", "http://property")
    fake_properties.responses[str(down)] = httpx.ConnectError("refused", request=request)
    fake_properties.responses[str(slow)] = httpx.ReadTimeout("timed out", request=request)
    unavailable = await enquire(client, consumer, down)
    timeout = await enquire(client, consumer, slow)
    assert unavailable.status_code == 502 and unavailable.json()["error"]["code"] == "property_service_unavailable"
    assert timeout.status_code == 502 and timeout.json()["error"]["code"] == "property_service_timeout"


async def test_object_level_authorization(client, consumer, consumer2, agent, other_agent, admin):
    eid = (await enquire(client, consumer)).json()["id"]
    url = f"/api/v1/enquiries/{eid}"
    assert (await client.get(url, headers=consumer)).status_code == 200
    assert (await client.get(url, headers=agent)).status_code == 200
    assert (await client.get(url, headers=admin)).status_code == 200
    for stranger in (consumer2, other_agent):
        assert (await client.get(url, headers=stranger)).status_code == 404  # existence is not revealed
    assert (await client.patch(f"{url}/status", json={"status": "CANCELLED"}, headers=consumer2)).status_code == 404
    assert (await client.get("/api/v1/enquiries", headers=consumer2)).json()["total"] == 0
    assert (await client.get("/api/v1/enquiries", headers=other_agent)).json()["total"] == 0
    assert (await client.get("/api/v1/enquiries", headers=agent)).json()["total"] == 1
    assert (await client.get("/api/v1/enquiries", headers=admin)).json()["total"] == 1


async def test_status_workflow_and_history(client, app, consumer, agent):
    eid = (await enquire(client, consumer)).json()["id"]
    for target in ("CONTACTED", "SCHEDULED", "COMPLETED"):
        r = await client.patch(
            f"/api/v1/enquiries/{eid}/status", json={"status": target, "note": f"to {target}"}, headers=agent
        )
        assert r.status_code == 200 and r.json()["status"] == target
    body = (await client.get(f"/api/v1/enquiries/{eid}", headers=consumer)).json()
    assert [h["to_status"] for h in body["history"]] == ["PENDING", "CONTACTED", "SCHEDULED", "COMPLETED"]
    assert [t for t, _ in await outbox(app)].count("enquiry.status_updated") == 3


async def test_invalid_transitions_are_rejected(client, consumer, agent):
    eid = (await enquire(client, consumer)).json()["id"]
    url = f"/api/v1/enquiries/{eid}/status"
    bad = await client.patch(url, json={"status": "COMPLETED"}, headers=agent)  # PENDING -> COMPLETED not allowed
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_transition"
    assert "CONTACTED" in bad.json()["error"]["details"]["allowed"]
    await client.patch(url, json={"status": "CANCELLED"}, headers=agent)
    assert (await client.patch(url, json={"status": "CONTACTED"}, headers=agent)).status_code == 400  # terminal state


async def test_consumer_may_only_cancel(client, consumer):
    eid = (await enquire(client, consumer)).json()["id"]
    url = f"/api/v1/enquiries/{eid}/status"
    assert (await client.patch(url, json={"status": "CONTACTED"}, headers=consumer)).status_code == 403
    assert (await client.patch(url, json={"status": "CANCELLED"}, headers=consumer)).json()["status"] == "CANCELLED"


async def test_concurrent_status_updates_serialise(client, consumer, agent):
    eid = (await enquire(client, consumer)).json()["id"]
    url = f"/api/v1/enquiries/{eid}/status"
    results = await asyncio.gather(*[client.patch(url, json={"status": "CONTACTED"}, headers=agent) for _ in range(3)])
    assert sorted(r.status_code for r in results) == [200, 400, 400]
    history = (await client.get(f"/api/v1/enquiries/{eid}", headers=agent)).json()["history"]
    assert [h["to_status"] for h in history] == ["PENDING", "CONTACTED"]


async def test_appointments_flow(client, consumer, consumer2, agent):
    eid = (await enquire(client, consumer)).json()["id"]
    when = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    url = f"/api/v1/enquiries/{eid}/appointments"
    assert (await client.post(url, json={"scheduled_at": when}, headers=agent)).status_code == 403
    assert (await client.post(url, json={"scheduled_at": when}, headers=consumer2)).status_code == 404
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert (await client.post(url, json={"scheduled_at": past}, headers=consumer)).status_code == 422
    created = await client.post(url, json={"scheduled_at": when, "notes": "Morning please"}, headers=consumer)
    assert created.status_code == 201 and created.json()["status"] == "REQUESTED"
    aid = created.json()["id"]
    assert len((await client.get("/api/v1/appointments", headers=consumer)).json()) == 1
    assert (await client.get("/api/v1/appointments", headers=consumer2)).json() == []
    assert (
        await client.patch(f"/api/v1/appointments/{aid}", json={"status": "CONFIRMED"}, headers=consumer)
    ).status_code == 403
    confirmed = await client.patch(f"/api/v1/appointments/{aid}", json={"status": "CONFIRMED"}, headers=agent)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "CONFIRMED"
    assert (await client.get(f"/api/v1/enquiries/{eid}", headers=consumer)).json()["status"] == "SCHEDULED"
    assert (
        await client.patch(f"/api/v1/appointments/{aid}", json={"status": "CANCELLED"}, headers=consumer)
    ).status_code == 200


async def test_public_contact_form_creates_general_enquiry_visible_to_admin_only(client, consumer, admin):
    body = {"name": "Visitor Name", "email": "visitor@example.com", "message": "Do you list commercial spaces too?"}
    assert (await client.post("/api/v1/enquiries/contact", json=body)).status_code == 201
    assert (await client.post("/api/v1/enquiries/contact", json={**body, "email": "bad"})).status_code == 422
    listing = (await client.get("/api/v1/enquiries", params={"kind": "GENERAL"}, headers=admin)).json()
    assert listing["total"] == 1 and listing["items"][0]["kind"] == "GENERAL"
    assert (await client.get("/api/v1/enquiries", headers=consumer)).json()["total"] == 0


async def test_stats_are_scoped_to_the_caller(client, consumer, consumer2, agent, other_agent, admin):
    await enquire(client, consumer)
    assert (await client.get("/api/v1/enquiries/stats", headers=agent)).json()["total"] == 1
    assert (await client.get("/api/v1/enquiries/stats", headers=other_agent)).json()["total"] == 0
    assert (await client.get("/api/v1/enquiries/stats", headers=consumer2)).json()["total"] == 0
    assert (await client.get("/api/v1/enquiries/stats", headers=admin)).json()["by_status"] == [
        {"status": "PENDING", "count": 1}
    ]


async def test_database_constraints(app):
    import pytest
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):  # property enquiries must carry consumer and property
        async with app.state.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO enquiries (id,kind,contact_name,contact_email,message) VALUES (gen_random_uuid(),'PROPERTY','n','e@x.com','m')"
                )
            )
    with pytest.raises(IntegrityError):
        async with app.state.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO enquiries (id,kind,contact_name,contact_email,message,status) VALUES (gen_random_uuid(),'GENERAL','n','e@x.com','m','LOST')"
                )
            )
