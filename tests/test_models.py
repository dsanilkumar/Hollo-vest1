from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.database import engine
from app.core.contracts import (
    ServiceType,
    EnquiryStatus,
    CommunicationChannel,
    MessageDirection,
    ConsentStatus
)
from app.customer.models import (
    Customer,
    Enquiry,
    Conversation,
    Message,
    Consent
)

@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(bind=connection)

    try:
        yield session
    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()

@pytest.fixture
def customer(db):
    record = Customer(
        organization_id=uuid4(),
        full_name="Test Customer",
        phone="+910000000001",
        email="test@example.com",
        preferred_language="en",
        source="website"
    )

    db.add(record)
    db.flush()

    return record

def test_customer_tables_exist():
    tables = inspect(engine).get_table_names()

    expected = {
        "customers",
        "enquiries",
        "conversations",
        "messages",
        "consents"
    }

    assert expected.issubset(set(tables))

def test_create_customer(db, customer):
    assert customer.id is not None
    assert customer.full_name == "Test Customer"
    assert customer.is_active is True

def test_create_enquiry(db, customer):
    enquiry = Enquiry(
        customer_id=customer.id,
        service_type=ServiceType.REAL_ESTATE.value,
        requirement_text="1500 sqft residential plot",
        city="Bengaluru",
        location="Indiranagar",
        budget_max=Decimal("12000000"),
        area_sqft=Decimal("1500"),
        timeline_days=60
    )

    db.add(enquiry)
    db.flush()

    assert enquiry.id is not None
    assert enquiry.status == EnquiryStatus.NEW.value
    assert enquiry.customer.full_name == "Test Customer"

def test_create_conversation(db, customer):
    conversation = Conversation(
        customer_id=customer.id,
        channel=CommunicationChannel.WEBSITE.value
    )

    db.add(conversation)
    db.flush()

    assert conversation.id is not None
    assert conversation.status == "active"

def test_create_message(db, customer):
    conversation = Conversation(
        customer_id=customer.id
    )

    db.add(conversation)
    db.flush()

    message = Message(
        conversation_id=conversation.id,
        direction=MessageDirection.INCOMING.value,
        sender_type="customer",
        content="I want to purchase a plot."
    )

    db.add(message)
    db.flush()

    assert message.id is not None
    assert message.delivery_status == "recorded"
    assert message.conversation.id == conversation.id

def test_create_consent(db, customer):
    consent = Consent(
        customer_id=customer.id,
        channel=CommunicationChannel.WHATSAPP.value,
        purpose="property_recommendations",
        status=ConsentStatus.GRANTED.value,
        source="website_form",
        policy_version="1.0"
    )

    db.add(consent)
    db.flush()

    assert consent.id is not None
    assert consent.status == ConsentStatus.GRANTED.value

def test_customer_relationships(db, customer):
    enquiry = Enquiry(
        customer_id=customer.id,
        requirement_text="Interior design for 3BHK",
        service_type=ServiceType.INTERIORS.value
    )

    db.add(enquiry)
    db.flush()

    assert len(customer.enquiries) == 1
    assert customer.enquiries[0].id == enquiry.id

def test_multiple_customer_enquiries(db, customer):
    enquiry_one = Enquiry(
        customer_id=customer.id,
        requirement_text="Purchase residential land"
    )

    enquiry_two = Enquiry(
        customer_id=customer.id,
        requirement_text="Construct a residential house"
    )

    db.add_all([
        enquiry_one,
        enquiry_two
    ])

    db.flush()

    assert len(customer.enquiries) == 2