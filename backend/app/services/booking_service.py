"""Online booking (14 Business tier: booking; 12 AI Receptionist: appointment_booking groundwork)."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.core.rate_limit import get_rate_limiter
from app.core.security import generate_url_token, hash_token
from app.domains.automation.rules import Trigger
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.booking.availability import BookingRules, available_slots, is_bookable, validate_rules
from app.domains.booking.enums import BLOCKING_STATUSES, AppointmentStatus
from app.domains.booking.presets import preset_for
from app.domains.business_profile.industry_catalog import local_wording
from app.domains.crm.enums import ActivityType, ContactSource
from app.domains.geo.timezones import likely_zones, zone_choices
from app.domains.integrations.webhooks import WebhookEvent
from app.domains.usage.events import UsageKind
from app.domains.website_factory.enums import WebsiteStatus
from app.models import Appointment, BookingSettings, Business, BusinessClassification, Contact, Website
from app.repositories.repositories import WebsiteRepository
from app.services.business_events import contact_context, emit
from app.services.crm_service import CrmService
from app.services.entitlements import plan_for_business, refresh_site, site_waiting
from app.services.notifications import EmailMessage
from app.services.providers import providers
from app.services.support import Actor, EventType, record_event
from app.services.usage_service import UsageService

logger = logging.getLogger("gumanext.booking")

OWNER_ACTIONS = {
    "confirm": (AppointmentStatus.CONFIRMED, (AppointmentStatus.PENDING,)),
    "cancel": (AppointmentStatus.CANCELLED, BLOCKING_STATUSES),
    # Done and no-show can be swapped, so a wrong tap can be put right.
    "complete": (AppointmentStatus.COMPLETED, (AppointmentStatus.CONFIRMED, AppointmentStatus.NO_SHOW)),
    "no_show": (AppointmentStatus.NO_SHOW, (AppointmentStatus.CONFIRMED, AppointmentStatus.COMPLETED)),
}
# Where a booking came from, for the owner and for insights.
BOOKING_SOURCES = {ContactSource.CHATBOT: "chat", ContactSource.PHONE: "phone"}


# Anyone can type a name and someone else's email into a booking, and we then email that address. A name can't carry a
# link, and one address or one business gets only so many bookings an hour.
_LINK = re.compile(r"://|www\.|/|\b[\w-]{2,}\.[a-z]{2,}")
BOOKINGS_PER_PERSON_PER_HOUR = 5
BOOKINGS_PER_BUSINESS_PER_HOUR = 60
# Each move emails both sides. After this many, the customer has to talk to the business.
MAX_MOVES_ONLINE = 5


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite returns naive UTC


class BookingService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.crm = CrmService(db, settings)
        self.usage = UsageService(db, settings)

    # --- Settings (owner) --------------------------------------------------------------------
    def settings_for(self, business_id: uuid.UUID, lock: bool = False) -> BookingSettings:
        if lock:  # serializes concurrent bookings for one business (row lock on PostgreSQL)
            row = self.db.scalar(select(BookingSettings).where(BookingSettings.business_id == business_id)
                                 .with_for_update())
        else:
            row = self.db.get(BookingSettings, business_id)
        if row is None:
            row = BookingSettings(business_id=business_id, timezone="")
            self.db.add(row)
        if not row.timezone:  # new, or waiting for an address that says which clock it is on
            zones = self._likely_zones(self.db.get_one(Business, business_id))
            row.timezone = zones[0] if len(zones) == 1 else ""
            self.db.flush()
        return row

    @staticmethod
    def _likely_zones(business: Business) -> tuple[str, ...]:
        return likely_zones(business.country, business.province, business.city, business.address)

    def zone_status(self, business: Business, row: BookingSettings) -> dict[str, Any]:
        """What the owner has to know about their clock. It needs a choice when we can't tell which zone it is, or when
        the saved one isn't used in their country (settings from before we asked are all on Manila time). A saved zone
        is never changed here: customers were told times by it."""
        likely = self._likely_zones(business)
        choices = zone_choices(business.country, likely)
        upcoming = self.db.scalar(select(func.count()).select_from(Appointment).where(
            Appointment.business_id == business.id, Appointment.status.in_(BLOCKING_STATUSES),
            Appointment.starts_at > datetime.now(UTC))) or 0
        return {"timezone_choices": choices, "timezone_needs_choice": row.timezone not in choices,
                "timezone_suggested": likely[0] if len(likely) == 1 else None, "upcoming_bookings": upcoming}

    @staticmethod
    def rules(row: BookingSettings) -> BookingRules:
        return BookingRules(timezone=row.timezone or "UTC", slot_minutes=row.slot_minutes,
                            buffer_minutes=row.buffer_minutes, lead_time_hours=row.lead_time_hours,
                            max_days_ahead=row.max_days_ahead,
                            weekly_hours=row.weekly_hours)

    def update_settings(self, business: Business, changes: dict[str, Any], actor: Actor) -> BookingSettings:
        row = self.settings_for(business.id)
        before = (row.enabled, list(row.services))
        if not changes.get("timezone"):  # not picked yet: the page sends back what it was given
            changes = {k: v for k, v in changes.items() if k != "timezone"}
        elif changes["timezone"] != row.timezone:
            validate_rules(BookingRules(timezone=changes["timezone"]))
            if changes["timezone"] not in zone_choices(business.country):
                raise ValidationFailedError("Choose one of the time zones of your business's country")
        for field, value in changes.items():
            setattr(row, field, value)
        validate_rules(self.rules(row))
        names = [s["name"].strip().lower() for s in row.services]
        if len(names) != len(set(names)):
            raise ValidationFailedError("Service names must be unique")
        if row.enabled and not row.services:
            raise ValidationFailedError("Add at least one bookable service before enabling booking")
        if row.enabled and not before[0] and self.zone_status(business, row)["timezone_needs_choice"]:
            raise ValidationFailedError("Choose your business's time zone first, so customers book the right times",
                                        code="timezone_needed")
        if (row.enabled, list(row.services)) != before or site_waiting(self.db, business.id):
            refresh_site(self.db, self.settings, business.id, actor)
        self.db.flush()
        from app.services.chatbot_service import ChatbotService  # local import: avoid a cycle

        ChatbotService(self.db, self.settings).refresh_if_enabled(business)  # it answers questions about the hours
        self.db.commit()
        return row

    def starter(self, business: Business) -> dict[str, Any] | None:
        """Suggested services for an owner who hasn't set any: a common set for their type of business. Nothing is
        saved here, and nothing reaches customers until the owner checks and saves it."""
        node = self.db.scalar(select(BusinessClassification.node_key).where(
            BusinessClassification.business_id == business.id, BusinessClassification.role == "primary"))
        preset = preset_for(node, business.industry)
        for service in (preset or {}).get("services", ()):
            service["name"] = local_wording(service["name"], business.country)
        return preset

    # --- Public booking ----------------------------------------------------------------------
    def _bookable_site(self, subdomain: str) -> tuple[Website, BookingSettings]:
        website = WebsiteRepository(self.db).by_subdomain(subdomain)
        if website is None or website.status != WebsiteStatus.PUBLISHED:
            raise NotFoundError("Site not found")
        row = self.db.get(BookingSettings, website.business_id)
        features, _ = plan_for_business(self.db, website.business_id)
        if row is None or not row.enabled or not has_feature(features, Feature.BOOKING):
            raise NotFoundError("Online booking is not available for this business")
        return website, row

    def _service(self, row: BookingSettings, name: str) -> dict[str, Any]:
        service = next((s for s in row.services if s["name"].lower() == name.strip().lower()), None)
        if service is None:
            raise ValidationFailedError("Unknown service")
        return service

    def _busy(self, business_id: uuid.UUID, start: datetime, end: datetime,
              besides: uuid.UUID | None = None) -> list[tuple[datetime, datetime]]:
        """Taken times. `besides`: a booking being moved doesn't stand in its own way."""
        stmt = select(Appointment.starts_at, Appointment.ends_at).where(
            Appointment.business_id == business_id, Appointment.status.in_(BLOCKING_STATUSES),
            Appointment.starts_at < end, Appointment.ends_at > start)
        if besides is not None:
            stmt = stmt.where(Appointment.id != besides)
        rows = self.db.execute(stmt).all()
        return [(_aware(s), _aware(e)) for s, e in rows]

    def public_info(self, subdomain: str) -> dict[str, Any]:
        website, row = self._bookable_site(subdomain)
        today = datetime.now(self.rules(row).tz).date()  # the day it is there, not where the visitor is
        return {"business_name": website.business.name, "timezone": row.timezone,
                "services": row.services, "max_days_ahead": row.max_days_ahead,
                "today": today.isoformat(), "last_day": (today + timedelta(days=row.max_days_ahead)).isoformat()}

    def slots(self, subdomain: str, day: date, service_name: str, now: datetime | None = None) -> list[datetime]:
        website, row = self._bookable_site(subdomain)
        service = self._service(row, service_name)
        rules = self.rules(row)
        day_start = datetime.combine(day, datetime.min.time(), rules.tz)
        busy = self._busy(website.business_id, day_start - timedelta(hours=12), day_start + timedelta(hours=36))
        return available_slots(rules, day, int(service["duration_minutes"]), busy, now or datetime.now(UTC))

    def book(self, subdomain: str, data: dict[str, Any], now: datetime | None = None) -> tuple[Appointment, str]:
        """Public booking from the website widget."""
        website, _ = self._bookable_site(subdomain)
        return self._book(website, data, now, source=ContactSource.BOOKING)

    def book_for_business(self, business_id: uuid.UUID, data: dict[str, Any],
                          source: ContactSource = ContactSource.PHONE) -> tuple[Appointment, str]:
        """Internal channels (phone receptionist) share the same locked, validated booking path."""
        website = WebsiteRepository(self.db).by_business(business_id)
        if website is None:
            raise NotFoundError("Website not found")
        return self._book(website, data, None, source=source)

    def booking_services(self, business_id: uuid.UUID) -> list[dict[str, Any]]:
        row = self.db.get(BookingSettings, business_id)
        features, _ = plan_for_business(self.db, business_id)
        if row is None or not row.enabled or not has_feature(features, Feature.BOOKING):
            return []
        return list(row.services)

    def slots_for_business(self, business_id: uuid.UUID, day: date, service_name: str,
                           now: datetime | None = None) -> list[datetime]:
        row = self.settings_for(business_id)
        service = self._service(row, service_name)
        rules = self.rules(row)
        day_start = datetime.combine(day, datetime.min.time(), rules.tz)
        busy = self._busy(business_id, day_start - timedelta(hours=12), day_start + timedelta(hours=36))
        return available_slots(rules, day, int(service["duration_minutes"]), busy, now or datetime.now(UTC))

    def open_days(self, business_id: uuid.UUID, service_name: str, count: int,
                  now: datetime | None = None) -> list[date]:
        """The next days with a free time for this service, soonest first."""
        now = now or datetime.now(UTC)
        row = self.settings_for(business_id)
        duration = int(self._service(row, service_name)["duration_minutes"])
        rules = self.rules(row)
        today = now.astimezone(rules.tz).date()
        busy = self._busy(business_id, now - timedelta(days=1), now + timedelta(days=rules.max_days_ahead + 2))
        found: list[date] = []
        for ahead in range(rules.max_days_ahead + 1):
            day = today + timedelta(days=ahead)
            if available_slots(rules, day, duration, busy, now):
                found.append(day)
                if len(found) == count:
                    break
        return found

    def manage_link(self, token: str) -> str:
        return f"{self.settings.frontend_url.rstrip('/')}/booking/{token}"

    def _book(self, website: Website, data: dict[str, Any], now: datetime | None,
              source: ContactSource) -> tuple[Appointment, str]:
        now = now or datetime.now(UTC)
        data = {**data, "name": " ".join(data["name"].split())[:120]}
        if not data["name"] or _LINK.search(data["name"]):
            raise ValidationFailedError("Please enter just your name")
        row = self.settings_for(website.business_id, lock=True)
        service = self._service(row, data["service"])
        start: datetime = data["start"].astimezone(UTC)  # its end is counted in real time, whatever the clocks do
        duration = int(service["duration_minutes"])
        end = start + timedelta(minutes=duration)
        busy = self._busy(website.business_id, start - timedelta(hours=12), end + timedelta(hours=12))
        if not is_bookable(self.rules(row), start, duration, busy, now):
            raise ConflictError("That time is no longer available. Please pick another slot.", code="slot_taken")
        for address in self.crm._norm(website.business_id, data.get("email"), data.get("phone")):
            if address:
                get_rate_limiter().check("booking-person", hash_token(address), BOOKINGS_PER_PERSON_PER_HOUR)
        get_rate_limiter().check("booking-business", str(website.business_id), BOOKINGS_PER_BUSINESS_PER_HOUR)

        asked = "Booked" if row.auto_confirm else "Asked to book"
        contact = self.crm.capture(
            website.business_id, name=data["name"], email=data.get("email"), phone=data.get("phone"),
            source=source, activity=ActivityType.BOOKING,
            body=f"{asked} {service['name']} for {start.astimezone(self.rules(row).tz):%a %d %b %Y %I:%M %p}",
            data={"service": service["name"], "starts_at": start.isoformat()},
        )
        token = generate_url_token()
        appointment = Appointment(
            business_id=website.business_id, contact_id=contact.id, service_name=service["name"],
            starts_at=start.astimezone(UTC), ends_at=end.astimezone(UTC),
            status=AppointmentStatus.CONFIRMED if row.auto_confirm else AppointmentStatus.PENDING,
            customer_name=data["name"], customer_email=contact.email, customer_phone=contact.phone,
            notes=data.get("notes"), manage_token_hash=hash_token(token),
            source=BOOKING_SOURCES.get(source, "website"),
        )
        try:
            with self.db.begin_nested():
                self.db.add(appointment)
        except IntegrityError as exc:  # unique (business, start) among active bookings
            raise ConflictError("That time is no longer available. Please pick another slot.",
                                code="slot_taken") from exc
        record_event(self.db, EventType.APPOINTMENT_BOOKED, "appointment", appointment.id,
                     {"business_id": str(website.business_id), "status": appointment.status.value})
        self.usage.record(website.business_id, UsageKind.BOOKING_REQUESTED, "appointment", appointment.id,
                          source=appointment.source)
        self._emit(Trigger.APPOINTMENT_BOOKED, WebhookEvent.APPOINTMENT_BOOKED, appointment, row)
        self.db.commit()
        self._notify_booked(website, row, appointment, token)
        return appointment, token

    def appointment_context(self, appt: Appointment, row: BookingSettings) -> dict[str, Any]:
        return {"id": str(appt.id), "service": appt.service_name, "when": self._local(row, appt.starts_at),
                "starts_at": _aware(appt.starts_at).isoformat(), "status": appt.status.value,
                "customer_name": appt.customer_name}

    def _emit(self, trigger: Trigger | None, webhook: WebhookEvent, appt: Appointment, row: BookingSettings) -> None:
        context: dict[str, Any] = {"appointment": self.appointment_context(appt, row)}
        if appt.contact_id and (contact := self.db.get(Contact, appt.contact_id)):
            context["contact"] = contact_context(contact)
        emit(self.db, appt.business_id, trigger=trigger, webhook=webhook, subject_type="appointment",
             subject_id=appt.id, context=context)

    def _local(self, row: BookingSettings, dt: datetime) -> str:
        return f"{_aware(dt).astimezone(self.rules(row).tz):%A, %d %B %Y at %I:%M %p}"

    def _send(self, to: str, subject: str, text: str) -> None:
        """The booking is already saved: an email that can't be sent must not make it look as if it failed."""
        try:
            providers.email.send(EmailMessage(to=to, subject=subject, text=text))
        except Exception:
            logger.exception("booking email could not be sent")

    def _tell_customer(self, appt: Appointment, subject: str, text: str) -> None:
        """News about a booking the customer made: by email, or by text to someone who left only a number (when an
        SMS gateway is set up). Only used for what the owner or their staff did."""
        if appt.customer_email:
            self._send(appt.customer_email, subject, f"Hi {appt.customer_name},\n\n{text}")
        elif appt.customer_phone and self.settings.sms_backend == "http":
            try:
                providers.sms.send(appt.customer_phone, text[:300])
            except Exception:
                logger.exception("booking text for appointment %s could not be sent", appt.id)

    def _notify_booked(self, website: Website, row: BookingSettings, appt: Appointment, token: str) -> None:
        business = website.business
        when = self._local(row, appt.starts_at)
        manage = self.manage_link(token)
        what = f"{appt.service_name} on {when}"
        state = (f"You're booked for {what}." if appt.status == AppointmentStatus.CONFIRMED else
                 f"We got your booking request for {what}. We'll email you when it's confirmed.")
        if appt.customer_email:
            self._send(appt.customer_email, f"Your {appt.service_name} booking with {business.name}",
                       f"Hi {appt.customer_name},\n\n{state}\n\n"
                       f"See, move or cancel your booking: {manage}\n\n{business.name}")
        if business.email:
            waiting = appt.status == AppointmentStatus.PENDING
            portal = f"{self.settings.frontend_url.rstrip('/')}/portal/bookings"
            self._send(business.email,
                       f"{'Booking to approve' if waiting else 'New booking'}: {appt.service_name} on {when}",
                       f"{appt.customer_name} {'asked to book' if waiting else 'booked'} {appt.service_name} on "
                       f"{when}.\nContact: {appt.customer_email or '-'} / {appt.customer_phone or '-'}\n"
                       f"Notes: {appt.notes or '-'}"
                       + (f"\n\nIt isn't confirmed until you approve it: {portal}" if waiting else ""))

    def by_token(self, token: str) -> Appointment:
        appt = self.db.scalar(select(Appointment).where(Appointment.manage_token_hash == hash_token(token)))
        if appt is None:
            raise NotFoundError("Booking not found")
        return appt

    def cancel_by_token(self, token: str) -> Appointment:
        appt = self.by_token(token)
        self.db.refresh(appt, with_for_update=True)
        if appt.status not in BLOCKING_STATUSES:
            raise ConflictError(f"This booking is already {appt.status.value}")
        if _aware(appt.starts_at) <= datetime.now(UTC):
            raise ConflictError("Past bookings cannot be cancelled online")
        appt.status = AppointmentStatus.CANCELLED
        appt.cancelled_at = datetime.now(UTC)
        self._emit(Trigger.APPOINTMENT_CANCELLED, WebhookEvent.APPOINTMENT_CANCELLED, appt,
                   self.settings_for(appt.business_id))
        if appt.contact_id:
            contact = self.crm.find(appt.business_id, appt.customer_email, appt.customer_phone)
            if contact:
                self.crm._log(contact, ActivityType.BOOKING, f"Cancelled {appt.service_name}", {}, None)
        self.db.commit()
        business = self.db.get(Business, appt.business_id)
        if business and business.email:
            when = self._local(self.settings_for(appt.business_id), appt.starts_at)
            self._send(business.email, f"Booking cancelled: {appt.service_name} on {when}",
                       f"{appt.customer_name} cancelled their {appt.service_name} booking on {when}. "
                       "That time is free again.")
        return appt

    # --- Moving a booking --------------------------------------------------------------------
    def _movable(self, appt: Appointment, *, by_owner: bool) -> bool:
        if not by_owner and appt.reschedule_count >= MAX_MOVES_ONLINE:
            return False
        return appt.status in BLOCKING_STATUSES and _aware(appt.starts_at) > datetime.now(UTC)

    def move_slots(self, appt: Appointment, day: date, now: datetime | None = None, *,
                   by_owner: bool = False) -> list[datetime]:
        """Free times on a day for a booking that is being moved (its own time counts as free)."""
        if not self._movable(appt, by_owner=by_owner):
            raise ConflictError("This booking can no longer be moved here")
        rules = self.rules(self.settings_for(appt.business_id))
        day_start = datetime.combine(day, datetime.min.time(), rules.tz)
        busy = self._busy(appt.business_id, day_start - timedelta(hours=12), day_start + timedelta(hours=36), appt.id)
        minutes = int((appt.ends_at - appt.starts_at).total_seconds() // 60)
        return available_slots(rules, day, minutes, busy, now or datetime.now(UTC))

    def reschedule(self, appt: Appointment, start: datetime, *, by_owner: bool) -> Appointment:
        """Move a booking to another free time, by the same rules as a new one. When the customer moves it and the
        owner approves bookings by hand, the new time waits for approval again."""
        row = self.settings_for(appt.business_id, lock=True)
        self.db.refresh(appt, with_for_update=True)
        if not self._movable(appt, by_owner=by_owner):
            raise ConflictError("This booking can no longer be moved here")
        start = start.astimezone(UTC)
        length = appt.ends_at - appt.starts_at
        busy = self._busy(appt.business_id, start - timedelta(hours=12), start + length + timedelta(hours=12), appt.id)
        if not is_bookable(self.rules(row), start, int(length.total_seconds() // 60), busy, datetime.now(UTC)):
            raise ConflictError("That time is no longer available. Please pick another slot.", code="slot_taken")
        before = self._local(row, appt.starts_at)
        if start.astimezone(UTC) == _aware(appt.starts_at):
            return appt
        if not by_owner and not row.auto_confirm:
            appt.status = AppointmentStatus.PENDING
        try:
            with self.db.begin_nested():
                appt.starts_at, appt.ends_at = start.astimezone(UTC), (start + length).astimezone(UTC)
        except IntegrityError as exc:
            raise ConflictError("That time is no longer available. Please pick another slot.",
                                code="slot_taken") from exc
        appt.reschedule_count += 1
        appt.rescheduled_at = datetime.now(UTC)
        after = self._local(row, appt.starts_at)
        if appt.contact_id and (contact := self.db.get(Contact, appt.contact_id)):
            self.crm._log(contact, ActivityType.BOOKING, f"Moved {appt.service_name} from {before} to {after}",
                          {"by": "business" if by_owner else "customer"}, None)
        self._emit(None, WebhookEvent.APPOINTMENT_RESCHEDULED, appt, row)
        self.db.commit()
        business = self.db.get(Business, appt.business_id)
        name = business.name if business else "us"
        waiting = appt.status == AppointmentStatus.PENDING
        text = (f"Your {appt.service_name} booking with {name} was moved from {before} to {after}."
                + (f" It isn't confirmed until {name} approves it." if waiting else ""))
        if by_owner:
            self._tell_customer(appt, f"Your booking with {name} was moved", text)
        else:
            if appt.customer_email:
                self._send(appt.customer_email, f"Your booking with {name} was moved",
                           f"Hi {appt.customer_name},\n\n{text}")
            if business and business.email:
                self._send(business.email, f"Booking moved: {appt.service_name} on {after}",
                           f"{appt.customer_name} moved their {appt.service_name} booking from {before} to {after}."
                           + (" Approve the new time in your portal." if waiting else ""))
        return appt

    def summary(self, appt: Appointment) -> dict[str, Any]:
        row = self.settings_for(appt.business_id)
        business = self.db.get(Business, appt.business_id)
        today = datetime.now(UTC).astimezone(self.rules(row).tz).date()
        return {"movable": self._movable(appt, by_owner=False), "needs_approval": not row.auto_confirm,
                "today": today.isoformat(), "last_day": (today + timedelta(days=row.max_days_ahead)).isoformat(),
                "timezone": row.timezone,
                "business_name": business.name if business else "", "service": appt.service_name,
                "when": self._local(row, appt.starts_at), "status": appt.status.value,
                "cancellable": appt.status in BLOCKING_STATUSES and _aware(appt.starts_at) > datetime.now(UTC)}

    # --- Owner -------------------------------------------------------------------------------
    def appointments(self, business_id: uuid.UUID, start: datetime | None, end: datetime | None,
                     status: AppointmentStatus | None) -> Sequence[Appointment]:
        stmt = select(Appointment).where(Appointment.business_id == business_id)
        if start:
            stmt = stmt.where(Appointment.starts_at >= start)
        if end:
            stmt = stmt.where(Appointment.starts_at < end)
        if status:
            stmt = stmt.where(Appointment.status == status)
        return self.db.scalars(stmt.order_by(Appointment.starts_at).limit(500)).all()

    def appointment(self, business_id: uuid.UUID, appointment_id: uuid.UUID) -> Appointment:
        appt = self.db.get(Appointment, appointment_id)
        if appt is None or appt.business_id != business_id:
            raise NotFoundError("Appointment not found")
        return appt

    def owner_action(self, business_id: uuid.UUID, appointment_id: uuid.UUID, action: str,
                     user_id: uuid.UUID | None = None) -> Appointment:
        appt = self.appointment(business_id, appointment_id)
        if action not in OWNER_ACTIONS:
            raise ValidationFailedError(f"Unknown action '{action}'")
        self.db.refresh(appt, with_for_update=True)
        target, allowed_from = OWNER_ACTIONS[action]
        if appt.status not in allowed_from:
            raise ConflictError(f"Cannot {action} a {appt.status.value} appointment")
        appt.status = target
        if target == AppointmentStatus.CANCELLED:
            appt.cancelled_at = datetime.now(UTC)
            self._emit(Trigger.APPOINTMENT_CANCELLED, WebhookEvent.APPOINTMENT_CANCELLED, appt,
                       self.settings_for(business_id))
        elif target == AppointmentStatus.COMPLETED and _aware(appt.starts_at) <= datetime.now(UTC):
            self.usage.record(business_id, UsageKind.BOOKING_COMPLETED, "appointment", appt.id, source=appt.source,
                              actor_id=user_id)
        elif target == AppointmentStatus.NO_SHOW:
            self.usage.void(UsageKind.BOOKING_COMPLETED, appt.id, "changed to a no-show")
        self.db.commit()
        if target in (AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED):
            business = self.db.get(Business, business_id)
            name = business.name if business else "us"
            self._tell_customer(
                appt, f"Your booking with {name} was {target.value}",
                f"Your {appt.service_name} booking with {name} on "
                f"{self._local(self.settings_for(business_id), appt.starts_at)} was {target.value}.")
        return appt
