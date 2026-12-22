"""The mailboxes that send outreach email: who may send next, and how many each has sent today.

Cold email from one address burns its reputation fast, so the email test spreads sends over several real
mailboxes, each with a daily cap that starts low and grows while the mailbox warms up (`Mailbox.warmup_start`:
4 a day, then 2 more each day, up to `daily_cap`). A day is a UTC day. The pool never sends anything itself: it
only says which mailbox is next, or that none has room (the engine then waits for tomorrow).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Mailbox, Settings
from app.domains.outreach.enums import MessageStatus
from app.models import OutreachMessage

WARMUP_FIRST_DAY = 4
WARMUP_STEP = 2


def cap_today(mailbox: Mailbox, today: date) -> int:
    """How many emails this mailbox may send on `today`: 0 before its start day, the ramp after."""
    if mailbox.warmup_start is None:
        return mailbox.daily_cap
    days = (today - mailbox.warmup_start).days
    if days < 0:
        return 0
    return min(mailbox.daily_cap, WARMUP_FIRST_DAY + WARMUP_STEP * days)


@dataclass(frozen=True)
class MailboxStatus:
    address: str
    cap: int
    sent_today: int

    @property
    def room(self) -> int:
        return max(0, self.cap - self.sent_today)


class MailboxPool:
    def __init__(self, db: Session, settings: Settings, now: datetime | None = None) -> None:
        self.db = db
        self.mailboxes = settings.mailboxes
        self.now = now or datetime.now(UTC)

    @property
    def configured(self) -> bool:
        return bool(self.mailboxes)

    def sent_today(self) -> dict[str, int]:
        start = self.now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        rows = self.db.execute(
            select(OutreachMessage.sent_from, func.count()).where(
                OutreachMessage.sent_from.is_not(None), OutreachMessage.status == MessageStatus.SENT,
                OutreachMessage.sent_at >= start, OutreachMessage.sent_at < start + timedelta(days=1))
            .group_by(OutreachMessage.sent_from)).all()
        return {address: count for address, count in rows}

    def status(self) -> list[MailboxStatus]:
        today, sent = self.now.astimezone(UTC).date(), self.sent_today()
        return [MailboxStatus(m.address, cap_today(m, today), sent.get(m.address, 0)) for m in self.mailboxes]

    def pick(self) -> Mailbox | None:
        """The mailbox with the most room left today (spreads the load evenly), or None when all are full."""
        by_address = {m.address: m for m in self.mailboxes}
        best = max((s for s in self.status() if s.room > 0), key=lambda s: (s.room, s.address), default=None)
        return by_address[best.address] if best else None
