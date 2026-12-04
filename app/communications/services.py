from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException

from sqlalchemy import select

from sqlalchemy.dialects.postgresql import insert

from sqlalchemy.orm import Session

from app.core.config import settings

from app.customer.models import Customer

from app.customer.services.enquiry_service import (
    get_enquiry
)

from app.communications.models import (
    CommunicationDispatch
)

from app.communications.schemas import (
    DispatchHistoryResponse
)

from app.communications.consent_service import (
    has_communication_consent,
    lock_customer
)

from app.communications.message_templates import (
    build_simulated_message
)

WHATSAPP_ACKNOWLEDGEMENT = (
    "initial_enquiry_acknowledgement"
)

def prepare_whatsapp_message(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> CommunicationDispatch:

    if settings.app_env not in {

        "development",

        "testing"

    }:

        raise HTTPException(

            status_code=503,

            detail="Communication simulation is disabled"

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

    try:

        customer = lock_customer(

            db,

            customer.id

        )

        if not customer.is_active:

            raise HTTPException(

                status_code=403,

                detail="Customer account is inactive"

            )

        if enquiry.status in {

            "closed",

            "converted"

        }:

            raise HTTPException(

                status_code=409,

                detail="Enquiry is no longer active"

            )

        if not has_communication_consent(

            db,

            customer.id,

            "whatsapp"

        ):

            raise HTTPException(

                status_code=403,

                detail="WhatsApp communication permission is required"

            )

        if not customer.phone:

            raise HTTPException(

                status_code=409,

                detail="Customer phone number is unavailable"

            )

        statement = insert(

            CommunicationDispatch

        ).values(

            id=uuid4(),

            organization_id=customer.organization_id,

            customer_id=customer.id,

            enquiry_id=enquiry.id,

            channel="whatsapp",

            purpose=WHATSAPP_ACKNOWLEDGEMENT,

            recipient=customer.phone,

            content=build_simulated_message(

                customer.full_name

            ),

            provider="simulation",

            status="pending",

            scheduled_at=datetime.now(

                timezone.utc

            )

        ).on_conflict_do_nothing(

            constraint=(

                "uq_communication_enquiry_channel_purpose"

            )

        )

        db.execute(statement)

        db.flush()

        dispatch = db.scalar(

            select(CommunicationDispatch)

            .where(

                CommunicationDispatch.enquiry_id == enquiry.id,

                CommunicationDispatch.customer_id == customer.id,

                CommunicationDispatch.organization_id == customer.organization_id,

                CommunicationDispatch.channel == "whatsapp",

                CommunicationDispatch.purpose == WHATSAPP_ACKNOWLEDGEMENT

            )

        )

        if dispatch is None:

            raise HTTPException(

                status_code=409,

                detail="Communication record could not be created"

            )

        db.commit()

        db.refresh(dispatch)

        return dispatch

    except Exception:

        db.rollback()

        raise

def get_communication_history(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> DispatchHistoryResponse:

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

    dispatches = db.scalars(

        select(CommunicationDispatch)

        .where(

            CommunicationDispatch.enquiry_id == enquiry_id,

            CommunicationDispatch.customer_id == customer.id,

            CommunicationDispatch.organization_id == customer.organization_id

        )

        .order_by(

            CommunicationDispatch.created_at.desc(),

            CommunicationDispatch.id.desc()

        )

        .limit(50)

    ).all()

    return DispatchHistoryResponse(

        enquiry_id=enquiry_id,

        items=dispatches

    )