"""Outbox relay for enquiry events (enquiry.created, enquiry.status_updated, notification.requested)."""

import asyncio
import logging
import signal

from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.logging import configure_logging
from estateiq_common.messaging import EventBus
from estateiq_common.outbox import OutboxPublisher

from app.config import get_settings
from app.models import EnquiryOutbox

log = logging.getLogger("enquiry-worker")


async def main() -> None:
    settings = get_settings()
    configure_logging(f"{settings.service_name}-worker", settings.log_level)
    engine = make_engine(settings)
    bus = EventBus(settings.nats_url, f"{settings.service_name}-worker")
    await bus.connect()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await OutboxPublisher(make_sessionmaker(engine), EnquiryOutbox, bus).run(stop)
    await bus.close()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
