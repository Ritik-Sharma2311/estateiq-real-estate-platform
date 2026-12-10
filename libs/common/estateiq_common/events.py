import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from estateiq_common.logging import correlation_id_var

STREAM_NAME = "EVENTS"
STREAM_SUBJECTS = ["property.*", "user.*", "enquiry.*", "notification.*"]
DLQ_STREAM = "DLQ"
DLQ_PREFIX = "dlq"


class EventEnvelope(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str
    event_version: int = 1
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str
    producer: str
    payload: dict[str, Any]


def new_event(event_type: str, payload: dict[str, Any], *, producer: str, version: int = 1) -> EventEnvelope:
    correlation = correlation_id_var.get()
    if correlation == "-":
        correlation = uuid.uuid4().hex
    return EventEnvelope(
        event_type=event_type, event_version=version, correlation_id=correlation, producer=producer, payload=payload
    )
