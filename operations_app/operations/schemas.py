from uuid import UUID

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from operations_app.core.contracts import ServiceType


class OperationsSchema(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid"
    )


class OrganizationCreate(OperationsSchema):

    name: str = Field(
        min_length=2,
        max_length=150
    )

    slug: str = Field(
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
    )


class OrganizationRead(OperationsSchema):

    id: UUID

    name: str

    slug: str

    is_active: bool


class BranchCreate(OperationsSchema):

    name: str = Field(
        min_length=2,
        max_length=150
    )

    code: str = Field(
        min_length=2,
        max_length=30,
        pattern=r"^[A-Z0-9_-]+$"
    )

    city: str = Field(
        min_length=2,
        max_length=100
    )

    address: str = Field(
        min_length=3,
        max_length=500
    )


class BranchRead(OperationsSchema):

    id: UUID

    organization_id: UUID

    name: str

    code: str

    city: str

    address: str

    is_active: bool


class DepartmentCreate(OperationsSchema):

    name: str = Field(
        min_length=2,
        max_length=150
    )

    code: str = Field(
        min_length=2,
        max_length=30,
        pattern=r"^[A-Z0-9_-]+$"
    )

    service_type: ServiceType


class DepartmentRead(OperationsSchema):

    id: UUID

    organization_id: UUID

    name: str

    code: str

    service_type: ServiceType

    is_active: bool
