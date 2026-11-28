"""Shared validation for client-supplied text."""

import re

from pydantic import field_validator
from sqlmodel import SQLModel

NUL = "\x00"
# NUL cannot be stored in PostgreSQL text. Unpaired surrogates (possible via JSON
# escapes) cannot be encoded as UTF-8 at all.
_UNSUPPORTED = re.compile("[\x00\ud800-\udfff]")


def reject_unsupported_text(value: object) -> object:
    """Make unusable text a client error (422) instead of a crash (500)."""
    if isinstance(value, str) and _UNSUPPORTED.search(value):
        raise ValueError("Text must not contain NUL or unpaired surrogate characters")
    return value


class TextInputModel(SQLModel):
    """Base for request models with client-supplied text."""

    _supported_text = field_validator("*", mode="before", check_fields=False)(
        reject_unsupported_text
    )
