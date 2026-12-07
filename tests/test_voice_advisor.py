import json
import httpx
import pytest
from pydantic import SecretStr
from app.core.config import settings
from app.journey import voice_advisor

@pytest.fixture(autouse=True)
def advisor_settings(monkeypatch):
    monkeypatch.setattr(settings, 'app_env', 'testing')
    monkeypatch.setattr(settings, 'voice_ai_provider', 'groq')
    monkeypatch.setattr(settings, 'groq_api_key', SecretStr('test-not-a-real-key'))

def mock_client(monkeypatch, result):

    class MockClient:

        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            assert url == voice_advisor.GROQ_URL
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]}, request=httpx.Request('POST', url))
    monkeypatch.setattr(voice_advisor.httpx, 'Client', MockClient)

def test_groq_selects_only_allowed_reply(monkeypatch):
    mock_client(monkeypatch, {'index': 1})
    reply, done, provider = voice_advisor.choose_voice_reply('What is the price?', 'question', [], 1)
    assert provider == 'groq' and (not done) and ('cannot verify real availability' in reply)

@pytest.mark.parametrize('index', [-1, 999, True, '1'])
def test_groq_invalid_choice_falls_back(monkeypatch, index):
    mock_client(monkeypatch, {'index': index})
    reply, done, provider = voice_advisor.choose_voice_reply('What is the price?', 'question', [], 1)
    assert provider == 'local' and 'cannot confirm real inventory' in reply

def test_terminal_intent_never_calls_groq(monkeypatch):

    def forbidden(*a, **kw):
        raise AssertionError('No external call allowed')
    monkeypatch.setattr(voice_advisor.httpx, 'Client', forbidden)
    assert voice_advisor.choose_voice_reply('STOP', 'opt_out', [], 1)[1:] == (True, 'local')

def test_default_local_voice_does_not_call_groq(monkeypatch):
    monkeypatch.setattr(settings, 'voice_ai_provider', 'local')

    def forbidden(*a, **kw):
        raise AssertionError('No external call allowed')
    monkeypatch.setattr(voice_advisor.httpx, 'Client', forbidden)
    assert voice_advisor.choose_voice_reply('What is the price?', 'question', [], 1)[2] == 'local'
