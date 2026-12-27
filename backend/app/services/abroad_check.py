"""Which saved records of businesses abroad look wrong, and what they would become. It reads and changes nothing.

Before booking followed the business's country, every business was put on Manila time and a local number typed by a
visitor was read as a Philippine one. Those records stay as they are until someone decides: a customer was told a time
from them. This shows each one with its likely correction (docs/ABROAD_RECORDS.md).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domains.booking.enums import BLOCKING_STATUSES
from app.domains.geo.countries import HOME_COUNTRY
from app.domains.geo.phones import misread_as_home
from app.models import (
    Appointment,
    BookingSettings,
    Business,
    BusinessContact,
    Call,
    Claim,
    Contact,
    VoiceSettings,
)
from app.services.booking_service import BookingService

PHONES = (Contact.phone, Appointment.customer_phone, Call.caller_number, Claim.claimant_phone, BusinessContact.value,
          VoiceSettings.phone_number, VoiceSettings.forward_number)


def _masked(phone: str) -> str:
    return f"{phone[:2]}{'*' * (len(phone) - 6)}{phone[-4:]}"


def check(db: Session, settings: Settings) -> dict[str, Any]:
    return {"time_zones": _time_zones(db, settings), "phone_numbers": _phones(db)}


def _time_zones(db: Session, settings: Settings) -> list[dict[str, Any]]:
    service, found = BookingService(db, settings), []
    for business, row in db.execute(select(Business, BookingSettings).join(
            BookingSettings, BookingSettings.business_id == Business.id).where(
            Business.country != HOME_COUNTRY, BookingSettings.timezone != "").order_by(Business.name)):
        status = service.zone_status(business, row)
        if not status["timezone_needs_choice"]:
            continue
        saved, right = ZoneInfo(row.timezone), status["timezone_suggested"]
        upcoming = db.scalars(select(Appointment).where(
            Appointment.business_id == business.id, Appointment.status.in_(BLOCKING_STATUSES),
            Appointment.starts_at > datetime.now(UTC)).order_by(Appointment.starts_at)).all()
        bookings = []
        for appt in upcoming:
            start = appt.starts_at if appt.starts_at.tzinfo else appt.starts_at.replace(tzinfo=UTC)
            told = start.astimezone(saved)  # the clock time in the customer's email
            meant = told.replace(tzinfo=ZoneInfo(right)).astimezone(UTC).isoformat() if right else None
            bookings.append({"id": str(appt.id), "customer_was_told": f"{told:%a %d %b %Y %I:%M %p}",
                             "saved_as": start.astimezone(UTC).isoformat(), "would_become": meant})
        found.append({"business_id": str(business.id), "business": business.name, "country": business.country,
                      "booking_on": row.enabled, "saved_zone": row.timezone, "likely_zone": right,
                      "upcoming_bookings": bookings})
    return found


def _phones(db: Session) -> list[dict[str, Any]]:
    found = []
    for column in PHONES:
        table = column.class_
        for business_id, country, value in db.execute(
                select(Business.id, Business.country, column).join(table, table.business_id == Business.id)
                .where(Business.country != HOME_COUNTRY, column.like("63%"))):
            if really := misread_as_home(value, country):
                found.append({"business_id": str(business_id), "country": country,
                              "where": f"{table.__tablename__}.{column.key}", "saved": _masked(value),
                              "would_become": _masked(really)})
    return found
