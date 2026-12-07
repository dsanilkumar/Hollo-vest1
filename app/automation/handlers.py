from uuid import UUID

from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings

from app.automation.models import AutomationJob

from app.automation.queue import PROCESS_ENQUIRY

from app.customer.models import Customer, Enquiry

from app.customer.services.requirement_service import (
    analyze_customer_enquiry
)

from app.customer.services.recommendation_service import (
    create_customer_recommendation
)

from app.communications.consent_service import (
    has_communication_consent
)

from app.communications.services import (
    prepare_whatsapp_message
)


def prepare_automatic_communication(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
):

    if not settings.whatsapp_auto_prepare:

        return

    if settings.whatsapp_provider != "simulation":

        return

    if settings.app_env not in {
        "development",
        "testing"
    }:

        return

    if not has_communication_consent(
        db,
        customer.id,
        "whatsapp"
    ):

        return

    try:

        prepare_whatsapp_message(
            db=db,
            customer=customer,
            enquiry_id=enquiry_id
        )

    except HTTPException as error:

        if error.status_code not in {
            403,
            404,
            409,
            503
        }:

            raise

        db.rollback()


def process_enquiry(
    db: Session,
    organization_id: UUID,
    enquiry_id: UUID
) -> str:

    record = db.execute(

        select(Enquiry, Customer)

        .join(
            Customer,
            Enquiry.customer_id == Customer.id
        )

        .where(
            Enquiry.id == enquiry_id,
            Customer.organization_id == organization_id
        )

    ).first()

    if record is None:

        return "cancelled"

    enquiry, customer = record

    if not customer.is_active:

        return "cancelled"

    if enquiry.status in {
        "closed",
        "converted"
    }:

        return "cancelled"

    analyze_customer_enquiry(
        db=db,
        customer=customer,
        enquiry_id=enquiry.id
    )

    db.refresh(enquiry)

    db.refresh(customer)

    if (
        not customer.is_active
        or enquiry.status in {
            "closed",
            "converted"
        }
    ):

        return "cancelled"

    recommendation = create_customer_recommendation(
        db=db,
        customer=customer,
        enquiry_id=enquiry.id
    )

    if settings.staff_approval_required and customer.source in {'company_csv', 'company_manual'}:
        from sqlalchemy import update
        db.execute(update(Enquiry).where(Enquiry.id == enquiry_id, Enquiry.status.in_(['new','analyzing','matched','follow_up']))
            .values(status='matched' if recommendation.status == 'matched' else 'follow_up'))
    if not settings.staff_approval_required:
        prepare_automatic_communication(db=db, customer=customer, enquiry_id=enquiry.id)
        from app.journey.services import enroll_follow_up
        enroll_follow_up(db, customer, enquiry.id)
    db.commit()

    return "completed"


def execute_job(
    db: Session,
    job: AutomationJob
) -> str:

    if job.job_type == PROCESS_ENQUIRY:

        return process_enquiry(
            db=db,
            organization_id=job.organization_id,
            enquiry_id=job.enquiry_id
        )

    raise ValueError(
        "Unsupported automation job type"
    )