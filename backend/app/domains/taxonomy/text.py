"""Text handling for classification: one normalization for terms and seller text, and redaction before any AI call."""

from __future__ import annotations

import re
import unicodedata

_NON_WORD = re.compile(r"[^a-z0-9&/]+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
_PHONE = re.compile(r"(?:\+?\d[\d\s().-]{6,}\d)")


def normalize(text: str | None) -> str:
    """Lowercase, strip accents, and turn every run of punctuation into one space.

    "Panadería Sari-Sari!" -> "panaderia sari sari". Terms in the taxonomy and seller text pass through the same
    function, so they compare as equals."""
    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return _NON_WORD.sub(" ", folded).strip()


def tokens(text: str) -> list[str]:
    return normalize(text).split()


def redact(text: str) -> str:
    """Remove emails, links and phone numbers. Used before seller text leaves for an AI provider: the model needs
    to know what the business does, not how to reach its owner."""
    text = _EMAIL.sub("[email]", text)
    text = _URL.sub("[link]", text)
    return _PHONE.sub("[phone]", text)
