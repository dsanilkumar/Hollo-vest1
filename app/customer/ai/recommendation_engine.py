from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.customer.schemas.matching import MatchingResponse

from app.customer.schemas.requirement import (
    ExtractedRequirement
)


@dataclass
class GeneratedRecommendation:

    message: str

    property_ids: list[UUID]

    follow_up_questions: list[str]


SERVICE_NAMES = {

    "real_estate": "real estate",

    "interiors": "interior design",

    "construction": "construction",

    "renovation": "renovation",

    "architecture": "architecture",

    "consultation": "consultation"

}


QUESTION_MAP = {

    "service_type":
        "Which service are you interested in?",

    "city":
        "Which city are you interested in?",

    "intent":
        "Are you looking to purchase or rent a property?",

    "property_type":
        "What type of property are you looking for?",

    "budget_max":
        "What is your maximum budget?",

    "monthly_rental_budget":
        "What is your maximum monthly rental budget?",

    "location":
        "Which locality would you prefer?",

    "area_sqft":
        "What is your approximate required area?",

    "timeline_days":
        "When are you planning to proceed?"

}


def format_inr(value: Decimal) -> str:

    amount = f"{value:.2f}"

    whole, fractional = amount.split(".")

    if len(whole) > 3:

        last_three = whole[-3:]

        remaining = whole[:-3]

        groups = []

        while remaining:

            groups.insert(
                0,
                remaining[-2:]
            )

            remaining = remaining[:-2]

        whole = ",".join(
            groups + [last_three]
        )

    if fractional == "00":

        return f"₹{whole}"

    return f"₹{whole}.{fractional}"


def format_area(value: Decimal) -> str:

    return f"{value:f}".rstrip("0").rstrip(".") if (
        "." in f"{value:f}"
    ) else f"{value:f}"


def summarize_requirement(
    requirements: ExtractedRequirement
) -> str:

    parts = []

    service = SERVICE_NAMES.get(
        requirements.service_type,
        "property or service"
    )

    parts.append(service)

    if requirements.property_type:

        parts.append(
            f"property type: {requirements.property_type}"
        )

    if requirements.intent:

        parts.append(
            f"intent: {requirements.intent}"
        )

    if requirements.city:

        parts.append(
            f"city: {requirements.city}"
        )

    if requirements.location:

        parts.append(
            f"preferred locality: {requirements.location}"
        )

    if requirements.area_sqft is not None:

        parts.append(
            "required area: "
            + format_area(requirements.area_sqft)
            + " sqft"
        )

    if requirements.budget_min is not None:

        parts.append(
            f"minimum budget: {format_inr(requirements.budget_min)}"
        )

    if requirements.budget_max is not None:

        parts.append(
            f"maximum budget: {format_inr(requirements.budget_max)}"
        )

    if requirements.timeline_days is not None:
        parts.append(f"target timeline: {requirements.timeline_days} days")
    if requirements.bedrooms is not None:
        parts.append(f"bedrooms: {requirements.bedrooms}")
    return "; ".join(parts)


def generate_recommendation(
    customer_name: str,
    requirements: ExtractedRequirement,
    matching: MatchingResponse,
    max_properties: int = 3
) -> GeneratedRecommendation:

    name = " ".join(
        customer_name.split()
    )

    greeting = (
        f"Hello {name},"
        if name
        else "Hello,"
    )

    lines = [
        greeting
    ]

    if matching.is_demo:

        lines.extend([
            "",
            "DEVELOPMENT PREVIEW",
            "All inventory records, prices and availability "
            "in this recommendation are fictional."
        ])

    lines.extend([

        "",

        "Thank you for sharing your requirements "
        "with Hollovest.",

        "",

        "Your requirement summary:",

        summarize_requirement(
            requirements
        )

    ])

    property_ids = []

    questions = []
    is_service = requirements.service_type not in (None, "real_estate")

    if matching.status == "matched":

        selected = matching.matches[
            :max_properties
        ]

        lines.extend([

            "",

            f"We identified {matching.total_matches} "
            "potential options based on the current "
            "matching criteria.",

            "",

            "Potential service packages (not final quotations):" if is_service else "Recommended options:"

        ])

        for number, match in enumerate(
            selected,
            start=1
        ):

            property = match.property

            property_ids.append(
                property.id
            )

            price = format_inr(
                property.price
            )

            if property.price_basis == "monthly":

                price += " per month"

            lines.extend([

                "",

                f"{number}. {property.title}",

                f"Location: {property.location}, {property.city}",

                f"Price: {price}",

                f"Area: {format_area(property.area_sqft)} sqft",

                f"Suitability score: {match.score}/100",

                "Matching reasons:"

            ])

            for reason in match.reasons:

                lines.append(
                    f"- {reason}"
                )

            if match.considerations:

                lines.append(
                    "Considerations:"
                )

                for consideration in match.considerations:

                    lines.append(
                        f"- {consideration}"
                    )

        if matching.is_demo:

            lines.extend([

                "",

                "These sample properties cannot be "
                "booked or purchased through this preview."

            ])

        else:

            lines.extend([

                "",

                "Our team can help confirm current "
                "availability, pricing and your remaining "
                "preferences before you proceed."

            ])

    elif matching.status == "no_matches":

        lines.extend([

            "",

            ("No verified service packages currently satisfy your mandatory criteria." if is_service else "No properties currently satisfy all your mandatory matching criteria."),

            "We will not recommend options outside your specified requirements without your approval."

        ])

        questions.append(

            "Would you consider changing your preferred "
            "locality, area or budget?"

        )

    elif matching.status == "insufficient_information":

        lines.extend([

            "",

            "We need a few more details before "
            "identifying suitable properties."

        ])

        for field in matching.missing_fields:

            question = QUESTION_MAP.get(
                field,
                f"Could you clarify your {field.replace('_', ' ')}?"
            )

            if question not in questions:

                questions.append(question)

    elif matching.status == "unsupported_service":

        lines.extend([

            "",

            "Your service requirement has been recorded.",

            "Automated matching for this service "
            "is not currently available."

        ])

        from app.customer.ai.service_guidance import service_questions
        questions.extend(service_questions(requirements.service_type) or ["Could you share the scope of your project?"])

    else:

        lines.extend([

            "",

            "Inventory information is currently unavailable.",

            "We cannot confirm property options at this time."

        ])

    if is_service:
        from app.customer.ai.service_guidance import service_questions
        questions.extend(q for q in service_questions(requirements.service_type) if q not in questions)

    if questions:

        lines.extend([
            "",
            "Additional information required:"
        ])

        for question in questions:

            lines.append(
                f"- {question}"
            )

    lines.extend([

        "",

        "Regards,",

        "Hollovest Assistant"

    ])

    return GeneratedRecommendation(

        message="\n".join(lines),

        property_ids=property_ids,

        follow_up_questions=questions

    )