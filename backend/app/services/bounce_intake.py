"""Bounce and complaint intake: read what the mailboxes got back and stop writing to those addresses.

Outreach mailboxes receive two kinds of automatic reports about emails we sent:

* a **delivery status notification** (RFC 3464, `multipart/report; report-type=delivery-status`): a recipient with
  `Action: failed` and a `Status: 5.x.x` is a hard bounce (the address does not exist or refuses mail). A `4.x.x`
  status is temporary and is ignored.
* a **feedback report** (RFC 5965, `report-type=feedback-report`) when the recipient presses "this is spam".

Either way the address is put on the do-not-contact list at once (reason `bounced` or `complaint`), the message it
answers is marked (`OutreachMessage.feedback`), and the email test's stop rules (`services/email_test.py`) read those
marks. Mailboxes are read over IMAP (`Mailbox.imap_host`); a mailbox without one is skipped. Nothing is deleted.
"""

from __future__ import annotations

import contextlib
import email
import imaplib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from email import policy
from email.message import Message
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Mailbox, Settings
from app.core.exceptions import ValidationFailedError
from app.domains.business_discovery.normalization import normalize_email
from app.domains.outreach.enums import MessageStatus
from app.domains.outreach.suppression import SuppressionKind, SuppressionReason
from app.models import OutreachMessage
from app.services.support import SYSTEM
from app.services.suppression_service import SuppressionService

logger = logging.getLogger("gumanext.bounces")


@dataclass(frozen=True)
class Feedback:
    kind: str  # "bounced" | "complaint"
    address: str
    detail: str = ""


def _address(value: str | None) -> str | None:
    """`rfc822; someone@example.com` or `<someone@example.com>` or a bare address, normalized."""
    if not value:
        return None
    text = value.split(";", 1)[1] if ";" in value else value
    return normalize_email(text.strip().strip("<>").strip())


def _blocks(part: Message) -> list[Message]:
    payload = part.get_payload()
    return [p for p in payload if isinstance(p, Message)] if isinstance(payload, list) else []


def parse_feedback(raw: bytes) -> Feedback | None:
    """What an automatic report says, or None when the message is anything else (a reply, an auto-reply, a
    temporary delay)."""
    message = email.message_from_bytes(raw, policy=policy.default)
    if message.get_content_type() != "multipart/report":
        return None
    report_type = (message.get_param("report-type") or "").lower()
    for part in message.walk():
        kind = part.get_content_type()
        if report_type == "delivery-status" and kind == "message/delivery-status":
            for block in _blocks(part):  # first block is about the message, the rest about each recipient
                action = (block.get("Action") or "").strip().lower()
                status = (block.get("Status") or "").strip()
                address = _address(block.get("Final-Recipient") or block.get("Original-Recipient"))
                if address and action == "failed" and status.startswith("5"):
                    note = (block.get("Diagnostic-Code") or "")[:200]
                    return Feedback("bounced", address, f"{status} {note}".strip())
        elif report_type == "feedback-report" and kind == "message/feedback-report":
            blocks = _blocks(part)
            fields = blocks[0] if blocks else part
            address = _address(fields.get("Original-Rcpt-To") or fields.get("Removal-Recipient"))
            if address is None:  # fall back to the To: of the embedded copy of our message
                for inner in message.walk():
                    if inner.get_content_type() in ("message/rfc822", "text/rfc822-headers"):
                        for copy in _blocks(inner) or [inner]:
                            address = _address(copy.get("To"))
                            if address:
                                break
            if address:
                return Feedback("complaint", address, (fields.get("Feedback-Type") or "")[:50])
    return None


class MailReader(Protocol):
    def fetch_unseen(self, mailbox: Mailbox) -> list[bytes]: ...


class ImapReader:
    """Reads the unread messages of a mailbox's inbox (they become read, so each is handled once)."""

    def fetch_unseen(self, mailbox: Mailbox) -> list[bytes]:
        found: list[bytes] = []
        with imaplib.IMAP4_SSL(mailbox.imap_host or "", mailbox.imap_port) as imap:
            imap.login(mailbox.imap_user or mailbox.smtp_user or mailbox.address,
                       mailbox.imap_password or mailbox.smtp_password or "")
            imap.select("INBOX")
            _, data = imap.search(None, "UNSEEN")
            for number in (data[0] or b"").split():
                _, parts = imap.fetch(number, "(RFC822)")
                found.extend(bytes(p[1]) for p in parts if isinstance(p, tuple))
        return found


class BounceIntake:
    def __init__(self, db: Session, settings: Settings, now: datetime | None = None,
                 reader: MailReader | None = None) -> None:
        self.db = db
        self.settings = settings
        self.now = now or datetime.now(UTC)
        self.reader = reader or ImapReader()
        self.suppressions = SuppressionService(db)

    def run(self) -> dict[str, int]:
        stats = {"mailboxes": 0, "read": 0, "bounced": 0, "complaints": 0, "errors": 0}
        for mailbox in self.settings.mailboxes:
            if not mailbox.imap_host:
                continue
            stats["mailboxes"] += 1
            try:
                raws = self.reader.fetch_unseen(mailbox)
            except Exception:  # noqa: BLE001 - one unreachable mailbox must not stop the others
                logger.exception("bounce intake: could not read %s", mailbox.address)
                stats["errors"] += 1
                continue
            for raw in raws:
                stats["read"] += 1
                feedback = parse_feedback(raw)
                if feedback is not None:
                    self.apply(feedback)
                    stats["bounced" if feedback.kind == "bounced" else "complaints"] += 1
        self.db.commit()
        return stats

    def apply(self, feedback: Feedback) -> None:
        """Stop writing to the address and mark the email it answers. Doesn't commit."""
        reason = SuppressionReason.BOUNCED if feedback.kind == "bounced" else SuppressionReason.COMPLAINT
        with contextlib.suppress(ValidationFailedError):  # an address we can't even store: nothing to block
            self.suppressions.add(SuppressionKind.EMAIL, feedback.address, reason, SYSTEM,
                                  note=feedback.detail or None, commit=False)
        message = self.db.scalar(select(OutreachMessage).where(
            OutreachMessage.status == MessageStatus.SENT,
            func.lower(OutreachMessage.recipient) == feedback.address.lower(),
            OutreachMessage.feedback.is_(None)).order_by(OutreachMessage.sent_at.desc()).limit(1))
        if message is not None:
            message.feedback, message.feedback_at = feedback.kind, self.now
