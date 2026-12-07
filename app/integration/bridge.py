"""Cross-schema transactions for the customer-to-operations workflow.

Staff models use the operations search_path; customer tables are explicitly
qualified. The reverse view explicitly qualifies operations tables. No browser
credentials or unrestricted database proxy is exposed.
"""
from datetime import timedelta, timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import MetaData, select, update, insert, and_, func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.customer.models import Customer, Enquiry, Consent
from app.journey.models import LeadReview, AppointmentRequest, FollowUpPlan, VoiceSession
from app.communications.models import IncomingCommunication
from operations_app.auth.models import User as StaffUser
from operations_app.auth.management import add_audit_log
from operations_app.core.contracts import CustomerRequirement, QualifiedLead, ServiceType
from operations_app.core.security import utc_now
from operations_app.operations.models import Organization, Branch, Department
from operations_app.operations import business_models as m, business_schemas as schemas
from operations_app.operations import business_service as svc
_customer_metadata = MetaData()
C = Customer.__table__.to_metadata(_customer_metadata, schema='public')
E = Enquiry.__table__.to_metadata(_customer_metadata, schema='public')
R = LeadReview.__table__.to_metadata(_customer_metadata, schema='public')
Q = AppointmentRequest.__table__.to_metadata(_customer_metadata, schema='public')
F = FollowUpPlan.__table__.to_metadata(_customer_metadata, schema='public')
CONS = Consent.__table__.to_metadata(_customer_metadata, schema='public')
INCOMING = IncomingCommunication.__table__.to_metadata(_customer_metadata, schema='public')
VOICE = VoiceSession.__table__.to_metadata(_customer_metadata, schema='public')
_operations_metadata = MetaData()
O_LEAD = m.LeadApproval.__table__.to_metadata(_operations_metadata, schema='operations')
O_ASSIGN = m.Assignment.__table__.to_metadata(_operations_metadata, schema='operations')
O_VISIT = m.Visit.__table__.to_metadata(_operations_metadata, schema='operations')
O_APPT = m.Appointment.__table__.to_metadata(_operations_metadata, schema='operations')
O_EMP = m.Employee.__table__.to_metadata(_operations_metadata, schema='operations')
O_USER = StaffUser.__table__.to_metadata(_operations_metadata, schema='operations')
O_NOTICE = m.Notification.__table__.to_metadata(_operations_metadata, schema='operations')

def active_integration():
    return settings.integration_enabled and settings.app_env in {'development', 'testing'}

def scoped_org(org):
    if not active_integration() or org != settings.organization_id:
        raise HTTPException(404, 'Customer integration is not available for this organization')

def service_for(value):
    try:
        return ServiceType(value)
    except (ValueError, TypeError):
        return ServiceType.OTHER

def normalized(text):
    return ' '.join((text or '').casefold().split())

def aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

def select_branch(db, org, locality=None):
    """Exact city/name/code, then an explicit configured fallback; never pick a random branch."""
    branches = list(db.scalars(select(Branch).join(Organization, Organization.id == Branch.organization_id).where(Branch.organization_id == org, Branch.is_active.is_(True), Organization.is_active.is_(True)).order_by(Branch.code)))
    location = normalized(locality)
    matches = [b for b in branches if location and location in {normalized(b.name), normalized(b.code), normalized(b.city)}]
    if len(matches) == 1:
        return matches[0]
    if settings.integration_branch_id:
        configured = next((b for b in branches if b.id == settings.integration_branch_id), None)
        if configured and (not matches or configured in matches):
            return configured
    if not location and len(branches) == 1:
        return branches[0]
    return None

def lock_customer_row(db, org, customer_id):
    row = db.execute(select(C).where(C.c.id == customer_id, C.c.organization_id == org).with_for_update()).mappings().first()
    return row

def get_enquiry_row(db, customer, enquiry_id):
    return db.execute(select(E).where(E.c.id == enquiry_id, E.c.customer_id == customer['id'])).mappings().first()

def lead_contract(review, customer, enquiry):
    req = CustomerRequirement(organization_id=customer['organization_id'], service=service_for(enquiry['service_type']), city=enquiry['city'], locality=enquiry['location'], property_type=((enquiry['extracted_requirements'] or {}).get('analysis') or {}).get('requirements', {}).get('property_type'), area_sqft=enquiry['area_sqft'], budget_min=enquiry['budget_min'], budget_max=enquiry['budget_max'], timeline_days=enquiry['timeline_days'], description=enquiry['requirement_text'])
    simulation = '[SIMULATED INTEREST — DEVELOPMENT ONLY] ' if review['is_simulated'] else ''
    return QualifiedLead(event_id=review['id'], organization_id=customer['organization_id'], customer_id=customer['id'], enquiry_id=enquiry['id'], requirement=req, priority='hot', interest_score=90 if review['signal'] == 'contact_request' else 80, summary=f"{simulation}{customer['full_name']} — {review['signal'].replace('_', ' ')}. Requirement: {enquiry['requirement_text']}"[:5000], requested_human=review['signal'] == 'contact_request', created_at=aware(review['created_at']))

def sync_lead_reviews(db: Session, limit=50):
    """Retryable worker handoff. Stable review UUID and one atomic transaction per item."""
    if not active_integration():
        return 0
    org = settings.organization_id
    linked = m.LeadApproval
    candidates = db.execute(select(R.c.id, R.c.customer_id).outerjoin(linked, linked.customer_review_id == R.c.id).where(R.c.organization_id == org, (R.c.status == 'pending') & linked.id.is_(None) | (R.c.status == 'withdrawn') & linked.status.in_(['pending', 'more_information'])).order_by(R.c.created_at, R.c.id)).all()
    db.commit()
    count = 0
    for review_id, customer_id in candidates:
        if count >= limit:
            break
        try:
            customer = lock_customer_row(db, org, customer_id)
            if customer is None:
                db.rollback()
                continue
            review = db.execute(select(R).where(R.c.id == review_id, R.c.customer_id == customer_id, R.c.organization_id == org).with_for_update()).mappings().first()
            if not review:
                db.rollback()
                continue
            current = db.scalar(select(linked).where(linked.customer_review_id == review_id, linked.organization_id == org).with_for_update().execution_options(populate_existing=True))
            if review['status'] == 'withdrawn':
                if current and current.status in {'pending', 'more_information'}:
                    current.status = 'withdrawn'
                    current.decision_note = 'Customer withdrew interest or stopped follow-up'
                    current.decided_at = utc_now()
                    add_audit_log(db, 'customer_lead_withdrawn', organization_id=org, details={'record_id': str(current.id)})
                    count += 1
                db.commit()
                continue
            if current or review['status'] != 'pending' or (not customer['is_active']):
                db.rollback()
                continue
            enquiry = get_enquiry_row(db, customer, review['enquiry_id'])
            if not enquiry or enquiry['status'] in {'closed', 'converted'}:
                db.rollback()
                continue
            if not (enquiry['extracted_requirements'] or {}).get('analysis_completed'):
                db.rollback()
                continue
            branch = select_branch(db, org, enquiry['city'])
            if branch is None:
                db.rollback()
                continue
            payload = lead_contract(review, customer, enquiry)
            row = linked(organization_id=org, event_id=review_id, customer_review_id=review_id, customer_id=customer_id, enquiry_id=enquiry['id'], branch_id=branch.id, service=payload.requirement.service.value, payload=payload.model_dump(mode='json'), summary=payload.summary, interest_score=payload.interest_score, status='pending')
            db.add(row)
            db.flush()
            add_audit_log(db, 'customer_lead_handoff', organization_id=org, details={'record_id': str(row.id)})
            recipients = db.scalars(select(StaffUser.id).where(StaffUser.organization_id == org, StaffUser.is_active.is_(True), (StaffUser.role == 'team_leader') & (StaffUser.branch_id == branch.id) | (StaffUser.role == 'company_admin'))).all()
            for uid in recipients:
                svc.notify(db, org, uid, 'New customer enquiry awaiting lead review.')
            db.commit()
            count += 1
        except Exception:
            db.rollback()
            raise
    return count

def lock_linked_lead(db, row):
    """Called before locking a linked operations approval; consistent lock order."""
    if row.customer_review_id is None:
        return None
    scoped_org(row.organization_id)
    customer = lock_customer_row(db, row.organization_id, row.customer_id)
    if not customer or not customer['is_active']:
        raise HTTPException(409, 'Customer is no longer active')
    review = db.execute(select(R).where(R.c.id == row.customer_review_id, R.c.organization_id == row.organization_id, R.c.customer_id == row.customer_id, R.c.enquiry_id == row.enquiry_id).with_for_update()).mappings().first()
    enquiry = get_enquiry_row(db, customer, row.enquiry_id)
    if not review or review['status'] != 'pending' or (not enquiry) or (enquiry['status'] in {'closed', 'converted'}):
        raise HTTPException(409, 'Customer lead is no longer awaiting a decision')
    if review['source'] == 'staff_demo_interest':
        from app.integration.demo import local_demo_enabled, DEMO_CONTACTS
        if not local_demo_enabled() or DEMO_CONTACTS.get(customer['phone']) != (customer['email'] or '').lower():
            raise HTTPException(403, 'Simulated lead approvals are available only for local demo customers')
    return review

def write_lead_decision(db, row, note):
    if row.customer_review_id and row.status in {'approved', 'rejected'}:
        result = db.execute(update(R).where(R.c.id == row.customer_review_id, R.c.organization_id == row.organization_id, R.c.status == 'pending').values(status=row.status, decision_note=note, decided_at=utc_now()))
        if result.rowcount != 1:
            raise HTTPException(409, 'Customer review changed; reload before deciding')
        if row.status == 'approved':
            assigned = db.scalar(select(m.Assignment.id).where(m.Assignment.approval_id == row.id))
            db.execute(update(E).where(E.c.id == row.enquiry_id, E.c.status.in_(['new', 'analyzing', 'matched', 'follow_up', 'qualified', 'approval_pending'])).values(status='assigned' if assigned else 'qualified'))
        else:
            db.execute(update(E).where(E.c.id == row.enquiry_id, E.c.status == 'approval_pending').values(status='follow_up'))

def appointment_request_rows(db, actor, org):
    scoped_org(org)
    svc.check_role(actor, svc.DESK)
    svc.organization(db, actor, org)
    stmt = select(Q, C.c.full_name.label('customer_name'), E.c.requirement_text, E.c.service_type, E.c.city).select_from(Q).join(C, and_(Q.c.customer_id == C.c.id, C.c.organization_id == org)).join(E, and_(Q.c.enquiry_id == E.c.id, E.c.customer_id == C.c.id))
    rows = db.execute(stmt.where(Q.c.organization_id == org).order_by(Q.c.created_at.desc()).limit(200)).mappings().all()
    result = []
    for row in rows:
        branch = select_branch(db, org, row['location'] or row['city'])
        linked = db.scalar(select(m.Appointment).where(m.Appointment.organization_id == org, m.Appointment.customer_request_id == row['id']))
        branch_id = linked.branch_id if linked else branch.id if branch else None
        if actor.role not in svc.ADMIN and branch_id != actor.branch_id:
            continue
        result.append({k: row[k] for k in ('id', 'enquiry_id', 'customer_name', 'mode', 'preferred_at', 'location', 'note', 'status', 'service_type', 'requirement_text')} | {'suggested_branch_id': branch_id, 'appointment_id': linked.id if linked else None, 'appointment_status': linked.status if linked else None})
    return result

def lock_request(db, org, request_id):
    initial = db.execute(select(Q.c.customer_id).where(Q.c.id == request_id, Q.c.organization_id == org)).first()
    if not initial:
        raise HTTPException(404, 'Appointment request not found')
    customer = lock_customer_row(db, org, initial.customer_id)
    if not customer:
        raise HTTPException(404, 'Appointment request not found')
    row = db.execute(select(Q).where(Q.c.id == request_id, Q.c.organization_id == org, Q.c.customer_id == customer['id']).with_for_update()).mappings().first()
    return (customer, row)

def decide_request(db, actor, org, request_id, data):
    scoped_org(org)
    svc.check_role(actor, svc.DESK)
    svc.organization(db, actor, org)
    customer, req = lock_request(db, org, request_id)
    if req['status'] != 'requested':
        raise HTTPException(409, 'Appointment request already resolved')
    enquiry = get_enquiry_row(db, customer, req['enquiry_id'])
    if not enquiry:
        raise HTTPException(404, 'Enquiry not found')
    branch = svc.branch(db, actor, org, data.branch_id)
    suggested = select_branch(db, org, req['location'] or enquiry['city'])
    if actor.role not in svc.ADMIN and (not suggested or suggested.id != branch.id):
        raise HTTPException(404, 'Request is not routed to your branch')
    if req['mode'] == 'branch_visit' and normalized(req['location']) not in {normalized(branch.name), normalized(branch.code), normalized(branch.city)}:
        raise HTTPException(409, 'Choose a branch matching the requested city, name or code')
    appointment = None
    if data.decision == 'confirmed':
        if not customer['is_active'] or enquiry['status'] in {'closed', 'converted'}:
            raise HTTPException(409, 'Customer enquiry is not active')
        employee = svc.owned(db, m.Employee, actor, org, data.employee_id, True)
        department = db.get(Department, employee.department_id)
        if not department or not department.is_active or (not employee.is_available) or (service_for(enquiry['service_type']).value not in employee.skills):
            raise HTTPException(409, 'Choose an active employee with the required service skill')
        start = aware(req['preferred_at'])
        appointment = svc.create_appointment(db, actor, org, schemas.AppointmentInput(branch_id=branch.id, employee_id=employee.id, customer_name=customer['full_name'], starts_at=start, ends_at=start + timedelta(minutes=data.duration_minutes), notes=(req['note'] + '\n' + data.note)[:3000]), commit_now=False, customer_request_id=req['id'])
    db.execute(update(Q).where(Q.c.id == req['id'], Q.c.organization_id == org).values(status=data.decision, decision_note=data.note, decided_at=utc_now()))
    add_audit_log(db, 'customer_appointment_' + data.decision, actor=actor, organization_id=org, details={'request_id': str(req['id'])})
    db.commit()
    return {'status': data.decision, 'request_id': req['id'], 'appointment_id': appointment.id if appointment else None}

def cancel_linked_appointment(db, request):
    """Called in the customer's transaction after locking the request."""
    if not active_integration():
        return
    row = db.execute(select(O_APPT).where(O_APPT.c.customer_request_id == request.id, O_APPT.c.organization_id == request.organization_id).with_for_update()).mappings().first()
    if row and row['status'] == 'completed':
        raise HTTPException(409, 'Completed appointments cannot be cancelled')
    if row and row['status'] == 'scheduled':
        db.execute(update(O_APPT).where(O_APPT.c.id == row['id']).values(status='cancelled'))
        employee_id = db.scalar(select(O_EMP.c.user_id).where(O_EMP.c.id == row['employee_id'], O_EMP.c.organization_id == request.organization_id))
        if employee_id:
            db.execute(insert(O_NOTICE).values(id=uuid4(), organization_id=request.organization_id, user_id=employee_id, message='Customer cancelled their appointment request.'))

def lock_linked_appointment(db, row):
    if row.customer_request_id:
        scoped_org(row.organization_id)
        return lock_request(db, row.organization_id, row.customer_request_id)
    return None

def write_appointment_status(db, row):
    if row.customer_request_id and row.status == 'cancelled':
        db.execute(update(Q).where(Q.c.id == row.customer_request_id, Q.c.organization_id == row.organization_id, Q.c.status == 'confirmed').values(status='cancelled', decision_note='Cancelled by operations staff', decided_at=utc_now()))

def lookup_customer(db, actor, org, email=None, *, phone=None):
    scoped_org(org)
    svc.check_role(actor, svc.DESK)
    svc.organization(db, actor, org)
    criterion = C.c.phone == phone if phone else func.lower(C.c.email) == (email or '').casefold().strip()
    matches = db.execute(select(C.c.id, C.c.full_name).where(C.c.organization_id == org, C.c.is_active.is_(True), criterion).limit(2)).mappings().all()
    if not matches:
        return None
    if len(matches) > 1:
        raise HTTPException(409, 'Multiple contacts share this email. Search by exact phone instead.')
    customer = matches[0]
    rows = db.execute(select(E.c.id, E.c.service_type, E.c.requirement_text, E.c.status, E.c.city).where(E.c.customer_id == customer['id'], E.c.status.not_in(['closed', 'converted'])).order_by(E.c.created_at.desc()).limit(30)).mappings().all()
    if actor.role not in svc.ADMIN:
        rows = [row for row in rows if (b := select_branch(db, org, row['city'])) and b.id == actor.branch_id]
    return {**customer, 'enquiries': [dict(row) for row in rows]}

def check_in_customer(db, actor, org, data):
    scoped_org(org)
    svc.check_role(actor, svc.DESK)
    svc.branch(db, actor, org, data.branch_id)
    customer = lock_customer_row(db, org, data.customer_id)
    if not customer or not customer['is_active']:
        raise HTTPException(404, 'Active customer not found')
    enquiry = get_enquiry_row(db, customer, data.enquiry_id)
    if not enquiry or enquiry['status'] in {'closed', 'converted'}:
        raise HTTPException(404, 'Active enquiry not found')
    if actor.role not in svc.ADMIN:
        routed = select_branch(db, org, enquiry['city'])
        if not routed or routed.id != actor.branch_id:
            raise HTTPException(404, 'Enquiry is not routed to your branch')
    existing = db.scalar(select(m.Visit).where(m.Visit.organization_id == org, m.Visit.branch_id == data.branch_id, m.Visit.customer_id == data.customer_id, m.Visit.enquiry_id == data.enquiry_id, m.Visit.status.in_(['waiting', 'assigned'])))
    if existing:
        assigned = db.scalar(select(m.Assignment).where(m.Assignment.visit_id == existing.id))
        db.commit()
        return {'id': existing.id, 'status': existing.status, 'assignment_id': assigned.id if assigned else None}
    visit = m.Visit(organization_id=org, branch_id=data.branch_id, customer_name=customer['full_name'], customer_id=customer['id'], enquiry_id=enquiry['id'], service=service_for(enquiry['service_type']).value, requirement=enquiry['requirement_text'], status='waiting')
    db.add(visit)
    db.flush()
    svc.audit(db, actor, org, 'linked_customer_checked_in', visit)
    assignment = svc.assign(db, actor, org, visit_id=visit.id, commit_now=False)
    db.commit()
    return {'id': visit.id, 'status': visit.status, 'assignment_id': assignment.id if assignment else None}

def customer_operations_view(db, customer, enquiry_id):
    if not active_integration():
        return None
    scope = (O_LEAD.c.organization_id == customer.organization_id, O_LEAD.c.customer_id == customer.id, O_LEAD.c.enquiry_id == enquiry_id, O_LEAD.c.customer_review_id.is_not(None))
    lead = db.execute(select(O_LEAD.c.id, O_LEAD.c.status, O_LEAD.c.decided_at).where(*scope)).mappings().first()
    assignments = []
    if lead:
        assignments = db.execute(select(O_ASSIGN.c.status, O_USER.c.full_name.label('employee_name')).select_from(O_ASSIGN).join(O_EMP, and_(O_ASSIGN.c.employee_id == O_EMP.c.id, O_EMP.c.organization_id == customer.organization_id)).join(O_USER, O_USER.c.id == O_EMP.c.user_id).where(O_ASSIGN.c.organization_id == customer.organization_id, O_ASSIGN.c.approval_id == lead['id'])).mappings().all()
    visits = db.execute(select(O_VISIT.c.id, O_VISIT.c.status, O_VISIT.c.created_at, O_ASSIGN.c.status.label('assignment_status'), O_USER.c.full_name.label('employee_name')).select_from(O_VISIT).outerjoin(O_ASSIGN, and_(O_ASSIGN.c.visit_id == O_VISIT.c.id, O_ASSIGN.c.organization_id == customer.organization_id)).outerjoin(O_EMP, and_(O_ASSIGN.c.employee_id == O_EMP.c.id, O_EMP.c.organization_id == customer.organization_id)).outerjoin(O_USER, O_USER.c.id == O_EMP.c.user_id).where(O_VISIT.c.organization_id == customer.organization_id, O_VISIT.c.customer_id == customer.id, O_VISIT.c.enquiry_id == enquiry_id).order_by(O_VISIT.c.created_at.desc()).limit(20)).mappings().all()
    appointments = db.execute(select(O_APPT.c.customer_request_id, O_APPT.c.status, O_APPT.c.starts_at, O_APPT.c.ends_at).select_from(O_APPT).join(AppointmentRequest.__table__, O_APPT.c.customer_request_id == AppointmentRequest.id).where(O_APPT.c.organization_id == customer.organization_id, AppointmentRequest.organization_id == customer.organization_id, AppointmentRequest.customer_id == customer.id, AppointmentRequest.enquiry_id == enquiry_id)).mappings().all()
    return {'lead': dict(lead) if lead else None, 'assignments': [dict(a) for a in assignments], 'visits': [dict(v) for v in visits], 'appointments': [dict(a) for a in appointments]}

def retry_approved_assignments(db, limit=20):
    """Retry approved leads only under a still-authorized prior approval."""
    if not active_integration() or not settings.auto_retry_assignments:
        return 0
    org = settings.organization_id
    candidates = db.execute(select(m.LeadApproval.id, m.LeadApproval.customer_id).outerjoin(m.Assignment, m.Assignment.approval_id == m.LeadApproval.id).where(m.LeadApproval.organization_id == org, m.LeadApproval.status == 'approved', m.LeadApproval.customer_review_id.is_not(None), m.Assignment.id.is_(None)).order_by(m.LeadApproval.created_at)).all()
    db.commit()
    assigned = 0
    for lead_id, customer_id in candidates:
        if assigned >= limit:
            break
        try:
            customer = lock_customer_row(db, org, customer_id)
            if not customer or not customer['is_active']:
                db.rollback()
                continue
            lead = db.scalar(select(m.LeadApproval).where(m.LeadApproval.id == lead_id, m.LeadApproval.organization_id == org, m.LeadApproval.status == 'approved').with_for_update())
            if not lead or db.scalar(select(m.Assignment.id).where(m.Assignment.approval_id == lead.id)):
                db.rollback()
                continue
            review = db.execute(select(R).where(R.c.id == lead.customer_review_id, R.c.organization_id == org, R.c.customer_id == customer_id, R.c.enquiry_id == lead.enquiry_id)).mappings().first()
            enquiry = get_enquiry_row(db, customer, lead.enquiry_id)
            if not review or review['status'] != 'approved' or (not review['is_simulated'] and (not review['source'].startswith('staff_verified_'))) or (not enquiry) or (enquiry['status'] in {'closed', 'converted', 'assigned'}):
                db.rollback()
                continue
            stopped = db.scalar(select(F.c.id).where(F.c.enquiry_id == lead.enquiry_id, F.c.status == 'stopped', F.c.reason != 'staff_approval_mode'))
            negative = db.scalar(select(INCOMING.c.id).where(INCOMING.c.customer_id == customer_id, INCOMING.c.classification.in_(['opt_out', 'not_interested']), (INCOMING.c.enquiry_id == lead.enquiry_id) | (INCOMING.c.classification == 'opt_out'), INCOMING.c.received_at >= review['created_at']).limit(1))
            voice_negative = db.scalar(select(VOICE.c.id).where(VOICE.c.customer_id == customer_id, VOICE.c.outcome.in_(['opt_out', 'not_interested']), (VOICE.c.enquiry_id == lead.enquiry_id) | (VOICE.c.outcome == 'opt_out'), VOICE.c.ended_at >= review['created_at']).limit(1))
            channel = review['source'].removeprefix('staff_verified_') if review['source'].startswith('staff_verified_') else 'phone' if review['source'] == 'voice_simulation' else 'whatsapp'
            consent = db.scalar(select(CONS.c.status).where(CONS.c.customer_id == customer_id, CONS.c.channel == channel, CONS.c.purpose == 'enquiry_follow_up').order_by(CONS.c.recorded_at.desc(), CONS.c.id.desc()).limit(1))
            actor = db.get(StaffUser, lead.decided_by) if lead.decided_by else None
            from app.integration.demo import local_demo_enabled, DEMO_CONTACTS
            demo_retry = review['is_simulated'] and review['source'] == 'staff_demo_interest' and local_demo_enabled() and (DEMO_CONTACTS.get(customer['phone']) == (customer['email'] or '').lower())
            if stopped or negative or voice_negative or (consent != 'granted' and (not demo_retry)) or (not actor) or (not actor.is_active) or (actor.role not in svc.LEAD):
                db.rollback()
                continue
            if actor.role != 'super_admin' and actor.organization_id != org or (actor.role == 'team_leader' and actor.branch_id != lead.branch_id):
                db.rollback()
                continue
            result = svc.assign(db, actor, org, approval_id=lead.id, commit_now=False, automated=True)
            if result is not None:
                db.execute(update(E).where(E.c.id == lead.enquiry_id, E.c.status.not_in(['closed', 'converted'])).values(status='assigned'))
                assigned += 1
            db.commit()
        except HTTPException:
            db.rollback()
        except Exception:
            db.rollback()
            raise
    return assigned
