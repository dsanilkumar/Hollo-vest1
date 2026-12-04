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

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("conversations.id"),
        nullable=False,
        index=True
    )

    direction: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    sender_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    provider: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    external_message_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True
    )

    delivery_status: Mapped[str] = mapped_column(
        String(30),
        default="recorded"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    conversation = relationship(
        "Conversation",
        back_populates="messages"
    )