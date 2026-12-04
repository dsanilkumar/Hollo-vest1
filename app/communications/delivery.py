from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.journey.policy import FOLLOW_UP_PREFIX, within_follow_up_window

from app.customer.models import (
    Customer,
    Enquiry
)

from app.communications.models import (
    CommunicationDispatch
)

from app.communications.consent_service import (
    has_communication_consent
)

from app.communications.providers import (
    SimulationWhatsAppProvider,
    CommunicationProviderError
)


def cancel_dispatch(
    dispatch: CommunicationDispatch,
    reason: str
):

    dispatch.status = "cancelled"

    dispatch.processed_at = datetime.now(
        timezone.utc
    )

    dispatch.last_error = reason


def process_one_dispatch(
    db: Session,
    now=None,
    dispatch_id=None
) -> bool:

    if settings.whatsapp_provider != "simulation":

        return False

    if settings.app_env not in {
        "development",
        "testing"
    }:

        return False

    now = now or datetime.now(timezone.utc)

    try:

        statement = (

            select(
                CommunicationDispatch.id,
                CommunicationDispatch.customer_id
            )

            .where(
                CommunicationDispatch.organization_id
                == settings.organization_id,

                CommunicationDispatch.channel
                == "whatsapp",

                CommunicationDispatch.provider
                == "simulation",

                CommunicationDispatch.status
                == "pending",

                CommunicationDispatch.scheduled_at <= now
            )

        )

        if dispatch_id is not None:
            statement = statement.where(CommunicationDispatch.id == dispatch_id)
        candidate = db.execute(statement.order_by(CommunicationDispatch.scheduled_at.asc(),
            CommunicationDispatch.id.asc()).limit(1)).first()

        if candidate is None:

            db.commit()

            return False

        dispatch_id, customer_id = candidate

        customer = db.scalar(

            select(Customer)

            .where(
                Customer.id == customer_id,
                Customer.organization_id
                == settings.organization_id
            )

            .with_for_update(
                skip_locked=True
            )

            .execution_options(
                populate_existing=True
            )

        )

        if customer is None:

            db.rollback()

            return False

        dispatch = db.scalar(

            select(CommunicationDispatch)

            .where(
                CommunicationDispatch.id
                == dispatch_id,

                CommunicationDispatch.customer_id
                == customer.id,

                CommunicationDispatch.organization_id
                == customer.organization_id,

                CommunicationDispatch.status
                == "pending",

                CommunicationDispatch.provider
                == "simulation",

                CommunicationDispatch.channel
                == "whatsapp"
            )

            .with_for_update(
                skip_locked=True
            )

            .execution_options(
                populate_existing=True
            )

        )

        if dispatch is None:

            db.rollback()

            return False

        enquiry = db.scalar(

            select(Enquiry)

            .where(
                Enquiry.id == dispatch.enquiry_id,
                Enquiry.customer_id == customer.id
            )

        )

        if enquiry is None:

            cancel_dispatch(
                dispatch,
                "Enquiry unavailable"
            )

        elif not customer.is_active:

            cancel_dispatch(
                dispatch,
                "Customer account inactive"
            )

        elif enquiry.status in {
            "closed",
            "converted"
        }:

            cancel_dispatch(
                dispatch,
                "Enquiry is no longer active"
            )

        elif not has_communication_consent(
            db,
            customer.id,
            "whatsapp"
        ):

            cancel_dispatch(
                dispatch,
                "WhatsApp permission unavailable"
            )

        elif customer.phone != dispatch.recipient:

            cancel_dispatch(
                dispatch,
                "Customer phone number changed"
            )

        elif dispatch.purpose.startswith(FOLLOW_UP_PREFIX) and (
            not settings.follow_up_enabled or not within_follow_up_window(dispatch.scheduled_at, now)
        ):
            cancel_dispatch(dispatch, "Follow-up contact window expired or disabled")

        elif not dispatch.content.startswith(
            "SIMULATION ONLY"
        ):

            cancel_dispatch(
                dispatch,
                "Message is not marked for simulation"
            )

        else:

            provider = SimulationWhatsAppProvider()

            try:

                result = provider.send(
                    dispatch_id=dispatch.id,
                    recipient=dispatch.recipient,
                    content=dispatch.content
                )

                dispatch.provider = result.provider

                dispatch.status = result.status

                dispatch.external_message_id = (
                    result.external_message_id
                )

                dispatch.processed_at = datetime.now(
                    timezone.utc
                )

                dispatch.last_error = None

            except CommunicationProviderError:

                dispatch.status = "failed"

                dispatch.processed_at = datetime.now(
                    timezone.utc
                )

                dispatch.last_error = (
                    "Simulation provider failed"
                )

        db.commit()

        return True

    except Exception:

        db.rollback()

        raise