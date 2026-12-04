from uuid import UUID, uuid4

import pytest

from sqlalchemy import select, func

from app.core.config import settings

from app.customer.models import Customer

from app.communications.models import (
    CommunicationDispatch
)

from app.communications.consent_service import (
    has_communication_consent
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

PREFERENCES_URL = (
    "/api/v1/customer/communication-preferences"
)

@pytest.fixture(autouse=True)
def configure_communication_tests(monkeypatch):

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

@pytest.fixture
def saved_enquiry(

    client,

    account,

    enquiry_payload

):

    response = submit_enquiry(

        client,

        enquiry_payload

    )

    assert response.status_code == 201

    return response.json()["id"]

def prepare_url(enquiry_id):

    return (

        f"{PREFIX}/{enquiry_id}/whatsapp/prepare"

    )

def history_url(enquiry_id):

    return (

        f"{PREFIX}/{enquiry_id}/communications"

    )

def test_communication_table_exists(db):

    from sqlalchemy import inspect

    tables = inspect(

        db.connection()

    ).get_table_names()

    assert "communication_dispatches" in tables

def test_default_preferences_disabled(

    client,

    account

):

    response = client.get(

        PREFERENCES_URL

    )

    assert response.status_code == 200

    assert response.json() == {

        "whatsapp": False,

        "phone": False,

        "email": False

    }

def test_grant_whatsapp_permission(

    client,

    account

):

    response = client.put(

        PREFERENCES_URL,

        json={

            "channel": "whatsapp",

            "granted": True

        },

        headers=HEADERS

    )

    assert response.status_code == 200

    assert response.json()["whatsapp"] is True

def test_revoke_whatsapp_permission(

    client,

    saved_enquiry

):

    response = client.put(

        PREFERENCES_URL,

        json={

            "channel": "whatsapp",

            "granted": False

        },

        headers=HEADERS

    )

    assert response.status_code == 200

    assert response.json()["whatsapp"] is False

def test_enquiry_permission_detected(

    client,

    saved_enquiry

):

    response = client.get(

        PREFERENCES_URL

    )

    assert response.status_code == 200

    assert response.json()["whatsapp"] is True

    assert response.json()["email"] is True

    assert response.json()["phone"] is False

def test_prepare_whatsapp_message(

    client,

    db,

    saved_enquiry

):

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 200

    result = response.json()

    assert result["channel"] == "whatsapp"

    assert result["provider"] == "simulation"

    assert result["status"] == "pending"

    assert "SIMULATION ONLY" in result["content"]

    dispatch = db.get(

        CommunicationDispatch,

        UUID(result["id"])

    )

    assert dispatch is not None

    assert dispatch.external_message_id is None

def test_no_permission_blocks_preparation(

    client,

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

    enquiry_id = response.json()["id"]

    result = client.post(

        prepare_url(enquiry_id),

        headers=HEADERS

    )

    assert result.status_code == 403

def test_duplicate_message_prevention(

    client,

    db,

    saved_enquiry

):

    first = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    second = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert (

        first.json()["id"]

        == second.json()["id"]

    )

    total = db.scalar(

        select(func.count())

        .select_from(CommunicationDispatch)

        .where(

            CommunicationDispatch.enquiry_id

            == UUID(saved_enquiry)

        )

    )

    assert total == 1

def test_revocation_cancels_pending_message(

    client,

    db,

    saved_enquiry

):

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 200

    dispatch_id = UUID(

        response.json()["id"]

    )

    revoked = client.put(

        PREFERENCES_URL,

        json={

            "channel": "whatsapp",

            "granted": False

        },

        headers=HEADERS

    )

    assert revoked.status_code == 200

    dispatch = db.get(

        CommunicationDispatch,

        dispatch_id

    )

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"

def test_communication_history(

    client,

    saved_enquiry

):

    created = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert created.status_code == 200

    response = client.get(

        history_url(saved_enquiry)

    )

    assert response.status_code == 200

    assert len(response.json()["items"]) == 1

    assert (

        response.json()["items"][0]["id"]

        == created.json()["id"]

    )

def test_communication_customer_isolation(

    client,

    saved_enquiry

):

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 200

    create_account(client)

    response = client.get(

        history_url(saved_enquiry)

    )

    assert response.status_code == 404

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 404

def test_communication_authentication_required(

    client

):

    response = client.get(

        PREFERENCES_URL

    )

    assert response.status_code == 401

def test_communication_security_header_required(

    client,

    account

):

    response = client.put(

        PREFERENCES_URL,

        json={

            "channel": "whatsapp",

            "granted": True

        }

    )

    assert response.status_code == 403

def test_invalid_channel_rejected(

    client,

    account

):

    response = client.put(

        PREFERENCES_URL,

        json={

            "channel": "unknown",

            "granted": True

        },

        headers=HEADERS

    )

    assert response.status_code == 422

def test_simulation_disabled_in_production(

    client,

    saved_enquiry,

    monkeypatch

):

    monkeypatch.setattr(

        settings,

        "app_env",

        "production"

    )

    response = client.post(

        prepare_url(saved_enquiry),

        headers=HEADERS

    )

    assert response.status_code == 503