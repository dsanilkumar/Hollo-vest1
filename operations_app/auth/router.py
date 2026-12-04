from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from fastapi import Request
from fastapi import Response

from sqlalchemy.orm import Session

from operations_app.core.database import get_db

from operations_app.auth.models import User
from operations_app.auth.roles import UserRole

from operations_app.auth.schemas import LoginRequest
from operations_app.auth.schemas import LoginResponse
from operations_app.auth.schemas import LogoutResponse
from operations_app.auth.schemas import UserRead

from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import logout_user

from operations_app.auth.login_protection import protected_login
from operations_app.auth.login_protection import LoginRateLimitError

from operations_app.auth.dependencies import get_access_token
from operations_app.auth.dependencies import get_current_user
from operations_app.auth.dependencies import require_roles


router = APIRouter(
    prefix="/api/v1/staff-auth",
    tags=["Authentication"]
)


@router.post(
    "/login",
    response_model=LoginResponse
)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):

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
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store"
            }
        )

    response.headers["Cache-Control"] = "no-store"

    return LoginResponse(
        access_token=result.access_token,
        expires_at=result.expires_at,
        user=UserRead.model_validate(
            result.user
        )
    )


@router.get(
    "/me",
    response_model=UserRead
)
def current_account(
    response: Response,
    user: User = Depends(get_current_user)
):

    response.headers["Cache-Control"] = "no-store"

    return user


@router.post(
    "/logout",
    response_model=LogoutResponse
)
def logout(
    token: str = Depends(get_access_token),
    db: Session = Depends(get_db)
):

    logout_user(
        db,
        token
    )

    return LogoutResponse(
        message="Logged out successfully"
    )


@router.get("/admin-access")
def admin_access(
    user: User = Depends(
        require_roles(
            UserRole.SUPER_ADMIN,
            UserRole.COMPANY_ADMIN
        )
    )
):

    return {
        "status": "authorized",
        "role": user.role,
        "message": "Administrator access granted"
    }