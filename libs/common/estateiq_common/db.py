import logging
import time
import uuid
from datetime import datetime

from sqlalchemy import DateTime, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from estateiq_common.config import ServiceSettings

log = logging.getLogger("db")

TYPE_MAP = {datetime: DateTime(timezone=True)}


def make_engine(settings: ServiceSettings) -> AsyncEngine:
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_timeout=10,
        echo=settings.db_echo,
    )
    _attach_query_timing(engine, settings.slow_query_ms)
    return engine


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


def _attach_query_timing(engine: AsyncEngine, slow_ms: int) -> None:
    sync_engine = engine.sync_engine

    @event.listens_for(sync_engine, "before_cursor_execute")
    def _before(conn, cursor, statement, parameters, context, executemany):
        conn.info["query_start"] = time.perf_counter()

    @event.listens_for(sync_engine, "after_cursor_execute")
    def _after(conn, cursor, statement, parameters, context, executemany):
        elapsed = (time.perf_counter() - conn.info.pop("query_start", time.perf_counter())) * 1000
        if elapsed >= slow_ms:
            log.warning("slow query", extra={"duration_ms": round(elapsed, 2), "statement": statement[:300]})
        else:
            log.debug("query", extra={"duration_ms": round(elapsed, 2), "statement": statement[:300]})

    @event.listens_for(sync_engine, "handle_error")
    def _error(ctx):
        log.error("database error", extra={"error": str(ctx.original_exception)[:300]})


class OutboxMixin:
    """Columns shared by every service-owned outbox table."""

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column()
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(default=None)


class ProcessedEventMixin:
    """Idempotency ledger: one row per (consumer, event)."""

    consumer: Mapped[str] = mapped_column(primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(server_default=func.now())
