from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import (
    get_current_session,
    get_current_user,
    require_request_header,
    require_roles
)
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    SESSION_COOKIE,
    create_session,
    hash_password,
    verify_password
)
from app.customer.models import Customer
from app.customer.schemas.auth import (
    CustomerProfileResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse
)
from app.shared.models import (
    AuthSession,
    User,
    UserRole
)

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"]
)

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    dependencies=[Depends(require_request_header)]
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    existing_user = db.scalar(
        select(User).where(
            User.organization_id == settings.organization_id,
            User.email == payload.email
        )
    )

    existing_customer = db.scalar(
        select(Customer).where(
            Customer.organization_id == settings.organization_id,
            Customer.phone == payload.phone
        )
    )

    if existing_user or existing_customer:
        raise HTTPException(
            status_code=409,
            detail="Unable to register with these details"
        )

    user = User(
        organization_id=settings.organization_id,
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.CUSTOMER.value
    )

    try:
        db.add(user)
        db.flush()

        customer = Customer(
            organization_id=settings.organization_id,
            user_id=user.id,
            full_name=payload.full_name,
            phone=payload.phone,
            email=payload.email,
            source="website"
        )

        db.add(customer)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to register with these details"
        )

    db.refresh(user)

    response.headers["Cache-Control"] = "no-store"

    return user

@router.post(
    "/login",
    response_model=UserResponse,
    dependencies=[Depends(require_request_header)]
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    user = db.scalar(
        select(User).where(
            User.organization_id == settings.organization_id,
            User.email == payload.email
        )
    )

    stored_hash = (
        user.password_hash
        if user
        else DUMMY_PASSWORD_HASH
    )

    valid_password = verify_password(
        payload.password,
        stored_hash
    )

    if (
        user is None
        or not valid_password
        or not user.is_active
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_session(db, user)

    db.commit()

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=settings.session_expiry_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/"
    )

    response.headers["Cache-Control"] = "no-store"

    return user

@router.get(
    "/me",
    response_model=UserResponse
)
def current_account(
    response: Response,
    user: User = Depends(get_current_user)
):
    response.headers["Cache-Control"] = "no-store"

    return user

@router.get(
    "/customer-profile",
    response_model=CustomerProfileResponse
)
def customer_profile(
    response: Response,
    user: User = Depends(
        require_roles(UserRole.CUSTOMER)
    ),
    db: Session = Depends(get_db)
):
    customer = db.scalar(
        select(Customer).where(
            Customer.user_id == user.id,
            Customer.organization_id == user.organization_id,
            Customer.is_active.is_(True)
        )
    )

    if customer is None:
        raise HTTPException(
            status_code=404,
            detail="Customer profile not found"
        )

    response.headers["Cache-Control"] = "no-store"

    return customer

@router.post(
    "/logout",
    dependencies=[Depends(require_request_header)]
)
def logout(
    response: Response,
    session: AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db)
):
    session.revoked_at = datetime.now(timezone.utc)

    db.commit()

    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict"
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "message": "Logged out successfully"
    }