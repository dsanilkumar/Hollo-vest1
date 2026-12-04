from uuid import UUID

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Request

from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse

from sqlalchemy.orm import Session

from operations_app.core.config import get_settings
from operations_app.core.database import get_db
from operations_app.core.contracts import ServiceType

from operations_app.auth.models import User

from operations_app.auth.browser import get_browser_user
from operations_app.auth.browser import verify_request_origin
from operations_app.auth.browser import templates
from operations_app.auth.browser import no_cache

from operations_app.auth.management import PermissionDeniedError

from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate

from operations_app.operations.company_schemas import CompanyUpdate
from operations_app.operations.company_schemas import BranchUpdate
from operations_app.operations.company_schemas import DepartmentUpdate

from operations_app.operations.company_service import (
    CompanyNotFoundError,
    CompanyConflictError,
    ensure_company_admin,
    get_accessible_organizations,
    get_company_information,
    update_company,
    add_company_branch,
    update_company_branch,
    add_company_department,
    update_company_department,
    serialize_company
)


router = APIRouter(
    tags=["Company Management"]
)

settings = get_settings()


def require_browser_admin(
    request: Request,
    db: Session = Depends(get_db)
):

    user = get_browser_user(
        request,
        db
    )

    if user is None:

        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={
                "Cache-Control": "no-store"
            }
        )

    try:

        ensure_company_admin(user)

    except PermissionDeniedError:

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    return user


def execute_company_operation(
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

    except CompanyNotFoundError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except CompanyConflictError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


def company_response(
    content,
    status_code=200
):

    return no_cache(
        JSONResponse(
            content=content,
            status_code=status_code
        )
    )


@router.get(
    "/dashboard/company",
    include_in_schema=False
)
def company_page(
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

    try:

        ensure_company_admin(user)

    except PermissionDeniedError:

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    organizations = (
        get_accessible_organizations(
            db,
            user
        )
    )

    response = templates.TemplateResponse(
        request=request,
        name="company.html",
        context={
            "app_name": settings.app_name,
            "user": user,
            "role_name": (
                user.role.replace("_", " ").title()
            ),
            "organizations": organizations,
            "service_types": [
                service.value
                for service in ServiceType
            ]
        }
    )

    return no_cache(response)


@router.get(
    "/api/v1/browser/company/organizations"
)
def organizations(
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        get_accessible_organizations,
        db,
        actor
    )

    return company_response([
        serialize_company(item)
        for item in result
    ])


@router.get(
    "/api/v1/browser/company/{organization_id}"
)
def company_information(
    organization_id: UUID,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        get_company_information,
        db,
        actor,
        organization_id
    )

    return company_response(result)


@router.patch(
    "/api/v1/browser/company/{organization_id}",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def edit_company(
    organization_id: UUID,
    data: CompanyUpdate,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        update_company,
        db,
        actor,
        organization_id,
        data
    )

    return company_response(result)


@router.post(
    "/api/v1/browser/company/{organization_id}/branches",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def create_branch(
    organization_id: UUID,
    data: BranchCreate,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        add_company_branch,
        db,
        actor,
        organization_id,
        data
    )

    return company_response(
        result,
        status_code=201
    )


@router.patch(
    "/api/v1/browser/company/{organization_id}/branches/{branch_id}",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def edit_branch(
    organization_id: UUID,
    branch_id: UUID,
    data: BranchUpdate,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        update_company_branch,
        db,
        actor,
        organization_id,
        branch_id,
        data
    )

    return company_response(result)


@router.post(
    "/api/v1/browser/company/{organization_id}/departments",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def create_department(
    organization_id: UUID,
    data: DepartmentCreate,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        add_company_department,
        db,
        actor,
        organization_id,
        data
    )

    return company_response(
        result,
        status_code=201
    )


@router.patch(
    "/api/v1/browser/company/{organization_id}/departments/{department_id}",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def edit_department(
    organization_id: UUID,
    department_id: UUID,
    data: DepartmentUpdate,
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_company_operation(
        update_company_department,
        db,
        actor,
        organization_id,
        department_id,
        data
    )

    return company_response(result)