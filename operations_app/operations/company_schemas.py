from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate


class CompanyUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(
        min_length=2,
        max_length=150
    )


class BranchUpdate(BranchCreate):

    is_active: bool


class DepartmentUpdate(DepartmentCreate):

    is_active: bool