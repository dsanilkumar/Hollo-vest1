from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field
)


class InventoryItem(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )

    id: UUID

    organization_id: UUID

    title: str = Field(
        min_length=1,
        max_length=200
    )

    service_type: Literal["real_estate", "interiors", "construction", "renovation", "architecture", "consultation"] = "real_estate"

    transaction_type: Literal[
        "purchase",
        "rent", "service"
    ]

    property_type: str

    city: str

    location: str

    price: Decimal = Field(gt=0)

    price_basis: Literal[
        "total",
        "monthly"
    ]

    area_sqft: Decimal = Field(gt=0)

    bedrooms: int | None = Field(
        default=None,
        ge=1
    )

    is_available: bool = True

    is_verified: bool = False

    description: str = ""

    amenities: list[str] = Field(
        default_factory=list
    )


class MatchResult(BaseModel):

    property: InventoryItem

    score: int = Field(
        ge=0,
        le=100
    )

    reasons: list[str]

    considerations: list[str]


class MatchingResponse(BaseModel):

    enquiry_id: UUID

    source: Literal["demo", "company"]

    is_demo: bool

    status: Literal[
        "matched",
        "no_matches",
        "insufficient_information",
        "unsupported_service",
        "unavailable"
    ]

    total_candidates: int

    total_matches: int

    missing_fields: list[str] = Field(
        default_factory=list
    )

    matches: list[MatchResult] = Field(
        default_factory=list
    )

    message: str