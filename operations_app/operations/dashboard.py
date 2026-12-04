from sqlalchemy import select
from sqlalchemy import func
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.models import UserSession
from operations_app.auth.roles import UserRole
from operations_app.auth.audit_models import SecurityAuditLog

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch
from operations_app.operations.models import Department

from operations_app.core.security import utc_now


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}


STAFF_ROLES = {
    UserRole.TEAM_LEADER.value,
    UserRole.EMPLOYEE.value,
    UserRole.RECEPTIONIST.value
}


def count_records(
    db: Session,
    model,
    *conditions
) -> int:

    statement = (
        select(func.count())
        .select_from(model)
        .where(*conditions)
    )

    return int(
        db.scalar(statement) or 0
    )


def get_company_name(
    db: Session,
    user: User
) -> str:

    if user.role == UserRole.SUPER_ADMIN.value:

        return "Platform Administration"

    organization = db.get(
        Organization,
        user.organization_id
    )

    if organization is None:

        return "Organization unavailable"

    return organization.name


def get_branch_name(
    db: Session,
    user: User
) -> str:

    if user.branch_id is None:

        return "Not assigned"

    statement = select(Branch).where(
        Branch.id == user.branch_id,
        Branch.organization_id == user.organization_id
    )

    branch = db.scalar(statement)

    if branch is None:

        return "Not assigned"

    return branch.name


def organization_scope(
    model,
    user: User
):

    if user.role == UserRole.SUPER_ADMIN.value:

        return []

    return [
        model.organization_id == user.organization_id
    ]


def get_dashboard_data(
    db: Session,
    user: User
) -> dict:

    is_admin = user.role in ADMIN_ROLES

    company_name = get_company_name(
        db,
        user
    )

    branch_name = get_branch_name(
        db,
        user
    )

    result = {
        "company_name": company_name,
        "branch_name": branch_name,
        "is_admin": is_admin,
        "stats": None,
        "branches": [],
        "departments": [],
        "recent_activity": []
    }

    if not is_admin:

        return result

    branch_scope = organization_scope(
        Branch,
        user
    )

    department_scope = organization_scope(
        Department,
        user
    )

    user_scope = organization_scope(
        User,
        user
    )

    audit_scope = organization_scope(
        SecurityAuditLog,
        user
    )

    active_branches = count_records(
        db,
        Branch,
        Branch.is_active.is_(True),
        *branch_scope
    )

    active_departments = count_records(
        db,
        Department,
        Department.is_active.is_(True),
        *department_scope
    )

    total_staff = count_records(
        db,
        User,
        User.role.in_(STAFF_ROLES),
        *user_scope
    )

    active_staff = count_records(
        db,
        User,
        User.role.in_(STAFF_ROLES),
        User.is_active.is_(True),
        *user_scope
    )

    inactive_staff = count_records(
        db,
        User,
        User.role.in_(STAFF_ROLES),
        User.is_active.is_(False),
        *user_scope
    )

    total_users = count_records(
        db,
        User,
        *user_scope
    )

    active_sessions_statement = (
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
            ),
            *user_scope
        )
    )

    active_sessions = int(
        db.scalar(active_sessions_statement) or 0
    )

    result["stats"] = {
        "active_branches": active_branches,
        "active_departments": active_departments,
        "total_staff": total_staff,
        "active_staff": active_staff,
        "inactive_staff": inactive_staff,
        "total_users": total_users,
        "active_sessions": active_sessions
    }

    branch_statement = (
        select(Branch)
        .where(
            Branch.is_active.is_(True),
            *branch_scope
        )
        .order_by(Branch.name)
        .limit(10)
    )

    branches = db.scalars(
        branch_statement
    ).all()

    result["branches"] = [
        {
            "id": str(branch.id),
            "name": branch.name,
            "code": branch.code,
            "city": branch.city
        }
        for branch in branches
    ]

    department_statement = (
        select(Department)
        .where(
            Department.is_active.is_(True),
            *department_scope
        )
        .order_by(Department.name)
        .limit(10)
    )

    departments = db.scalars(
        department_statement
    ).all()

    result["departments"] = [
        {
            "id": str(department.id),
            "name": department.name,
            "code": department.code,
            "service": (
                department.service_type
                .replace("_", " ")
                .title()
            )
        }
        for department in departments
    ]

    activity_statement = (
        select(SecurityAuditLog)
        .where(*audit_scope)
        .order_by(
            SecurityAuditLog.created_at.desc(),
            SecurityAuditLog.id
        )
        .limit(8)
    )

    activity = db.scalars(
        activity_statement
    ).all()

    result["recent_activity"] = [
        {
            "action": (
                event.action
                .replace("_", " ")
                .title()
            ),
            "outcome": event.outcome,
            "created_at": (
                event.created_at.isoformat()
            )
        }
        for event in activity
    ]

    return result