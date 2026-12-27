"""AI chatbot application service: settings, knowledge base, conversations, lead capture."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.security import generate_url_token, hash_token
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.booking import chat_dialog
from app.domains.booking.availability import describe_hours
from app.domains.chatbot.guardrails import MAX_TURNS_PER_CONVERSATION, clean_message, extract_contact
from app.domains.chatbot.knowledge import KnowledgeItem, entries_from_content
from app.domains.crm.enums import ActivityType, ContactSource
from app.domains.usage.events import UsageKind
from app.domains.website_factory.enums import WebsiteStatus
from app.models import BookingSettings, Business, ChatbotSettings, ChatConversation, ChatMessage, KnowledgeEntry
from app.repositories.repositories import WebsiteRepository
from app.services.chat_booking import ChatBooking
from app.services.chat_notifications import ANSWER_STRATEGIES, ChatNotifier
from app.services.crm_service import CrmService
from app.services.entitlements import plan_for_business, refresh_site, site_waiting
from app.services.question_service import QuestionService
from app.services.support import Actor, EventType, record_event
from app.services.usage_service import UsageService


@dataclass(frozen=True)
class ChatReply:
    session_token: str
    reply: str
    strategy: str
    options: list[str] = field(default_factory=list)  # answers to show as buttons
    link: str | None = None  # the visitor's own booking page; shown to them, never stored with the conversation


@dataclass(frozen=True)
class ChatUsage:
    """This calendar month's conversations. `limit` is None when the plan has no limit."""

    month: str  # "2026-12"
    answered: int  # conversations the assistant answered (counted against the allowance)
    missed: int  # conversations that started after the allowance ran out
    limit: int | None

    @property
    def remaining(self) -> int | None:
        return None if self.limit is None else max(0, self.limit - self.answered)


def _month_start(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def over_allowance_reply(business_name: str) -> str:
    return (f"Thanks for your message! I can't answer questions right now, but leave your name and a phone "
            f"number or email and {business_name} will get back to you.")


class ChatbotService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Settings ----------------------------------------------------------------------------
    def settings_for(self, business_id: uuid.UUID) -> ChatbotSettings:
        row = self.db.get(ChatbotSettings, business_id)
        if row is None:
            row = ChatbotSettings(business_id=business_id)
            self.db.add(row)
            self.db.flush()
        return row

    def update_settings(self, business: Business, changes: dict[str, Any], actor: Actor) -> ChatbotSettings:
        row = self.settings_for(business.id)
        before = (row.enabled, row.greeting)
        for name, value in changes.items():
            setattr(row, name, value)
        if row.enabled and not self._has_website_knowledge(business.id):
            self.rebuild_knowledge(business)
        if (row.enabled, row.greeting) != before or site_waiting(self.db, business.id):
            refresh_site(self.db, self.settings, business.id, actor)
        self.db.commit()
        return row

    def enable_for_claim(self, business: Business) -> bool:
        """Switch the assistant on for a business that has just been claimed. The caller rebuilds the site so the
        chat widget appears, and commits."""
        row = self.settings_for(business.id)
        if row.enabled:
            return False
        row.enabled = True
        self.rebuild_knowledge(business)
        return True

    def enable_existing(self, business: Business, actor: Actor) -> bool:
        """For a site claimed before the free helper existed: only when the owner never touched the assistant."""
        if self.db.get(ChatbotSettings, business.id) is not None:
            return False
        self.update_settings(business, {"enabled": True}, actor)
        return True

    # --- Allowance ---------------------------------------------------------------------------
    def usage(self, business_id: uuid.UUID, now: datetime | None = None) -> ChatUsage:
        now = (now or datetime.now(UTC)).astimezone(UTC)
        start = _month_start(now)

        def count(over: bool) -> int:
            return self.db.scalar(select(func.count()).select_from(ChatConversation).where(
                ChatConversation.business_id == business_id, ChatConversation.channel == "site",
                ChatConversation.started_at >= start, ChatConversation.over_allowance.is_(over))) or 0

        features, _ = plan_for_business(self.db, business_id)
        limit = features.get("ai_chat_monthly_conversations")
        return ChatUsage(now.strftime("%Y-%m"), count(False), count(True), int(limit) if limit else None)

    # --- Knowledge base ----------------------------------------------------------------------
    def _has_website_knowledge(self, business_id: uuid.UUID) -> bool:
        return self.db.scalar(select(KnowledgeEntry.id).where(KnowledgeEntry.business_id == business_id,
                                                              KnowledgeEntry.source == "website").limit(1)) is not None

    def refresh_if_enabled(self, business: Business) -> None:
        """Keep website-derived knowledge in sync after the owner edits site content."""
        row = self.db.get(ChatbotSettings, business.id)
        if row is not None and row.enabled:
            self.rebuild_knowledge(business)

    def rebuild_knowledge(self, business: Business) -> int:
        """Regenerate the website-derived entries (custom entries are kept)."""
        website = WebsiteRepository(self.db).by_business(business.id)
        repo = WebsiteRepository(self.db)
        content = {k: r.content for k, r in repo.content_map(website.id).items()} if website else {}
        self.db.execute(delete(KnowledgeEntry).where(KnowledgeEntry.business_id == business.id,
                                                     KnowledgeEntry.source == "website"))
        entries = entries_from_content(business.name, content, {
            "phone": business.phone, "country": business.country, "email": business.email, "address": business.address,
            "city": business.city, "province": business.province,
        })
        if hours := self._hours_entry(business.id):
            entries.append(hours)
        for entry in entries:
            self.db.add(KnowledgeEntry(business_id=business.id, source="website", section=entry["section"],
                                       title=entry["title"][:300], content=entry["content"]))
        self.db.flush()
        return len(entries)

    def _hours_entry(self, business_id: uuid.UUID) -> dict[str, str] | None:
        """The hours the owner set for bookings, once booking is on. Never the unsaved defaults: nobody chose those."""
        row = self.db.get(BookingSettings, business_id)
        features, _ = plan_for_business(self.db, business_id)
        if row is None or not row.enabled or not has_feature(features, Feature.BOOKING):
            return None
        services = ", ".join(f"{s['name']} ({s['duration_minutes']} min)" for s in row.services)
        return {"title": "When are you open? Opening hours, open days and booking times", "section": "hours",
                "content": f"Booking hours: {describe_hours(row.weekly_hours)} You can book: {services}."}

    def knowledge(self, business_id: uuid.UUID) -> Sequence[KnowledgeEntry]:
        return self.db.scalars(select(KnowledgeEntry).where(KnowledgeEntry.business_id == business_id)
                               .order_by(KnowledgeEntry.source, KnowledgeEntry.created_at)).all()

    def add_entry(self, business_id: uuid.UUID, title: str, content: str) -> KnowledgeEntry:
        entry = KnowledgeEntry(business_id=business_id, source="custom", title=title, content=content)
        self.db.add(entry)
        self.db.commit()
        return entry

    def entry(self, business_id: uuid.UUID, entry_id: uuid.UUID) -> KnowledgeEntry:
        entry = self.db.get(KnowledgeEntry, entry_id)
        if entry is None or entry.business_id != business_id:
            raise NotFoundError("Knowledge entry not found")
        return entry

    # --- Public chat -------------------------------------------------------------------------
    def _chat_site(self, subdomain: str) -> tuple[uuid.UUID, Business, ChatbotSettings]:
        website = WebsiteRepository(self.db).by_subdomain(subdomain)
        if website is None or website.status != WebsiteStatus.PUBLISHED:
            raise NotFoundError("Site not found")
        row = self.db.get(ChatbotSettings, website.business_id)
        features, _ = plan_for_business(self.db, website.business_id)
        if row is None or not row.enabled or not has_feature(features, Feature.AI_CHATBOT):
            raise NotFoundError("Chat is not available for this site")
        return website.id, website.business, row

    def chat(self, subdomain: str, session_token: str | None, message: str, ip: str | None) -> ChatReply:
        _, business, row = self._chat_site(subdomain)
        text = clean_message(message)
        conversation = None
        if session_token:
            conversation = self.db.scalar(select(ChatConversation).where(
                ChatConversation.session_token_hash == hash_token(session_token),
                ChatConversation.business_id == business.id, ChatConversation.channel == "site"))
        newly_over = False
        limit: int | None = None
        if conversation is None:
            usage = self.usage(business.id)
            limit = usage.limit
            newly_over = limit is not None and usage.answered >= limit  # the plan's allowance for the month is used
            session_token = generate_url_token()
            visitor = hashlib.sha256(f"{self.settings.jwt_secret_key}|{date.today()}|{ip}".encode()).hexdigest()
            conversation = ChatConversation(business_id=business.id, session_token_hash=hash_token(session_token),
                                            visitor_hash=visitor, over_allowance=newly_over)
            self.db.add(conversation)
            self.db.flush()
            if not newly_over:
                UsageService(self.db, self.settings).record(business.id, UsageKind.AI_CONVERSATION, "conversation",
                                                            conversation.id, source="chat")
        if conversation.message_count >= MAX_TURNS_PER_CONVERSATION:
            return ChatReply(session_token, row.handoff_message, "handoff")

        history = [(m.role, m.content) for m in conversation.messages][-6:]
        self.db.add(ChatMessage(conversation=conversation, role="user", content=text))

        lead_note = ""
        newly_lead = False
        details = extract_contact(text, business.country) if row.collect_leads else {}
        if details.get("email") or details.get("phone"):
            contact = CrmService(self.db, self.settings).capture(
                business.id, name=details.get("name") or "Chat visitor", email=details.get("email"),
                phone=details.get("phone"), source=ContactSource.CHATBOT, activity=ActivityType.CHAT,
                body=text, data={"conversation_id": str(conversation.id)},
            )
            if not conversation.lead_captured:
                newly_lead = True
                record_event(self.db, EventType.CHAT_LEAD_CAPTURED, "chat_conversation", conversation.id,
                             {"business_id": str(business.id)})
            conversation.contact_id = contact.id
            conversation.lead_captured = True
            lead_note = "Thanks! We've passed your details to the team and they'll get back to you soon."

        notifier = ChatNotifier(self.db, self.settings)
        if conversation.over_allowance:
            # No answers, no model: only a way for the visitor to leave their details. The owner is told.
            reply = lead_note or over_allowance_reply(business.name)
            self.db.add(ChatMessage(conversation=conversation, role="assistant", content=reply, strategy="handoff"))
            conversation.message_count += 2
            conversation.last_message_at = datetime.now(UTC)
            self.db.commit()
            if newly_over and limit is not None:
                notifier.allowance_reached(business, row, limit)
            if newly_lead:
                notifier.lead(business, details, text)
            self.db.commit()
            return ChatReply(session_token, reply, "handoff")

        ports = ChatBooking(self.db, self.settings, business, ip)
        turn = self._booking_turn(conversation, text, ports)
        if turn is not None and not turn.side_question:
            return self._say_booking(conversation, session_token, turn, ports, business, details if newly_lead else {},
                                     text)

        if not self._has_website_knowledge(business.id):
            self.rebuild_knowledge(business)
        items = [KnowledgeItem(str(e.id), e.title, e.content, e.section) for e in self.knowledge(business.id)]
        metering = UsageService(self.db, self.settings)
        answer = metering.chat_agent(business.id).answer(
            business=business.name, question=text, history=history, knowledge=items,
            greeting=row.greeting, handoff=row.handoff_message,
        )
        metering.record_answer(business.id, answer, "chat_message", uuid.uuid4(), source="chat")
        reply = answer.text
        missed = None
        if turn is None and not ports.services and chat_dialog.wants_booking(text):
            # They want to book and can't: worth the owner knowing, whether or not there was an answer.
            QuestionService(self.db, self.settings).note(business.id, conversation.id, text, kind="booking")
            if answer.strategy == "handoff":
                reply = (f"I can't book a time from here. Leave your name, a phone number or email and the day you'd "
                         f"like, and {business.name} will get back to you.")
        elif answer.strategy == "handoff" and not details:
            missed = QuestionService(self.db, self.settings).note(business.id, conversation.id, text)
        if turn is not None:  # a question in the middle of booking: answer it, then carry on
            reply = f"{reply}\n\n{turn.say}"
        elif lead_note:
            # A visitor who just left details shouldn't be asked for them again.
            reply = lead_note if answer.strategy in ("handoff", "greeting") else f"{answer.text}\n\n{lead_note}"

        self.db.add(ChatMessage(conversation=conversation, role="assistant", content=reply, strategy=answer.strategy,
                                sources=answer.sources, model=answer.model, prompt_tokens=answer.prompt_tokens,
                                completion_tokens=answer.completion_tokens, latency_ms=answer.latency_ms))
        conversation.message_count += 2
        conversation.last_message_at = datetime.now(UTC)
        self.db.commit()
        if answer.strategy in ANSWER_STRATEGIES:
            notifier.first_answer(business, row, text, answer.text)
        if missed is not None:
            notifier.missed_question(business, row, text)
        if newly_lead:
            notifier.lead(business, details, text)
        self.db.commit()
        return ChatReply(session_token, reply, answer.strategy, turn.options if turn is not None else [])

    def _booking_turn(self, conversation: ChatConversation, text: str,
                      ports: ChatBooking) -> chat_dialog.ChatTurn | None:
        """The booking part of the conversation, when there is one."""
        state = dict(conversation.booking_state or {})
        if not ports.services:  # booking was switched off, maybe halfway
            conversation.booking_state = {}
            return None
        if not state and not (chat_dialog.wants_booking(text) or chat_dialog.asks_for_openings(text, ports.today)):
            return None
        turn = chat_dialog.step(state, text, ports)
        conversation.booking_state = state
        return turn

    def _say_booking(self, conversation: ChatConversation, session_token: str, turn: chat_dialog.ChatTurn,
                     ports: ChatBooking, business: Business, new_lead: dict[str, str], text: str) -> ChatReply:
        self.db.add(ChatMessage(conversation=conversation, role="assistant", content=turn.say, strategy="booking"))
        conversation.message_count += 2
        conversation.last_message_at = datetime.now(UTC)
        if ports.contact_id is not None:
            conversation.contact_id, conversation.lead_captured = ports.contact_id, True
        self.db.commit()
        if new_lead and turn.booked is None:  # a finished booking has its own email
            ChatNotifier(self.db, self.settings).lead(business, new_lead, text)
            self.db.commit()
        return ChatReply(session_token, turn.say, "booking", turn.options, turn.booked.link if turn.booked else None)

    # --- Owner -------------------------------------------------------------------------------
    def conversations(self, business_id: uuid.UUID, limit: int = 100) -> Sequence[ChatConversation]:
        return self.db.scalars(select(ChatConversation).where(ChatConversation.business_id == business_id,
                                                                ChatConversation.channel == "site")
                               .order_by(ChatConversation.last_message_at.desc()).limit(limit)).all()

    def conversation(self, business_id: uuid.UUID, conversation_id: uuid.UUID) -> ChatConversation:
        conv = self.db.get(ChatConversation, conversation_id)
        if conv is None or conv.business_id != business_id or conv.channel != "site":
            raise NotFoundError("Conversation not found")
        return conv
