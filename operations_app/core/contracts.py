from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator


class ServiceType(str, Enum):

    REAL_ESTATE = "real_estate"
    INTERIORS = "interiors"
    CONSTRUCTION = "construction"
    RENOVATION = "renovation"
    ARCHITECTURE = "architecture"
    CONSULTATION = "consultation"
    OTHER = "other"


class LeadPriority(str, Enum):

    COLD = "cold"
    WARM = "warm"
    HOT = "hot"


class ApprovalStatus(str, Enum):

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    MORE_INFORMATION = "more_information"


class AvailabilityStatus(str, Enum):

    AVAILABLE = "available"
    RESERVED = "reserved"
    UNAVAILABLE = "unavailable"


class ContractModel(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid"
    )


class CustomerRequirement(ContractModel):

    organization_id: UUID

    service: ServiceType

    city: str | None = None

    locality: str | None = None

    property_type: str | None = None

    area_sqft: Decimal | None = Field(
        default=None,
        gt=0
    )

    budget_min: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=16,
        decimal_places=2
    )

    budget_max: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=16,
        decimal_places=2
    )

    timeline_days: int | None = Field(
        default=None,
        ge=0
    )

    description: str = Field(
        min_length=1,
        max_length=5000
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


class InventoryItem(ContractModel):

    inventory_id: UUID

    organization_id: UUID

    service: ServiceType

    title: str

    city: str | None = None

    locality: str | None = None

    property_type: str | None = None

    area_sqft: Decimal | None = Field(
        default=None,
        gt=0
    )

    price_inr: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=16,
        decimal_places=2
    )

    availability: AvailabilityStatus

    description: str = ""

    verified_at: AwareDatetime


class QualifiedLead(ContractModel):

    event_id: UUID

    organization_id: UUID

    customer_id: UUID

    enquiry_id: UUID

    requirement: CustomerRequirement

    priority: LeadPriority

    interest_score: int = Field(
        ge=0,
        le=100
    )

    summary: str = Field(
        min_length=1,
        max_length=5000
    )

    interested_inventory_ids: list[UUID] = Field(
        default_factory=list
    )

    requested_human: bool = False

    created_at: AwareDatetime

    @model_validator(mode="after")
    def validate_organization(self):

        if (
            self.organization_id
            != self.requirement.organization_id
        ):
            raise ValueError(
                "Organization mismatch"
            )

        return self


class EmployeeAvailability(ContractModel):

    employee_id: UUID

    organization_id: UUID

    branch_id: UUID

    employee_name: str

    skills: list[ServiceType]

    is_present: bool

    is_available: bool

    active_assignments: int = Field(
        ge=0
    )

    experience_years: Decimal = Field(
        ge=0
    )
