import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from estateiq_common.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    UnauthorizedError,
)
from estateiq_common.events import new_event
from estateiq_common.outbox import enqueue_event
from estateiq_common.security import create_access_token
from redis.asyncio import Redis
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import Favorite, RefreshToken, User, UserOutbox, UserProfile
from app.schemas import (
    AdminUserCreate,
    AdminUserUpdate,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
    UserPage,
    UserStats,
)

log = logging.getLogger("user-service")
PRODUCER = "user-service"
hasher = PasswordHasher()
_DUMMY_HASH = hasher.hash("timing-equalizer-password-1")
MAX_FAVORITES = 200


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class UserService:
    def __init__(self, session: AsyncSession, settings: Settings, redis: Redis | None = None) -> None:
        self.session = session
        self.settings = settings
        self.redis = redis

    # ---- authentication ------------------------------------------------------------------------
    async def register(self, data: RegisterRequest) -> TokenResponse:
        user = await self._create_user(data.email, data.password, data.full_name, "CONSUMER", data.phone)
        self.session.add(user)
        enqueue_event(
            self.session,
            UserOutbox,
            new_event(
                "user.registered",
                {"user_id": str(user.id), "email": user.email, "full_name": data.full_name, "role": user.role},
                producer=PRODUCER,
            ),
        )
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("An account with this email already exists", code="email_taken") from exc
        tokens = await self._issue_tokens(user)
        await self.session.commit()
        return tokens

    async def login(self, data: LoginRequest) -> TokenResponse:
        email = data.email.lower()
        await self._check_lock(email)
        user = (await self.session.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
        valid = self._verify(user.password_hash if user else _DUMMY_HASH, data.password)
        if not (user and valid and user.is_active):
            await self._register_failure(email)
            raise UnauthorizedError("Invalid email or password", code="invalid_credentials")
        await self._clear_failures(email)
        user.last_login_at = datetime.now(UTC)
        if hasher.check_needs_rehash(user.password_hash):
            user.password_hash = hasher.hash(data.password)
        tokens = await self._issue_tokens(user)
        await self.session.commit()
        return tokens

    async def refresh(self, raw_token: str) -> TokenResponse:
        token = (
            await self.session.execute(
                select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)).with_for_update()
            )
        ).scalar_one_or_none()
        if token is None:
            raise UnauthorizedError("Invalid refresh token", code="invalid_refresh_token")
        now = datetime.now(UTC)
        if token.revoked_at is not None:
            # A rotated-out token was presented again: treat the whole family as compromised.
            await self._revoke_family(token.family_id)
            await self.session.commit()
            log.warning("refresh token reuse detected", extra={"user_id": str(token.user_id)})
            raise UnauthorizedError("Refresh token has been revoked", code="token_reuse_detected")
        if token.expires_at <= now:
            raise UnauthorizedError("Refresh token expired", code="refresh_token_expired")
        user = await self._get_user(token.user_id)
        if not user.is_active:
            raise UnauthorizedError("Account disabled", code="account_disabled")
        replacement = await self._issue_tokens(user, family_id=token.family_id)
        token.revoked_at = now
        token.replaced_by = (
            await self.session.execute(
                select(RefreshToken.id).where(RefreshToken.token_hash == hash_token(replacement.refresh_token))
            )
        ).scalar_one()
        await self.session.commit()
        return replacement

    async def logout(self, raw_token: str) -> None:
        token = (
            await self.session.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        ).scalar_one_or_none()
        if token:
            await self._revoke_family(token.family_id)
            await self.session.commit()

    # ---- profile -------------------------------------------------------------------------------
    async def get_me(self, user_id: uuid.UUID) -> UserOut:
        return UserOut.from_user(await self._get_user(user_id))

    async def update_profile(self, user_id: uuid.UUID, data: ProfileUpdate) -> UserOut:
        user = await self._get_user(user_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(user.profile, key, value)
        await self.session.commit()
        return UserOut.from_user(user)

    # ---- favorites -----------------------------------------------------------------------------
    async def list_favorites(self, user_id: uuid.UUID) -> list[Favorite]:
        stmt = select(Favorite).where(Favorite.user_id == user_id).order_by(Favorite.created_at.desc())
        return list((await self.session.execute(stmt)).scalars())

    async def add_favorite(self, user_id: uuid.UUID, property_id: uuid.UUID) -> Favorite:
        existing = (
            await self.session.execute(
                select(Favorite).where(Favorite.user_id == user_id, Favorite.property_id == property_id)
            )
        ).scalar_one_or_none()
        if existing:
            return existing
        count = (
            await self.session.execute(select(func.count()).select_from(Favorite).where(Favorite.user_id == user_id))
        ).scalar_one()
        if count >= MAX_FAVORITES:
            raise AppError(f"You can save up to {MAX_FAVORITES} properties", code="favorites_limit")
        favorite = Favorite(user_id=user_id, property_id=property_id)
        self.session.add(favorite)
        enqueue_event(
            self.session,
            UserOutbox,
            new_event(
                "user.favorited_property",
                {"user_id": str(user_id), "property_id": str(property_id), "action": "added"},
                producer=PRODUCER,
            ),
        )
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            return (
                await self.session.execute(
                    select(Favorite).where(Favorite.user_id == user_id, Favorite.property_id == property_id)
                )
            ).scalar_one()
        return favorite

    async def remove_favorite(self, user_id: uuid.UUID, property_id: uuid.UUID) -> None:
        result = await self.session.execute(
            delete(Favorite).where(Favorite.user_id == user_id, Favorite.property_id == property_id)
        )
        if result.rowcount:
            enqueue_event(
                self.session,
                UserOutbox,
                new_event(
                    "user.favorited_property",
                    {"user_id": str(user_id), "property_id": str(property_id), "action": "removed"},
                    producer=PRODUCER,
                ),
            )
        await self.session.commit()

    # ---- administration ------------------------------------------------------------------------
    async def list_users(self, q: str | None, role: str | None, page: int, page_size: int) -> UserPage:
        stmt = select(User).join(UserProfile)
        if role:
            stmt = stmt.where(User.role == role)
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(UserProfile.full_name).like(like)))
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            (
                await self.session.execute(
                    stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
                )
            )
            .unique()
            .scalars()
        )
        return UserPage(items=[UserOut.from_user(u) for u in rows], total=total, page=page, page_size=page_size)

    async def admin_update(self, actor_id: uuid.UUID, user_id: uuid.UUID, data: AdminUserUpdate) -> UserOut:
        if actor_id == user_id:
            raise ForbiddenError("Administrators cannot change their own role or status", code="self_modification")
        user = await self._get_user(user_id)
        if data.role is not None:
            user.role = data.role
        if data.is_active is not None:
            user.is_active = data.is_active
            if not data.is_active:
                await self.session.execute(
                    RefreshToken.__table__.update()
                    .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(UTC))
                )
        await self.session.commit()
        return UserOut.from_user(user)

    async def admin_create(self, data: AdminUserCreate) -> UserOut:
        user = await self._create_user(data.email, data.password, data.full_name, data.role, None)
        self.session.add(user)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("An account with this email already exists", code="email_taken") from exc
        return UserOut.from_user(user)

    async def stats(self) -> UserStats:
        rows = dict((await self.session.execute(select(User.role, func.count()).group_by(User.role))).all())
        active = (await self.session.execute(select(func.count()).select_from(User).where(User.is_active))).scalar_one()
        return UserStats(
            total=sum(rows.values()),
            consumers=rows.get("CONSUMER", 0),
            agents=rows.get("AGENT", 0),
            admins=rows.get("ADMIN", 0),
            active=active,
        )

    # ---- internals -----------------------------------------------------------------------------
    async def _create_user(self, email: str, password: str, full_name: str, role: str, phone: str | None) -> User:
        user = User(id=uuid.uuid4(), email=email.lower(), password_hash=hasher.hash(password), role=role)
        user.profile = UserProfile(user_id=user.id, full_name=full_name, phone=phone)
        return user

    async def _get_user(self, user_id: uuid.UUID) -> User:
        user = (await self.session.execute(select(User).where(User.id == user_id))).unique().scalar_one_or_none()
        if user is None:
            raise NotFoundError("User not found")
        return user

    @staticmethod
    def _verify(stored_hash: str, password: str) -> bool:
        try:
            return hasher.verify(stored_hash, password)
        except (VerificationError, InvalidHashError):
            return False

    async def _issue_tokens(self, user: User, family_id: uuid.UUID | None = None) -> TokenResponse:
        raw = secrets.token_urlsafe(48)
        self.session.add(
            RefreshToken(
                id=uuid.uuid4(),
                user_id=user.id,
                family_id=family_id or uuid.uuid4(),
                token_hash=hash_token(raw),
                expires_at=datetime.now(UTC) + timedelta(days=self.settings.refresh_token_days),
            )
        )
        await self.session.flush()
        access = create_access_token(
            user.id,
            user.role,
            user.email,
            user.profile.full_name,
            secret=self.settings.jwt_secret,
            algorithm=self.settings.jwt_algorithm,
            ttl_minutes=self.settings.access_token_minutes,
        )
        return TokenResponse(
            access_token=access,
            refresh_token=raw,
            expires_in=self.settings.access_token_minutes * 60,
            user=UserOut.from_user(user),
        )

    async def _revoke_family(self, family_id: uuid.UUID) -> None:
        await self.session.execute(
            RefreshToken.__table__.update()
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )

    # Failed-login throttling lives in Redis (short-lived state); if Redis is down we fail open.
    def _lock_key(self, email: str) -> str:
        return f"eiq:user:login-failures:{hashlib.sha256(email.encode()).hexdigest()[:24]}"

    async def _check_lock(self, email: str) -> None:
        if not self.redis:
            return
        try:
            failures = int(await self.redis.get(self._lock_key(email)) or 0)
        except Exception as exc:  # noqa: BLE001
            log.error("login throttle read failed", extra={"error": str(exc)})
            return
        if failures >= self.settings.login_max_failures:
            raise RateLimitedError("Too many failed attempts. Try again later.", code="account_locked")

    async def _register_failure(self, email: str) -> None:
        if not self.redis:
            return
        try:
            key = self._lock_key(email)
            await self.redis.incr(key)
            await self.redis.expire(key, self.settings.login_lock_seconds)
        except Exception as exc:  # noqa: BLE001
            log.error("login throttle write failed", extra={"error": str(exc)})

    async def _clear_failures(self, email: str) -> None:
        if self.redis:
            try:
                await self.redis.delete(self._lock_key(email))
            except Exception:  # noqa: BLE001
                pass
