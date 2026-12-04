from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db
from app.core.security import (
    SESSION_COOKIE,
    hash_token,
    verify_password
)
from app.customer.models import Customer
from app.shared.models import AuthSession, User, UserRole

PREFIX = "/api/v1/auth"

HEADERS = {
    "X-Ivory-Request": "1"
}

@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False
    )

    try:
        yield session

    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()

@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(
            get_db,
            None
        )

@pytest.fixture
def registration():
    unique_id = uuid4()

    phone_suffix = str(
        unique_id.int % 1000000000
    ).zfill(9)

    return {
        "full_name": "Test Customer",
        "email": f"customer-{unique_id.hex}@example.com",
        "phone": "+919" + phone_suffix,
        "password": "IvoryTestPassword123!"
    }

def register_customer(client, registration):
    return client.post(
        f"{PREFIX}/register",
        json=registration,
        headers=HEADERS
    )

def login_customer(client, registration):
    return client.post(
        f"{PREFIX}/login",
        json={
            "email": registration["email"],
            "password": registration["password"]
        },
        headers=HEADERS
    )

def test_register_customer(client, registration):
    response = register_customer(
        client,
        registration
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == registration["email"]
    assert data["role"] == "customer"
    assert data["is_email_verified"] is False
    assert "password" not in data
    assert "password_hash" not in data

def test_password_is_hashed(client, db, registration):
    response = register_customer(
        client,
        registration
    )

    assert response.status_code == 201

    user = db.scalar(
        select(User).where(
            User.email == registration["email"]
        )
    )

    assert user.password_hash != registration["password"]

    assert verify_password(
        registration["password"],
        user.password_hash
    )

def test_customer_profile_created(
    client,
    db,
    registration
):
    response = register_customer(
        client,
        registration
    )

    assert response.status_code == 201

    user = db.scalar(
        select(User).where(
            User.email == registration["email"]
        )
    )

    customer = db.scalar(
        select(Customer).where(
            Customer.user_id == user.id
        )
    )

    assert customer is not None
    assert customer.phone == registration["phone"]
    assert customer.organization_id == user.organization_id

def test_duplicate_email(client, registration):
    first = register_customer(
        client,
        registration
    )

    assert first.status_code == 201

    second = register_customer(
        client,
        registration
    )

    assert second.status_code == 409

def test_duplicate_phone(client, registration):
    first = register_customer(
        client,
        registration
    )

    assert first.status_code == 201

    second_data = registration.copy()

    second_data["email"] = (
        f"other-{uuid4().hex}@example.com"
    )

    second = register_customer(
        client,
        second_data
    )

    assert second.status_code == 409

def test_invalid_registration(client, registration):
    registration["email"] = "invalid-email"
    registration["password"] = "short"

    response = register_customer(
        client,
        registration
    )

    assert response.status_code == 422

def test_cannot_register_as_admin(client, registration):
    registration["role"] = "admin"

    response = register_customer(
        client,
        registration
    )

    assert response.status_code == 422

def test_login_success(client, db, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    response = login_customer(
        client,
        registration
    )

    assert response.status_code == 200
    assert response.json()["role"] == "customer"
    assert SESSION_COOKIE in client.cookies

    token = client.cookies.get(SESSION_COOKIE)

    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(token)
        )
    )

    assert session is not None
    assert session.token_hash != token
    assert "httponly" in response.headers["set-cookie"].lower()

def test_wrong_password(client, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    response = client.post(
        f"{PREFIX}/login",
        json={
            "email": registration["email"],
            "password": "WrongPassword"
        },
        headers=HEADERS
    )

    assert response.status_code == 401

def test_protected_account(client, registration):
    response = client.get(
        f"{PREFIX}/me"
    )

    assert response.status_code == 401

    assert register_customer(
        client,
        registration
    ).status_code == 201

    assert login_customer(
        client,
        registration
    ).status_code == 200

    response = client.get(
        f"{PREFIX}/me"
    )

    assert response.status_code == 200
    assert response.json()["email"] == registration["email"]

def test_customer_profile_access(client, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    assert login_customer(
        client,
        registration
    ).status_code == 200

    response = client.get(
        f"{PREFIX}/customer-profile"
    )

    assert response.status_code == 200
    assert response.json()["phone"] == registration["phone"]

def test_role_permission(client, db, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    user = db.scalar(
        select(User).where(
            User.email == registration["email"]
        )
    )

    user.role = UserRole.EMPLOYEE.value

    db.commit()

    assert login_customer(
        client,
        registration
    ).status_code == 200

    response = client.get(
        f"{PREFIX}/customer-profile"
    )

    assert response.status_code == 403

def test_expired_session(client, db, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    assert login_customer(
        client,
        registration
    ).status_code == 200

    token = client.cookies.get(
        SESSION_COOKIE
    )

    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(token)
        )
    )

    session.expires_at = (
        datetime.now(timezone.utc)
        - timedelta(hours=1)
    )

    db.commit()

    response = client.get(
        f"{PREFIX}/me"
    )

    assert response.status_code == 401

def test_logout(client, db, registration):
    assert register_customer(
        client,
        registration
    ).status_code == 201

    assert login_customer(
        client,
        registration
    ).status_code == 200

    token = client.cookies.get(
        SESSION_COOKIE
    )

    response = client.post(
        f"{PREFIX}/logout",
        headers=HEADERS
    )

    assert response.status_code == 200

    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(token)
        )
    )

    assert session.revoked_at is not None

    client.cookies.set(
        SESSION_COOKIE,
        token
    )

    response = client.get(
        f"{PREFIX}/me"
    )

    assert response.status_code == 401

def test_missing_security_header(client, registration):
    response = client.post(
        f"{PREFIX}/register",
        json=registration
    )

    assert response.status_code == 403