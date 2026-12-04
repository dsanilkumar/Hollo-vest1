from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import require_request_header, require_roles
from app.shared.models import User, UserRole
from app.customer.models import Customer, Enquiry
from app.customer.services.customer_service import get_customer_for_user
from app.communications.consent_service import lock_customer, get_communication_preferences
from app.communications.models import CommunicationDispatch
from app.journey.models import FollowUpPlan, FollowUpStep, VoiceSession, VoiceTurn, LeadReview, AppointmentRequest
from app.journey.services import (owned_enquiry, active_enquiry, enroll_follow_up, plan_for, review_for,
    stop_plan, start_voice, owned_voice, voice_turn, simulation_required)
from app.journey.policy import utc_now, FOLLOW_UP_PREFIX, TERMINAL_ENQUIRIES


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class RequestId(InputModel):
    request_id: UUID


class VoiceInput(RequestId):
    content: str = Field(min_length=1, max_length=2000)


class AppointmentInput(RequestId):
    mode: Literal['branch_visit', 'phone', 'video']
    preferred_at: datetime
    location: str = Field(default='', max_length=200)
    note: str = Field(default='', max_length=1000)

    @field_validator('preferred_at')
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('Include a timezone offset')
        return value.astimezone(timezone.utc)


class ReviewDecision(InputModel):
    decision: Literal['approved', 'rejected']
    note: str = Field(default='', max_length=1000)


class AppointmentDecision(InputModel):
    decision: Literal['confirmed', 'declined']
    note: str = Field(default='', max_length=1000)


router = APIRouter(prefix='/api/v1/customer/enquiries', tags=['Customer Journey'])
staff_router = APIRouter(prefix='/api/v1/staff', tags=['Staff Review Workspace'])
customer_role = require_roles(UserRole.CUSTOMER)
staff_role = require_roles(UserRole.MANAGER, UserRole.ADMIN)
mutation = [Depends(require_request_header)]


def customer_account(db, user):
    return get_customer_for_user(db, user)


def fields(obj, *names):
    return {name: getattr(obj, name) for name in names}


def plan_view(db, plan):
    if plan is None:
        return None
    steps = db.scalars(select(FollowUpStep).where(FollowUpStep.plan_id == plan.id).order_by(FollowUpStep.day)).all()
    dispatches = db.scalars(select(CommunicationDispatch).where(
        CommunicationDispatch.enquiry_id == plan.enquiry_id,
        CommunicationDispatch.organization_id == plan.organization_id,
        CommunicationDispatch.purpose.like(FOLLOW_UP_PREFIX + '%'))).all()
    return {**fields(plan, 'id', 'status', 'next_day', 'next_due_at', 'channels', 'reason', 'created_at'),
        'steps': [{**fields(step, 'day', 'scheduled_at', 'status', 'channels', 'reason', 'processed_at'),
            'dispatches': [fields(d, 'channel', 'status', 'processed_at') for d in dispatches
                if d.purpose == FOLLOW_UP_PREFIX + str(step.day)]} for step in steps]}


def review_view(review):
    if review is None:
        return None
    return fields(review, 'id', 'enquiry_id', 'status', 'signal', 'source', 'is_simulated', 'created_at', 'decided_at')


def appointment_view(appointment):
    return fields(appointment, 'id', 'enquiry_id', 'mode', 'preferred_at', 'location', 'note', 'status', 'created_at', 'decided_at', 'decision_note')


def voice_view(db, voice, include_turns=True):
    result = fields(voice, 'id', 'enquiry_id', 'dispatch_id', 'status', 'opening', 'outcome', 'is_simulated', 'created_at', 'ended_at')
    if include_turns:
        turns = db.scalars(select(VoiceTurn).where(VoiceTurn.session_id == voice.id).order_by(VoiceTurn.created_at, VoiceTurn.id)).all()
        result['turns'] = [fields(t, 'id', 'customer_text', 'assistant_text', 'reply_provider', 'classification', 'created_at') for t in turns]
    return result


@router.get('/{enquiry_id}/journey')
def journey(enquiry_id: UUID, response: Response, user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = customer_account(db, user)
    enquiry = owned_enquiry(db, customer, enquiry_id)
    appointments = db.scalars(select(AppointmentRequest).where(AppointmentRequest.customer_id == customer.id,
        AppointmentRequest.enquiry_id == enquiry_id, AppointmentRequest.organization_id == customer.organization_id)
        .order_by(AppointmentRequest.created_at.desc()).limit(50)).all()
    voices = db.scalars(select(VoiceSession).where(VoiceSession.customer_id == customer.id,
        VoiceSession.enquiry_id == enquiry_id, VoiceSession.organization_id == customer.organization_id)
        .order_by(VoiceSession.created_at.desc()).limit(50)).all()
    operations = None
    if settings.integration_enabled:
        from app.integration.bridge import customer_operations_view
        operations = customer_operations_view(db, customer, enquiry_id)
    response.headers['Cache-Control'] = 'no-store'
    return {'operations': operations, 'enquiry_id': enquiry.id, 'enquiry_status': enquiry.status,
        'simulation_enabled': settings.app_env in {'development', 'testing'},
        'voice_ai_provider': settings.voice_ai_provider,
        'voice_enabled': settings.app_env in {'development', 'testing'} and settings.voice_provider == 'simulation',
        'follow_up_enabled': settings.app_env in {'development', 'testing'} and settings.follow_up_enabled,
        'follow_up': plan_view(db, plan_for(db, enquiry_id)), 'lead_review': review_view(review_for(db, enquiry_id)),
        'voice_sessions': [voice_view(db, v, False) for v in voices],
        'appointments': [appointment_view(a) for a in appointments]}


@router.post('/{enquiry_id}/follow-up/start', dependencies=mutation)
def start_follow_up(enquiry_id: UUID, response: Response, user: User = Depends(customer_role), db: Session = Depends(get_db)):
    simulation_required()
    customer = customer_account(db, user)
    plan = enroll_follow_up(db, customer, enquiry_id)
    if plan is None:
        raise HTTPException(409, 'Follow-up requires completed analysis, active enquiry and eligible communication consent')
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return plan_view(db, plan)


@router.post('/{enquiry_id}/follow-up/stop', dependencies=mutation)
def stop_follow_up(enquiry_id: UUID, response: Response, user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = lock_customer(db, customer_account(db, user).id)
    owned_enquiry(db, customer, enquiry_id, lock=True)
    plan = plan_for(db, enquiry_id)
    if plan is None:
        raise HTTPException(404, 'No follow-up plan')
    stop_plan(db, plan, 'customer_stopped')
    if plan.status == 'escalated':
        plan.status = 'stopped'
        plan.reason = 'customer_stopped'
    review = review_for(db, enquiry_id)
    if review and review.status == 'pending':
        review.status = 'withdrawn'
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return plan_view(db, plan)


@router.post('/{enquiry_id}/voice/sessions', dependencies=mutation)
def open_voice(enquiry_id: UUID, payload: RequestId, response: Response,
               user: User = Depends(customer_role), db: Session = Depends(get_db)):
    voice = start_voice(db, customer_account(db, user), enquiry_id, payload.request_id)
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return voice_view(db, voice)


@router.get('/{enquiry_id}/voice/sessions/{session_id}')
def get_voice(enquiry_id: UUID, session_id: UUID, response: Response,
              user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = customer_account(db, user)
    voice = owned_voice(db, customer, enquiry_id, session_id)
    response.headers['Cache-Control'] = 'no-store'
    return voice_view(db, voice)


@router.post('/{enquiry_id}/voice/sessions/{session_id}/turns', dependencies=mutation)
def add_voice_turn(enquiry_id: UUID, session_id: UUID, payload: VoiceInput, response: Response,
                   user: User = Depends(customer_role), db: Session = Depends(get_db)):
    turn, voice = voice_turn(db, customer_account(db, user), enquiry_id, session_id, payload.request_id, payload.content)
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return voice_view(db, voice)


@router.post('/{enquiry_id}/voice/sessions/{session_id}/end', dependencies=mutation)
def end_voice(enquiry_id: UUID, session_id: UUID, response: Response,
              user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = lock_customer(db, customer_account(db, user).id)
    voice = owned_voice(db, customer, enquiry_id, session_id, lock=True)
    if voice.status == 'active':
        voice.status = 'completed'
        voice.outcome = 'ended_by_customer'
        voice.ended_at = utc_now()
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return voice_view(db, voice)


@router.post('/{enquiry_id}/appointments', dependencies=mutation, status_code=201)
def request_appointment(enquiry_id: UUID, payload: AppointmentInput, response: Response,
                        user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = lock_customer(db, customer_account(db, user).id)
    enquiry = owned_enquiry(db, customer, enquiry_id, lock=True)
    existing = db.scalar(select(AppointmentRequest).where(AppointmentRequest.customer_id == customer.id,
        AppointmentRequest.request_id == payload.request_id))
    if existing:
        if (existing.enquiry_id != enquiry_id or existing.mode != payload.mode or existing.preferred_at != payload.preferred_at
                or existing.location != payload.location or existing.note != payload.note):
            raise HTTPException(409, 'Request identifier already used')
        response.headers['Cache-Control'] = 'no-store'
        return appointment_view(existing)
    active_enquiry(customer, enquiry)
    now = utc_now()
    if not now < payload.preferred_at <= now + timedelta(days=180):
        raise HTTPException(422, 'Choose a future time within 180 days')
    if payload.mode == 'branch_visit' and not payload.location:
        raise HTTPException(422, 'Enter your preferred city or branch')
    appointment = AppointmentRequest(organization_id=customer.organization_id, customer_id=customer.id,
        enquiry_id=enquiry_id, request_id=payload.request_id, mode=payload.mode, preferred_at=payload.preferred_at,
        location=payload.location, note=payload.note)
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    response.headers['Cache-Control'] = 'no-store'
    return appointment_view(appointment)


@router.post('/{enquiry_id}/appointments/{appointment_id}/cancel', dependencies=mutation)
def cancel_appointment(enquiry_id: UUID, appointment_id: UUID, response: Response,
                       user: User = Depends(customer_role), db: Session = Depends(get_db)):
    customer = lock_customer(db, customer_account(db, user).id)
    owned_enquiry(db, customer, enquiry_id)
    appointment = db.scalar(select(AppointmentRequest).where(AppointmentRequest.id == appointment_id,
        AppointmentRequest.customer_id == customer.id, AppointmentRequest.enquiry_id == enquiry_id,
        AppointmentRequest.organization_id == customer.organization_id).with_for_update().execution_options(populate_existing=True))
    if appointment is None:
        raise HTTPException(404, 'Appointment request not found')
    if appointment.status not in {'requested', 'confirmed', 'cancelled'}:
        raise HTTPException(409, 'Appointment request cannot be cancelled')
    appointment.status = 'cancelled'
    if settings.integration_enabled:
        from app.integration.bridge import cancel_linked_appointment
        cancel_linked_appointment(db, appointment)
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return appointment_view(appointment)


def staff_record(db, model, record_id, user):
    row = db.scalar(select(model).where(model.id == record_id, model.organization_id == user.organization_id))
    if row is None:
        raise HTTPException(404, 'Record not found')
    customer = lock_customer(db, row.customer_id)
    if customer.organization_id != user.organization_id:
        raise HTTPException(404, 'Record not found')
    enquiry = owned_enquiry(db, customer, row.enquiry_id, lock=True)
    row = db.scalar(select(model).where(model.id == record_id, model.organization_id == user.organization_id)
        .with_for_update().execution_options(populate_existing=True))
    return row, customer, enquiry


@staff_router.get('/review-queue')
def staff_queue(response: Response, user: User = Depends(staff_role), db: Session = Depends(get_db)):
    if settings.integration_enabled:
        raise HTTPException(409, "Use the Hollovest staff operations workspace")
    def rows(model):
        return db.execute(select(model, Customer, Enquiry).join(Customer, model.customer_id == Customer.id)
            .join(Enquiry, model.enquiry_id == Enquiry.id)
            .where(model.organization_id == user.organization_id, Customer.organization_id == user.organization_id,
                Enquiry.customer_id == Customer.id)
            .order_by(model.created_at.desc()).limit(100)).all()
    def context(customer, enquiry):
        return {'customer_name': customer.full_name, 'requirement': enquiry.requirement_text,
                'customer_active': customer.is_active, 'enquiry_status': enquiry.status,
                'preferences': get_communication_preferences(db, customer.id).model_dump()}
    response.headers['Cache-Control'] = 'no-store'
    return {'leads': [{**review_view(r), **context(c, e), 'decision_note': r.decision_note} for r, c, e in rows(LeadReview)],
        'appointments': [{**appointment_view(a), **context(c, e)} for a, c, e in rows(AppointmentRequest)]}


@staff_router.post('/leads/{review_id}/decision', dependencies=mutation)
def decide_lead(review_id: UUID, payload: ReviewDecision, response: Response,
                user: User = Depends(staff_role), db: Session = Depends(get_db)):
    if settings.integration_enabled:
        raise HTTPException(409, "Use the Hollovest staff operations workspace")
    review, customer, enquiry = staff_record(db, LeadReview, review_id, user)
    if review.status != 'pending':
        raise HTTPException(409, 'Lead review has already been resolved')
    if payload.decision == 'approved':
        active_enquiry(customer, enquiry)
    review.status = payload.decision
    review.decision_by = user.id
    review.decision_note = payload.note
    review.decided_at = utc_now()
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return review_view(review)


@staff_router.post('/appointments/{appointment_id}/decision', dependencies=mutation)
def decide_appointment(appointment_id: UUID, payload: AppointmentDecision, response: Response,
                       user: User = Depends(staff_role), db: Session = Depends(get_db)):
    if settings.integration_enabled:
        raise HTTPException(409, "Use the Hollovest staff operations workspace")
    appointment, customer, enquiry = staff_record(db, AppointmentRequest, appointment_id, user)
    if appointment.status != 'requested':
        raise HTTPException(409, 'Appointment request has already been resolved')
    if payload.decision == 'confirmed':
        active_enquiry(customer, enquiry)
        if appointment.preferred_at <= utc_now():
            raise HTTPException(409, 'Preferred appointment time has passed')
    appointment.status = payload.decision
    appointment.decision_by = user.id
    appointment.decision_note = payload.note
    appointment.decided_at = utc_now()
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return appointment_view(appointment)
