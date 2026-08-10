"""Phone-number normalization for WhatsApp identity lookups."""

import re

from pydantic_core import PydanticCustomError

_SEPARATORS = re.compile(r"[\s().-]+")
_E164 = re.compile(r"^\+[1-9]\d{6,14}$")


def normalize_whatsapp_phone_number(value: str) -> str:
    """Normalize an international WhatsApp number to strict E.164 format.

    A leading `00` international prefix is accepted and converted to `+`.
    National-only numbers are intentionally rejected because the system must
    identify a teacher unambiguously across WhatsApp integrations.
    """
    normalized = _SEPARATORS.sub("", value.strip())
    if normalized.startswith("00"):
        normalized = f"+{normalized[2:]}"
    if not _E164.fullmatch(normalized):
        raise PydanticCustomError(
            "invalid_e164_phone",
            "phone_number must be an international E.164 number, for example +919876543210",
        )
    return normalized
