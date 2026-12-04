import hashlib
import secrets

from datetime import datetime
from datetime import timedelta
from datetime import timezone

from pwdlib import PasswordHash


password_hasher = PasswordHash.recommended()


MIN_PASSWORD_LENGTH = 12

MAX_PASSWORD_LENGTH = 128

SESSION_DURATION_HOURS = 8


def validate_password(password: str) -> None:

    if len(password) < MIN_PASSWORD_LENGTH:

        raise ValueError(
            "Password must contain at least 12 characters"
        )

    if len(password) > MAX_PASSWORD_LENGTH:

        raise ValueError(
            "Password cannot exceed 128 characters"
        )

    if not password.strip():

        raise ValueError(
            "Password cannot be blank"
        )


def hash_password(password: str) -> str:

    validate_password(password)

    return password_hasher.hash(password)


def verify_password(
    password: str,
    stored_hash: str
) -> bool:

    if (
        not password
        or len(password) > MAX_PASSWORD_LENGTH
    ):

        return False

    try:

        return password_hasher.verify(
            password,
            stored_hash
        )

    except Exception:

        return False


def generate_session_token() -> str:

    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def utc_now() -> datetime:

    return datetime.now(timezone.utc)


def session_expiration() -> datetime:

    return utc_now() + timedelta(
        hours=SESSION_DURATION_HOURS
    )


def is_session_expired(
    expires_at: datetime
) -> bool:

    if expires_at.tzinfo is None:

        raise ValueError(
            "Session expiration must include timezone"
        )

    return utc_now() >= expires_at
