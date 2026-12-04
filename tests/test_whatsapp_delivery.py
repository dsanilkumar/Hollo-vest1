from uuid import UUID, uuid4

import pytest

from sqlalchemy import select

from app.core.config import settings

from app.customer.models import (
    Customer,
    Enquiry
)

from app.communications.models import (
    CommunicationDispatch
)

from app.communications.providers import (
    SimulationWhatsAppProvider,
    MetaWhatsAppProvider,
    CommunicationProviderError
)

from app.communications.delivery import (
    process_one_dispatch
)

from app.automation.worker import run_one_job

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

from test_automation import isolate_queue

from test_communications import (
    saved_enquiry,
    prepare_url,
    history_url,
    PREFERENCES_URL
)


@pytest.fixture(autouse=True)
def configure_whatsapp_tests(monkeypatch):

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
        "whatsapp_auto_prepare",
        True
    )


@pytest.fixture
def pending_dispatch(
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

    other_dispatches = db.scalars(

        select(CommunicationDispatch)

        .where(
            CommunicationDispatch.organization_id
            == settings.organization_id,

            CommunicationDispatch.id
            != dispatch_id,

            CommunicationDispatch.status
            == "pending"
        )

    ).all()

    for dispatch in other_dispatches:

        dispatch.status = "cancelled"

    db.commit()

    return dispatch_id


def test_simulation_provider():

    result = SimulationWhatsAppProvider().send(
        dispatch_id=uuid4(),
        recipient="+919000000001",
        content="SIMULATION ONLY"
    )

    assert result.provider == "simulation"

    assert result.status == "simulated"

    assert result.external_message_id is None


def test_pending_dispatch_processed(
    db,
    pending_dispatch
):

    assert process_one_dispatch(db) is True

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    db.refresh(dispatch)

    assert dispatch.status == "simulated"

    assert dispatch.processed_at is not None

    assert dispatch.last_error is None

    assert dispatch.external_message_id is None


def test_dispatch_not_processed_twice(
    db,
    pending_dispatch
):

    assert process_one_dispatch(db) is True

    assert process_one_dispatch(db) is False


def test_revoked_permission_blocks_delivery(
    client,
    db,
    pending_dispatch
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

    assert process_one_dispatch(db) is False

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"


def test_delivery_rechecks_consent(
    client,
    db,
    pending_dispatch
):

    client.put(
        PREFERENCES_URL,
        json={
            "channel": "whatsapp",
            "granted": False
        },
        headers=HEADERS
    )

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    db.refresh(dispatch)

    dispatch.status = "pending"

    db.commit()

    assert process_one_dispatch(db) is True

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"


def test_inactive_customer_blocks_delivery(
    db,
    pending_dispatch
):

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    customer = db.get(
        Customer,
        dispatch.customer_id
    )

    customer.is_active = False

    db.commit()

    assert process_one_dispatch(db) is True

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"


def test_closed_enquiry_blocks_delivery(
    db,
    pending_dispatch
):

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    enquiry = db.get(
        Enquiry,
        dispatch.enquiry_id
    )

    enquiry.status = "closed"

    db.commit()

    assert process_one_dispatch(db) is True

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"


def test_changed_phone_blocks_delivery(
    db,
    pending_dispatch
):

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    customer = db.get(
        Customer,
        dispatch.customer_id
    )

    customer.phone = (
        "+917"
        + str(uuid4().int % 1000000000).zfill(9)
    )

    db.commit()

    assert process_one_dispatch(db) is True

    db.refresh(dispatch)

    assert dispatch.status == "cancelled"


def test_automatic_whatsapp_preparation(
    db,
    saved_enquiry
):

    enquiry_id = UUID(saved_enquiry)

    isolate_queue(
        db,
        enquiry_id
    )

    assert run_one_job(db) is True

    dispatch = db.scalar(

        select(CommunicationDispatch)

        .where(
            CommunicationDispatch.enquiry_id
            == enquiry_id,

            CommunicationDispatch.channel
            == "whatsapp"
        )

    )

    assert dispatch is not None

    assert dispatch.status == "pending"

    assert dispatch.provider == "simulation"


def test_automation_without_whatsapp_consent(
    client,
    db,
    account,
    enquiry_payload
):

    enquiry_payload["communication_preferences"] = {
        "whatsapp": False,
        "phone": False,
        "email": False
    }

    response = submit_enquiry(
        client,
        enquiry_payload
    )

    assert response.status_code == 201

    enquiry_id = UUID(
        response.json()["id"]
    )

    isolate_queue(
        db,
        enquiry_id
    )

    assert run_one_job(db) is True

    dispatch = db.scalar(

        select(CommunicationDispatch)

        .where(
            CommunicationDispatch.enquiry_id
            == enquiry_id
        )

    )

    assert dispatch is None


def test_automatic_preparation_disabled(
    db,
    saved_enquiry,
    monkeypatch
):

    monkeypatch.setattr(
        settings,
        "whatsapp_auto_prepare",
        False
    )

    enquiry_id = UUID(saved_enquiry)

    isolate_queue(
        db,
        enquiry_id
    )

    assert run_one_job(db) is True

    dispatch = db.scalar(

        select(CommunicationDispatch)

        .where(
            CommunicationDispatch.enquiry_id
            == enquiry_id
        )

    )

    assert dispatch is None


def test_provider_disabled_blocks_processing(
    db,
    pending_dispatch,
    monkeypatch
):

    monkeypatch.setattr(
        settings,
        "whatsapp_provider",
        "disabled"
    )

    assert process_one_dispatch(db) is False

    dispatch = db.get(
        CommunicationDispatch,
        pending_dispatch
    )

    assert dispatch.status == "pending"


def test_simulation_blocked_in_production(
    db,
    pending_dispatch,
    monkeypatch
):

    monkeypatch.setattr(
        settings,
        "app_env",
        "production"
    )

    assert process_one_dispatch(db) is False


def test_meta_template_payload(monkeypatch):

    monkeypatch.setattr(
        settings,
        "whatsapp_template_name",
        "ivory_enquiry_acknowledgement"
    )

    payload = (
        MetaWhatsAppProvider()
        .build_template_payload(
            "+919000000001"
        )
    )

    assert payload["messaging_product"] == "whatsapp"

    assert payload["to"] == "919000000001"

    assert payload["type"] == "template"

    assert (
        payload["template"]["name"]
        == "ivory_enquiry_acknowledgement"
    )


def test_meta_live_sending_disabled():

    with pytest.raises(
        CommunicationProviderError
    ):

        MetaWhatsAppProvider().send(
            dispatch_id=uuid4(),
            recipient="+919000000001",
            content="Test message"
        )


def test_simulated_status_visible_in_history(
    client,
    db,
    pending_dispatch,
    saved_enquiry
):

    assert process_one_dispatch(db) is True

    response = client.get(
        history_url(saved_enquiry)
    )

    assert response.status_code == 200

    assert (
        response.json()["items"][0]["status"]
        == "simulated"
    )


def test_dashboard_communication_preferences(
    client
):

    response = client.get(
        "/website/dashboard"
    )

    assert response.status_code == 200

    assert 'id="preferenceWhatsapp"' in response.text

    assert 'id="preferencePhone"' in response.text

    assert 'id="preferenceEmail"' in response.text