import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from estateiq_common.errors import ForbiddenError, UnauthorizedError

ROLES = ("CONSUMER", "AGENT", "ADMIN")
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    role: str
    email: str
    name: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"


def create_access_token(
    user_id: uuid.UUID, role: str, email: str, name: str = "", *, secret: str, algorithm: str, ttl_minutes: int
) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "name": name,
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
    }
    return jwt.encode(claims, secret, algorithm=algorithm)


def decode_access_token(token: str, *, secret: str, algorithm: str) -> CurrentUser:
    try:
        claims = jwt.decode(token, secret, algorithms=[algorithm], options={"require": ["exp", "sub"]})
        if claims.get("typ") != "access" or claims.get("role") not in ROLES:
            raise UnauthorizedError("Invalid token")
        return CurrentUser(
            id=uuid.UUID(claims["sub"]), role=claims["role"], email=claims.get("email", ""), name=claims.get("name", "")
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token expired", code="token_expired") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise UnauthorizedError("Invalid token") from exc


def optional_user(
    request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> CurrentUser | None:
    if creds is None:
        return None
    settings = request.app.state.settings
    return decode_access_token(creds.credentials, secret=settings.jwt_secret, algorithm=settings.jwt_algorithm)


def current_user(user: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise UnauthorizedError("Authentication required")
    return user


def require_roles(*roles: str):
    def checker(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise ForbiddenError("You do not have permission to perform this action")
        return user

    return checker
