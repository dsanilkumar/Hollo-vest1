import re

from app.core.config import settings

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.customer.ai.matching_engine import (
    match_inventory,
    missing_matching_fields
)

from app.customer.inventory.demo_inventory import (
    DemoInventoryProvider
)

from app.customer.inventory.provider import (
    InventoryProvider,
    InventoryUnavailableError
)

from app.customer.models import Customer

from app.customer.schemas.matching import (
    MatchingResponse
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)

from app.customer.services.enquiry_service import (
    get_enquiry
)

def find_customer_matches(
    db: Session,
    customer: Customer,
    enquiry_id: UUID,
    provider: InventoryProvider | None = None,
    limit: int = 10
) -> MatchingResponse:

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

    if provider is None:
        if settings.inventory_mode == "demo":
            provider = DemoInventoryProvider()
        else:
            from app.integration.inventory import CompanyInventoryProvider
            provider = CompanyInventoryProvider()
    inventory_provider = provider

    source = inventory_provider.source

    analysis = (
        enquiry.extracted_requirements or {}
    ).get("analysis")

    if not analysis:

        raise HTTPException(
            status_code=409,
            detail="Analyze your requirement before searching inventory"
        )

    requirements = (
        ExtractedRequirement.model_validate(
            analysis["requirements"]
        )
    )

    if source == "company" and requirements.service_type not in {None, "real_estate"}:
        from app.integration.inventory import match_service_packages
        return match_service_packages(enquiry.id, customer.organization_id, requirements, inventory_provider, limit)

    if requirements.service_type not in {
        None,
        "real_estate"
    }:

        return MatchingResponse(

            enquiry_id=enquiry.id,

            source=source,

            is_demo=source == "demo",

            status="unsupported_service",

            total_candidates=0,

            total_matches=0,

            message=(
                "Matching for this service will be "
                "available after service inventory integration."
            )

        )

    missing = missing_matching_fields(
        requirements
    )

    if requirements.intent == "rent":

        monthly_budget = re.search(

            r"\b(per month|monthly|a month|each month)\b"
            r"|/\s*(?:month|mo)\b",

            enquiry.requirement_text,

            re.IGNORECASE

        )

        if not monthly_budget:

            missing.append(
                "monthly_rental_budget"
            )

    if missing:

        return MatchingResponse(

            enquiry_id=enquiry.id,

            source=source,

            is_demo=source == "demo",

            status="insufficient_information",

            total_candidates=0,

            total_matches=0,

            missing_fields=missing,

            message=(
                "More information is needed before "
                "suitable properties can be identified."
            )

        )

    try:

        inventory = inventory_provider.list_properties(
            customer.organization_id
        )

    except InventoryUnavailableError:

        return MatchingResponse(

            enquiry_id=enquiry.id,

            source=source,

            is_demo=source == "demo",

            status="unavailable",

            total_candidates=0,

            total_matches=0,

            message=(
                "Company inventory is not currently available."
            )

        )

    inventory = [

        item for item in inventory

        if item.organization_id == customer.organization_id

    ]

    results = match_inventory(

        requirements=requirements,

        inventory=inventory,

        organization_id=customer.organization_id,

        limit=len(inventory)

    )

    if results:

        status = "matched"

        if source == "demo":

            message = (
                "Development matches only. "
                "These are fictional properties."
            )

        else:

            message = (
                "Potential matches found. "
                "Confirm current availability and all preferences."
            )

    else:

        status = "no_matches"

        message = (
            "No properties satisfy the current mandatory criteria."
        )

    return MatchingResponse(

        enquiry_id=enquiry.id,

        source=source,

        is_demo=source == "demo",

        status=status,

        total_candidates=len(inventory),

        total_matches=len(results),

        matches=results[:limit],

        message=message

    )