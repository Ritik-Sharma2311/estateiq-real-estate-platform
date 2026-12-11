import uuid
from typing import Annotated

from estateiq_common.errors import AppError, NotFoundError
from estateiq_common.security import CurrentUser, optional_user, require_roles
from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status

from app.deps import AssistantDep, SearchQuery, ServiceDep, _ids, get_smart_search
from app.llm import SmartSearchService
from app.schemas import (
    AskRequest,
    AskResponse,
    EnquiryAssistRequest,
    EnquiryAssistResponse,
    ImageOut,
    LlmUsageStats,
    PriceCheckResponse,
    PropertyCreate,
    PropertyDetail,
    PropertyPage,
    PropertyStats,
    PropertySummary,
    PropertyUpdate,
    SmartSearchRequest,
    SmartSearchResponse,
)

router = APIRouter(prefix="/api/v1/properties", tags=["properties"])
AgentOrAdmin = Annotated[CurrentUser, Depends(require_roles("AGENT", "ADMIN"))]
AdminOnly = Annotated[CurrentUser, Depends(require_roles("ADMIN"))]


async def _search(query: SearchQuery, service: ServiceDep, response: Response) -> PropertyPage:
    page = await service.search(query.params, cacheable=not query.manage)
    response.headers["x-total-count"] = str(page.total)
    return page


@router.get("", response_model=PropertyPage, summary="List and filter properties")
async def list_properties(query: Annotated[SearchQuery, Depends()], service: ServiceDep, response: Response):
    return await _search(query, service, response)


@router.get("/search", response_model=PropertyPage, summary="Full-text and filtered property search")
async def search_properties(query: Annotated[SearchQuery, Depends()], service: ServiceDep, response: Response):
    return await _search(query, service, response)


@router.get("/nearby", response_model=list[PropertySummary], summary="Properties within a radius of a point")
async def nearby(
    service: ServiceDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_m: Annotated[int, Query(ge=100, le=50_000)] = 3000,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    listing_type: Annotated[str | None, Query(pattern="^(SALE|RENT)$")] = None,
):
    return await service.nearby(lat, lon, radius_m, limit, listing_type)


@router.get("/compare", response_model=list[PropertyDetail], summary="Side-by-side comparison data")
async def compare(service: ServiceDep, ids: Annotated[str, Query()]):
    return await service.compare(_ids(ids))


@router.post(
    "/smart-search", response_model=SmartSearchResponse, summary="Interpret a natural-language request as filters"
)
async def smart_search(
    body: SmartSearchRequest,
    service: ServiceDep,
    smart: Annotated[SmartSearchService, Depends(get_smart_search)],
):
    localities = [(loc.name, loc.slug) for loc in await service.repo.list_localities()]
    return await smart.interpret(body.query, localities)


@router.post(
    "/ai/enquiry-assist",
    response_model=EnquiryAssistResponse,
    summary="Summary and reply draft for an agent handling an enquiry",
)
async def enquiry_assist(body: EnquiryAssistRequest, service: ServiceDep, assistant: AssistantDep, user: AgentOrAdmin):
    prop = await service.repo.get_detail(body.property_id) if body.property_id else None
    detail = PropertyDetail.model_validate(prop) if prop else None
    return await assistant.enquiry_assist(body, detail, user.name or "Your agent")


@router.get("/admin/stats", response_model=PropertyStats)
async def stats(service: ServiceDep, user: AgentOrAdmin):
    return await service.stats(user)


@router.get("/admin/smart-search-usage", response_model=LlmUsageStats)
async def smart_search_usage(service: ServiceDep, request: Request, _: AdminOnly):
    return await service.llm_usage(configured=request.app.state.smart_search.client.configured)


async def _public_detail(service: ServiceDep, property_id: uuid.UUID) -> PropertyDetail:
    prop = await service.repo.get_detail(property_id)  # not service.get_detail: AI calls must not count as page views
    if prop is None or prop.status not in ("ACTIVE", "UNDER_OFFER"):
        raise NotFoundError("Property not found")
    return PropertyDetail.model_validate(prop)


@router.post("/{property_id}/ask", response_model=AskResponse, summary="Ask a question about one listing (RAG)")
async def ask_property(property_id: uuid.UUID, body: AskRequest, service: ServiceDep, assistant: AssistantDep):
    detail = await _public_detail(service, property_id)
    return await assistant.ask(service.session, detail, body.question)


@router.get(
    "/{property_id}/price-check", response_model=PriceCheckResponse, summary="Is the asking price fair? (comparables)"
)
async def price_check(property_id: uuid.UUID, service: ServiceDep, assistant: AssistantDep):
    detail = await _public_detail(service, property_id)
    return await assistant.price_check(service.session, detail)


@router.get("/{property_id}", response_model=PropertyDetail)
async def get_property(
    property_id: uuid.UUID, service: ServiceDep, user: Annotated[CurrentUser | None, Depends(optional_user)]
):
    return await service.get_detail(property_id, user)


@router.post("", response_model=PropertyDetail, status_code=status.HTTP_201_CREATED)
async def create_property(body: PropertyCreate, service: ServiceDep, user: AgentOrAdmin):
    return await service.create(body, user)


@router.patch("/{property_id}", response_model=PropertyDetail)
async def update_property(property_id: uuid.UUID, body: PropertyUpdate, service: ServiceDep, user: AgentOrAdmin):
    if not body.model_dump(exclude_unset=True):
        raise AppError("No fields to update", code="empty_update")
    return await service.update(property_id, body, user)


@router.delete("/{property_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_property(property_id: uuid.UUID, service: ServiceDep, user: AgentOrAdmin):
    await service.delete(property_id, user)


@router.post("/{property_id}/images", response_model=ImageOut, status_code=status.HTTP_201_CREATED)
async def upload_image(
    property_id: uuid.UUID,
    service: ServiceDep,
    user: AgentOrAdmin,
    file: Annotated[UploadFile, File()],
    alt_text: Annotated[str, Form(max_length=200)] = "",
):
    data = await file.read(service.settings.max_upload_bytes + 1)
    return await service.add_image(property_id, data, file.content_type, alt_text, user)


@router.delete("/{property_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image(property_id: uuid.UUID, image_id: uuid.UUID, service: ServiceDep, user: AgentOrAdmin):
    await service.delete_image(property_id, image_id, user)
