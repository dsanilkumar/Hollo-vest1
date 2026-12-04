from datetime import timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator
from operations_app.core.contracts import ServiceType, AvailabilityStatus, QualifiedLead

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class InventoryInput(Input):
    code: str = Field(min_length=1,max_length=50)
    title: str = Field(min_length=2,max_length=150)
    service: ServiceType
    city: str | None = Field(default=None,max_length=100)
    locality: str | None = Field(default=None,max_length=100)
    property_type: str | None = Field(default=None,max_length=100)
    area_sqft: Decimal | None = Field(default=None,gt=0,max_digits=16,decimal_places=2)
    transaction_type: Literal['purchase','rent'] | None = None
    price_basis: Literal['total','monthly'] | None = None
    bedrooms: int | None = Field(default=None,ge=1,le=100)
    price_inr: Decimal | None = Field(default=None,ge=0,max_digits=16,decimal_places=2)
    availability: AvailabilityStatus = AvailabilityStatus.UNAVAILABLE
    description: str = Field(default='',max_length=5000)
    is_active: bool = True
    verified: bool = False

class EmployeeInput(Input):
    user_id: UUID
    department_id: UUID
    code: str = Field(min_length=1,max_length=50)
    skills: list[ServiceType] = Field(min_length=1,max_length=7)
    experience_years: Decimal = Field(ge=0,le=80,max_digits=5,decimal_places=2)
    capacity: int = Field(default=3,ge=1,le=50)
    is_active: bool = True
    is_available: bool = True

class AttendanceInput(Input):
    employee_id: UUID
    direction: Literal['in','out']

class DeviceInput(Input):
    branch_id: UUID
    name: str = Field(min_length=2,max_length=150)
    code: str = Field(min_length=1,max_length=50)

class IdentityInput(Input):
    device_id: UUID
    external_id: str = Field(min_length=1,max_length=100)
    employee_id: UUID

class DeviceEvent(Input):
    external_id: str = Field(min_length=1,max_length=100)
    event_id: str = Field(min_length=1,max_length=100)
    direction: Literal['in','out']
    occurred_at: AwareDatetime

class VisitInput(Input):
    branch_id: UUID
    customer_name: str = Field(min_length=2,max_length=150)
    customer_id: UUID | None = None
    contact: str | None = Field(default=None,max_length=100)
    service: ServiceType
    requirement: str = Field(min_length=1,max_length=5000)

class ApprovalInput(Input):
    branch_id: UUID
    lead: QualifiedLead

class DecisionInput(Input):
    status: Literal['approved','rejected','more_information']
    note: str = Field(min_length=1,max_length=2000)

class AssignmentInput(Input):
    visit_id: UUID | None = None
    approval_id: UUID | None = None
    @model_validator(mode='after')
    def one_source(self):
        if (self.visit_id is None) == (self.approval_id is None):
            raise ValueError('Specify exactly one visit or approval')
        return self

class AppointmentInput(Input):
    branch_id: UUID
    employee_id: UUID
    customer_name: str = Field(min_length=2,max_length=150)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    notes: str = Field(default='',max_length=3000)
    @model_validator(mode='after')
    def check_times(self):
        if not timedelta(0) < self.ends_at-self.starts_at <= timedelta(hours=12):
            raise ValueError('Appointment duration must be positive and at most 12 hours')
        return self

class StatusInput(Input):
    status: Literal['completed','cancelled']
