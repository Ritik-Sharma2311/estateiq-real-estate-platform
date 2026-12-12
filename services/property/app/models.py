import uuid
from datetime import datetime
from decimal import Decimal

from estateiq_common.db import TYPE_MAP, OutboxMixin, ProcessedEventMixin
from sqlalchemy import Boolean, Column, Computed, ForeignKey, Index, Integer, Numeric, String, Table, Text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db_types import Geography

PROPERTY_TYPES = ("APARTMENT", "VILLA", "INDEPENDENT_HOUSE", "BUILDER_FLOOR", "PLOT", "STUDIO")
LISTING_TYPES = ("SALE", "RENT")
FURNISHING = ("UNFURNISHED", "SEMI_FURNISHED", "FURNISHED")
STATUSES = ("DRAFT", "ACTIVE", "UNDER_OFFER", "SOLD", "RENTED", "ARCHIVED")
PUBLIC_STATUSES = ("ACTIVE", "UNDER_OFFER")
PUBLICLY_VIEWABLE = ("ACTIVE", "UNDER_OFFER", "SOLD", "RENTED")


class Base(DeclarativeBase):
    type_annotation_map = TYPE_MAP


class Locality(Base):
    __tablename__ = "localities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    city: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(80))
    latitude: Mapped[float]
    longitude: Mapped[float]


class Amenity(Base):
    __tablename__ = "amenities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    icon: Mapped[str | None] = mapped_column(String(40))


property_amenities = Table(
    "property_amenities",
    Base.metadata,
    Column("property_id", ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True),
    Column("amenity_id", ForeignKey("amenities.id", ondelete="CASCADE"), primary_key=True),
)


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    property_type: Mapped[str] = mapped_column(String(30))
    listing_type: Mapped[str] = mapped_column(String(10))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    area_sqft: Mapped[int] = mapped_column(Integer)
    bedrooms: Mapped[int] = mapped_column(Integer)
    bathrooms: Mapped[int] = mapped_column(Integer)
    furnishing_status: Mapped[str] = mapped_column(String(20), default="UNFURNISHED")
    locality_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("localities.id"))
    address: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float]
    longitude: Mapped[float]
    location = mapped_column(
        Geography,
        Computed("ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography", persisted=True),
    )
    search_vector = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(address,''))",
            persisted=True,
        ),
    )
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    agent_id: Mapped[uuid.UUID]
    agent_name: Mapped[str] = mapped_column(String(120))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    favorite_count: Mapped[int] = mapped_column(Integer, default=0)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    locality: Mapped[Locality] = relationship(lazy="raise")
    images: Mapped[list["PropertyImage"]] = relationship(
        order_by="PropertyImage.position", cascade="all, delete-orphan", lazy="raise"
    )
    amenities: Mapped[list[Amenity]] = relationship(secondary=property_amenities, order_by=Amenity.name, lazy="raise")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        order_by="PriceHistory.changed_at", cascade="all, delete-orphan", lazy="raise"
    )

    __table_args__ = (Index("ix_properties_created", "created_at"),)


class PropertyImage(Base):
    __tablename__ = "property_images"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(String(500))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    alt_text: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    content_type: Mapped[str | None] = mapped_column(String(50))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PriceHistory(Base):
    __tablename__ = "property_price_history"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    changed_by: Mapped[uuid.UUID | None]
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PropertyOutbox(OutboxMixin, Base):
    __tablename__ = "property_outbox"


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "processed_events"


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    feature: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(60))
    outcome: Mapped[str] = mapped_column(String(20))  # ok | fallback
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AgentCall(Base):
    """One conversation with the Maya sales assistant (a voice call or a text chat)."""

    __tablename__ = "agent_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    channel: Mapped[str] = mapped_column(String(10), default="CHAT")  # VOICE | CHAT
    status: Mapped[str] = mapped_column(String(10), default="ACTIVE")  # ACTIVE | ENDED
    state: Mapped[dict] = mapped_column(JSONB, default=dict)
    transcript: Mapped[list] = mapped_column(JSONB, default=list)
    handoff: Mapped[bool] = mapped_column(Boolean, default=False)
    handoff_reason: Mapped[str | None] = mapped_column(String(200))
    handoff_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    caller_name: Mapped[str | None] = mapped_column(String(120))
    caller_phone: Mapped[str | None] = mapped_column(String(20))
    lead_enquiry_id: Mapped[uuid.UUID | None]
    turns: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]


class KnowledgeGap(Base):
    """A question Maya could not answer from the inventory, so a human can fill the gap."""

    __tablename__ = "knowledge_gaps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    call_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_calls.id", ondelete="SET NULL"))
    question: Mapped[str] = mapped_column(String(500))
    reason: Mapped[str] = mapped_column(String(30))  # no_results | not_in_listing | unclear
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
