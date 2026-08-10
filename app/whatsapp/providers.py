"""WhatsApp provider adapters for outbound messages.

The application never embeds a WhatsApp client. Outbound delivery goes
through a provider adapter so the integration can be swapped between a free
self-hosted WhatsApp Web bridge, an official Business API, or a stub. The
provider is intentionally kept out of the domain services: callers depend on
:class:`WhatsAppProvider` and receive a concrete adapter from
:func:`get_whatsapp_provider`.
"""

import logging
from abc import ABC, abstractmethod

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class WhatsAppProvider(ABC):
    """Deliver a text message to a WhatsApp phone number."""

    @abstractmethod
    def send_message(self, phone_number: str, body: str) -> None:
        """Best-effort delivery; implementations log or raise on failure."""


class LogOnlyWhatsAppProvider(WhatsAppProvider):
    """Default adapter that logs the message instead of sending it.

    Used when no bridge URL is configured (development, tests) so the webhook
    flow can be exercised without any external service.
    """

    def send_message(self, phone_number: str, body: str) -> None:
        logger.info("WhatsApp outbound to %s: %s", phone_number, body)


class HttpBridgeWhatsAppProvider(WhatsAppProvider):
    """Send messages through a self-hosted WhatsApp Web bridge.

    The bridge is expected to accept a ``POST`` with a JSON body of
    ``{"phone_number": "...", "body": "..."}``. This is the "free WhatsApp web
    bot" integration path; see the README for the trade-offs.
    """

    def __init__(self, bridge_url: str, *, timeout: float = 10.0) -> None:
        self._bridge_url = bridge_url
        self._timeout = timeout

    def send_message(self, phone_number: str, body: str) -> None:
        response = httpx.post(
            self._bridge_url,
            json={"phone_number": phone_number, "body": body},
            timeout=self._timeout,
        )
        response.raise_for_status()


def get_whatsapp_provider() -> WhatsAppProvider:
    """Return the configured outbound provider based on environment settings."""
    settings = get_settings()
    if settings.whatsapp_bridge_url:
        return HttpBridgeWhatsAppProvider(settings.whatsapp_bridge_url)
    return LogOnlyWhatsAppProvider()
