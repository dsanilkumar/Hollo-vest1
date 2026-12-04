from uuid import UUID

from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.models import UserSession

from operations_app.auth.audit_models import SecurityAuditLog

from operations_app.auth.roles import UserRole

from operations_app.auth.management_schemas import ManagedUserCreate

from operations_app.auth.services import AccountConflictError
from operations_app.auth.services import AccountValidationError
from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import normalize_email
from operations_app.auth.services import get_user_by_email
from operations_app.auth.services import validate_account_scope
from operations_app.auth.services import account_is_available

from operations_app.core.security import hash_password
from operations_app.core.security import verify_password
from operations_app.core.security import utc_now


class PermissionDeniedError(Exception):
    pass


class UserNotFoundError(Exception):
    pass


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}


STAFF_ROLES = {
    UserRole.TEAM_LEADER.value,
    UserRole.EMPLOYEE.value,
    UserRole.RECEPTIONIST.value
}


def ensure_admin(actor: User) -> None:

    if actor.role not in ADMIN_ROLES:

        raise PermissionDeniedError(
            "Administrator access required"
        )


def add_audit_log(
    db: Session,
    action: str,
    actor: User | None = None,
    target: User | None = None,
    organization_id: UUID | None = None,
    outcome: str = "success",
    details: dict | None = None
):

    if organization_id is None:

        if target is not None:

            organization_id = target.organization_id

        elif actor is not None:

            organization_id = actor.organization_id

    record = SecurityAuditLog(
        organization_id=organization_id,
        actor_user_id=(
            actor.id if actor is not None else None
        ),
        target_user_id=(
            target.id if target is not None else None
        ),
        action=action,
        outcome=outcome,
        details=details or {}
    )

    db.add(record)

    return record


def commit_changes(db: Session) -> None:

    try:

        db.commit()

    except IntegrityError as error:

        db.rollback()

        original = getattr(
            error,
            "orig",
            None
        )

        print(
            "Database error type:",
            type(original).__name__
        )

        print(
            "SQLSTATE:",
            getattr(
                original,
                "sqlstate",
                "Unavailable"
            )
        )

        diagnostic = getattr(
            original,
            "diag",
            None
        )

        if diagnostic is not None:

            print(
                "Constraint:",
                diagnostic.constraint_name
            )

        raise AccountConflictError(
            "Account operation conflicts with existing data"
        ) from error


def revoke_sessions(
    db: Session,
    user_id: UUID
):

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

    return result.rowcount


def list_managed_users(
    db: Session,
    actor: User,
    limit: int = 100,
    offset: int = 0
):

    ensure_admin(actor)

    statement = select(User)

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            User.organization_id
            == actor.organization_id
        )

    statement = (
        statement
        .order_by(
            User.created_at.desc(),
            User.id
        )
        .offset(offset)
        .limit(limit)
    )

    return list(
        db.scalars(statement)
    )


def get_managed_user(
    db: Session,
    actor: User,
    user_id: UUID,
    for_update: bool = False
):

    ensure_admin(actor)

    statement = select(User).where(
        User.id == user_id
    )

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            User.organization_id
            == actor.organization_id
        )

    if for_update:

        statement = (
            statement
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        )

    target = db.scalar(statement)

    if target is None:

        raise UserNotFoundError(
            "User not found"
        )

    return target


def ensure_target_manageable(
    actor: User,
    target: User
) -> None:

    ensure_admin(actor)

    if actor.id == target.id:

        raise PermissionDeniedError(
            "Use the self-service account functions"
        )

    if target.role == UserRole.SUPER_ADMIN.value:

        raise PermissionDeniedError(
            "Super admin accounts cannot be modified here"
        )

    if actor.role == UserRole.SUPER_ADMIN.value:

        return

    if target.organization_id != actor.organization_id:

        raise PermissionDeniedError(
            "Organization access denied"
        )

    if target.role not in STAFF_ROLES:

        raise PermissionDeniedError(
            "Company administrators can manage staff only"
        )


def create_managed_user(
    db: Session,
    actor: User,
    data: ManagedUserCreate
):

    ensure_admin(actor)

    if data.role == UserRole.SUPER_ADMIN:

        raise PermissionDeniedError(
            "Super admin creation requires local setup"
        )

    organization_id = data.organization_id

    if actor.role == UserRole.COMPANY_ADMIN.value:

        if data.role.value not in STAFF_ROLES:

            raise PermissionDeniedError(
                "You cannot create this role"
            )

        if (
            organization_id is not None
            and organization_id != actor.organization_id
        ):

            raise PermissionDeniedError(
                "Organization access denied"
            )

        organization_id = actor.organization_id

    validate_account_scope(
        db,
        data.role,
        organization_id,
        data.branch_id
    )

    email = normalize_email(
        str(data.email)
    )

    if get_user_by_email(db, email) is not None:

        raise AccountConflictError(
            "Email is already registered"
        )

    full_name = data.full_name.strip()

    if len(full_name) < 2:

        raise AccountValidationError(
            "Valid full name is required"
        )

    target = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(
            data.password
        ),
        role=data.role.value,
        organization_id=organization_id,
        branch_id=data.branch_id,
        is_active=True
    )

    try:

        db.add(target)

        db.flush()

        add_audit_log(
            db,
            action="user_created",
            actor=actor,
            target=target,
            details={
                "role": target.role
            }
        )

        db.commit()

    except IntegrityError as error:

        db.rollback()

        original = getattr(
            error,
            "orig",
            None
        )

        print(
            "Database error type:",
            type(original).__name__
        )

        print(
            "SQLSTATE:",
            getattr(
                original,
                "sqlstate",
                "Unavailable"
            )
        )

        diagnostic = getattr(
            original,
            "diag",
            None
        )

        if diagnostic is not None:

            print(
                "Constraint:",
                diagnostic.constraint_name
            )

        raise AccountConflictError(
            "Account operation conflicts with existing data"
        ) from error

    db.refresh(target)

    return target


def change_user_status(
    db: Session,
    actor: User,
    user_id: UUID,
    is_active: bool
):

    target = get_managed_user(
        db,
        actor,
        user_id,
        for_update=True
    )

    ensure_target_manageable(
        actor,
        target
    )

    if is_active:

        validate_account_scope(
            db,
            UserRole(target.role),
            target.organization_id,
            target.branch_id
        )

    previous_status = target.is_active

    target.is_active = is_active

    revoked = 0

    if not is_active:

        revoked = revoke_sessions(
            db,
            target.id
        )

    add_audit_log(
        db,
        action=(
            "user_activated"
            if is_active
            else "user_deactivated"
        ),
        actor=actor,
        target=target,
        details={
            "previous_status": previous_status,
            "new_status": is_active,
            "revoked_sessions": revoked
        }
    )

    commit_changes(db)

    db.refresh(target)

    return target


def change_own_password(
    db: Session,
    actor: User,
    current_password: str,
    new_password: str
):

    statement = (
        select(User)
        .where(User.id == actor.id)
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    user = db.scalar(statement)

    if (
        user is None
        or not account_is_available(db, user)
    ):

        raise AuthenticationError(
            "Account unavailable"
        )

    if not verify_password(
        current_password,
        user.password_hash
    ):

        raise AuthenticationError(
            "Current password is incorrect"
        )

    if verify_password(
        new_password,
        user.password_hash
    ):

        raise AccountValidationError(
            "New password must be different"
        )

    user.password_hash = hash_password(
        new_password
    )

    revoked = revoke_sessions(
        db,
        user.id
    )

    add_audit_log(
        db,
        action="password_changed",
        actor=user,
        target=user,
        details={
            "revoked_sessions": revoked
        }
    )

    commit_changes(db)


def reset_managed_password(
    db: Session,
    actor: User,
    user_id: UUID,
    new_password: str
):

    target = get_managed_user(
        db,
        actor,
        user_id,
        for_update=True
    )

    ensure_target_manageable(
        actor,
        target
    )

    if verify_password(
        new_password,
        target.password_hash
    ):

        raise AccountValidationError(
            "New password must be different"
        )

    target.password_hash = hash_password(
        new_password
    )

    revoked = revoke_sessions(
        db,
        target.id
    )

    add_audit_log(
        db,
        action="password_reset",
        actor=actor,
        target=target,
        details={
            "revoked_sessions": revoked
        }
    )

    commit_changes(db)


def list_audit_logs(
    db: Session,
    actor: User,
    limit: int = 100,
    offset: int = 0
):

    ensure_admin(actor)

    statement = select(
        SecurityAuditLog
    )

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            SecurityAuditLog.organization_id
            == actor.organization_id
        )

    statement = (
        statement
        .order_by(
            SecurityAuditLog.created_at.desc(),
            SecurityAuditLog.id
        )
        .offset(offset)
        .limit(limit)
    )

    return list(
        db.scalars(statement)
    )