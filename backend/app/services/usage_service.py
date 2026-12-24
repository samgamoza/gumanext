"""Metering: write the usage and outcome ledger, price AI use, and stop AI spending from running away.

Definitions are in `domains/usage/events.py`. Recording never commits: a row is saved with whatever it describes, or
not at all. Nothing here charges anyone.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import registry
from app.agents.chat_agent import ChatAgent, ChatAnswer
from app.core.config import Settings
from app.domains.usage.events import UsageKind, cost_micros
from app.models import UsageEvent

logger = logging.getLogger("gumanext.usage")


class UsageService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Writing ---------------------------------------------------------------------------------
    @staticmethod
    def key(kind: UsageKind, subject_id: Any) -> str:
        return f"{kind.value}:{subject_id}"

    def _row(self, kind: UsageKind, subject_id: Any) -> UsageEvent | None:
        return self.db.scalar(select(UsageEvent).where(UsageEvent.idempotency_key == self.key(kind, subject_id)))

    def record(self, business_id: uuid.UUID, kind: UsageKind, subject_type: str, subject_id: Any, *,
               source: str | None = None, actor_id: uuid.UUID | None = None, data: dict[str, Any] | None = None,
               model: str | None = None, prompt_tokens: int = 0, completion_tokens: int = 0,
               cost: int | None = None) -> bool:
        """Count something once. False when it was already counted. A voided row that turns out right again counts
        again (its history stays in `data`)."""
        row = self._row(kind, subject_id)
        if row is not None:
            if row.voided_at is None:
                return False
            row.data = {**row.data, "restored_after": row.void_reason}
            row.voided_at = row.void_reason = None
            row.actor_id, row.occurred_at = actor_id, datetime.now(UTC)
            self.db.flush()
            return True
        try:
            with self.db.begin_nested():
                self.db.add(UsageEvent(
                    business_id=business_id, kind=kind.value, idempotency_key=self.key(kind, subject_id),
                    subject_type=subject_type, subject_id=str(subject_id), source=source, actor_id=actor_id,
                    data=data or {}, model=model, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                    cost_micros=cost, occurred_at=datetime.now(UTC)))
        except IntegrityError:  # counted by someone else a moment ago
            return False
        return True

    def void(self, kind: UsageKind, subject_id: Any, reason: str) -> bool:
        row = self._row(kind, subject_id)
        if row is None or row.voided_at is not None:
            return False
        row.voided_at, row.void_reason = datetime.now(UTC), reason[:200]
        self.db.flush()
        return True

    # --- AI use and its ceiling ------------------------------------------------------------------
    def price(self, prompt_tokens: int, completion_tokens: int) -> int | None:
        return cost_micros(prompt_tokens, completion_tokens, self.settings.llm_input_cost_micros_per_1k_tokens,
                           self.settings.llm_output_cost_micros_per_1k_tokens)

    def ai_allowed(self, business_id: uuid.UUID, now: datetime | None = None) -> bool:
        """Is there room today (UTC) for another model call, for this business and for the platform?"""
        midnight = datetime.combine((now or datetime.now(UTC)).astimezone(UTC).date(), time.min, tzinfo=UTC)
        calls = select(func.count()).select_from(UsageEvent).where(
            UsageEvent.kind == UsageKind.AI_ACTION.value, UsageEvent.occurred_at >= midnight)
        if (self.db.scalar(calls.where(UsageEvent.business_id == business_id)) or 0) \
                >= self.settings.ai_daily_actions_per_business:
            logger.warning("business %s reached today's AI limit; answering from its own text", business_id)
            return False
        if (self.db.scalar(calls) or 0) >= self.settings.ai_daily_actions_total:
            logger.error("the platform reached today's AI limit; assistants answer from their own text")
            return False
        return True

    def chat_agent(self, business_id: uuid.UUID) -> ChatAgent:
        """The assistant for one reply. Past the day's limit it still answers, by lookup instead of the model."""
        if self.settings.ai_enabled and not self.ai_allowed(business_id):
            return ChatAgent(None, None)
        return registry.get_chat_agent(self.settings)

    def record_answer(self, business_id: uuid.UUID, answer: ChatAnswer, subject_type: str, subject_id: Any,
                      source: str) -> None:
        """Count the model call behind a reply. A reply looked up without the model costs nothing and isn't one."""
        if answer.model is None:
            return
        self.record(business_id, UsageKind.AI_ACTION, subject_type, subject_id, source=source, model=answer.model,
                    prompt_tokens=answer.prompt_tokens, completion_tokens=answer.completion_tokens,
                    cost=self.price(answer.prompt_tokens, answer.completion_tokens))

    # --- Reading ---------------------------------------------------------------------------------
    def counts(self, business_id: uuid.UUID, start: datetime, end: datetime | None = None) -> dict[str, int]:
        """How many of each kind stand (not voided) in a period. Every kind is present."""
        stmt = select(UsageEvent.kind, func.count()).where(
            UsageEvent.business_id == business_id, UsageEvent.voided_at.is_(None), UsageEvent.occurred_at >= start)
        if end is not None:
            stmt = stmt.where(UsageEvent.occurred_at < end)
        found = dict(self.db.execute(stmt.group_by(UsageEvent.kind)).all())
        return {kind.value: found.get(kind.value, 0) for kind in UsageKind}
