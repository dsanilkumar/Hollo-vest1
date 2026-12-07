import os
import re

from app.core.config import settings


DEMO_CONTACTS = {
    "+12025550101": "qa.customer01@example.com",
    "+12025550105": "qa.customer05@example.com",
}


def local_demo_enabled():

    return (
        settings.app_env in {"development", "testing"}
        and not os.getenv("RENDER")
        and not settings.hosted_database_url.get_secret_value()
        and settings.database_url.host in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
        and settings.staff_approval_required
        and settings.integration_enabled
    )


def hosted_demo_enabled():

    return (
        os.getenv("RENDER", "").lower() == "true"
        and os.getenv(
            "HOLLO_HOSTED_DEMO_ENABLED", ""
        ).lower() == "true"
        and bool(
            settings.hosted_database_url.get_secret_value()
        )
        and settings.database_url.database == "hollovest_final"
        and settings.staff_approval_required
        and settings.integration_enabled
        and settings.cookie_secure
        and settings.whatsapp_provider == "disabled"
        and settings.voice_provider == "disabled"
        and not settings.follow_up_enabled
        and not settings.whatsapp_auto_prepare
        and not settings.whatsapp_webhook_enabled
    )


def demo_enabled():

    return (
        local_demo_enabled()
        or hosted_demo_enabled()
    )


def fictional_contact(customer):

    phone = customer.phone or ""
    email = (customer.email or "").lower()

    match = re.fullmatch(
        r"\+120255501(\d{2})",
        phone,
    )

    return bool(
        match
        and email
        == f"qa.customer{match.group(1)}@example.com"
    )


def demo_contact(customer):

    return (
        demo_enabled()
        and DEMO_CONTACTS.get(customer.phone)
        == (customer.email or "").lower()
    )