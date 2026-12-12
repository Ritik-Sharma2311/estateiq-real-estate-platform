import logging
import uuid
from datetime import UTC, datetime, timedelta

from estateiq_common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from estateiq_common.events import new_event
from estateiq_common.outbox import enqueue_event
from estateiq_common.security import CurrentUser
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.clients import PropertyClient
from app.copilot import score_lead
from app.models import OPEN_STATUSES, TRANSITIONS, Appointment, Enquiry, EnquiryOutbox, StatusHistory
from app.schemas import (
    AppointmentCreate,
    AppointmentUpdate,
    ContactCreate,
    CopilotOut,
    DayCount,
    EnquiryCreate,
    EnquiryStats,
    GuestEnquiryCreate,
    LeadScoreOut,
    StatusCount,
)

log = logging.getLogger("enquiry-service")
PRODUCER = "enquiry-service"


class EnquiryService:
    def __init__(self, session: AsyncSession, properties: PropertyClient) -> None:
        self.session = session
        self.properties = properties

    # ---- access control -------------------------------------------------------------------------
    @staticmethod
    def _can_view(user: CurrentUser, enquiry: Enquiry) -> bool:
        if user.is_admin:
            return True
        if user.role == "AGENT":
            return enquiry.agent_id == user.id
        return enquiry.consumer_id == user.id

    def _scope(self, stmt, user: CurrentUser):
        if user.is_admin:
            return stmt
        column = Enquiry.agent_id if user.role == "AGENT" else Enquiry.consumer_id
        return stmt.where(column == user.id)

    async def _load(self, enquiry_id: uuid.UUID, user: CurrentUser, *, lock: bool = False) -> Enquiry:
        stmt = (
            select(Enquiry)
            .where(Enquiry.id == enquiry_id)
            .options(selectinload(Enquiry.history), selectinload(Enquiry.appointments))
        )
        if lock:
            stmt = stmt.with_for_update(of=Enquiry)
        enquiry = (await self.session.execute(stmt)).scalar_one_or_none()
        if enquiry is None or not self._can_view(user, enquiry):
            raise NotFoundError("Enquiry not found")  # 404 for both, never reveal other users' records
        return enquiry

    # ---- enquiries ------------------------------------------------------------------------------
    async def create(self, data: EnquiryCreate, user: CurrentUser) -> Enquiry:
        if user.role != "CONSUMER":
            raise ForbiddenError("Only consumer accounts can submit property enquiries")
        snap = await self.properties.snapshot(data.property_id)
        enquiry = Enquiry(
            id=uuid.uuid4(),
            kind="PROPERTY",
            consumer_id=user.id,
            agent_id=snap.agent_id,
            property_id=snap.id,
            property_title=snap.title,
            property_locality=snap.locality,
            property_image_url=snap.image_url,
            contact_name=user.name or user.email.split("@")[0],
            contact_email=user.email,
            contact_phone=data.phone,
            preferred_contact=data.preferred_contact,
            message=data.message.strip(),
            status="PENDING",
        )
        enquiry.history = [
            StatusHistory(from_status=None, to_status="PENDING", changed_by=user.id, note="Enquiry submitted")
        ]
        enquiry.appointments = []
        self.session.add(enquiry)
        enqueue_event(
            self.session,
            EnquiryOutbox,
            new_event(
                "enquiry.created",
                {
                    "enquiry_id": str(enquiry.id),
                    "property_id": str(snap.id),
                    "consumer_id": str(user.id),
                    "agent_id": str(snap.agent_id),
                },
                producer=PRODUCER,
            ),
        )
        self._notify(
            snap.agent_id,
            None,
            "enquiry.received",
            f"New enquiry: {snap.title}",
            f"{enquiry.contact_name} asked about this property.",
            enquiry.id,
            ["in_app"],
        )
        self._notify(
            user.id,
            user.email,
            "enquiry.confirmed",
            "We received your enquiry",
            f"Your enquiry about {snap.title} was sent to the listing agent.",
            enquiry.id,
            ["in_app", "email"],
        )
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("You already have an open enquiry for this property", code="duplicate_enquiry") from exc
        return await self._load(enquiry.id, user)

    async def create_guest(self, data: GuestEnquiryCreate) -> Enquiry:
        """No account: the lead is identified by phone. Asking twice about the same listing returns the open one."""
        phone = data.phone.strip()
        snap = await self.properties.snapshot(data.property_id) if data.property_id else None
        if snap:
            existing = (
                (
                    await self.session.execute(
                        select(Enquiry).where(
                            Enquiry.contact_phone == phone,
                            Enquiry.property_id == snap.id,
                            Enquiry.status.in_(OPEN_STATUSES),
                        )
                    )
                )
                .scalars()
                .first()
            )
            if existing:
                return existing
        default_message = (
            f"I'm interested in {snap.title}. Please call me back."
            if snap
            else "Please call me back about your listings."
        )
        enquiry = Enquiry(
            id=uuid.uuid4(),
            kind="PROPERTY" if snap else "GENERAL",
            agent_id=snap.agent_id if snap else None,
            property_id=snap.id if snap else None,
            property_title=snap.title if snap else None,
            property_locality=snap.locality if snap else None,
            property_image_url=snap.image_url if snap else None,
            contact_name=data.name.strip(),
            contact_phone=phone,
            preferred_contact="PHONE",
            source=data.source,
            budget=data.budget,
            message=(data.message or default_message).strip(),
        )
        enquiry.history = [
            StatusHistory(from_status=None, to_status="PENDING", note=f"Enquiry via {data.source.lower()}")
        ]
        enquiry.appointments = []
        self.session.add(enquiry)
        enqueue_event(
            self.session,
            EnquiryOutbox,
            new_event(
                "enquiry.created",
                {"enquiry_id": str(enquiry.id), "kind": enquiry.kind, "source": data.source},
                producer=PRODUCER,
            ),
        )
        if snap:
            self._notify(
                snap.agent_id,
                None,
                "enquiry.received",
                f"New enquiry: {snap.title}",
                f"{enquiry.contact_name} ({data.source.lower()}) asked about this property.",
                enquiry.id,
                ["in_app"],
            )
        await self.session.commit()
        return enquiry

    async def create_contact(self, data: ContactCreate) -> Enquiry:
        enquiry = Enquiry(
            id=uuid.uuid4(),
            kind="GENERAL",
            contact_name=data.name.strip(),
            contact_email=str(data.email),
            contact_phone=data.phone,
            message=data.message.strip(),
        )
        enquiry.history = [StatusHistory(from_status=None, to_status="PENDING", note="Contact form submitted")]
        enquiry.appointments = []
        self.session.add(enquiry)
        enqueue_event(
            self.session,
            EnquiryOutbox,
            new_event("enquiry.created", {"enquiry_id": str(enquiry.id), "kind": "GENERAL"}, producer=PRODUCER),
        )
        await self.session.commit()
        return enquiry

    async def list_enquiries(self, user: CurrentUser, status: str | None, kind: str | None, page: int, page_size: int):
        stmt = self._scope(select(Enquiry), user)
        if status:
            stmt = stmt.where(Enquiry.status == status)
        if kind:
            stmt = stmt.where(Enquiry.kind == kind)
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.session.execute(
                stmt.order_by(Enquiry.created_at.desc(), Enquiry.id).offset((page - 1) * page_size).limit(page_size)
            )
        ).scalars()
        return list(rows), total

    async def get(self, enquiry_id: uuid.UUID, user: CurrentUser) -> Enquiry:
        return await self._load(enquiry_id, user)

    async def copilot(self, enquiry_id: uuid.UUID, user: CurrentUser, authorization: str | None) -> CopilotOut:
        if user.role not in ("AGENT", "ADMIN"):
            raise ForbiddenError("The copilot is for agents")
        enquiry = await self._load(enquiry_id, user)
        lead = score_lead(
            enquiry.message,
            has_phone=bool(enquiry.contact_phone),
            prefers_phone=enquiry.preferred_contact == "PHONE",
            has_appointment=bool(enquiry.appointments),
        )
        assist = await self.properties.assist(
            {
                "property_id": str(enquiry.property_id) if enquiry.property_id else None,
                "buyer_name": enquiry.contact_name,
                "message": enquiry.message,
                "preferred_contact": enquiry.preferred_contact,
                "lead_level": lead.level,
                "signals": lead.reasons,
            },
            authorization,
        )
        return CopilotOut(
            lead=LeadScoreOut(score=lead.score, level=lead.level, reasons=lead.reasons),
            summary=assist["summary"] if assist else None,
            suggested_reply=assist["suggested_reply"] if assist else None,
            source=assist["source"] if assist else "unavailable",
        )

    async def update_status(self, enquiry_id: uuid.UUID, target: str, note: str | None, user: CurrentUser) -> Enquiry:
        enquiry = await self._load(enquiry_id, user, lock=True)
        is_owner_consumer = user.role == "CONSUMER"
        if is_owner_consumer and target != "CANCELLED":
            raise ForbiddenError("Consumers can only cancel their own enquiries")
        if target not in TRANSITIONS[enquiry.status]:
            raise AppError(
                f"Cannot move an enquiry from {enquiry.status} to {target}",
                code="invalid_transition",
                details={"allowed": sorted(TRANSITIONS[enquiry.status])},
            )
        previous = enquiry.status
        self._apply_status(enquiry, target, note, user.id)
        enqueue_event(
            self.session,
            EnquiryOutbox,
            new_event(
                "enquiry.status_updated",
                {"enquiry_id": str(enquiry.id), "from": previous, "to": target, "changed_by": str(user.id)},
                producer=PRODUCER,
            ),
        )
        if enquiry.kind == "PROPERTY":
            label = target.title()
            if is_owner_consumer and enquiry.agent_id:
                self._notify(
                    enquiry.agent_id,
                    None,
                    "enquiry.cancelled",
                    "Enquiry cancelled",
                    f"{enquiry.contact_name} cancelled their enquiry about {enquiry.property_title}.",
                    enquiry.id,
                    ["in_app"],
                )
            elif enquiry.consumer_id:
                self._notify(
                    enquiry.consumer_id,
                    enquiry.contact_email,
                    "enquiry.status",
                    f"Enquiry {label.lower()}",
                    f"Your enquiry about {enquiry.property_title} is now {label}.",
                    enquiry.id,
                    ["in_app", "email"],
                )
        await self.session.commit()
        return await self._load(enquiry_id, user)

    def _apply_status(self, enquiry: Enquiry, target: str, note: str | None, actor: uuid.UUID) -> None:
        enquiry.history.append(StatusHistory(from_status=enquiry.status, to_status=target, changed_by=actor, note=note))
        enquiry.status = target

    async def stats(self, user: CurrentUser) -> EnquiryStats:
        base = self._scope(select(Enquiry.status, func.count()), user).group_by(Enquiry.status)
        by_status = (await self.session.execute(base)).all()
        day = func.to_char(func.date_trunc("day", Enquiry.created_at), "YYYY-MM-DD")
        since = datetime.now(UTC) - timedelta(days=14)
        daily = (
            await self.session.execute(
                self._scope(select(day, func.count()), user)
                .where(Enquiry.created_at >= since)
                .group_by(day)
                .order_by(day)
            )
        ).all()
        return EnquiryStats(
            total=sum(c for _, c in by_status),
            by_status=[StatusCount(status=s, count=c) for s, c in by_status],
            daily=[DayCount(day=d, count=c) for d, c in daily],
        )

    # ---- appointments ---------------------------------------------------------------------------
    async def request_appointment(
        self, enquiry_id: uuid.UUID, data: AppointmentCreate, user: CurrentUser
    ) -> Appointment:
        enquiry = await self._load(enquiry_id, user)
        if enquiry.consumer_id != user.id:
            raise ForbiddenError("Only the enquiring consumer can request a viewing")
        if enquiry.status not in OPEN_STATUSES:
            raise AppError("This enquiry is closed", code="enquiry_closed")
        appointment = Appointment(
            enquiry_id=enquiry.id,
            consumer_id=user.id,
            agent_id=enquiry.agent_id,
            scheduled_at=data.scheduled_at,
            notes=data.notes,
        )
        self.session.add(appointment)
        if enquiry.agent_id:
            self._notify(
                enquiry.agent_id,
                None,
                "appointment.requested",
                "Viewing requested",
                f"{enquiry.contact_name} requested a viewing of {enquiry.property_title} on "
                f"{data.scheduled_at:%d %b %Y, %H:%M} UTC.",
                enquiry.id,
                ["in_app"],
            )
        await self.session.commit()
        return appointment

    async def list_appointments(self, user: CurrentUser) -> list[tuple[Appointment, Enquiry]]:
        stmt = select(Appointment, Enquiry).join(Enquiry, Enquiry.id == Appointment.enquiry_id)
        if user.role == "CONSUMER":
            stmt = stmt.where(Appointment.consumer_id == user.id)
        elif user.role == "AGENT":
            stmt = stmt.where(Appointment.agent_id == user.id)
        rows = await self.session.execute(stmt.order_by(Appointment.scheduled_at.desc()).limit(200))
        return [(a, e) for a, e in rows.all()]

    async def update_appointment(
        self, appointment_id: uuid.UUID, data: AppointmentUpdate, user: CurrentUser
    ) -> Appointment:
        appointment = (
            await self.session.execute(select(Appointment).where(Appointment.id == appointment_id).with_for_update())
        ).scalar_one_or_none()
        if appointment is None:
            raise NotFoundError("Appointment not found")
        enquiry = await self._load(appointment.enquiry_id, user, lock=True)
        is_consumer = user.role == "CONSUMER"
        if is_consumer and data.status != "CANCELLED":
            raise ForbiddenError("Consumers can only cancel their own appointments")
        if appointment.status in ("CANCELLED", "COMPLETED"):
            raise AppError("This appointment is already closed", code="appointment_closed")
        appointment.status = data.status
        if data.status == "CONFIRMED" and "SCHEDULED" in TRANSITIONS[enquiry.status]:
            previous = enquiry.status
            self._apply_status(enquiry, "SCHEDULED", "Viewing confirmed", user.id)
            enqueue_event(
                self.session,
                EnquiryOutbox,
                new_event(
                    "enquiry.status_updated",
                    {"enquiry_id": str(enquiry.id), "from": previous, "to": "SCHEDULED", "changed_by": str(user.id)},
                    producer=PRODUCER,
                ),
            )
        if not is_consumer and enquiry.consumer_id:
            self._notify(
                enquiry.consumer_id,
                enquiry.contact_email,
                "appointment.status",
                f"Viewing {data.status.lower()}",
                f"Your viewing of {enquiry.property_title} on {appointment.scheduled_at:%d %b %Y, %H:%M} UTC "
                f"is {data.status.lower()}.",
                enquiry.id,
                ["in_app", "email"],
            )
        await self.session.commit()
        return appointment

    # ---- notifications --------------------------------------------------------------------------
    def _notify(self, user_id, email, kind, title, body, enquiry_id, channels) -> None:
        enqueue_event(
            self.session,
            EnquiryOutbox,
            new_event(
                "notification.requested",
                {
                    "recipient_user_id": str(user_id),
                    "recipient_email": email,
                    "type": kind,
                    "title": title,
                    "body": body,
                    "channels": channels,
                    "data": {"enquiry_id": str(enquiry_id)},
                },
                producer=PRODUCER,
            ),
        )
