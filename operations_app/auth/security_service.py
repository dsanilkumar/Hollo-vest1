from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy import func
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.models import UserSession
from operations_app.auth.roles import UserRole
from operations_app.auth.audit_models import SecurityAuditLog

from operations_app.auth.management import add_audit_log
from operations_app.auth.management import commit_changes
from operations_app.auth.management import PermissionDeniedError
from operations_app.auth.management import UserNotFoundError

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch

from operations_app.core.security import utc_now
from operations_app.core.security import hash_session_token


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}


def ensure_security_admin(actor: User):

    if actor.role not in ADMIN_ROLES:

        raise PermissionDeniedError(
            "Administrator access required"
        )


def get_audit_scope(actor: User):

    ensure_security_admin(actor)

    if actor.role == UserRole.SUPER_ADMIN.value:

        return []

    return [
        SecurityAuditLog.organization_id
        == actor.organization_id
    ]


def count_audit_events(
    db: Session,
    actor: User,
    *conditions
):

    statement = (
        select(func.count())
        .select_from(SecurityAuditLog)
        .where(
            *get_audit_scope(actor),
            *conditions
        )
    )

    return int(
        db.scalar(statement) or 0
    )


def count_active_sessions(
    db: Session,
    actor: User
):

    ensure_security_admin(actor)

    statement = (
        select(func.count())
        .select_from(UserSession)
        .join(
            User,
            User.id == UserSession.user_id
        )
        .outerjoin(
            Organization,
            Organization.id == User.organization_id
        )
        .outerjoin(
            Branch,
            Branch.id == User.branch_id
        )
        .where(
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utc_now(),
            User.is_active.is_(True),
            (
                User.organization_id.is_(None)
                | Organization.is_active.is_(True)
            ),
            (
                User.branch_id.is_(None)
                | Branch.is_active.is_(True)
            )
        )
    )

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            User.organization_id
            == actor.organization_id
        )

    return int(
        db.scalar(statement) or 0
    )


def get_security_statistics(
    db: Session,
    actor: User
):

    ensure_security_admin(actor)

    cutoff = utc_now() - timedelta(days=7)

    return {
        "successful_logins": count_audit_events(
            db,
            actor,
            SecurityAuditLog.action == "login_success",
            SecurityAuditLog.created_at >= cutoff
        ),
        "failed_logins": count_audit_events(
            db,
            actor,
            SecurityAuditLog.action == "login_failed",
            SecurityAuditLog.created_at >= cutoff
        ),
        "total_events": count_audit_events(
            db,
            actor,
            SecurityAuditLog.created_at >= cutoff
        ),
        "active_sessions": count_active_sessions(
            db,
            actor
        ),
        "period_days": 7
    }


def get_security_events(
    db: Session,
    actor: User,
    action: str | None = None,
    outcome: str | None = None,
    days: int = 7,
    limit: int = 50,
    offset: int = 0
):

    scope = get_audit_scope(actor)

    cutoff = utc_now() - timedelta(days=days)

    conditions = [
        *scope,
        SecurityAuditLog.created_at >= cutoff
    ]

    if action:

        conditions.append(
            SecurityAuditLog.action == action
        )

    if outcome:

        conditions.append(
            SecurityAuditLog.outcome == outcome
        )

    total = db.scalar(
        select(func.count())
        .select_from(SecurityAuditLog)
        .where(*conditions)
    ) or 0

    statement = (
        select(SecurityAuditLog)
        .where(*conditions)
        .order_by(
            SecurityAuditLog.created_at.desc(),
            SecurityAuditLog.id.desc()
        )
        .offset(offset)
        .limit(limit)
    )

    logs = list(
        db.scalars(statement)
    )

    user_ids = set()

    organization_ids = set()

    for log in logs:

        if log.actor_user_id is not None:

            user_ids.add(
                log.actor_user_id
            )

        if log.target_user_id is not None:

            user_ids.add(
                log.target_user_id
            )

        if log.organization_id is not None:

            organization_ids.add(
                log.organization_id
            )

    user_names = {}

    organization_names = {}

    if user_ids:

        user_statement = select(
            User.id,
            User.full_name
        ).where(
            User.id.in_(user_ids)
        )

        if actor.role != UserRole.SUPER_ADMIN.value:

            user_statement = user_statement.where(
                User.organization_id
                == actor.organization_id
            )

        user_names = dict(
            db.execute(
                user_statement
            ).all()
        )

    if organization_ids:

        organization_statement = select(
            Organization.id,
            Organization.name
        ).where(
            Organization.id.in_(organization_ids)
        )

        organization_names = dict(
            db.execute(
                organization_statement
            ).all()
        )

    records = []

    for log in logs:

        records.append({
            "id": str(log.id),
            "action": log.action,
            "outcome": log.outcome,
            "actor_name": user_names.get(
                log.actor_user_id,
                "System / restricted account"
            ),
            "target_name": user_names.get(
                log.target_user_id,
                "Not available"
            ),
            "organization_name": (
                organization_names.get(
                    log.organization_id,
                    "Platform / unidentified"
                )
            ),
            "created_at": (
                log.created_at.isoformat()
            )
        })

    return {
        "events": records,
        "total": int(total),
        "limit": limit,
        "offset": offset
    }


def get_personal_sessions(
    db: Session,
    actor: User,
    current_token: str | None
):

    current_hash = (
        hash_session_token(current_token)
        if current_token
        else None
    )

    statement = (
        select(UserSession)
        .where(
            UserSession.user_id == actor.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utc_now()
        )
        .order_by(
            UserSession.created_at.desc()
        )
    )

    sessions = list(
        db.scalars(statement)
    )

    return [
        {
            "id": str(session.id),
            "created_at": (
                session.created_at.isoformat()
            ),
            "expires_at": (
                session.expires_at.isoformat()
            ),
            "is_current": (
                current_hash is not None
                and session.token_hash == current_hash
            )
        }
        for session in sessions
    ]


def get_account_information(
    db: Session,
    actor: User,
    current_token: str | None
):

    organization_name = (
        "Platform Administration"
    )

    branch_name = "Not assigned"

    if actor.organization_id is not None:

        organization = db.get(
            Organization,
            actor.organization_id
        )

        if organization is not None:

            organization_name = organization.name

    if actor.branch_id is not None:

        branch = db.scalar(
            select(Branch)
            .where(
                Branch.id == actor.branch_id,
                Branch.organization_id
                == actor.organization_id
            )
        )

        if branch is not None:

            branch_name = branch.name

    return {
        "profile": {
            "id": str(actor.id),
            "full_name": actor.full_name,
            "email": actor.email,
            "role": actor.role,
            "organization": organization_name,
            "branch": branch_name,
            "is_active": actor.is_active
        },
        "sessions": get_personal_sessions(
            db,
            actor,
            current_token
        )
    }


def revoke_personal_session(
    db: Session,
    actor: User,
    session_id: UUID,
    current_token: str | None
):

    statement = (
        select(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == actor.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utc_now()
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    session = db.scalar(statement)

    if session is None:

        raise UserNotFoundError(
            "Session not found or already expired"
        )

    is_current = (
        current_token is not None
        and session.token_hash
        == hash_session_token(current_token)
    )

    session.revoked_at = utc_now()

    add_audit_log(
        db,
        action="session_revoked",
        actor=actor,
        target=actor,
        details={
            "current_session": is_current
        }
    )

    commit_changes(db)

    return {
        "message": "Session revoked successfully",
        "current_session_revoked": is_current
    }


def revoke_personal_sessions(
    db: Session,
    actor: User
):

    db.execute(
        select(User.id)
        .where(
            User.id == actor.id
        )
        .with_for_update()
    ).scalar_one()

    statement = (
        update(UserSession)
        .where(
            UserSession.user_id == actor.id,
            UserSession.revoked_at.is_(None)
        )
        .values(
            revoked_at=utc_now()
        )
    )

    result = db.execute(statement)

    revoked_count = result.rowcount

    add_audit_log(
        db,
        action="all_sessions_revoked",
        actor=actor,
        target=actor,
        details={
            "revoked_sessions": revoked_count
        }
    )

    commit_changes(db)

    return {
        "message": "All sessions revoked",
        "revoked_sessions": revoked_count
    }