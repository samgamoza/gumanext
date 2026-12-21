"""Plain words for a request that failed validation.

Pydantic's own messages are written for developers ("value is not a valid email address: The part after the
@-sign is a special-use or reserved name..."). These reach owners on a phone and staff in the console, so each
error is turned into one short sentence that names the field the way the forms do.
"""

from __future__ import annotations

from typing import Any

# What the forms call each field. Anything not listed is named by its last part, with underscores as spaces.
FIELD_LABELS = {
    "claimant_email": "email address", "owner_email": "email address", "email": "email address",
    "claimant_phone": "mobile number", "owner_phone": "mobile number", "phone": "mobile number",
    "claimant_name": "name", "owner_name": "name", "full_name": "name",
    "business_name": "business name", "password": "password", "new_password": "password",
    "subdomain": "website address", "otp": "code", "code": "code",
}


def _label(loc: tuple[Any, ...] | list[Any]) -> str:
    names = [part for part in loc if isinstance(part, str) and part not in ("body", "query", "path")]
    if not names:
        return "request"
    return FIELD_LABELS.get(names[-1], names[-1].replace("_", " "))


def plain_message(error: dict[str, Any]) -> str:
    """One sentence a person can act on, for one Pydantic error."""
    label = _label(error.get("loc", ()))
    kind = str(error.get("type", ""))
    context = error.get("ctx") or {}
    if kind == "missing":
        return f"The {label} is missing."
    if "email" in label and kind == "value_error":
        return "That email address doesn't look right. Check it and try again."
    if kind == "string_too_short":
        return f"The {label} is too short. It needs at least {context.get('min_length')} characters."
    if kind == "string_too_long":
        return f"The {label} is too long. It can be at most {context.get('max_length')} characters."
    if kind in ("enum", "literal_error"):
        return f"Choose one of the options for the {label}."
    if kind in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        return f"The {label} is outside the allowed range."
    if kind == "json_invalid":
        return "The request could not be read."
    return f"The {label} doesn't look right. Check it and try again."


def plain_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The response body's `detail`: where each error is, and what to tell the person."""
    return [{"loc": list(e.get("loc", ())), "msg": plain_message(e)} for e in errors]
