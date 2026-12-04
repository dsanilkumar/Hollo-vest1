import hashlib
import hmac

from app.core.config import settings


def webhook_is_configured() -> bool:

    return (

        settings.whatsapp_webhook_enabled

        and bool(
            settings.whatsapp_webhook_verify_token
            .get_secret_value()
        )

        and bool(
            settings.whatsapp_app_secret
            .get_secret_value()
        )

        and bool(
            settings.whatsapp_phone_number_id
        )

    )


def verify_webhook_token(
    supplied_token: str
) -> bool:

    expected_token = (

        settings.whatsapp_webhook_verify_token
        .get_secret_value()

    )

    if not supplied_token or not expected_token:

        return False

    return hmac.compare_digest(

        supplied_token.encode("utf-8"),

        expected_token.encode("utf-8")

    )


def verify_webhook_signature(
    raw_body: bytes,
    supplied_signature: str
) -> bool:

    secret = (

        settings.whatsapp_app_secret
        .get_secret_value()

    )

    if not secret or not supplied_signature:

        return False

    expected_signature = (

        "sha256="

        + hmac.new(

            secret.encode("utf-8"),

            raw_body,

            hashlib.sha256

        ).hexdigest()

    )

    return hmac.compare_digest(

        expected_signature.encode("utf-8"),

        supplied_signature.encode("utf-8")

    )