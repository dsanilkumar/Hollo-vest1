from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class FollowUpPlan(Base):
    __tablename__ = 'follow_up_plans'
    __table_args__ = (
        UniqueConstraint('enquiry_id', name='uq_follow_up_plan_enquiry'),
        CheckConstraint("status IN ('active','waiting','completed','stopped','escalated')", name='ck_follow_up_plan_status'),
        CheckConstraint('next_day BETWEEN 1 AND 4', name='ck_follow_up_next_day'),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    customer_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('customers.id'), index=True)
    enquiry_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('enquiries.id'), index=True)
    status: Mapped[str] = mapped_column(String(20), default='active', index=True)
    next_day: Mapped[int] = mapped_column(Integer, default=1)
    next_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    channels: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class FollowUpStep(Base):
    __tablename__ = 'follow_up_steps'
    __table_args__ = (
        UniqueConstraint('plan_id', 'day', name='uq_follow_up_plan_day'),
        CheckConstraint('day BETWEEN 1 AND 3', name='ck_follow_up_step_day'),
        CheckConstraint("status IN ('scheduled','queued','skipped','cancelled')", name='ck_follow_up_step_status'),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('follow_up_plans.id'), index=True)
    day: Mapped[int] = mapped_column(Integer)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default='scheduled')
    channels: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str | None] = mapped_column(String(100))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VoiceSession(Base):
    __tablename__ = 'voice_sessions'
    __table_args__ = (
        UniqueConstraint('customer_id', 'request_id', name='uq_voice_customer_request'),
        CheckConstraint("status IN ('active','completed','cancelled')", name='ck_voice_session_status'),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    customer_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('customers.id'), index=True)
    enquiry_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('enquiries.id'), index=True)
    dispatch_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey('communication_dispatches.id'), unique=True)
    request_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(20), default='active')
    opening: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(30))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VoiceTurn(Base):
    __tablename__ = 'voice_turns'
    __table_args__ = (UniqueConstraint('session_id', 'request_id', name='uq_voice_turn_request'),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('voice_sessions.id'), index=True)
    request_id: Mapped[UUID] = mapped_column(Uuid)
    customer_text: Mapped[str] = mapped_column(Text)
    assistant_text: Mapped[str] = mapped_column(Text)
    reply_provider: Mapped[str] = mapped_column(String(20), default="local")
    classification: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeadReview(Base):
    __tablename__ = 'lead_reviews'
    __table_args__ = (
        UniqueConstraint('enquiry_id', name='uq_lead_review_enquiry'),
        CheckConstraint("status IN ('pending','approved','rejected','withdrawn')", name='ck_lead_review_status'),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    customer_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('customers.id'), index=True)
    enquiry_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('enquiries.id'), index=True)
    status: Mapped[str] = mapped_column(String(20), default='pending', index=True)
    signal: Mapped[str] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(30))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    decision_by: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey('users.id'))
    decision_note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppointmentRequest(Base):
    __tablename__ = 'appointment_requests'
    __table_args__ = (
        UniqueConstraint('customer_id', 'request_id', name='uq_appointment_customer_request'),
        CheckConstraint("status IN ('requested','confirmed','declined','cancelled')", name='ck_appointment_status'),
        CheckConstraint("mode IN ('branch_visit','phone','video')", name='ck_appointment_mode'),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    customer_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('customers.id'), index=True)
    enquiry_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('enquiries.id'), index=True)
    request_id: Mapped[UUID] = mapped_column(Uuid)
    mode: Mapped[str] = mapped_column(String(20))
    preferred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    location: Mapped[str] = mapped_column(String(200), default='')
    note: Mapped[str] = mapped_column(Text, default='')
    status: Mapped[str] = mapped_column(String(20), default='requested', index=True)
    decision_by: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey('users.id'))
    decision_note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
