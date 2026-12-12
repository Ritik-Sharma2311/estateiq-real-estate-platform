import base64
import json
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import Select, and_, cast, delete, func, literal_column, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.db_types import Geography
from app.models import Amenity, Locality, Property, PropertyImage

SORTS = {
    "newest": (Property.created_at, "desc"),
    "price_asc": (Property.price, "asc"),
    "price_desc": (Property.price, "desc"),
    "area_desc": (Property.area_sqft, "desc"),
}


@dataclass
class SearchParams:
    q: str | None = None
    listing_type: str | None = None
    property_types: list[str] = field(default_factory=list)
    bedrooms: list[int] = field(default_factory=list)
    localities: list[str] = field(default_factory=list)
    furnishing: str | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_area: int | None = None
    max_area: int | None = None
    ids: list[uuid.UUID] = field(default_factory=list)
    statuses: list[str] = field(default_factory=lambda: ["ACTIVE", "UNDER_OFFER"])
    agent_id: uuid.UUID | None = None
    sort: str = "newest"
    page: int = 1
    page_size: int = 12
    cursor: str | None = None
    no_match: bool = False  # a requested place resolved to nothing: return no rows rather than ignoring it
    near_lat: float | None = None
    near_lon: float | None = None
    radius_m: int = 3000


def _point(lat: float, lon: float):
    return cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), Geography)


def _filters(p: SearchParams) -> list:
    conds = []
    if p.no_match:
        conds.append(literal_column("false"))
    if p.near_lat is not None and p.near_lon is not None:
        conds.append(func.ST_DWithin(literal_column("properties.location"), _point(p.near_lat, p.near_lon), p.radius_m))
    if p.statuses:
        conds.append(Property.status.in_(p.statuses))
    if p.listing_type:
        conds.append(Property.listing_type == p.listing_type)
    if p.property_types:
        conds.append(Property.property_type.in_(p.property_types))
    if p.bedrooms:
        exact = [b for b in p.bedrooms if b < 5]
        clause = [Property.bedrooms.in_(exact)] if exact else []
        if any(b >= 5 for b in p.bedrooms):
            clause.append(Property.bedrooms >= 5)
        conds.append(or_(*clause))
    if p.localities:
        conds.append(Property.locality_id.in_(select(Locality.id).where(Locality.slug.in_(p.localities))))
    if p.furnishing:
        conds.append(Property.furnishing_status == p.furnishing)
    if p.min_price is not None:
        conds.append(Property.price >= p.min_price)
    if p.max_price is not None:
        conds.append(Property.price <= p.max_price)
    if p.min_area is not None:
        conds.append(Property.area_sqft >= p.min_area)
    if p.max_area is not None:
        conds.append(Property.area_sqft <= p.max_area)
    if p.ids:
        conds.append(Property.id.in_(p.ids))
    if p.agent_id:
        conds.append(Property.agent_id == p.agent_id)
    if p.q:
        conds.append(Property.search_vector.op("@@")(func.websearch_to_tsquery("english", p.q)))
    return conds


def encode_cursor(sort: str, value, pid: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(json.dumps({"s": sort, "v": str(value), "i": str(pid)}).encode()).decode()


def decode_cursor(cursor: str, sort: str) -> tuple[str, uuid.UUID] | None:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        if data["s"] != sort:
            return None
        return data["v"], uuid.UUID(data["i"])
    except (ValueError, KeyError, TypeError):
        return None


def _with_relations(stmt: Select) -> Select:
    return stmt.options(joinedload(Property.locality), selectinload(Property.images))


class PropertyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(self, p: SearchParams) -> tuple[list[Property], int, str | None]:
        conds = _filters(p)
        total = (await self.session.execute(select(func.count()).select_from(Property).where(*conds))).scalar_one()

        sort_col, direction = SORTS.get(p.sort, SORTS["newest"])
        stmt = _with_relations(select(Property).where(*conds))
        use_cursor = p.cursor is not None and p.sort in SORTS
        if p.sort == "distance" and p.near_lat is not None and p.near_lon is not None:
            dist = func.ST_Distance(literal_column("properties.location"), _point(p.near_lat, p.near_lon))
            stmt = stmt.order_by(dist.asc(), Property.id.asc())
            use_cursor = False
        elif p.sort == "relevance" and p.q:
            rank = func.ts_rank_cd(Property.search_vector, func.websearch_to_tsquery("english", p.q))
            stmt = stmt.order_by(rank.desc(), Property.id.desc())
        else:
            order = (
                (sort_col.desc(), Property.id.desc()) if direction == "desc" else (sort_col.asc(), Property.id.asc())
            )
            stmt = stmt.order_by(*order)
            if use_cursor and (decoded := decode_cursor(p.cursor, p.sort)):
                raw, pid = decoded
                value = _coerce(sort_col, raw)
                pair, ref = tuple_(sort_col, Property.id), tuple_(value, pid)
                stmt = stmt.where(pair < ref if direction == "desc" else pair > ref)
            else:
                use_cursor = False
        if use_cursor:
            stmt = stmt.limit(p.page_size + 1)
        else:
            stmt = stmt.offset((p.page - 1) * p.page_size).limit(p.page_size + 1)
        rows = list((await self.session.execute(stmt)).unique().scalars())
        has_more = len(rows) > p.page_size
        rows = rows[: p.page_size]
        next_cursor = None
        if has_more and rows and p.sort in SORTS:
            last = rows[-1]
            next_cursor = encode_cursor(p.sort, getattr(last, sort_col.key), last.id)
        return rows, total, next_cursor

    async def nearby(
        self, lat: float, lon: float, radius_m: int, limit: int, listing_type: str | None
    ) -> list[tuple[Property, float]]:
        point = _point(lat, lon)
        distance = func.ST_Distance(literal_column("properties.location"), point).label("distance_m")
        stmt = (
            _with_relations(select(Property, distance))
            .where(
                func.ST_DWithin(literal_column("properties.location"), point, radius_m),
                Property.status == "ACTIVE",
            )
            .order_by(distance)
            .limit(limit)
        )
        if listing_type:
            stmt = stmt.where(Property.listing_type == listing_type)
        result = await self.session.execute(stmt)
        return [(row[0], float(row[1])) for row in result.unique().all()]

    async def get_detail(self, property_id: uuid.UUID) -> Property | None:
        stmt = (
            select(Property)
            .where(Property.id == property_id)
            .options(
                joinedload(Property.locality),
                selectinload(Property.images),
                selectinload(Property.amenities),
                selectinload(Property.price_history),
            )
        )
        return (await self.session.execute(stmt)).unique().scalar_one_or_none()

    async def get_many_detail(self, ids: list[uuid.UUID]) -> list[Property]:
        stmt = (
            select(Property)
            .where(Property.id.in_(ids), Property.status.in_(["ACTIVE", "UNDER_OFFER", "SOLD", "RENTED"]))
            .options(
                joinedload(Property.locality),
                selectinload(Property.images),
                selectinload(Property.amenities),
                selectinload(Property.price_history),
            )
        )
        found = {p.id: p for p in (await self.session.execute(stmt)).unique().scalars()}
        return [found[i] for i in ids if i in found]

    async def amenities_by_ids(self, ids: list[uuid.UUID]) -> list[Amenity]:
        if not ids:
            return []
        return list((await self.session.execute(select(Amenity).where(Amenity.id.in_(ids)))).scalars())

    async def locality(self, locality_id: uuid.UUID) -> Locality | None:
        return await self.session.get(Locality, locality_id)

    async def list_localities(self) -> list[Locality]:
        return list((await self.session.execute(select(Locality).order_by(Locality.name))).scalars())

    async def list_amenities(self) -> list[Amenity]:
        return list((await self.session.execute(select(Amenity).order_by(Amenity.name))).scalars())

    async def delete_image(self, image_id: uuid.UUID) -> None:
        await self.session.execute(delete(PropertyImage).where(PropertyImage.id == image_id))

    async def count_by(self, column, *conds) -> list[tuple[str, int]]:
        stmt = select(column, func.count()).where(*conds).group_by(column).order_by(func.count().desc())
        return [(str(k), int(v)) for k, v in (await self.session.execute(stmt)).all()]


def _coerce(column, raw: str):
    from datetime import datetime

    key = column.key
    if key == "created_at":
        return datetime.fromisoformat(raw)
    if key == "price":
        return Decimal(raw)
    return int(raw)


__all__ = ["PropertyRepository", "SearchParams", "and_"]
