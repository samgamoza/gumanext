"""What happened in a business's portal, in numbers and plain sentences, and the needs that show in them.

Everything is counted from saved records. A need is only raised when customers did something that shows it (they asked
to book, wrote after the allowance ran out, waited for a reply), and it always says what they did.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domains.analytics.enums import SiteEventType
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.booking.chat_dialog import wants_booking
from app.domains.booking.enums import AppointmentStatus
from app.domains.crm.enums import ContactSource, ContactStage
from app.domains.usage.events import DEFINITIONS, Category, UsageKind
from app.models import (
    Appointment,
    BookingSettings,
    Business,
    ChatConversation,
    ChatMessage,
    Contact,
    ContactActivity,
    KnowledgeEntry,
    Lead,
    SiteEvent,
    UnansweredQuestion,
    Website,
)
from app.services.chat_notifications import ANSWER_STRATEGIES
from app.services.chatbot_service import ChatbotService
from app.services.entitlements import plan_for_business
from app.services.usage_service import UsageService

BOOKING_WISHES = 2  # one person asking to book is a message; two is a pattern
WAITING_PEOPLE = 3
TOP_QUESTIONS = 5


def count_of(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


class InsightsService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def _count(self, stmt) -> int:
        return self.db.scalar(stmt) or 0

    def report(self, business: Business, days: int = 30, now: datetime | None = None) -> dict[str, Any]:
        now = now or datetime.now(UTC)
        start = now - timedelta(days=days)
        features, _ = plan_for_business(self.db, business.id)
        detailed = has_feature(features, Feature.BUSINESS_INSIGHTS)
        usage = UsageService(self.db, self.settings).counts(business.id, start)
        inquiries, assistant = self._inquiries(business, start, days), self._assistant(business, start)
        bookings = self._bookings(business, start)
        page_views = self._count(select(func.count(SiteEvent.id)).join(Website).where(
            Website.business_id == business.id, SiteEvent.event_type == SiteEventType.PAGE_VIEW,
            SiteEvent.occurred_at >= start))
        return {
            "days": days, "detailed": detailed, "page_views": page_views, "inquiries": inquiries,
            "assistant": assistant, "bookings": bookings, "follow_ups_run": usage[UsageKind.AUTOMATION_EXECUTED.value],
            "summary": self._summary(days, page_views, inquiries, assistant, bookings),
            "needs": self._needs(business, start, now, features),
            "common_questions": self._common_questions(business, start) if detailed else None,
            "outcomes": [{"kind": d.kind.value, "label": d.label, "definition": d.definition,
                          "count": usage[d.kind.value]}
                         for d in DEFINITIONS.values() if d.category == Category.OUTCOME] if detailed else None,
        }

    def _inquiries(self, business: Business, start: datetime, days: int) -> dict[str, Any]:
        """New people who got in touch. Someone who writes twice is one person."""
        def by_source(since: datetime, until: datetime | None) -> dict[str, int]:
            stmt = select(Contact.source, func.count()).where(
                Contact.business_id == business.id, Contact.source != ContactSource.MANUAL,
                Contact.created_at >= since)
            if until is not None:
                stmt = stmt.where(Contact.created_at < until)
            return {s.value: n for s, n in self.db.execute(stmt.group_by(Contact.source)).all()}

        current, before = by_source(start, None), by_source(start - timedelta(days=days), start)
        # Compared only when the business was already here for the whole earlier period.
        created = business.created_at if business.created_at.tzinfo else business.created_at.replace(tzinfo=UTC)
        comparable = created <= start - timedelta(days=days)
        return {"total": sum(current.values()), "previous": sum(before.values()) if comparable else None,
                "by_source": current}

    def _assistant(self, business: Business, start: datetime) -> dict[str, int]:
        site = (ChatConversation.business_id == business.id, ChatConversation.channel == "site")
        conversations = select(func.count()).select_from(ChatConversation).where(
            *site, ChatConversation.started_at >= start)
        return {
            "conversations": self._count(conversations),
            "left_details": self._count(conversations.where(ChatConversation.lead_captured.is_(True))),
            "answered": self._count(select(func.count()).select_from(ChatMessage).join(ChatConversation).where(
                *site, ChatMessage.role == "assistant", ChatMessage.created_at >= start,
                ChatMessage.strategy.in_(ANSWER_STRATEGIES))),
            "waiting_questions": self._count(select(func.count()).select_from(UnansweredQuestion).where(
                UnansweredQuestion.business_id == business.id, UnansweredQuestion.status == "open",
                UnansweredQuestion.kind == "question")),
        }

    def _bookings(self, business: Business, start: datetime) -> dict[str, int]:
        """Bookings made in the period, by how they stand now."""
        found = dict(self.db.execute(select(Appointment.status, func.count()).where(
            Appointment.business_id == business.id, Appointment.created_at >= start)
            .group_by(Appointment.status)).all())
        return {"total": sum(found.values()), **{s.value: found.get(s, 0) for s in AppointmentStatus}}

    def _common_questions(self, business: Business, start: datetime) -> list[dict[str, Any]]:
        """What the assistant's answers were about, most asked first."""
        used: Counter[str] = Counter()
        for sources in self.db.scalars(select(ChatMessage.sources).join(ChatConversation).where(
                ChatConversation.business_id == business.id, ChatConversation.channel == "site",
                ChatMessage.role == "assistant", ChatMessage.created_at >= start,
                ChatMessage.strategy.in_(ANSWER_STRATEGIES)).order_by(ChatMessage.created_at.desc()).limit(2000)):
            used.update(str(s) for s in (sources or [])[:1])
        titles = {str(e.id): e.title for e in self.db.scalars(
            select(KnowledgeEntry).where(KnowledgeEntry.business_id == business.id))}
        return [{"topic": titles[k], "times": n} for k, n in used.most_common() if k in titles][:TOP_QUESTIONS]

    @staticmethod
    def _summary(days: int, page_views: int, inquiries: dict, assistant: dict, bookings: dict) -> list[str]:
        lines = []
        if page_views:
            lines.append(f"Your website was opened {count_of(page_views, 'time')} in the last {days} days.")
        if inquiries["total"]:
            before = inquiries["previous"]
            compared = f", against {before} in the {days} days before" if before is not None else ""
            lines.append(f"{count_of(inquiries['total'], 'new person', 'new people')} got in touch{compared}.")
        if assistant["conversations"]:
            lines.append(f"Your assistant had {count_of(assistant['conversations'], 'conversation')} and answered "
                         f"{count_of(assistant['answered'], 'question')}.")
        if bookings["total"]:
            done = f" {bookings['completed']} already done." if bookings["completed"] else ""
            lines.append(f"{count_of(bookings['total'], 'booking')} came in.{done}")
        return lines

    # --- Needs -------------------------------------------------------------------------------------
    def _needs(self, business: Business, start: datetime, now: datetime, features: dict[str, Any]) -> list[dict]:
        needs: list[dict[str, Any]] = []

        def need(key: str, title: str, evidence: str, href: str, feature: Feature | None = None) -> None:
            needs.append({"key": key, "title": title, "evidence": evidence, "href": href,
                          "feature": feature.value if feature else None,
                          "included": feature is None or has_feature(features, feature)})

        waiting = self._count(select(func.count()).select_from(UnansweredQuestion).where(
            UnansweredQuestion.business_id == business.id, UnansweredQuestion.status == "open",
            UnansweredQuestion.kind == "question"))
        if waiting and has_feature(features, Feature.AI_CHATBOT):
            need("questions", "Answer what your assistant couldn't",
                 f"{count_of(waiting, 'question')} from visitors {'is' if waiting == 1 else 'are'} waiting for you.",
                 "/portal/assistant#questions")

        booking = self.db.get(BookingSettings, business.id)
        if not (booking and booking.enabled and has_feature(features, Feature.BOOKING)):
            asked = self._booking_wishes(business, start)
            if asked >= BOOKING_WISHES:
                need("booking", "Let customers book a time themselves",
                     f"{asked} messages on your website asked to book.", "/portal/bookings", Feature.BOOKING)

        usage = ChatbotService(self.db, self.settings).usage(business.id, now)
        if usage.missed:
            visitors = count_of(usage.missed, "visitor")
            need("allowance", "Keep your assistant answering all month",
                 f"{visitors} wrote after this month's {usage.limit} conversations were used.", "/portal/billing")

        unanswered = self._waiting_people(business, now)
        if unanswered >= WAITING_PEOPLE:
            need("follow_up", "Reply faster with automatic follow-ups",
                 f"{unanswered} people have waited more than a day for a reply.", "/portal/automations",
                 Feature.AUTOMATION)
        return needs

    def _booking_wishes(self, business: Business, start: datetime) -> int:
        in_chat = self._count(select(func.coalesce(func.sum(UnansweredQuestion.times_asked), 0)).where(
            UnansweredQuestion.business_id == business.id, UnansweredQuestion.kind == "booking",
            UnansweredQuestion.status == "open", UnansweredQuestion.created_at >= start))
        messages = self.db.scalars(select(Lead.message).join(Website, Lead.website_id == Website.id).where(
            Website.business_id == business.id, Lead.created_at >= start).limit(500))
        return in_chat + sum(wants_booking(m or "") for m in messages)

    def _waiting_people(self, business: Business, now: datetime) -> int:
        answered = select(ContactActivity.contact_id).where(ContactActivity.created_by.is_not(None))
        return self._count(select(func.count()).select_from(Contact).where(
            Contact.business_id == business.id, Contact.source != ContactSource.MANUAL,
            Contact.stage == ContactStage.NEW, Contact.last_activity_at < now - timedelta(days=1),
            Contact.id.not_in(answered)))
