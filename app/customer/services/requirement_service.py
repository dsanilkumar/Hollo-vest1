from uuid import UUID

from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.contracts import EnquiryStatus

from app.customer.models import (
    Customer,
    Enquiry
)

from app.customer.ai.requirement_engine import (
    analyze_requirement
)


def analyze_customer_enquiry(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
):

    enquiry = db.scalar(
        select(Enquiry).where(
            Enquiry.id == enquiry_id,
            Enquiry.customer_id == customer.id
        )
    )

    if enquiry is None:

        raise HTTPException(
            status_code=404,
            detail="Enquiry not found"
        )

    existing = enquiry.extracted_requirements or {}

    saved_analysis = existing.get("analysis")

    if saved_analysis:

        return {
            "enquiry_id": enquiry.id,
            **saved_analysis
        }

    if enquiry.status != EnquiryStatus.NEW.value:

        raise HTTPException(
            status_code=409,
            detail="This enquiry cannot be analyzed in its current state"
        )

    result = analyze_requirement(
        enquiry.requirement_text,
        enquiry.service_type
    )

    requirements = result.requirements

    locked_enquiry = db.scalar(
        select(Enquiry)
        .where(
            Enquiry.id == enquiry_id,
            Enquiry.customer_id == customer.id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    if locked_enquiry is None:

        raise HTTPException(
            status_code=404,
            detail="Enquiry not found"
        )

    existing = (
        locked_enquiry.extracted_requirements or {}
    )

    saved_analysis = existing.get("analysis")

    if saved_analysis:

        return {
            "enquiry_id": locked_enquiry.id,
            **saved_analysis
        }

    if locked_enquiry.status != EnquiryStatus.NEW.value:

        raise HTTPException(
            status_code=409,
            detail="Enquiry status changed during analysis"
        )

    analysis = {
        "provider": result.provider,

        "fallback_used": result.fallback_used,

        "requirements": requirements.model_dump(
            mode="json"
        ),

        "missing_fields": result.missing_fields,

        "follow_up_questions": result.follow_up_questions
    }

    try:

        locked_enquiry.service_type = (
            requirements.service_type.value
            if requirements.service_type
            else None
        )

        locked_enquiry.city = requirements.city

        locked_enquiry.location = requirements.location

        locked_enquiry.budget_min = requirements.budget_min

        locked_enquiry.budget_max = requirements.budget_max

        locked_enquiry.area_sqft = requirements.area_sqft

        locked_enquiry.timeline_days = requirements.timeline_days

        locked_enquiry.extracted_requirements = {
            **existing,
            "analysis": analysis,
            "analysis_completed": True
        }

        db.commit()

        return {
            "enquiry_id": enquiry_id,
            **analysis
        }

    except Exception:

        db.rollback()

        raise