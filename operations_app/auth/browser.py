import os

from pathlib import Path

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Request

from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse

from fastapi.templating import Jinja2Templates

from pydantic import ValidationError

from sqlalchemy.orm import Session

from operations_app.core.config import get_settings
from operations_app.core.database import get_db
from operations_app.core.security import utc_now

from operations_app.auth.schemas import LoginRequest

from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import logout_user
from operations_app.auth.services import get_authenticated_user

from operations_app.auth.login_protection import protected_login
from operations_app.auth.login_protection import LoginRateLimitError

from operations_app.operations.dashboard import get_dashboard_data


BASE_DIR = Path(__file__).resolve().parents[1]

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

router = APIRouter(
    tags=["Browser Authentication"]
)

COOKIE_NAME = "hollo_staff_session"

settings = get_settings()


def verify_request_origin(request: Request):

    allowed_origin = os.getenv(
        "IVORY_BROWSER_ORIGIN",
        "http://127.0.0.1:8000"
        if settings.app_env != "production"
        else ""
    ).rstrip("/")

    if (
        settings.app_env == "production"
        and not allowed_origin.startswith("https://")
    ):

        raise HTTPException(
            status_code=503,
            detail="Browser origin is not configured"
        )

    origin = request.headers.get("origin")

    allowed_origins = {allowed_origin} if allowed_origin else set()

    if os.getenv("RENDER"):
        for key in ("RENDER_EXTERNAL_URL", "HOLLO_PUBLIC_ORIGIN"):
            value = os.getenv(key, "").strip().rstrip("/")
            if value:
                allowed_origins.add(value)

    if not origin or origin not in allowed_origins:

        raise HTTPException(
            status_code=403,
            detail="Request origin is not allowed"
        )


def get_browser_user(
    request: Request,
    db: Session
):

    token = request.cookies.get(
        COOKIE_NAME
    )

    if not token:

        return None

    try:

        return get_authenticated_user(
            db,
            token
        )

    except AuthenticationError:

        return None


def no_cache(response):

    response.headers["Cache-Control"] = "no-store"

    return response


@router.get(
    "/login",
    include_in_schema=False
)
def login_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = get_browser_user(
        request,
        db
    )

    if user is not None:

        return no_cache(
            RedirectResponse(
                url="/dashboard",
                status_code=303
            )
        )

    response = templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "app_name": settings.app_name
        }
    )

    return no_cache(response)


@router.post(
    "/api/v1/browser/login",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def browser_login(
    request: Request,
    payload: dict,
    db: Session = Depends(get_db)
):

    try:

        data = LoginRequest.model_validate(
            payload
        )

    except ValidationError:

        raise HTTPException(
            status_code=422,
            detail="Enter a valid email and password"
        )

    ip_address = (
        request.client.host
        if request.client is not None
        else "unknown"
    )

    try:

        result = protected_login(
            db,
            str(data.email),
            data.password,
            ip_address
        )

    except LoginRateLimitError as error:

        raise HTTPException(
            status_code=429,
            detail=(
                "Too many login attempts. "
                "Please try again later."
            ),
            headers={
                "Retry-After": str(
                    error.retry_after
                ),
                "Cache-Control": "no-store"
            }
        )

    except AuthenticationError:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={
                "Cache-Control": "no-store"
            }
        )

    previous_token = request.cookies.get(
        COOKIE_NAME
    )

    if previous_token:

        logout_user(
            db,
            previous_token
        )

    remaining_seconds = max(
        0,
        int(
            (
                result.expires_at - utc_now()
            ).total_seconds()
        )
    )

    response = JSONResponse(
        content={
            "message": "Login successful",
            "redirect": "/dashboard"
        }
    )

    response.set_cookie(
        key=COOKIE_NAME,
        value=result.access_token,
        httponly=True,
        secure=(
            settings.app_env == "production" or os.getenv("COOKIE_SECURE", "false").lower() == "true"
        ),
        samesite="lax",
        max_age=remaining_seconds,
        path="/"
    )

    return no_cache(response)


@router.get(
    "/dashboard",
    include_in_schema=False
)
def dashboard_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = get_browser_user(
        request,
        db
    )

    if user is None:

        response = RedirectResponse(
            url="/login",
            status_code=303
        )

        response.delete_cookie(
            COOKIE_NAME,
            path="/",
            httponly=True,
            secure=(
                settings.app_env == "production" or os.getenv("COOKIE_SECURE", "false").lower() == "true"
            ),
            samesite="lax"
        )

        return no_cache(response)

    dashboard = get_dashboard_data(
        db,
        user
    )
    from app.core.config import settings as customer_settings
    summary_org = str(customer_settings.organization_id) if customer_settings.integration_enabled and (user.role == "super_admin" or user.organization_id == customer_settings.organization_id) else ""

    response = templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "app_name": settings.app_name,
            "user": user,
            "role_name": (
                user.role.replace("_", " ").title()
            ),
            "dashboard": dashboard,
            "summary_org": summary_org
        }
    )

    return no_cache(response)


@router.get(
    "/api/v1/browser/dashboard"
)
def dashboard_information(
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

    data = get_dashboard_data(
        db,
        user
    )

    return no_cache(
        JSONResponse(
            content=data
        )
    )


@router.post(
    "/api/v1/browser/logout",
    dependencies=[
        Depends(verify_request_origin)
    ]
)
def browser_logout(
    request: Request,
    db: Session = Depends(get_db)
):

    token = request.cookies.get(
        COOKIE_NAME
    )

    if token:

        logout_user(
            db,
            token
        )

    response = JSONResponse(
        content={
            "message": "Logged out successfully",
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