"""Phase 3 API contracts: CRM, booking, chatbot, entitlements."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.domains.booking.enums import AppointmentStatus
from app.domains.crm.enums import ActivityType, ContactSource, ContactStage
from app.schemas.common import ORMModel


# --- Entitlements -----------------------------------------------------------------------------
class FeatureAccess(BaseModel):
    plan: str
    features: dict[str, bool]
    role: Literal["owner", "staff"] = "owner"  # of the person signed in


# --- CRM ---------------------------------------------------------------------------------------
class ContactRead(ORMModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    source: ContactSource
    stage: ContactStage
    value_cents: int | None
    tags: list[str]
    notes: str | None
    last_activity_at: datetime | None
    lead_score: int | None = None
    lead_temperature: str | None = None
    score_reasons: list[str] = []
    messages_stopped_at: datetime | None = None
    messages_stopped_by: str | None = None  # customer | owner
    created_at: datetime


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=32)
    stage: ContactStage = ContactStage.NEW
    value_cents: int | None = Field(None, ge=0, le=10_000_000_000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    notes: str | None = Field(None, max_length=5000)


class ContactUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=32)
    stage: ContactStage | None = None
    value_cents: int | None = Field(None, ge=0, le=10_000_000_000)
    tags: list[str] | None = Field(None, max_length=20)
    notes: str | None = Field(None, max_length=5000)


class ActivityRead(ORMModel):
    id: uuid.UUID
    type: ActivityType
    body: str | None
    data: dict[str, Any]
    occurred_at: datetime


class ActivityCreate(BaseModel):
    type: ActivityType = ActivityType.NOTE
    body: str = Field(min_length=1, max_length=4000)


class ContactDetail(ContactRead):
    activities: list[ActivityRead]


class MessagePreferenceUpdate(BaseModel):
    stopped: bool


class FollowUpEmail(BaseModel):
    subject: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=4000)

    @field_validator("subject")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return " ".join(value.split())


class FollowUpContact(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    email: str | None
    messages_stopped: bool


class FollowUp(BaseModel):
    kind: Literal["message", "approve_booking", "close_booking", "answer_question", "reply", "check_in"]
    title: str
    detail: str | None = None
    since: datetime | None
    subject_id: uuid.UUID
    times: int | None = None
    contact: FollowUpContact | None = None
    draft: dict[str, str] | None = None  # a suggested email the owner edits


class PipelineStage(BaseModel):
    stage: ContactStage
    count: int
    value_cents: int


# --- Booking -----------------------------------------------------------------------------------
class BookableService(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    duration_minutes: int = Field(ge=10, le=480)


class BookingSettingsRead(ORMModel):
    enabled: bool
    timezone: str  # "" until the owner picks one, where we can't tell
    timezone_choices: list[str] = []  # the zones of the business's country, the likely ones first
    timezone_needs_choice: bool = False  # not known, or saved as one their country doesn't use
    timezone_suggested: str | None = None  # the one their address points to
    upcoming_bookings: int = 0
    slot_minutes: int
    buffer_minutes: int
    lead_time_hours: int
    max_days_ahead: int
    auto_confirm: bool
    weekly_hours: dict[str, list[list[str]]]
    services: list[BookableService]
    site_waiting: bool = False  # saved, but the live website doesn't show it yet
    site_retrying: bool = False  # and we are still trying to update it
    site_live: bool = False  # there is a published website for it to show on


class BookingSettingsUpdate(BaseModel):
    enabled: bool | None = None
    timezone: str | None = Field(None, max_length=64)
    slot_minutes: int | None = None
    buffer_minutes: int | None = None
    lead_time_hours: int | None = None
    max_days_ahead: int | None = None
    auto_confirm: bool | None = None
    weekly_hours: dict[str, list[list[str]]] | None = None
    services: list[BookableService] | None = Field(None, max_length=30)


class AppointmentRead(ORMModel):
    id: uuid.UUID
    contact_id: uuid.UUID | None
    service_name: str
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    customer_name: str
    customer_email: str | None
    customer_phone: str | None
    notes: str | None
    source: str | None = None  # website | chat | phone
    reschedule_count: int = 0
    created_at: datetime

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        """SQLite forgets the timezone. Without one a browser would read the time as its own local time."""
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class BookingStarter(BaseModel):
    slot_minutes: int
    services: list[BookableService]


class Reschedule(BaseModel):
    start: datetime

    @field_validator("start")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("start must include a timezone offset")
        return value


class BookingRequest(BaseModel):
    service: str = Field(max_length=120)
    start: datetime
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=32)
    notes: str | None = Field(None, max_length=1000)
    website: str | None = None  # honeypot

    @field_validator("start")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("start must include a timezone offset")
        return value


class BookingResult(BaseModel):
    appointment_id: uuid.UUID
    status: AppointmentStatus
    starts_at: datetime
    message: str


class Slot(BaseModel):
    start: datetime
    label: str

    @classmethod
    def at(cls, start: datetime) -> Slot:
        return cls(start=start, label=start.strftime("%I:%M %p").lstrip("0"))


# --- Chatbot -----------------------------------------------------------------------------------
class ChatbotSettingsRead(ORMModel):
    enabled: bool
    greeting: str
    handoff_message: str
    collect_leads: bool
    notify_owner: bool
    site_waiting: bool = False  # saved, but the live website doesn't show it yet
    site_retrying: bool = False  # and we are still trying to update it
    site_live: bool = False  # there is a published website for it to show on


class ChatbotSettingsUpdate(BaseModel):
    enabled: bool | None = None
    greeting: str | None = Field(None, min_length=2, max_length=300)
    handoff_message: str | None = Field(None, min_length=2, max_length=300)
    collect_leads: bool | None = None
    notify_owner: bool | None = None


class ChatbotUsageRead(BaseModel):
    """This month's conversations against the plan's allowance (`limit` is null when the plan has none)."""

    month: str
    answered: int
    missed: int
    limit: int | None
    remaining: int | None


class KnowledgeRead(ORMModel):
    id: uuid.UUID
    source: str
    section: str | None
    title: str
    content: str
    updated_at: datetime


class KnowledgeWrite(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    content: str = Field(min_length=2, max_length=4000)


class QuestionRead(ORMModel):
    id: uuid.UUID
    question: str
    kind: str  # question | booking
    times_asked: int
    last_asked_at: datetime
    status: str
    conversation_id: uuid.UUID | None


class QuestionAnswer(BaseModel):
    answer: str = Field(min_length=2, max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_token: str | None = Field(None, max_length=200)


class ChatOut(BaseModel):
    session_token: str
    reply: str
    options: list[str] = []  # answers to offer as buttons
    link: str | None = None  # the visitor's booking page, right after they booked


class ChatMessageRead(ORMModel):
    role: str
    content: str
    strategy: str | None
    created_at: datetime


class ConversationRead(ORMModel):
    id: uuid.UUID
    message_count: int
    lead_captured: bool
    contact_id: uuid.UUID | None
    started_at: datetime
    last_message_at: datetime


class ConversationDetail(ConversationRead):
    messages: list[ChatMessageRead]
