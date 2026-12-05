import pytest
from app.core.config import settings

@pytest.fixture(autouse=True)
def standalone_customer_defaults(monkeypatch):
    monkeypatch.setattr(settings, "integration_enabled", False)
    monkeypatch.setattr(settings, "inventory_mode", "demo")

    monkeypatch.setattr(settings, "staff_approval_required", False)
    monkeypatch.setattr(settings, "whatsapp_provider", "simulation")
    monkeypatch.setattr(settings, "voice_provider", "simulation")
    monkeypatch.setattr(settings, "follow_up_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_auto_prepare", True)
