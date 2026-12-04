from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.contracts import (
    CommunicationChannel,
    ConsentStatus,
    EnquiryStatus,
    MessageDirection
)

from app.customer.models import (
    Customer,
    Enquiry,
    Conversation,
    Message,
    Consent
)

from app.customer.schemas.enquiry import EnquiryCreate

from app.automation.queue import enqueue_enquiry_job

from app.communications.consent_service import lock_customer


CONSENT_PURPOSE = "enquiry_follow_up"

CONSENT_POLICY_VERSION = "1.0"


def create_enquiry(
    db: Session,
    customer: Customer,
    payload: EnquiryCreate
) -> Enquiry:

    try:

        customer = lock_customer(
            db,
            customer.id
        )

        enquiry = Enquiry(
            customer_id=customer.id,
            service_type=(
                payload.service_type.value
                if payload.service_type
                else None
            ),
            requirement_text=payload.requirement_text,
            status=EnquiryStatus.NEW.value,
            extracted_requirements={}
        )

        db.add(enquiry)
        db.flush()

        conversation = Conversation(
            customer_id=customer.id,
            enquiry_id=enquiry.id,
            channel=CommunicationChannel.WEBSITE.value,
            status="active"
        )

        db.add(conversation)
        db.flush()

        message = Message(
            conversation_id=conversation.id,
            direction=MessageDirection.INCOMING.value,
            sender_type="customer",
            content=payload.requirement_text,
            delivery_status="recorded"
        )

        db.add(message)

        preferences = payload.communication_preferences

        allowed_channels = {
            CommunicationChannel.WHATSAPP.value:
                preferences.whatsapp,

            CommunicationChannel.PHONE.value:
                preferences.phone,

            CommunicationChannel.EMAIL.value:
                preferences.email
        }

        for channel, granted in allowed_channels.items():

            if granted:

                consent = Consent(
                    customer_id=customer.id,
                    channel=channel,
                    purpose=CONSENT_PURPOSE,
                    status=ConsentStatus.GRANTED.value,
                    source="website_enquiry_form",
                    evidence=(
                        f"Customer selected {channel} "
                        f"follow-up permission while submitting "
                        f"enquiry {enquiry.id}"
                    ),
                    policy_version=CONSENT_POLICY_VERSION,
                    recorded_at=func.clock_timestamp()
                )

                db.add(consent)

        enqueue_enquiry_job(
            db=db,
            organization_id=customer.organization_id,
            enquiry_id=enquiry.id
        )

        db.commit()
        db.refresh(enquiry)

        return enquiry

    except Exception:

        db.rollback()
        raise


def list_enquiries(
    db: Session,
    customer: Customer,
    limit: int = 20,
    offset: int = 0
) -> tuple[list[Enquiry], int]:

    statement = (
        select(Enquiry)
        .where(
            Enquiry.customer_id == customer.id
        )
        .order_by(
            Enquiry.created_at.desc(),
            Enquiry.id.desc()
        )
        .offset(offset)
        .limit(limit)
    )

    enquiries = list(
        db.scalars(statement).all()
    )

    total = db.scalar(
        select(func.count())
        .select_from(Enquiry)
        .where(
            Enquiry.customer_id == customer.id
        )
    )

    return enquiries, total or 0


def get_enquiry(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> Enquiry | None:

    statement = select(Enquiry).where(
        Enquiry.id == enquiry_id,
        Enquiry.customer_id == customer.id
    )

    return db.scalar(statement)