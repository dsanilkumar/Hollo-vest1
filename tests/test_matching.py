from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.config import settings

from app.customer.ai.fallback import (
    extract_local
)

from app.customer.ai.matching_engine import (
    match_inventory
)

from app.customer.inventory.demo_inventory import (
    DemoInventoryProvider
)

from app.customer.inventory.provider import (
    InventoryUnavailableError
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
def requirements():

    return extract_local(

        "I want to buy a 1500 sqft residential plot "

        "in Indiranagar Bengaluru within 1.2 crore."

    )


@pytest.fixture
def inventory():

    return DemoInventoryProvider().list_properties(
        settings.organization_id
    )


def find_matches(requirements, inventory):

    return match_inventory(

        requirements,

        inventory,

        settings.organization_id

    )


def test_property_ranking(
    requirements,
    inventory
):

    results = find_matches(
        requirements,
        inventory
    )

    assert len(results) == 3

    assert results[0].score == 100

    assert results[1].score == 99

    assert results[2].score == 80

    assert (
        results[0].property.location
        == "Indiranagar"
    )


def test_budget_filter(
    requirements,
    inventory
):

    requirements.budget_max = Decimal(
        "10000000"
    )

    results = find_matches(
        requirements,
        inventory
    )

    assert len(results) == 1

    assert all(

        result.property.price
        <= requirements.budget_max

        for result in results

    )


def test_area_filter(
    requirements,
    inventory
):

    requirements.area_sqft = Decimal(
        "1600"
    )

    results = find_matches(
        requirements,
        inventory
    )

    assert len(results) == 1

    assert (
        results[0].property.area_sqft
        == Decimal("1600")
    )


def test_city_filter(
    requirements,
    inventory
):

    requirements.city = "Hyderabad"

    results = find_matches(
        requirements,
        inventory
    )

    assert len(results) == 1

    assert all(

        result.property.city == "Hyderabad"

        for result in results

    )


def test_unavailable_property_excluded(
    requirements,
    inventory
):

    unavailable = inventory[0].model_copy(

        update={
            "is_available": False
        }

    )

    results = find_matches(
        requirements,
        [unavailable]
    )

    assert results == []


def test_unverified_property_excluded(
    requirements,
    inventory
):

    unverified = inventory[0].model_copy(

        update={
            "is_verified": False
        }

    )

    results = find_matches(
        requirements,
        [unverified]
    )

    assert results == []


def test_inventory_organization_isolation(
    requirements,
    inventory
):

    other_organization_property = inventory[0].model_copy(

        update={
            "organization_id": uuid4()
        }

    )

    results = find_matches(

        requirements,

        [other_organization_property]

    )

    assert results == []


def test_property_type_filter(
    requirements,
    inventory
):

    requirements.property_type = "apartment"

    results = find_matches(
        requirements,
        inventory
    )

    assert len(results) == 1

    assert all(

        result.property.property_type == "apartment"

        for result in results

    )


def test_incomplete_requirement(
    requirements,
    inventory
):

    requirements.budget_max = None

    results = find_matches(
        requirements,
        inventory
    )

    assert results == []


def create_analyzed_enquiry(
    client,
    enquiry_payload
):

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    enquiry_id = response.json()["id"]

    analysis = client.post(

        f"{PREFIX}/{enquiry_id}/analyze",

        headers=HEADERS

    )

    assert analysis.status_code == 200

    return enquiry_id


def test_matching_api(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["requirement_text"] = (

        "I want to buy a 1500 sqft residential plot "

        "in Indiranagar Bengaluru within 1.2 crore."

    )

    enquiry_id = create_analyzed_enquiry(

        client,

        enquiry_payload

    )

    response = client.get(

        f"{PREFIX}/{enquiry_id}/matches"

    )

    assert response.status_code == 200

    result = response.json()

    assert result["is_demo"] is True

    assert result["source"] == "demo"

    assert result["status"] == "matched"

    assert result["total_matches"] == 3

    assert len(result["matches"]) == 3

    assert result["matches"][0]["score"] == 100


def test_matching_requires_analysis(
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

    response = client.get(

        f"{PREFIX}/{enquiry_id}/matches"

    )

    assert response.status_code == 409


def test_matching_customer_isolation(
    client,
    account,
    enquiry_payload
):

    enquiry_id = create_analyzed_enquiry(

        client,

        enquiry_payload

    )

    create_account(client)

    response = client.get(

        f"{PREFIX}/{enquiry_id}/matches"

    )

    assert response.status_code == 404


def test_unsupported_service(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["service_type"] = "interiors"

    enquiry_payload["requirement_text"] = (

        "I need interior design for a 3BHK "

        "apartment in Hyderabad within 15 lakh."

    )

    enquiry_id = create_analyzed_enquiry(

        client,

        enquiry_payload

    )

    response = client.get(

        f"{PREFIX}/{enquiry_id}/matches"

    )

    assert response.status_code == 200

    assert (

        response.json()["status"]

        == "unsupported_service"

    )


def test_demo_inventory_disabled_in_production(
    monkeypatch
):

    monkeypatch.setattr(

        settings,

        "app_env",

        "production"

    )

    with pytest.raises(
        InventoryUnavailableError
    ):

        DemoInventoryProvider().list_properties(
            settings.organization_id
        )