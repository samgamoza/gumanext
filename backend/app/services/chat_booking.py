"""Connects the chat's booking dialog to the booking calendar."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import GumaNextError, RateLimitedError
from app.core.rate_limit import get_rate_limiter
from app.domains.booking.chat_dialog import Booked
from app.domains.crm.enums import ContactSource
from app.models import Business
from app.services.booking_service import BookingService

OPEN_DAYS_OFFERED = 5


class ChatBooking:
    """Implements `chat_dialog.Ports`."""

    def __init__(self, db: Session, settings: Settings, business: Business, ip: str | None) -> None:
        self.db, self.settings, self.business, self.ip = db, settings, business, ip
        self.booking = BookingService(db, settings)
        self.business_name = business.name
        self.country = business.country
        self.services = self.booking.booking_services(business.id)
        self.contact_id: uuid.UUID | None = None
        if self.services:
            row = self.booking.settings_for(business.id)
            self.rules = self.booking.rules(row)
            self.needs_approval = not row.auto_confirm
            self.today: date = datetime.now(self.rules.tz).date()

    def slots(self, day: date, service: str) -> list[datetime]:
        return self.booking.slots_for_business(self.business.id, day, service)

    def open_days(self, service: str) -> list[date]:
        return self.booking.open_days(self.business.id, service, OPEN_DAYS_OFFERED)

    def book(self, service: str, start: datetime, name: str, email: str | None, phone: str | None) -> Booked | str:
        try:
            get_rate_limiter().check("booking", self.ip or "unknown", 10)  # shared with the booking form
            appt, token = self.booking.book_for_business(self.business.id, {
                "service": service, "start": start, "name": name, "email": email, "phone": phone,
                "notes": "Booked in the website chat"}, source=ContactSource.CHATBOT)
        except RateLimitedError:
            return "I can't take more bookings from here right now. Please call us instead."
        except GumaNextError as exc:  # taken a moment ago, or the owner just changed the services
            return exc.message
        self.contact_id = appt.contact_id
        return Booked(confirmed=appt.status.value == "confirmed", link=self.booking.manage_link(token))
