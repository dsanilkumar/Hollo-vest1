from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.models import UserSession
from operations_app.auth.roles import UserRole
from operations_app.auth.schemas import UserCreate

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch

from operations_app.core.security import hash_password
from operations_app.core.security import verify_password
from operations_app.core.security import generate_session_token
from operations_app.core.security import hash_session_token
from operations_app.core.security import utc_now
from operations_app.core.security import session_expiration
from operations_app.core.security import is_session_expired


class AuthenticationError(Exception):
    pass


class AccountConflictError(Exception):
    pass


class AccountValidationError(Exception):
    pass


@dataclass(frozen=True)
class LoginResult:

    user: User

    access_token: str

    expires_at: datetime


DUMMY_PASSWORD_HASH = hash_password(
    generate_session_token()
)


def normalize_email(email: str) -> str:

    return email.strip().lower()


def get_user_by_email(
    db: Session,
    email: str
) -> User | None:

    statement = select(User).where(
        User.email == normalize_email(email)
    )

    return db.scalar(statement)


def validate_account_scope(
    db: Session,
    role: UserRole,
    organization_id: UUID | None,
    branch_id: UUID | None
) -> None:

    if role == UserRole.SUPER_ADMIN:

        if (
            organization_id is not None
            or branch_id is not None
        ):

            raise AccountValidationError(
                "Super admin cannot belong to an "
                "organization or branch"
            )

        return

    if organization_id is None:

        raise AccountValidationError(
            "Organization is required"
        )

    organization = db.get(
        Organization,
        organization_id
    )

    if (
        organization is None
        or not organization.is_active
    ):

        raise AccountValidationError(
            "Active organization not found"
        )

    branch_required_roles = {
        UserRole.TEAM_LEADER,
        UserRole.EMPLOYEE,
        UserRole.RECEPTIONIST
    }

    if (
        role in branch_required_roles
        and branch_id is None
    ):

        raise AccountValidationError(
            "Branch is required for this role"
        )

    if branch_id is not None:

        branch = db.get(
            Branch,
            branch_id
        )

        if (
            branch is None
            or not branch.is_active
        ):

            raise AccountValidationError(
                "Active branch not found"
            )

        if branch.organization_id != organization_id:

            raise AccountValidationError(
                "Branch does not belong to organization"
            )


def create_user(
    db: Session,
    data: UserCreate
) -> User:

    validate_account_scope(
        db,
        data.role,
        data.organization_id,
        data.branch_id
    )

    email = normalize_email(
        str(data.email)
    )

    existing_user = get_user_by_email(
        db,
        email
    )

    if existing_user is not None:

        raise AccountConflictError(
            "An account with this email already exists"
        )

    full_name = data.full_name.strip()

    if len(full_name) < 2:

        raise AccountValidationError(
            "Valid full name is required"
        )

    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(
            data.password
        ),
        role=data.role.value,
        organization_id=data.organization_id,
        branch_id=data.branch_id,
        is_active=True
    )

    db.add(user)

    try:

        db.commit()

    except IntegrityError as error:

        db.rollback()

        raise AccountConflictError(
            "Account conflicts with existing records"
        ) from error

    db.refresh(user)

    return user


def account_is_available(
    db: Session,
    user: User
) -> bool:

    if not user.is_active:

        return False

    try:

        validate_account_scope(
            db,
            UserRole(user.role),
            user.organization_id,
            user.branch_id
        )

    except (
        AccountValidationError,
        ValueError
    ):

        return False

    return True


def authenticate_user(
    db: Session,
    email: str,
    password: str
) -> User:

    user = get_user_by_email(
        db,
        email
    )

    if user is None:

        verify_password(
            password,
            DUMMY_PASSWORD_HASH
        )

        raise AuthenticationError(
            "Invalid email or password"
        )

    if not verify_password(
        password,
        user.password_hash
    ):

        raise AuthenticationError(
            "Invalid email or password"
        )

    if not account_is_available(
        db,
        user
    ):

        raise AuthenticationError(
            "Invalid email or password"
        )

    return user


def login_user(
    db: Session,
    email: str,
    password: str
) -> LoginResult:

    user = authenticate_user(
        db,
        email,
        password
    )

    raw_token = generate_session_token()

    expires_at = session_expiration()

    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(
            raw_token
        ),
        created_at=utc_now(),
        expires_at=expires_at
    )

    user.last_login_at = utc_now()

    db.add(session)

    db.commit()

    return LoginResult(
        user=user,
        access_token=raw_token,
        expires_at=expires_at
    )


def get_session_by_token(
    db: Session,
    token: str
) -> UserSession | None:

    if not token or len(token) > 256:

        return None

    statement = select(UserSession).where(
        UserSession.token_hash
        == hash_session_token(token),
        UserSession.revoked_at.is_(None)
    )

    return db.scalar(statement)


def get_authenticated_user(
    db: Session,
    token: str
) -> User:

    session = get_session_by_token(
        db,
        token
    )

    if session is None:

        raise AuthenticationError(
            "Invalid session"
        )

    if is_session_expired(
        session.expires_at
    ):

        raise AuthenticationError(
            "Session expired"
        )

    user = db.get(
        User,
        session.user_id
    )

    if (
        user is None
        or not account_is_available(db, user)
    ):

        raise AuthenticationError(
            "Account unavailable"
        )

    return user


def logout_user(
    db: Session,
    token: str
) -> None:

    session = get_session_by_token(
        db,
        token
    )

    if session is not None:

        session.revoked_at = utc_now()

        db.commit()


def revoke_all_user_sessions(
    db: Session,
    user_id: UUID
) -> int:

    statement = (
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None)
        )
        .values(
            revoked_at=utc_now()
        )
    )

    result = db.execute(statement)

    db.commit()

    return result.rowcount