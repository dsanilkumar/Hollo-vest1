from uuid import UUID, uuid4

from fastapi import HTTPException

from sqlalchemy import select

from sqlalchemy.dialects.postgresql import insert

from sqlalchemy.orm import Session

from app.core.config import settings

from app.customer.models import (
    Customer,
    Enquiry
)

from app.communications.models import (
    IncomingCommunication
)

from app.communications.consent_service import (
    lock_customer,
    record_communication_preference
)

from app.communications.response_classifier import (
    classify_customer_response
)


def record_incoming_message(
    db: Session,
    customer: Customer,
    enquiry_id: UUID | None,
    content: str,
    provider: str,
    external_message_id: str,
    is_simulated: bool
) -> IncomingCommunication:

    if (
        customer.organization_id
        != settings.organization_id
    ):

        raise HTTPException(
            status_code=404,
            detail="Customer not found"
        )

    customer = lock_customer(
        db,
        customer.id
    )

    if enquiry_id is not None:

        enquiry = db.scalar(

            select(Enquiry)

            .where(
                Enquiry.id == enquiry_id,
                Enquiry.customer_id == customer.id
            )

        )

        if enquiry is None:

            raise HTTPException(
                status_code=404,
                detail="Enquiry not found"
            )

    content = content.strip()

    if not content or len(content) > 4096:

        raise HTTPException(
            status_code=422,
            detail="Invalid message content"
        )

    if (
        not external_message_id
        or len(external_message_id) > 255
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid external message identifier"
        )

    result = classify_customer_response(
        content
    )

    statement = insert(

        IncomingCommunication

    ).values(

        id=uuid4(),

        organization_id=customer.organization_id,

        customer_id=customer.id,

        enquiry_id=enquiry_id,

        channel="whatsapp",

        provider=provider,

        external_message_id=external_message_id,

        content=content,

        classification=result.classification,

        requires_review=result.requires_review,

        is_simulated=is_simulated

    ).on_conflict_do_nothing(

        constraint="uq_incoming_provider_message"

    ).returning(

        IncomingCommunication.id

    )

    inserted_id = db.scalar(statement)

    if inserted_id is None:

        existing = db.scalar(

            select(IncomingCommunication)

            .where(

                IncomingCommunication.organization_id
                == customer.organization_id,

                IncomingCommunication.customer_id
                == customer.id,

                IncomingCommunication.provider
                == provider,

                IncomingCommunication.external_message_id
                == external_message_id

            )

        )

        if existing is None:

            raise HTTPException(
                status_code=409,
                detail="Message identifier conflict"
            )

        if (
            existing.content != content
            or existing.enquiry_id != enquiry_id
        ):

            raise HTTPException(
                status_code=409,
                detail="Message identifier already used"
            )

        return existing

    if result.classification == "opt_out":

        record_communication_preference(

            db=db,

            customer_id=customer.id,

            channel="whatsapp",

            granted=False,

            source=(
                "whatsapp_simulation"
                if is_simulated
                else "whatsapp_webhook"
            )

        )

    from app.journey.services import record_signal

    record_signal(db, customer, enquiry_id, result.classification, provider, is_simulated)
    db.flush()

    return db.get(
        IncomingCommunication,
        inserted_id
    )


def simulate_customer_message(
    db: Session,
    customer: Customer,
    enquiry_id: UUID,
    content: str,
    message_id: UUID
) -> IncomingCommunication:

    if settings.app_env not in {
        "development",
        "testing"
    }:

        raise HTTPException(
            status_code=503,
            detail="Incoming simulation is disabled"
        )

    if settings.whatsapp_provider != "simulation":

        raise HTTPException(
            status_code=503,
            detail="Simulation provider is disabled"
        )

    try:

        message = record_incoming_message(

            db=db,

            customer=customer,

            enquiry_id=enquiry_id,

            content=content,

            provider="simulation",

            external_message_id=(
                f"simulation-{message_id}"
            ),

            is_simulated=True

        )

        db.commit()

        db.refresh(message)

        return message

    except Exception:

        db.rollback()

        raise


def get_incoming_history(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> list[IncomingCommunication]:

    enquiry = db.scalar(

        select(Enquiry)

        .where(
            Enquiry.id == enquiry_id,
            Enquiry.customer_id == customer.id
        )

    )

    if enquiry is None:

        raise HTTPException(
            status_code=404,
            detail="Enquiry not found"
        )

    return list(

        db.scalars(

            select(IncomingCommunication)

            .where(

                IncomingCommunication.organization_id
                == customer.organization_id,

                IncomingCommunication.customer_id
                == customer.id,

                IncomingCommunication.enquiry_id
                == enquiry_id

            )

            .order_by(

                IncomingCommunication.received_at.desc(),

                IncomingCommunication.id.desc()

            )

            .limit(50)

        ).all()

    )