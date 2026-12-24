"""Questions the website assistant couldn't help with: kept for the owner, counted when asked again, and turned into
something the assistant knows once answered."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.domains.chatbot.knowledge import tokenize
from app.domains.usage.events import UsageKind
from app.models import KnowledgeEntry, UnansweredQuestion
from app.services.usage_service import UsageService

MAX_OPEN = 200  # per business: past this only questions already on the list are counted


def question_key(text: str) -> str:
    """The question's own words in a fixed order, so the same question in another order or case is the same row."""
    return " ".join(sorted(set(tokenize(text))))[:200]


class QuestionService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def _open(self, business_id: uuid.UUID, key: str) -> UnansweredQuestion | None:
        return self.db.scalar(select(UnansweredQuestion).where(
            UnansweredQuestion.business_id == business_id, UnansweredQuestion.question_key == key,
            UnansweredQuestion.status == "open"))

    def count_open(self, business_id: uuid.UUID) -> int:
        return self.db.scalar(select(func.count()).select_from(UnansweredQuestion).where(
            UnansweredQuestion.business_id == business_id, UnansweredQuestion.status == "open")) or 0

    def note(self, business_id: uuid.UUID, conversation_id: uuid.UUID, text: str,
             kind: str = "question") -> UnansweredQuestion | None:
        """Put a question on the list, or count it again. Wishes to book share one line. Doesn't commit."""
        key = "wants to book" if kind == "booking" else question_key(text)
        if not key:
            return None
        row = self._open(business_id, key)
        if row is None:
            if self.count_open(business_id) >= MAX_OPEN:
                return None
            row = UnansweredQuestion(business_id=business_id, conversation_id=conversation_id, question=text[:1000],
                                     question_key=key, kind=kind, times_asked=1, last_asked_at=datetime.now(UTC))
            try:
                with self.db.begin_nested():
                    self.db.add(row)
                return row
            except IntegrityError:  # asked by two visitors at once
                row = self._open(business_id, key)
                if row is None:
                    return None
        row.times_asked += 1
        row.last_asked_at, row.conversation_id = datetime.now(UTC), conversation_id
        return row

    def list(self, business_id: uuid.UUID, status: str = "open", limit: int = 100) -> Sequence[UnansweredQuestion]:
        return self.db.scalars(select(UnansweredQuestion).where(
            UnansweredQuestion.business_id == business_id, UnansweredQuestion.status == status)
            .order_by(UnansweredQuestion.times_asked.desc(), UnansweredQuestion.last_asked_at.desc())
            .limit(limit)).all()

    def _get_open(self, business_id: uuid.UUID, question_id: uuid.UUID) -> UnansweredQuestion:
        row = self.db.get(UnansweredQuestion, question_id)
        if row is None or row.business_id != business_id:
            raise NotFoundError("Question not found")
        if row.status != "open":
            raise ConflictError("Someone already took care of this question")
        return row

    def answer(self, business_id: uuid.UUID, question_id: uuid.UUID, answer: str,
               user_id: uuid.UUID) -> UnansweredQuestion:
        """The assistant knows this from now on. The visitor who asked isn't written to."""
        row = self._get_open(business_id, question_id)
        entry = KnowledgeEntry(business_id=business_id, source="custom", title=row.question[:300],
                               content=answer.strip())
        self.db.add(entry)
        self.db.flush()
        row.status, row.knowledge_entry_id = "answered", entry.id
        row.resolved_at, row.resolved_by = datetime.now(UTC), user_id
        UsageService(self.db, self.settings).record(business_id, UsageKind.INQUIRY_RESOLVED, "question", row.id,
                                                    source="chat", actor_id=user_id)
        self.db.commit()
        return row

    def dismiss(self, business_id: uuid.UUID, question_id: uuid.UUID, user_id: uuid.UUID) -> UnansweredQuestion:
        row = self._get_open(business_id, question_id)
        row.status, row.resolved_at, row.resolved_by = "dismissed", datetime.now(UTC), user_id
        self.db.commit()
        return row
