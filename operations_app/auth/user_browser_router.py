from uuid import UUID

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Request

from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse

from sqlalchemy import select
from sqlalchemy.orm import Session

from operations_app.core.config import get_settings
from operations_app.core.database import get_db

from operations_app.auth.models import User
from operations_app.auth.roles import UserRole
from operations_app.auth.schemas import UserRead

from operations_app.auth.browser import get_browser_user
from operations_app.auth.browser import verify_request_origin
from operations_app.auth.browser import templates
from operations_app.auth.browser import no_cache

from operations_app.auth.management import create_managed_user
from operations_app.auth.management import change_user_status
from operations_app.auth.management import reset_managed_password

from operations_app.auth.management_router import execute_operation
from operations_app.auth.management_router import validate_payload

from operations_app.auth.management_schemas import ManagedUserCreate
from operations_app.auth.management_schemas import UserStatusUpdate
from operations_app.auth.management_schemas import PasswordReset

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch

from operations_app.operations.company_router import require_browser_admin


router = APIRouter(
    tags=["Browser User Management"]
)

settings = get_settings()


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}


STAFF_ROLES = {
    UserRole.TEAM_LEADER.value,
    UserRole.EMPLOYEE.value,
    UserRole.RECEPTIONIST.value
}


def json_response(
    content,
    status_code=200
):

    return no_cache(
        JSONResponse(
            content=content,
            status_code=status_code
        )
    )


def can_manage_account(
    actor: User,
    target: User
) -> bool:

    if actor.id == target.id:

        return False

    if target.role == UserRole.SUPER_ADMIN.value:

        return False

    if actor.role == UserRole.SUPER_ADMIN.value:

        return True

    return (
        actor.role == UserRole.COMPANY_ADMIN.value
        and actor.organization_id == target.organization_id
        and target.role in STAFF_ROLES
    )


def get_directory_organizations(
    db: Session,
    actor: User
):

    statement = select(
        Organization
    ).where(
        Organization.is_active.is_(True)
    )

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            Organization.id == actor.organization_id
        )

    statement = statement.order_by(
        Organization.name
    )

    return list(
        db.scalars(statement)
    )


def get_user_directory(
    db: Session,
    actor: User
):

    if actor.role not in ADMIN_ROLES:

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    user_statement = select(User)

    branch_statement = select(Branch)

    organization_statement = select(
        Organization
    )

    if actor.role != UserRole.SUPER_ADMIN.value:

        user_statement = user_statement.where(
            User.organization_id == actor.organization_id
        )

        branch_statement = branch_statement.where(
            Branch.organization_id == actor.organization_id
        )

        organization_statement = (
            organization_statement.where(
                Organization.id == actor.organization_id
            )
        )

    users = list(
        db.scalars(
            user_statement.order_by(
                User.full_name,
                User.id
            )
        )
    )

    branches = list(
        db.scalars(
            branch_statement.order_by(
                Branch.name
            )
        )
    )

    organizations = list(
        db.scalars(
            organization_statement.order_by(
                Organization.name
            )
        )
    )

    branch_names = {
        branch.id: branch.name
        for branch in branches
    }

    organization_names = {
        organization.id: organization.name
        for organization in organizations
    }

    active_organization_ids = {
        organization.id
        for organization in organizations
        if organization.is_active
    }

    available_roles = [
        UserRole.TEAM_LEADER.value,
        UserRole.EMPLOYEE.value,
        UserRole.RECEPTIONIST.value
    ]

    if actor.role == UserRole.SUPER_ADMIN.value:

        available_roles.insert(
            0,
            UserRole.COMPANY_ADMIN.value
        )

    records = []

    for user in users:

        record = UserRead.model_validate(
            user
        ).model_dump(
            mode="json"
        )

        record["branch_name"] = branch_names.get(
            user.branch_id,
            "Not assigned"
        )

        record["organization_name"] = (
            organization_names.get(
                user.organization_id,
                "Platform Administration"
            )
        )

        record["can_manage"] = can_manage_account(
            actor,
            user
        )

        record["is_current_user"] = (
            user.id == actor.id
        )

        records.append(record)

    active_count = sum(
        user.is_active
        for user in users
    )

    return {
        "stats": {
            "total_users": len(users),
            "active_users": active_count,
            "inactive_users": len(users) - active_count
        },
        "users": records,
        "organizations": [
            {
                "id": str(organization.id),
                "name": organization.name
            }
            for organization in organizations
            if organization.is_active
        ],
        "branches": [
            {
                "id": str(branch.id),
                "organization_id": str(
                    branch.organization_id
                ),
                "name": branch.name,
                "code": branch.code,
                "is_active": (
                    branch.is_active
                    and branch.organization_id
                    in active_organization_ids
                )
            }
            for branch in branches
        ],
        "available_roles": available_roles,
        "current_user_id": str(actor.id),
        "current_role": actor.role
    }


@router.get(
    "/dashboard/users",
    include_in_schema=False
)
def users_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = get_browser_user(
        request,
        db
    )

    if user is None:

        return no_cache(
            RedirectResponse(
                url="/login",
                status_code=303
            )
        )

    if user.role not in ADMIN_ROLES:

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    organization_name = (
        "Platform Administration"
    )

    if user.organization_id is not None:

        organization = db.get(
            Organization,
            user.organization_id
        )

        if organization is not None:

            organization_name = organization.name

    response = templates.TemplateResponse(
        request=request,
        name="users.html",
        context={
            "app_name": settings.app_name,
            "user": user,
            "role_name": (
                user.role.replace("_", " ").title()
            ),
            "organization_name": organization_name
        }
    )

    return no_cache(response)


@router.get(
    "/api/v1/browser/users"
)
def user_directory(
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    data = get_user_directory(
        db,
        actor
    )

    return json_response(data)


@router.post(
    "/api/v1/browser/users",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def register_user(
    payload: dict,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        ManagedUserCreate,
        payload
    )

    target = execute_operation(
        create_managed_user,
        db,
        actor,
        data
    )

    result = UserRead.model_validate(
        target
    ).model_dump(
        mode="json"
    )

    return json_response(
        result,
        status_code=201
    )


@router.patch(
    "/api/v1/browser/users/{user_id}/status",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def update_user_status(
    user_id: UUID,
    payload: dict,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        UserStatusUpdate,
        payload
    )

    target = execute_operation(
        change_user_status,
        db,
        actor,
        user_id,
        data.is_active
    )

    result = UserRead.model_validate(
        target
    ).model_dump(
        mode="json"
    )

    return json_response(result)


@router.post(
    "/api/v1/browser/users/{user_id}/reset-password",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def reset_user_password(
    user_id: UUID,
    payload: dict,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        PasswordReset,
        payload
    )

    execute_operation(
        reset_managed_password,
        db,
        actor,
        user_id,
        data.new_password
    )

    return json_response({
        "message": "Password reset successfully"
    })