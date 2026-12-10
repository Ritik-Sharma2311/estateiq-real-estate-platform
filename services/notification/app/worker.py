"""Event consumer: turns domain events into notifications and deliveries."""

import asyncio
import logging
import signal

from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.logging import configure_logging
from estateiq_common.messaging import DurableConsumer, EventBus

from app.config import get_settings
from app.handlers import CONSUMER, NotificationHandlers
from app.mailer import build_email_adapter

log = logging.getLogger("notification-worker")


async def main() -> None:
    settings = get_settings()
    configure_logging(f"{settings.service_name}-worker", settings.log_level)
    engine = make_engine(settings)
    bus = EventBus(settings.nats_url, f"{settings.service_name}-worker")
    await bus.connect()
    handlers = NotificationHandlers(make_sessionmaker(engine), build_email_adapter(settings))
    consumer = DurableConsumer(
        bus,
        CONSUMER,
        ["notification.requested", "user.registered"],
        handlers.handle,
        max_deliver=settings.consumer_max_deliver,
    )
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    log.info("notification worker started")
    await consumer.run(stop)
    await bus.close()
    await engine.dispose()
    log.info("notification worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
