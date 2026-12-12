import dataclasses
import hashlib
import json
import logging
import math
import time
import uuid
from decimal import Decimal

from estateiq_common.cache import RedisCache
from estateiq_common.errors import AppError, ForbiddenError, NotFoundError
from estateiq_common.events import new_event
from estateiq_common.messaging import EventBus
from estateiq_common.outbox import enqueue_event
from estateiq_common.security import CurrentUser
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import (
    PUBLICLY_VIEWABLE,
    LlmUsage,
    PriceHistory,
    Property,
    PropertyImage,
    PropertyOutbox,
)
from app.places import Place, PlaceIndex
from app.repository import PropertyRepository, SearchParams
from app.schemas import (
    LlmUsageStats,
    PropertyCreate,
    PropertyDetail,
    PropertyPage,
    PropertyStats,
    PropertySummary,
    PropertyUpdate,
    StatusCount,
    UsageDay,
)
from app.storage import StorageBackend, validate_image

log = logging.getLogger("property-service")
PRODUCER = "property-service"
MAX_IMAGES = 12


def _event_payload(prop: Property, **extra) -> dict:
    return {
        "property_id": str(prop.id),
        "title": prop.title,
        "listing_type": prop.listing_type,
        "status": prop.status,
        "price": str(prop.price),
        "locality_id": str(prop.locality_id),
        "agent_id": str(prop.agent_id),
        **extra,
    }


def ensure_can_modify(user: CurrentUser, prop: Property) -> None:
    if not (user.is_admin or prop.agent_id == user.id):
        raise ForbiddenError("You can only modify your own listings")


_PLACES: dict[str, tuple[float, PlaceIndex]] = {}


class PropertyService:
    def __init__(
        self,
        session: AsyncSession,
        cache: RedisCache,
        settings: Settings,
        storage: StorageBackend,
        bus: EventBus | None = None,
    ) -> None:
        self.session = session
        self.repo = PropertyRepository(session)
        self.cache = cache
        self.settings = settings
        self.storage = storage
        self.bus = bus

    # ---- reads -------------------------------------------------------------------------------
    async def place_index(self) -> PlaceIndex:
        now = time.monotonic()
        cached = _PLACES.get("index")
        if cached is None or now - cached[0] > 60:
            rows = await self.repo.list_localities()
            cached = _PLACES["index"] = (now, PlaceIndex([Place(r.name, r.slug, r.state) for r in rows]))
        return cached[1]

    async def search(self, params: SearchParams, *, cacheable: bool = True) -> PropertyPage:
        unknown: list[str] = []
        if params.localities:
            resolved = (await self.place_index()).resolve(params.localities)
            unknown = resolved.unknown
            blank = not resolved.slugs and not resolved.unknown  # only empty values: no location filter at all
            params = dataclasses.replace(params, localities=resolved.slugs, no_match=not resolved.slugs and not blank)
        key = None
        if cacheable:
            key = (
                "search:"
                + hashlib.sha256(json.dumps(params.__dict__, default=str, sort_keys=True).encode()).hexdigest()
            )
            if (cached := await self.cache.get(key)) is not None:
                return PropertyPage.model_validate(cached)
        rows, total, next_cursor = await self.repo.search(params)
        page = PropertyPage(
            items=[PropertySummary.model_validate(r) for r in rows],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=max(1, math.ceil(total / params.page_size)),
            next_cursor=next_cursor,
            unknown_localities=unknown,
        )
        if key:
            await self.cache.set(key, page.model_dump(mode="json"), self.settings.search_cache_ttl)
        return page

    async def nearby(self, lat: float, lon: float, radius_m: int, limit: int, listing_type: str | None):
        rows = await self.repo.nearby(lat, lon, radius_m, limit, listing_type)
        items = []
        for prop, distance in rows:
            summary = PropertySummary.model_validate(prop)
            summary.distance_m = round(distance, 1)
            items.append(summary)
        return items

    async def get_detail(self, property_id: uuid.UUID, user: CurrentUser | None) -> PropertyDetail:
        key = f"detail:{property_id}"
        if (cached := await self.cache.get(key, versioned=False)) is not None:
            return PropertyDetail.model_validate(cached)
        prop = await self.repo.get_detail(property_id)
        if prop is None:
            raise NotFoundError("Property not found")
        detail = PropertyDetail.model_validate(prop)
        if prop.status in PUBLICLY_VIEWABLE:
            await self.cache.set(key, detail.model_dump(mode="json"), self.settings.detail_cache_ttl, versioned=False)
        elif not (user and (user.is_admin or user.id == prop.agent_id)):
            raise NotFoundError("Property not found")
        if self.bus:
            try:
                await self.bus.publish_transient("analytics.property.viewed", {"property_id": str(property_id)})
            except Exception:  # noqa: BLE001 - view counting is best effort
                pass
        return detail

    async def compare(self, ids: list[uuid.UUID]) -> list[PropertyDetail]:
        if not 2 <= len(ids) <= 4:
            raise AppError("Select between 2 and 4 properties to compare", code="invalid_comparison")
        return [PropertyDetail.model_validate(p) for p in await self.repo.get_many_detail(ids)]

    # ---- writes ------------------------------------------------------------------------------
    async def create(self, data: PropertyCreate, user: CurrentUser) -> PropertyDetail:
        if await self.repo.locality(data.locality_id) is None:
            raise AppError("Unknown locality", code="invalid_locality")
        amenities = await self.repo.amenities_by_ids(data.amenity_ids)
        if len(amenities) != len(set(data.amenity_ids)):
            raise AppError("Unknown amenity", code="invalid_amenity")
        fields = data.model_dump(exclude={"amenity_ids", "agent_name"})
        prop = Property(
            id=uuid.uuid4(),
            agent_id=user.id,
            agent_name=data.agent_name or user.name or user.email.split("@")[0],
            **fields,
        )
        prop.amenities = amenities
        prop.images = []
        prop.price_history = [PriceHistory(price=data.price, changed_by=user.id)]
        self.session.add(prop)
        enqueue_event(
            self.session, PropertyOutbox, new_event("property.created", _event_payload(prop), producer=PRODUCER)
        )
        await self.session.commit()
        await self.cache.invalidate_all_versioned()
        return await self._reload(prop.id)

    async def update(self, property_id: uuid.UUID, data: PropertyUpdate, user: CurrentUser) -> PropertyDetail:
        prop = await self.repo.get_detail(property_id)
        if prop is None:
            raise NotFoundError("Property not found")
        ensure_can_modify(user, prop)
        changes = data.model_dump(exclude_unset=True, exclude={"amenity_ids"})
        if "locality_id" in changes and await self.repo.locality(changes["locality_id"]) is None:
            raise AppError("Unknown locality", code="invalid_locality")
        old_price = prop.price
        changed = [k for k, v in changes.items() if getattr(prop, k) != v]
        for key, value in changes.items():
            setattr(prop, key, value)
        if data.amenity_ids is not None:
            amenities = await self.repo.amenities_by_ids(data.amenity_ids)
            if len(amenities) != len(set(data.amenity_ids)):
                raise AppError("Unknown amenity", code="invalid_amenity")
            prop.amenities = amenities
            changed.append("amenities")
        if "price" in changes and Decimal(changes["price"]) != old_price:
            prop.price_history.append(PriceHistory(price=prop.price, changed_by=user.id))
        enqueue_event(
            self.session,
            PropertyOutbox,
            new_event(
                "property.updated",
                _event_payload(prop, changed_fields=changed, previous_price=str(old_price)),
                producer=PRODUCER,
            ),
        )
        await self.session.commit()
        await self._invalidate(property_id)
        return await self._reload(property_id)

    async def delete(self, property_id: uuid.UUID, user: CurrentUser) -> None:
        prop = await self.repo.get_detail(property_id)
        if prop is None:
            raise NotFoundError("Property not found")
        ensure_can_modify(user, prop)
        keys = [i.storage_key for i in prop.images if i.storage_key]
        payload = _event_payload(prop)
        await self.session.delete(prop)
        enqueue_event(self.session, PropertyOutbox, new_event("property.deleted", payload, producer=PRODUCER))
        await self.session.commit()
        await self._invalidate(property_id)
        for key in keys:
            try:
                await self.storage.delete(key)
            except Exception as exc:  # noqa: BLE001
                log.warning("image cleanup failed", extra={"key": key, "error": str(exc)})

    async def add_image(
        self, property_id: uuid.UUID, data: bytes, content_type: str | None, alt: str, user: CurrentUser
    ):
        prop = await self.repo.get_detail(property_id)
        if prop is None:
            raise NotFoundError("Property not found")
        ensure_can_modify(user, prop)
        if len(prop.images) >= MAX_IMAGES:
            raise AppError(f"A listing can have at most {MAX_IMAGES} images", code="too_many_images")
        detected, ext = validate_image(data, content_type, self.settings.max_upload_bytes)
        key = f"properties/{property_id}/{uuid.uuid4().hex}.{ext}"
        url = await self.storage.save(key, data, detected)
        image = PropertyImage(
            property_id=property_id,
            url=url,
            storage_key=key,
            alt_text=alt[:200],
            position=len(prop.images),
            is_primary=not prop.images,
            content_type=detected,
            size_bytes=len(data),
        )
        self.session.add(image)
        await self.session.commit()
        await self._invalidate(property_id)
        return image

    async def delete_image(self, property_id: uuid.UUID, image_id: uuid.UUID, user: CurrentUser) -> None:
        prop = await self.repo.get_detail(property_id)
        if prop is None:
            raise NotFoundError("Property not found")
        ensure_can_modify(user, prop)
        image = next((i for i in prop.images if i.id == image_id), None)
        if image is None:
            raise NotFoundError("Image not found")
        await self.repo.delete_image(image_id)
        remaining = [i for i in prop.images if i.id != image_id]
        if image.is_primary and remaining:
            remaining[0].is_primary = True
        await self.session.commit()
        await self._invalidate(property_id)
        if image.storage_key:
            await self.storage.delete(image.storage_key)

    # ---- admin analytics ---------------------------------------------------------------------
    async def stats(self, user: CurrentUser) -> PropertyStats:
        scope = [] if user.is_admin else [Property.agent_id == user.id]
        by_status = await self.repo.count_by(Property.status, *scope)
        by_listing = await self.repo.count_by(Property.listing_type, *scope)

        async def avg(listing: str) -> Decimal | None:
            stmt = select(func.avg(Property.price)).where(
                Property.listing_type == listing, Property.status == "ACTIVE", *scope
            )
            value = (await self.session.execute(stmt)).scalar_one()
            return round(Decimal(value), 2) if value is not None else None

        from app.models import Locality

        locs = await self.session.execute(
            select(Locality.name, func.count())
            .join(Property, Property.locality_id == Locality.id)
            .where(Property.status == "ACTIVE", *scope)
            .group_by(Locality.name)
            .order_by(func.count().desc())
            .limit(6)
        )
        return PropertyStats(
            total=sum(c for _, c in by_status),
            by_status=[StatusCount(status=k, count=v) for k, v in by_status],
            by_listing_type=[StatusCount(status=k, count=v) for k, v in by_listing],
            avg_sale_price=await avg("SALE"),
            avg_monthly_rent=await avg("RENT"),
            top_localities=[StatusCount(status=n, count=c) for n, c in locs.all()],
        )

    async def llm_usage(self, configured: bool) -> LlmUsageStats:
        totals = (
            await self.session.execute(
                select(
                    func.count(),
                    func.count().filter(LlmUsage.outcome == "ok"),
                    func.coalesce(func.sum(LlmUsage.prompt_tokens), 0),
                    func.coalesce(func.sum(LlmUsage.completion_tokens), 0),
                    func.coalesce(func.sum(LlmUsage.total_tokens), 0),
                    func.coalesce(func.avg(LlmUsage.latency_ms), 0),
                )
            )
        ).one()
        day = func.to_char(func.date_trunc("day", LlmUsage.created_at), "YYYY-MM-DD")
        daily = (
            await self.session.execute(
                select(day, func.count(), func.coalesce(func.sum(LlmUsage.total_tokens), 0))
                .where(LlmUsage.created_at >= func.now() - func.make_interval(0, 0, 0, 14))
                .group_by(day)
                .order_by(day)
            )
        ).all()
        total, ok, prompt, completion, tokens, latency = totals
        return LlmUsageStats(
            model=self.settings.xai_model,
            configured=configured,
            total_requests=total,
            model_requests=ok,
            fallback_requests=total - ok,
            prompt_tokens=int(prompt),
            completion_tokens=int(completion),
            total_tokens=int(tokens),
            avg_latency_ms=int(latency),
            daily=[UsageDay(day=d, requests=r, tokens=int(t)) for d, r, t in daily],
        )

    # ---- helpers -----------------------------------------------------------------------------
    async def _reload(self, property_id: uuid.UUID) -> PropertyDetail:
        self.session.expire_all()
        prop = await self.repo.get_detail(property_id)
        return PropertyDetail.model_validate(prop)

    async def _invalidate(self, property_id: uuid.UUID) -> None:
        await self.cache.delete(f"detail:{property_id}")
        await self.cache.invalidate_all_versioned()
