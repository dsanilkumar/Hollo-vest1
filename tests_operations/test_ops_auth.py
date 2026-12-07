from operations_app.auth.security_service import (
    get_security_statistics,
    get_security_events,
    get_personal_sessions,
    revoke_personal_session,
    revoke_personal_sessions
)

from operations_app.auth.audit_models import SecurityAuditLog
from datetime import timedelta
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import text
from sqlalchemy.orm import Session

from operations_app.main import app

from operations_app.core.config import get_settings
from operations_app.core.database import engine
from operations_app.core.database import get_db

from operations_app.core.security import utc_now
from operations_app.core.security import hash_session_token

from operations_app.auth.schemas import UserCreate

from operations_app.auth.services import create_user
from operations_app.auth.services import login_user
from operations_app.auth.services import logout_user
from operations_app.auth.services import get_authenticated_user
from operations_app.auth.services import get_session_by_token
from operations_app.auth.services import revoke_all_user_sessions

from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import AccountConflictError
from operations_app.auth.services import AccountValidationError

from operations_app.operations.schemas import OrganizationCreate
from operations_app.operations.schemas import BranchCreate

from operations_app.operations.services import create_organization
from operations_app.operations.services import create_branch


TEST_PASSWORD = "IvoryTestPassword@2026"


@pytest.fixture
def db():

    settings = get_settings()

    if (
        settings.app_env != "testing"
        or settings.db_name != "holloenterprise_test"
    ):

        pytest.fail(
            "Authentication tests require testing database"
        )

    with engine.connect() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        connection.rollback()

        if actual_database != "holloenterprise_test":

            pytest.fail(
                "Unsafe database connection detected"
            )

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


@pytest.fixture
def organization(db):

    return create_organization(
        db,
        OrganizationCreate(
            name="Test Organization",
            slug=f"test-{uuid4().hex}"
        )
    )


@pytest.fixture
def branch(db, organization):

    return create_branch(
        db,
        organization.id,
        BranchCreate(
            name="Test Branch",
            code="TEST01",
            city="Test City",
            address="Test Address"
        )
    )


@pytest.fixture
def admin(db, organization):

    return create_user(
        db,
        UserCreate(
            full_name="Test Administrator",
            email=f"admin-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="company_admin",
            organization_id=organization.id
        )
    )


@pytest.fixture
def employee(db, organization, branch):

    return create_user(
        db,
        UserCreate(
            full_name="Test Employee",
            email=f"employee-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="employee",
            organization_id=organization.id,
            branch_id=branch.id
        )
    )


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


def authorization(token):

    return {
        "Authorization": f"Bearer {token}"
    }


def test_create_admin(admin):

    assert admin.role == "company_admin"

    assert admin.is_active is True

    assert admin.password_hash != TEST_PASSWORD

    assert admin.password_hash.startswith(
        "$argon2"
    )


def test_create_employee(employee, branch):

    assert employee.role == "employee"

    assert employee.branch_id == branch.id


def test_duplicate_email(db, admin):

    with pytest.raises(AccountConflictError):

        create_user(
            db,
            UserCreate(
                full_name="Duplicate Admin",
                email=admin.email.upper(),
                password=TEST_PASSWORD,
                role="company_admin",
                organization_id=admin.organization_id
            )
        )


def test_missing_employee_branch(
    db,
    organization
):

    with pytest.raises(AccountValidationError):

        create_user(
            db,
            UserCreate(
                full_name="Test Employee",
                email=f"user-{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
                role="employee",
                organization_id=organization.id
            )
        )


def test_cross_organization_branch(
    db,
    organization
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Organization",
            slug=f"other-{uuid4().hex}"
        )
    )

    other_branch = create_branch(
        db,
        other.id,
        BranchCreate(
            name="Other Branch",
            code="OTHER01",
            city="Test City",
            address="Other Address"
        )
    )

    with pytest.raises(AccountValidationError):

        create_user(
            db,
            UserCreate(
                full_name="Invalid Employee",
                email=f"user-{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
                role="employee",
                organization_id=organization.id,
                branch_id=other_branch.id
            )
        )


def test_successful_login(db, admin):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    assert result.user.id == admin.id

    assert len(result.access_token) >= 32


def test_wrong_password(db, admin):

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            admin.email,
            "WrongPassword"
        )


def test_unknown_account(db):

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            "unknown@example.com",
            TEST_PASSWORD
        )


def test_inactive_user(db, admin):

    admin.is_active = False

    db.commit()

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            admin.email,
            TEST_PASSWORD
        )


def test_session_token_stored_as_hash(
    db,
    admin
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    session = get_session_by_token(
        db,
        result.access_token
    )

    assert session is not None

    assert session.token_hash != result.access_token

    assert session.token_hash == hash_session_token(
        result.access_token
    )


def test_session_validation(db, admin):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    user = get_authenticated_user(
        db,
        result.access_token
    )

    assert user.id == admin.id


def test_invalid_session(db):

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            "invalid-token"
        )


def test_expired_session(db, admin):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    session = get_session_by_token(
        db,
        result.access_token
    )

    session.created_at = utc_now() - timedelta(
        hours=10
    )

    session.expires_at = utc_now() - timedelta(
        hours=2
    )

    db.commit()

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )


def test_logout_revokes_session(db, admin):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    logout_user(
        db,
        result.access_token
    )

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )


def test_revoke_all_sessions(db, admin):

    first = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    second = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    count = revoke_all_user_sessions(
        db,
        admin.id
    )

    assert count == 2

    for token in [
        first.access_token,
        second.access_token
    ]:

        with pytest.raises(AuthenticationError):

            get_authenticated_user(
                db,
                token
            )


def test_inactive_organization(
    db,
    admin,
    organization
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    organization.is_active = False

    db.commit()

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )


def test_login_endpoint(client, admin):

    response = client.post(
        "/api/v1/staff-auth/login",
        json={
            "email": admin.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["token_type"] == "bearer"

    assert data["user"]["email"] == admin.email

    assert "password_hash" not in data["user"]

    assert "password" not in data["user"]


def test_me_requires_authentication(client):

    response = client.get(
        "/api/v1/staff-auth/me"
    )

    assert response.status_code == 401


def test_admin_access_allowed(
    db,
    client,
    admin
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    response = client.get(
        "/api/v1/staff-auth/admin-access",
        headers=authorization(
            result.access_token
        )
    )

    assert response.status_code == 200


def test_employee_admin_access_denied(
    db,
    client,
    employee
):

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    response = client.get(
        "/api/v1/staff-auth/admin-access",
        headers=authorization(
            result.access_token
        )
    )

    assert response.status_code == 403


def test_logout_endpoint(
    db,
    client,
    admin
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    headers = authorization(
        result.access_token
    )

    response = client.post(
        "/api/v1/staff-auth/logout",
        headers=headers
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/staff-auth/me",
        headers=headers
    )

    assert response.status_code == 401


BROWSER_ORIGIN = "http://127.0.0.1:8000"

ORIGIN_HEADERS = {
    "Origin": BROWSER_ORIGIN
}

def browser_login_request(client, admin):

    return client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": admin.email,
            "password": TEST_PASSWORD
        }
    )


def test_browser_login_page(client):

    response = client.get("/login")

    assert response.status_code == 200

    assert "Welcome back." in response.text

    assert "loginForm" in response.text


def test_browser_dashboard_requires_login(client):

    response = client.get(
        "/dashboard",
        follow_redirects=False
    )

    assert response.status_code == 303

    assert response.headers["location"] == "/login"


def test_browser_login_success(client, admin):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    assert response.json()["redirect"] == "/dashboard"

    assert "access_token" not in response.json()

    assert "hollo_staff_session" in client.cookies


def test_browser_login_wrong_password(client, admin):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": admin.email,
            "password": "WrongPassword"
        }
    )

    assert response.status_code == 401

    assert "hollo_staff_session" not in client.cookies


def test_browser_cookie_security(client, admin):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    cookie_header = response.headers[
        "set-cookie"
    ].lower()

    assert "httponly" in cookie_header

    assert "samesite=lax" in cookie_header

    assert "max-age=" in cookie_header

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_browser_dashboard_authenticated(client, admin):

    login_response = browser_login_request(
        client,
        admin
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard")

    assert response.status_code == 200

    assert admin.full_name in response.text

    assert admin.email in response.text

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_browser_logout(client, admin):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/logout",
        headers=ORIGIN_HEADERS
    )

    assert response.status_code == 200

    assert "hollo_staff_session" not in client.cookies

    response = client.get(
        "/dashboard",
        follow_redirects=False
    )

    assert response.status_code == 303

    assert response.headers["location"] == "/login"


def test_browser_login_rejects_foreign_origin(
    client,
    admin
):

    response = client.post(
        "/api/v1/browser/login",
        headers={
            "Origin": "https://untrusted.example"
        },
        json={
            "email": admin.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 403

    assert "hollo_staff_session" not in client.cookies


def test_browser_logout_requires_origin(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/logout"
    )

    assert response.status_code == 403

    response = client.get("/dashboard")

    assert response.status_code == 200


def test_browser_revoked_session_denied(
    db,
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    revoke_all_user_sessions(
        db,
        admin.id
    )

    response = client.get(
        "/dashboard",
        follow_redirects=False
    )

    assert response.status_code == 303

    assert response.headers["location"] == "/login"

from operations_app.auth.management import list_managed_users
from operations_app.auth.management import create_managed_user
from operations_app.auth.management import change_user_status
from operations_app.auth.management import change_own_password
from operations_app.auth.management import reset_managed_password
from operations_app.auth.management import list_audit_logs

from operations_app.auth.management import PermissionDeniedError
from operations_app.auth.management import UserNotFoundError

from operations_app.auth.management_schemas import ManagedUserCreate


NEW_TEST_PASSWORD = "IvoryNewTestPassword@2026"


def test_management_create_employee(
    db,
    admin,
    branch
):

    user = create_managed_user(
        db,
        admin,
        ManagedUserCreate(
            full_name="Managed Employee",
            email=f"managed-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="employee",
            branch_id=branch.id
        )
    )

    assert user.role == "employee"

    assert user.organization_id == admin.organization_id

    assert user.branch_id == branch.id

    assert user.password_hash != TEST_PASSWORD


def test_management_admin_cannot_create_superadmin(
    db,
    admin
):

    with pytest.raises(PermissionDeniedError):

        create_managed_user(
            db,
            admin,
            ManagedUserCreate(
                full_name="Invalid Super Admin",
                email=f"invalid-{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
                role="super_admin"
            )
        )


def test_management_admin_cannot_create_company_admin(
    db,
    admin
):

    with pytest.raises(PermissionDeniedError):

        create_managed_user(
            db,
            admin,
            ManagedUserCreate(
                full_name="Invalid Company Admin",
                email=f"invalid-{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
                role="company_admin"
            )
        )


def test_management_employee_cannot_create_users(
    db,
    employee,
    branch
):

    with pytest.raises(PermissionDeniedError):

        create_managed_user(
            db,
            employee,
            ManagedUserCreate(
                full_name="Unauthorized Employee",
                email=f"invalid-{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
                role="employee",
                branch_id=branch.id
            )
        )


def test_management_list_company_users(
    db,
    admin,
    employee
):

    users = list_managed_users(
        db,
        admin
    )

    ids = {
        user.id
        for user in users
    }

    assert admin.id in ids

    assert employee.id in ids


def test_management_cross_company_isolation(
    db,
    admin
):

    other_organization = create_organization(
        db,
        OrganizationCreate(
            name="Other Company",
            slug=f"other-{uuid4().hex}"
        )
    )

    other_admin = create_user(
        db,
        UserCreate(
            full_name="Other Administrator",
            email=f"other-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="company_admin",
            organization_id=other_organization.id
        )
    )

    users = list_managed_users(
        db,
        admin
    )

    assert other_admin.id not in {
        user.id
        for user in users
    }

    with pytest.raises(UserNotFoundError):

        change_user_status(
            db,
            admin,
            other_admin.id,
            False
        )


def test_management_deactivation_revokes_sessions(
    db,
    admin,
    employee
):

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    user = change_user_status(
        db,
        admin,
        employee.id,
        False
    )

    assert user.is_active is False

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )


def test_management_reactivate_user(
    db,
    admin,
    employee
):

    change_user_status(
        db,
        admin,
        employee.id,
        False
    )

    user = change_user_status(
        db,
        admin,
        employee.id,
        True
    )

    assert user.is_active is True

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    assert result.user.id == employee.id


def test_management_admin_cannot_deactivate_self(
    db,
    admin
):

    with pytest.raises(PermissionDeniedError):

        change_user_status(
            db,
            admin,
            admin.id,
            False
        )


def test_management_password_reset(
    db,
    admin,
    employee
):

    reset_managed_password(
        db,
        admin,
        employee.id,
        NEW_TEST_PASSWORD
    )

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            employee.email,
            TEST_PASSWORD
        )

    result = login_user(
        db,
        employee.email,
        NEW_TEST_PASSWORD
    )

    assert result.user.id == employee.id


def test_management_password_reset_revokes_sessions(
    db,
    admin,
    employee
):

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    reset_managed_password(
        db,
        admin,
        employee.id,
        NEW_TEST_PASSWORD
    )

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )


def test_management_change_own_password(
    db,
    employee
):

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    change_own_password(
        db,
        employee,
        TEST_PASSWORD,
        NEW_TEST_PASSWORD
    )

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            result.access_token
        )

    new_result = login_user(
        db,
        employee.email,
        NEW_TEST_PASSWORD
    )

    assert new_result.user.id == employee.id


def test_management_wrong_current_password(
    db,
    employee
):

    with pytest.raises(AuthenticationError):

        change_own_password(
            db,
            employee,
            "IncorrectPassword",
            NEW_TEST_PASSWORD
        )


def test_management_audit_log_created(
    db,
    admin,
    employee
):

    change_user_status(
        db,
        admin,
        employee.id,
        False
    )

    logs = list_audit_logs(
        db,
        admin
    )

    matching = [
        item
        for item in logs
        if item.action == "user_deactivated"
    ]

    assert len(matching) == 1

    assert matching[0].actor_user_id == admin.id

    assert matching[0].target_user_id == employee.id

    assert matching[0].outcome == "success"

    assert TEST_PASSWORD not in str(
        matching[0].details
    )


def test_management_endpoint_requires_login(
    client
):

    response = client.get(
        "/api/v1/management/users"
    )

    assert response.status_code == 401


def test_management_endpoint_denies_employee(
    db,
    client,
    employee
):

    result = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    response = client.get(
        "/api/v1/management/users",
        headers=authorization(
            result.access_token
        )
    )

    assert response.status_code == 403


def test_management_endpoint_allows_admin(
    db,
    client,
    admin,
    employee
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    response = client.get(
        "/api/v1/management/users",
        headers=authorization(
            result.access_token
        )
    )

    assert response.status_code == 200

    users = response.json()

    assert any(
        item["id"] == str(employee.id)
        for item in users
    )

    assert all(
        "password_hash" not in item
        for item in users
    )


def test_management_create_user_endpoint(
    db,
    client,
    admin,
    branch
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    response = client.post(
        "/api/v1/management/users",
        headers=authorization(
            result.access_token
        ),
        json={
            "full_name": "API Employee",
            "email": f"api-{uuid4().hex}@example.com",
            "password": TEST_PASSWORD,
            "role": "employee",
            "branch_id": str(branch.id)
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["role"] == "employee"

    assert data["organization_id"] == str(
        admin.organization_id
    )

    assert "password_hash" not in data
from sqlalchemy import select

from operations_app.auth.rate_limit_models import LoginRateLimit

from operations_app.auth.login_protection import protected_login
from operations_app.auth.login_protection import LoginRateLimitError
from operations_app.auth.login_protection import build_rate_key
from operations_app.auth.login_protection import ACCOUNT_FAILURE_LIMIT
from operations_app.auth.login_protection import IP_FAILURE_LIMIT

from operations_app.auth.models import UserSession

from operations_scripts.cleanup_sessions import cleanup_old_records


SECURITY_TEST_IP = "192.0.2.10"


def fail_login(
    db,
    email,
    ip_address=SECURITY_TEST_IP
):

    with pytest.raises(AuthenticationError):

        protected_login(
            db,
            email,
            "IncorrectPassword",
            ip_address
        )


def test_protection_valid_login(db, admin):

    result = protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    assert result.user.id == admin.id

    assert result.access_token


def test_protection_records_failed_attempt(
    db,
    admin
):

    fail_login(
        db,
        admin.email
    )

    key = build_rate_key(
        "account",
        admin.email
    )

    record = db.get(
        LoginRateLimit,
        key
    )

    assert record is not None

    assert record.failed_attempts == 1


def test_protection_account_restricted(
    db,
    admin
):

    for _ in range(
        ACCOUNT_FAILURE_LIMIT - 1
    ):

        fail_login(
            db,
            admin.email
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            SECURITY_TEST_IP
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            TEST_PASSWORD,
            SECURITY_TEST_IP
        )


def test_protection_restriction_across_ips(
    db,
    admin
):

    for index in range(
        ACCOUNT_FAILURE_LIMIT - 1
    ):

        fail_login(
            db,
            admin.email,
            f"192.0.2.{index + 20}"
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            "192.0.2.50"
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            TEST_PASSWORD,
            "192.0.2.51"
        )


def test_protection_expired_restriction(
    db,
    admin
):

    for _ in range(
        ACCOUNT_FAILURE_LIMIT - 1
    ):

        fail_login(
            db,
            admin.email
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            SECURITY_TEST_IP
        )

    record = db.get(
        LoginRateLimit,
        build_rate_key(
            "account",
            admin.email
        )
    )

    record.blocked_until = (
        utc_now() - timedelta(seconds=1)
    )

    db.commit()

    result = protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    assert result.user.id == admin.id


def test_protection_success_resets_account_counter(
    db,
    admin
):

    fail_login(
        db,
        admin.email
    )

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    record = db.get(
        LoginRateLimit,
        build_rate_key(
            "account",
            admin.email
        )
    )

    assert record.failed_attempts == 0

    assert record.blocked_until is None


def test_protection_success_does_not_reset_ip(
    db,
    admin
):

    fail_login(
        db,
        admin.email
    )

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    record = db.get(
        LoginRateLimit,
        build_rate_key(
            "ip",
            SECURITY_TEST_IP
        )
    )

    assert record.failed_attempts == 1


def test_protection_ip_restriction(
    db,
    admin
):

    now = utc_now()

    record = LoginRateLimit(
        key=build_rate_key(
            "ip",
            SECURITY_TEST_IP
        ),
        failed_attempts=IP_FAILURE_LIMIT - 1,
        window_started_at=now,
        blocked_until=None,
        updated_at=now
    )

    db.add(record)

    db.commit()

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            SECURITY_TEST_IP
        )

    with pytest.raises(LoginRateLimitError):

        protected_login(
            db,
            admin.email,
            TEST_PASSWORD,
            SECURITY_TEST_IP
        )


def test_protection_unknown_account(db):

    email = (
        f"unknown-{uuid4().hex}@example.com"
    )

    fail_login(
        db,
        email
    )

    record = db.get(
        LoginRateLimit,
        build_rate_key(
            "account",
            email
        )
    )

    assert record is not None

    assert record.failed_attempts == 1


def test_protection_success_audit(
    db,
    admin
):

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    logs = list_audit_logs(
        db,
        admin
    )

    assert any(
        log.action == "login_success"
        and log.target_user_id == admin.id
        for log in logs
    )


def test_protection_failure_audit(
    db,
    admin
):

    fail_login(
        db,
        admin.email
    )

    logs = list_audit_logs(
        db,
        admin
    )

    matching = [
        log
        for log in logs
        if log.action == "login_failed"
    ]

    assert len(matching) == 1

    assert matching[0].outcome == "failed"

    assert "IncorrectPassword" not in str(
        matching[0].details
    )


def test_protection_api_returns_429(
    client,
    admin
):

    for index in range(
        ACCOUNT_FAILURE_LIMIT
    ):

        response = client.post(
            "/api/v1/staff-auth/login",
            json={
                "email": admin.email,
                "password": "IncorrectPassword"
            }
        )

        if index < ACCOUNT_FAILURE_LIMIT - 1:

            assert response.status_code == 401

        else:

            assert response.status_code == 429

    assert int(
        response.headers["Retry-After"]
    ) > 0


def test_protection_browser_and_api_share_limit(
    client,
    admin
):

    for _ in range(
        ACCOUNT_FAILURE_LIMIT - 1
    ):

        response = client.post(
            "/api/v1/staff-auth/login",
            json={
                "email": admin.email,
                "password": "IncorrectPassword"
            }
        )

        assert response.status_code == 401

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": admin.email,
            "password": "IncorrectPassword"
        }
    )

    assert response.status_code == 429

    response = client.post(
        "/api/v1/staff-auth/login",
        json={
            "email": admin.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 429


def test_protection_validation_hides_password(
    client,
    admin
):

    invalid_password = (
        "SensitiveTestValue" * 20
    )

    response = client.post(
        "/api/v1/staff-auth/login",
        json={
            "email": admin.email,
            "password": invalid_password
        }
    )

    assert response.status_code == 422

    assert invalid_password not in response.text

    assert "SensitiveTestValue" not in response.text


def test_cleanup_dry_run(
    db,
    admin
):

    now = utc_now()

    old_session = UserSession(
        user_id=admin.id,
        token_hash=uuid4().hex * 2,
        created_at=now - timedelta(days=40),
        expires_at=now - timedelta(days=39)
    )

    db.add(old_session)

    db.commit()

    old_id = old_session.id

    result = cleanup_old_records(
        db,
        apply_changes=False
    )

    assert result["sessions"] >= 1

    assert db.get(
        UserSession,
        old_id
    ) is not None


def test_cleanup_old_sessions(
    db,
    admin
):

    now = utc_now()

    old_session = UserSession(
        user_id=admin.id,
        token_hash=uuid4().hex * 2,
        created_at=now - timedelta(days=40),
        expires_at=now - timedelta(days=39)
    )

    db.add(old_session)

    db.commit()

    old_id = old_session.id

    active = protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        SECURITY_TEST_IP
    )

    result = cleanup_old_records(
        db,
        apply_changes=True
    )

    assert result["sessions"] >= 1

    assert db.scalar(
        select(UserSession.id)
        .where(UserSession.id == old_id)
    ) is None

    current_user = get_authenticated_user(
        db,
        active.access_token
    )

    assert current_user.id == admin.id


def test_cleanup_old_rate_limits(db):

    now = utc_now()

    key = build_rate_key(
        "account",
        f"old-{uuid4().hex}@example.com"
    )

    record = LoginRateLimit(
        key=key,
        failed_attempts=1,
        window_started_at=now - timedelta(days=10),
        blocked_until=None,
        updated_at=now - timedelta(days=10)
    )

    db.add(record)

    db.commit()

    result = cleanup_old_records(
        db,
        apply_changes=True
    )

    assert result["rate_limits"] >= 1

    assert db.scalar(
        select(LoginRateLimit.key)
        .where(LoginRateLimit.key == key)
    ) is None


def test_cleanup_preserves_active_restriction(db):

    now = utc_now()

    key = build_rate_key(
        "account",
        f"restricted-{uuid4().hex}@example.com"
    )

    record = LoginRateLimit(
        key=key,
        failed_attempts=5,
        window_started_at=now - timedelta(days=10),
        blocked_until=now + timedelta(minutes=10),
        updated_at=now - timedelta(days=10)
    )

    db.add(record)

    db.commit()

    cleanup_old_records(
        db,
        apply_changes=True
    )

    assert db.scalar(
        select(LoginRateLimit.key)
        .where(LoginRateLimit.key == key)
    ) == key
from operations_app.operations.dashboard import get_dashboard_data

from operations_app.operations.schemas import DepartmentCreate

from operations_app.operations.services import create_department


def test_dashboard_company_information(
    db,
    admin,
    organization
):

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["company_name"] == organization.name

    assert data["is_admin"] is True

    assert data["stats"] is not None


def test_dashboard_branch_count(
    db,
    admin,
    branch
):

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["active_branches"] == 1

    assert len(data["branches"]) == 1

    assert data["branches"][0]["id"] == str(
        branch.id
    )


def test_dashboard_department_count(
    db,
    admin,
    organization
):

    create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Real Estate",
            code="RE",
            service_type="real_estate"
        )
    )

    create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Construction",
            code="CON",
            service_type="construction"
        )
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["active_departments"] == 2

    assert len(data["departments"]) == 2


def test_dashboard_staff_counts(
    db,
    admin,
    employee
):

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["total_staff"] == 1

    assert data["stats"]["active_staff"] == 1

    assert data["stats"]["inactive_staff"] == 0

    change_user_status(
        db,
        admin,
        employee.id,
        False
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["total_staff"] == 1

    assert data["stats"]["active_staff"] == 0

    assert data["stats"]["inactive_staff"] == 1


def test_dashboard_active_session_count(
    db,
    admin
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["active_sessions"] == 1

    logout_user(
        db,
        result.access_token
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["active_sessions"] == 0


def test_dashboard_organization_isolation(
    db,
    admin,
    branch
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Private Other Company",
            slug=f"other-{uuid4().hex}"
        )
    )

    create_branch(
        db,
        other.id,
        BranchCreate(
            name="Private Other Branch",
            code="OTHER01",
            city="Other City",
            address="Other Address"
        )
    )

    create_department(
        db,
        other.id,
        DepartmentCreate(
            name="Private Other Department",
            code="OTHER",
            service_type="other"
        )
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert data["stats"]["active_branches"] == 1

    assert data["stats"]["active_departments"] == 0

    assert "Private Other Branch" not in str(
        data["branches"]
    )

    assert "Private Other Department" not in str(
        data["departments"]
    )


def test_dashboard_employee_restricted(
    db,
    employee,
    branch
):

    data = get_dashboard_data(
        db,
        employee
    )

    assert data["is_admin"] is False

    assert data["stats"] is None

    assert data["branches"] == []

    assert data["departments"] == []

    assert data["recent_activity"] == []

    assert data["branch_name"] == branch.name


def test_dashboard_api_requires_login(
    client
):

    response = client.get(
        "/api/v1/browser/dashboard"
    )

    assert response.status_code == 401


def test_dashboard_api_admin_data(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/browser/dashboard"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["is_admin"] is True

    assert data["stats"] is not None

    assert data["stats"]["active_sessions"] >= 1

    assert response.headers[
        "cache-control"
    ] == "no-store"

    assert "password_hash" not in response.text

    assert "access_token" not in response.text


def test_dashboard_api_employee_data(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/browser/dashboard"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["is_admin"] is False

    assert data["stats"] is None

    assert data["recent_activity"] == []


def test_dashboard_recent_activity(
    db,
    admin
):

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        "192.0.2.100"
    )

    data = get_dashboard_data(
        db,
        admin
    )

    assert any(
        item["action"] == "Login Success"
        for item in data["recent_activity"]
    )


def test_dashboard_html_role_isolation(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard"
    )

    assert response.status_code == 200

    assert "Your operations workspace" in response.text

    assert "Recent security activity" not in response.text

    assert "Workspace at a glance" not in response.text

    assert employee.email in response.text

from operations_app.operations.company_service import (
    get_company_information,
    update_company,
    add_company_branch,
    update_company_branch,
    add_company_department,
    update_company_department,
    CompanyNotFoundError,
    CompanyConflictError
)

from operations_app.operations.company_schemas import (
    CompanyUpdate,
    BranchUpdate,
    DepartmentUpdate
)


def company_test_url(organization):

    return (
        "/api/v1/browser/company/"
        + str(organization.id)
    )


def test_company_information(
    db,
    admin,
    organization,
    branch
):

    data = get_company_information(
        db,
        admin,
        organization.id
    )

    assert data["company"]["name"] == organization.name

    assert data["stats"]["total_branches"] == 1

    assert data["stats"]["active_branches"] == 1


def test_company_update_name(
    db,
    admin,
    organization
):

    original_slug = organization.slug

    result = update_company(
        db,
        admin,
        organization.id,
        CompanyUpdate(
            name="Updated Test Company"
        )
    )

    assert result["name"] == "Updated Test Company"

    assert result["slug"] == original_slug

    logs = list_audit_logs(
        db,
        admin
    )

    assert any(
        log.action == "company_updated"
        for log in logs
    )


def test_company_create_branch(
    db,
    admin,
    organization
):

    result = add_company_branch(
        db,
        admin,
        organization.id,
        BranchCreate(
            name="New Test Branch",
            code="NEW01",
            city="Test City",
            address="Test Branch Address"
        )
    )

    assert result["code"] == "NEW01"

    assert result["is_active"] is True

    logs = list_audit_logs(
        db,
        admin
    )

    assert any(
        log.action == "branch_created"
        for log in logs
    )


def test_company_duplicate_branch_code(
    db,
    admin,
    organization,
    branch
):

    with pytest.raises(CompanyConflictError):

        add_company_branch(
            db,
            admin,
            organization.id,
            BranchCreate(
                name="Duplicate Test Branch",
                code=branch.code,
                city="Test City",
                address="Test Branch Address"
            )
        )


def test_company_deactivate_empty_branch(
    db,
    admin,
    organization,
    branch
):

    result = update_company_branch(
        db,
        admin,
        organization.id,
        branch.id,
        BranchUpdate(
            name=branch.name,
            code=branch.code,
            city=branch.city,
            address=branch.address,
            is_active=False
        )
    )

    assert result["is_active"] is False

    data = get_company_information(
        db,
        admin,
        organization.id
    )

    assert data["stats"]["active_branches"] == 0

    assert data["stats"]["inactive_branches"] == 1


def test_company_branch_with_active_staff(
    db,
    admin,
    organization,
    branch,
    employee
):

    with pytest.raises(CompanyConflictError):

        update_company_branch(
            db,
            admin,
            organization.id,
            branch.id,
            BranchUpdate(
                name=branch.name,
                code=branch.code,
                city=branch.city,
                address=branch.address,
                is_active=False
            )
        )

    assert branch.is_active is True


def test_company_create_department(
    db,
    admin,
    organization
):

    result = add_company_department(
        db,
        admin,
        organization.id,
        DepartmentCreate(
            name="Renovation Services",
            code="REN",
            service_type="renovation"
        )
    )

    assert result["code"] == "REN"

    assert result["service_type"] == "renovation"

    assert result["is_active"] is True


def test_company_update_department(
    db,
    admin,
    organization
):

    department = create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Test Interiors",
            code="INT",
            service_type="interiors"
        )
    )

    result = update_company_department(
        db,
        admin,
        organization.id,
        department.id,
        DepartmentUpdate(
            name="Updated Interiors",
            code="INT",
            service_type="interiors",
            is_active=False
        )
    )

    assert result["name"] == "Updated Interiors"

    assert result["is_active"] is False


def test_company_cross_organization_denied(
    db,
    admin
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Private Company",
            slug=f"other-{uuid4().hex}"
        )
    )

    with pytest.raises(CompanyNotFoundError):

        get_company_information(
            db,
            admin,
            other.id
        )

    with pytest.raises(CompanyNotFoundError):

        update_company(
            db,
            admin,
            other.id,
            CompanyUpdate(
                name="Unauthorized Change"
            )
        )


def test_company_employee_service_denied(
    db,
    employee,
    organization
):

    with pytest.raises(PermissionDeniedError):

        get_company_information(
            db,
            employee,
            organization.id
        )


def test_company_api_requires_login(
    client,
    organization
):

    response = client.get(
        company_test_url(organization)
    )

    assert response.status_code == 401


def test_company_api_denies_employee(
    client,
    employee,
    organization
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    response = client.get(
        company_test_url(organization)
    )

    assert response.status_code == 403

    response = client.get(
        "/dashboard/company"
    )

    assert response.status_code == 403


def test_company_api_creates_branch(
    client,
    admin,
    organization
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        company_test_url(organization)
        + "/branches",
        headers=ORIGIN_HEADERS,
        json={
            "name": "API Test Branch",
            "code": "API01",
            "city": "Test City",
            "address": "API Test Address"
        }
    )

    assert response.status_code == 201

    assert response.json()["code"] == "API01"


def test_company_api_rejects_foreign_origin(
    client,
    admin,
    organization
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.patch(
        company_test_url(organization),
        headers={
            "Origin": "https://untrusted.example"
        },
        json={
            "name": "Unauthorized Update"
        }
    )

    assert response.status_code == 403


def test_company_page_authenticated(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard/company"
    )

    assert response.status_code == 200

    assert "Company management" in response.text

    assert "Branch directory" in response.text

    assert "Department directory" in response.text

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_company_branch_cross_scope_denied(
    db,
    admin,
    organization
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Company",
            slug=f"other-{uuid4().hex}"
        )
    )

    other_branch = create_branch(
        db,
        other.id,
        BranchCreate(
            name="Private Branch",
            code="OTHER01",
            city="Test City",
            address="Private Address"
        )
    )

    with pytest.raises(CompanyNotFoundError):

        update_company_branch(
            db,
            admin,
            organization.id,
            other_branch.id,
            BranchUpdate(
                name="Unauthorized Branch",
                code="OTHER01",
                city="Test City",
                address="Private Address",
                is_active=True
            )
        )

from operations_app.auth.user_browser_router import get_user_directory


def test_user_directory_statistics(
    db,
    admin,
    employee
):

    result = get_user_directory(
        db,
        admin
    )

    assert result["stats"]["total_users"] == 2

    assert result["stats"]["active_users"] == 2

    assert result["stats"]["inactive_users"] == 0


def test_user_directory_permissions(
    db,
    admin,
    employee
):

    result = get_user_directory(
        db,
        admin
    )

    records = {
        item["id"]: item
        for item in result["users"]
    }

    assert records[
        str(admin.id)
    ]["can_manage"] is False

    assert records[
        str(employee.id)
    ]["can_manage"] is True

    assert records[
        str(admin.id)
    ]["is_current_user"] is True


def test_user_directory_company_isolation(
    db,
    admin
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Private Company",
            slug=f"private-{uuid4().hex}"
        )
    )

    other_admin = create_user(
        db,
        UserCreate(
            full_name="Private Administrator",
            email=f"private-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="company_admin",
            organization_id=other.id
        )
    )

    data = get_user_directory(
        db,
        admin
    )

    assert str(other_admin.id) not in {
        item["id"]
        for item in data["users"]
    }

    assert str(other.id) not in {
        item["id"]
        for item in data["organizations"]
    }


def test_user_browser_requires_authentication(
    client
):

    response = client.get(
        "/api/v1/browser/users"
    )

    assert response.status_code == 401

    response = client.get(
        "/dashboard/users",
        follow_redirects=False
    )

    assert response.status_code == 303

    assert response.headers["location"] == "/login"


def test_user_browser_denies_employee(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/browser/users"
    )

    assert response.status_code == 403

    response = client.get(
        "/dashboard/users"
    )

    assert response.status_code == 403


def test_user_browser_admin_directory(
    client,
    admin,
    employee
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/browser/users"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["stats"]["total_users"] == 2

    assert any(
        item["id"] == str(employee.id)
        for item in data["users"]
    )

    assert "password_hash" not in response.text

    assert "access_token" not in response.text

    assert TEST_PASSWORD not in response.text

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_user_browser_create_account(
    client,
    admin,
    branch
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/users",
        headers=ORIGIN_HEADERS,
        json={
            "full_name": "Browser Employee",
            "email": f"browser-{uuid4().hex}@example.com",
            "password": TEST_PASSWORD,
            "role": "employee",
            "branch_id": str(branch.id)
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["role"] == "employee"

    assert data["organization_id"] == str(
        admin.organization_id
    )

    assert data["branch_id"] == str(
        branch.id
    )

    assert "password_hash" not in data


def test_user_browser_rejects_admin_escalation(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/users",
        headers=ORIGIN_HEADERS,
        json={
            "full_name": "Unauthorized Administrator",
            "email": f"invalid-{uuid4().hex}@example.com",
            "password": TEST_PASSWORD,
            "role": "super_admin"
        }
    )

    assert response.status_code == 403


def test_user_browser_deactivate_and_activate(
    db,
    client,
    admin,
    employee
):

    employee_session = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    url = (
        "/api/v1/browser/users/"
        + str(employee.id)
        + "/status"
    )

    response = client.patch(
        url,
        headers=ORIGIN_HEADERS,
        json={
            "is_active": False
        }
    )

    assert response.status_code == 200

    assert response.json()["is_active"] is False

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            employee_session.access_token
        )

    response = client.patch(
        url,
        headers=ORIGIN_HEADERS,
        json={
            "is_active": True
        }
    )

    assert response.status_code == 200

    assert response.json()["is_active"] is True

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            employee_session.access_token
        )


def test_user_browser_password_reset(
    db,
    client,
    admin,
    employee
):

    previous_session = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/users/"
        + str(employee.id)
        + "/reset-password",
        headers=ORIGIN_HEADERS,
        json={
            "new_password": NEW_TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    assert NEW_TEST_PASSWORD not in response.text

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            previous_session.access_token
        )

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            employee.email,
            TEST_PASSWORD
        )

    result = login_user(
        db,
        employee.email,
        NEW_TEST_PASSWORD
    )

    assert result.user.id == employee.id


def test_user_browser_origin_protection(
    client,
    admin,
    employee
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.patch(
        "/api/v1/browser/users/"
        + str(employee.id)
        + "/status",
        headers={
            "Origin": "https://untrusted.example"
        },
        json={
            "is_active": False
        }
    )

    assert response.status_code == 403

    response = client.post(
        "/api/v1/browser/users/"
        + str(employee.id)
        + "/reset-password",
        json={
            "new_password": NEW_TEST_PASSWORD
        }
    )

    assert response.status_code == 403


def test_user_browser_page_authenticated(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard/users"
    )

    assert response.status_code == 200

    assert "User management" in response.text

    assert "Registered users" in response.text

    assert "addUserForm" in response.text

    assert "resetPasswordForm" in response.text

    assert response.headers[
        "cache-control"
    ] == "no-store"


from operations_app.auth.audit_models import SecurityAuditLog


def security_employee_login(
    client,
    employee
):

    return client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )


def test_security_statistics(
    db,
    admin
):

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        "192.0.2.110"
    )

    with pytest.raises(AuthenticationError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            "192.0.2.110"
        )

    data = get_security_statistics(
        db,
        admin
    )

    assert data["successful_logins"] == 1

    assert data["failed_logins"] == 1

    assert data["total_events"] == 2

    assert data["active_sessions"] == 1


def test_security_event_filters(
    db,
    admin
):

    protected_login(
        db,
        admin.email,
        TEST_PASSWORD,
        "192.0.2.111"
    )

    with pytest.raises(AuthenticationError):

        protected_login(
            db,
            admin.email,
            "IncorrectPassword",
            "192.0.2.111"
        )

    result = get_security_events(
        db,
        admin,
        action="login_failed",
        outcome="failed"
    )

    assert result["total"] == 1

    assert len(result["events"]) == 1

    assert result["events"][0]["action"] == "login_failed"

    assert result["events"][0]["outcome"] == "failed"

    assert "IncorrectPassword" not in str(result)


def test_security_event_pagination(
    db,
    admin
):

    for index in range(3):

        record = SecurityAuditLog(
            organization_id=admin.organization_id,
            actor_user_id=admin.id,
            target_user_id=admin.id,
            action="pagination_test",
            outcome="success",
            details={},
            created_at=(
                utc_now()
                - timedelta(minutes=index)
            )
        )

        db.add(record)

    db.commit()

    first = get_security_events(
        db,
        admin,
        action="pagination_test",
        limit=2,
        offset=0
    )

    second = get_security_events(
        db,
        admin,
        action="pagination_test",
        limit=2,
        offset=2
    )

    assert first["total"] == 3

    assert len(first["events"]) == 2

    assert len(second["events"]) == 1

    first_ids = {
        event["id"]
        for event in first["events"]
    }

    second_ids = {
        event["id"]
        for event in second["events"]
    }

    assert first_ids.isdisjoint(second_ids)


def test_security_company_isolation(
    db,
    admin
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Private Security Company",
            slug=f"security-{uuid4().hex}"
        )
    )

    other_admin = create_user(
        db,
        UserCreate(
            full_name="Private Security Administrator",
            email=f"security-{uuid4().hex}@example.com",
            password=TEST_PASSWORD,
            role="company_admin",
            organization_id=other.id
        )
    )

    protected_login(
        db,
        other_admin.email,
        TEST_PASSWORD,
        "192.0.2.112"
    )

    data = get_security_events(
        db,
        admin
    )

    assert data["total"] == 0

    assert data["events"] == []


def test_security_service_denies_employee(
    db,
    employee
):

    with pytest.raises(PermissionDeniedError):

        get_security_statistics(
            db,
            employee
        )

    with pytest.raises(PermissionDeniedError):

        get_security_events(
            db,
            employee
        )


def test_security_api_requires_login(
    client
):

    response = client.get(
        "/api/v1/browser/security/statistics"
    )

    assert response.status_code == 401

    response = client.get(
        "/api/v1/browser/security/events"
    )

    assert response.status_code == 401


def test_security_api_denies_employee(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard/security"
    )

    assert response.status_code == 403

    response = client.get(
        "/api/v1/browser/security/events"
    )

    assert response.status_code == 403


def test_security_admin_page(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard/security"
    )

    assert response.status_code == 200

    assert "Security activity" in response.text

    assert "Security event timeline" in response.text

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_security_personal_sessions(
    db,
    employee
):

    first = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    second = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    sessions = get_personal_sessions(
        db,
        employee,
        first.access_token
    )

    assert len(sessions) == 2

    assert sum(
        session["is_current"]
        for session in sessions
    ) == 1

    assert all(
        "token_hash" not in session
        for session in sessions
    )

    assert first.access_token not in str(sessions)

    assert second.access_token not in str(sessions)


def test_security_revoke_personal_session(
    db,
    employee
):

    first = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    second = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    second_session = get_session_by_token(
        db,
        second.access_token
    )

    result = revoke_personal_session(
        db,
        employee,
        second_session.id,
        first.access_token
    )

    assert result["current_session_revoked"] is False

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            second.access_token
        )

    current_user = get_authenticated_user(
        db,
        first.access_token
    )

    assert current_user.id == employee.id


def test_security_cannot_revoke_other_user_session(
    db,
    admin,
    employee
):

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    session = get_session_by_token(
        db,
        result.access_token
    )

    with pytest.raises(UserNotFoundError):

        revoke_personal_session(
            db,
            employee,
            session.id,
            None
        )

    valid_user = get_authenticated_user(
        db,
        result.access_token
    )

    assert valid_user.id == admin.id


def test_security_revoke_all_personal_sessions(
    db,
    admin,
    employee
):

    first = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    second = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    admin_session = login_user(
        db,
        admin.email,
        TEST_PASSWORD
    )

    result = revoke_personal_sessions(
        db,
        employee
    )

    assert result["revoked_sessions"] == 2

    for token in [
        first.access_token,
        second.access_token
    ]:

        with pytest.raises(AuthenticationError):

            get_authenticated_user(
                db,
                token
            )

    valid_admin = get_authenticated_user(
        db,
        admin_session.access_token
    )

    assert valid_admin.id == admin.id


def test_security_account_page_employee(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.get(
        "/dashboard/account"
    )

    assert response.status_code == 200

    assert "Account settings" in response.text

    assert "Change password" in response.text

    assert "Active login sessions" in response.text

    response = client.get(
        "/api/v1/browser/account"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["profile"]["id"] == str(
        employee.id
    )

    assert len(data["sessions"]) == 1

    assert data["sessions"][0]["is_current"] is True

    assert "password_hash" not in response.text

    assert "token_hash" not in response.text


def test_security_browser_change_password(
    db,
    client,
    employee
):

    other_session = login_user(
        db,
        employee.email,
        TEST_PASSWORD
    )

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/account/change-password",
        headers=ORIGIN_HEADERS,
        json={
            "current_password": TEST_PASSWORD,
            "new_password": NEW_TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    assert response.json()["redirect"] == "/login"

    assert client.cookies.get(
        "hollo_staff_session"
    ) is None

    with pytest.raises(AuthenticationError):

        get_authenticated_user(
            db,
            other_session.access_token
        )

    with pytest.raises(AuthenticationError):

        login_user(
            db,
            employee.email,
            TEST_PASSWORD
        )

    result = login_user(
        db,
        employee.email,
        NEW_TEST_PASSWORD
    )

    assert result.user.id == employee.id


def test_security_wrong_current_password(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/account/change-password",
        headers=ORIGIN_HEADERS,
        json={
            "current_password": "WrongPassword",
            "new_password": NEW_TEST_PASSWORD
        }
    )

    assert response.status_code == 401

    assert "WrongPassword" not in response.text

    response = client.get(
        "/api/v1/browser/account"
    )

    assert response.status_code == 200


def test_security_account_origin_protection(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/account/change-password",
        headers={
            "Origin": "https://untrusted.example"
        },
        json={
            "current_password": TEST_PASSWORD,
            "new_password": NEW_TEST_PASSWORD
        }
    )

    assert response.status_code == 403

    response = client.post(
        "/api/v1/browser/account/sessions/revoke-all"
    )

    assert response.status_code == 403


def test_security_browser_revoke_all(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/account/sessions/revoke-all",
        headers=ORIGIN_HEADERS
    )

    assert response.status_code == 200

    assert response.json()["redirect"] == "/login"

    assert client.cookies.get(
        "hollo_staff_session"
    ) is None

    response = client.get(
        "/api/v1/browser/account"
    )

    assert response.status_code == 401


def test_security_browser_revoke_current_session(
    client,
    employee
):

    response = security_employee_login(
        client,
        employee
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/browser/account"
    )

    assert response.status_code == 200

    sessions = response.json()["sessions"]

    current = next(
        session
        for session in sessions
        if session["is_current"]
    )

    response = client.delete(
        "/api/v1/browser/account/sessions/"
        + current["id"],
        headers=ORIGIN_HEADERS
    )

    assert response.status_code == 200

    assert response.json()[
        "current_session_revoked"
    ] is True

    assert response.json()["redirect"] == "/login"

    response = client.get(
        "/dashboard",
        follow_redirects=False
    )

    assert response.status_code == 303

    assert response.headers["location"] == "/login"

from operations_app.core.navigation import (
    get_navigation,
    get_page_title,
    get_page_breadcrumb
)

from operations_app.core.error_handlers import (
    render_error_page
)

from starlette.requests import Request


def integration_navigation_items(
    role,
    path="/dashboard"
):

    groups = get_navigation(
        role,
        path
    )

    return [
        item
        for group in groups
        for item in group["items"]
    ]


def test_integration_admin_navigation():

    items = integration_navigation_items(
        "company_admin"
    )

    enabled_paths = {
        item["path"]
        for item in items
        if item["enabled"]
    }

    assert enabled_paths == {
        "/dashboard",
        "/dashboard/company",
        "/dashboard/users",
        "/dashboard/security",
        "/dashboard/account",
        "/dashboard/inventory", "/dashboard/employees", "/dashboard/attendance",
        "/dashboard/biometric", "/dashboard/reception", "/dashboard/assignment",
        "/dashboard/approvals", "/dashboard/appointments", "/dashboard/analytics",
        "/dashboard/notifications", "/dashboard/customer-requests",
        "/dashboard/customers", "/dashboard/ai-follow-up", "/dashboard/customer-check-in", "/dashboard/projects"
    }


def test_integration_employee_navigation():

    items = integration_navigation_items(
        "employee"
    )

    paths = {
        item["path"]
        for item in items
    }

    assert "/dashboard" in paths

    assert "/dashboard/account" in paths

    assert "/dashboard/company" not in paths

    assert "/dashboard/users" not in paths

    assert "/dashboard/security" not in paths


def test_integration_team_leader_navigation():

    items = integration_navigation_items(
        "team_leader"
    )

    paths = {
        item["path"]
        for item in items
    }

    assert "/dashboard/assignment" in paths

    assert "/dashboard/approvals" in paths

    assert "/dashboard/security" not in paths


def test_integration_active_navigation():

    items = integration_navigation_items(
        "company_admin",
        "/dashboard/users"
    )

    active = [
        item
        for item in items
        if item["active"]
    ]

    assert len(active) == 1

    assert active[0]["path"] == (
        "/dashboard/users"
    )


def test_integration_inventory_module_enabled():

    items = integration_navigation_items(
        "company_admin"
    )

    inventory = next(
        item
        for item in items
        if item["path"] == "/dashboard/inventory"
    )

    assert inventory["enabled"] is True

    assert inventory["active"] is False


def test_integration_page_titles():

    assert get_page_title(
        "/dashboard/company"
    ) == "Company management"

    assert get_page_title(
        "/dashboard/users"
    ) == "User management"

    assert get_page_title(
        "/dashboard/security"
    ) == "Security activity"

    assert get_page_title(
        "/dashboard/account"
    ) == "Account settings"

    assert get_page_breadcrumb(
        "/dashboard/account"
    ) == "PERSONAL / ACCOUNT"


def test_integration_admin_workspace(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    pages = [
        "/dashboard",
        "/dashboard/company",
        "/dashboard/users",
        "/dashboard/security",
        "/dashboard/account"
    ]

    for page in pages:

        response = client.get(page)

        assert response.status_code == 200

        assert 'id="sidebar"' in response.text

        assert 'id="logoutButton"' in response.text

        assert 'id="menuButton"' in response.text

        assert 'aria-current="page"' in response.text

        for destination in pages:

            assert (
                f'href="{destination}"'
                in response.text
            )


def test_integration_employee_workspace(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    for page in [
        "/dashboard",
        "/dashboard/account"
    ]:

        response = client.get(page)

        assert response.status_code == 200

        assert (
            'href="/dashboard/account"'
            in response.text
        )

        assert (
            'href="/dashboard/security"'
            not in response.text
        )

        assert (
            'href="/dashboard/users"'
            not in response.text
        )


def test_integration_browser_access_denied(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    for page in [
        "/dashboard/company",
        "/dashboard/users",
        "/dashboard/security"
    ]:

        response = client.get(page)

        assert response.status_code == 403

        assert "text/html" in (
            response.headers["content-type"]
        )

        assert "Access denied" in response.text

        assert (
            response.headers["cache-control"]
            == "no-store"
        )


def test_integration_browser_not_found(
    client
):

    response = client.get(
        "/dashboard/nonexistent-page"
    )

    assert response.status_code == 404

    assert "text/html" in (
        response.headers["content-type"]
    )

    assert "Page not found" in response.text


def test_integration_api_error_remains_json(
    client
):

    response = client.get(
        "/api/v1/nonexistent-endpoint"
    )

    assert response.status_code == 404

    assert "application/json" in (
        response.headers["content-type"]
    )

    assert "detail" in response.json()


def test_integration_server_error_template():

    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/dashboard",
        "headers": [],
        "scheme": "http",
        "root_path": "",
        "query_string": b"",
        "server": ("testserver", 80)
    })

    response = render_error_page(
        request,
        500
    )

    assert response.status_code == 500

    assert (
        b"Something went wrong"
        in response.body
    )

    assert (
        response.headers["cache-control"]
        == "no-store"
    )


def test_integration_logout_protects_all_pages(
    client,
    admin
):

    response = browser_login_request(
        client,
        admin
    )

    assert response.status_code == 200

    response = client.post(
        "/api/v1/browser/logout",
        headers=ORIGIN_HEADERS
    )

    assert response.status_code == 200

    pages = [
        "/dashboard",
        "/dashboard/company",
        "/dashboard/users",
        "/dashboard/security",
        "/dashboard/account"
    ]

    for page in pages:

        response = client.get(
            page,
            follow_redirects=False
        )

        assert response.status_code == 303

        assert (
            response.headers["location"]
            == "/login"
        )


def test_integration_security_api_role_protection(
    client,
    employee
):

    response = client.post(
        "/api/v1/browser/login",
        headers=ORIGIN_HEADERS,
        json={
            "email": employee.email,
            "password": TEST_PASSWORD
        }
    )

    assert response.status_code == 200

    endpoints = [
        "/api/v1/browser/users",
        "/api/v1/browser/security/statistics",
        "/api/v1/browser/security/events"
    ]

    for endpoint in endpoints:

        response = client.get(endpoint)

        assert response.status_code == 403

        assert "application/json" in (
            response.headers["content-type"]
        )
