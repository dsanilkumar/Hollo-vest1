"""Explicit development-only simulation clock; never sends external messages."""
from sqlalchemy import select
from fastapi import HTTPException
from app.core.config import settings
from app.journey.models import FollowUpPlan
from app.journey.policy import FOLLOW_UP_PREFIX
from app.journey.services import process_one_follow_up, process_one_voice_dispatch
from app.communications.models import CommunicationDispatch
from app.communications.delivery import process_one_dispatch


def preview_enabled():
    return (not settings.staff_approval_required and settings.app_env == 'development' and settings.follow_up_enabled
            and settings.whatsapp_provider in {'simulation', 'disabled'}
            and not settings.whatsapp_webhook_enabled)


def advance_preview(db, enquiry_id, day):
    if not preview_enabled():
        raise HTTPException(403, 'Preview is only available in development simulation mode')
    if day not in (1, 2, 3, 4):
        raise HTTPException(422, 'Choose day 1, 2, 3 or 4')
    plan = db.scalar(select(FollowUpPlan).where(FollowUpPlan.organization_id == settings.organization_id,
        FollowUpPlan.enquiry_id == enquiry_id))
    if not plan or plan.status not in {'active','waiting'} or plan.next_day != day:
        raise HTTPException(409, 'No eligible plan for this enquiry/day. Advance in order; stopped or escalated plans cannot advance.')
    plan_id, clock = plan.id, plan.next_due_at
    if not process_one_follow_up(db, now=clock, plan_id=plan_id):
        raise HTTPException(409, 'No due plan processed; refresh before retrying.')
    if day <= 3:
        rows = db.scalars(select(CommunicationDispatch).where(CommunicationDispatch.organization_id == settings.organization_id,
            CommunicationDispatch.enquiry_id == enquiry_id,
            CommunicationDispatch.purpose == FOLLOW_UP_PREFIX + str(day))).all()
        for row in rows:
            if row.channel == 'whatsapp':
                process_one_dispatch(db, now=clock, dispatch_id=row.id)
            elif row.channel == 'phone':
                process_one_voice_dispatch(db, now=clock, dispatch_id=row.id)
    db.refresh(plan)
    return {'enquiry_id': str(enquiry_id), 'day': day, 'status': plan.status, 'next_day': plan.next_day,
            'message': 'Simulation clock advanced. No external communication was sent.'}
