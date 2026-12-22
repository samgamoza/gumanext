"""Is this number a business landline? Asked of a paid lookup service, because no listing says.

US federal rules (47 CFR 64.1200(a)) forbid AI-voice sales calls without consent to mobiles, to homes and to a few
other lines, but not to an ordinary business landline. That only helps for a number known to be one, now: people
move landline numbers to mobiles. So an answer counts for two weeks, and "don't know" counts as no.

Nothing is looked up unless a provider is configured, and only for a call that would otherwise be allowed: each
lookup costs money.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import PhoneLineCheck

logger = logging.getLogger("gumanext.phone_lines")

VALID_FOR = timedelta(days=14)
TWILIO_LOOKUP = "https://lookups.twilio.com/v2/PhoneNumbers/"

# Tests replace this to route lookups through httpx.MockTransport.
http_client_factory: Callable[[], httpx.Client] = lambda: httpx.Client(timeout=10.0)  # noqa: E731


class PhoneLineService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    @property
    def configured(self) -> bool:
        s = self.settings
        return s.line_lookup_provider == "twilio" and bool(s.twilio_account_sid and s.twilio_auth_token)

    def is_business_landline(self, phone: str | None) -> bool:
        """True only for a number confirmed, in the last two weeks, as a landline registered to a business."""
        if not phone or not phone.isdigit():
            return False
        check = self.db.scalar(select(PhoneLineCheck).where(PhoneLineCheck.number == phone))
        if check is None or datetime.now(UTC) - self._utc(check.checked_at) > VALID_FOR:
            check = self._look_up(phone, check)
        return check is not None and check.line_type == "landline" and check.owner_type == "business"

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)  # SQLite returns naive times

    def _look_up(self, phone: str, stale: PhoneLineCheck | None) -> PhoneLineCheck | None:
        if not self.configured:
            return None
        try:
            with http_client_factory() as client:
                s = self.settings
                response = client.get(
                    f"{TWILIO_LOOKUP}+{phone}", params={"Fields": "line_type_intelligence,caller_name"},
                    auth=(s.twilio_account_sid or "", s.twilio_auth_token or ""))
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Never the number or the credentials in the log (core/logging.py quiets httpx).
            logger.warning("phone line lookup failed: %s", type(exc).__name__)
            return None
        line = (data.get("line_type_intelligence") or {}).get("type")
        owner = (data.get("caller_name") or {}).get("caller_type")
        check = stale or PhoneLineCheck(number=phone)
        check.line_type, check.owner_type = str(line or "unknown").lower()[:32], str(owner or "unknown").lower()[:32]
        check.provider, check.checked_at = "twilio", datetime.now(UTC)
        self.db.add(check)
        self.db.flush()
        return check
