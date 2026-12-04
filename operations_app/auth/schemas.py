from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import EmailStr
from pydantic import Field

from operations_app.auth.roles import UserRole


class UserCreate(BaseModel):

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


class UserRead(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    full_name: str

    email: EmailStr

    role: UserRole

    organization_id: UUID | None

    branch_id: UUID | None

    is_active: bool

    created_at: datetime

    last_login_at: datetime | None


class LoginRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128
    )


class LoginResponse(BaseModel):

    access_token: str

    token_type: str = "bearer"

    expires_at: datetime

    user: UserRead


class LogoutResponse(BaseModel):

    message: str