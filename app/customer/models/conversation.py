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

from app.core.contracts import CommunicationChannel
from app.core.database import Base

class Conversation(Base):
    __tablename__ = "conversations"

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

    enquiry_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("enquiries.id"),
        nullable=True,
        index=True
    )

    channel: Mapped[str] = mapped_column(
        String(30),
        default=CommunicationChannel.WEBSITE.value
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="active"
    )

    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    customer = relationship(
        "Customer",
        back_populates="conversations"
    )

    enquiry = relationship(
        "Enquiry",
        back_populates="conversations"
    )

    messages = relationship(
        "Message",
        back_populates="conversation",
        order_by="Message.created_at"
    )