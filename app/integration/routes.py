"""Role-scoped staff integration endpoints, using the existing operations auth."""
from typing import Literal
import re
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, EmailStr, model_validator
from sqlalchemy.orm import Session

from app.integration import bridge
from app.core.config import settings
from operations_app.auth.browser import get_browser_user, templates, no_cache
from operations_app.auth.models import User
from operations_app.core.database import get_db
from operations_app.operations.business_router import actor_for, organizations, response
from operations_app.operations import business_service as svc

router = APIRouter(tags=["Hollovest integration"])
API = "/api/v1/integration/organizations/{org}"


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["confirmed", "declined"]
    branch_id: UUID
    employee_id: UUID | None = None
    duration_minutes: int = Field(default=30, ge=15, le=180)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def employee_required(self):
        if self.decision == "confirmed" and self.employee_id is None:
            raise ValueError("Choose an employee to confirm the appointment")
        return self


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def one_contact(self):
        if bool(self.email) == bool(self.phone):
            raise ValueError("Supply one email or phone number")
        if self.phone:
            self.phone = re.sub(r"[\s().-]", "", self.phone)
            if re.fullmatch(r"[6-9]\d{9}", self.phone):
                self.phone = "+91" + self.phone
            if not re.fullmatch(r"\+[1-9]\d{7,14}", self.phone):
                raise ValueError("Enter a valid international phone number")
        return self


class Arrival(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: UUID
    enquiry_id: UUID
    branch_id: UUID


@router.get("/dashboard/customer-requests", include_in_schema=False)
def customer_requests(request: Request, db: Session = Depends(get_db)):
    actor = get_browser_user(request, db)
    if not actor:
        return no_cache(RedirectResponse("/login", status_code=303))
    svc.check_role(actor, svc.DESK)
    return no_cache(templates.TemplateResponse(request=request, name="customer_requests.html", context={
        "user": actor, "role_name": actor.role.replace("_", " ").title(),
        "organizations": [o for o in organizations(db, actor) if o.id == settings.organization_id],
        "integration_enabled": bridge.active_integration()}))


@router.get("/dashboard/customer-check-in", include_in_schema=False)
def customer_check_in_page(request: Request, db: Session = Depends(get_db)):
    actor = get_browser_user(request, db)
    if not actor:
        return no_cache(RedirectResponse("/login", status_code=303))
    svc.check_role(actor, svc.DESK)
    return no_cache(templates.TemplateResponse(request=request, name="customer_check_in.html", context={
        "user": actor, "role_name": actor.role.replace("_", " ").title(),
        "organizations": [o for o in organizations(db, actor) if o.id == settings.organization_id],
        "integration_enabled": bridge.active_integration()}))


@router.get(API + "/appointments")
def list_appointments(org: UUID, actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    return response({"records": bridge.appointment_request_rows(db, actor, org)})


@router.post(API + "/appointments/{request_id}/decision")
def resolve_appointment(org: UUID, request_id: UUID, data: Decision,
                        actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    try:
        return response(bridge.decide_request(db, actor, org, request_id, data))
    except Exception:
        db.rollback()
        raise


@router.post(API + "/customer-lookup")
def customer_lookup(org: UUID, data: Lookup, actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    result = bridge.lookup_customer(db, actor, org, str(data.email) if data.email else None, phone=data.phone)
    if result is None or (actor.role not in svc.ADMIN and not result["enquiries"]):
        raise HTTPException(404, "No active customer enquiries found in your scope")
    return response(result)


@router.post(API + "/check-in")
def customer_arrival(org: UUID, data: Arrival, actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    try:
        return response(bridge.check_in_customer(db, actor, org, data), 201)
    except Exception:
        db.rollback()
        raise


class FollowUpPreviewInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enquiry_id: UUID
    day: int = Field(ge=1, le=4)
    confirmation: Literal['SIMULATE']


@router.get(API + '/follow-up-preview')
def preview_plans(org: UUID, actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.journey.models import FollowUpPlan
    from app.journey.preview import preview_enabled
    bridge.scoped_org(org)
    svc.check_role(actor, svc.ADMIN)
    svc.organization(db, actor, org)
    if not preview_enabled():
        raise HTTPException(403, 'Simulation preview disabled')
    with SessionLocal() as customer_db:
        plans = customer_db.scalars(select(FollowUpPlan).where(FollowUpPlan.organization_id == org,
            FollowUpPlan.status.in_(['active','waiting'])).order_by(FollowUpPlan.created_at.desc()).limit(100)).all()
        return response({'records': [{'enquiry_id': str(p.enquiry_id), 'reference': str(p.enquiry_id)[:8].upper(),
            'next_day': p.next_day, 'status': p.status} for p in plans]})


@router.post(API + '/follow-up-preview')
def preview_day(org: UUID, data: FollowUpPreviewInput, actor: User = Depends(actor_for), db: Session = Depends(get_db)):
    from app.core.database import SessionLocal
    from app.journey.preview import advance_preview
    bridge.scoped_org(org)
    svc.check_role(actor, svc.ADMIN)
    svc.organization(db, actor, org)
    with SessionLocal() as customer_db:
        result = advance_preview(customer_db, data.enquiry_id, data.day)
    return response(result)
