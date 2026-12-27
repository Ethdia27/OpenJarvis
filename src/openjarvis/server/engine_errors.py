"""Plain wording for the model-provider errors people meet in normal use."""

from __future__ import annotations

from typing import Optional

_MESSAGES = {
    401: "The model provider rejected your API key. Check the key in Settings.",
    402: (
        "Your account with the model provider is out of credit. Add credit, or "
        "choose a free model."
    ),
    429: (
        "The model has reached its usage limit. Please try again in a minute. "
        "Free models also have a daily limit."
    ),
}


def plain_engine_error(exc: BaseException) -> Optional[str]:
    """Return a short message for *exc*, or None if it is not a known case."""
    current: Optional[BaseException] = exc
    while current is not None:
        message = _MESSAGES.get(getattr(current, "status_code", None) or 0)
        if message:
            return message
        current = current.__cause__
    return None
