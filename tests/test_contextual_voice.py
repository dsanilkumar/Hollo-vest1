from app.journey.voice_advisor import choose_voice_reply
from app.core.config import settings

def test_contextual_grounding(monkeypatch):
    monkeypatch.setattr(settings, 'voice_ai_provider', 'local')
    ctx = {'requirement': 'Buy a plot in Hyderabad under 80 lakh', 'matches': ['Gachibowli plot, INR 7,500,000'], 'history': [{'customer': 'I prefer Hyderabad', 'assistant': 'Understood'}]}

    def reply(text):
        return choose_voice_reply(text, 'question', [], 1, context=ctx)[0]
    assert 'Hyderabad' in reply('Do you remember my requirements?')
    assert '7,500,000' in reply('What properties are available?')
    assert 'Nothing has been changed' in reply('Actually I want Bengaluru')
    assert 'cannot authorize' in reply('Can you offer me a discount?')
    assert 'Staff must confirm' in reply('Can I request an appointment?')
    assert choose_voice_reply('STOP', 'opt_out', [], 1, context=ctx)[1]

def test_empty_inventory_is_not_invented(monkeypatch):
    monkeypatch.setattr(settings, 'voice_ai_provider', 'local')
    assert 'No current matching inventory' in choose_voice_reply('What plots are available?', 'question', [], 1, context={'requirement': 'A plot', 'matches': []})[0]

def test_portal_uses_single_staff_login(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setenv('HOLLO_DEMO_PASSWORD', 'obsolete-test-value')
    c = TestClient(app)
    response = c.get('/portal', follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/login'
    assert c.get('/login').status_code == 200
    assert c.get('/health').status_code == 200
    assert c.post('/demo-access', json={'username': 'demo', 'password': 'obsolete-test-value'}).status_code in {404, 405}

def test_preview_disabled_with_live_provider(monkeypatch):
    from app.journey.preview import preview_enabled
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'whatsapp_provider', 'meta')
    assert not preview_enabled()

def test_hosted_database_url_both_modules(monkeypatch):
    from app.core.config import Settings
    from operations_app.core.config import Settings as StaffSettings
    monkeypatch.setenv('DATABASE_URL', 'postgres://test:fake@db.example/hosted_demo?sslmode=require')
    a, b = (Settings(), StaffSettings())
    assert a.database_url == b.database_url
    assert a.database_url.drivername == 'postgresql+psycopg'
    assert a.database_url.database == 'hosted_demo'
