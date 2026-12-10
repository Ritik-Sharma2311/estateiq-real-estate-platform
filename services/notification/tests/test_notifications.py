import asyncio
import json
import uuid

import pytest
from app.handlers import NotificationHandlers
from app.mailer import ConsoleEmailAdapter
from estateiq_common.events import new_event
from estateiq_common.messaging import DurableConsumer, EventBus, PermanentEventError
from sqlalchemy import text

from tests.conftest import requested


async def rows(app, sql):
    async with app.state.engine.connect() as conn:
        return (await conn.execute(text(sql))).all()


async def test_request_creates_in_app_notification_and_email_delivery(handlers, app, email, user):
    uid, _ = user
    await handlers.handle(requested(uid))
    assert len(await rows(app, "SELECT 1 FROM notifications")) == 1
    deliveries = await rows(app, "SELECT channel, status, provider FROM notification_deliveries ORDER BY channel")
    assert deliveries == [("EMAIL", "SENT", "recording"), ("IN_APP", "SENT", "in-app")]
    assert email.sent[0][0] == "person@example.com"


async def test_same_event_delivered_twice_is_processed_once(handlers, app, email, user):
    uid, _ = user
    event = requested(uid)
    await handlers.handle(event)
    await handlers.handle(event)
    assert len(await rows(app, "SELECT 1 FROM notifications")) == 1
    assert len(email.sent) == 1
    assert len(await rows(app, "SELECT 1 FROM processed_events")) == 1


async def test_email_failure_rolls_back_records_failure_and_allows_retry(handlers, app, email, user):
    uid, _ = user
    event = requested(uid)
    email.fail_times = 1
    with pytest.raises(ConnectionError):
        await handlers.handle(event)
    assert await rows(app, "SELECT 1 FROM notifications") == []  # transaction rolled back, nothing half-written
    assert await rows(app, "SELECT 1 FROM processed_events") == []  # so the retry is not mistaken for a duplicate
    failed = await rows(app, "SELECT status, last_error FROM notification_deliveries")
    assert failed[0][0] == "FAILED" and "smtp down" in failed[0][1]
    await handlers.handle(event)  # redelivery succeeds
    assert len(await rows(app, "SELECT 1 FROM notifications")) == 1 and len(email.sent) == 1


async def test_welcome_notification_from_user_registered(handlers, app, user):
    uid, _ = user
    await handlers.handle(
        new_event(
            "user.registered",
            {"user_id": str(uid), "email": "new@example.com", "full_name": "Newbie"},
            producer="user-service",
        )
    )
    assert (await rows(app, "SELECT title FROM notifications"))[0][0] == "Welcome to EstateIQ"


async def test_unsupported_and_invalid_events_are_permanent_failures(handlers):
    with pytest.raises(PermanentEventError):
        await handlers.handle(new_event("property.created", {}, producer="x"))
    with pytest.raises(PermanentEventError):
        await handlers.handle(new_event("notification.requested", {"title": "x"}, producer="x"))


async def test_preferences_disable_channels(handlers, app, client, email, user):
    uid, headers = user
    assert (await client.get("/api/v1/notifications/preferences", headers=headers)).json() == {
        "email_enabled": True,
        "in_app_enabled": True,
    }
    await client.put("/api/v1/notifications/preferences", json={"email_enabled": False}, headers=headers)
    await handlers.handle(requested(uid))
    assert email.sent == [] and len(await rows(app, "SELECT 1 FROM notifications")) == 1
    await client.put("/api/v1/notifications/preferences", json={"in_app_enabled": False}, headers=headers)
    await handlers.handle(requested(uid))
    assert len(await rows(app, "SELECT 1 FROM notifications")) == 1


async def test_api_is_private_to_the_owner_and_supports_read_state(handlers, client, user):
    uid, headers = user
    other_id, other = (uuid.uuid4(), None)
    from estateiq_common.testing import token_for

    _, other = token_for("CONSUMER", other_id)
    await handlers.handle(requested(uid))
    await handlers.handle(requested(uid, title="Second one"))
    page = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert page["total"] == 2 and page["unread"] == 2 and page["items"][0]["title"] == "Second one"
    assert (await client.get("/api/v1/notifications", headers=other)).json()["total"] == 0
    nid = page["items"][0]["id"]
    assert (await client.post(f"/api/v1/notifications/{nid}/read", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/notifications/{nid}/read", headers=headers)).json()["is_read"] is True
    assert (await client.get("/api/v1/notifications", params={"unread_only": True}, headers=headers)).json()[
        "total"
    ] == 1
    assert (await client.post("/api/v1/notifications/read-all", headers=headers)).status_code == 204
    assert (await client.get("/api/v1/notifications", headers=headers)).json()["unread"] == 0
    assert (await client.get("/api/v1/notifications")).status_code == 401


async def test_delivery_history_is_admin_only(client, user):
    from estateiq_common.testing import token_for

    assert (await client.get("/api/v1/notifications/admin/deliveries", headers=user[1])).status_code == 403
    assert (
        await client.get("/api/v1/notifications/admin/deliveries", headers=token_for("ADMIN")[1])
    ).status_code == 200


async def test_console_adapter_masks_recipient(caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="email"):
        await ConsoleEmailAdapter().send("jane.doe@example.com", "Hello", "body")
    assert "jane.doe" not in caplog.text


async def test_consumer_processes_events_from_jetstream(app, email, user, nats_url):
    if not nats_url:
        pytest.skip("nats-server not available")
    uid, _ = user
    bus = EventBus(nats_url, "notification-tests")
    await bus.connect()
    for stream in ("EVENTS", "DLQ"):
        await bus.js.purge_stream(stream)
    handlers = NotificationHandlers(app.state.sessionmaker, email)
    consumer = DurableConsumer(bus, "notification-test", ["notification.requested"], handlers.handle, backoff=(0.1,))
    event = requested(uid)
    body = json.loads(event.model_dump_json())
    await bus.publish("notification.requested", body, msg_id=str(event.event_id))
    await bus.js.publish(
        "notification.requested", json.dumps(body).encode()
    )  # a true duplicate delivery (no broker dedupe)
    stop = asyncio.Event()
    task = asyncio.create_task(consumer.run(stop))
    for _ in range(40):
        await asyncio.sleep(0.25)
        if await rows(app, "SELECT 1 FROM notifications"):
            await asyncio.sleep(1.5)
            break
    stop.set()
    await asyncio.wait_for(task, 5)
    assert len(await rows(app, "SELECT 1 FROM notifications")) == 1  # idempotent despite two deliveries
    await bus.close()
