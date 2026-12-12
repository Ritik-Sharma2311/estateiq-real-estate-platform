import uuid
from datetime import datetime

from estateiq_common.db import TYPE_MAP, OutboxMixin
from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func

STATUSES = ("PENDING", "CONTACTED", "SCHEDULED", "COMPLETED", "CANCELLED")
OPEN_STATUSES = ("PENDING", "CONTACTED", "SCHEDULED")
TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"CONTACTED", "SCHEDULED", "CANCELLED"},
    "CONTACTED": {"SCHEDULED", "COMPLETED", "CANCELLED"},
    "SCHEDULED": {"COMPLETED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


class Base(DeclarativeBase):
    type_annotation_map = TYPE_MAP


class Enquiry(Base):
    __tablename__ = "enquiries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(10), default="PROPERTY")
    consumer_id: Mapped[uuid.UUID | None]
    agent_id: Mapped[uuid.UUID | None]
    property_id: Mapped[uuid.UUID | None]
    property_title: Mapped[str | None] = mapped_column(String(200))
    property_locality: Mapped[str | None] = mapped_column(String(80))
    property_image_url: Mapped[str | None] = mapped_column(String(500))
    contact_name: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    preferred_contact: Mapped[str] = mapped_column(String(10), default="EMAIL")
    source: Mapped[str] = mapped_column(String(10), default="WEB")
    budget: Mapped[str | None] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    history: Mapped[list["StatusHistory"]] = relationship(
        order_by="StatusHistory.created_at", cascade="all, delete-orphan", lazy="raise"
    )
    appointments: Mapped[list["Appointment"]] = relationship(
        order_by="Appointment.scheduled_at", cascade="all, delete-orphan", lazy="raise"
    )

    __table_args__ = (
        Index(
            "uq_enquiries_open_per_consumer_property",
            "consumer_id",
            "property_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING','CONTACTED','SCHEDULED') AND property_id IS NOT NULL"),
        ),
    )


class StatusHistory(Base):
    __tablename__ = "enquiry_status_history"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    enquiry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enquiries.id", ondelete="CASCADE"))
    from_status: Mapped[str | None] = mapped_column(String(12))
    to_status: Mapped[str] = mapped_column(String(12))
    changed_by: Mapped[uuid.UUID | None]
    note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    enquiry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enquiries.id", ondelete="CASCADE"))
    consumer_id: Mapped[uuid.UUID]
    agent_id: Mapped[uuid.UUID | None]
    scheduled_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(12), default="REQUESTED")
    notes: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class EnquiryOutbox(OutboxMixin, Base):
    __tablename__ = "enquiry_outbox"
