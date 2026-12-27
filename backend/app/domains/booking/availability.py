"""Appointment availability (pure): weekly opening hours + rules → bookable slots.

Opening hours are clock times in the business's IANA timezone; lengths are measured in real time, so a day when the
clocks change comes out right. Slots are returned as timezone-aware datetimes and stored in UTC.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import ValidationFailedError

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

DEFAULT_WEEKLY_HOURS: dict[str, list[list[str]]] = {
    **{d: [["09:00", "17:00"]] for d in WEEKDAYS[:5]},
    "sat": [["09:00", "12:00"]],
    "sun": [],
}


@dataclass(frozen=True)
class BookingRules:
    timezone: str = "Asia/Manila"
    slot_minutes: int = 30
    buffer_minutes: int = 0
    lead_time_hours: int = 2
    max_days_ahead: int = 30
    weekly_hours: dict[str, list[list[str]]] = field(default_factory=lambda: DEFAULT_WEEKLY_HOURS)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def validate_rules(rules: BookingRules) -> BookingRules:
    try:
        _ = rules.tz
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationFailedError(f"Unknown timezone '{rules.timezone}'") from exc
    if not 10 <= rules.slot_minutes <= 240:
        raise ValidationFailedError("Slot length must be between 10 and 240 minutes")
    if not 0 <= rules.buffer_minutes <= 120 or not 0 <= rules.lead_time_hours <= 168:
        raise ValidationFailedError("Invalid buffer or lead time")
    if not 1 <= rules.max_days_ahead <= 180:
        raise ValidationFailedError("Booking window must be 1-180 days")
    for day, windows in rules.weekly_hours.items():
        if day not in WEEKDAYS:
            raise ValidationFailedError(f"Unknown weekday '{day}'")
        for window in windows:
            if len(window) != 2 or not all(_HHMM.match(t) for t in window) or window[0] >= window[1]:
                raise ValidationFailedError(f"Invalid opening hours {window} on {day}")
    return rules


def _overlaps(start: datetime, end: datetime, busy: Iterable[tuple[datetime, datetime]], buffer: timedelta) -> bool:
    return any(start < b_end + buffer and b_start - buffer < end for b_start, b_end in busy)


def available_slots(rules: BookingRules, day: date, duration_minutes: int,
                    busy: Iterable[tuple[datetime, datetime]], now: datetime) -> list[datetime]:
    """Start times on `day` (business-local) where a `duration_minutes` service fits."""
    tz = rules.tz
    local_now = now.astimezone(tz)
    if day < local_now.date() or day > local_now.date() + timedelta(days=rules.max_days_ahead):
        return []
    earliest = now + timedelta(hours=rules.lead_time_hours)
    busy = list(busy)
    duration = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=rules.slot_minutes)
    buffer = timedelta(minutes=rules.buffer_minutes)
    slots: list[datetime] = []
    for open_at, close_at in rules.weekly_hours.get(WEEKDAYS[day.weekday()], []):
        # In UTC, because adding hours to a local time ignores a clock change in between.
        cursor = datetime.combine(day, time.fromisoformat(open_at), tz).astimezone(UTC)
        window_end = datetime.combine(day, time.fromisoformat(close_at), tz).astimezone(UTC)
        while cursor + duration <= window_end:
            local = cursor.astimezone(tz)
            # The night the clocks go back has "1:30 AM" twice; only the first is offered, so the time is never unclear.
            if cursor >= earliest and not local.fold and not _overlaps(cursor, cursor + duration, busy, buffer):
                slots.append(local)
            cursor += step
    return slots


WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _clock(hhmm: str) -> str:
    return time.fromisoformat(hhmm).strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def describe_hours(weekly_hours: dict[str, list[list[str]]]) -> str:
    """"Monday to Friday: 9 AM to 5 PM. Saturday: 9 AM to 12 PM. Sunday: closed." """
    days = [" and ".join(f"{_clock(a)} to {_clock(b)}" for a, b in weekly_hours.get(d, [])) or "closed"
            for d in WEEKDAYS]
    parts, first = [], 0
    for i in range(1, len(days) + 1):
        if i == len(days) or days[i] != days[first]:
            names = WEEKDAY_NAMES[first] if i - first == 1 else f"{WEEKDAY_NAMES[first]} to {WEEKDAY_NAMES[i - 1]}"
            parts.append(f"{names}: {days[first]}")
            first = i
    return ". ".join(parts) + "."


def is_bookable(rules: BookingRules, start: datetime, duration_minutes: int,
                busy: Iterable[tuple[datetime, datetime]], now: datetime) -> bool:
    if start.tzinfo is None:
        return False
    local = start.astimezone(rules.tz)
    return any(s.astimezone(UTC) == start.astimezone(UTC)
               for s in available_slots(rules, local.date(), duration_minutes, busy, now))
