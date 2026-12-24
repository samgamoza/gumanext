"""Whether a business's customer wants its automatic messages, and the link that lets them say so.

Covers automatic follow-ups and emails an owner sends from the portal. Messages about a booking the customer made
(sent, approved, moved, cancelled) still go out: they asked for those.

A customer's own choice is also kept by address (`message_stops`), so no edit of the contact can undo it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_token, read_signed_id, sign_id
from app.models import Business, Contact, MessageStop

PURPOSE = "contact-messages"
STOPPED_REASON = "asked not to get automatic messages"


class MessagePreferences:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def token(self, contact: Contact) -> str:
        return sign_id(PURPOSE, contact.id)

    def email_extras(self, contact: Contact, business: Business) -> tuple[str, dict[str, str]]:
        """(footer, headers) for a message to this person: how to stop them, and replies that reach the business."""
        token = self.token(contact)
        footer = (f"\n\n--\nThis message was sent for {business.name}. To stop automatic messages from them: "
                  f"{self.settings.frontend_url.rstrip('/')}/messages/{token}")
        one_click = f"{self.settings.api_public_url.rstrip('/')}/api/v1/public/messages/{token}/stop"
        headers = {"List-Unsubscribe": f"<{one_click}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
        if business.email:
            headers["Reply-To"] = business.email
        return footer, headers

    def by_token(self, token: str) -> Contact:
        contact_id = read_signed_id(PURPOSE, token)
        contact = self.db.get(Contact, contact_id) if contact_id else None
        if contact is None:
            raise NotFoundError("This link doesn't work any more")
        return contact

    def describe(self, contact: Contact) -> dict[str, Any]:
        business = self.db.get(Business, contact.business_id)
        return {"business_name": business.name if business else "", "stopped": contact.messages_stopped_at is not None}

    def stop(self, contact: Contact, by: str) -> None:
        """`by`: "customer" or "owner". The customer's own choice replaces the owner's, never the other way round."""
        if contact.messages_stopped_at is None or by == "customer":
            contact.messages_stopped_at = contact.messages_stopped_at or datetime.now(UTC)
            contact.messages_stopped_by = by
        if by == "customer":
            known = self._stops(contact)
            self.db.add_all(MessageStop(business_id=contact.business_id, address_hash=h)
                            for h in self._hashes(contact) if h not in known)
            self.db.flush()

    @staticmethod
    def _hashes(contact: Contact) -> list[str]:
        return [hash_token(address) for address in (contact.email, contact.phone) if address]

    def _stops(self, contact: Contact) -> set[str]:
        return set(self.db.scalars(select(MessageStop.address_hash).where(
            MessageStop.business_id == contact.business_id, MessageStop.address_hash.in_(self._hashes(contact)))))

    def apply(self, contact: Contact) -> None:
        """A contact that is new, or whose email or phone changed: does the address belong to someone who said stop?"""
        if contact.messages_stopped_by != "customer" and self._stops(contact):
            self.stop(contact, "customer")

    def resume(self, contact: Contact, by: str) -> None:
        if by != "customer" and contact.messages_stopped_by == "customer":
            raise ConflictError("They asked to stop these messages, so only they can turn them back on.",
                                code="stopped_by_customer")
        contact.messages_stopped_at = contact.messages_stopped_by = None
        if by == "customer":
            self.db.execute(delete(MessageStop).where(
                MessageStop.business_id == contact.business_id, MessageStop.address_hash.in_(self._hashes(contact))))

    def stop_phone(self, phone: str) -> None:
        """STOP sent to our number: every business's messages come from it, so it stops them all."""
        for contact in self.db.scalars(select(Contact).where(Contact.phone == phone)):
            self.stop(contact, "customer")
