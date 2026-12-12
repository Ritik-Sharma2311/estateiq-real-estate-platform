import uuid
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Annotated

from estateiq_common.errors import AppError
from estateiq_common.security import CurrentUser, optional_user
from fastapi import Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import AssistantService
from app.llm import SmartSearchService
from app.repository import SearchParams
from app.service import PropertyService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_service(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> PropertyService:
    state = request.app.state
    return PropertyService(session, state.cache, state.settings, state.storage, state.bus)


def get_smart_search(request: Request) -> SmartSearchService:
    return request.app.state.smart_search


def get_assistant(request: Request) -> AssistantService:
    return request.app.state.assistant


ServiceDep = Annotated[PropertyService, Depends(get_service)]
AssistantDep = Annotated[AssistantService, Depends(get_assistant)]


def _ids(raw: str | None) -> list[uuid.UUID]:
    if not raw:
        return []
    try:
        return [uuid.UUID(part) for part in raw.split(",") if part][:50]
    except ValueError as exc:
        raise AppError("Invalid id list", code="invalid_ids") from exc


class SearchQuery:
    """Query-string contract of the listing search; converts to repository `SearchParams`."""

    def __init__(
        self,
        user: Annotated[CurrentUser | None, Depends(optional_user)],
        q: Annotated[str | None, Query(max_length=100)] = None,
        listing_type: Annotated[str | None, Query(pattern="^(SALE|RENT)$")] = None,
        property_type: Annotated[list[str], Query()] = [],  # noqa: B006
        bedrooms: Annotated[list[int], Query()] = [],  # noqa: B006
        locality: Annotated[list[str], Query()] = [],  # noqa: B006
        furnishing_status: Annotated[str | None, Query(pattern="^(UNFURNISHED|SEMI_FURNISHED|FURNISHED)$")] = None,
        min_price: Annotated[Decimal | None, Query(ge=0)] = None,
        max_price: Annotated[Decimal | None, Query(ge=0)] = None,
        min_area: Annotated[int | None, Query(ge=0)] = None,
        max_area: Annotated[int | None, Query(ge=0)] = None,
        ids: Annotated[str | None, Query()] = None,
        sort: Annotated[str, Query(pattern="^(newest|price_asc|price_desc|area_desc|relevance|distance)$")] = "newest",
        near_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
        near_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
        radius_m: Annotated[int, Query(ge=100, le=50_000)] = 3000,
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=60)] = 12,
        cursor: Annotated[str | None, Query(max_length=300)] = None,
        manage: Annotated[bool, Query(description="Include non-public statuses (agents: own listings only)")] = False,
        status: Annotated[str | None, Query(pattern="^(DRAFT|ACTIVE|UNDER_OFFER|SOLD|RENTED|ARCHIVED)$")] = None,
    ) -> None:
        if (near_lat is None) != (near_lon is None):
            raise AppError("near_lat and near_lon go together", code="invalid_location")
        if sort == "distance" and near_lat is None:
            raise AppError("Sorting by distance needs near_lat and near_lon", code="invalid_sort")
        statuses = ["ACTIVE", "UNDER_OFFER"]
        agent_id = None
        self.manage = False
        if manage:
            if user is None or user.role not in ("AGENT", "ADMIN"):
                raise AppError("Management view requires an agent or admin account", code="forbidden")
            self.manage = True
            statuses = [status] if status else []
            agent_id = None if user.is_admin else user.id
        elif status in ("ACTIVE", "UNDER_OFFER", "SOLD", "RENTED"):
            statuses = [status]
        if min_price is not None and max_price is not None and min_price > max_price:
            raise AppError("min_price cannot exceed max_price", code="invalid_price_range")
        self.params = SearchParams(
            q=q.strip() if q and q.strip() else None,
            listing_type=listing_type,
            property_types=property_type,
            bedrooms=bedrooms,
            localities=locality,
            furnishing=furnishing_status,
            min_price=min_price,
            max_price=max_price,
            min_area=min_area,
            max_area=max_area,
            ids=_ids(ids),
            statuses=statuses,
            agent_id=agent_id,
            sort=sort,
            page=page,
            page_size=page_size,
            cursor=cursor,
            near_lat=near_lat,
            near_lon=near_lon,
            radius_m=radius_m,
        )
