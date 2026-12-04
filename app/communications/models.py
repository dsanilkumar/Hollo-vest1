from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    Boolean
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

class CommunicationDispatch(Base):

    __tablename__ = "communication_dispatches"

    __table_args__ = (

        UniqueConstraint(
            "enquiry_id",
            "channel",
            "purpose",
            name="uq_communication_enquiry_channel_purpose"
        ),

        CheckConstraint(
            "channel IN ('whatsapp', 'phone', 'email', 'sms')",
            name="ck_communication_channel"
        ),

        CheckConstraint(
            "status IN ('pending', 'processing', 'simulated', "
            "'submitted', 'sent', 'delivered', 'read', "
            "'failed', 'cancelled', 'unknown')",
            name="ck_communication_status"
        ),

        Index(
            "ix_communication_status_schedule",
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

    customer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.id"),
        nullable=False,
        index=True
    )

    enquiry_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("enquiries.id"),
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

    recipient: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="simulation"
    )

    external_message_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending"
    )

    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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

class IncomingCommunication(Base):

    __tablename__ = "incoming_communications"

    __table_args__ = (

        UniqueConstraint(
            "organization_id",
            "provider",
            "external_message_id",
            name="uq_incoming_provider_message"
        ),

        CheckConstraint(
            "classification IN ("
            "'interested', "
            "'not_interested', "
            "'opt_out', "
            "'question', "
            "'contact_request', "
            "'unclear')",
            name="ck_incoming_classification"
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
        nullable=False,
        default="whatsapp"
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    external_message_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    classification: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    requires_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False
    )

    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )


class CommunicationWebhookEvent(Base):

    __tablename__ = "communication_webhook_events"

    __table_args__ = (

        UniqueConstraint(
            "organization_id",
            "provider",
            "event_key",
            name="uq_communication_webhook_event"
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

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    event_key: Mapped[str] = mapped_column(
        String(128),
        nullable=False
    )

    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="processed"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )