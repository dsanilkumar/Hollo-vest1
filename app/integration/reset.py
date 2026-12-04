"""Explicit, development-only reset of customer-linked workflow records."""
import os
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from typing import Literal
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import require_request_header, require_roles
from app.shared.models import User, UserRole
from app.customer.services.customer_service import get_customer_for_user
from operations_app.core.database import get_db as staff_db
from operations_app.operations.business_router import actor_for
from operations_app.auth.models import User as StaffUser
from operations_app.auth.management import add_audit_log

router = APIRouter(tags=['Development workspace reset'])

class ResetInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation: Literal['RESET']


def reset_enabled():
    return (not os.getenv('RENDER') and settings.app_env in {'development', 'testing'} and settings.integration_enabled
            and settings.whatsapp_provider != 'meta' and not settings.whatsapp_webhook_enabled)


def require_enabled():
    if not reset_enabled():
        raise HTTPException(403, 'Workspace reset is only available in integrated development simulation mode')


def reset_records(db: Session, org: UUID, customer_id: UUID | None = None):
    require_enabled()
    if org != settings.organization_id:
        raise HTTPException(403, 'Organization access denied')
    if db.get_bind().dialect.name != 'postgresql':
        raise HTTPException(503, 'Reset requires PostgreSQL')
    # Lock existing customers in a stable order. All bridge writers lock the same customer rows.
    params = {'org': org}
    scope = 'organization_id = :org'
    if customer_id is not None:
        scope += ' AND id = :customer'; params['customer'] = customer_id
    customers = db.execute(text(f'SELECT id FROM public.customers WHERE {scope} ORDER BY id FOR UPDATE'), params).scalars().all()
    if not customers:
        return {'enquiries_removed': 0}
    # Freeze the selected customer population, including during admin reset.
    params = {'org': org, 'customers': customers}
    C = 'customer_id = ANY(:customers)'
    E = f'SELECT id FROM public.enquiries WHERE {C}'
    # Claim/finish routines can commit independently. Refuse reset while a claimed job exists.
    jobs = db.execute(text(f'SELECT id, status FROM public.automation_jobs WHERE organization_id = :org AND enquiry_id IN ({E}) FOR UPDATE'), params).all()
    if any(row.status == 'running' for row in jobs):
        raise HTTPException(409, 'A job is processing. Stop the worker and retry when the job finishes.')
    def run(sql):
        return db.execute(text(sql), params)
    # Only records explicitly linked to the selected customer enquiries are removed.
    leads = f'SELECT id FROM operations.lead_approvals WHERE organization_id = :org AND {C} AND enquiry_id IN ({E})'
    visits = f'SELECT id FROM operations.customer_visits WHERE organization_id = :org AND {C} AND enquiry_id IN ({E})'
    requests = f'SELECT id FROM public.appointment_requests WHERE organization_id = :org AND {C} AND enquiry_id IN ({E})'
    run(f'DELETE FROM operations.employee_assignments WHERE organization_id = :org AND (approval_id IN ({leads}) OR visit_id IN ({visits}))')
    run(f'DELETE FROM operations.appointments WHERE organization_id = :org AND customer_request_id IN ({requests})')
    run(f'DELETE FROM operations.lead_approvals WHERE id IN ({leads})')
    run(f'DELETE FROM operations.customer_visits WHERE id IN ({visits})')
    run(f'DELETE FROM public.voice_turns WHERE session_id IN (SELECT id FROM public.voice_sessions WHERE organization_id = :org AND {C})')
    run(f'DELETE FROM public.follow_up_steps WHERE plan_id IN (SELECT id FROM public.follow_up_plans WHERE organization_id = :org AND {C})')
    for table in ('voice_sessions','follow_up_plans','lead_reviews','appointment_requests','incoming_communications','communication_dispatches'):
        run(f'DELETE FROM public.{table} WHERE organization_id = :org AND {C}')
    run(f'DELETE FROM public.automation_jobs WHERE organization_id = :org AND enquiry_id IN ({E})')
    run(f'DELETE FROM public.messages WHERE conversation_id IN (SELECT id FROM public.conversations WHERE {C})')
    run(f'DELETE FROM public.conversations WHERE {C}')
    count = run(f'DELETE FROM public.enquiries WHERE {C}').rowcount
    return {'enquiries_removed': count}


@router.get('/api/v1/customer/workspace/reset-availability')
def customer_availability(response: Response, user: User = Depends(require_roles(UserRole.CUSTOMER))):
    response.headers['Cache-Control'] = 'no-store'
    return {'enabled': reset_enabled()}


@router.post('/api/v1/customer/workspace/reset', dependencies=[Depends(require_request_header)])
def customer_reset(payload: ResetInput, response: Response, user: User = Depends(require_roles(UserRole.CUSTOMER)), db: Session = Depends(get_db)):
    require_enabled()
    customer = get_customer_for_user(db, user)
    try:
        result = reset_records(db, customer.organization_id, customer.id)
        db.commit()
    except Exception:
        db.rollback(); raise
    response.headers['Cache-Control'] = 'no-store'
    return result


def admin_scope(actor):
    if actor.role not in {'company_admin', 'super_admin'} or (actor.role != 'super_admin' and actor.organization_id != settings.organization_id):
        raise HTTPException(403, 'Company administrator required')


@router.get('/api/v1/integration/reset-availability')
def admin_availability(actor: StaffUser = Depends(actor_for)):
    admin_scope(actor)
    return {'enabled': reset_enabled()}


@router.post('/api/v1/integration/reset')
def admin_reset(payload: ResetInput, actor: StaffUser = Depends(actor_for), db: Session = Depends(staff_db)):
    admin_scope(actor)
    try:
        result = reset_records(db, settings.organization_id)
        add_audit_log(db, 'development_customer_workspace_reset', actor=actor, organization_id=settings.organization_id, details=result)
        db.commit()
    except Exception:
        db.rollback(); raise
    return result
