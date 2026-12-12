import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Status = Literal["PENDING", "CONTACTED", "SCHEDULED", "COMPLETED", "CANCELLED"]
PHONE = r"^\+?[0-9 \-]{7,18}$"


class EnquiryCreate(BaseModel):
    property_id: uuid.UUID
    message: str = Field(min_length=10, max_length=1000)
    phone: str | None = Field(default=None, pattern=PHONE)
    preferred_contact: Literal["EMAIL", "PHONE"] = "EMAIL"


class GuestEnquiryCreate(BaseModel):
    """An enquiry from someone without an account: a name and a phone number are enough."""

    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(pattern=PHONE)
    property_id: uuid.UUID | None = None
    message: str | None = Field(default=None, max_length=1000)
    budget: str | None = Field(default=None, max_length=60)
    source: Literal["WEB", "WHATSAPP", "VOICE", "CHAT"] = "WEB"


class ContactCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, pattern=PHONE)
    message: str = Field(min_length=10, max_length=1000)


class StatusUpdate(BaseModel):
    status: Status
    note: str | None = Field(default=None, max_length=300)


class AppointmentCreate(BaseModel):
    scheduled_at: datetime
    notes: str | None = Field(default=None, max_length=300)

    @field_validator("scheduled_at")
    @classmethod
    def _future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        now = datetime.now(UTC)
        if v <= now + timedelta(hours=1):
            raise ValueError("Appointments must be at least one hour from now")
        if v > now + timedelta(days=90):
            raise ValueError("Appointments can be booked up to 90 days ahead")
        return v


class AppointmentUpdate(BaseModel):
    status: Literal["CONFIRMED", "CANCELLED", "COMPLETED"]


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: str | None
    to_status: str
    changed_by: uuid.UUID | None
    note: str | None
    created_at: datetime


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    enquiry_id: uuid.UUID
    scheduled_at: datetime
    status: str
    notes: str | None
    created_at: datetime


class EnquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    consumer_id: uuid.UUID | None
    agent_id: uuid.UUID | None
    property_id: uuid.UUID | None
    property_title: str | None
    property_locality: str | None
    property_image_url: str | None
    contact_name: str
    contact_email: str | None
    contact_phone: str | None
    preferred_contact: str
    source: str
    budget: str | None
    message: str
    status: Status
    created_at: datetime
    updated_at: datetime


class EnquiryDetail(EnquiryOut):
    history: list[HistoryOut]
    appointments: list[AppointmentOut]


class EnquiryPage(BaseModel):
    items: list[EnquiryOut]
    total: int
    page: int
    page_size: int


class AppointmentWithEnquiry(AppointmentOut):
    property_title: str | None
    property_locality: str | None
    contact_name: str


class StatusCount(BaseModel):
    status: str
    count: int


class DayCount(BaseModel):
    day: str
    count: int


class EnquiryStats(BaseModel):
    total: int
    by_status: list[StatusCount]
    daily: list[DayCount]


class LeadScoreOut(BaseModel):
    score: int
    level: Literal["hot", "warm", "cold"]
    reasons: list[str]


class CopilotOut(BaseModel):
    lead: LeadScoreOut
    summary: str | None
    suggested_reply: str | None
    source: Literal["model", "template", "unavailable"]
