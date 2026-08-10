"""WhatsApp bridge webhook for inbound teacher messages.

The bridge (a free WhatsApp Web bot) forwards every inbound teacher message
to this endpoint. Authentication uses the shared ``WHATSAPP_WEBHOOK_TOKEN``
so an unauthenticated bridge cannot impersonate teachers. Replies are both
delivered back through the provider adapter and returned in the response
body so a synchronous bridge can deliver them directly.
"""

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app.api.dependencies import SessionDep
from app.core.config import get_settings
from app.schemas.leave_record import LeaveRecordIngest
from app.schemas.whatsapp import WhatsAppWebhookResponse
from app.services.whatsapp import WhatsAppBotService
from app.whatsapp.providers import get_whatsapp_provider

router = APIRouter(prefix="/whatsapp")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing webhook token",
    )


@router.post(
    "/webhook",
    response_model=WhatsAppWebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Receive an inbound teacher WhatsApp message",
)
def whatsapp_webhook(
    session: SessionDep,
    data: LeaveRecordIngest,
    x_webhook_token: Annotated[str | None, Header(alias="X-Webhook-Token")] = None,
) -> WhatsAppWebhookResponse:
    """Record a leave message sent by a teacher and compose a friendly reply."""
    settings = get_settings()
    configured = (
        settings.whatsapp_webhook_token.get_secret_value()
        if settings.whatsapp_webhook_token
        else None
    )
    token_missing = not configured or not x_webhook_token
    if token_missing or not hmac.compare_digest(x_webhook_token, configured):
        raise _unauthorized()

    bot = WhatsAppBotService(session=session, provider=get_whatsapp_provider())
    return bot.handle_inbound(data)
