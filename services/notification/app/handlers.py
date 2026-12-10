"""Event handlers. Each runs in one transaction together with its idempotency claim."""

import logging
import uuid
from datetime import UTC, datetime

from estateiq_common.events import EventEnvelope
from estateiq_common.messaging import PermanentEventError
from estateiq_common.outbox import claim_event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.mailer import EmailAdapter
from app.models import Notification, NotificationDelivery, NotificationPreference, ProcessedEvent

log = logging.getLogger("notification-handlers")
CONSUMER = "notification-service"


class NotificationHandlers:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], email: EmailAdapter) -> None:
        self.sessionmaker = sessionmaker
        self.email = email

    async def handle(self, event: EventEnvelope) -> None:
        if event.event_type == "notification.requested":
            request = event.payload
        elif event.event_type == "user.registered":
            request = {
                "recipient_user_id": event.payload["user_id"],
                "recipient_email": event.payload.get("email"),
                "type": "welcome",
                "title": "Welcome to EstateIQ",
                "body": f"Hi {event.payload.get('full_name', 'there')}, start exploring homes and save your favourites.",
                "channels": ["in_app", "email"],
                "data": {},
            }
        else:
            raise PermanentEventError(f"unsupported event type {event.event_type}")
        await self._deliver(event.event_id, request)

    async def _deliver(self, event_id: uuid.UUID, request: dict) -> None:
        try:
            user_id = uuid.UUID(request["recipient_user_id"])
            title, body = request["title"], request["body"]
        except (KeyError, ValueError) as exc:
            raise PermanentEventError(f"invalid notification request: {exc}") from exc
        channels = set(request.get("channels", ["in_app"]))
        email_to = request.get("recipient_email")

        try:
            async with self.sessionmaker() as session, session.begin():
                if not await claim_event(session, ProcessedEvent, CONSUMER, event_id):
                    log.info("duplicate event skipped", extra={"event_id": str(event_id)})
                    return
                prefs = await session.get(NotificationPreference, user_id)
                in_app_on = prefs.in_app_enabled if prefs else True
                email_on = prefs.email_enabled if prefs else True

                notification = None
                if "in_app" in channels and in_app_on:
                    notification = Notification(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        type=request.get("type", "general"),
                        title=title,
                        body=body,
                        data=request.get("data", {}),
                        source_event_id=event_id,
                    )
                    session.add(notification)
                    await session.flush()
                    session.add(
                        NotificationDelivery(
                            notification_id=notification.id,
                            user_id=user_id,
                            channel="IN_APP",
                            provider="in-app",
                            status="SENT",
                            attempts=1,
                            source_event_id=event_id,
                            sent_at=datetime.now(UTC),
                        )
                    )
                if "email" in channels and email_on and email_to:
                    await self.email.send(email_to, title, body)
                    session.add(
                        NotificationDelivery(
                            notification_id=notification.id if notification else None,
                            user_id=user_id,
                            channel="EMAIL",
                            provider=self.email.name,
                            recipient=email_to,
                            status="SENT",
                            attempts=1,
                            source_event_id=event_id,
                            sent_at=datetime.now(UTC),
                        )
                    )
        except Exception as exc:
            if email_to and "email" in channels:
                await self._record_failure(user_id, email_to, event_id, exc)
            raise

    async def _record_failure(self, user_id: uuid.UUID, email_to: str, event_id: uuid.UUID, exc: Exception) -> None:
        try:
            async with self.sessionmaker() as session, session.begin():
                session.add(
                    NotificationDelivery(
                        user_id=user_id,
                        channel="EMAIL",
                        provider=self.email.name,
                        recipient=email_to,
                        status="FAILED",
                        attempts=1,
                        last_error=str(exc)[:300],
                        source_event_id=event_id,
                    )
                )
        except Exception as inner:  # noqa: BLE001
            log.error("failed to record delivery failure", extra={"error": str(inner)})
