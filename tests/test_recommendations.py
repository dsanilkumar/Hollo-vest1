from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from sqlalchemy import select

from app.core.config import settings

from app.customer.models import (
    Enquiry,
    Conversation,
    Message
)

from app.customer.ai.recommendation_engine import (
    format_inr,
    generate_recommendation
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)

from app.customer.schemas.matching import (
    MatchingResponse
)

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

from test_matching import (
    create_analyzed_enquiry
)


@pytest.fixture(autouse=True)
def configure_test_settings(monkeypatch):

    monkeypatch.setattr(
        settings,
        "ai_provider",
        "local"
    )

    monkeypatch.setattr(
        settings,
        "app_env",
        "testing"
    )


@pytest.fixture
def analyzed_enquiry(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["requirement_text"] = (

        "I want to buy a 1500 sqft residential plot "

        "in Indiranagar Bengaluru within 1.2 crore."

    )

    return create_analyzed_enquiry(

        client,

        enquiry_payload

    )


def recommendation_url(enquiry_id):

    return f"{PREFIX}/{enquiry_id}/recommendations"


def test_indian_currency_formatting():

    assert format_inr(
        Decimal("12000000")
    ) == "₹1,20,00,000"

    assert format_inr(
        Decimal("1500000")
    ) == "₹15,00,000"

    assert format_inr(
        Decimal("25000")
    ) == "₹25,000"


def test_missing_information_questions():

    requirements = ExtractedRequirement(

        service_type="real_estate"

    )

    matching = MatchingResponse(

        enquiry_id=uuid4(),

        source="demo",

        is_demo=True,

        status="insufficient_information",

        total_candidates=0,

        total_matches=0,

        missing_fields=[
            "city",
            "budget_max"
        ],

        message="More information required"

    )

    result = generate_recommendation(

        customer_name="Test Customer",

        requirements=requirements,

        matching=matching

    )

    assert len(
        result.follow_up_questions
    ) == 2

    assert result.property_ids == []

    assert "maximum budget" in result.message


def test_no_matching_properties():

    requirements = ExtractedRequirement(

        service_type="real_estate",

        city="Bengaluru",

        budget_max=Decimal("100000")

    )

    matching = MatchingResponse(

        enquiry_id=uuid4(),

        source="demo",

        is_demo=True,

        status="no_matches",

        total_candidates=11,

        total_matches=0,

        message="No matches found"

    )

    result = generate_recommendation(

        customer_name="Test Customer",

        requirements=requirements,

        matching=matching

    )

    assert result.property_ids == []

    assert "No properties currently satisfy" in result.message


def test_generate_recommendation(
    client,
    analyzed_enquiry
):

    response = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "matched"

    assert result["is_demo"] is True

    assert result["source"] == "demo"

    assert result["generation_method"] == "grounded_template"

    assert len(
        result["recommended_property_ids"]
    ) == 3

    assert "DEVELOPMENT PREVIEW" in result["message"]

    assert "₹1,10,00,000" in result["message"]

    assert "Indiranagar" in result["message"]

    assert "fictional" in result["message"]


def test_recommendation_saved_to_database(
    client,
    db,
    analyzed_enquiry
):

    response = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert response.status_code == 200

    result = response.json()

    message = db.get(

        Message,

        UUID(result["message_id"])

    )

    assert message is not None

    assert message.direction == "outgoing"

    assert message.sender_type == "assistant"

    assert message.provider == "recommendation_engine"

    assert message.delivery_status == "recorded"

    assert message.content == result["message"]

    conversation = db.get(

        Conversation,

        message.conversation_id

    )

    assert conversation.enquiry_id == UUID(
        analyzed_enquiry
    )


def test_duplicate_recommendation_reused(
    client,
    analyzed_enquiry
):

    first = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    second = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert (

        first.json()["message_id"]

        == second.json()["message_id"]

    )

    history = client.get(

        recommendation_url(
            analyzed_enquiry
        )

    )

    assert history.status_code == 200

    assert len(
        history.json()["items"]
    ) == 1


def test_recommendation_history(
    client,
    analyzed_enquiry
):

    generated = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert generated.status_code == 200

    response = client.get(

        recommendation_url(
            analyzed_enquiry
        )

    )

    assert response.status_code == 200

    result = response.json()

    assert result["enquiry_id"] == analyzed_enquiry

    assert len(result["items"]) == 1

    assert (

        result["items"][0]["message"]

        == generated.json()["message"]

    )


def test_recommendation_requires_analysis(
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

    response = client.post(

        recommendation_url(enquiry_id),

        headers=HEADERS

    )

    assert response.status_code == 409


def test_recommendation_customer_isolation(
    client,
    analyzed_enquiry
):

    generated = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert generated.status_code == 200

    create_account(client)

    response = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert response.status_code == 404

    history = client.get(

        recommendation_url(
            analyzed_enquiry
        )

    )

    assert history.status_code == 404


def test_recommendation_requires_authentication(
    client
):

    enquiry_id = uuid4()

    response = client.post(

        recommendation_url(enquiry_id),

        headers=HEADERS

    )

    assert response.status_code == 401

    history = client.get(

        recommendation_url(enquiry_id)

    )

    assert history.status_code == 401


def test_recommendation_requires_security_header(
    client,
    analyzed_enquiry
):

    response = client.post(

        recommendation_url(
            analyzed_enquiry
        )

    )

    assert response.status_code == 403


def test_demo_does_not_change_enquiry_status(
    client,
    db,
    analyzed_enquiry
):

    response = client.post(

        recommendation_url(
            analyzed_enquiry
        ),

        headers=HEADERS

    )

    assert response.status_code == 200

    enquiry = db.get(

        Enquiry,

        UUID(analyzed_enquiry)

    )

    assert enquiry.status == "new"