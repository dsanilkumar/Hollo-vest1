"""Refinement checks that need neither PostgreSQL nor an external AI provider."""
from uuid import uuid4
from decimal import Decimal
import pytest
from app.core.config import settings
from app.customer.ai.requirement_engine import analyze_requirement
from app.customer.ai.recommendation_engine import generate_recommendation
from app.customer.ai.service_guidance import service_questions
from app.customer.schemas.requirement import ExtractedRequirement
from app.customer.schemas.matching import MatchingResponse
from app.integration.staff_followup import generate_draft

@pytest.mark.parametrize('service,text,keyword', [('construction', 'Build a villa in Bengaluru within 80 lakh, 2000 sqft', 'floors'), ('interiors', 'Modular kitchen in Hyderabad within 5 lakh', 'rooms'), ('renovation', 'Refurbishment in Chennai within 8 lakh', 'condition'), ('architecture', 'Floor plan in Bengaluru within 2 lakh', 'drawings'), ('consultation', 'Consultation in Hyderabad', 'specialist')])
def test_service_clarification(monkeypatch, service, text, keyword):
    monkeypatch.setattr(settings, 'ai_provider', 'local')
    result = analyze_requirement(text)
    assert result.requirements.service_type == service
    assert any((keyword in q.lower() for q in result.follow_up_questions))

@pytest.mark.parametrize('service', ['construction', 'interiors', 'renovation', 'architecture', 'consultation', 'real_estate'])
def test_contextual_local_followup(monkeypatch, service):
    monkeypatch.setattr(settings, 'ai_provider', 'local')
    content, provider = generate_draft(service, 'Bengaluru', 'email', context={'budget_max': Decimal('500000.00'), 'area_sqft': 1200, 'timeline_days': 60, 'contact': 'private@example.com'})
    assert provider == 'local' and 'Bengaluru' in content and ('500000.00' in content) and ('1200' in content) and ('60' in content)
    assert service_questions(service)[0] in content
    assert 'private@example.com' not in content
    assert 'prefer not to receive' in content

def test_unknown_facts_are_not_fabricated(monkeypatch):
    monkeypatch.setattr(settings, 'ai_provider', 'local')
    content, _ = generate_draft('construction', None, 'phone', context={'budget_max': None, 'area_sqft': 'unknown'})
    assert 'maximum budget (INR)' not in content and 'area (sq ft)' not in content

def test_service_no_match_recommendation():
    req = ExtractedRequirement(service_type='renovation', city='Bengaluru', budget_max=500000)
    match = MatchingResponse(enquiry_id=uuid4(), source='company', is_demo=False, status='no_matches', total_candidates=0, total_matches=0, message='No matches')
    generated = generate_recommendation('Test Client', req, match)
    assert 'No verified service packages' in generated.message
    assert 'condition' in generated.message
    assert not generated.property_ids

def test_migration_postgresql_ddl():
    import importlib.util
    import io
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    path = Path(__file__).resolve().parents[1] / 'operations_migrations/versions/d120dec07001_projects.py'
    spec = importlib.util.spec_from_file_location('project_migration', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buf = io.StringIO()
    ctx = MigrationContext.configure(dialect_name='postgresql', opts={'as_sql': True, 'output_buffer': buf})
    with Operations.context(ctx):
        module.upgrade()
    sql = buf.getvalue()
    assert 'CREATE TABLE projects' in sql and 'CREATE TABLE project_tasks' in sql
    assert 'ck_task_status' in sql and 'ck_task_progress' in sql
    assert 'DROP TABLE' not in sql and 'DELETE FROM' not in sql

def test_ungrounded_model_city_and_budget_falls_back():

    class Model:

        def extract(self, *args):
            return {'service_type': 'construction', 'city': 'Mumbai', 'budget_max': 8000000}
    result = analyze_requirement('Build a house in Bengaluru within 50 lakh', provider=Model())
    assert result.fallback_used and result.requirements.city == 'Bengaluru'
    assert result.requirements.budget_max == Decimal('5000000')

def test_model_cannot_invent_budget_from_no_amount():

    class Model:

        def extract(self, *args):
            return {'service_type': 'interiors', 'budget_max': 100000}
    result = analyze_requirement('Need interior design', provider=Model())
    assert result.fallback_used and result.requirements.budget_max is None

def test_grounded_model_result_retained():

    class Model:

        def extract(self, *args):
            return {'service_type': 'construction', 'city': 'Bengaluru', 'budget_max': 8000000, 'area_sqft': 2000}
    result = analyze_requirement('Build a villa in Bengaluru within 80 lakh, 2000 sqft', provider=Model())
    assert not result.fallback_used and result.provider == 'groq'

def test_draft_rejects_invented_numeric_claim(monkeypatch):
    import httpx
    from pydantic import SecretStr
    monkeypatch.setattr(settings, 'ai_provider', 'groq')
    monkeypatch.setattr(settings, 'groq_api_key', SecretStr('test-key'))

    class FakeClient:

        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, *args, **kwargs):
            return httpx.Response(200, request=httpx.Request('POST', 'https://example.com'), json={'choices': [{'message': {'content': 'We guarantee completion in 2 days and a price of 100 rupees.'}}]})
    monkeypatch.setattr(httpx, 'Client', FakeClient)
    content, provider = generate_draft('renovation', 'Bengaluru', 'email', context={'budget_max': 500000})
    assert provider == 'local' and 'guarantee' not in content

def test_verified_generic_plot_uses_explicit_title_only():
    from app.customer.ai.matching_engine import verified_inventory_property_type, property_type_matches
    assert verified_inventory_property_type('plot', 'Whitefield residential plot') == 'residential plot'
    assert verified_inventory_property_type('plot', 'Commercial land in Hyderabad') == 'commercial plot'
    assert verified_inventory_property_type('plot', 'Premium plot') == 'plot'
    assert not property_type_matches('residential plot', verified_inventory_property_type('plot', 'Premium plot'))
    assert not property_type_matches('residential plot', verified_inventory_property_type('plot', 'Commercial plot'))

def test_bare_budget_and_explicit_construction_details(monkeypatch):
    monkeypatch.setattr(settings, 'ai_provider', 'local')
    result = analyze_requirement('Build a two-floor house in Hyderabad, 2400 sqft, budget of 8500000, turnkey construction', 'construction')
    assert result.requirements.budget_max == Decimal('8500000')
    assert result.requirements.area_sqft == Decimal('2400')
    assert 'two-floor' in result.requirements.additional_requirements
    assert 'turnkey construction' in result.requirements.additional_requirements

def test_area_is_not_a_budget_even_if_budget_is_mentioned():

    class Model:

        def extract(self, *args):
            return {'service_type': 'construction', 'city': 'Hyderabad', 'budget_max': 2400, 'area_sqft': 2400}
    result = analyze_requirement('Build a house in Hyderabad on 2400 sqft. Budget is not decided.', 'construction', provider=Model())
    assert result.fallback_used
    assert result.requirements.budget_max is None

def test_explicit_locality_cannot_be_changed_by_model():

    class Model:

        def extract(self, *args):
            return {'service_type': 'real_estate', 'city': 'Bengaluru', 'location': 'Indiranagar', 'budget_max': 9000000}
    result = analyze_requirement('Purchase a plot in Whitefield, Bengaluru within 90 lakh.', provider=Model())
    assert result.fallback_used
    assert result.requirements.location == 'Whitefield'

def test_demo_contacts_are_local_and_designated(monkeypatch):
    from types import SimpleNamespace
    from pydantic import SecretStr
    from app.integration.demo import demo_contact, fictional_contact
    monkeypatch.delenv('RENDER', raising=False)
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'hosted_database_url', SecretStr(''))
    monkeypatch.setattr(settings, 'db_host', 'localhost')
    monkeypatch.setattr(settings, 'staff_approval_required', True)
    monkeypatch.setattr(settings, 'integration_enabled', True)
    aarav = SimpleNamespace(phone='+12025550101', email='qa.customer01@example.com')
    other = SimpleNamespace(phone='+12025550102', email='qa.customer02@example.com')
    wrong = SimpleNamespace(phone='+12025550101', email='qa.customer02@example.com')
    assert demo_contact(aarav)
    assert fictional_contact(other) and (not demo_contact(other))
    assert not fictional_contact(wrong) and (not demo_contact(wrong))
    monkeypatch.setenv('RENDER', 'true')
    assert not demo_contact(aarav)

def test_two_customer_csv_has_no_real_consent():
    from pathlib import Path
    from app.integration.staff_inputs import parse_contacts_csv
    rows = parse_contacts_csv((Path(__file__).resolve().parents[1] / 'samples/customers.csv').read_bytes())
    assert [row[0].full_name for row in rows] == ['Aarav Mehta', 'Dev Shah']
    assert all((not row[0].permitted_channels for row in rows))
    assert all((row[0].city and row[0].address and row[2] for row in rows))
