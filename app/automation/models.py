from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AutomationJob(Base):

    __tablename__ = "automation_jobs"

    __table_args__ = (

        UniqueConstraint(
            "enquiry_id",
            "job_type",
            name="uq_automation_enquiry_job"
        ),

        CheckConstraint(
            "attempts >= 0",
            name="ck_automation_attempts"
        ),

        CheckConstraint(
            "max_attempts > 0",
            name="ck_automation_max_attempts"
        ),

        CheckConstraint(
            "status IN ('pending', 'running', 'completed', "
            "'retry', 'failed', 'cancelled')",
            name="ck_automation_status"
        ),

        Index(
            "ix_automation_status_schedule",
            "status",
            "scheduled_at"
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

    enquiry_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("enquiries.id"),
        nullable=False,
        index=True
    )

    job_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending"
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3
    )

    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    lock_token: Mapped[UUID | None] = mapped_column(
        Uuid,
        nullable=True
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )