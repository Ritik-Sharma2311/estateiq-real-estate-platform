"""Background process: outbox relay, durable consumers and view-count flushing."""

import asyncio
import logging
import signal
import uuid
from collections import Counter

from estateiq_common.cache import RedisCache
from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.events import EventEnvelope
from estateiq_common.logging import configure_logging
from estateiq_common.messaging import DurableConsumer, EventBus
from estateiq_common.outbox import OutboxPublisher, claim_event
from sqlalchemy import func, update

from app.config import get_settings
from app.models import ProcessedEvent, Property, PropertyOutbox

log = logging.getLogger("property-worker")
CONSUMER = "property-favorites"


async def handle_favorite(sessionmaker, cache: RedisCache, event: EventEnvelope) -> None:
    """user.favorited_property -> favorite_count (idempotent: claim + update share one transaction)."""
    payload = event.payload
    delta = 1 if payload.get("action") == "added" else -1
    async with sessionmaker() as session, session.begin():
        if not await claim_event(session, ProcessedEvent, CONSUMER, event.event_id):
            log.info("duplicate event skipped", extra={"event_id": str(event.event_id)})
            return
        await session.execute(
            update(Property)
            .where(Property.id == uuid.UUID(payload["property_id"]))
            .values(favorite_count=func.greatest(Property.favorite_count + delta, 0))
        )
    await cache.delete(f"detail:{payload['property_id']}")
    await cache.invalidate_all_versioned()


async def flush_views(sessionmaker, views: Counter, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            pass
        if not views:
            continue
        batch = dict(views)
        views.clear()
        try:
            async with sessionmaker() as session, session.begin():
                for pid, count in batch.items():
                    await session.execute(
                        update(Property)
                        .where(Property.id == uuid.UUID(pid))
                        .values(view_count=Property.view_count + count)
                    )
        except Exception as exc:  # noqa: BLE001
            log.error("view flush failed", extra={"error": str(exc)})
            views.update(batch)


async def main() -> None:
    settings = get_settings()
    configure_logging(f"{settings.service_name}-worker", settings.log_level)
    engine = make_engine(settings)
    sessionmaker = make_sessionmaker(engine)
    bus = EventBus(settings.nats_url, f"{settings.service_name}-worker")
    await bus.connect()

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    views: Counter = Counter()

    async def on_view(msg) -> None:
        import json

        try:
            views[json.loads(msg.data)["property_id"]] += 1
        except (ValueError, KeyError):
            pass

    await bus.subscribe_transient("analytics.property.viewed", on_view, queue="property-views")

    cache = RedisCache(settings.redis_url, "property")

    async def favorite_handler(event: EventEnvelope) -> None:
        await handle_favorite(sessionmaker, cache, event)

    consumer = DurableConsumer(bus, CONSUMER, ["user.favorited_property"], favorite_handler)
    publisher = OutboxPublisher(sessionmaker, PropertyOutbox, bus)
    log.info("property worker started")
    await asyncio.gather(consumer.run(stop), publisher.run(stop), flush_views(sessionmaker, views, stop))
    await bus.close()
    await cache.close()
    await engine.dispose()
    log.info("property worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
