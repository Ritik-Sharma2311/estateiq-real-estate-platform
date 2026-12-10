"""Transactional outbox: business writes and event records commit atomically; a worker relays them."""

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from estateiq_common.events import EventEnvelope
from estateiq_common.messaging import EventBus

log = logging.getLogger("outbox")


def enqueue_event(session: AsyncSession, outbox_model, event: EventEnvelope) -> None:
    """Stage an event in the caller's transaction. Commits (or rolls back) with the business change."""
    session.add(outbox_model(id=event.event_id, event_type=event.event_type, payload=event.model_dump(mode="json")))


async def claim_event(session: AsyncSession, processed_model, consumer: str, event_id) -> bool:
    """Record (consumer, event_id). Returns False when the event was already processed."""
    stmt = (
        pg_insert(processed_model)
        .values(consumer=consumer, event_id=event_id)
        .on_conflict_do_nothing()
        .returning(processed_model.event_id)
    )
    return (await session.execute(stmt)).scalar_one_or_none() is not None


class OutboxPublisher:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        outbox_model,
        bus: EventBus,
        *,
        batch_size: int = 50,
        interval: float = 1.0,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.outbox_model = outbox_model
        self.bus = bus
        self.batch_size = batch_size
        self.interval = interval

    async def publish_pending(self) -> int:
        """Relay one batch in order. Rows are locked with SKIP LOCKED so multiple relays never double-send."""
        published = 0
        async with self.sessionmaker() as session, session.begin():
            model = self.outbox_model
            rows = (
                (
                    await session.execute(
                        select(model)
                        .where(model.published_at.is_(None))
                        .order_by(model.created_at, model.id)
                        .limit(self.batch_size)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                try:
                    await self.bus.publish(row.event_type, row.payload, msg_id=str(row.id))
                except Exception as exc:  # noqa: BLE001
                    row.attempts += 1
                    row.last_error = str(exc)[:500]
                    log.error("outbox publish failed", extra={"event_id": str(row.id), "error": str(exc)})
                    break
                row.published_at = datetime.now(UTC)
                published += 1
        return published

    async def run(self, stop: asyncio.Event) -> None:
        log.info("outbox publisher started", extra={"table": self.outbox_model.__tablename__})
        while not stop.is_set():
            try:
                if await self.publish_pending() == self.batch_size:
                    continue
            except Exception as exc:  # noqa: BLE001
                log.error("outbox cycle failed", extra={"error": str(exc)})
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.interval)
            except TimeoutError:
                pass
        log.info("outbox publisher stopped")
