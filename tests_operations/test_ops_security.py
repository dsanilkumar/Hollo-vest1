from datetime import datetime
from datetime import timedelta

import pytest

from operations_app.auth.roles import UserRole

from operations_app.core.security import hash_password
from operations_app.core.security import verify_password
from operations_app.core.security import validate_password
from operations_app.core.security import generate_session_token
from operations_app.core.security import hash_session_token
from operations_app.core.security import utc_now
from operations_app.core.security import session_expiration
from operations_app.core.security import is_session_expired


TEST_PASSWORD = "IvoryTestPassword@2026"


def test_password_hashing():

    stored_hash = hash_password(
        TEST_PASSWORD
    )

    assert stored_hash != TEST_PASSWORD

    assert stored_hash.startswith(
        "$argon2"
    )


def test_correct_password():

    stored_hash = hash_password(
        TEST_PASSWORD
    )

    assert verify_password(
        TEST_PASSWORD,
        stored_hash
    ) is True


def test_wrong_password():

    stored_hash = hash_password(
        TEST_PASSWORD
    )

    assert verify_password(
        "WrongPassword",
        stored_hash
    ) is False


def test_password_random_salt():

    first = hash_password(
        TEST_PASSWORD
    )

    second = hash_password(
        TEST_PASSWORD
    )

    assert first != second


def test_short_password():

    with pytest.raises(ValueError):

        validate_password("short")


def test_long_password():

    with pytest.raises(ValueError):

        validate_password("a" * 129)


def test_blank_password():

    with pytest.raises(ValueError):

        validate_password(" " * 12)


def test_invalid_password_hash():

    assert verify_password(
        TEST_PASSWORD,
        "invalid-hash"
    ) is False


def test_empty_login_password():

    stored_hash = hash_password(
        TEST_PASSWORD
    )

    assert verify_password(
        "",
        stored_hash
    ) is False


def test_session_token_generation():

    token = generate_session_token()

    assert len(token) >= 32


def test_unique_session_tokens():

    first = generate_session_token()

    second = generate_session_token()

    assert first != second


def test_session_token_hashing():

    token = generate_session_token()

    stored_hash = hash_session_token(
        token
    )

    assert stored_hash != token

    assert len(stored_hash) == 64


def test_session_token_hash_consistency():

    token = generate_session_token()

    assert (
        hash_session_token(token)
        == hash_session_token(token)
    )


def test_session_expiration_time():

    expiration = session_expiration()

    difference = expiration - utc_now()

    assert timedelta(
        hours=7,
        minutes=59
    ) < difference <= timedelta(
        hours=8
    )


def test_expired_session():

    expired_at = utc_now() - timedelta(
        minutes=1
    )

    assert is_session_expired(
        expired_at
    ) is True


def test_active_session():

    expires_at = utc_now() + timedelta(
        hours=1
    )

    assert is_session_expired(
        expires_at
    ) is False


def test_naive_datetime_rejected():

    with pytest.raises(ValueError):

        is_session_expired(
            datetime.now()
        )


def test_user_roles():

    roles = {
        role.value
        for role in UserRole
    }

    assert roles == {
        "super_admin",
        "company_admin",
        "team_leader",
        "employee",
        "receptionist"
    }
