from uuid import UUID

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Query

from pydantic import ValidationError

from sqlalchemy.orm import Session

from operations_app.core.database import get_db

from operations_app.auth.models import User
from operations_app.auth.roles import UserRole
from operations_app.auth.schemas import UserRead

from operations_app.auth.dependencies import get_current_user
from operations_app.auth.dependencies import require_roles

from operations_app.auth.management_schemas import ManagedUserCreate
from operations_app.auth.management_schemas import UserStatusUpdate
from operations_app.auth.management_schemas import PasswordChange
from operations_app.auth.management_schemas import PasswordReset
from operations_app.auth.management_schemas import SecurityAuditRead
from operations_app.auth.management_schemas import ManagementResponse

from operations_app.auth.services import AccountConflictError
from operations_app.auth.services import AccountValidationError
from operations_app.auth.services import AuthenticationError

from operations_app.auth.management import PermissionDeniedError
from operations_app.auth.management import UserNotFoundError

from operations_app.auth.management import list_managed_users
from operations_app.auth.management import get_managed_user
from operations_app.auth.management import create_managed_user
from operations_app.auth.management import change_user_status
from operations_app.auth.management import change_own_password
from operations_app.auth.management import reset_managed_password
from operations_app.auth.management import list_audit_logs


router = APIRouter(
    prefix="/api/v1/management",
    tags=["User Management"]
)


admin_required = require_roles(
    UserRole.SUPER_ADMIN,
    UserRole.COMPANY_ADMIN
)


def validate_payload(schema, payload):

    try:

        return schema.model_validate(
            payload
        )

    except ValidationError as error:

        fields = []

        for item in error.errors(
            include_input=False,
            include_context=False,
            include_url=False
        ):

            field = ".".join(
                str(value)
                for value in item["loc"]
            )

            fields.append(field)

        raise HTTPException(
            status_code=422,
            detail={
                "message": "Invalid account information",
                "fields": fields
            }
        )


def execute_operation(
    operation,
    *args,
    **kwargs
):

    try:

        return operation(
            *args,
            **kwargs
        )

    except PermissionDeniedError as error:

        raise HTTPException(
            status_code=403,
            detail=str(error)
        )

    except UserNotFoundError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except AccountConflictError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    except AuthenticationError as error:

        raise HTTPException(
            status_code=401,
            detail=str(error)
        )

    except (
        AccountValidationError,
        ValueError
    ) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.get(
    "/users",
    response_model=list[UserRead]
)
def users(
    limit: int = Query(
        default=100,
        ge=1,
        le=200
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    actor: User = Depends(admin_required),
    db: Session = Depends(get_db)
):

    return execute_operation(
        list_managed_users,
        db,
        actor,
        limit,
        offset
    )


@router.post(
    "/users",
    response_model=UserRead,
    status_code=201
)
def add_user(
    payload: dict,
    actor: User = Depends(admin_required),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        ManagedUserCreate,
        payload
    )

    return execute_operation(
        create_managed_user,
        db,
        actor,
        data
    )


@router.get(
    "/users/{user_id}",
    response_model=UserRead
)
def user_details(
    user_id: UUID,
    actor: User = Depends(admin_required),
    db: Session = Depends(get_db)
):

    return execute_operation(
        get_managed_user,
        db,
        actor,
        user_id
    )


@router.patch(
    "/users/{user_id}/status",
    response_model=UserRead
)
def update_status(
    user_id: UUID,
    payload: dict,
    actor: User = Depends(admin_required),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        UserStatusUpdate,
        payload
    )

    return execute_operation(
        change_user_status,
        db,
        actor,
        user_id,
        data.is_active
    )


@router.post(
    "/change-password",
    response_model=ManagementResponse
)
def change_password(
    payload: dict,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    data = validate_payload(
        PasswordChange,
        payload
    )

    execute_operation(
        change_own_password,
        db,
        actor,
        data.current_password,
        data.new_password
    )

    return ManagementResponse(
        message=(
            "Password changed successfully. "
            "Please sign in again."
        )
    )


@router.post(
    "/users/{user_id}/reset-password",
    response_model=ManagementResponse
)
def reset_password(
    user_id: UUID,
    payload: dict,
    actor: User = Depends(admin_required),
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

    return ManagementResponse(
        message="Password reset successfully"
    )


@router.get(
    "/audit-logs",
    response_model=list[SecurityAuditRead]
)
def audit_logs(
    limit: int = Query(
        default=100,
        ge=1,
        le=200
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    actor: User = Depends(admin_required),
    db: Session = Depends(get_db)
):

    return execute_operation(
        list_audit_logs,
        db,
        actor,
        limit,
        offset
    )