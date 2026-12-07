import csv
import io
from uuid import UUID
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Header, UploadFile, File, Query
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from operations_app.core.database import get_db
from operations_app.core.security import utc_now
from operations_app.core.config import get_settings
from operations_app.auth.browser import get_browser_user, verify_request_origin, templates, no_cache
from operations_app.auth.services import get_authenticated_user, AuthenticationError
from operations_app.auth.models import User
from operations_app.operations.models import Organization, Branch, Department
from operations_app.operations import business_models as m, business_schemas as s, business_service as svc
from operations_app.core.contracts import CustomerRequirement, ServiceType
router = APIRouter(tags=['Business operations phases 4–12'])
API = '/api/v1/business'
MODULES = {'inventory': (m.Inventory, svc.ADMIN, 'Verified inventory', 'Manage actual properties and service packages.'), 'employees': (m.Employee, svc.ADMIN, 'Employee directory', 'Connect staff accounts to skills, departments and workload capacity.'), 'attendance': (m.Attendance, svc.STAFF, 'Attendance', 'Manual check-in/out and imported device events.'), 'biometric': (m.Device, svc.ADMIN, 'Biometric integration', 'Register devices and map external employee identities. A vendor bridge is required.'), 'reception': (m.Visit, svc.DESK, 'Customer reception', 'Register arrivals and automatically request employee assignment.'), 'assignment': (m.Assignment, svc.STAFF, 'Employee assignments', 'Explainable matching by service, presence, experience and capacity.'), 'approvals': (m.LeadApproval, svc.LEAD, 'Lead approvals', 'Review qualified leads from Developer A.'), 'appointments': (m.Appointment, svc.STAFF, 'Appointments', 'Schedule customer meetings and prevent staff booking conflicts.'), 'notifications': (m.Notification, svc.STAFF, 'Notifications', 'Persistent in-app messages for your account.'), 'analytics': (None, svc.ADMIN, 'Business analytics', 'Real database counts by organization.')}

def actor_for(request: Request, db: Session=Depends(get_db)):
    authorization = request.headers.get('authorization')
    if authorization:
        scheme, _, token = authorization.partition(' ')
        if scheme.lower() != 'bearer':
            raise HTTPException(401, 'Invalid authorization')
        try:
            return get_authenticated_user(db, token)
        except AuthenticationError:
            raise HTTPException(401, 'Authentication required')
    user = get_browser_user(request, db)
    if user is None:
        raise HTTPException(401, 'Authentication required')
    if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
        verify_request_origin(request)
    return user

def response(data, status=200):
    return no_cache(JSONResponse(jsonable_encoder(data), status_code=status))

def organizations(db, actor):
    stmt = select(Organization).where(Organization.is_active.is_(True))
    if actor.role != 'super_admin':
        stmt = stmt.where(Organization.id == actor.organization_id)
    return list(db.scalars(stmt.order_by(Organization.name)))

def personal_filter(stmt, model, actor):
    if model is m.Notification:
        return stmt.where(model.user_id == actor.id)
    if actor.role in {'employee', 'receptionist'} and model is m.Assignment or (actor.role == 'employee' and model in {m.Appointment, m.Attendance}):
        return stmt.where(model.employee_id.in_(select(m.Employee.id).where(m.Employee.user_id == actor.id)))
    return stmt

def row_data(db, row):
    result = svc.serialize(row)
    if isinstance(row, m.Inventory):
        return svc.inventory_data(row)
    if isinstance(row, m.Employee):
        return svc.employee_data(db, row)
    if isinstance(row, m.Visit):
        result['requirement'] = row.requirement
        result['contact'] = row.contact
        assigned = db.scalar(select(m.Assignment).where(m.Assignment.visit_id == row.id))
        emp = db.get(m.Employee, assigned.employee_id) if assigned else None
        user = db.get(User, emp.user_id) if emp else None
        result['employee_name'] = user.full_name if user else None
    if isinstance(row, m.LeadApproval):
        result['summary'] = row.summary
        result['decision_note'] = row.decision_note
        assignment = db.scalar(select(m.Assignment).where(m.Assignment.approval_id == row.id))
        if assignment:
            employee = db.get(m.Employee, assignment.employee_id)
            user = db.get(User, employee.user_id) if employee else None
            result['assignment_state'] = 'Assigned to ' + (user.full_name if user else 'employee')
        elif row.status == 'approved':
            result['assignment_state'] = 'Waiting for a present, available employee with the required skill and capacity'
        else:
            result['assignment_state'] = 'Awaiting decision' if row.status in {'pending', 'more_information'} else 'Not assigned'
    if isinstance(row, m.Appointment):
        result['notes'] = row.notes
    if hasattr(row, 'employee_id'):
        employee = db.get(m.Employee, row.employee_id)
        user = db.get(User, employee.user_id) if employee else None
        result['employee_name'] = user.full_name if user else 'Unknown'
    if isinstance(row, m.Assignment):
        source = db.get(m.Visit, row.visit_id) if row.visit_id else db.get(m.LeadApproval, row.approval_id)
        result['customer_context'] = source.requirement if row.visit_id and source else source.summary if source else ''
        result['customer_name'] = source.customer_name if row.visit_id and source else 'Qualified lead'
    return result

@router.get('/dashboard/{module}', include_in_schema=False)
def business_page(module: str, request: Request, db: Session=Depends(get_db)):
    if module not in MODULES:
        raise HTTPException(404, 'Page not found')
    actor = get_browser_user(request, db)
    if not actor:
        return no_cache(RedirectResponse('/login', status_code=303))
    _, roles, title, description = MODULES[module]
    svc.check_role(actor, roles)
    return no_cache(templates.TemplateResponse(request=request, name='business.html', context={'user': actor, 'role_name': actor.role.replace('_', ' ').title(), 'module': module, 'title': title, 'description': description, 'organizations': organizations(db, actor), 'services': [x.value for x in ServiceType]}))

@router.get(API + '/organizations/{org}/options')
def options(org: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    svc.organization(db, actor, org)
    branches = select(Branch).where(Branch.organization_id == org, Branch.is_active.is_(True))
    if actor.role not in svc.ADMIN:
        branches = branches.where(Branch.id == actor.branch_id)
    employees = svc.scoped(db, m.Employee, actor, org).where(m.Employee.is_active.is_(True))
    if actor.role == 'employee':
        employees = employees.where(m.Employee.user_id == actor.id)
    result = {'branches': [{'id': b.id, 'name': b.name} for b in db.scalars(branches)], 'employees': [{'id': e.id, 'name': db.get(User, e.user_id).full_name, 'branch_id': e.branch_id} for e in db.scalars(employees)], 'role': actor.role}
    if actor.role in svc.ADMIN:
        result['users'] = [{'id': u.id, 'name': u.full_name + ' — ' + u.email} for u in db.scalars(select(User).where(User.organization_id == org, User.role.in_(['employee', 'team_leader', 'receptionist']), User.is_active.is_(True)))]
        result['departments'] = [{'id': d.id, 'name': d.name} for d in db.scalars(select(Department).where(Department.organization_id == org, Department.is_active.is_(True)))]
        result['devices'] = [{'id': d.id, 'name': d.name} for d in db.scalars(select(m.Device).where(m.Device.organization_id == org, m.Device.is_active.is_(True)))]
    return response(result)

@router.get(API + '/organizations/{org}/records/{module}')
def list_records(org: UUID, module: str, limit: int=Query(100, ge=1, le=200), offset: int=Query(0, ge=0), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    if module not in MODULES or module == 'analytics':
        raise HTTPException(404, 'Module not found')
    model, roles, _, _ = MODULES[module]
    svc.check_role(actor, roles)
    stmt = personal_filter(svc.scoped(db, model, actor, org), model, actor)
    rows = list(db.scalars(stmt.order_by(model.created_at.desc(), model.id).offset(offset).limit(limit + 1)))
    data = {'records': [row_data(db, r) for r in rows[:limit]], 'offset': offset, 'has_more': len(rows) > limit}
    if module == 'biometric':
        data['identities'] = [svc.serialize(r) for r in db.scalars(select(m.DeviceIdentity).where(m.DeviceIdentity.organization_id == org).limit(200))]
    return response(data)

@router.post(API + '/organizations/{org}/inventory', status_code=201)
def add_inventory(org: UUID, data: s.InventoryInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.inventory_data(svc.save_inventory(db, actor, org, data)), 201)

@router.put(API + '/organizations/{org}/inventory/{id}')
def edit_inventory(org: UUID, id: UUID, data: s.InventoryInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.inventory_data(svc.save_inventory(db, actor, org, data, id)))

@router.post(API + '/organizations/{org}/inventory/import')
async def import_inventory(org: UUID, file: UploadFile=File(...), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    svc.check_role(actor, svc.ADMIN)
    svc.organization(db, actor, org)
    raw = await file.read(2000001)
    if len(raw) > 2000000:
        raise HTTPException(413, 'File too large')
    filename = (file.filename or '').lower()
    try:
        if filename.endswith('.csv'):
            rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        elif filename.endswith('.xlsx'):
            from openpyxl import load_workbook
            from zipfile import ZipFile
            with ZipFile(io.BytesIO(raw)) as archive:
                if sum((x.file_size for x in archive.infolist())) > 20000000:
                    raise ValueError('Workbook too large')
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            try:
                sheet = workbook.active
                if sheet.max_row is None or sheet.max_column is None or sheet.max_row > 1001 or (sheet.max_column > 20):
                    raise ValueError('Workbook dimensions invalid')
                iterator = sheet.iter_rows(values_only=True)
                headers = next(iterator)
                if any((not isinstance(h, str) or not h for h in headers)) or len(set(headers)) != len(headers):
                    raise ValueError('Invalid headers')
                rows = []
                for values in iterator:
                    if any((isinstance(v, str) and v.startswith('=') for v in values)):
                        raise ValueError('Formulas not allowed')
                    if any((v is not None for v in values)):
                        rows.append(dict(zip(headers, values)))
            finally:
                workbook.close()
        else:
            raise HTTPException(400, 'Upload UTF-8 CSV or XLSX')
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, 'Invalid inventory file; use plain values and a header row')
    if not 1 <= len(rows) <= 1000:
        raise HTTPException(400, 'Import 1–1000 rows')
    parsed = []
    for i, row in enumerate(rows, 2):
        try:
            values = {k: v for k, v in row.items() if k and v not in ('', None)}
            values['verified'] = False
            parsed.append(s.InventoryInput.model_validate(values))
        except ValidationError:
            raise HTTPException(422, f'Invalid inventory row {i}')
    codes = [v.code for v in parsed]
    if len(set(codes)) != len(codes):
        raise HTTPException(409, 'Duplicate codes in file')
    if db.scalar(select(m.Inventory.id).where(m.Inventory.organization_id == org, m.Inventory.code.in_(codes)).limit(1)):
        raise HTTPException(409, 'Inventory code already exists')
    for item in parsed:
        values = item.model_dump(exclude={'verified'})
        values['service'] = item.service.value
        values['availability'] = item.availability.value
        row = m.Inventory(organization_id=org, **values)
        db.add(row)
        svc.flush(db)
        svc.audit(db, actor, org, 'inventory_imported', row)
    svc.commit(db)
    return response({'imported': len(parsed)})

@router.post(API + '/organizations/{org}/inventory/match')
def match_inventory(org: UUID, data: CustomerRequirement, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    svc.check_role(actor, svc.LEAD)
    svc.organization(db, actor, org)
    if data.organization_id != org:
        raise HTTPException(400, 'Organization mismatch')
    return response([x.model_dump(mode='json') for x in svc.available_inventory(db, org, data)])

@router.post(API + '/organizations/{org}/employees')
def add_employee(org: UUID, data: s.EmployeeInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.employee_data(db, svc.save_employee(db, actor, org, data)), 201)

@router.put(API + '/organizations/{org}/employees/{id}')
def edit_employee(org: UUID, id: UUID, data: s.EmployeeInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.employee_data(db, svc.save_employee(db, actor, org, data, id)))

@router.post(API + '/organizations/{org}/attendance')
def add_attendance(org: UUID, data: s.AttendanceInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.manual_attendance(db, actor, org, data)), 201)

@router.post(API + '/organizations/{org}/devices')
def add_device(org: UUID, data: s.DeviceInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.register_device(db, actor, org, data), 201)

@router.post(API + '/organizations/{org}/devices/{id}/disable')
def disable_device(org: UUID, id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    svc.check_role(actor, svc.ADMIN)
    row = svc.owned(db, m.Device, actor, org, id, True)
    row.is_active = False
    return response(svc.serialize(svc.persist(db, actor, org, row, 'device_disabled', False)))

@router.post(API + '/organizations/{org}/identities')
def add_identity(org: UUID, data: s.IdentityInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.map_identity(db, actor, org, data)), 201)

@router.post(API + '/devices/{device_id}/events')
def device_event(device_id: UUID, data: s.DeviceEvent, x_device_token: str=Header(default=''), db: Session=Depends(get_db)):
    row, duplicate = svc.ingest_device_event(db, device_id, x_device_token, data)
    return response({'id': row.id, 'duplicate': duplicate}, 200 if duplicate else 201)

@router.post(API + '/organizations/{org}/visits')
def add_visit(org: UUID, data: s.VisitInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.check_in(db, actor, org, data), 201)

@router.post(API + '/organizations/{org}/visits/{id}/checkout')
def checkout(org: UUID, id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.close_visit(db, actor, org, id)))

@router.post(API + '/organizations/{org}/approvals')
def add_lead(org: UUID, data: s.ApprovalInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(row_data(db, svc.submit_lead(db, actor, org, data)), 201)

@router.post(API + '/organizations/{org}/approvals/{id}/decision')
def decision(org: UUID, id: UUID, data: s.DecisionInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(row_data(db, svc.decide_lead(db, actor, org, id, data)))

@router.post(API + '/organizations/{org}/assignment')
def assign(org: UUID, data: s.AssignmentInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    row = svc.assign(db, actor, org, data.visit_id, data.approval_id)
    if row is None:
        db.rollback()
        raise HTTPException(409, 'No present, skilled employee with capacity; retry later')
    return response(row_data(db, row))

@router.post(API + '/organizations/{org}/assignment/{id}/status')
def assignment_status(org: UUID, id: UUID, data: s.StatusInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.assignment_status(db, actor, org, id, data)))

@router.post(API + '/organizations/{org}/appointments')
def add_appointment(org: UUID, data: s.AppointmentInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.create_appointment(db, actor, org, data)), 201)

@router.post(API + '/organizations/{org}/appointments/{id}/status')
def appointment_status(org: UUID, id: UUID, data: s.StatusInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response(svc.serialize(svc.appointment_status(db, actor, org, id, data)))

@router.post(API + '/organizations/{org}/notifications/{id}/read')
def notification_read(org: UUID, id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    row = db.scalar(svc.scoped(db, m.Notification, actor, org, True).where(m.Notification.id == id, m.Notification.user_id == actor.id))
    if not row:
        raise HTTPException(404, 'Notification not found')
    row.read_at = utc_now()
    svc.commit(db)
    return response({'read': True})

@router.get(API + '/organizations/{org}/analytics')
def analytics(org: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    svc.check_role(actor, svc.ADMIN)
    svc.organization(db, actor, org)

    def count(model, *conditions):
        return int(db.scalar(select(func.count()).select_from(model).where(model.organization_id == org, *conditions)) or 0)
    employees = list(db.scalars(select(m.Employee).join(User, m.Employee.user_id == User.id).join(Branch, m.Employee.branch_id == Branch.id).join(Department, m.Employee.department_id == Department.id).where(m.Employee.organization_id == org, m.Employee.is_active.is_(True), User.is_active.is_(True), Branch.is_active.is_(True), Department.is_active.is_(True))))
    return response({'inventory_total': count(m.Inventory), 'verified_available_inventory': count(m.Inventory, m.Inventory.is_active.is_(True), m.Inventory.availability == 'available', m.Inventory.verified_at >= utc_now() - timedelta(days=30)), 'employee_profiles': len(employees), 'present_employees': sum((svc.present(db, e.id) for e in employees)), 'visits_last_7_days': count(m.Visit, m.Visit.created_at >= utc_now() - timedelta(days=7)), 'waiting_visits': count(m.Visit, m.Visit.status == 'waiting'), 'active_assignments': count(m.Assignment, m.Assignment.status == 'active'), 'pending_approvals': count(m.LeadApproval, m.LeadApproval.status.in_(['pending', 'more_information'])), 'approved_leads': count(m.LeadApproval, m.LeadApproval.status == 'approved'), 'upcoming_appointments': count(m.Appointment, m.Appointment.status == 'scheduled', m.Appointment.starts_at >= utc_now()), 'completed_appointments': count(m.Appointment, m.Appointment.status == 'completed'), 'active_devices': count(m.Device, m.Device.is_active.is_(True))})

@router.get(API + '/notifications/unread')
def unread_notifications(actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    return response({'unread': int(db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.user_id == actor.id, m.Notification.read_at.is_(None))) or 0)})
