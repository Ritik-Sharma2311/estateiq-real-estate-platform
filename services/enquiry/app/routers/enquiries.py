import uuid
from typing import Annotated

from estateiq_common.security import CurrentUser, current_user
from fastapi import APIRouter, Depends, Query, Request, status

from app.deps import ServiceDep
from app.schemas import (
    AppointmentCreate,
    AppointmentOut,
    AppointmentUpdate,
    AppointmentWithEnquiry,
    ContactCreate,
    CopilotOut,
    EnquiryCreate,
    EnquiryDetail,
    EnquiryOut,
    EnquiryPage,
    EnquiryStats,
    GuestEnquiryCreate,
    StatusUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["enquiries"])
Me = Annotated[CurrentUser, Depends(current_user)]


@router.post("/enquiries", response_model=EnquiryDetail, status_code=status.HTTP_201_CREATED)
async def create_enquiry(body: EnquiryCreate, service: ServiceDep, user: Me):
    return await service.create(body, user)


@router.post(
    "/enquiries/contact", response_model=EnquiryOut, status_code=status.HTTP_201_CREATED, summary="Public contact form"
)
async def contact(body: ContactCreate, service: ServiceDep):
    return await service.create_contact(body)


@router.post(
    "/enquiries/guest",
    response_model=EnquiryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Enquire without an account (name + phone)",
)
async def guest_enquiry(body: GuestEnquiryCreate, service: ServiceDep):
    return await service.create_guest(body)


@router.get("/enquiries", response_model=EnquiryPage)
async def list_enquiries(
    service: ServiceDep,
    user: Me,
    status_filter: Annotated[
        str | None, Query(alias="status", pattern="^(PENDING|CONTACTED|SCHEDULED|COMPLETED|CANCELLED)$")
    ] = None,
    kind: Annotated[str | None, Query(pattern="^(PROPERTY|GENERAL)$")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    items, total = await service.list_enquiries(user, status_filter, kind, page, page_size)
    return EnquiryPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/enquiries/stats", response_model=EnquiryStats)
async def stats(service: ServiceDep, user: Me):
    return await service.stats(user)


@router.get("/enquiries/{enquiry_id}", response_model=EnquiryDetail)
async def get_enquiry(enquiry_id: uuid.UUID, service: ServiceDep, user: Me):
    return await service.get(enquiry_id, user)


@router.post(
    "/enquiries/{enquiry_id}/copilot", response_model=CopilotOut, summary="Lead score, summary and reply draft"
)
async def copilot(enquiry_id: uuid.UUID, request: Request, service: ServiceDep, user: Me):
    return await service.copilot(enquiry_id, user, request.headers.get("authorization"))


@router.patch("/enquiries/{enquiry_id}/status", response_model=EnquiryDetail)
async def update_status(enquiry_id: uuid.UUID, body: StatusUpdate, service: ServiceDep, user: Me):
    return await service.update_status(enquiry_id, body.status, body.note, user)


@router.post("/enquiries/{enquiry_id}/appointments", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
async def request_appointment(enquiry_id: uuid.UUID, body: AppointmentCreate, service: ServiceDep, user: Me):
    return await service.request_appointment(enquiry_id, body, user)


@router.get("/appointments", response_model=list[AppointmentWithEnquiry])
async def list_appointments(service: ServiceDep, user: Me):
    rows = await service.list_appointments(user)
    return [
        AppointmentWithEnquiry(
            **AppointmentOut.model_validate(a).model_dump(),
            property_title=e.property_title,
            property_locality=e.property_locality,
            contact_name=e.contact_name,
        )
        for a, e in rows
    ]


@router.patch("/appointments/{appointment_id}", response_model=AppointmentOut)
async def update_appointment(appointment_id: uuid.UUID, body: AppointmentUpdate, service: ServiceDep, user: Me):
    return await service.update_appointment(appointment_id, body, user)
