from decimal import Decimal
from uuid import UUID

import pytest

from pydantic import ValidationError

from app.core.config import settings

from app.customer.ai.fallback import (
    extract_local
)

from app.customer.ai.provider import (
    AIProviderError
)

from app.customer.ai.requirement_engine import (
    analyze_requirement
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)

from app.customer.models import Enquiry

from test_enquiries import (
    db,
    client,
    account,
    enquiry_payload,
    create_account,
    submit_enquiry,
    HEADERS,
    PREFIX
)


@pytest.fixture(autouse=True)
def local_provider(monkeypatch):

    monkeypatch.setattr(
        settings,
        "ai_provider",
        "local"
    )


def test_real_estate_extraction():

    result = extract_local(
        "I want to buy a 1500 sqft residential plot "
        "in Indiranagar Bengaluru within 1.2 crore "
        "and within two months."
    )

    assert result.service_type == "real_estate"

    assert result.intent == "purchase"

    assert result.city == "Bengaluru"

    assert result.location == "Indiranagar"

    assert result.property_type == "residential plot"

    assert result.budget_max == Decimal("12000000")

    assert result.area_sqft == Decimal("1500")

    assert result.timeline_days == 60


def test_interior_requirement():

    result = extract_local(
        "I need interior design for a 3BHK apartment "
        "of 1800 sqft in Hyderabad with 15 lakh budget."
    )

    assert result.service_type == "interiors"

    assert result.bedrooms == 3

    assert result.area_sqft == Decimal("1800")

    assert result.budget_max == Decimal("1500000")


def test_construction_requirement():

    result = extract_local(
        "I want to construct a residential house "
        "in Kurnool within 85 lakh."
    )

    assert result.service_type == "construction"

    assert result.intent == "build"

    assert result.city == "Kurnool"

    assert result.budget_max == Decimal("8500000")


def test_budget_range():

    result = extract_local(
        "I want a plot with a budget "
        "of 80 lakh to 1 crore."
    )

    assert result.budget_min == Decimal("8000000")

    assert result.budget_max == Decimal("10000000")


def test_square_yard_conversion():

    result = extract_local(
        "I need a 200 square yards plot."
    )

    assert result.area_sqft == Decimal("1800")


def test_acre_conversion():

    result = extract_local(
        "I want to purchase 1 acre of land."
    )

    assert result.area_sqft == Decimal("43560")


def test_missing_information():

    result = analyze_requirement(
        "I want to buy a plot."
    )

    assert "city" in result.missing_fields

    assert "budget" in result.missing_fields

    assert "area_sqft" in result.missing_fields

    assert len(result.follow_up_questions) > 0


def test_unknown_city_not_invented():

    result = extract_local(
        "I want to purchase a residential plot."
    )

    assert result.city is None

    assert result.location is None


def test_invalid_budget_rejected():

    with pytest.raises(ValidationError):

        ExtractedRequirement(
            budget_min=Decimal("10000000"),
            budget_max=Decimal("5000000")
        )


def test_mocked_ai_provider():

    class MockProvider:

        def extract(
            self,
            requirement_text,
            service_hint=None
        ):

            return {
                "service_type": "real_estate",
                "city": "Bengaluru",
                "budget_max": 12000000,
                "area_sqft": 1500
            }

    result = analyze_requirement(
        "I need a 1500 sqft residential property in Bengaluru within 1.2 crore.",
        provider=MockProvider()
    )

    assert result.provider == "groq"

    assert result.fallback_used is False

    assert result.requirements.city == "Bengaluru"


def test_provider_failure_uses_fallback():

    class FailedProvider:

        def extract(
            self,
            requirement_text,
            service_hint=None
        ):

            raise AIProviderError(
                "Simulated network failure"
            )

    result = analyze_requirement(
        "I want a plot in Bengaluru within 80 lakh.",
        provider=FailedProvider()
    )

    assert result.provider == "local"

    assert result.fallback_used is True

    assert result.requirements.city == "Bengaluru"

    assert (
        result.requirements.budget_max
        == Decimal("8000000")
    )


def test_invalid_ai_response_uses_fallback():

    class InvalidProvider:

        def extract(
            self,
            requirement_text,
            service_hint=None
        ):

            return {
                "budget_max": -100,
                "service_type": "invalid_service"
            }

    result = analyze_requirement(
        "I need a plot within 50 lakh.",
        provider=InvalidProvider()
    )

    assert result.provider == "local"

    assert result.fallback_used is True

    assert (
        result.requirements.budget_max
        == Decimal("5000000")
    )


def test_analyze_saved_enquiry(
    client,
    db,
    account,
    enquiry_payload
):

    created = submit_enquiry(
        client,
        enquiry_payload
    )

    assert created.status_code == 201

    enquiry_id = created.json()["id"]

    response = client.post(
        f"{PREFIX}/{enquiry_id}/analyze",
        headers=HEADERS
    )

    assert response.status_code == 200

    result = response.json()

    assert result["provider"] == "local"

    assert result["requirements"]["city"] == "Bengaluru"

    assert Decimal(
        result["requirements"]["budget_max"]
    ) == Decimal("12000000")

    enquiry = db.get(
        Enquiry,
        UUID(enquiry_id)
    )

    assert enquiry.city == "Bengaluru"

    assert enquiry.budget_max == Decimal("12000000")

    assert (
        enquiry.extracted_requirements["analysis_completed"]
        is True
    )


def test_saved_analysis_is_reused(
    client,
    account,
    enquiry_payload,
    monkeypatch
):

    created = submit_enquiry(
        client,
        enquiry_payload
    )

    assert created.status_code == 201

    enquiry_id = created.json()["id"]

    first = client.post(
        f"{PREFIX}/{enquiry_id}/analyze",
        headers=HEADERS
    )

    assert first.status_code == 200

    def unexpected_analysis(*args, **kwargs):

        pytest.fail(
            "Saved analysis should be reused"
        )

    monkeypatch.setattr(
        "app.customer.services.requirement_service.analyze_requirement",
        unexpected_analysis
    )

    second = client.post(
        f"{PREFIX}/{enquiry_id}/analyze",
        headers=HEADERS
    )

    assert second.status_code == 200

    assert first.json() == second.json()

    saved = client.get(
        f"{PREFIX}/{enquiry_id}/analysis"
    )

    assert saved.status_code == 200

    assert saved.json() == first.json()


def test_analysis_requires_authentication(client):

    from uuid import uuid4

    response = client.post(
        f"{PREFIX}/{uuid4()}/analyze",
        headers=HEADERS
    )

    assert response.status_code == 401


def test_analysis_customer_isolation(
    client,
    account,
    enquiry_payload
):

    created = submit_enquiry(
        client,
        enquiry_payload
    )

    assert created.status_code == 201

    enquiry_id = created.json()["id"]

    assert client.post(
        f"{PREFIX}/{enquiry_id}/analyze",
        headers=HEADERS
    ).status_code == 200

    create_account(client)

    response = client.post(
        f"{PREFIX}/{enquiry_id}/analyze",
        headers=HEADERS
    )

    assert response.status_code == 404

    response = client.get(
        f"{PREFIX}/{enquiry_id}/analysis"
    )

    assert response.status_code == 404