import uuid
from datetime import UTC, datetime
from typing import Annotated

from estateiq_common.errors import NotFoundError
from estateiq_common.security import CurrentUser, current_user, require_roles
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, NotificationDelivery, NotificationPreference
from app.schemas import DeliveryOut, NotificationOut, NotificationPage, PreferencesOut, PreferencesUpdate

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])
Me = Annotated[CurrentUser, Depends(current_user)]


async def get_session(request: Request):
    async with request.app.state.sessionmaker() as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("", response_model=NotificationPage)
async def list_notifications(
    session: Session,
    user: Me,
    unread_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    base = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        base = base.where(Notification.is_read.is_(False))
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    unread = (
        await session.execute(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
    ).scalar_one()
    rows = (
        await session.execute(
            base.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars()
    return NotificationPage(items=list(rows), total=total, unread=unread, page=page, page_size=page_size)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def read_all(session: Session, user: Me):
    await session.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(UTC))
    )
    await session.commit()


@router.get("/preferences", response_model=PreferencesOut)
async def get_preferences(session: Session, user: Me):
    prefs = await session.get(NotificationPreference, user.id)
    return prefs or PreferencesOut(email_enabled=True, in_app_enabled=True)


@router.put("/preferences", response_model=PreferencesOut)
async def update_preferences(body: PreferencesUpdate, session: Session, user: Me):
    prefs = await session.get(NotificationPreference, user.id)
    if prefs is None:
        prefs = NotificationPreference(user_id=user.id, email_enabled=True, in_app_enabled=True)
        session.add(prefs)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(prefs, key, value)
    await session.commit()
    return prefs


@router.get("/admin/deliveries", response_model=list[DeliveryOut])
async def recent_deliveries(
    session: Session,
    _: Annotated[CurrentUser, Depends(require_roles("ADMIN"))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    rows = await session.execute(
        select(NotificationDelivery).order_by(NotificationDelivery.created_at.desc()).limit(limit)
    )
    return list(rows.scalars())


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: uuid.UUID, session: Session, user: Me):
    notification = (
        await session.execute(
            select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
        )
    ).scalar_one_or_none()
    if notification is None:
        raise NotFoundError("Notification not found")
    notification.is_read = True
    notification.read_at = datetime.now(UTC)
    await session.commit()
    return notification
