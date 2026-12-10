import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    type: str
    title: str
    body: str
    data: dict
    is_read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread: int
    page: int
    page_size: int


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    email_enabled: bool
    in_app_enabled: bool


class PreferencesUpdate(BaseModel):
    email_enabled: bool | None = None
    in_app_enabled: bool | None = None


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    channel: str
    provider: str
    status: str
    attempts: int
    last_error: str | None
    created_at: datetime
