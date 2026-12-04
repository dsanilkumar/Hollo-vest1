from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)

from app.core.contracts import ServiceType


class ExtractedRequirement(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )

    service_type: ServiceType | None = None

    intent: Literal[
        "purchase",
        "rent",
        "design",
        "build",
        "renovate",
        "consult"
    ] | None = None

    property_type: str | None = Field(
        default=None,
        max_length=100
    )

    city: str | None = Field(
        default=None,
        max_length=100
    )

    location: str | None = Field(
        default=None,
        max_length=150
    )

    budget_min: Decimal | None = Field(
        default=None,
        ge=0,
        le=Decimal("9999999999999.99"),
        decimal_places=2
    )

    budget_max: Decimal | None = Field(
        default=None,
        ge=0,
        le=Decimal("9999999999999.99"),
        decimal_places=2
    )

    area_sqft: Decimal | None = Field(
        default=None,
        gt=0,
        le=Decimal("9999999999.99"),
        decimal_places=2
    )

    timeline_days: int | None = Field(
        default=None,
        gt=0,
        le=36500
    )

    bedrooms: int | None = Field(
        default=None,
        ge=1,
        le=100
    )

    additional_requirements: list[str] = Field(
        default_factory=list,
        max_length=15
    )

    @model_validator(mode="after")
    def validate_budget(self):

        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_min > self.budget_max
        ):
            raise ValueError(
                "Minimum budget cannot exceed maximum budget"
            )

        return self


class RequirementAnalysisResponse(BaseModel):

    enquiry_id: UUID

    provider: Literal["local", "groq"]

    fallback_used: bool = False

    requirements: ExtractedRequirement

    missing_fields: list[str]

    follow_up_questions: list[str]