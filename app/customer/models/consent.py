from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

class Consent(Base):
    __tablename__ = "consents"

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

    channel: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    purpose: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    evidence: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    policy_version: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    customer = relationship(
        "Customer",
        back_populates="consents"
    )