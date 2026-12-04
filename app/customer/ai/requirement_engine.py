from dataclasses import dataclass

from pydantic import ValidationError

from app.core.config import settings
from app.core.contracts import ServiceType

from app.customer.ai.fallback import (
    extract_local
)

from app.customer.ai.provider import (
    GroqProvider,
    AIProviderError,
    RequirementProvider
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)


@dataclass
class AnalysisResult:
    requirements: ExtractedRequirement
    provider: str
    fallback_used: bool
    missing_fields: list[str]
    follow_up_questions: list[str]


def identify_missing_information(
    requirements: ExtractedRequirement
):

    missing = []
    questions = []

    def add_question(field, question):

        missing.append(field)
        questions.append(question)

    service = requirements.service_type

    if service is None:

        add_question(
            "service_type",
            "Are you looking for a property, interiors, construction or another service?"
        )

    if requirements.city is None:

        add_question(
            "city",
            "Which city is your preferred location?"
        )

    if (
        requirements.budget_min is None
        and requirements.budget_max is None
    ):

        add_question(
            "budget",
            "What is your approximate budget?"
        )

    if service == ServiceType.REAL_ESTATE:

        if requirements.intent is None:

            add_question(
                "intent",
                "Are you planning to purchase or rent a property?"
            )

        if requirements.property_type is None:

            add_question(
                "property_type",
                "Are you looking for land, an apartment, a villa or another property type?"
            )

        if requirements.location is None:

            add_question(
                "location",
                "Do you have a preferred locality or area?"
            )

    if service in {
        ServiceType.REAL_ESTATE,
        ServiceType.INTERIORS,
        ServiceType.CONSTRUCTION,
        ServiceType.RENOVATION,
        ServiceType.ARCHITECTURE
    }:

        if requirements.area_sqft is None:

            add_question(
                "area_sqft",
                "What is the approximate required area?"
            )

    if requirements.timeline_days is None:

        add_question(
            "timeline_days",
            "When are you planning to proceed?"
        )

    return missing, questions


def analyze_requirement(
    requirement_text: str,
    service_hint: str | None = None,
    provider: RequirementProvider | None = None
) -> AnalysisResult:

    fallback_used = False

    provider_name = "local"

    use_external = (
        settings.ai_provider == "groq"
        or provider is not None
    )

    if use_external:

        active_provider = (
            provider
            if provider is not None
            else GroqProvider()
        )

        try:

            raw_result = active_provider.extract(
                requirement_text,
                service_hint
            )

            requirements = (
                ExtractedRequirement.model_validate(
                    raw_result
                )
            )

            provider_name = "groq"

        except (
            AIProviderError,
            ValidationError
        ):

            requirements = extract_local(
                requirement_text,
                service_hint
            )

            fallback_used = True

    else:

        requirements = extract_local(
            requirement_text,
            service_hint
        )

    if service_hint is not None:

        requirements.service_type = ServiceType(
            service_hint
        )

    missing, questions = identify_missing_information(
        requirements
    )

    return AnalysisResult(
        requirements=requirements,
        provider=provider_name,
        fallback_used=fallback_used,
        missing_fields=missing,
        follow_up_questions=questions
    )