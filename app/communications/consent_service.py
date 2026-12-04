from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from app.customer.models import (
    Customer,
    Consent
)

from app.communications.models import (
    CommunicationDispatch
)

from app.communications.schemas import (
    ConsentResponse
)

CONSENT_PURPOSE = "enquiry_follow_up"

POLICY_VERSION = "1.0"

ALLOWED_CHANNELS = {
    "whatsapp",
    "phone",
    "email"
}

def lock_customer(
    db: Session,
    customer_id: UUID
) -> Customer:

    customer = db.scalar(

        select(Customer)

        .where(
            Customer.id == customer_id
        )

        .with_for_update()

        .execution_options(
            populate_existing=True
        )

    )

    if customer is None:

        raise ValueError(
            "Customer not found"
        )

    return customer

def latest_consent(
    db: Session,
    customer_id: UUID,
    channel: str
) -> Consent | None:

    return db.scalar(

        select(Consent)

        .where(

            Consent.customer_id == customer_id,

            Consent.channel == channel,

            Consent.purpose == CONSENT_PURPOSE

        )

        .order_by(

            Consent.recorded_at.desc(),

            Consent.id.desc()

        )

        .limit(1)

    )

def has_communication_consent(
    db: Session,
    customer_id: UUID,
    channel: str
) -> bool:

    consent = latest_consent(

        db,

        customer_id,

        channel

    )

    return (

        consent is not None

        and consent.status == "granted"

    )

def get_communication_preferences(
    db: Session,
    customer_id: UUID
) -> ConsentResponse:

    return ConsentResponse(

        whatsapp=has_communication_consent(

            db,

            customer_id,

            "whatsapp"

        ),

        phone=has_communication_consent(

            db,

            customer_id,

            "phone"

        ),

        email=has_communication_consent(

            db,

            customer_id,

            "email"

        )

    )

def record_communication_preference(
    db: Session,
    customer_id: UUID,
    channel: str,
    granted: bool,
    source: str = "customer_preferences"
) -> Consent:

    if channel not in ALLOWED_CHANNELS:

        raise ValueError(
            "Unsupported communication channel"
        )

    lock_customer(
        db,
        customer_id
    )

    status = (

        "granted"

        if granted

        else "revoked"

    )

    consent = Consent(

        customer_id=customer_id,

        channel=channel,

        purpose=CONSENT_PURPOSE,

        status=status,

        source=source,

        evidence=(

            f"Communication permission explicitly {status} "

            f"for channel {channel}"

        ),

        policy_version=POLICY_VERSION,

        recorded_at=func.clock_timestamp()

    )

    db.add(consent)

    db.flush()

    if not granted:

        db.execute(

            update(CommunicationDispatch)

            .where(

                CommunicationDispatch.customer_id == customer_id,

                CommunicationDispatch.channel == channel,

                CommunicationDispatch.status == "pending"

            )

            .values(

                status="cancelled",

                processed_at=func.clock_timestamp(),

                last_error="Communication permission withdrawn"

            )

        )

        from app.journey.services import on_consent_withdrawal
        on_consent_withdrawal(db, customer_id, channel)

    return consent

def update_communication_preference(
    db: Session,
    customer_id: UUID,
    channel: str,
    granted: bool
) -> ConsentResponse:

    try:

        record_communication_preference(

            db=db,

            customer_id=customer_id,

            channel=channel,

            granted=granted

        )

        preferences = get_communication_preferences(

            db,

            customer_id

        )

        db.commit()

        return preferences

    except Exception:

        db.rollback()

        raise