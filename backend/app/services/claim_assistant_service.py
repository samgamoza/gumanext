"""Claim assistant (A7c): an AI beside the private draft on `/start/<token>` that answers the owner's doubts.

It reuses the site chatbot's agent (BM25 retrieval, optionally phrased by the local LLM under the same grounding
guardrails) with a sales persona whose only facts are `domains/claims/assistant.py`, the plan catalogue and the
draft's profile. With AI off it answers with the matching fact verbatim.

* Conversations live in `chat_conversations` with `channel="claim"`, so they never appear in the owner's inbox.
* The owner's first question records `assistant_chat`; asking for a person (in words, or the button) creates a
  prospect task for the team and records `handoff_requested`. Both have `source=ai`, so A6 can report AI's share.
* Contact details the owner types are noted on the handoff for the team. They are not applied to the business:
  verification relies on the contacts on record (see `ClaimLinkService`).
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.security import generate_url_token, hash_token
from app.domains.chatbot.guardrails import MAX_TURNS_PER_CONVERSATION, clean_message, extract_contact
from app.domains.chatbot.knowledge import KnowledgeItem
from app.domains.claims import assistant as facts
from app.domains.sales import ActivitySource, ActivityType
from app.models import ChatConversation, ChatMessage, ClaimLink, ProspectTask, Website
from app.services.claim_link_service import ClaimLinkService
from app.services.pricing_service import PricingService
from app.services.prospect_service import ProspectService
from app.services.usage_service import UsageService

CHANNEL = "claim"


@dataclass(frozen=True)
class AssistantReply:
    session_token: str
    reply: str
    strategy: str
    handed_off: bool


class ClaimAssistantService:
    def __init__(self, db: Session, settings: Settings, now: datetime | None = None) -> None:
        self.db = db
        self.settings = settings
        self.now = now or datetime.now(UTC)

    def ask(self, token: str, session_token: str | None, message: str, ip: str | None,
            request_person: bool = False) -> AssistantReply:
        if not self.settings.claim_assistant_enabled:
            raise NotFoundError("The assistant isn't available")
        link, website = ClaimLinkService(self.db, self.settings, self.now).resolve(token)
        if website.is_claimed:
            raise NotFoundError("The assistant isn't available for a claimed website")
        conversation, session_token = self._conversation(link, session_token, ip)
        text = clean_message(message)
        prospects = ProspectService(self.db)

        if conversation.message_count >= MAX_TURNS_PER_CONVERSATION:
            return AssistantReply(session_token, facts.TURN_LIMIT, "handoff",
                                  conversation.handoff_requested_at is not None)
        if text:
            self.db.add(ChatMessage(conversation=conversation, role="user", content=text))
            prospects.record(website.business_id, ActivityType.ASSISTANT_CHAT, source=ActivitySource.AI,
                             external_id=f"assistant:{conversation.id}:chat", occurred_at=self.now,
                             data={"conversation_id": str(conversation.id), "question": text[:300]})

        if request_person or (text and facts.wants_person(text)):
            reply, strategy = self._hand_off(conversation, link, website, text), "person"
            model = None
            tokens = (0, 0, 0)
        else:
            usage = UsageService(self.db, self.settings)
            answer = usage.chat_agent(website.business_id).answer(
                business=website.business.name, question=text, history=self._history(conversation),
                knowledge=self._knowledge(link, website), greeting=facts.GREETING, handoff=facts.HANDOFF,
                system_prompt=facts.SYSTEM_PROMPT)
            reply, strategy, model = answer.text, answer.strategy, answer.model
            tokens = (answer.prompt_tokens, answer.completion_tokens, answer.latency_ms)
            usage.record_answer(website.business_id, answer, "chat_message", uuid.uuid4(), source="claim")

        self.db.add(ChatMessage(conversation=conversation, role="assistant", content=reply, strategy=strategy,
                                model=model, prompt_tokens=tokens[0], completion_tokens=tokens[1],
                                latency_ms=tokens[2]))
        conversation.message_count += 2 if text else 1
        conversation.last_message_at = self.now
        self.db.commit()
        return AssistantReply(session_token, reply, strategy, conversation.handoff_requested_at is not None)

    # --- Internals -----------------------------------------------------------------------------------
    def _conversation(self, link: ClaimLink, session_token: str | None,
                      ip: str | None) -> tuple[ChatConversation, str]:
        if session_token:
            found = self.db.scalar(select(ChatConversation).where(
                ChatConversation.session_token_hash == hash_token(session_token),
                ChatConversation.channel == CHANNEL, ChatConversation.business_id == link.business_id))
            if found is not None:
                return found, session_token
        session_token = generate_url_token()
        visitor = hashlib.sha256(f"{self.settings.jwt_secret_key}|{date.today()}|{ip}".encode()).hexdigest()
        conversation = ChatConversation(business_id=link.business_id, channel=CHANNEL, claim_link_id=link.id,
                                        session_token_hash=hash_token(session_token), visitor_hash=visitor,
                                        started_at=self.now, last_message_at=self.now)
        self.db.add(conversation)
        self.db.flush()
        return conversation, session_token

    @staticmethod
    def _history(conversation: ChatConversation) -> list[tuple[str, str]]:
        return [(m.role, m.content) for m in conversation.messages][-6:]

    def _knowledge(self, link: ClaimLink, website: Website) -> list[KnowledgeItem]:
        business = website.business
        pricing = PricingService(self.db)
        plans = [{"code": p.code.value, "name": p.name, "description": p.description,
                  "price_monthly_cents": p.price_monthly_cents, "currency": p.currency}
                 for p in pricing.catalog(pricing.for_business(business.id))]
        profile = business.profile
        items = [
            *facts.platform_facts(expires_at=link.expires_at, has_email=bool(business.email),
                                  has_phone=bool(business.phone), free_helper=self.settings.free_ai_helper_enabled),
            *facts.plan_facts(plans),
            *facts.business_facts(name=business.name, services=list(profile.services) if profile else [],
                                  city=business.city, province=business.province),
        ]
        return [KnowledgeItem(f.key, f.title, f.content, f.section) for f in items]

    def _hand_off(self, conversation: ChatConversation, link: ClaimLink, website: Website, text: str) -> str:
        if conversation.handoff_requested_at is not None:
            return facts.ALREADY_HANDED_OFF
        business = website.business
        prospects = ProspectService(self.db)
        left = extract_contact(text, business.country) if text else {}
        activity = prospects.record(
            business.id, ActivityType.HANDOFF_REQUESTED, source=ActivitySource.AI,
            external_id=f"assistant:{conversation.id}:handoff", occurred_at=self.now,
            data={"conversation_id": str(conversation.id), "claim_link_id": str(link.id),
                  "question": text[:300], **({"contact_left": left} if left else {})})
        prospect = prospects.for_business(business.id)
        if prospect is not None:
            task = ProspectTask(prospect_id=prospect.id, due_at=self.now, assignee_user_id=prospect.owner_user_id,
                                title=f"{business.name} asked for a person on their claim page"[:200])
            self.db.add(task)
            self.db.flush()
            if activity is not None:
                activity.data = {**activity.data, "task_id": str(task.id)}
        conversation.handoff_requested_at = self.now
        return facts.HANDED_OFF
