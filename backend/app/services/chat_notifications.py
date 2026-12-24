"""Emails to a business owner about what its website assistant did.

The owner never sees the visitors, so without these the free helper would work in silence and look like nothing.
Five emails, each sent once for what it reports: the first question it answered, a question it couldn't answer (at
most one a day), a visitor who left their details (only for plans without automations, which have their own lead
alerts), the month's allowance running out, and a weekly summary. Every one is switched off by
`ChatbotSettings.notify_owner`. A failed send never breaks the chat.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Business, ChatbotSettings, ChatConversation, ChatMessage, Customer, User
from app.services.entitlements import plan_for_business
from app.services.notifications import EmailMessage
from app.services.providers import providers

logger = logging.getLogger("gumanext.chat_notifications")

DIGEST_DAYS = 7
ANSWER_STRATEGIES = ("llm", "retrieval")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class ChatNotifier:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Sending -----------------------------------------------------------------------------
    def _owner_email(self, business_id: uuid.UUID) -> str | None:
        customer = self.db.scalar(select(Customer).where(Customer.business_id == business_id))
        user = self.db.get(User, customer.user_id) if customer else None
        if user and user.email:
            return user.email
        business = self.db.get(Business, business_id)
        return business.email if business else None

    def _send(self, business: Business, subject: str, body: str) -> bool:
        to = self._owner_email(business.id)
        if not to:
            return False
        link = f"{self.settings.frontend_url.rstrip('/')}/portal/assistant"
        text = (f"{body}\n\nSee every conversation: {link}\n"
                f"To stop these emails, turn them off on that page.\n\n{self.settings.brand_name}")
        try:
            providers.email.send(EmailMessage(to=to, subject=subject, text=text))
        except Exception:  # noqa: BLE001 - an email problem must never fail a visitor's chat
            logger.exception("assistant email to the owner of %s failed", business.id)
            return False
        return True

    # --- What the assistant did --------------------------------------------------------------
    def first_answer(self, business: Business, row: ChatbotSettings, question: str, answer: str) -> None:
        if not row.notify_owner or row.first_answer_notified_at is not None:
            return
        if self._send(
            business, f"Your website just answered a customer's question ({business.name})",
            "A visitor to your website asked a question and your assistant answered it, from your own information.\n\n"
            f"They asked: {question}\nIt replied: {answer}\n\n"
            "If the answer isn't right, change what the assistant knows and it will use that from now on.",
        ):
            row.first_answer_notified_at = datetime.now(UTC)

    def missed_question(self, business: Business, row: ChatbotSettings, question: str,
                        now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        if not row.notify_owner or (row.question_notified_at is not None
                                    and now - _aware(row.question_notified_at) < timedelta(days=1)):
            return
        if self._send(
            business, f"A customer asked something your website couldn't answer ({business.name})",
            f"They asked: {question}\n\nYour assistant didn't guess. It asked them to leave their details.\n\n"
            "Write the answer once, under \"Questions waiting for you\", and it will know it next time. We'll write "
            "about new questions at most once a day.",
        ):
            row.question_notified_at = now

    def lead(self, business: Business, details: dict[str, str], message: str) -> None:
        """A visitor left a name, phone or email. Business owners already get this from their automations."""
        row = self.db.get(ChatbotSettings, business.id)
        if row is None or not row.notify_owner:
            return
        features, _ = plan_for_business(self.db, business.id)
        if features.get("automation"):
            return
        who = ", ".join(f"{k}: {v}" for k, v in details.items()) or "no details"
        self._send(business, f"A visitor left their details on your website ({business.name})",
                   f"Someone talking to your website assistant left their details.\n\n{who}\n"
                   f"They wrote: {message}\n\nThey are saved in your customer list.")

    def allowance_reached(self, business: Business, row: ChatbotSettings, limit: int,
                          now: datetime | None = None) -> None:
        month = (now or datetime.now(UTC)).strftime("%Y-%m")
        if not row.notify_owner or row.allowance_notified_month == month:
            return
        if self._send(
            business, f"Your website assistant has used this month's {limit} free conversations",
            f"Your assistant answered {limit} conversations this month, the most the free plan includes.\n\n"
            "Visitors can still write to your site: it now asks them for a phone number or email and passes it on "
            "to you, but it won't answer their questions until next month.\n\n"
            "The Business plan has no monthly limit, so it keeps answering your customers.",
        ):
            row.allowance_notified_month = month

    # --- Weekly summary ----------------------------------------------------------------------
    def weekly(self, now: datetime | None = None) -> dict[str, int]:
        """One email per owner a week, only if the assistant had conversations since the last one."""
        from app.services.chatbot_service import ChatbotService

        now = now or datetime.now(UTC)
        sent = skipped = 0
        rows = self.db.scalars(select(ChatbotSettings).where(ChatbotSettings.enabled.is_(True),
                                                             ChatbotSettings.notify_owner.is_(True))).all()
        for row in rows:
            since = _aware(row.last_digest_at or row.created_at)
            business = self.db.get(Business, row.business_id)
            if business is None or now - since < timedelta(days=DIGEST_DAYS):
                skipped += 1
                continue
            # A second of slack: SQLite stamps whole seconds and compares dates as text, so "…:21" < "…:21.000000".
            stats = self._stats(row.business_id, since.replace(microsecond=0) - timedelta(seconds=1))
            if not stats["conversations"]:
                skipped += 1
                continue
            usage = ChatbotService(self.db, self.settings).usage(row.business_id, now)
            lines = [f"In the last {max(1, (now - since).days)} days, your website assistant had "
                     f"{stats['conversations']} conversation(s):",
                     f"  - questions it answered: {stats['answered']}",
                     f"  - questions it couldn't answer, so it asked for the visitor's details: {stats['handoffs']}",
                     f"  - visitors who left their phone or email: {stats['leads']}"]
            if usage.limit is not None:
                lines.append(f"\nThis month: {usage.answered} of {usage.limit} free conversations used.")
                if usage.missed:
                    lines.append(f"{usage.missed} visitor(s) came after the allowance ran out. "
                                 "The Business plan answers them too.")
            subject = (f"Your website answered {stats['answered']} question(s) this week ({business.name})"
                       if stats["answered"] else f"What your website assistant did this week ({business.name})")
            if self._send(business, subject, "\n".join(lines)):
                row.last_digest_at = now
                sent += 1
            else:
                skipped += 1
        self.db.flush()
        return {"sent": sent, "skipped": skipped}

    def _stats(self, business_id: uuid.UUID, since: datetime) -> dict[str, int]:
        def conversations(*extra) -> int:
            return self.db.scalar(select(func.count()).select_from(ChatConversation).where(
                ChatConversation.business_id == business_id, ChatConversation.channel == "site",
                ChatConversation.started_at >= since, *extra)) or 0

        def replies(*strategies: str) -> int:
            return self.db.scalar(select(func.count()).select_from(ChatMessage).join(ChatConversation).where(
                ChatConversation.business_id == business_id, ChatConversation.channel == "site",
                ChatMessage.role == "assistant", ChatMessage.created_at >= since,
                ChatMessage.strategy.in_(strategies))) or 0

        return {"conversations": conversations(), "leads": conversations(ChatConversation.lead_captured.is_(True)),
                "answered": replies(*ANSWER_STRATEGIES), "handoffs": replies("handoff")}
