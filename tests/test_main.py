from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

def test_home():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["application"] == "Hollovest"
    assert response.json()["status"] == "running"

def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_customer_status():
    response = client.get("/api/v1/customer/status")

    assert response.status_code == 200
    assert response.json()["developer"] == "A"
    assert response.json()["status"] == "running"

def test_customer_services():
    response = client.get("/api/v1/customer/services")

    assert response.status_code == 200

    services = response.json()["services"]

    assert "Real Estate" in services
    assert "Interior Designing" in services
    assert "Construction" in services

def test_api_documentation():
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/customer/services" in response.json()["paths"]