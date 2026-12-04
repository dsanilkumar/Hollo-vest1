from datetime import datetime, timezone

from fastapi import (
    Cookie,
    Depends,
    Header,
    HTTPException
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import SESSION_COOKIE, hash_token
from app.shared.models import AuthSession, User, UserRole

def require_request_header(
    x_ivory_request: str | None = Header(default=None)
):
    if x_ivory_request != "1":
        raise HTTPException(
            status_code=403,
            detail="Missing required request header"
        )

def get_current_session(
    db: Session = Depends(get_db),
    token: str | None = Cookie(
        default=None,
        alias=SESSION_COOKIE
    )
) -> AuthSession:
    if not token or len(token) > 128:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    statement = (
        select(AuthSession)
        .join(User, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_hash == hash_token(token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(timezone.utc),
            User.is_active.is_(True),
            User.organization_id == settings.organization_id
        )
    )

    session = db.scalar(statement)

    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session"
        )

    return session

def get_current_user(
    session: AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db)
) -> User:
    user = db.get(User, session.user_id)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid account"
        )

    return user

def require_roles(*roles: UserRole):
    allowed_roles = {
        role.value for role in roles
    }

    def check_role(
        user: User = Depends(get_current_user)
    ) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )

        return user

    return check_role