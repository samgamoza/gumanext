"""What an owner should get back to today, worked out from what is in the portal now. Nothing here is sent by itself:
each suggestion is a person or a question to look at, and an email goes out only when someone presses Send."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, ServiceUnavailableError, ValidationFailedError
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.booking.enums import AppointmentStatus
from app.domains.crm.enums import ActivityType, ContactSource, ContactStage
from app.models import Appointment, Business, Contact, ContactActivity, UnansweredQuestion
from app.services.booking_service import BookingService
from app.services.crm_service import GENERIC_NAMES, CrmService
from app.services.entitlements import plan_for_business
from app.services.message_preferences import STOPPED_REASON, MessagePreferences
from app.services.notifications import EmailMessage
from app.services.providers import providers

REPLY_AFTER = timedelta(days=1)  # someone wrote in and nobody has answered
CHECK_IN_AFTER = timedelta(days=3)  # talking had started, then went quiet
PER_KIND = 20


class FollowUpService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def suggestions(self, business: Business, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or datetime.now(UTC)
        features, _ = plan_for_business(self.db, business.id)
        found: list[dict[str, Any]] = []
        if has_feature(features, Feature.BOOKING):
            found += self._bookings(business.id, now)
        if has_feature(features, Feature.AI_CHATBOT):
            found += [{"kind": "answer_question", "title": q.question, "since": q.last_asked_at, "subject_id": q.id,
                       "times": q.times_asked}
                      for q in self.db.scalars(select(UnansweredQuestion).where(
                          UnansweredQuestion.business_id == business.id, UnansweredQuestion.status == "open",
                          UnansweredQuestion.kind == "question")
                          .order_by(UnansweredQuestion.last_asked_at).limit(PER_KIND))]
        if has_feature(features, Feature.CRM):
            found += self._people(business, now)
        return found

    def _bookings(self, business_id: uuid.UUID, now: datetime) -> list[dict[str, Any]]:
        booking = BookingService(self.db, self.settings)
        row = booking.settings_for(business_id)

        def rows(kind: str, status: AppointmentStatus, *when) -> list[dict[str, Any]]:
            return [{"kind": kind, "title": f"{a.customer_name}: {a.service_name}", "detail": booking._local(row,
                     a.starts_at), "since": a.created_at if kind == "approve_booking" else a.ends_at,
                     "subject_id": a.id}
                    for a in self.db.scalars(select(Appointment).where(
                        Appointment.business_id == business_id, Appointment.status == status, *when)
                        .order_by(Appointment.starts_at).limit(PER_KIND))]

        return [*rows("approve_booking", AppointmentStatus.PENDING, Appointment.starts_at > now),
                *rows("close_booking", AppointmentStatus.CONFIRMED, Appointment.ends_at < now)]

    def _people(self, business: Business, now: datetime) -> list[dict[str, Any]]:
        def rows(kind: str, stages: tuple[ContactStage, ...], after: timedelta, *extra) -> list[dict[str, Any]]:
            people = self.db.scalars(select(Contact).where(
                Contact.business_id == business.id, Contact.stage.in_(stages),
                Contact.last_activity_at < now - after, *extra)
                .order_by(Contact.lead_score.desc().nulls_last(), Contact.last_activity_at).limit(PER_KIND))
            return [{"kind": kind, "title": c.name, "since": c.last_activity_at, "subject_id": c.id,
                     "contact": {"id": c.id, "name": c.name, "phone": c.phone, "email": c.email,
                                 "messages_stopped": c.messages_stopped_at is not None},
                     "draft": self._draft(kind, c, business)} for c in people]

        answered = select(ContactActivity.contact_id).where(ContactActivity.created_by.is_not(None))
        return [*rows("reply", (ContactStage.NEW,), REPLY_AFTER, Contact.source != ContactSource.MANUAL,
                      Contact.id.not_in(answered)),
                *rows("check_in", (ContactStage.CONTACTED, ContactStage.QUALIFIED), CHECK_IN_AFTER)]

    @staticmethod
    def _draft(kind: str, contact: Contact, business: Business) -> dict[str, str]:
        """A starting point the owner edits. It says nothing about prices, times or offers: we don't know them."""
        unnamed = contact.name.strip().lower() in {*GENERIC_NAMES, "caller"}
        hello = "Hello," if unnamed else f"Hi {contact.name.split()[0]},"
        if kind == "reply":
            body = f"{hello}\n\nThanks for getting in touch with {business.name}. How can we help?"
        else:
            body = f"{hello}\n\nJust checking in. Is there anything else you'd like to know?"
        return {"subject": f"Your message to {business.name}", "body": f"{body}\n\n{business.name}"}

    def send_email(self, business: Business, contact_id: uuid.UUID, subject: str, body: str,
                   user_id: uuid.UUID) -> Contact:
        """One email to one person, because someone signed in pressed Send."""
        crm = CrmService(self.db, self.settings)
        contact = crm.get(business.id, contact_id)
        if not contact.email:
            raise ValidationFailedError("There is no email address for this person")
        if contact.messages_stopped_at is not None:
            raise ConflictError(f"{contact.name} {STOPPED_REASON}. You can still call them.", code="messages_stopped")
        footer, headers = MessagePreferences(self.db, self.settings).email_extras(contact, business)
        try:
            providers.email.send(EmailMessage(to=contact.email, subject=subject, text=body + footer, headers=headers))
        except Exception as exc:
            raise ServiceUnavailableError("The email could not be sent. Please try again in a few minutes.") from exc
        crm.add_activity(contact, ActivityType.EMAIL, f"{subject}\n\n{body}"[:4000], user_id)
        if contact.stage == ContactStage.NEW:
            crm.update(contact, {"stage": ContactStage.CONTACTED}, user_id)
        return contact
