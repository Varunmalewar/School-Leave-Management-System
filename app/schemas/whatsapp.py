"""WhatsApp webhook request and reply schemas."""

from typing import Literal

from pydantic import BaseModel


class WhatsAppWebhookResponse(BaseModel):
    """Outcome of processing one inbound teacher message.

    The ``reply`` field is the friendly text a WhatsApp bridge should deliver
    back to the sender. ``record_id`` is set when a leave record was persisted.
    """

    status: Literal["processed", "ignored"] = "processed"
    reply: str | None = None
    record_id: int | None = None
