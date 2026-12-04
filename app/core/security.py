import hashlib
import secrets

from datetime import datetime, timedelta, timezone

from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import settings
from app.shared.models import AuthSession, User

SESSION_COOKIE = "hollo_customer_session"

password_hasher = PasswordHash.recommended()

DUMMY_PASSWORD_HASH = password_hasher.hash(
    secrets.token_urlsafe(32)
)

def hash_password(password: str) -> str:
    return password_hasher.hash(password)

def verify_password(
    password: str,
    password_hash: str
) -> bool:
    return password_hasher.verify(
        password,
        password_hash
    )

def hash_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

def create_session(
    db: Session,
    user: User
) -> str:
    token = secrets.token_urlsafe(32)

    expires_at = datetime.now(timezone.utc) + timedelta(
        hours=settings.session_expiry_hours
    )

    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=expires_at
    )

    db.add(session)
    db.flush()

    return token