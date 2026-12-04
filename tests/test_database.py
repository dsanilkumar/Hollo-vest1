from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.core.database import engine, check_database, SessionLocal

client = TestClient(app)

def test_database_connection():
    assert check_database() is True

def test_database_query():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))

        assert result.scalar() == 1

def test_database_session():
    with SessionLocal() as session:
        result = session.execute(text("SELECT 10 + 20"))

        assert result.scalar() == 30

def test_database_health():
    response = client.get("/health/database")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"