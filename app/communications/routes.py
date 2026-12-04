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

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.communications.schemas import (
    ConsentResponse,
    ConsentUpdate,
    DispatchResponse,
    DispatchHistoryResponse
)

from app.communications.consent_service import (
    get_communication_preferences,
    update_communication_preference
)

from app.communications.services import (
    prepare_whatsapp_message,
    get_communication_history
)

router = APIRouter(

    prefix="/api/v1/customer",

    tags=["Customer Communications"]

)

@router.get(

    "/communication-preferences",

    response_model=ConsentResponse

)
def communication_preferences(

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

    response.headers["Cache-Control"] = "no-store"

    return get_communication_preferences(

        db,

        customer.id

    )

@router.put(

    "/communication-preferences",

    response_model=ConsentResponse,

    dependencies=[

        Depends(require_request_header)

    ]

)
def update_preferences(

    payload: ConsentUpdate,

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

    result = update_communication_preference(

        db=db,

        customer_id=customer.id,

        channel=payload.channel,

        granted=payload.granted

    )

    response.headers["Cache-Control"] = "no-store"

    return result

@router.post(

    "/enquiries/{enquiry_id}/whatsapp/prepare",

    response_model=DispatchResponse,

    dependencies=[

        Depends(require_request_header)

    ]

)
def prepare_whatsapp(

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

    dispatch = prepare_whatsapp_message(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id

    )

    response.headers["Cache-Control"] = "no-store"

    return dispatch

@router.get(

    "/enquiries/{enquiry_id}/communications",

    response_model=DispatchHistoryResponse

)
def communication_history(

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

    result = get_communication_history(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id

    )

    response.headers["Cache-Control"] = "no-store"

    return result