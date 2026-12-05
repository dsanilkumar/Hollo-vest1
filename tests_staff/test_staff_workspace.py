"""Staff-only regression checks. No calls to external AI or delivery providers."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.main import app, LEGACY_TEST_ROUTES
from app.core.config import settings
from app.integration import staff_workspace as workspace, staff_followup
from app.integration.staff_inputs import ContactInput, parse_contacts_csv, ApprovalInput, AppointmentInput
from app.communications.models import CommunicationDispatch, IncomingCommunication
from app.customer.models import Customer, Enquiry
from operations_app.core.database import get_db
from operations_app.operations.business_router import actor_for
from operations_app.auth import browser
from operations_app.core.navigation import get_navigation
from tests_integration.test_bridge import world


def test_single_login_and_customer_api_closed(monkeypatch):
    assert not LEGACY_TEST_ROUTES
    monkeypatch.setenv('HOLLO_DEMO_PASSWORD', 'obsolete-password')
    c = TestClient(app)
    for path in ('/', '/portal', '/demo-access', '/website/', '/website/register', '/website/login'):
        result = c.get(path, headers={'Accept': 'text/html'}, follow_redirects=False)
        assert result.status_code == 303 and result.headers['location'] == '/login'
    assert c.post('/api/v1/auth/register', json={}).status_code == 404
    result = c.get('/login')
    assert result.status_code == 200
    assert 'Hollovest' in result.text and 'Switch workspace' not in result.text
    assert '/static/css/auth.css' in result.text
    assert result.headers['cache-control'] == 'no-store'


def test_private_pages_and_api():
    c = TestClient(app)
    for path in ('customers','customer-requests','customer-check-in','ai-follow-up'):
        result = c.get('/dashboard/'+path, follow_redirects=False)
        assert result.status_code == 303 and result.headers['location'] == '/login'
    prefix = '/api/v1/integration/organizations/'+str(settings.organization_id)
    for path in ('/customers', '/requests', '/ai-follow-up'):
        assert c.get(prefix+path).status_code == 401
    assert c.get('/static/css/staff_workspace.css').status_code == 200
    assert c.get('/static/js/staff_workspace.js').status_code == 200
    assert c.get('/customer-static/css/style.css').status_code == 404


def test_csv_validation_normalization():
    rows = parse_contacts_csv(b'full_name,phone,email,service_type,requirement_text\nTest Client,9876543210,test@example.com,real_estate,Looking for a residential plot\n')
    data, service, requirement = rows[0]
    assert data.phone == '+919876543210' and data.email == 'test@example.com'
    assert service.value == 'real_estate' and 'residential' in requirement
    assert not hasattr(data, 'whatsapp_consent')


@pytest.mark.parametrize('raw', [b'email,phone\nx@y.com,9876543210', b'full_name,phone\nTest,123',
    b'full_name,phone,consent\nTest,9876543210,yes', b'full_name,phone,service_type\nTest,9876543210,real_estate',
    b'full_name,phone\nTest,9876543210,extra', b'full_name,phone\n'])
def test_invalid_csv(raw):
    with pytest.raises(ValueError):
        parse_contacts_csv(raw)


def test_followup_approval_requires_explicit_confirmation():
    with pytest.raises(ValidationError):
        ApprovalInput(content='Please confirm your requirements.', mode='manual', confirmed=False)
    with pytest.raises(ValidationError):
        ApprovalInput(content='Please confirm your requirements.', mode='auto', confirmed=True)


def test_followup_draft_and_manual_urls(monkeypatch):
    monkeypatch.setattr(settings,'ai_provider','local')
    content, provider = staff_followup.generate_draft('real_estate','Bengaluru','whatsapp')
    assert provider == 'local' and 'Bengaluru' in content and 'Hollovest' in content
    assert staff_followup.manual_link('whatsapp','+919876543210',content).startswith('https://wa.me/919876543210?text=')
    assert staff_followup.manual_link('email','test@example.com',content).startswith('mailto:test@example.com?')
    assert staff_followup.manual_link('phone','+919876543210',content) == 'tel:+919876543210'
    with pytest.raises(ValueError): staff_followup.manual_link('phone','123',content)


def test_appointment_requires_future_timezone():
    with pytest.raises(ValidationError):
        AppointmentInput(enquiry_id=uuid4(), mode='branch_visit', preferred_at=datetime.now(), location='Bengaluru')
    valid = AppointmentInput(enquiry_id=uuid4(), mode='branch_visit', preferred_at=datetime.now(timezone.utc)+timedelta(days=1),location='Bengaluru')
    assert valid.location=='Bengaluru'


def test_navigation_admin_only():
    def paths(role): return {i['path'] for g in get_navigation(role,'/dashboard') for i in g['items']}
    assert {'/dashboard/customers','/dashboard/ai-follow-up','/dashboard/customer-requests'}.issubset(paths('company_admin'))
    assert '/dashboard/customers' not in paths('employee')
    assert '/dashboard/ai-follow-up' not in paths('employee')


def test_static_assets_match_and_proxy_config():
    root=Path(__file__).resolve().parents[1]
    for p in (root/'operations_app/static').rglob('*'):
        if p.is_file(): assert (root/'vercel_frontend/static'/p.relative_to(root/'operations_app/static')).read_bytes()==p.read_bytes()
    config=json.loads((root/'vercel_frontend/vercel.json').read_text())
    assert config['redirects'][0]['destination']=='/login'
    assert config['rewrites'][-1]['destination']=='https://hollovest.onrender.com/:path*'


@pytest.fixture
def staff_client(world, monkeypatch):
    monkeypatch.setattr(workspace, 'SessionLocal', sessionmaker(bind=world.a.get_bind(),expire_on_commit=False,autoflush=False))
    monkeypatch.setattr(settings,'ai_provider','local')
    app.dependency_overrides[get_db] = lambda: world.b
    app.dependency_overrides[actor_for] = lambda: world.admin
    monkeypatch.setattr(workspace,'get_browser_user',lambda req,db:world.admin)
    from app.integration import routes
    monkeypatch.setattr(routes,'get_browser_user',lambda req,db:world.admin)
    try: yield TestClient(app), '/api/v1/integration/organizations/'+str(world.org)
    finally: app.dependency_overrides.clear()


def test_authenticated_staff_pages(staff_client):
    c, base = staff_client
    for path, expected in (('customers','Import customer CSV'),('customer-requests','Appointment requests'),('ai-follow-up','Generate a follow-up'),('customer-check-in','Find an existing customer')):
        result=c.get('/dashboard/'+path)
        assert result.status_code==200, result.text
        assert expected in result.text
        assert 'Switch workspace' not in result.text
        assert 'Three-day follow-up preview' not in result.text


def test_contact_and_approval_lifecycle(world, staff_client):
    c, base = staff_client
    records = c.get(base+'/customers').json()['records']
    assert any(row['id']==str(world.customer.id) for row in records)
    result = c.post(base+'/ai-follow-up/draft',json={'enquiry_id':str(world.enquiry.id),'channel':'whatsapp'})
    assert result.status_code==201, result.text
    draft = result.json(); assert draft['status']=='pending'
    body={'content':draft['content'],'mode':'simulation','confirmed':True}
    assert c.post(base+'/ai-follow-up/'+draft['id']+'/approve',json=body).status_code==403
    permitted = c.post(base+'/customers/'+str(world.customer.id)+'/permission',json={'channel':'whatsapp','granted':True,'evidence':'Verified test consent on call'})
    assert permitted.status_code==200, permitted.text
    approved=c.post(base+'/ai-follow-up/'+draft['id']+'/approve',json=body)
    assert approved.status_code==200, approved.text
    assert approved.json()['status']=='simulated'
    assert c.post(base+'/ai-follow-up/'+draft['id']+'/approve',json=body).status_code==409
    assert c.post(base+'/ai-follow-up/'+draft['id']+'/record-reply',json={'outcome':'interested','note':'Test simulated reply'}).status_code==409


def test_scope_denies_nonadmin_and_wrong_org(world, staff_client):
    c, base = staff_client
    app.dependency_overrides[actor_for] = lambda: world.staff
    assert c.get(base+'/customers').status_code==403
    app.dependency_overrides[actor_for] = lambda: world.admin
    assert c.get('/api/v1/integration/organizations/'+str(uuid4())+'/customers').status_code==404


def test_csv_import_and_staff_request_creation(world, staff_client):
    c, base = staff_client
    csv = b'full_name,phone,email,service_type,requirement_text\nNew Client,9876543210,new@example.com,real_estate,Need a residential plot in Bengaluru\n'
    result = c.post(base+'/customers/import', files={'file':('customers.csv',csv,'text/csv')})
    assert result.status_code == 201, result.text
    assert result.json()['customers_added'] == 1
    assert result.json()['requests_added'] == 1
    again = c.post(base+'/customers/import', files={'file':('customers.csv',csv,'text/csv')})
    assert again.status_code == 201, again.text
    assert again.json()['customers_added'] == 0 and again.json()['duplicate_requests'] == 1
    records = c.get(base+'/customers?q=New%20Client').json()['records']
    assert len(records) == 1 and records[0]['permissions'] == {'whatsapp':False,'email':False,'phone':False}
    new = c.post(base+'/requests',json={'customer_id':records[0]['id'],'service_type':'interiors','requirement_text':'Design interiors for a two bedroom home'})
    assert new.status_code == 201, new.text
    invalid = c.post(base+'/customers/import', files={'file':('bad.csv',b'full_name,phone\nAnother,9876543211\nBad,123\n','text/csv')})
    assert invalid.status_code == 422
    assert c.get(base+'/customers?q=Another').json()['total'] == 0


def test_manual_handoff_reply_and_appointment(world, staff_client):
    c, base = staff_client
    cust = str(world.customer.id); enq = str(world.enquiry.id)
    assert c.post(base+'/customers/'+cust+'/permission',json={'channel':'email','granted':True,'evidence':'Customer gave permission in test call'}).status_code==200
    result = c.post(base+'/ai-follow-up/draft',json={'enquiry_id':enq,'channel':'email'})
    assert result.status_code == 201, result.text
    draft=result.json(); result=c.post(base+'/ai-follow-up/'+draft['id']+'/approve',json={'content':draft['content'],'mode':'manual','confirmed':True})
    assert result.status_code==200, result.text
    assert result.json()['status']=='unknown' and result.json()['manual_url'].startswith('mailto:')
    result=c.post(base+'/ai-follow-up/'+draft['id']+'/record-reply',json={'outcome':'contact_request','note':'Customer requested a specialist call'})
    assert result.status_code==200, result.text
    followups=c.get(base+'/ai-follow-up').json()['records']
    assert followups[0]['reply']['outcome']=='contact_request'
    ap=c.post(base+'/appointment-requests',json={'enquiry_id':enq,'mode':'branch_visit','preferred_at':(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),'location':'Bengaluru','note':'Client prefers this time'})
    assert ap.status_code==201, ap.text
    records=c.get(base+'/appointments').json()['records']
    assert any(r['id']==ap.json()['id'] for r in records)


def test_check_in_lookup_supports_company_phone(world, staff_client):
    c, base = staff_client
    result = c.post(base+'/customer-lookup',json={'phone':world.customer.phone})
    assert result.status_code==200, result.text
    assert result.json()['id']==str(world.customer.id)
