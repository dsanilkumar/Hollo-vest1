from datetime import timedelta, timezone
from uuid import UUID
from hmac import compare_digest
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from operations_app.auth.models import User
from operations_app.auth.management import add_audit_log
from operations_app.core.security import utc_now, generate_session_token, hash_session_token
from operations_app.core.contracts import InventoryItem, EmployeeAvailability, CustomerRequirement
from operations_app.operations.models import Organization, Branch, Department
from operations_app.operations.business_models import Inventory, Employee, Device, DeviceIdentity, Attendance, Visit, LeadApproval, Assignment, Appointment, Notification
ADMIN = {'super_admin', 'company_admin'}
LEAD = ADMIN | {'team_leader'}
DESK = LEAD | {'receptionist'}
STAFF = DESK | {'employee'}

def fail(status, message):
    raise HTTPException(status, message)

def check_role(actor, roles):
    if actor.role not in roles:
        fail(403, 'Insufficient permissions')

def organization(db, actor, org):
    if actor.role != 'super_admin' and actor.organization_id != org:
        fail(404, 'Organization not found')
    row = db.get(Organization, org)
    if row is None or not row.is_active:
        fail(404, 'Organization not found')
    return row

def branch(db, actor, org, branch_id):
    organization(db, actor, org)
    row = db.get(Branch, branch_id)
    if not row or row.organization_id != org or (not row.is_active):
        fail(404, 'Active branch not found')
    if actor.role not in ADMIN and actor.branch_id != branch_id:
        fail(404, 'Branch not found')
    return row

def scoped(db, model, actor, org, lock=False):
    organization(db, actor, org)
    stmt = select(model).where(model.organization_id == org)
    if hasattr(model, 'branch_id') and actor.role not in ADMIN:
        stmt = stmt.where(model.branch_id == actor.branch_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return stmt

def owned(db, model, actor, org, id, lock=False):
    row = db.scalar(scoped(db, model, actor, org, lock).where(model.id == id))
    if row is None:
        fail(404, 'Record not found')
    return row

def serialize(row):
    return {c.key: getattr(row, c.key) for c in row.__table__.columns if c.key not in {'token_hash', 'payload', 'contact', 'requirement', 'summary', 'notes', 'decision_note'}}

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(409, 'Record conflicts with existing data')

def flush(db):
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, 'Record conflicts with existing data')

def audit(db, actor, org, action, row):
    add_audit_log(db, action=action, actor=actor, organization_id=org, details={'record_id': str(row.id)})

def persist(db, actor, org, row, action, new=True):
    if new:
        db.add(row)
    flush(db)
    audit(db, actor, org, action, row)
    commit(db)
    return row

def inventory_data(row):
    return {**serialize(row), 'description': row.description}

def save_inventory(db, actor, org, data, id=None):
    check_role(actor, ADMIN)
    organization(db, actor, org)
    row = Inventory(organization_id=org) if id is None else owned(db, Inventory, actor, org, id, True)
    for k, v in data.model_dump(exclude={'verified'}).items():
        setattr(row, k, v.value if k in {'service', 'availability'} else v)
    row.verified_at = utc_now() if data.verified else None
    return persist(db, actor, org, row, 'inventory_created' if id is None else 'inventory_updated', id is None)

def available_inventory(db, organization_id, requirement: CustomerRequirement | None=None, max_age_days=30, limit=100):
    if requirement is not None and requirement.organization_id != organization_id:
        raise ValueError('Organization mismatch')
    stmt = select(Inventory).join(Organization, Organization.id == Inventory.organization_id).where(Inventory.organization_id == organization_id, Organization.is_active.is_(True), Inventory.is_active.is_(True), Inventory.availability == 'available', Inventory.verified_at >= utc_now() - timedelta(days=max_age_days))
    if requirement:
        stmt = stmt.where(Inventory.service == requirement.service.value)
        for col, value in [(Inventory.city, requirement.city), (Inventory.locality, requirement.locality), (Inventory.property_type, requirement.property_type)]:
            if value:
                stmt = stmt.where(func.lower(col) == value.strip().lower())
        if requirement.budget_min is not None:
            stmt = stmt.where(Inventory.price_inr >= requirement.budget_min)
        if requirement.budget_max is not None:
            stmt = stmt.where(Inventory.price_inr <= requirement.budget_max)
        if requirement.area_sqft is not None:
            stmt = stmt.where(Inventory.area_sqft >= requirement.area_sqft)
    return [InventoryItem(inventory_id=r.id, organization_id=r.organization_id, service=r.service, title=r.title, city=r.city, locality=r.locality, property_type=r.property_type, area_sqft=r.area_sqft, price_inr=r.price_inr, availability=r.availability, description=r.description, verified_at=aware(r.verified_at)) for r in db.scalars(stmt.order_by(Inventory.title).limit(min(max(limit, 1), 500)))]

def aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def save_employee(db, actor, org, data, id=None):
    check_role(actor, ADMIN)
    organization(db, actor, org)
    user = db.get(User, data.user_id)
    if not user or user.organization_id != org or user.role not in {'employee', 'team_leader', 'receptionist'} or (user.branch_id is None):
        fail(400, 'Select a staff account from this organization')
    branch(db, actor, org, user.branch_id)
    department = db.get(Department, data.department_id)
    if not department or department.organization_id != org or (not department.is_active):
        fail(400, 'Select an active department from this organization')
    row = Employee(organization_id=org) if id is None else owned(db, Employee, actor, org, id, True)
    if id is not None and (row.user_id != user.id or row.branch_id != user.branch_id):
        fail(409, 'Existing employee identity and branch cannot be changed here')
    for k, v in data.model_dump().items():
        setattr(row, k, [skill.value for skill in v] if k == 'skills' else v)
    row.branch_id = user.branch_id
    return persist(db, actor, org, row, 'employee_created' if id is None else 'employee_updated', id is None)

def employee_data(db, row):
    user = db.get(User, row.user_id)
    return {**serialize(row), 'name': user.full_name if user else 'Unknown', 'present': present(db, row.id), 'active_assignments': workload(db, row.id)}

def present(db, employee_id):
    now = utc_now()
    row = db.scalar(select(Attendance).where(Attendance.employee_id == employee_id, Attendance.occurred_at <= now).order_by(Attendance.occurred_at.desc(), Attendance.created_at.desc(), Attendance.id.desc()).limit(1))
    return bool(row and row.direction == 'in' and (aware(row.occurred_at) >= now - timedelta(hours=18)))

def workload(db, employee_id):
    return int(db.scalar(select(func.count()).select_from(Assignment).where(Assignment.employee_id == employee_id, Assignment.status == 'active')) or 0)

def manual_attendance(db, actor, org, data):
    check_role(actor, STAFF)
    emp = owned(db, Employee, actor, org, data.employee_id, True)
    if actor.role == 'employee' and emp.user_id != actor.id:
        fail(403, 'Only your own attendance can be recorded')
    branch(db, actor, org, emp.branch_id)
    if not emp.is_active:
        fail(409, 'Employee profile inactive')
    if (data.direction == 'in') == present(db, emp.id):
        fail(409, 'Attendance already in requested state')
    row = Attendance(organization_id=org, employee_id=emp.id, branch_id=emp.branch_id, direction=data.direction, source='manual', occurred_at=utc_now())
    return persist(db, actor, org, row, 'attendance_recorded')

def register_device(db, actor, org, data):
    check_role(actor, ADMIN)
    branch(db, actor, org, data.branch_id)
    token = generate_session_token()
    row = Device(organization_id=org, **data.model_dump(), token_hash=hash_session_token(token))
    persist(db, actor, org, row, 'device_registered')
    return {**serialize(row), 'device_token': token}

def map_identity(db, actor, org, data):
    check_role(actor, ADMIN)
    device = owned(db, Device, actor, org, data.device_id)
    emp = owned(db, Employee, actor, org, data.employee_id)
    if not device.is_active or device.branch_id != emp.branch_id:
        fail(400, 'Device and employee must be in the same branch')
    row = DeviceIdentity(organization_id=org, **data.model_dump())
    return persist(db, actor, org, row, 'device_identity_mapped')

def ingest_device_event(db, device_id, token, data):
    device = db.scalar(select(Device).where(Device.id == device_id).with_for_update())
    if not device or not device.is_active or (not token) or (len(token) > 256) or (not compare_digest(device.token_hash, hash_session_token(token))):
        fail(401, 'Invalid device credentials')
    org = db.get(Organization, device.organization_id)
    br = db.get(Branch, device.branch_id)
    if not org or not org.is_active or (not br) or (not br.is_active) or (br.organization_id != org.id):
        fail(403, 'Device scope inactive')
    old = db.scalar(select(Attendance).where(Attendance.device_id == device.id, Attendance.external_event_id == data.event_id))
    if old:
        mapping = db.scalar(select(DeviceIdentity).where(DeviceIdentity.device_id == device.id, DeviceIdentity.external_id == data.external_id))
        if not mapping or old.employee_id != mapping.employee_id or old.direction != data.direction or (aware(old.occurred_at) != data.occurred_at):
            fail(409, 'Event ID reused with different data')
        return (old, True)
    if data.occurred_at > utc_now() + timedelta(minutes=2) or data.occurred_at < utc_now() - timedelta(days=30):
        fail(400, 'Event timestamp outside accepted window')
    identity = db.scalar(select(DeviceIdentity).where(DeviceIdentity.device_id == device.id, DeviceIdentity.external_id == data.external_id, DeviceIdentity.organization_id == org.id))
    if not identity:
        fail(404, 'Unmapped device identity')
    emp = db.scalar(select(Employee).where(Employee.id == identity.employee_id).with_for_update())
    if not emp or not emp.is_active or emp.organization_id != org.id or (emp.branch_id != br.id):
        fail(409, 'Employee mapping is inactive or invalid')
    row = Attendance(organization_id=org.id, employee_id=emp.id, branch_id=br.id, direction=data.direction, source='biometric', occurred_at=data.occurred_at, device_id=device.id, external_event_id=data.event_id)
    db.add(row)
    flush(db)
    commit(db)
    return (row, False)

def available_employees(db, org, branch_id):
    stmt = select(Employee, User).join(User, Employee.user_id == User.id).join(Department, Employee.department_id == Department.id).join(Branch, Employee.branch_id == Branch.id).join(Organization, Employee.organization_id == Organization.id).where(Employee.organization_id == org, Employee.branch_id == branch_id, Employee.is_active.is_(True), User.is_active.is_(True), User.organization_id == org, User.branch_id == branch_id, Department.organization_id == org, Department.is_active.is_(True), Branch.organization_id == org, Branch.is_active.is_(True), Organization.is_active.is_(True))
    results = []
    for emp, user in db.execute(stmt.order_by(Employee.id)):
        load = workload(db, emp.id)
        is_present = present(db, emp.id)
        now = utc_now()
        in_meeting = db.scalar(select(Appointment.id).where(Appointment.employee_id == emp.id, Appointment.status == 'scheduled', Appointment.starts_at <= now, Appointment.ends_at > now).limit(1)) is not None
        results.append((emp, EmployeeAvailability(employee_id=emp.id, organization_id=org, branch_id=branch_id, employee_name=user.full_name, skills=emp.skills, is_present=is_present, is_available=emp.is_available and is_present and (not in_meeting) and (load < emp.capacity), active_assignments=load, experience_years=emp.experience_years)))
    return results

def rank_employee(profile, capacity, service):
    if not profile.is_present or not profile.is_available or service not in [s.value for s in profile.skills] or (profile.active_assignments >= capacity):
        return None
    return 60 + min(20, int(profile.experience_years * 2)) + int(20 * (capacity - profile.active_assignments) / capacity)

def notify(db, org, user_id, message):
    db.add(Notification(organization_id=org, user_id=user_id, message=message[:500]))

def assign(db, actor, org, visit_id=None, approval_id=None, commit_now=True, automated=False):
    check_role(actor, DESK if visit_id else LEAD)
    source = owned(db, Visit if visit_id else LeadApproval, actor, org, visit_id or approval_id, True)
    branch(db, actor, org, source.branch_id)
    if visit_id and source.status not in {'waiting', 'assigned'}:
        fail(409, 'Visit is closed')
    if approval_id and source.status != 'approved':
        fail(409, 'Lead must be approved first')
    existing = db.scalar(select(Assignment).where(Assignment.visit_id == visit_id if visit_id else Assignment.approval_id == approval_id))
    if existing:
        return existing
    db.execute(select(Branch.id).where(Branch.id == source.branch_id).with_for_update(key_share=True)).scalar_one()
    candidates = available_employees(db, org, source.branch_id)
    ranked = []
    for emp, profile in candidates:
        score = rank_employee(profile, emp.capacity, source.service)
        if score is not None:
            ranked.append((score, profile.active_assignments, str(emp.id), emp))
    if not ranked:
        return None
    _, _, _, employee = min(ranked, key=lambda x: (-x[0], x[1], x[2]))
    locked = db.scalar(select(Employee).where(Employee.id == employee.id).with_for_update().execution_options(populate_existing=True))
    refreshed = next(((e, p) for e, p in available_employees(db, org, source.branch_id) if e.id == locked.id), None)
    score = rank_employee(refreshed[1], locked.capacity, source.service) if refreshed else None
    if score is None:
        return None
    row = Assignment(organization_id=org, branch_id=source.branch_id, employee_id=employee.id, visit_id=visit_id, approval_id=approval_id, service=source.service, score=score, reason='Exact service skill; present; available; weighted experience and remaining capacity')
    db.add(row)
    flush(db)
    if visit_id:
        source.status = 'assigned'
    notify(db, org, employee.user_id, 'New customer assignment: ' + source.service.replace('_', ' ') + '. Open your Assignments workspace.')
    if automated:
        add_audit_log(db, 'employee_assigned_automatic_retry', organization_id=org, details={'record_id': str(row.id), 'prior_approver_id': str(actor.id)})
    else:
        audit(db, actor, org, 'employee_assigned', row)
    if commit_now:
        commit(db)
    return row

def check_in(db, actor, org, data):
    check_role(actor, DESK)
    branch(db, actor, org, data.branch_id)
    row = Visit(organization_id=org, **data.model_dump(mode='python'))
    row.service = data.service.value
    db.add(row)
    flush(db)
    audit(db, actor, org, 'visit_checked_in', row)
    assignment = assign(db, actor, org, visit_id=row.id, commit_now=False)
    commit(db)
    return {**serialize(row), 'assignment_id': assignment.id if assignment else None}

def close_visit(db, actor, org, id):
    check_role(actor, DESK)
    row = owned(db, Visit, actor, org, id, True)
    if row.status == 'closed':
        return row
    row.status = 'closed'
    row.checked_out_at = utc_now()
    assignment = db.scalar(select(Assignment).where(Assignment.visit_id == id, Assignment.status == 'active').with_for_update())
    if assignment:
        assignment.status = 'completed'
    return persist(db, actor, org, row, 'visit_checked_out', False)

def submit_lead(db, actor, org, data):
    check_role(actor, LEAD)
    branch(db, actor, org, data.branch_id)
    if data.lead.organization_id != org:
        fail(400, 'Lead organization mismatch')
    db.execute(select(Organization.id).where(Organization.id == org).with_for_update()).scalar_one()
    old = db.scalar(select(LeadApproval).where(LeadApproval.organization_id == org, LeadApproval.event_id == data.lead.event_id))
    if old:
        if old.branch_id != data.branch_id or old.payload != data.lead.model_dump(mode='json'):
            fail(409, 'Lead event ID already used')
        return old
    for inv_id in data.lead.interested_inventory_ids:
        if not db.scalar(select(Inventory.id).where(Inventory.id == inv_id, Inventory.organization_id == org)):
            fail(400, 'Invalid inventory reference')
    row = LeadApproval(organization_id=org, branch_id=data.branch_id, event_id=data.lead.event_id, customer_id=data.lead.customer_id, enquiry_id=data.lead.enquiry_id, service=data.lead.requirement.service.value, summary=data.lead.summary, interest_score=data.lead.interest_score, payload=data.lead.model_dump(mode='json'))
    db.add(row)
    flush(db)
    audit(db, actor, org, 'lead_submitted', row)
    for uid in db.scalars(select(User.id).where(User.organization_id == org, User.is_active.is_(True), (User.role == 'team_leader') & (User.branch_id == row.branch_id) | (User.role == 'company_admin'))):
        notify(db, org, uid, 'Qualified lead awaiting review.')
    commit(db)
    return row

def decide_lead(db, actor, org, id, data):
    check_role(actor, LEAD)
    initial = owned(db, LeadApproval, actor, org, id)
    branch(db, actor, org, initial.branch_id)
    if initial.customer_review_id:
        from app.integration.bridge import lock_linked_lead
        lock_linked_lead(db, initial)
    row = owned(db, LeadApproval, actor, org, id, True)
    if row.status not in {'pending', 'more_information'}:
        fail(409, 'Lead already decided')
    row.status = data.status
    row.decision_note = data.note
    row.decided_at = utc_now()
    row.decided_by = actor.id
    flush(db)
    audit(db, actor, org, 'lead_decided', row)
    if row.status == 'approved':
        assign(db, actor, org, approval_id=row.id, commit_now=False)
    if row.customer_review_id:
        from app.integration.bridge import write_lead_decision
        write_lead_decision(db, row, data.note)
    commit(db)
    return row

def assignment_status(db, actor, org, id, data):
    check_role(actor, LEAD | {'employee', 'receptionist'})
    initial = owned(db, Assignment, actor, org, id)
    if actor.role in {'employee', 'receptionist'} and db.get(Employee, initial.employee_id).user_id != actor.id:
        fail(404, 'Assignment not found')
    if initial.visit_id:
        owned(db, Visit, actor, org, initial.visit_id, True)
    row = owned(db, Assignment, actor, org, id, True)
    if row.status != 'active':
        fail(409, 'Assignment already closed')
    row.status = data.status
    if row.visit_id:
        visit = db.get(Visit, row.visit_id)
        if visit.status != 'closed':
            visit.status = 'closed'
            visit.checked_out_at = utc_now()
    return persist(db, actor, org, row, 'assignment_closed', False)

def create_appointment(db, actor, org, data, commit_now=True, customer_request_id=None):
    check_role(actor, DESK)
    branch(db, actor, org, data.branch_id)
    emp = owned(db, Employee, actor, org, data.employee_id, True)
    user = db.get(User, emp.user_id)
    if emp.branch_id != data.branch_id or not emp.is_active or (not user.is_active):
        fail(400, 'Employee is not active at this branch')
    if data.starts_at < utc_now():
        fail(400, 'Appointment must start in the future')
    conflict = db.scalar(select(Appointment.id).where(Appointment.employee_id == emp.id, Appointment.status == 'scheduled', Appointment.starts_at < data.ends_at, Appointment.ends_at > data.starts_at).limit(1))
    if conflict:
        fail(409, 'Employee already has an overlapping appointment')
    row = Appointment(organization_id=org, customer_request_id=customer_request_id, **data.model_dump())
    db.add(row)
    flush(db)
    notify(db, org, emp.user_id, 'New appointment scheduled for ' + data.starts_at.isoformat())
    audit(db, actor, org, 'appointment_created', row)
    if commit_now:
        commit(db)
    return row

def appointment_status(db, actor, org, id, data):
    check_role(actor, DESK | {'employee'})
    initial = owned(db, Appointment, actor, org, id)
    if initial.customer_request_id:
        from app.integration.bridge import lock_linked_appointment
        lock_linked_appointment(db, initial)
    row = owned(db, Appointment, actor, org, id, True)
    if actor.role == 'employee' and db.get(Employee, row.employee_id).user_id != actor.id:
        fail(404, 'Appointment not found')
    if row.status != 'scheduled':
        fail(409, 'Appointment already closed')
    row.status = data.status
    if row.customer_request_id:
        from app.integration.bridge import write_appointment_status
        write_appointment_status(db, row)
    notify(db, org, db.get(Employee, row.employee_id).user_id, 'Appointment ' + data.status + '.')
    return persist(db, actor, org, row, 'appointment_' + data.status, False)
