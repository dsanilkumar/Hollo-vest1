import hashlib
import json
import re

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from sqlalchemy.dialects.postgresql import insert

from sqlalchemy.orm import Session

from app.core.config import settings

from app.customer.models import Customer

from app.communications.models import (
    CommunicationDispatch,
    CommunicationWebhookEvent
)

from app.communications.incoming_service import (
    record_incoming_message
)


DELIVERY_STATUS_RANK = {

    "submitted": 0,

    "sent": 1,

    "delivered": 2,

    "read": 3

}


def create_event_key(
    event_type: str,
    event: dict
) -> str:

    serialized = json.dumps(

        event,

        sort_keys=True,

        separators=(",", ":")

    )

    return hashlib.sha256(

        f"{event_type}:{serialized}".encode("utf-8")

    ).hexdigest()


def register_webhook_event(
    db: Session,
    event_type: str,
    event: dict
) -> CommunicationWebhookEvent | None:

    statement = insert(

        CommunicationWebhookEvent

    ).values(

        id=uuid4(),

        organization_id=settings.organization_id,

        provider="meta",

        event_key=create_event_key(
            event_type,
            event
        ),

        event_type=event_type,

        status="processing"

    ).on_conflict_do_nothing(

        constraint="uq_communication_webhook_event"

    ).returning(

        CommunicationWebhookEvent.id

    )

    event_id = db.scalar(statement)

    if event_id is None:

        return None

    return db.get(

        CommunicationWebhookEvent,

        event_id

    )


def process_delivery_status(
    db: Session,
    event: dict
) -> str:

    message_id = event.get("id")

    new_status = event.get("status")

    if not isinstance(message_id, str):

        return "ignored"

    if new_status not in {

        "sent",

        "delivered",

        "read",

        "failed"

    }:

        return "ignored"

    dispatch = db.scalar(

        select(CommunicationDispatch)

        .where(

            CommunicationDispatch.organization_id
            == settings.organization_id,

            CommunicationDispatch.provider
            == "meta",

            CommunicationDispatch.external_message_id
            == message_id

        )

        .with_for_update()

        .execution_options(
            populate_existing=True
        )

    )

    if dispatch is None:

        return "unmatched"

    current_status = dispatch.status

    if new_status == "failed":

        if current_status in {
            "submitted",
            "sent",
            "unknown"
        }:

            dispatch.status = "failed"

            dispatch.last_error = (
                "Provider reported delivery failure"
            )

            dispatch.processed_at = datetime.now(
                timezone.utc
            )

        return "processed"

    current_rank = DELIVERY_STATUS_RANK.get(
        current_status,
        -1
    )

    new_rank = DELIVERY_STATUS_RANK[new_status]

    if current_status in {
        "pending",
        "processing",
        "simulated",
        "cancelled"
    }:

        return "ignored"

    if new_rank > current_rank:

        dispatch.status = new_status

        dispatch.last_error = None

        dispatch.processed_at = datetime.now(
            timezone.utc
        )

    return "processed"


def process_incoming_event(
    db: Session,
    event: dict
) -> str:

    if event.get("type") != "text":

        return "ignored"

    sender = event.get("from")

    message_id = event.get("id")

    text = event.get("text")

    if not isinstance(sender, str):

        return "ignored"

    if not re.fullmatch(
        r"[1-9]\d{7,14}",
        sender
    ):

        return "ignored"

    if not isinstance(message_id, str):

        return "ignored"

    if not isinstance(text, dict):

        return "ignored"

    content = text.get("body")

    if not isinstance(content, str):

        return "ignored"

    if (
        not content.strip()
        or len(content) > 4096
        or not message_id
        or len(message_id) > 255
    ):

        return "ignored"

    customer = db.scalar(

        select(Customer)

        .where(

            Customer.organization_id
            == settings.organization_id,

            Customer.phone
            == f"+{sender}"

        )

    )

    if customer is None:

        return "unmatched"

    enquiry_id = None

    context = event.get("context")

    if isinstance(context, dict):

        context_id = context.get("id")

        if isinstance(context_id, str):

            dispatch = db.scalar(

                select(CommunicationDispatch)

                .where(

                    CommunicationDispatch.organization_id
                    == settings.organization_id,

                    CommunicationDispatch.customer_id
                    == customer.id,

                    CommunicationDispatch.provider
                    == "meta",

                    CommunicationDispatch.external_message_id
                    == context_id

                )

            )

            if dispatch is not None:

                enquiry_id = dispatch.enquiry_id

    record_incoming_message(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id,

        content=content,

        provider="meta",

        external_message_id=message_id,

        is_simulated=False

    )

    return "processed"


def process_webhook_payload(
    db: Session,
    payload: dict
) -> dict:

    counts = {

        "processed": 0,

        "duplicates": 0,

        "ignored": 0,

        "unmatched": 0

    }

    if payload.get("object") != "whatsapp_business_account":

        return counts

    try:

        entries = payload.get("entry", [])

        if not isinstance(entries, list):

            return counts

        for entry in entries:

            if not isinstance(entry, dict):

                continue

            changes = entry.get("changes", [])

            if not isinstance(changes, list):

                continue

            for change in changes:

                if not isinstance(change, dict):

                    continue

                if change.get("field") != "messages":

                    continue

                value = change.get("value")

                if not isinstance(value, dict):

                    continue

                metadata = value.get("metadata")

                if not isinstance(metadata, dict):

                    continue

                if (
                    metadata.get("phone_number_id")
                    != settings.whatsapp_phone_number_id
                ):

                    counts["ignored"] += 1

                    continue

                collections = (

                    (
                        "incoming_message",
                        value.get("messages", []),
                        process_incoming_event
                    ),

                    (
                        "delivery_status",
                        value.get("statuses", []),
                        process_delivery_status
                    )

                )

                for event_type, events, processor in collections:

                    if not isinstance(events, list):

                        continue

                    for event in events:

                        if not isinstance(event, dict):

                            continue

                        registered = register_webhook_event(

                            db,

                            event_type,

                            event

                        )

                        if registered is None:

                            counts["duplicates"] += 1

                            continue

                        result = processor(
                            db,
                            event
                        )

                        registered.status = result

                        counts[result] += 1

        db.commit()

        return counts

    except Exception:

        db.rollback()

        raise