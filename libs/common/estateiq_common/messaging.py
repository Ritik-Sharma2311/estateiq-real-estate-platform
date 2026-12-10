"""NATS / JetStream wrapper: durable publishing, pull consumers, retry, dead-lettering."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

import nats
from nats.aio.client import Client as NatsClient
from nats.errors import TimeoutError as NatsTimeout
from nats.js.api import (
    AckPolicy,
    ConsumerConfig,
    DeliverPolicy,
    RetentionPolicy,
    StorageType,
    StreamConfig,
)
from nats.js.errors import NotFoundError
from prometheus_client import Counter

from estateiq_common.events import DLQ_PREFIX, DLQ_STREAM, STREAM_NAME, STREAM_SUBJECTS, EventEnvelope
from estateiq_common.logging import correlation_id_var

log = logging.getLogger("nats")

EVENTS_PUBLISHED = Counter("events_published_total", "Events published to JetStream", ["event_type"])
EVENTS_PROCESSED = Counter("events_processed_total", "Events handled by consumers", ["consumer", "outcome"])


class PermanentEventError(Exception):
    """Raised by handlers for events that must not be retried (sent straight to the DLQ)."""


class EventBus:
    def __init__(self, url: str, name: str) -> None:
        self.url = url
        self.name = name
        self.nc: NatsClient | None = None
        self.js = None

    async def connect(self) -> None:
        async def _disconnected():
            log.warning("nats disconnected")

        async def _reconnected():
            log.info("nats reconnected")

        async def _error(exc):
            log.error("nats error", extra={"error": str(exc)})

        self.nc = await nats.connect(
            self.url,
            name=self.name,
            max_reconnect_attempts=-1,
            reconnect_time_wait=1,
            connect_timeout=5,
            disconnected_cb=_disconnected,
            reconnected_cb=_reconnected,
            error_cb=_error,
        )
        self.js = self.nc.jetstream()
        await self._ensure_streams()
        log.info("nats connected", extra={"url": self.url})

    async def _ensure_streams(self) -> None:
        for cfg in (
            StreamConfig(
                name=STREAM_NAME,
                subjects=STREAM_SUBJECTS,
                retention=RetentionPolicy.LIMITS,
                storage=StorageType.FILE,
                duplicate_window=120,
                max_age=7 * 24 * 3600,
            ),
            StreamConfig(
                name=DLQ_STREAM,
                subjects=[f"{DLQ_PREFIX}.>"],
                storage=StorageType.FILE,
                max_age=30 * 24 * 3600,
            ),
        ):
            try:
                await self.js.stream_info(cfg.name)
            except NotFoundError:
                await self.js.add_stream(cfg)

    @property
    def connected(self) -> bool:
        return self.nc is not None and self.nc.is_connected

    async def publish(self, subject: str, body: dict, *, msg_id: str | None = None) -> None:
        """Durable publish; waits for the JetStream ack. `msg_id` enables server-side de-duplication."""
        headers = {"Nats-Msg-Id": msg_id} if msg_id else None
        await self.js.publish(subject, json.dumps(body, default=str).encode(), headers=headers, timeout=5)
        EVENTS_PUBLISHED.labels(subject).inc()

    async def publish_transient(self, subject: str, body: dict) -> None:
        """Core NATS fire-and-forget publish for best-effort signals."""
        if self.connected:
            await self.nc.publish(subject, json.dumps(body, default=str).encode())

    async def subscribe_transient(self, subject: str, cb: Callable, queue: str | None = None):
        return await self.nc.subscribe(subject, queue=queue, cb=cb)

    async def close(self) -> None:
        if self.nc and not self.nc.is_closed:
            try:
                await asyncio.wait_for(self.nc.drain(), timeout=5)
            except Exception:  # noqa: BLE001 - best effort during shutdown
                await self.nc.close()


Handler = Callable[[EventEnvelope], Awaitable[None]]


class DurableConsumer:
    """Pull-based durable consumer with explicit acks, backoff retries and a dead-letter stream."""

    def __init__(
        self,
        bus: EventBus,
        durable: str,
        subjects: list[str],
        handler: Handler,
        *,
        max_deliver: int = 5,
        backoff: tuple[float, ...] = (1, 5, 15, 30),
        ack_wait: float = 30,
        batch: int = 10,
    ) -> None:
        self.bus = bus
        self.durable = durable
        self.subjects = subjects
        self.handler = handler
        self.max_deliver = max_deliver
        self.backoff = backoff
        self.ack_wait = ack_wait
        self.batch = batch

    async def _subscribe(self):
        cfg = ConsumerConfig(
            durable_name=self.durable,
            filter_subjects=self.subjects,
            ack_policy=AckPolicy.EXPLICIT,
            deliver_policy=DeliverPolicy.ALL,
            max_deliver=self.max_deliver + 1,
            ack_wait=self.ack_wait,
        )
        try:
            await self.bus.js.consumer_info(STREAM_NAME, self.durable)
        except NotFoundError:
            await self.bus.js.add_consumer(STREAM_NAME, cfg)
        return await self.bus.js.pull_subscribe("", durable=self.durable, stream=STREAM_NAME)

    async def run(self, stop: asyncio.Event) -> None:
        sub = None
        while not stop.is_set():
            try:
                if sub is None:
                    sub = await self._subscribe()
                msgs = await sub.fetch(self.batch, timeout=1)
            except (TimeoutError, NatsTimeout):
                continue
            except Exception as exc:  # noqa: BLE001 - connection loss etc.; resubscribe after a pause
                log.error("consumer fetch failed", extra={"consumer": self.durable, "error": str(exc)})
                sub = None
                await asyncio.sleep(2)
                continue
            for msg in msgs:
                await self._process(msg)
        if sub is not None:
            try:
                await sub.unsubscribe()
            except Exception:  # noqa: BLE001
                pass
        log.info("consumer stopped", extra={"consumer": self.durable})

    async def _process(self, msg) -> None:
        delivered = msg.metadata.num_delivered
        try:
            envelope = EventEnvelope.model_validate_json(msg.data)
        except Exception as exc:  # noqa: BLE001
            await self._dead_letter(msg, f"malformed event: {exc}")
            return
        token = correlation_id_var.set(envelope.correlation_id)
        try:
            await self.handler(envelope)
            await msg.ack()
            EVENTS_PROCESSED.labels(self.durable, "ok").inc()
            log.info(
                "event processed",
                extra={"consumer": self.durable, "event_id": str(envelope.event_id), "event_type": envelope.event_type},
            )
        except PermanentEventError as exc:
            await self._dead_letter(msg, str(exc))
        except Exception as exc:  # noqa: BLE001
            EVENTS_PROCESSED.labels(self.durable, "error").inc()
            log.error(
                "event handler failed",
                extra={
                    "consumer": self.durable,
                    "event_id": str(envelope.event_id),
                    "attempt": delivered,
                    "error": str(exc),
                },
            )
            if delivered >= self.max_deliver:
                await self._dead_letter(msg, str(exc))
            else:
                delay = self.backoff[min(delivered - 1, len(self.backoff) - 1)]
                await msg.nak(delay=delay)
        finally:
            correlation_id_var.reset(token)

    async def _dead_letter(self, msg, reason: str) -> None:
        body = {
            "consumer": self.durable,
            "subject": msg.subject,
            "reason": reason[:500],
            "deliveries": msg.metadata.num_delivered,
            "data": msg.data.decode(errors="replace"),
        }
        try:
            await self.bus.js.publish(f"{DLQ_PREFIX}.{msg.subject}", json.dumps(body).encode(), timeout=5)
            await msg.term()
            EVENTS_PROCESSED.labels(self.durable, "dead_lettered").inc()
            log.error(
                "event dead-lettered", extra={"consumer": self.durable, "subject": msg.subject, "reason": reason[:200]}
            )
        except Exception as exc:  # noqa: BLE001 - leave unacked so it is redelivered
            log.error("dead-letter publish failed", extra={"error": str(exc)})
