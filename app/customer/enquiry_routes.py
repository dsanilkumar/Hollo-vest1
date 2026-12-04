from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    require_request_header,
    require_roles
)

from app.customer.schemas.enquiry import (
    EnquiryCreate,
    EnquiryResponse,
    EnquiryListResponse
)

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.customer.services.enquiry_service import (
    create_enquiry,
    list_enquiries,
    get_enquiry
)

from app.shared.models import User, UserRole


router = APIRouter(
    prefix="/api/v1/customer/enquiries",
    tags=["Customer Enquiries"]
)


@router.post(
    "",
    response_model=EnquiryResponse,
    status_code=201,
    dependencies=[
        Depends(require_request_header)
    ]
)
def submit_enquiry(
    payload: EnquiryCreate,
    response: Response,
    user: User = Depends(
        require_roles(UserRole.CUSTOMER)
    ),
    db: Session = Depends(get_db)
):

    customer = get_customer_for_user(
        db,
        user
    )

    enquiry = create_enquiry(
        db,
        customer,
        payload
    )

    response.headers["Cache-Control"] = "no-store"

    return enquiry


@router.get(
    "",
    response_model=EnquiryListResponse
)
def customer_enquiries(
    response: Response,
    limit: int = Query(
        default=20,
        ge=1,
        le=100
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    user: User = Depends(
        require_roles(UserRole.CUSTOMER)
    ),
    db: Session = Depends(get_db)
):

    customer = get_customer_for_user(
        db,
        user
    )

    enquiries, total = list_enquiries(
        db,
        customer,
        limit,
        offset
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "items": enquiries,
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get(
    "/{enquiry_id}",
    response_model=EnquiryResponse
)
def enquiry_details(
    enquiry_id: UUID,
    response: Response,
    user: User = Depends(
        require_roles(UserRole.CUSTOMER)
    ),
    db: Session = Depends(get_db)
):

    customer = get_customer_for_user(
        db,
        user
    )

    enquiry = get_enquiry(
        db,
        customer,
        enquiry_id
    )

    if enquiry is None:
        raise HTTPException(
            status_code=404,
            detail="Enquiry not found"
        )

    response.headers["Cache-Control"] = "no-store"

    return enquiry