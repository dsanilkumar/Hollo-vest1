from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Response
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    require_request_header,
    require_roles
)

from app.shared.models import (
    User,
    UserRole
)

from app.customer.schemas.recommendation import (
    RecommendationResponse,
    RecommendationHistoryResponse
)

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.customer.services.recommendation_service import (
    create_customer_recommendation,
    get_recommendation_history
)


router = APIRouter(

    prefix="/api/v1/customer/enquiries",

    tags=["Personalized Recommendations"]

)


@router.post(

    "/{enquiry_id}/recommendations",

    response_model=RecommendationResponse,

    dependencies=[
        Depends(require_request_header)
    ]

)
def generate_customer_recommendation(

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

    result = create_customer_recommendation(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id

    )

    response.headers["Cache-Control"] = "no-store"

    return result


@router.get(

    "/{enquiry_id}/recommendations",

    response_model=RecommendationHistoryResponse

)
def customer_recommendation_history(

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

    result = get_recommendation_history(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id

    )

    response.headers["Cache-Control"] = "no-store"

    return result