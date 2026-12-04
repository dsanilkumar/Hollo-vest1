from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.contracts import EnquiryStatus
from app.core.database import Base

class Enquiry(Base):
    __tablename__ = "enquiries"

    __table_args__ = (
        CheckConstraint(
            "budget_min >= 0",
            name="ck_enquiry_budget_min"
        ),
        CheckConstraint(
            "budget_max >= 0",
            name="ck_enquiry_budget_max"
        ),
        CheckConstraint(
            "budget_max >= budget_min",
            name="ck_enquiry_budget_range"
        ),
        CheckConstraint(
            "area_sqft > 0",
            name="ck_enquiry_area"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    customer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.id"),
        nullable=False,
        index=True
    )

    service_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    requirement_text: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    location: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    budget_min: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2),
        nullable=True
    )

    budget_max: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2),
        nullable=True
    )

    area_sqft: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True
    )

    timeline_days: Mapped[int | None] = mapped_column(
        nullable=True
    )

    extracted_requirements: Mapped[dict] = mapped_column(
        JSON,
        default=dict
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default=EnquiryStatus.NEW.value,
        index=True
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

    customer = relationship(
        "Customer",
        back_populates="enquiries"
    )

    conversations = relationship(
        "Conversation",
        back_populates="enquiry"
    )