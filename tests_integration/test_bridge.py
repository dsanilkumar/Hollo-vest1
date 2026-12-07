"""Integration workflow checks on SQLite attached schemas (no external providers).

The installed PostgreSQL suites and migrations still require real PostgreSQL.
These tests exercise the actual cross-schema queries and both modules' services.
"""
from datetime import datetime, timedelta, timezone
import os
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, func, text, delete
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.core.config import settings
from app.core.database import Base as CustomerBase
from app.customer.models import Customer, Enquiry
from app.customer.schemas.requirement import ExtractedRequirement
from app.customer.services.matching_service import find_customer_matches
from app.journey.models import LeadReview, AppointmentRequest
from app.integration import bridge, inventory
from app.integration.routes import Decision, Arrival
from operations_app.auth.models import User
from operations_app.auth.audit_models import SecurityAuditLog
from operations_app.auth import rate_limit_models
from operations_app.core.database import Base as OperationsBase
from operations_app.core.security import utc_now
from operations_app.operations.models import Organization, Branch, Department
from operations_app.operations import business_models as m, business_service as svc, business_schemas as s

@pytest.fixture
def world(monkeypatch):
    use_pg = os.getenv('HOLLO_BRIDGE_POSTGRES') == '1'
    if use_pg:
        if settings.app_env != 'testing' or settings.db_name != 'holloenterprise_test':
            pytest.fail('Use the dedicated holloenterprise_test database')
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as connection:
            assert connection.execute(text('SELECT current_database()')).scalar_one() == 'holloenterprise_test'
    else:
        engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})

        @event.listens_for(engine, 'connect')
        def attach(conn, _):
            conn.execute("ATTACH DATABASE ':memory:' AS public")
            conn.execute("ATTACH DATABASE ':memory:' AS operations")
            conn.create_function('clock_timestamp', 0, lambda: datetime.now(timezone.utc).isoformat(sep=' '))
    ca = engine.execution_options(schema_translate_map={None: 'public'})
    op = engine.execution_options(schema_translate_map={None: 'operations'})
    if not use_pg:
        CustomerBase.metadata.create_all(ca)
        OperationsBase.metadata.create_all(op)
    org = uuid4()
    monkeypatch.setattr(settings, 'organization_id', org)
    monkeypatch.setattr(settings, 'integration_enabled', True)
    monkeypatch.setattr(settings, 'app_env', 'testing')
    monkeypatch.setattr(settings, 'inventory_mode', 'company')
    monkeypatch.setattr(settings, 'integration_branch_id', None)
    monkeypatch.setattr(inventory, 'SessionLocal', sessionmaker(bind=op, expire_on_commit=False, autoflush=False))
    try:
        with Session(ca, expire_on_commit=False) as a, Session(op, expire_on_commit=False) as b:
            company = Organization(id=org, name='Test Company', slug='test-company-' + org.hex, is_active=True)
            b.add(company)
            b.flush()
            branch = Branch(organization_id=org, name='Bengaluru office', code='BLR', city='Bengaluru', address='Test address', is_active=True)
            dept = Department(organization_id=org, name='Real estate', code='RE', service_type='real_estate', is_active=True)
            b.add_all([branch, dept])
            b.flush()
            admin = User(organization_id=org, full_name='Test Admin', email=f'admin-{org.hex}@example.com', role='company_admin', password_hash='not-used', is_active=True)
            staff = User(organization_id=org, branch_id=branch.id, full_name='Test Employee', email=f'employee-{org.hex}@example.com', role='employee', password_hash='not-used', is_active=True)
            b.add_all([admin, staff])
            b.commit()
            employee = svc.save_employee(b, admin, org, s.EmployeeInput(user_id=staff.id, department_id=dept.id, code='E1', skills=['real_estate'], experience_years=5, capacity=3))
            svc.manual_attendance(b, admin, org, s.AttendanceInput(employee_id=employee.id, direction='in'))
            customer = Customer(organization_id=org, full_name='Test Customer', email='customer@example.com', phone='+919000000001', is_active=True)
            a.add(customer)
            a.flush()
            requirement = ExtractedRequirement(service_type='real_estate', intent='purchase', property_type='residential plot', city='Bengaluru', location='Indiranagar', area_sqft=1500, budget_max=12000000)
            enquiry = Enquiry(customer_id=customer.id, service_type='real_estate', requirement_text='Buy a 1500 sqft residential plot in Bengaluru below 1.2 crore', city='Bengaluru', location='Indiranagar', area_sqft=1500, budget_max=12000000, extracted_requirements={'analysis_completed': True, 'analysis': {'requirements': requirement.model_dump(mode='json')}}, status='new')
            a.add(enquiry)
            a.commit()
            yield SimpleNamespace(a=a, b=b, org=org, branch=branch, dept=dept, admin=admin, staff=staff, employee=employee, customer=customer, enquiry=enquiry)
    finally:
        if use_pg:
            with Session(op) as cleanup:
                for table in reversed(OperationsBase.metadata.sorted_tables):
                    if table.name == 'organizations':
                        cleanup.execute(delete(table).where(table.c.id == org))
                    elif 'organization_id' in table.c:
                        cleanup.execute(delete(table).where(table.c.organization_id == org))
                cleanup.commit()
            with Session(ca) as cleanup:
                customer_ids = select(Customer.id).where(Customer.organization_id == org)
                from app.journey.models import VoiceSession, VoiceTurn, FollowUpPlan, FollowUpStep
                from app.communications.models import CommunicationDispatch, IncomingCommunication
                from app.customer.models import Consent, Conversation, Message
                from app.automation.models import AutomationJob
                cleanup.execute(delete(VoiceTurn).where(VoiceTurn.session_id.in_(select(VoiceSession.id).where(VoiceSession.customer_id.in_(customer_ids)))))
                cleanup.execute(delete(FollowUpStep).where(FollowUpStep.plan_id.in_(select(FollowUpPlan.id).where(FollowUpPlan.customer_id.in_(customer_ids)))))
                cleanup.execute(delete(Message).where(Message.conversation_id.in_(select(Conversation.id).where(Conversation.customer_id.in_(customer_ids)))))
                cleanup.execute(delete(Conversation).where(Conversation.customer_id.in_(customer_ids)))
                cleanup.execute(delete(AutomationJob).where(AutomationJob.organization_id == org))
                for table in (VoiceSession.__table__, FollowUpPlan.__table__, IncomingCommunication.__table__, CommunicationDispatch.__table__, Consent.__table__, AppointmentRequest.__table__, LeadReview.__table__, Enquiry.__table__):
                    cleanup.execute(delete(table).where(table.c.customer_id.in_(customer_ids)))
                cleanup.execute(delete(Customer).where(Customer.organization_id == org))
                cleanup.commit()
        engine.dispose()

def add_inventory(w, code='P1', **changes):
    data = dict(code=code, title='Verified test plot', service='real_estate', city='Bengaluru', locality='Indiranagar', property_type='residential plot', transaction_type='purchase', price_basis='total', area_sqft=1500, price_inr=10000000, availability='available', verified=True)
    data.update(changes)
    return svc.save_inventory(w.b, w.admin, w.org, s.InventoryInput(**data))

def add_review(w):
    review = LeadReview(organization_id=w.org, customer_id=w.customer.id, enquiry_id=w.enquiry.id, signal='interested', source='whatsapp_simulation', is_simulated=True, status='pending')
    w.a.add(review)
    w.a.commit()
    return review

def add_request(w):
    row = AppointmentRequest(organization_id=w.org, customer_id=w.customer.id, enquiry_id=w.enquiry.id, request_id=uuid4(), mode='branch_visit', preferred_at=utc_now() + timedelta(days=2), location='Bengaluru', note='Discuss purchase', status='requested')
    w.a.add(row)
    w.a.commit()
    return row

def test_combined_routes_and_branding():
    client = TestClient(app)
    assert client.get('/').json()['application'] == 'Hollovest'
    assert client.get('/portal', follow_redirects=False).headers['location'] == '/login'
    for url in ['/website/', '/website/login', '/login']:
        resp = client.get(url)
        assert resp.status_code == 200
        assert 'Hollovest' in resp.text
        assert 'Powered by HolloConnect AI' in resp.text
        assert 'Powered by Ivory Connect AI' not in resp.text
    paths = app.openapi()['paths']
    assert '/api/v1/auth/login' in paths
    assert '/api/v1/staff-auth/login' in paths
    assert '/api/v1/business/organizations/{org}/inventory' in paths
    assert '/api/v1/integration/organizations/{org}/check-in' in paths
    assert '/api/v1/customer/enquiries/{enquiry_id}/journey' in paths

def test_company_inventory_uses_verified_records_only(world):
    w = world
    correct = add_inventory(w)
    add_inventory(w, 'UNVERIFIED', verified=False)
    add_inventory(w, 'RESERVED', availability='reserved')
    add_inventory(w, 'STALE').verified_at = utc_now() - timedelta(days=31)
    w.b.commit()
    add_inventory(w, 'UNKNOWN', transaction_type=None)
    add_inventory(w, 'RENT', transaction_type='rent', price_basis='monthly')
    add_inventory(w, 'BAD_BASIS', price_basis='monthly')
    add_inventory(w, 'NO_BASIS', price_basis=None)
    add_inventory(w, 'OVER', price_inr=15000000)
    add_inventory(w, 'SMALL', area_sqft=1000)
    result = find_customer_matches(w.a, w.customer, w.enquiry.id)
    assert result.source == 'company' and (not result.is_demo)
    assert [x.property.id for x in result.matches] == [correct.id]

def test_other_tenant_inventory_not_visible(world):
    w = world
    add_inventory(w)
    from app.customer.inventory.provider import InventoryUnavailableError
    with pytest.raises(InventoryUnavailableError):
        inventory.CompanyInventoryProvider().list_properties(uuid4())

def test_company_service_package_matching(world):
    w = world
    package = add_inventory(w, 'INTERIOR', service='interiors', transaction_type=None, property_type='Full interior package', price_inr=800000)
    req = ExtractedRequirement(service_type='interiors', intent='design', city='Bengaluru', area_sqft=1200, budget_max=1000000)
    w.enquiry.extracted_requirements = {'analysis_completed': True, 'analysis': {'requirements': req.model_dump(mode='json')}}
    w.a.commit()
    result = find_customer_matches(w.a, w.customer, w.enquiry.id)
    assert [x.property.id for x in result.matches] == [package.id]
    assert result.matches[0].property.transaction_type == 'service'

def test_lead_handoff_is_idempotent_and_staff_approval_assigns(world):
    w = world
    review = add_review(w)
    assert bridge.sync_lead_reviews(w.b) == 1
    assert bridge.sync_lead_reviews(w.b) == 0
    lead = w.b.scalar(select(m.LeadApproval).where(m.LeadApproval.customer_review_id == review.id))
    assert lead.status == 'pending' and 'SIMULATED INTEREST' in lead.summary
    assert w.b.scalar(select(func.count()).select_from(m.Assignment)) == 0
    svc.decide_lead(w.b, w.admin, w.org, lead.id, s.DecisionInput(status='approved', note='Reviewed'))
    w.a.refresh(review)
    assert review.status == 'approved'
    assigned = w.b.scalar(select(m.Assignment).where(m.Assignment.approval_id == lead.id))
    assert assigned.employee_id == w.employee.id
    view = bridge.customer_operations_view(w.a, w.customer, w.enquiry.id)
    assert view['lead']['status'] == 'approved'
    assert view['assignments'][0]['employee_name'] == 'Test Employee'

def test_withdrawn_customer_review_cannot_be_approved(world):
    w = world
    review = add_review(w)
    bridge.sync_lead_reviews(w.b)
    lead = w.b.scalar(select(m.LeadApproval))
    review.status = 'withdrawn'
    w.a.commit()
    with pytest.raises(HTTPException) as exc:
        svc.decide_lead(w.b, w.admin, w.org, lead.id, s.DecisionInput(status='approved', note='Review'))
    assert exc.value.status_code == 409
    w.b.rollback()
    assert bridge.sync_lead_reviews(w.b) == 1
    w.b.refresh(lead)
    assert lead.status == 'withdrawn'
    assert w.b.scalar(select(func.count()).select_from(m.Assignment)) == 0

def test_ambiguous_branch_is_not_guessed(world):
    w = world
    review = add_review(w)
    w.b.add(Branch(organization_id=w.org, name='Second Bengaluru office', code='BLR2', city='Bengaluru', address='Other test address', is_active=True))
    w.b.commit()
    assert bridge.sync_lead_reviews(w.b) == 0
    assert w.b.scalar(select(func.count()).select_from(m.LeadApproval)) == 0

def test_appointment_confirmation_and_customer_cancellation(world):
    w = world
    req = add_request(w)
    rows = bridge.appointment_request_rows(w.b, w.admin, w.org)
    assert rows[0]['id'] == req.id
    result = bridge.decide_request(w.b, w.admin, w.org, req.id, Decision(decision='confirmed', branch_id=w.branch.id, employee_id=w.employee.id, note='Confirmed'))
    w.a.refresh(req)
    assert req.status == 'confirmed'
    appt = w.b.get(m.Appointment, result['appointment_id'])
    assert appt.status == 'scheduled'
    assert appt.customer_request_id == req.id
    view = bridge.customer_operations_view(w.a, w.customer, w.enquiry.id)
    assert view['appointments'][0]['status'] == 'scheduled'
    req.status = 'cancelled'
    bridge.cancel_linked_appointment(w.a, req)
    w.a.commit()
    w.b.refresh(appt)
    assert appt.status == 'cancelled'

def test_staff_cancellation_updates_customer_request(world):
    w = world
    req = add_request(w)
    result = bridge.decide_request(w.b, w.admin, w.org, req.id, Decision(decision='confirmed', branch_id=w.branch.id, employee_id=w.employee.id))
    svc.appointment_status(w.b, w.admin, w.org, result['appointment_id'], s.StatusInput(status='cancelled'))
    w.a.refresh(req)
    assert req.status == 'cancelled'

def test_appointment_overlap_does_not_confirm_request(world):
    w = world
    req = add_request(w)
    start = bridge.aware(req.preferred_at)
    svc.create_appointment(w.b, w.admin, w.org, s.AppointmentInput(branch_id=w.branch.id, employee_id=w.employee.id, customer_name='Existing booking', starts_at=start, ends_at=start + timedelta(hours=1)))
    with pytest.raises(HTTPException) as exc:
        bridge.decide_request(w.b, w.admin, w.org, req.id, Decision(decision='confirmed', branch_id=w.branch.id, employee_id=w.employee.id))
    assert exc.value.status_code == 409
    w.b.rollback()
    w.a.refresh(req)
    assert req.status == 'requested'

def test_reception_lookup_and_assignment(world):
    w = world
    found = bridge.lookup_customer(w.b, w.admin, w.org, w.customer.email)
    assert found['enquiries'][0]['id'] == w.enquiry.id
    data = Arrival(customer_id=w.customer.id, enquiry_id=w.enquiry.id, branch_id=w.branch.id)
    first = bridge.check_in_customer(w.b, w.admin, w.org, data)
    second = bridge.check_in_customer(w.b, w.admin, w.org, data)
    assert first == second and first['status'] == 'assigned'
    assert w.b.get(m.Assignment, first['assignment_id']).employee_id == w.employee.id
    assert bridge.customer_operations_view(w.a, w.customer, w.enquiry.id)['visits'][0]['status'] == 'assigned'

def test_ordinary_employee_cannot_use_customer_lookup(world):
    w = world
    with pytest.raises(HTTPException) as exc:
        bridge.lookup_customer(w.b, w.staff, w.org, w.customer.email)
    assert exc.value.status_code == 403

def test_invalid_organization_cannot_read_customer_requests(world):
    w = world
    with pytest.raises(HTTPException) as exc:
        bridge.appointment_request_rows(w.b, w.admin, uuid4())
    assert exc.value.status_code == 404

def test_workspace_reset_preserves_accounts_inventory_and_other_customer(world):
    """Real PostgreSQL only: verify the destructive reset and schema isolation."""
    if os.getenv('HOLLO_BRIDGE_POSTGRES') != '1':
        pytest.skip('Workspace reset requires PostgreSQL')
    from app.integration.reset import reset_records
    w = world
    add_inventory(w)
    add_review(w)
    bridge.sync_lead_reviews(w.b)
    add_request(w)
    other = Customer(organization_id=w.org, full_name='Other Customer', email='other@example.com', phone='+919000000002', is_active=True)
    w.a.add(other)
    w.a.flush()
    other_enquiry = Enquiry(customer_id=other.id, service_type='real_estate', requirement_text='Another independent requirement', extracted_requirements={}, status='new')
    w.a.add(other_enquiry)
    w.a.commit()
    other_id = other_enquiry.id
    result = reset_records(w.a, w.org, w.customer.id)
    w.a.commit()
    w.a.expire_all()
    w.b.expire_all()
    assert result['enquiries_removed'] == 1
    assert w.a.get(Customer, w.customer.id) is not None
    assert w.a.get(Enquiry, other_id) is not None
    assert w.b.scalar(select(func.count()).select_from(m.Inventory).where(m.Inventory.organization_id == w.org)) == 1
    assert w.b.scalar(select(func.count()).select_from(m.LeadApproval).where(m.LeadApproval.organization_id == w.org)) == 0
    result = reset_records(w.b, w.org)
    w.b.commit()
    w.a.expire_all()
    assert result['enquiries_removed'] == 1
    assert w.a.get(Customer, other.id) is not None
    assert w.a.get(Enquiry, other_id) is None

def test_workspace_reset_guard(world, monkeypatch):
    from app.integration.reset import reset_records, admin_scope, ResetInput
    from pydantic import ValidationError
    w = world
    with pytest.raises(ValidationError):
        ResetInput(confirmation='wrong')
    with pytest.raises(HTTPException) as role_error:
        admin_scope(w.staff)
    assert role_error.value.status_code == 403
    monkeypatch.setattr(settings, 'app_env', 'production')
    with pytest.raises(HTTPException) as env_error:
        reset_records(w.a, w.org, w.customer.id)
    assert env_error.value.status_code == 403

def test_three_day_preview_and_session_reuse(world, monkeypatch):
    from app.communications.consent_service import record_communication_preference
    from app.communications.models import CommunicationDispatch
    from app.journey.models import VoiceSession, FollowUpPlan
    from app.journey.services import enroll_follow_up, start_voice
    from app.journey.preview import advance_preview
    w = world
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'voice_provider', 'simulation')
    monkeypatch.setattr(settings, 'whatsapp_provider', 'simulation')
    monkeypatch.setattr(settings, 'follow_up_enabled', True)
    monkeypatch.setattr(settings, 'staff_approval_required', False)
    record_communication_preference(w.a, w.customer.id, 'phone', True)
    record_communication_preference(w.a, w.customer.id, 'whatsapp', True)
    w.a.commit()
    first = start_voice(w.a, w.customer, w.enquiry.id, uuid4())
    w.a.commit()
    assert start_voice(w.a, w.customer, w.enquiry.id, uuid4()).id == first.id
    w.a.commit()
    plan = enroll_follow_up(w.a, w.customer, w.enquiry.id)
    w.a.commit()
    assert plan.next_day == 1
    for day in (1, 2, 3, 4):
        result = advance_preview(w.a, w.enquiry.id, day)
        assert result['day'] == day
    assert result['status'] == 'completed'
    records = w.a.scalars(select(CommunicationDispatch).where(CommunicationDispatch.enquiry_id == w.enquiry.id)).all()
    assert len(records) == 6 and all((r.status == 'simulated' for r in records))
    assert w.a.scalar(select(func.count()).select_from(VoiceSession).where(VoiceSession.enquiry_id == w.enquiry.id, VoiceSession.status == 'active')) == 1
    assert w.a.scalar(select(LeadReview.id).where(LeadReview.enquiry_id == w.enquiry.id)) is None
    with pytest.raises(HTTPException):
        advance_preview(w.a, w.enquiry.id, 4)

def test_auto_retry_approved_lead_when_employee_returns(world, monkeypatch):
    from app.communications.consent_service import record_communication_preference
    w = world
    monkeypatch.setattr(settings, 'auto_retry_assignments', True)
    record_communication_preference(w.a, w.customer.id, 'whatsapp', True)
    w.a.commit()
    svc.manual_attendance(w.b, w.admin, w.org, s.AttendanceInput(employee_id=w.employee.id, direction='out'))
    review = add_review(w)
    bridge.sync_lead_reviews(w.b)
    lead = w.b.scalar(select(m.LeadApproval).where(m.LeadApproval.customer_review_id == review.id))
    svc.decide_lead(w.b, w.admin, w.org, lead.id, s.DecisionInput(status='approved', note='Approved for testing'))
    assert bridge.retry_approved_assignments(w.b) == 0
    svc.manual_attendance(w.b, w.admin, w.org, s.AttendanceInput(employee_id=w.employee.id, direction='in'))
    assert bridge.retry_approved_assignments(w.b) == 1
    assert bridge.retry_approved_assignments(w.b) == 0
    assert w.b.scalar(select(m.Assignment.employee_id).where(m.Assignment.approval_id == lead.id)) == w.employee.id

def test_auto_retry_respects_revoked_consent(world, monkeypatch):
    from app.communications.consent_service import record_communication_preference
    w = world
    monkeypatch.setattr(settings, 'auto_retry_assignments', True)
    record_communication_preference(w.a, w.customer.id, 'whatsapp', True)
    w.a.commit()
    svc.manual_attendance(w.b, w.admin, w.org, s.AttendanceInput(employee_id=w.employee.id, direction='out'))
    review = add_review(w)
    bridge.sync_lead_reviews(w.b)
    lead = w.b.scalar(select(m.LeadApproval).where(m.LeadApproval.customer_review_id == review.id))
    svc.decide_lead(w.b, w.admin, w.org, lead.id, s.DecisionInput(status='approved', note='Approved for testing'))
    record_communication_preference(w.a, w.customer.id, 'whatsapp', False)
    w.a.commit()
    svc.manual_attendance(w.b, w.admin, w.org, s.AttendanceInput(employee_id=w.employee.id, direction='in'))
    assert bridge.retry_approved_assignments(w.b) == 0

def test_voice_reads_fresh_inventory(world, monkeypatch):
    from app.communications.consent_service import record_communication_preference
    from app.journey.services import start_voice, voice_turn
    w = world
    monkeypatch.setattr(settings, 'voice_provider', 'simulation')
    monkeypatch.setattr(settings, 'voice_ai_provider', 'local')
    item = add_inventory(w)
    record_communication_preference(w.a, w.customer.id, 'phone', True)
    w.a.commit()
    session = start_voice(w.a, w.customer, w.enquiry.id, uuid4())
    w.a.commit()
    reply, _ = voice_turn(w.a, w.customer, w.enquiry.id, session.id, uuid4(), 'What properties are available?')
    w.a.commit()
    assert 'Verified test plot' in reply.assistant_text and '10,000,000' in reply.assistant_text
    item.availability = 'reserved'
    w.b.commit()
    reply, _ = voice_turn(w.a, w.customer, w.enquiry.id, session.id, uuid4(), 'What properties are available now?')
    w.a.commit()
    assert 'No current matching inventory' in reply.assistant_text

def test_listed_locations_from_current_inventory(world):
    w = world
    add_inventory(w)
    r = TestClient(app).get('/api/v1/customer/locations')
    assert r.status_code == 200
    assert {'city': 'Bengaluru', 'localities': ['Indiranagar']} in r.json()['locations']
