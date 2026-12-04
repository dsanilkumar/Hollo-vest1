import json

from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response
)

from fastapi.responses import PlainTextResponse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field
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

from app.communications.incoming_service import (
    simulate_customer_message,
    get_incoming_history
)

from app.communications.webhook_security import (
    webhook_is_configured,
    verify_webhook_token,
    verify_webhook_signature
)

from app.communications.webhook_service import (
    process_webhook_payload
)


class IncomingMessageRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    content: str = Field(
        min_length=1,
        max_length=4096
    )

    message_id: UUID


class IncomingMessageResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    enquiry_id: UUID | None

    channel: str

    provider: str

    content: str

    classification: str

    requires_review: bool

    is_simulated: bool

    received_at: datetime


class IncomingHistoryResponse(BaseModel):

    enquiry_id: UUID

    items: list[IncomingMessageResponse]


router = APIRouter(

    prefix="/api/v1/customer/enquiries",

    tags=["Incoming Communications"]

)


webhook_router = APIRouter(

    prefix="/api/v1/webhooks",

    tags=["Communication Webhooks"]

)


@router.post(

    "/{enquiry_id}/whatsapp/simulate-incoming",

    response_model=IncomingMessageResponse,

    dependencies=[
        Depends(require_request_header)
    ]

)
def simulate_incoming_message(

    enquiry_id: UUID,

    payload: IncomingMessageRequest,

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

    message = simulate_customer_message(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id,

        content=payload.content,

        message_id=payload.message_id

    )

    response.headers["Cache-Control"] = "no-store"

    return message


@router.get(

    "/{enquiry_id}/incoming-communications",

    response_model=IncomingHistoryResponse

)
def incoming_communication_history(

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

    items = get_incoming_history(

        db,

        customer,

        enquiry_id

    )

    response.headers["Cache-Control"] = "no-store"

    return IncomingHistoryResponse(

        enquiry_id=enquiry_id,

        items=items

    )


@webhook_router.get(
    "/whatsapp"
)
def verify_whatsapp_webhook(

    mode: str = Query(
        default="",
        alias="hub.mode"
    ),

    token: str = Query(
        default="",
        alias="hub.verify_token"
    ),

    challenge: str = Query(
        default="",
        alias="hub.challenge"
    )

):

    if not webhook_is_configured():

        raise HTTPException(
            status_code=503,
            detail="Webhook is disabled"
        )

    if (
        mode != "subscribe"
        or not verify_webhook_token(token)
        or not challenge
        or len(challenge) > 256
    ):

        raise HTTPException(
            status_code=403,
            detail="Webhook verification failed"
        )

    return PlainTextResponse(
        challenge
    )


@webhook_router.post(
    "/whatsapp"
)
async def receive_whatsapp_webhook(

    request: Request,

    signature: str = Header(
        default="",
        alias="X-Hub-Signature-256"
    ),

    db: Session = Depends(get_db)

):

    if not webhook_is_configured():

        raise HTTPException(
            status_code=503,
            detail="Webhook is disabled"
        )

    body = bytearray()

    async for chunk in request.stream():

        body.extend(chunk)

        if len(body) > 1024 * 1024:

            raise HTTPException(
                status_code=413,
                detail="Webhook payload is too large"
            )

    raw_body = bytes(body)

    if not verify_webhook_signature(

        raw_body,

        signature

    ):

        raise HTTPException(
            status_code=403,
            detail="Invalid webhook signature"
        )

    try:

        payload = json.loads(raw_body)

    except (ValueError, UnicodeDecodeError):

        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload"
        )

    if not isinstance(payload, dict):

        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload"
        )

    result = process_webhook_payload(

        db,

        payload

    )

    return {

        "received": True,

        **result

    }