import os
from uuid import UUID

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Query
from fastapi import Request

from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse

from sqlalchemy.orm import Session

from operations_app.core.config import get_settings
from operations_app.core.database import get_db

from operations_app.auth.models import User

from operations_app.auth.browser import COOKIE_NAME
from operations_app.auth.browser import templates
from operations_app.auth.browser import no_cache
from operations_app.auth.browser import get_browser_user
from operations_app.auth.browser import verify_request_origin

from operations_app.auth.management import change_own_password

from operations_app.auth.management_schemas import PasswordChange

from operations_app.auth.management_router import validate_payload
from operations_app.auth.management_router import execute_operation

from operations_app.operations.company_router import (
    require_browser_admin
)

from operations_app.auth.security_service import (
    ADMIN_ROLES,
    get_security_statistics,
    get_security_events,
    get_account_information,
    revoke_personal_session,
    revoke_personal_sessions
)


router = APIRouter(
    tags=["Security Center"]
)

settings = get_settings()


def require_browser_account(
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

    return user


def security_response(content):

    return no_cache(
        JSONResponse(
            content=content
        )
    )


def signout_response(content):

    response = JSONResponse(
        content={
            **content,
            "redirect": "/login"
        }
    )

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=(
            settings.app_env == "production" or os.getenv("COOKIE_SECURE", "false").lower() == "true"
        ),
        samesite="lax"
    )

    return no_cache(response)


def render_security_page(
    request: Request,
    db: Session,
    mode: str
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

    is_admin = user.role in ADMIN_ROLES

    if mode == "security" and not is_admin:

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    response = templates.TemplateResponse(
        request=request,
        name="security.html",
        context={
            "app_name": settings.app_name,
            "user": user,
            "role_name": (
                user.role.replace("_", " ").title()
            ),
            "is_admin": is_admin,
            "mode": mode
        }
    )

    return no_cache(response)


@router.get(
    "/dashboard/security",
    include_in_schema=False
)
def security_page(
    request: Request,
    db: Session = Depends(get_db)
):

    return render_security_page(
        request,
        db,
        "security"
    )


@router.get(
    "/dashboard/account",
    include_in_schema=False
)
def account_page(
    request: Request,
    db: Session = Depends(get_db)
):

    return render_security_page(
        request,
        db,
        "account"
    )


@router.get(
    "/api/v1/browser/security/statistics"
)
def security_statistics(
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_operation(
        get_security_statistics,
        db,
        actor
    )

    return security_response(result)


@router.get(
    "/api/v1/browser/security/events"
)
def security_events(
    action: str | None = Query(
        default=None,
        max_length=60
    ),
    outcome: str | None = Query(
        default=None,
        pattern="^(success|failed)$"
    ),
    days: int = Query(
        default=7,
        ge=1,
        le=90
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100
    ),
    offset: int = Query(
        default=0,
        ge=0,
        le=100000
    ),
    actor: User = Depends(
        require_browser_admin
    ),
    db: Session = Depends(get_db)
):

    result = execute_operation(
        get_security_events,
        db,
        actor,
        action,
        outcome,
        days,
        limit,
        offset
    )

    return security_response(result)


@router.get(
    "/api/v1/browser/account"
)
def account_information(
    request: Request,
    actor: User = Depends(
        require_browser_account
    ),
    db: Session = Depends(get_db)
):

    token = request.cookies.get(
        COOKIE_NAME
    )

    result = get_account_information(
        db,
        actor,
        token
    )

    return security_response(result)


@router.post(
    "/api/v1/browser/account/change-password",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def account_change_password(
    payload: dict,
    actor: User = Depends(
        require_browser_account
    ),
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

    return signout_response({
        "message": (
            "Password changed successfully. "
            "Please sign in again."
        )
    })


@router.post(
    "/api/v1/browser/account/sessions/revoke-all",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def account_revoke_all(
    actor: User = Depends(
        require_browser_account
    ),
    db: Session = Depends(get_db)
):

    result = execute_operation(
        revoke_personal_sessions,
        db,
        actor
    )

    return signout_response(result)


@router.delete(
    "/api/v1/browser/account/sessions/{session_id}",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def account_revoke_session(
    session_id: UUID,
    request: Request,
    actor: User = Depends(
        require_browser_account
    ),
    db: Session = Depends(get_db)
):

    token = request.cookies.get(
        COOKIE_NAME
    )

    result = execute_operation(
        revoke_personal_session,
        db,
        actor,
        session_id,
        token
    )

    if result["current_session_revoked"]:

        return signout_response(result)

    return security_response(result)