from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
    Response
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    require_roles
)

from app.customer.schemas.matching import (
    MatchingResponse
)

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.customer.services.matching_service import (
    find_customer_matches
)

from app.shared.models import (
    User,
    UserRole
)

router = APIRouter(

    prefix="/api/v1/customer/enquiries",

    tags=["Inventory Matching"]

)

@router.get(

    "/{enquiry_id}/matches",

    response_model=MatchingResponse

)
def get_matches(

    enquiry_id: UUID,

    response: Response,

    limit: int = Query(
        default=10,
        ge=1,
        le=50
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

    result = find_customer_matches(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id,

        limit=limit

    )

    response.headers["Cache-Control"] = "no-store"

    return result