from fastapi.testclient import TestClient

from sqlalchemy import inspect

from operations_app.main import app
from operations_app.core.database import engine


client = TestClient(app)


def test_home():

    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "running"
    assert response.json()["version"] == "0.1.0"


def test_health():

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_database_readiness():

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_customer_module():

    response = client.get(
        "/api/v1/operations/customer/status"
    )

    assert response.status_code == 200
    assert response.json()["developer"] == "A"
    assert response.json()["status"] == "running"


def test_operations_module():

    response = client.get(
        "/api/v1/operations/status"
    )

    assert response.status_code == 200
    assert response.json()["developer"] == "B"
    assert response.json()["status"] == "running"


def test_database_tables():

    inspector = inspect(engine)

    tables = set(
        inspector.get_table_names()
    )

    expected_tables = {
        "organizations",
        "branches",
        "departments",
        "alembic_version"
    }

    assert expected_tables.issubset(tables)


def test_api_documentation():

    response = client.get("/docs")

    assert response.status_code == 200


def test_invalid_endpoint():

    response = client.get(
        "/invalid-endpoint"
    )

    assert response.status_code == 404
