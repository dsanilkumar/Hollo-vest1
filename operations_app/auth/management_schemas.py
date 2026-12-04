from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import EmailStr
from pydantic import Field

from operations_app.auth.roles import UserRole


class ManagedUserCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    full_name: str = Field(
        min_length=2,
        max_length=150
    )

    email: EmailStr

    password: str = Field(
        min_length=12,
        max_length=128
    )

    role: UserRole

    organization_id: UUID | None = None

    branch_id: UUID | None = None


class UserStatusUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    is_active: bool


class PasswordChange(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    current_password: str = Field(
        min_length=1,
        max_length=128
    )

    new_password: str = Field(
        min_length=12,
        max_length=128
    )


class PasswordReset(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    new_password: str = Field(
        min_length=12,
        max_length=128
    )


class SecurityAuditRead(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    organization_id: UUID | None

    actor_user_id: UUID | None

    target_user_id: UUID | None

    action: str

    outcome: str

    details: dict

    created_at: datetime


class ManagementResponse(BaseModel):

    message: str