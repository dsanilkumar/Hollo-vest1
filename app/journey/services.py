from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.customer.models import Customer, Enquiry
from app.communications.models import CommunicationDispatch, IncomingCommunication
from app.communications.consent_service import lock_customer, has_communication_consent
from app.communications.response_classifier import classify_customer_response
from app.journey.voice_advisor import choose_voice_reply
from app.journey.models import FollowUpPlan, FollowUpStep, VoiceSession, VoiceTurn, LeadReview, AppointmentRequest
from app.journey.policy import (utc_now, follow_up_schedule, within_follow_up_window,
                                voice_opening, follow_up_message,
                                TERMINAL_ENQUIRIES, FOLLOW_UP_PREFIX)


def development_mode():
    return settings.app_env in {'development', 'testing'}


def simulation_required():
    if not development_mode():
        raise HTTPException(503, 'Journey simulation is disabled outside development')


def owned_enquiry(db, customer, enquiry_id, lock=False):
    if customer.organization_id != settings.organization_id:
        raise HTTPException(404, 'Enquiry not found')
    statement = select(Enquiry).where(Enquiry.id == enquiry_id, Enquiry.customer_id == customer.id)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    enquiry = db.scalar(statement)
    if enquiry is None:
        raise HTTPException(404, 'Enquiry not found')
    return enquiry


def active_enquiry(customer, enquiry):
    if not customer.is_active or enquiry.status in TERMINAL_ENQUIRIES:
        raise HTTPException(409, 'Enquiry is no longer active')


def plan_for(db, enquiry_id):
    return db.scalar(select(FollowUpPlan).where(FollowUpPlan.enquiry_id == enquiry_id))


def review_for(db, enquiry_id):
    return db.scalar(select(LeadReview).where(LeadReview.enquiry_id == enquiry_id))


def allowed_channels(db, customer):
    result = []
    if settings.whatsapp_provider == 'simulation' and has_communication_consent(db, customer.id, 'whatsapp'):
        result.append('whatsapp')
    if settings.voice_provider == 'simulation' and has_communication_consent(db, customer.id, 'phone'):
        result.append('phone')
    return result


def stop_plan(db, plan, reason, state='stopped'):
    if plan is None:
        return
    if plan.status in {'active', 'waiting'}:
        plan.status = state
        plan.reason = reason
    now = utc_now()
    db.execute(update(FollowUpStep).where(FollowUpStep.plan_id == plan.id,
        FollowUpStep.status == 'scheduled').values(status='cancelled', reason=reason, processed_at=now))
    db.execute(update(CommunicationDispatch).where(CommunicationDispatch.enquiry_id == plan.enquiry_id,
        CommunicationDispatch.purpose.like(FOLLOW_UP_PREFIX + '%'),
        CommunicationDispatch.status == 'pending').values(status='cancelled', last_error=reason, processed_at=now))


def on_consent_withdrawal(db, customer_id, channel):
    if channel not in {'phone', 'whatsapp'}:
        return
    plans = db.scalars(select(FollowUpPlan).where(FollowUpPlan.customer_id == customer_id,
        FollowUpPlan.status.in_(['active', 'waiting']))).all()
    for plan in plans:
        plan.channels = [c for c in plan.channels if c != channel]
        if not plan.channels:
            stop_plan(db, plan, 'consent_withdrawn')
    if channel == 'phone':
        db.execute(update(VoiceSession).where(VoiceSession.customer_id == customer_id,
            VoiceSession.status == 'active').values(status='cancelled', outcome='opt_out', ended_at=utc_now()))


def record_signal(db, customer, enquiry_id, classification, source, is_simulated):
    if classification not in {'interested', 'contact_request', 'not_interested', 'opt_out'}:
        return
    if classification == 'opt_out':
        plans = db.scalars(select(FollowUpPlan).where(FollowUpPlan.customer_id == customer.id,
            FollowUpPlan.status.in_(['active', 'waiting', 'escalated']))).all()
        for plan in plans:
            stop_plan(db, plan, 'customer_opt_out')
            if plan.status == 'escalated':
                plan.status = 'stopped'
                plan.reason = 'customer_opt_out'
        db.execute(update(LeadReview).where(LeadReview.customer_id == customer.id,
            LeadReview.status == 'pending').values(status='withdrawn'))
        db.execute(update(CommunicationDispatch).where(CommunicationDispatch.customer_id == customer.id,
            CommunicationDispatch.purpose.like(FOLLOW_UP_PREFIX + '%'),
            CommunicationDispatch.status == 'pending').values(status='cancelled', last_error='customer_opt_out', processed_at=utc_now()))
        return
    if enquiry_id is None or not is_simulated or not development_mode():
        return
    enquiry = owned_enquiry(db, customer, enquiry_id)
    if not customer.is_active or enquiry.status in TERMINAL_ENQUIRIES:
        return
    plan = plan_for(db, enquiry_id)
    review = review_for(db, enquiry_id)
    if classification == 'not_interested':
        stop_plan(db, plan, 'not_interested')
        if plan and plan.status == 'escalated':
            plan.status = 'stopped'
            plan.reason = 'not_interested'
        if review and review.status == 'pending':
            review.status = 'withdrawn'
        return
    if review is None:
        db.add(LeadReview(organization_id=customer.organization_id, customer_id=customer.id,
            enquiry_id=enquiry_id, signal=classification, source=source, is_simulated=True))
    elif review.status == 'pending':
        review.signal = classification
        review.source = source
    stop_plan(db, plan, 'team_leader_review', 'escalated')


def enroll_follow_up(db, customer, enquiry_id, now=None):
    if not development_mode() or not settings.follow_up_enabled:
        return None
    customer = lock_customer(db, customer.id)
    enquiry = owned_enquiry(db, customer, enquiry_id, lock=True)
    existing = plan_for(db, enquiry_id)
    if existing is not None:
        return existing
    if not customer.is_active or enquiry.status in TERMINAL_ENQUIRIES:
        return None
    if not (enquiry.extracted_requirements or {}).get('analysis_completed'):
        return None
    if review_for(db, enquiry_id) is not None:
        return None
    negative = db.scalar(select(IncomingCommunication.id).where(
        IncomingCommunication.customer_id == customer.id,
        IncomingCommunication.enquiry_id == enquiry_id,
        IncomingCommunication.classification.in_(['opt_out', 'not_interested'])).limit(1))
    voice_negative = db.scalar(select(VoiceSession.id).where(VoiceSession.customer_id == customer.id,
        VoiceSession.enquiry_id == enquiry_id, VoiceSession.outcome.in_(['opt_out', 'not_interested'])).limit(1))
    if negative is not None or voice_negative is not None:
        return None
    channels = allowed_channels(db, customer)
    if not channels:
        return None
    times = follow_up_schedule(now or utc_now())
    plan = FollowUpPlan(organization_id=customer.organization_id, customer_id=customer.id,
        enquiry_id=enquiry.id, channels=channels, next_day=1, next_due_at=times[0], status='active')
    db.add(plan)
    db.flush()
    db.add_all([FollowUpStep(plan_id=plan.id, day=i+1, scheduled_at=when, status='scheduled', channels=[])
        for i, when in enumerate(times)])
    db.flush()
    return plan


def process_one_follow_up(db: Session, now=None, plan_id=None):
    if not development_mode() or not settings.follow_up_enabled:
        return False
    now = now or utc_now()
    try:
        statement = select(FollowUpPlan.id, FollowUpPlan.customer_id).where(
            FollowUpPlan.organization_id == settings.organization_id,
            FollowUpPlan.status.in_(['active', 'waiting']), FollowUpPlan.next_due_at <= now)
        if plan_id is not None:
            statement = statement.where(FollowUpPlan.id == plan_id)
        candidate = db.execute(statement.order_by(FollowUpPlan.next_due_at, FollowUpPlan.id).limit(1)).first()
        if candidate is None:
            db.commit()
            return False
        customer = db.scalar(select(Customer).where(Customer.id == candidate.customer_id,
            Customer.organization_id == settings.organization_id).with_for_update(skip_locked=True).execution_options(populate_existing=True))
        if customer is None:
            db.rollback()
            return False
        plan = db.scalar(select(FollowUpPlan).where(FollowUpPlan.id == candidate.id,
            FollowUpPlan.status.in_(['active', 'waiting']), FollowUpPlan.next_due_at <= now)
            .with_for_update(skip_locked=True).execution_options(populate_existing=True))
        if plan is None:
            db.rollback()
            return False
        enquiry = owned_enquiry(db, customer, plan.enquiry_id, lock=True)
        if not customer.is_active or enquiry.status in TERMINAL_ENQUIRIES:
            stop_plan(db, plan, 'enquiry_inactive')
        elif review_for(db, enquiry.id) is not None:
            stop_plan(db, plan, 'team_leader_review', 'escalated')
        elif not (channels := [c for c in allowed_channels(db, customer) if c in plan.channels]):
            stop_plan(db, plan, 'no_enabled_consented_channels')
        elif plan.status == 'waiting':
            plan.status = 'completed'
            plan.reason = 'three_day_window_finished'
        else:
            step = db.scalar(select(FollowUpStep).where(FollowUpStep.plan_id == plan.id,
                FollowUpStep.day == plan.next_day))
            if step is None or step.status != 'scheduled':
                raise RuntimeError('Invalid follow-up schedule')
            step.processed_at = now
            if not within_follow_up_window(step.scheduled_at, now):
                step.status = 'skipped'
                step.reason = 'contact_window_expired'
            else:
                for channel in channels:
                    purpose = FOLLOW_UP_PREFIX + str(step.day)
                    found = db.scalar(select(CommunicationDispatch.id).where(
                        CommunicationDispatch.enquiry_id == enquiry.id,
                        CommunicationDispatch.channel == channel, CommunicationDispatch.purpose == purpose))
                    if found is None:
                        db.add(CommunicationDispatch(organization_id=customer.organization_id,
                            customer_id=customer.id, enquiry_id=enquiry.id, channel=channel, purpose=purpose,
                            recipient=customer.phone, content=follow_up_message(step.day) if channel == 'whatsapp' else voice_opening(enquiry, step.day),
                            provider='simulation' if channel == 'whatsapp' else 'voice_simulation',
                            status='pending', scheduled_at=step.scheduled_at))
                step.status = 'queued'
                step.channels = channels
            plan.next_day += 1
            if plan.next_day == 4:
                plan.status = 'waiting'
                plan.next_due_at = step.scheduled_at + timedelta(days=1)
            else:
                next_step = db.scalar(select(FollowUpStep).where(FollowUpStep.plan_id == plan.id,
                    FollowUpStep.day == plan.next_day))
                plan.next_due_at = next_step.scheduled_at
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def create_voice_session(db, customer, enquiry, request_id, dispatch_id=None, opening=None):
    existing = db.scalar(select(VoiceSession).where(VoiceSession.customer_id == customer.id,
        VoiceSession.request_id == request_id))
    if existing:
        if existing.enquiry_id != enquiry.id:
            raise HTTPException(409, 'Request identifier already used')
        return existing
    if dispatch_id is None:
        active = db.scalar(select(VoiceSession).where(VoiceSession.customer_id == customer.id,
            VoiceSession.enquiry_id == enquiry.id, VoiceSession.status == 'active').order_by(VoiceSession.created_at.desc()).limit(1))
        if active:
            # Consolidate any pre-upgrade duplicates without deleting transcripts.
            db.execute(update(VoiceSession).where(VoiceSession.customer_id == customer.id,
                VoiceSession.enquiry_id == enquiry.id, VoiceSession.status == 'active', VoiceSession.id != active.id)
                .values(status='cancelled', ended_at=utc_now()))
            return active
    else:
        # Each scheduled call has its own record; close the previous active simulation.
        db.execute(update(VoiceSession).where(VoiceSession.customer_id == customer.id,
            VoiceSession.enquiry_id == enquiry.id, VoiceSession.status == 'active').values(status='cancelled', ended_at=utc_now()))
    session = VoiceSession(organization_id=customer.organization_id, customer_id=customer.id,
        enquiry_id=enquiry.id, dispatch_id=dispatch_id, request_id=request_id,
        opening=opening or voice_opening(enquiry), status='active', is_simulated=True)
    db.add(session)
    db.flush()
    return session


def start_voice(db, customer, enquiry_id, request_id):
    simulation_required()
    if settings.voice_provider != 'simulation':
        raise HTTPException(503, 'Voice simulation is disabled')
    customer = lock_customer(db, customer.id)
    enquiry = owned_enquiry(db, customer, enquiry_id, lock=True)
    active_enquiry(customer, enquiry)
    if not has_communication_consent(db, customer.id, 'phone'):
        raise HTTPException(403, 'Telephone permission is required')
    return create_voice_session(db, customer, enquiry, request_id)


def owned_voice(db, customer, enquiry_id, session_id, lock=False):
    statement = select(VoiceSession).where(VoiceSession.id == session_id,
        VoiceSession.organization_id == customer.organization_id, VoiceSession.customer_id == customer.id,
        VoiceSession.enquiry_id == enquiry_id)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    session = db.scalar(statement)
    if session is None:
        raise HTTPException(404, 'Voice session not found')
    return session


def voice_turn(db, customer, enquiry_id, session_id, request_id, content):
    simulation_required()
    if settings.voice_provider != 'simulation':
        raise HTTPException(503, 'Voice simulation is disabled')
    customer = lock_customer(db, customer.id)
    enquiry = owned_enquiry(db, customer, enquiry_id, lock=True)
    session = owned_voice(db, customer, enquiry_id, session_id, lock=True)
    existing = db.scalar(select(VoiceTurn).where(VoiceTurn.session_id == session.id,
        VoiceTurn.request_id == request_id))
    if existing:
        if existing.customer_text != content:
            raise HTTPException(409, 'Request identifier already used')
        return existing, session
    active_enquiry(customer, enquiry)
    if session.status != 'active':
        raise HTTPException(409, 'Voice session has ended')
    if not has_communication_consent(db, customer.id, 'phone'):
        raise HTTPException(403, 'Telephone permission is required')
    classification = classify_customer_response(content).classification
    count = db.scalar(select(func.count()).select_from(VoiceTurn).where(VoiceTurn.session_id == session.id)) or 0
    questions = (enquiry.extracted_requirements or {}).get('analysis', {}).get('follow_up_questions', [])
    context = {'requirement': enquiry.requirement_text[:1000], 'matches': [], 'history': []}
    if classification in {'question', 'unclear'} and count < 7:
        history = db.scalars(select(VoiceTurn).where(VoiceTurn.session_id == session.id).order_by(VoiceTurn.created_at.desc(), VoiceTurn.id.desc()).limit(4)).all()
        context['history'] = [{'customer': t.customer_text[:500], 'assistant': t.assistant_text[:500]} for t in reversed(history)]
        from app.customer.services.matching_service import find_customer_matches
        try:
            result = find_customer_matches(db, customer, enquiry.id, limit=3)
            context['matches'] = [f"{m.property.title}, {m.property.location}, {m.property.city}, INR {m.property.price:,.0f} ({m.property.price_basis}), {m.property.area_sqft:,.0f} sqft" for m in result.matches]
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
    reply, done, reply_provider = choose_voice_reply(content, classification, questions, count+1, context=context)
    turn = VoiceTurn(session_id=session.id, request_id=request_id, customer_text=content,
        assistant_text=reply, reply_provider=reply_provider, classification=classification)
    db.add(turn)
    if classification == 'opt_out':
        from app.communications.consent_service import record_communication_preference
        record_communication_preference(db, customer.id, 'phone', False, 'voice_simulation')
    record_signal(db, customer, enquiry.id, classification, 'voice_simulation', True)
    if done:
        session.status = 'completed'
        session.outcome = classification
        session.ended_at = utc_now()
    db.flush()
    return turn, session


def process_one_voice_dispatch(db, now=None, dispatch_id=None):
    if not development_mode() or settings.voice_provider != 'simulation':
        return False
    now = now or utc_now()
    try:
        statement = select(CommunicationDispatch.id, CommunicationDispatch.customer_id).where(
            CommunicationDispatch.organization_id == settings.organization_id,
            CommunicationDispatch.channel == 'phone', CommunicationDispatch.provider == 'voice_simulation',
            CommunicationDispatch.status == 'pending', CommunicationDispatch.scheduled_at <= now)
        if dispatch_id is not None:
            statement = statement.where(CommunicationDispatch.id == dispatch_id)
        candidate = db.execute(statement.order_by(CommunicationDispatch.scheduled_at, CommunicationDispatch.id).limit(1)).first()
        if candidate is None:
            db.commit()
            return False
        customer = db.scalar(select(Customer).where(Customer.id == candidate.customer_id,
            Customer.organization_id == settings.organization_id).with_for_update(skip_locked=True).execution_options(populate_existing=True))
        if customer is None:
            db.rollback()
            return False
        dispatch = db.scalar(select(CommunicationDispatch).where(CommunicationDispatch.id == candidate.id,
            CommunicationDispatch.customer_id == customer.id, CommunicationDispatch.status == 'pending')
            .with_for_update(skip_locked=True).execution_options(populate_existing=True))
        if dispatch is None:
            db.rollback()
            return False
        enquiry = owned_enquiry(db, customer, dispatch.enquiry_id, lock=True)
        reason = None
        if not customer.is_active or enquiry.status in TERMINAL_ENQUIRIES:
            reason = 'enquiry_inactive'
        elif not has_communication_consent(db, customer.id, 'phone'):
            reason = 'telephone_permission_unavailable'
        elif customer.phone != dispatch.recipient:
            reason = 'recipient_changed'
        elif dispatch.purpose.startswith(FOLLOW_UP_PREFIX) and (not settings.follow_up_enabled or not within_follow_up_window(dispatch.scheduled_at, now)):
            reason = 'contact_window_expired_or_disabled'
        if reason:
            dispatch.status = 'cancelled'
            dispatch.last_error = reason
        else:
            create_voice_session(db, customer, enquiry, dispatch.id, dispatch.id, opening=dispatch.content)
            dispatch.status = 'simulated'
            dispatch.last_error = None
        dispatch.processed_at = now
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
