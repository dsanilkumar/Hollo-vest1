from uuid import UUID, uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db

from app.customer.models import (
    Customer,
    Enquiry,
    Conversation,
    Message,
    Consent
)

from app.shared.models import User, UserRole


AUTH_PREFIX = "/api/v1/auth"

PREFIX = "/api/v1/customer/enquiries"

HEADERS = {
    "X-Ivory-Request": "1"
}


@pytest.fixture
def db():

    connection = engine.connect()

    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False
    )

    try:

        yield session

    finally:

        session.close()

        if transaction.is_active:

            transaction.rollback()

        connection.close()


@pytest.fixture
def client(db):

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:

        with TestClient(app) as test_client:

            yield test_client

    finally:

        app.dependency_overrides.pop(
            get_db,
            None
        )


def create_account(client):

    unique_id = uuid4()

    phone_suffix = str(
        unique_id.int % 1000000000
    ).zfill(9)

    payload = {
        "full_name": "Enquiry Test Customer",
        "email": f"enquiry-{unique_id.hex}@example.com",
        "phone": "+918" + phone_suffix,
        "password": "IvoryTestPassword123!"
    }

    registration = client.post(
        f"{AUTH_PREFIX}/register",
        json=payload,
        headers=HEADERS
    )

    assert registration.status_code == 201

    login = client.post(
        f"{AUTH_PREFIX}/login",
        json={
            "email": payload["email"],
            "password": payload["password"]
        },
        headers=HEADERS
    )

    assert login.status_code == 200

    return registration.json()


@pytest.fixture
def account(client):

    return create_account(client)


@pytest.fixture
def enquiry_payload():

    return {
        "service_type": "real_estate",

        "requirement_text": (
            "I want a 1500 sqft residential plot "
            "in Bengaluru within 1.2 crore."
        ),

        "communication_preferences": {
            "whatsapp": True,
            "phone": False,
            "email": True
        }
    }


def submit_enquiry(
    client,
    enquiry_payload
):

    return client.post(
        PREFIX,
        json=enquiry_payload,
        headers=HEADERS
    )


def test_create_enquiry(
    client,
    account,
    enquiry_payload
):

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    result = response.json()

    assert result["id"] is not None

    assert result["status"] == "new"

    assert result["service_type"] == "real_estate"

    assert (
        result["requirement_text"]
        == enquiry_payload["requirement_text"]
    )


def test_enquiry_requires_authentication(
    client,
    enquiry_payload
):

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 401


def test_enquiry_requires_security_header(
    client,
    account,
    enquiry_payload
):

    response = client.post(
        PREFIX,
        json=enquiry_payload
    )

    assert response.status_code == 403


def test_invalid_requirement(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["requirement_text"] = "Plot"

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 422


def test_invalid_service_type(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["service_type"] = "unknown"

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 422


def test_cannot_override_customer(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["customer_id"] = str(uuid4())

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 422


def test_conversation_and_message_created(
    client,
    db,
    account,
    enquiry_payload
):

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    enquiry_id = UUID(
        response.json()["id"]
    )

    enquiry = db.get(
        Enquiry,
        enquiry_id
    )

    conversation = db.scalar(
        select(Conversation).where(
            Conversation.enquiry_id == enquiry.id
        )
    )

    assert conversation is not None

    assert conversation.channel == "website"

    assert conversation.customer_id == enquiry.customer_id

    message = db.scalar(
        select(Message).where(
            Message.conversation_id == conversation.id
        )
    )

    assert message is not None

    assert message.direction == "incoming"

    assert message.content == enquiry.requirement_text


def test_only_selected_consents_created(
    client,
    db,
    account,
    enquiry_payload
):

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    customer = db.scalar(
        select(Customer).where(
            Customer.user_id == UUID(account["id"])
        )
    )

    consents = db.scalars(
        select(Consent).where(
            Consent.customer_id == customer.id
        )
    ).all()

    channels = {
        consent.channel
        for consent in consents
    }

    assert channels == {
        "whatsapp",
        "email"
    }

    assert all(
        consent.status == "granted"
        for consent in consents
    )


def test_no_implicit_consent(
    client,
    db,
    account,
    enquiry_payload
):

    enquiry_payload.pop(
        "communication_preferences"
    )

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    customer = db.scalar(
        select(Customer).where(
            Customer.user_id == UUID(account["id"])
        )
    )

    consents = db.scalars(
        select(Consent).where(
            Consent.customer_id == customer.id
        )
    ).all()

    assert len(consents) == 0


def test_list_customer_enquiries(
    client,
    account,
    enquiry_payload
):

    assert submit_enquiry(
        client,
        enquiry_payload
    ).status_code == 201

    response = client.get(PREFIX)

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1

    assert len(result["items"]) == 1

    assert (
        result["items"][0]["requirement_text"]
        == enquiry_payload["requirement_text"]
    )


def test_get_enquiry_details(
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
        f"{PREFIX}/{enquiry_id}"
    )

    assert response.status_code == 200

    assert response.json()["id"] == enquiry_id


def test_customer_data_isolation(
    client,
    account,
    enquiry_payload
):

    first = submit_enquiry(
        client,
        enquiry_payload
    )

    assert first.status_code == 201

    first_enquiry_id = first.json()["id"]

    create_account(client)

    response = client.get(
        f"{PREFIX}/{first_enquiry_id}"
    )

    assert response.status_code == 404

    response = client.get(PREFIX)

    assert response.status_code == 200

    assert response.json()["total"] == 0

    assert response.json()["items"] == []


def test_enquiry_pagination(
    client,
    account,
    enquiry_payload
):

    for number in range(3):

        payload = enquiry_payload.copy()

        payload["requirement_text"] = (
            f"Residential property requirement number {number}"
        )

        assert submit_enquiry(
            client,
            payload
        ).status_code == 201

    first_page = client.get(
        f"{PREFIX}?limit=2&offset=0"
    )

    second_page = client.get(
        f"{PREFIX}?limit=2&offset=2"
    )

    assert first_page.status_code == 200

    assert second_page.status_code == 200

    assert first_page.json()["total"] == 3

    assert len(first_page.json()["items"]) == 2

    assert len(second_page.json()["items"]) == 1

    first_ids = {
        item["id"]
        for item in first_page.json()["items"]
    }

    second_ids = {
        item["id"]
        for item in second_page.json()["items"]
    }

    assert first_ids.isdisjoint(second_ids)


def test_employee_cannot_submit_customer_enquiry(
    client,
    db,
    account,
    enquiry_payload
):

    user = db.get(
        User,
        UUID(account["id"])
    )

    user.role = UserRole.EMPLOYEE.value

    db.commit()

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 403