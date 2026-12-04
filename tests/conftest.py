import pytest
from app.core.config import settings

@pytest.fixture(autouse=True)
def standalone_customer_defaults(monkeypatch):
    monkeypatch.setattr(settings, "integration_enabled", False)
    monkeypatch.setattr(settings, "inventory_mode", "demo")
