import hashlib
import hmac
import json

from uuid import UUID, uuid4

import pytest

from pydantic import SecretStr

from sqlalchemy import select, func

from app.core.config import settings

from app.customer.models import Customer

from app.communications.models import (
    CommunicationDispatch,
    IncomingCommunication,
    CommunicationWebhookEvent
)

from app.communications.response_classifier import (
    classify_customer_response
)

from app.communications.webhook_security import (
    verify_webhook_signature
)

from app.communications.webhook_service import (
    process_delivery_status
)

from test_enquiries import (
    db,
    client,
    account,
    enquiry_payload,
    create_account,
    HEADERS,
    PREFIX
)

from test_communications import (
    saved_enquiry,
    prepare_url,
    PREFERENCES_URL
)

WEBHOOK_URL = "/api/v1/webhooks/whatsapp"

@pytest.fixture(autouse=True)
def configure_incoming_tests(monkeypatch):

    monkeypatch.setattr(
        settings,
        "app_env",
        "testing"
    )

    monkeypatch.setattr(
        settings,
        "ai_provider",
        "local"
    )

    monkeypatch.setattr(
        settings,
        "whatsapp_provider",
        "simulation"
    )

    monkeypatch.setattr(
        settings,
        "whatsapp_webhook_enabled",
        False
    )

@pytest.fixture
def configured_webhook(monkeypatch):

    monkeypatch.setattr(
        settings,
        "whatsapp_webhook_enabled",
        True
    )

    monkeypatch.setattr(
        settings,
        "whatsapp_webhook_verify_token",
        SecretStr("test-verify-token")
    )

    monkeypatch.setattr(
        settings,
        "whatsapp_app_secret",
        SecretStr("test-app-secret")
    )

    monkeypatch.setattr(
        settings,
        "whatsapp_phone_number_id",
        "123456789"
    )

def incoming_url(enquiry_id):

    return (
        f"{PREFIX}/{enquiry_id}"
        "/whatsapp/simulate-incoming"
    )

def incoming_history_url(enquiry_id):

    return (
        f"{PREFIX}/{enquiry_id}"
        "/incoming-communications"
    )

def submit_response(
    client,
    enquiry_id,
    content,
    message_id=None
):

    return client.post(

        incoming_url(enquiry_id),

        json={

            "content": content,

            "message_id": str(
                message_id or uuid4()
            )

        },

        headers=HEADERS

    )

def sign_payload(payload):

    raw = json.dumps(payload).encode(
        "utf-8"
    )

    signature = (

        "sha256="

        + hmac.new(

            b"test-app-secret",

            raw,

            hashlib.sha256

        ).hexdigest()

    )

    return raw, signature

@pytest.mark.parametrize(

    "content, expected",

    [

        (
            "Yes, I am interested",
            "interested"
        ),

        (
            "I am not interested",
            "not_interested"
        ),

        (
            "STOP",
            "opt_out"
        ),

        (
            "Please stop sending me messages",
            "opt_out"
        ),

        (
            "What is the price?",
            "question"
        ),

        (
            "Please call me",
            "contact_request"
        ),

        (
            "Okay thank you",
            "unclear"
        ),

        (
            "I am interested but do not contact me",
            "opt_out"
        )

    ]

)
def test_response_classification(
    content,
    expected
):

    result = classify_customer_response(
        content
    )

    assert result.classification == expected

def test_incoming_tables_exist(db):

    from sqlalchemy import inspect

    tables = inspect(
        db.connection()
    ).get_table_names()

    assert "incoming_communications" in tables

    assert "communication_webhook_events" in tables

def test_simulated_incoming_message(
    client,
    saved_enquiry
):

    response = submit_response(

        client,

        saved_enquiry,

        "Yes, I am interested"

    )

    assert response.status_code == 200

    result = response.json()

    assert result["classification"] == "interested"

    assert result["is_simulated"] is True

    assert result["requires_review"] is True

def test_duplicate_incoming_message(
    client,
    db,
    saved_enquiry
):

    message_id = uuid4()

    first = submit_response(

        client,

        saved_enquiry,

        "Please call me",

        message_id

    )

    second = submit_response(

        client,

        saved_enquiry,

        "Please call me",

        message_id

    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert first.json()["id"] == second.json()["id"]

    total = db.scalar(

        select(func.count())

        .select_from(IncomingCommunication)

        .where(

            IncomingCommunication.enquiry_id
            == UUID(saved_enquiry)

        )

    )

    assert total == 1

def test_stop_revokes_whatsapp_consent(
    client,
    saved_enquiry
):

    response = submit_response(

        client,

        saved_enquiry,

        "STOP"

    )

    assert response.status_code == 200

    assert response.json()["classification"] == "opt_out"

    preferences = client.get(
        PREFERENCES_URL
    ).json()

    assert preferences["whatsapp"] is False

def test_stop_cancels_pending_dispatch(
    client,
    db,
    saved_enquiry
):

    prepared = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert prepared.status_code == 200

    dispatch_id = UUID(
        prepared.json()["id"]
    )

    response = submit_response(

        client,

        saved_enquiry,

        "STOP"

    )

    assert response.status_code == 200

    dispatch = db.get(

        CommunicationDispatch,

        dispatch_id

    )

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"

def test_incoming_history(
    client,
    saved_enquiry
):

    submit_response(

        client,

        saved_enquiry,

        "Please call me"

    )

    response = client.get(

        incoming_history_url(
            saved_enquiry
        )

    )

    assert response.status_code == 200

    assert len(response.json()["items"]) == 1

    assert (

        response.json()["items"][0]["classification"]

        == "contact_request"

    )

def test_incoming_customer_isolation(
    client,
    saved_enquiry
):

    create_account(client)

    response = submit_response(

        client,

        saved_enquiry,

        "Interested"

    )

    assert response.status_code == 404

    history = client.get(

        incoming_history_url(
            saved_enquiry
        )

    )

    assert history.status_code == 404

def test_incoming_simulation_disabled_in_production(
    client,
    saved_enquiry,
    monkeypatch
):

    monkeypatch.setattr(

        settings,

        "app_env",

        "production"

    )

    response = submit_response(

        client,

        saved_enquiry,

        "Interested"

    )

    assert response.status_code == 503

def test_webhook_disabled(client):

    response = client.get(
        WEBHOOK_URL
    )

    assert response.status_code == 503

def test_webhook_verification(
    client,
    configured_webhook
):

    response = client.get(

        WEBHOOK_URL,

        params={

            "hub.mode": "subscribe",

            "hub.verify_token": "test-verify-token",

            "hub.challenge": "12345"

        }

    )

    assert response.status_code == 200

    assert response.text == "12345"

def test_invalid_webhook_token(
    client,
    configured_webhook
):

    response = client.get(

        WEBHOOK_URL,

        params={

            "hub.mode": "subscribe",

            "hub.verify_token": "wrong-token",

            "hub.challenge": "12345"

        }

    )

    assert response.status_code == 403

def test_valid_webhook_signature(
    configured_webhook
):

    raw, signature = sign_payload(
        {"test": True}
    )

    assert verify_webhook_signature(

        raw,

        signature

    ) is True

def test_invalid_webhook_signature(
    client,
    configured_webhook
):

    response = client.post(

        WEBHOOK_URL,

        json={
            "test": True
        },

        headers={

            "X-Hub-Signature-256":
                "sha256=invalid"

        }

    )

    assert response.status_code == 403

def test_signed_webhook_request(
    client,
    configured_webhook
):

    raw, signature = sign_payload({

        "object": "whatsapp_business_account",

        "entry": []

    })

    response = client.post(

        WEBHOOK_URL,

        content=raw,

        headers={

            "Content-Type": "application/json",

            "X-Hub-Signature-256": signature

        }

    )

    assert response.status_code == 200

    assert response.json()["received"] is True

def test_duplicate_webhook_event(
    client,
    configured_webhook
):

    payload = {

        "object": "whatsapp_business_account",

        "entry": [

            {

                "changes": [

                    {

                        "field": "messages",

                        "value": {

                            "metadata": {

                                "phone_number_id":
                                    "123456789"

                            },

                            "statuses": [

                                {

                                    "id":
                                        f"test-{uuid4()}",

                                    "status": "delivered"

                                }

                            ]

                        }

                    }

                ]

            }

        ]

    }

    raw, signature = sign_payload(
        payload
    )

    headers = {

        "Content-Type": "application/json",

        "X-Hub-Signature-256": signature

    }

    first = client.post(

        WEBHOOK_URL,

        content=raw,

        headers=headers

    )

    second = client.post(

        WEBHOOK_URL,

        content=raw,

        headers=headers

    )

    assert first.status_code == 200

    assert first.json()["unmatched"] == 1

    assert second.status_code == 200

    assert second.json()["duplicates"] == 1

def test_delivery_status_never_regresses(
    client,
    db,
    saved_enquiry
):

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 200

    dispatch = db.get(

        CommunicationDispatch,

        UUID(response.json()["id"])

    )

    dispatch.provider = "meta"

    dispatch.status = "submitted"

    dispatch.external_message_id = (
        f"test-meta-{uuid4()}"
    )

    db.commit()

    message_id = dispatch.external_message_id

    process_delivery_status(

        db,

        {
            "id": message_id,
            "status": "read"
        }

    )

    db.commit()

    process_delivery_status(

        db,

        {
            "id": message_id,
            "status": "sent"
        }

    )

    db.commit()

    db.refresh(dispatch)

    assert dispatch.status == "read"