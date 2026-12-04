from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    String,
    UniqueConstraint,
    Uuid,
    func
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

class UserRole(StrEnum):
    CUSTOMER = "customer"
    EMPLOYEE = "employee"
    RECEPTIONIST = "receptionist"
    MANAGER = "manager"
    ADMIN = "admin"

class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "email",
            name="uq_user_organization_email"
        ),
        CheckConstraint(
            "role IN ('customer', 'employee', "
            "'receptionist', 'manager', 'admin')",
            name="ck_user_role"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        nullable=False,
        index=True
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(512),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(30),
        default=UserRole.CUSTOMER.value,
        index=True
    )

    is_active: Mapped[bool] = mapped_column(
        default=True
    )

    is_email_verified: Mapped[bool] = mapped_column(
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )