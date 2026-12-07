from datetime import datetime
from uuid import UUID, uuid4
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Integer, Numeric, JSON, Uuid, UniqueConstraint, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from operations_app.core.database import Base


class Record:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey('organizations.id'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Inventory(Record, Base):
    __tablename__ = 'inventory'
    __table_args__ = (UniqueConstraint('organization_id', 'code', name='uq_inventory_code'), CheckConstraint('price_inr >= 0', name='ck_inventory_price'), CheckConstraint('area_sqft > 0', name='ck_inventory_area'), CheckConstraint("transaction_type IN ('purchase','rent')",name='ck_inventory_transaction'), CheckConstraint('bedrooms > 0',name='ck_inventory_bedrooms'), CheckConstraint("price_basis IN ('total','monthly')",name='ck_inventory_price_basis'))
    code: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(150))
    service: Mapped[str] = mapped_column(String(30))
    city: Mapped[str | None] = mapped_column(String(100))
    locality: Mapped[str | None] = mapped_column(String(100))
    property_type: Mapped[str | None] = mapped_column(String(100))
    area_sqft: Mapped[Decimal | None] = mapped_column(Numeric(16,2))
    transaction_type: Mapped[str | None] = mapped_column(String(20))
    bedrooms: Mapped[int | None] = mapped_column(Integer)
    price_basis: Mapped[str | None] = mapped_column(String(20))
    price_inr: Mapped[Decimal | None] = mapped_column(Numeric(16,2))
    availability: Mapped[str] = mapped_column(String(20), default='unavailable')
    description: Mapped[str] = mapped_column(Text, default='')
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Employee(Record, Base):
    __tablename__ = 'employees'
    __table_args__ = (UniqueConstraint('user_id', name='uq_employee_user'), UniqueConstraint('organization_id','code',name='uq_employee_code'), CheckConstraint('capacity > 0', name='ck_employee_capacity'))
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id'))
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'), index=True)
    department_id: Mapped[UUID] = mapped_column(ForeignKey('departments.id'))
    code: Mapped[str] = mapped_column(String(50))
    skills: Mapped[list] = mapped_column(JSON)
    experience_years: Mapped[Decimal] = mapped_column(Numeric(5,2))
    capacity: Mapped[int] = mapped_column(Integer, default=3)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)


class Device(Record, Base):
    __tablename__ = 'biometric_devices'
    __table_args__ = (UniqueConstraint('organization_id','code',name='uq_device_code'),)
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'))
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    token_hash: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class DeviceIdentity(Record, Base):
    __tablename__ = 'biometric_identities'
    __table_args__ = (UniqueConstraint('device_id','external_id',name='uq_device_identity'),)
    device_id: Mapped[UUID] = mapped_column(ForeignKey('biometric_devices.id'))
    external_id: Mapped[str] = mapped_column(String(100))
    employee_id: Mapped[UUID] = mapped_column(ForeignKey('employees.id'))


class Attendance(Record, Base):
    __tablename__ = 'attendance_events'
    __table_args__ = (UniqueConstraint('device_id','external_event_id',name='uq_device_event'), CheckConstraint("direction IN ('in','out')",name='ck_attendance_direction'))
    employee_id: Mapped[UUID] = mapped_column(ForeignKey('employees.id'), index=True)
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'))
    direction: Mapped[str] = mapped_column(String(3))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20))
    device_id: Mapped[UUID | None] = mapped_column(ForeignKey('biometric_devices.id'))
    external_event_id: Mapped[str | None] = mapped_column(String(100))


class Visit(Record, Base):
    __tablename__ = 'customer_visits'
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'), index=True)
    customer_name: Mapped[str] = mapped_column(String(150))
    customer_id: Mapped[UUID | None] = mapped_column(Uuid)
    enquiry_id: Mapped[UUID | None] = mapped_column(Uuid)
    contact: Mapped[str | None] = mapped_column(String(100))
    service: Mapped[str] = mapped_column(String(30))
    requirement: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default='waiting')
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LeadApproval(Record, Base):
    __tablename__ = 'lead_approvals'
    __table_args__ = (UniqueConstraint('organization_id','event_id',name='uq_lead_event'), UniqueConstraint('customer_review_id',name='uq_lead_customer_review'))
    event_id: Mapped[UUID] = mapped_column(Uuid)
    customer_review_id: Mapped[UUID | None] = mapped_column(Uuid)
    customer_id: Mapped[UUID] = mapped_column(Uuid)
    enquiry_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'))
    service: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[str] = mapped_column(Text)
    interest_score: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(25), default='pending')
    decision_note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey('users.id'))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Assignment(Record, Base):
    __tablename__ = 'employee_assignments'
    __table_args__ = (CheckConstraint('(visit_id IS NOT NULL AND approval_id IS NULL) OR (visit_id IS NULL AND approval_id IS NOT NULL)', name='ck_assignment_source'), UniqueConstraint('visit_id',name='uq_assignment_visit'), UniqueConstraint('approval_id',name='uq_assignment_approval'))
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'))
    employee_id: Mapped[UUID] = mapped_column(ForeignKey('employees.id'), index=True)
    visit_id: Mapped[UUID | None] = mapped_column(ForeignKey('customer_visits.id'))
    approval_id: Mapped[UUID | None] = mapped_column(ForeignKey('lead_approvals.id'))
    service: Mapped[str] = mapped_column(String(30))
    score: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default='active')


class Appointment(Record, Base):
    __tablename__ = 'appointments'
    branch_id: Mapped[UUID] = mapped_column(ForeignKey('branches.id'))
    employee_id: Mapped[UUID] = mapped_column(ForeignKey('employees.id'))
    customer_name: Mapped[str] = mapped_column(String(150))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default='')
    status: Mapped[str] = mapped_column(String(20), default='scheduled')
    customer_request_id: Mapped[UUID | None] = mapped_column(Uuid)
    __table_args__ = (CheckConstraint('ends_at > starts_at',name='ck_appointment_times'), UniqueConstraint('customer_request_id',name='uq_appointment_customer_request_link'))


class Notification(Record, Base):
    __tablename__ = 'notifications'
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id'), index=True)
    message: Mapped[str] = mapped_column(String(500))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Project(Record, Base):
    __tablename__ = 'projects'
    title: Mapped[str] = mapped_column(String(150))
    customer_id: Mapped[UUID | None] = mapped_column(Uuid)
    service: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text, default='')
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default='planned')
    __table_args__ = (CheckConstraint("status IN ('planned','active','on_hold','completed')", name='ck_project_status'),)


class ProjectTask(Record, Base):
    __tablename__ = 'project_tasks'
    project_id: Mapped[UUID] = mapped_column(ForeignKey('projects.id'), index=True)
    employee_id: Mapped[UUID | None] = mapped_column(ForeignKey('employees.id'))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default='')
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default='todo')
    __table_args__ = (CheckConstraint('progress BETWEEN 0 AND 100', name='ck_task_progress'), CheckConstraint("(status='done' AND progress=100) OR (status IN ('todo','in_progress','blocked') AND progress<100)", name='ck_task_status'))
