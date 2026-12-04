from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    require_request_header,
    require_roles
)

from app.customer.schemas.requirement import (
    RequirementAnalysisResponse
)

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.customer.services.enquiry_service import (
    get_enquiry
)

from app.customer.services.requirement_service import (
    analyze_customer_enquiry
)

from app.shared.models import (
    User,
    UserRole
)


router = APIRouter(
    prefix="/api/v1/customer/enquiries",
    tags=["AI Requirement Analysis"]
)


@router.post(
    "/{enquiry_id}/analyze",
    response_model=RequirementAnalysisResponse,
    dependencies=[
        Depends(require_request_header)
    ]
)
def analyze_enquiry(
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

    result = analyze_customer_enquiry(
        db,
        customer,
        enquiry_id
    )

    response.headers["Cache-Control"] = "no-store"

    return result


@router.get(
    "/{enquiry_id}/analysis",
    response_model=RequirementAnalysisResponse
)
def get_saved_analysis(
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

    extracted = (
        enquiry.extracted_requirements or {}
    )

    analysis = extracted.get("analysis")

    if not analysis:

        raise HTTPException(
            status_code=404,
            detail="Requirement analysis not available"
        )

    response.headers["Cache-Control"] = "no-store"

    return {
        "enquiry_id": enquiry.id,
        **analysis
    }