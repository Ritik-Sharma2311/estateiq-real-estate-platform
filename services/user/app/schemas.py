import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Role = Literal["CONSUMER", "AGENT", "ADMIN"]


def _check_password(value: str) -> str:
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise ValueError("Password must contain at least one letter and one number")
    return value


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 \-]{7,18}$")

    _pw = field_validator("password")(_check_password)

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    full_name: str
    phone: str | None
    city: str | None
    about: str | None
    created_at: datetime

    @classmethod
    def from_user(cls, user) -> "UserOut":
        p = user.profile
        return cls(
            id=user.id,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            full_name=p.full_name,
            phone=p.phone,
            city=p.city,
            about=p.about,
            created_at=user.created_at,
        )


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 \-]{7,18}$")
    city: str | None = Field(default=None, max_length=80)
    about: str | None = Field(default=None, max_length=500)


class FavoriteOut(BaseModel):
    property_id: uuid.UUID
    created_at: datetime


class AdminUserUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: Role = "AGENT"

    _pw = field_validator("password")(_check_password)


class UserPage(BaseModel):
    items: list[UserOut]
    total: int
    page: int
    page_size: int


class UserStats(BaseModel):
    total: int
    consumers: int
    agents: int
    admins: int
    active: int
