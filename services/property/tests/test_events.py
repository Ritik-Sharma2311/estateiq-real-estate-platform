import asyncio
import json
import uuid

import pytest
from app.models import ProcessedEvent, Property, PropertyOutbox
from app.worker import CONSUMER, handle_favorite
from estateiq_common.cache import RedisCache
from estateiq_common.events import EventEnvelope, new_event
from estateiq_common.messaging import DurableConsumer, EventBus
from estateiq_common.outbox import OutboxPublisher
from sqlalchemy import select, text

from tests.conftest import payload

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def bus(nats_url):
    if not nats_url:
        pytest.skip("nats-server not available")
    bus = EventBus(nats_url, "property-tests")
    await bus.connect()
    for stream in ("EVENTS", "DLQ"):
        await bus.js.purge_stream(stream)
    yield bus
    await bus.close()


async def test_outbox_publisher_relays_pending_events_to_jetstream(client, app, agent, bus):
    await client.post("/api/v1/properties", json=payload(), headers=agent)
    publisher = OutboxPublisher(app.state.sessionmaker, PropertyOutbox, bus)
    assert await publisher.publish_pending() == 1
    assert await publisher.publish_pending() == 0  # nothing left: delivered rows are marked
    async with app.state.engine.connect() as conn:
        row = (await conn.execute(text("SELECT published_at IS NOT NULL, attempts FROM property_outbox"))).one()
    assert row == (True, 0)

    sub = await bus.js.pull_subscribe("property.created", durable="verify-created", stream="EVENTS")
    (msg,) = await sub.fetch(1, timeout=3)
    envelope = EventEnvelope.model_validate_json(msg.data)
    assert envelope.event_type == "property.created" and envelope.producer == "property-service"
    assert envelope.event_version == 1 and envelope.payload["title"] == "Bright 3 BHK near Metro"
    await msg.ack()


async def test_outbox_keeps_event_when_broker_is_down(client, app, agent):
    class BrokenBus:
        async def publish(self, *a, **k):
            raise ConnectionError("nats down")

    await client.post("/api/v1/properties", json=payload(), headers=agent)
    publisher = OutboxPublisher(app.state.sessionmaker, PropertyOutbox, BrokenBus())
    assert await publisher.publish_pending() == 0
    async with app.state.engine.connect() as conn:
        row = (await conn.execute(text("SELECT published_at, attempts, last_error FROM property_outbox"))).one()
    assert row[0] is None and row[1] == 1 and "nats down" in row[2]


async def test_favorite_event_is_applied_once_even_if_delivered_twice(app, make_property):
    pid = await make_property()
    cache = RedisCache("redis://localhost:6379/15", "property")
    event = new_event(
        "user.favorited_property",
        {"user_id": str(uuid.uuid4()), "property_id": str(pid), "action": "added"},
        producer="user-service",
    )
    await handle_favorite(app.state.sessionmaker, cache, event)
    await handle_favorite(app.state.sessionmaker, cache, event)  # redelivery
    async with app.state.sessionmaker() as s:
        assert (await s.execute(select(Property.favorite_count).where(Property.id == pid))).scalar_one() == 1
        assert (await s.execute(select(ProcessedEvent).where(ProcessedEvent.consumer == CONSUMER))).scalars().all()
    removed = new_event(
        "user.favorited_property",
        {"user_id": str(uuid.uuid4()), "property_id": str(pid), "action": "removed"},
        producer="user-service",
    )
    await handle_favorite(app.state.sessionmaker, cache, removed)
    await handle_favorite(
        app.state.sessionmaker,
        cache,
        new_event(
            "user.favorited_property", {"user_id": "x", "property_id": str(pid), "action": "removed"}, producer="t"
        ),
    )
    async with app.state.sessionmaker() as s:
        assert (
            await s.execute(select(Property.favorite_count).where(Property.id == pid))
        ).scalar_one() == 0  # never negative
    await cache.close()


async def test_durable_consumer_end_to_end_with_jetstream(app, make_property, bus):
    pid = await make_property()
    cache = RedisCache("redis://localhost:6379/15", "property")

    async def handler(event: EventEnvelope):
        await handle_favorite(app.state.sessionmaker, cache, event)

    consumer = DurableConsumer(bus, "property-favorites-test", ["user.favorited_property"], handler)
    event = new_event(
        "user.favorited_property",
        {"user_id": str(uuid.uuid4()), "property_id": str(pid), "action": "added"},
        producer="user-service",
    )
    await bus.publish(event.event_type, json.loads(event.model_dump_json()), msg_id=str(event.event_id))
    await bus.publish(
        event.event_type, json.loads(event.model_dump_json()), msg_id=str(event.event_id)
    )  # broker-side de-dup
    stop = asyncio.Event()
    task = asyncio.create_task(consumer.run(stop))
    for _ in range(40):
        await asyncio.sleep(0.25)
        async with app.state.sessionmaker() as s:
            if (await s.execute(select(Property.favorite_count).where(Property.id == pid))).scalar_one() == 1:
                break
    stop.set()
    await asyncio.wait_for(task, 5)  # graceful shutdown
    async with app.state.sessionmaker() as s:
        assert (await s.execute(select(Property.favorite_count).where(Property.id == pid))).scalar_one() == 1
    await cache.close()
