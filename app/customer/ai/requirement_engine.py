from dataclasses import dataclass
import re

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

    from app.customer.ai.service_guidance import service_questions
    if service and service != ServiceType.REAL_ESTATE:
        questions.extend(service_questions(service.value))

    return missing, questions


def verify_extracted_facts(requirements, requirement_text, service_hint):
    """Flag obvious model inventions; do not replace ambiguous evidence with guesses.

    The local extractor is not a universal language parser. Only reject conflicts
    with its explicit numeric/city evidence or invented cities with no text support.
    """
    local = extract_local(requirement_text, service_hint)
    from app.customer.ai.matching_engine import normalize_city
    if requirements.city:
        if local.city and normalize_city(requirements.city) != normalize_city(local.city):
            raise AIProviderError("Conflicting city in model output")
        if not local.city and not re.search(r"(?<!\w)" + re.escape(requirements.city) + r"(?!\w)", requirement_text, re.IGNORECASE):
            raise AIProviderError("City not grounded in request")
    for field in ('budget_min','budget_max','area_sqft','timeline_days','bedrooms'):
        inferred = getattr(requirements, field)
        explicit = getattr(local, field)
        if inferred is not None and explicit is not None and inferred != explicit:
            raise AIProviderError("Model conflicts with explicit requirement: " + field)

    if (requirements.budget_min is not None or requirements.budget_max is not None) and not re.search(r"\d|₹|\b(?:lakh|lac|crore|thousand|million|hundred|rupees)\b", requirement_text, re.I):
        raise AIProviderError("Budget not grounded in request")
    if requirements.location:
        from app.customer.ai.matching_engine import normalize_locality
        if local.location and normalize_locality(requirements.location) != normalize_locality(local.location):
            raise AIProviderError("Conflicting locality in model output")
        if not local.location and not re.search(r"(?<!\w)" + re.escape(requirements.location) + r"(?!\w)", requirement_text, re.I):
            raise AIProviderError("Locality not grounded in request")
    if requirements.intent and local.intent and requirements.intent != local.intent:
        raise AIProviderError("Conflicting intent in model output")
    if requirements.property_type and local.property_type and local.property_type != "plot":
        from app.customer.ai.matching_engine import normalize_property_type
        if normalize_property_type(requirements.property_type) != normalize_property_type(local.property_type):
            raise AIProviderError("Conflicting property type in model output")
    if local.budget_max is None and local.budget_min is None and (requirements.budget_max is not None or requirements.budget_min is not None):
        if not re.search(r"(?:₹|\brs\.?\s*|\binr\s*)\s*\d|\d[\d,.]*\s*(?:lakh|lac|crore|thousand|rupees)\b", requirement_text, re.I):
            raise AIProviderError("Budget not supported by monetary evidence")
    for field in ('city', 'location', 'intent', 'property_type', 'budget_min', 'budget_max', 'area_sqft', 'timeline_days', 'bedrooms'):
        if getattr(requirements, field) is None and getattr(local, field) is not None:
            setattr(requirements, field, getattr(local, field))
    requirements.additional_requirements = list(dict.fromkeys(requirements.additional_requirements + local.additional_requirements))[:15]
    return ExtractedRequirement.model_validate(requirements.model_dump())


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

            requirements = verify_extracted_facts(requirements, requirement_text, service_hint)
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