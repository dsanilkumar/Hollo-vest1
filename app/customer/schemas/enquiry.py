from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from app.core.contracts import ServiceType


class CommunicationPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    whatsapp: bool = False
    phone: bool = False
    email: bool = False


class EnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_text: str = Field(
        min_length=10,
        max_length=2000
    )

    service_type: ServiceType | None = None

    communication_preferences: CommunicationPreferences = Field(
        default_factory=CommunicationPreferences
    )

    @field_validator("requirement_text")
    @classmethod
    def validate_requirement(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Please describe your requirement in more detail"
            )

        return value


class EnquiryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    service_type: str | None
    requirement_text: str
    city: str | None
    location: str | None
    budget_min: Decimal | None
    budget_max: Decimal | None
    area_sqft: Decimal | None
    timeline_days: int | None
    status: str
    created_at: datetime
    updated_at: datetime


class EnquiryListResponse(BaseModel):
    items: list[EnquiryResponse]
    total: int
    limit: int
    offset: int