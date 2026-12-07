from datetime import timedelta
from uuid import uuid4
from decimal import Decimal
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException
from fastapi.testclient import TestClient
from operations_app.main import app
from operations_app.core.database import Base, get_db
from operations_app.core.security import utc_now
from operations_app.core.contracts import CustomerRequirement, QualifiedLead, EmployeeAvailability
from operations_app.auth.models import User
from operations_app.operations.models import Organization, Branch, Department
from operations_app.operations import business_models as m, business_schemas as s, business_service as svc
from operations_app.operations.business_router import actor_for

@pytest.fixture
def world():
    engine = create_engine('sqlite+pysqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)

    @event.listens_for(engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        org = Organization(name='Test company', slug='test-company')
        other = Organization(name='Other company', slug='other-company')
        db.add_all([org, other])
        db.flush()
        branch = Branch(organization_id=org.id, name='Test branch', code='A1', city='Test city', address='Test address')
        branch2 = Branch(organization_id=org.id, name='Second branch', code='A2', city='Test city', address='Second address')
        department = Department(organization_id=org.id, name='Real estate', code='RE', service_type='real_estate')
        db.add_all([branch, branch2, department])
        db.flush()
        admin = User(organization_id=org.id, full_name='Administrator', email='admin@example.com', password_hash='not-a-real-hash', role='company_admin')
        user = User(organization_id=org.id, branch_id=branch.id, full_name='Employee One', email='employee@example.com', password_hash='not-a-real-hash', role='employee')
        leader = User(organization_id=org.id, branch_id=branch.id, full_name='Team Leader', email='leader@example.com', password_hash='not-a-real-hash', role='team_leader')
        reception = User(organization_id=org.id, branch_id=branch.id, full_name='Reception', email='desk@example.com', password_hash='not-a-real-hash', role='receptionist')
        db.add_all([admin, user, leader, reception])
        db.commit()
        emp = svc.save_employee(db, admin, org.id, s.EmployeeInput(user_id=user.id, department_id=department.id, code='E1', skills=['real_estate'], experience_years=5, capacity=1))
        yield SimpleNamespace(db=db, org=org, other=other, branch=branch, branch2=branch2, department=department, admin=admin, user=user, leader=leader, reception=reception, emp=emp)
    engine.dispose()

def inventory(w, code='P1', verified=True, **kwargs):
    payload = dict(code=code, title='Test plot', service='real_estate', city='Bengaluru', locality='Indiranagar', area_sqft=1500, price_inr=10000000, availability='available', verified=verified)
    payload.update(kwargs)
    return svc.save_inventory(w.db, w.admin, w.org.id, s.InventoryInput(**payload))

def attendance(w, direction='in'):
    return svc.manual_attendance(w.db, w.user, w.org.id, s.AttendanceInput(employee_id=w.emp.id, direction=direction))

def visit(w, service='real_estate'):
    return svc.check_in(w.db, w.reception, w.org.id, s.VisitInput(branch_id=w.branch.id, customer_name='Test Customer', service=service, requirement='Test enquiry'))

def lead(w):
    item = QualifiedLead(event_id=uuid4(), organization_id=w.org.id, customer_id=uuid4(), enquiry_id=uuid4(), requirement=CustomerRequirement(organization_id=w.org.id, service='real_estate', description='Test plot'), priority='hot', interest_score=90, summary='Test lead', created_at=utc_now())
    return s.ApprovalInput(branch_id=w.branch.id, lead=item)

def test_verified_inventory_matching(world):
    w = world
    item = inventory(w)
    inventory(w, 'P2', False)
    inventory(w, 'P3', True, availability='reserved')
    inventory(w, 'P4', True, price_inr=15000000)
    query = CustomerRequirement(organization_id=w.org.id, service='real_estate', city='bengaluru', locality='Indiranagar', area_sqft=1200, budget_max=12000000, description='Plot')
    matches = svc.available_inventory(w.db, w.org.id, query)
    assert [x.inventory_id for x in matches] == [item.id]
    assert svc.available_inventory(w.db, w.other.id) == []

def test_stale_inventory_not_returned(world):
    w = world
    row = inventory(w)
    row.verified_at = utc_now() - timedelta(days=31)
    w.db.commit()
    assert not svc.available_inventory(w.db, w.org.id)

def test_inventory_update_invalidates_verification(world):
    w = world
    row = inventory(w)
    updated = svc.save_inventory(w.db, w.admin, w.org.id, s.InventoryInput(code=row.code, title='Updated plot', service='real_estate', availability='available'), row.id)
    assert updated.verified_at is None
    assert not svc.available_inventory(w.db, w.org.id)

def test_scope_and_role(world):
    w = world
    row = inventory(w)
    with pytest.raises(HTTPException) as error:
        svc.owned(w.db, m.Inventory, w.admin, w.other.id, row.id)
    assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        svc.save_inventory(w.db, w.user, w.org.id, s.InventoryInput(code='A', title='Plot', service='real_estate'))
    assert error.value.status_code == 403

def test_attendance_transitions(world):
    w = world
    assert not svc.present(w.db, w.emp.id)
    attendance(w)
    assert svc.present(w.db, w.emp.id)
    with pytest.raises(HTTPException) as error:
        attendance(w)
    assert error.value.status_code == 409
    attendance(w, 'out')
    assert not svc.present(w.db, w.emp.id)

def test_visit_waits_without_attendance(world):
    w = world
    data = visit(w)
    assert data['status'] == 'waiting' and data['assignment_id'] is None
    attendance(w)
    assignment = svc.assign(w.db, w.leader, w.org.id, visit_id=data['id'])
    assert assignment.employee_id == w.emp.id

def test_visit_assigns_and_notifies(world):
    w = world
    attendance(w)
    data = visit(w)
    assert data['status'] == 'assigned'
    assignment = w.db.get(m.Assignment, data['assignment_id'])
    assert assignment.employee_id == w.emp.id
    assert w.db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.user_id == w.user.id)) == 1
    assert svc.assign(w.db, w.leader, w.org.id, visit_id=data['id']).id == assignment.id
    second = visit(w)
    assert second['status'] == 'waiting'
    svc.close_visit(w.db, w.reception, w.org.id, data['id'])
    assert assignment.status == 'completed'
    assert svc.assign(w.db, w.leader, w.org.id, visit_id=second['id']) is not None

def test_wrong_skill_excluded(world):
    attendance(world)
    assert visit(world, 'construction')['assignment_id'] is None

def test_employee_profile_inactive_account_excluded(world):
    attendance(world)
    world.user.is_active = False
    world.db.commit()
    assert visit(world)['assignment_id'] is None

def test_rank_capacity_and_experience(world):
    w = world
    profile = EmployeeAvailability(employee_id=w.emp.id, organization_id=w.org.id, branch_id=w.branch.id, employee_name='Test', skills=['real_estate'], is_present=True, is_available=True, active_assignments=0, experience_years=Decimal(5))
    assert svc.rank_employee(profile, 1, 'real_estate') == 90
    assert svc.rank_employee(profile, 1, 'interiors') is None
    assert svc.rank_employee(profile.model_copy(update={'active_assignments': 1}), 1, 'real_estate') is None

def test_device_replay_and_token(world):
    w = world
    result = svc.register_device(w.db, w.admin, w.org.id, s.DeviceInput(branch_id=w.branch.id, name='Test terminal', code='T1'))
    device = w.db.get(m.Device, result['id'])
    assert result['device_token'] != device.token_hash
    svc.map_identity(w.db, w.admin, w.org.id, s.IdentityInput(device_id=device.id, external_id='101', employee_id=w.emp.id))
    data = s.DeviceEvent(external_id='101', event_id='event1', direction='in', occurred_at=utc_now())
    with pytest.raises(HTTPException) as error:
        svc.ingest_device_event(w.db, device.id, 'bad-token', data)
    assert error.value.status_code == 401
    first, duplicate = svc.ingest_device_event(w.db, device.id, result['device_token'], data)
    assert not duplicate
    second, duplicate = svc.ingest_device_event(w.db, device.id, result['device_token'], data)
    assert duplicate and first.id == second.id
    assert svc.present(w.db, w.emp.id)
    with pytest.raises(HTTPException) as error:
        svc.ingest_device_event(w.db, device.id, result['device_token'], data.model_copy(update={'direction': 'out'}))
    assert error.value.status_code == 409

def test_device_rejects_unknown_identity(world):
    w = world
    result = svc.register_device(w.db, w.admin, w.org.id, s.DeviceInput(branch_id=w.branch.id, name='Test terminal', code='T1'))
    with pytest.raises(HTTPException) as error:
        svc.ingest_device_event(w.db, result['id'], result['device_token'], s.DeviceEvent(external_id='unknown', event_id='x', direction='in', occurred_at=utc_now()))
    assert error.value.status_code == 404

def test_lead_approval_gate_and_idempotency(world):
    w = world
    attendance(w)
    data = lead(w)
    row = svc.submit_lead(w.db, w.leader, w.org.id, data)
    assert row.status == 'pending'
    assert svc.submit_lead(w.db, w.leader, w.org.id, data).id == row.id
    with pytest.raises(HTTPException) as error:
        svc.assign(w.db, w.leader, w.org.id, approval_id=row.id)
    assert error.value.status_code == 409
    result = svc.decide_lead(w.db, w.leader, w.org.id, row.id, s.DecisionInput(status='approved', note='Reviewed'))
    assert result.status == 'approved'
    assignment = w.db.scalar(select(m.Assignment).where(m.Assignment.approval_id == row.id))
    assert assignment.employee_id == w.emp.id

def test_rejected_lead_unassigned(world):
    w = world
    attendance(w)
    row = svc.submit_lead(w.db, w.leader, w.org.id, lead(w))
    svc.decide_lead(w.db, w.leader, w.org.id, row.id, s.DecisionInput(status='rejected', note='Not suitable'))
    assert w.db.scalar(select(m.Assignment).where(m.Assignment.approval_id == row.id)) is None

def test_appointment_collision(world):
    w = world
    start = utc_now() + timedelta(days=1)
    payload = s.AppointmentInput(branch_id=w.branch.id, employee_id=w.emp.id, customer_name='Test customer', starts_at=start, ends_at=start + timedelta(hours=1))
    appt = svc.create_appointment(w.db, w.reception, w.org.id, payload)
    with pytest.raises(HTTPException) as error:
        svc.create_appointment(w.db, w.reception, w.org.id, payload)
    assert error.value.status_code == 409
    svc.appointment_status(w.db, w.reception, w.org.id, appt.id, s.StatusInput(status='cancelled'))
    assert svc.create_appointment(w.db, w.reception, w.org.id, payload).id != appt.id

def test_appointment_rejects_invalid_dates(world):
    w = world
    now = utc_now()
    with pytest.raises(ValueError):
        s.AppointmentInput(branch_id=w.branch.id, employee_id=w.emp.id, customer_name='Test customer', starts_at=now, ends_at=now)

@pytest.fixture
def api(world):

    def db_override():
        yield world.db
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[actor_for] = lambda: world.admin
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(actor_for, None)

def test_inventory_api_import_and_analytics(world, api):
    root = f'/api/v1/business/organizations/{world.org.id}'
    data = b'code,title,service,availability,price_inr\nT1,Test plot,real_estate,available,100000\n'
    result = api.post(root + '/inventory/import', files={'file': ('test.csv', data, 'text/csv')})
    assert result.status_code == 200, result.text
    assert result.json()['imported'] == 1
    records = api.get(root + '/records/inventory').json()['records']
    assert len(records) == 1 and records[0]['verified_at'] is None
    stats = api.get(root + '/analytics')
    assert stats.status_code == 200, stats.text
    assert stats.json()['inventory_total'] == 1 and stats.json()['verified_available_inventory'] == 0

def test_api_blocks_cross_org_and_employee_inventory(world, api):
    root = f'/api/v1/business/organizations/{world.other.id}'
    assert api.get(root + '/records/inventory').status_code == 404
    app.dependency_overrides[actor_for] = lambda: world.user
    root = f'/api/v1/business/organizations/{world.org.id}'
    assert api.get(root + '/records/inventory').status_code == 403

def test_personal_notifications_and_assignments(world, api):
    w = world
    attendance(w)
    data = visit(w)
    app.dependency_overrides[actor_for] = lambda: w.user
    root = f'/api/v1/business/organizations/{w.org.id}'
    rows = api.get(root + '/records/assignment').json()['records']
    assert len(rows) == 1 and rows[0]['id'] == str(data['assignment_id'])
    rows = api.get(root + '/records/notifications').json()['records']
    assert len(rows) == 1
    assert api.post(root + '/notifications/' + rows[0]['id'] + '/read').status_code == 200

def test_no_unauthenticated_access(world, api):
    app.dependency_overrides.pop(actor_for, None)
    assert api.get(f'/api/v1/business/organizations/{world.org.id}/records/inventory').status_code == 401
    assert api.get('/dashboard/inventory', follow_redirects=False).status_code == 303

def test_xlsx_inventory_import(world, api):
    from openpyxl import Workbook
    from io import BytesIO
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(['code', 'title', 'service', 'availability', 'price_inr'])
    sheet.append(['X1', 'Test interior', 'interiors', 'available', 250000])
    data = BytesIO()
    workbook.save(data)
    workbook.close()
    root = f'/api/v1/business/organizations/{world.org.id}'
    result = api.post(root + '/inventory/import', files={'file': ('items.xlsx', data.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert result.status_code == 200, result.text
    assert result.json()['imported'] == 1

def test_device_disabled_rejects_events(world):
    w = world
    result = svc.register_device(w.db, w.admin, w.org.id, s.DeviceInput(branch_id=w.branch.id, name='Test terminal', code='T1'))
    device = w.db.get(m.Device, result['id'])
    device.is_active = False
    w.db.commit()
    with pytest.raises(HTTPException) as error:
        svc.ingest_device_event(w.db, device.id, result['device_token'], s.DeviceEvent(external_id='101', event_id='event1', direction='in', occurred_at=utc_now()))
    assert error.value.status_code == 401

def test_branch_scope_denies_reception_cross_branch(world):
    w = world
    with pytest.raises(HTTPException) as error:
        svc.check_in(w.db, w.reception, w.org.id, s.VisitInput(branch_id=w.branch2.id, customer_name='Test Customer', service='real_estate', requirement='Test enquiry'))
    assert error.value.status_code == 404

def test_new_pages_render_for_admin_and_staff(world, api, monkeypatch):
    import operations_app.operations.business_router as br
    w = world
    monkeypatch.setattr(br, 'get_browser_user', lambda request, db: w.admin)
    for module in br.MODULES:
        page = api.get('/dashboard/' + module)
        assert page.status_code == 200, (module, page.text)
        assert 'id="businessOrg"' in page.text and 'id="sidebar"' in page.text
    monkeypatch.setattr(br, 'get_browser_user', lambda request, db: w.user)
    for module in ['attendance', 'assignment', 'appointments', 'notifications']:
        page = api.get('/dashboard/' + module)
        assert page.status_code == 200
        assert 'href="/dashboard/inventory"' not in page.text
    assert api.get('/dashboard/inventory').status_code == 403
    assert api.get('/dashboard/reception').status_code == 403
