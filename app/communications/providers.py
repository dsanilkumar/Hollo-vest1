import re

from dataclasses import dataclass
from uuid import UUID

from app.core.config import settings


class CommunicationProviderError(Exception):
    pass


@dataclass(frozen=True)
class DeliveryResult:

    provider: str

    status: str

    external_message_id: str | None = None


class SimulationWhatsAppProvider:

    name = "simulation"

    def send(
        self,
        dispatch_id: UUID,
        recipient: str,
        content: str
    ) -> DeliveryResult:

        if settings.app_env not in {
            "development",
            "testing"
        }:

            raise CommunicationProviderError(
                "Simulation is disabled outside development"
            )

        if settings.whatsapp_provider != "simulation":

            raise CommunicationProviderError(
                "Simulation provider is not enabled"
            )

        if not recipient or not content:

            raise CommunicationProviderError(
                "Recipient and message content are required"
            )

        return DeliveryResult(
            provider="simulation",
            status="simulated",
            external_message_id=None
        )


class MetaWhatsAppProvider:

    name = "meta"

    def build_endpoint(self) -> str:

        version = settings.whatsapp_api_version

        phone_id = settings.whatsapp_phone_number_id

        if not re.fullmatch(
            r"v\d+\.\d+",
            version
        ):

            raise CommunicationProviderError(
                "Invalid Meta API version"
            )

        if not re.fullmatch(
            r"\d+",
            phone_id
        ):

            raise CommunicationProviderError(
                "Invalid Meta phone number ID"
            )

        return (
            f"https://graph.facebook.com/"
            f"{version}/{phone_id}/messages"
        )

    def build_template_payload(
        self,
        recipient: str
    ) -> dict:

        if not re.fullmatch(
            r"\+[1-9]\d{7,14}",
            recipient
        ):

            raise CommunicationProviderError(
                "Invalid recipient phone number"
            )

        template_name = settings.whatsapp_template_name

        if not re.fullmatch(
            r"[a-z0-9_]+",
            template_name
        ):

            raise CommunicationProviderError(
                "Invalid WhatsApp template name"
            )

        return {
            "messaging_product": "whatsapp",
            "to": recipient.lstrip("+"),
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": settings.whatsapp_template_language
                }
            }
        }

    def build_headers(self) -> dict:

        token = settings.whatsapp_access_token.get_secret_value()

        if not token:

            raise CommunicationProviderError(
                "Meta access token is not configured"
            )

        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

    def send(
        self,
        dispatch_id: UUID,
        recipient: str,
        content: str
    ) -> DeliveryResult:

        raise CommunicationProviderError(
            "Live WhatsApp delivery is not enabled"
        )