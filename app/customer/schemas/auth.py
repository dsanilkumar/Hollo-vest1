import re

from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator
)

class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False
    )

    full_name: str = Field(
        min_length=2,
        max_length=150
    )

    email: EmailStr = Field(max_length=255)

    phone: str = Field(
        min_length=10,
        max_length=30
    )

    password: str = Field(
        min_length=12,
        max_length=128
    )

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Enter a valid name")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        value = re.sub(r"[\s()-]", "", value)

        if re.fullmatch(r"[6-9]\d{9}", value):
            value = "+91" + value

        if not re.fullmatch(
            r"\+[1-9]\d{7,14}",
            value
        ):
            raise ValueError(
                "Enter a valid international phone number"
            )

        return value

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=255)

    password: str = Field(
        min_length=1,
        max_length=128
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    is_email_verified: bool

class CustomerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    phone: str
    email: str | None
    preferred_language: str