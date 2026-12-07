import re
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from app.customer.schemas.matching import (
    InventoryItem,
    MatchResult
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)

def normalize(value: str | None) -> str:

    return " ".join(
        (value or "").lower().split()
    )

def normalize_city(value: str | None) -> str:

    city = normalize(value)

    aliases = {
        "bangalore": "bengaluru",
        "benagluru": "bengaluru",
        "bangaluru": "bengaluru",
        "ananthapur": "anantapur",
        "mysore": "mysuru"
    }

    return aliases.get(city, city)

def normalize_locality(value: str | None) -> str:
    locality = normalize(value)
    return {"indranagr": "indiranagar", "indranagar": "indiranagar"}.get(locality, locality)


def normalize_property_type(
    value: str | None
) -> str:

    property_type = normalize(value)

    aliases = {
        "flat": "apartment",
        "house": "independent house",
        "residential land": "residential plot",
        "commercial land": "commercial plot",
        "land": "plot"
    }

    return aliases.get(
        property_type,
        property_type
    )

def verified_inventory_property_type(property_type, title):
    if normalize(property_type) != 'plot':
        return property_type
    title = normalize(title)
    kinds = [kind for kind in ('residential', 'commercial') if re.search(r"\b" + kind + r"\s+(?:plot|land)\b", title)]
    return kinds[0] + ' plot' if len(kinds) == 1 else property_type


def property_type_matches(
    requested: str | None,
    available: str
) -> bool:

    requested_type = normalize_property_type(
        requested
    )

    available_type = normalize_property_type(
        available
    )

    if requested_type == "plot":

        return available_type in {
            "plot",
            "residential plot",
            "commercial plot"
        }

    return requested_type == available_type

def missing_matching_fields(
    requirements: ExtractedRequirement
) -> list[str]:

    missing = []

    if requirements.service_type is None:

        missing.append("service_type")

    if not requirements.city:

        missing.append("city")

    if requirements.intent not in {
        "purchase",
        "rent"
    }:

        missing.append("intent")

    if not requirements.property_type:

        missing.append("property_type")

    if requirements.budget_max is None:

        missing.append("budget_max")

    return missing

def evaluate_property(
    requirements: ExtractedRequirement,
    item: InventoryItem,
    organization_id: UUID
) -> MatchResult | None:

    if missing_matching_fields(requirements):

        return None

    if item.organization_id != organization_id:

        return None

    if not item.is_available:

        return None

    if not item.is_verified:

        return None

    if requirements.service_type != item.service_type:

        return None

    if requirements.intent != item.transaction_type:

        return None

    expected_price_basis = (
        "monthly"
        if requirements.intent == "rent"
        else "total"
    )

    if item.price_basis != expected_price_basis:

        return None

    if normalize_city(item.city) != normalize_city(
        requirements.city
    ):

        return None

    if not property_type_matches(
        requirements.property_type,
        item.property_type
    ):

        return None

    if item.price > requirements.budget_max:

        return None

    if (
        requirements.budget_min is not None
        and item.price < requirements.budget_min
    ):

        return None

    if (
        requirements.area_sqft is not None
        and item.area_sqft < requirements.area_sqft
    ):

        return None

    if requirements.bedrooms is not None:

        if item.bedrooms is None:

            return None

        if item.bedrooms < requirements.bedrooms:

            return None

    reasons = []

    considerations = []

    score = Decimal("0")

    possible_score = Decimal("60")

    score += Decimal("25")

    reasons.append(
        "Property price is within the specified budget"
    )

    score += Decimal("20")

    reasons.append(
        "Located in the requested city"
    )

    score += Decimal("15")

    reasons.append(
        "Matches the requested property type"
    )

    if requirements.location:

        possible_score += Decimal("20")

        if normalize_locality(item.location) == normalize_locality(
            requirements.location
        ):

            score += Decimal("20")

            reasons.append(
                "Matches the preferred locality"
            )

        else:

            considerations.append(
                "Located outside the preferred locality"
            )

    if requirements.area_sqft is not None:

        possible_score += Decimal("20")

        area_ratio = (
            requirements.area_sqft
            / item.area_sqft
        )

        score += Decimal("20") * area_ratio

        reasons.append(
            "Meets the minimum area requirement"
        )

        if item.area_sqft > requirements.area_sqft:

            considerations.append(
                "Property is larger than the requested area"
            )

    if requirements.bedrooms is not None:

        reasons.append(
            "Meets the requested bedroom count"
        )

    if requirements.timeline_days is not None:

        considerations.append(
            "Purchase or move-in timeline requires confirmation"
        )

    if requirements.additional_requirements:

        considerations.append(
            "Additional preferences require separate verification"
        )

    final_score = int(

        (
            score
            / possible_score
            * Decimal("100")
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )

    )

    return MatchResult(

        property=item,

        score=final_score,

        reasons=reasons,

        considerations=considerations

    )

def match_inventory(
    requirements: ExtractedRequirement,
    inventory: list[InventoryItem],
    organization_id: UUID,
    limit: int = 10
) -> list[MatchResult]:

    if missing_matching_fields(requirements):

        return []

    results = []

    for item in inventory:

        result = evaluate_property(
            requirements,
            item,
            organization_id
        )

        if result is not None:

            results.append(result)

    results.sort(

        key=lambda result: (

            -result.score,

            result.property.price,

            str(result.property.id)

        )

    )

    return results[:limit]