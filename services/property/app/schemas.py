import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

PropertyType = Literal["APARTMENT", "VILLA", "INDEPENDENT_HOUSE", "BUILDER_FLOOR", "PLOT", "STUDIO"]
ListingType = Literal["SALE", "RENT"]
Furnishing = Literal["UNFURNISHED", "SEMI_FURNISHED", "FURNISHED"]
Status = Literal["DRAFT", "ACTIVE", "UNDER_OFFER", "SOLD", "RENTED", "ARCHIVED"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LocalityOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    city: str
    state: str
    latitude: float
    longitude: float


class AmenityOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    icon: str | None = None


class ImageOut(ORMModel):
    id: uuid.UUID
    url: str
    alt_text: str
    position: int
    is_primary: bool


class PriceHistoryOut(ORMModel):
    price: Decimal
    changed_at: datetime


class PropertySummary(ORMModel):
    id: uuid.UUID
    title: str
    property_type: PropertyType
    listing_type: ListingType
    price: Decimal
    area_sqft: int
    bedrooms: int
    bathrooms: int
    furnishing_status: Furnishing
    locality: LocalityOut
    address: str
    latitude: float
    longitude: float
    status: Status
    is_demo: bool
    favorite_count: int
    created_at: datetime
    images: list[ImageOut]
    distance_m: float | None = None

    @computed_field
    @property
    def primary_image_url(self) -> str | None:
        for image in self.images:
            if image.is_primary:
                return image.url
        return self.images[0].url if self.images else None


class PropertyDetail(PropertySummary):
    description: str
    agent_id: uuid.UUID
    agent_name: str
    view_count: int
    updated_at: datetime
    amenities: list[AmenityOut]
    price_history: list[PriceHistoryOut]


class PropertyPage(BaseModel):
    items: list[PropertySummary]
    total: int
    page: int
    page_size: int
    total_pages: int
    next_cursor: str | None = None
    unknown_localities: list[str] = Field(default_factory=list)


class PropertyBase(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    property_type: PropertyType
    listing_type: ListingType
    price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    area_sqft: int = Field(gt=0, le=1_000_000)
    bedrooms: int = Field(ge=0, le=10)
    bathrooms: int = Field(ge=0, le=10)
    furnishing_status: Furnishing = "UNFURNISHED"
    locality_id: uuid.UUID
    address: str = Field(min_length=3, max_length=300)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    status: Status = "DRAFT"
    amenity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=40)

    @field_validator("title", "address", "description")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class PropertyCreate(PropertyBase):
    agent_name: str | None = Field(default=None, max_length=120)


class PropertyUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    property_type: PropertyType | None = None
    listing_type: ListingType | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    area_sqft: int | None = Field(default=None, gt=0, le=1_000_000)
    bedrooms: int | None = Field(default=None, ge=0, le=10)
    bathrooms: int | None = Field(default=None, ge=0, le=10)
    furnishing_status: Furnishing | None = None
    locality_id: uuid.UUID | None = None
    address: str | None = Field(default=None, min_length=3, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    status: Status | None = None
    amenity_ids: list[uuid.UUID] | None = Field(default=None, max_length=40)


class SmartSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)


class SmartSearchFilters(BaseModel):
    listing_type: ListingType | None = None
    property_type: list[PropertyType] = Field(default_factory=list)
    bedrooms: list[int] = Field(default_factory=list)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    locality: list[str] = Field(default_factory=list)
    furnishing_status: Furnishing | None = None
    q: str | None = Field(default=None, max_length=100)


class SmartSearchResponse(BaseModel):
    filters: SmartSearchFilters
    source: Literal["model", "rules"]
    summary: str
    unknown_locations: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class StatusCount(BaseModel):
    status: str
    count: int


class PropertyStats(BaseModel):
    total: int
    by_status: list[StatusCount]
    by_listing_type: list[StatusCount]
    avg_sale_price: Decimal | None
    avg_monthly_rent: Decimal | None
    top_localities: list[StatusCount]


class UsageDay(BaseModel):
    day: str
    requests: int
    tokens: int


class LlmUsageStats(BaseModel):
    model: str
    configured: bool
    total_requests: int
    model_requests: int
    fallback_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    avg_latency_ms: int
    daily: list[UsageDay]


# ---- AI assistant ----------------------------------------------------------------------------
class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class Citation(BaseModel):
    n: int
    label: str
    text: str


class AskResponse(BaseModel):
    answer: str
    source: Literal["model", "extractive"]
    grounded: bool
    citations: list[Citation]


class Comparable(BaseModel):
    id: uuid.UUID
    title: str
    locality: str
    bedrooms: int
    area_sqft: int
    price: Decimal
    price_per_sqft: Decimal


class PriceCheckResponse(BaseModel):
    verdict: Literal["below_market", "fair", "above_market", "well_above_market", "insufficient_data"]
    listing_price_per_sqft: Decimal
    market_median_per_sqft: Decimal | None
    delta_percent: float | None
    typical_price_low: Decimal | None
    typical_price_high: Decimal | None
    comparables_count: int
    scope: Literal["locality", "within_5km", "within_15km", "none"]
    comparables: list[Comparable]
    explanation: str
    explanation_source: Literal["model", "template"]


class EnquiryAssistRequest(BaseModel):
    property_id: uuid.UUID | None = None
    buyer_name: str = Field(max_length=120)
    message: str = Field(max_length=4000)
    preferred_contact: str = Field(default="EMAIL", max_length=10)
    lead_level: Literal["hot", "warm", "cold"] = "warm"
    signals: list[str] = Field(default_factory=list, max_length=10)


class EnquiryAssistResponse(BaseModel):
    summary: str
    suggested_reply: str
    source: Literal["model", "template"]
