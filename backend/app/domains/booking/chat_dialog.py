"""Booking inside the website chat: a set of questions, not a model.

It fills in what is still missing (service, day, time, name, phone or email), shows it all back, and books only after a
clear yes. It can offer only the times the calendar gives it, and it never says "booked" for something the owner still
has to approve. The visitor may answer in any order, change their mind, ask something else in between, or stop.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from app.domains.chatbot.guardrails import extract_contact
from app.domains.chatbot.knowledge import tokenize
from app.domains.voice.dialog import ORDINALS, parse_day, say_day, say_time

MAX_MISSES = 2
MAX_OPTIONS = 6

_BOOK_VERBS = re.compile(r"\b(book|booking|reserve|reservation|appointment|appt|schedule|pa-?book|magpa-?book|"
                         r"mag-?book|pa-?schedule|magpa-?schedule|pa-?reserve)\b", re.I)
_OPENINGS = re.compile(r"\b(available|availability|slots?|vacant|bakante|free)\b", re.I)
_CHANGING = re.compile(r"\b(cancel|reschedule|move|change|existing|my (booking|appointment|reservation))\b", re.I)
_ABOUT_BOOKING = re.compile(
    r"^\s*(do|does|is|are)\b.*\b(need|needed|required|necessary|have to|must)\b|\bwalk[- ]?ins?\b|"
    r"\b(fee|deposit|charge|cost|how much|magkano|policy)\b|^\s*how (do|can|to)\b", re.I)
_STOP = re.compile(r"^\W*(cancel|stop|quit|exit|never ?mind|forget it|no thanks?|(h?u)?wag na)\b", re.I)
_YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok|okay|oo|opo|sige|correct|confirm(ed)?|go ahead|please do|book it|"
                  r"send it)\b", re.I)
_NO = re.compile(r"^\W*(no|nope|not|hindi|wrong|wait|change)\b", re.I)
_BUT = re.compile(r"\b(but|wait|not|except|instead)\b", re.I)
_QUESTION = re.compile(r"\?|^\s*(what|which|do|does|did|how|when|where|why|who|can|could|is|are|will|would|magkano|ano|"
                       r"saan|kailan|paano|pwede|meron|may)\b", re.I)
_NAME_LEAD = re.compile(r"^\W*((hi|hello|sure|ok|okay|yes)\W+)?(my name is|name is|name|this is|it['’]?s|it is|i am|"
                        r"i['’]?m|ako si|under|for)\b[\s:]*", re.I)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_MONTH_FIRST = re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.I)
_DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b(?:,?\s+(\d{{4}}))?", re.I)
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(?:(a\.?m|p\.?m)\b|(?:ng\s+|sa\s+)?(umaga|hapon|gabi)\b)", re.I)
_COLON = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_BARE = re.compile(r"\b(\d{1,2})\b")
_AT = re.compile(r"\b(?:at|alas)\s+(\d{1,2})\b", re.I)


@dataclass(frozen=True)
class Booked:
    confirmed: bool  # False: a request the owner still has to approve
    link: str | None = None  # where the customer can see, move or cancel it


class Ports(Protocol):
    """What the dialog needs from the platform (ChatBooking in services/chat_booking.py)."""

    business_name: str
    country: str | None  # the business's: visitors type numbers the way people there do
    services: list[dict[str, Any]]
    needs_approval: bool
    today: date

    def slots(self, day: date, service: str) -> list[datetime]: ...

    def open_days(self, service: str) -> list[date]:
        """The next few days with a free time."""
        ...

    def book(self, service: str, start: datetime, name: str, email: str | None, phone: str | None) -> Booked | str:
        """The booking, or a sentence saying why it couldn't be made."""
        ...


@dataclass
class ChatTurn:
    say: str
    options: list[str] = field(default_factory=list)  # answers to offer as buttons
    side_question: bool = False  # the visitor asked something else: answer that, then say `say` again
    finished: bool = False
    booked: Booked | None = None


# --- Reading what the visitor wrote -------------------------------------------------------------------
def wants_booking(text: str) -> bool:
    """Is this a wish to book, as opposed to a question about booking or about a booking they already have?"""
    if _CHANGING.search(text) or _ABOUT_BOOKING.search(text):
        return False
    return bool(_BOOK_VERBS.search(text))


def asks_for_openings(text: str, today: date) -> bool:
    """"Any slots on Saturday?": wants a time without saying "book"."""
    return bool(_OPENINGS.search(text)) and find_day(text, today) is not None and not _ABOUT_BOOKING.search(text)


def find_day(text: str, today: date) -> date | None:
    if re.search(r"\b(day after tomorrow|sa makalawa)\b", text, re.I):
        return today + timedelta(days=2)
    for pattern, order in ((_MONTH_FIRST, (1, 2, 3)), (_DAY_FIRST, (2, 1, 3))):
        if m := pattern.search(text):
            month, number, year = _MONTHS.index(m[order[0]][:3].lower()) + 1, int(m[order[1]]), m[order[2]]
            try:
                found = date(int(year) if year else today.year, month, number)
                return found if year or found >= today else date(today.year + 1, month, number)
            except ValueError:
                return None
    return parse_day(text, today)


def find_time(text: str, *, loose: bool = False) -> tuple[set[int], int] | None:
    """A clock time as (possible 24-hour hours, minute). `loose`: we just asked for a time, so "2" is one."""
    text = _MONTH_FIRST.sub(" ", _DAY_FIRST.sub(" ", _ISO.sub(" ", text)))
    if m := _CLOCK.search(text):
        hour, minute = int(m[1]), int(m[2] or 0)
        if not 1 <= hour <= 12 or minute > 59:
            return None
        afternoon = (m[3] or "").lower().startswith("p") or (m[4] or "").lower() in ("hapon", "gabi")
        return {hour % 12 + (12 if afternoon else 0)}, minute
    if re.search(r"\b(noon|tanghali)\b", text, re.I):
        return {12}, 0
    m = _COLON.search(text) or _AT.search(text) or (_BARE.search(text) if loose else None)
    if m is None:
        return None
    hour, minute = int(m[1]), int(m[2]) if m.re is _COLON else 0
    if hour > 23 or minute > 59:
        return None
    return ({hour} if hour > 12 or hour == 0 else {hour % 12, hour % 12 + 12}), minute


def find_service(text: str, services: list[dict[str, Any]], *, listed: bool = False) -> dict[str, Any] | None:
    """The one service this names. Two that fit equally well is no answer: ask. `listed`: "the second one" counts."""
    lowered = text.lower()
    named = [s for s in services if s["name"].lower() in lowered]
    if named:
        return max(named, key=lambda s: len(s["name"]))
    words = {w for w in tokenize(text) if len(w) > 2}  # "hair" fits both "Haircut" and "Hair color"
    scored = sorted(((sum(w in s["name"].lower() for w in words), i) for i, s in enumerate(services)), reverse=True)
    if scored and scored[0][0] and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return services[scored[0][1]]
    if listed:
        for word, index in ORDINALS.items():
            if re.search(rf"\b{word}\b", lowered) and index < len(services):
                return services[index]
    return None


def find_name(text: str) -> str | None:
    """A name typed as an answer, with any phone number or email already taken out. None when it reads like
    something else."""
    rest = _NAME_LEAD.sub("", text.strip())
    if "?" in text or _YES.match(rest) or _NO.match(rest) \
            or re.match(r"\W*(what|how|when|where|why|can|do)\b", rest, re.I):
        return None
    name = re.sub(r"[^\w .'’-]|[\d_]", " ", rest)
    name = re.sub(r"\b(and|my|phone|mobile|cell|number|no|email|address|is|contact|here|at)\b", " ", name, flags=re.I)
    words = [w for w in name.split() if re.search(r"\w", w)]
    if not 1 <= len(words) <= 5:
        return None
    return " ".join(w if any(c.isupper() for c in w) else w.capitalize() for w in words).strip(" .-")[:120] or None


def _without_contact(text: str, details: dict[str, str]) -> str:
    for key in ("email", "phone"):
        if value := details.get(key):
            text = re.sub(re.escape(value), " ", text, flags=re.I)
    return text


# --- The conversation -----------------------------------------------------------------------------------
def step(state: dict[str, Any], text: str, ports: Ports) -> ChatTurn:
    """One message. Changes `state`; an empty state after the call means the booking is over."""
    asked = state.get("ask")
    if asked and _STOP.match(text):
        state.clear()
        return ChatTurn("Okay, nothing was booked. Is there anything else I can help with?", finished=True)
    learned = _learn(state, text, ports, asked)
    if asked == "confirm" and not learned:
        if _YES.match(text) and not _BUT.search(text) and len(text.split()) <= 6:
            return _book(state, ports)
        if _NO.match(text):
            for key in ("day", "start", "wanted"):
                state.pop(key, None)
            learned = True
    if not asked or learned:
        state["misses"] = 0
        return _next(state, ports)
    if _QUESTION.search(text):
        turn = _next(state, ports)
        turn.side_question = True
        return turn
    state["misses"] = state.get("misses", 0) + 1
    if state["misses"] > MAX_MISSES:
        state.clear()
        return ChatTurn("Sorry, I'm not getting this right. Leave your name, a phone number or email and the time "
                        f"you'd like, and {ports.business_name} will get back to you.", finished=True)
    turn = _next(state, ports)
    return ChatTurn(f"Sorry, I didn't get that. {turn.say}", turn.options)


def _learn(state: dict[str, Any], text: str, ports: Ports, asked: str | None) -> bool:
    """Take whatever this message tells us. True when it told us something."""
    learned = False
    if len(ports.services) == 1 and "service" not in state:
        state["service"] = ports.services[0]["name"]
    # While we wait for a name, "Hair by Ana" is a name and not a service.
    if asked in (None, "service") or ("service" in state and asked in ("day", "time", "confirm")):
        service = find_service(text, ports.services, listed=asked == "service")
        if service and service["name"] != state.get("service"):
            state["service"] = service["name"]
            state.pop("start", None)
            learned = True
    if asked != "details":
        day = find_day(text, ports.today)
        if day is not None and day.isoformat() != state.get("day"):
            state["day"] = day.isoformat()
            state.pop("start", None)
            learned = True
        wanted = find_time(text, loose=asked == "time")
        if wanted is not None:
            state["wanted"] = [sorted(wanted[0]), wanted[1]]
            state.pop("start", None)
            learned = True
        elif asked == "time":
            for word, index in ORDINALS.items():
                offered = state.get("offered", [])
                if re.search(rf"\b{word}\b", text, re.I) and offered and index < len(offered):
                    state["start"] = offered[index]
                    learned = True
                    break
    details = extract_contact(text, ports.country)
    for key in ("email", "phone"):
        if details.get(key) and details[key] != state.get(key):
            state[key] = details[key]
            learned = True
    name = details.get("name")
    if name is None and asked == "details" and "name" not in state:
        name = find_name(_without_contact(text, details))
    if name and name != state.get("name"):
        state["name"] = name
        learned = True
    return learned


def _ask(state: dict[str, Any], what: str, say: str, options: list[str] | None = None) -> ChatTurn:
    state["ask"] = what
    return ChatTurn(say, (options or [])[:MAX_OPTIONS])


def _next(state: dict[str, Any], ports: Ports) -> ChatTurn:
    """Ask for the first thing still missing, or show it all back."""
    if "service" not in state:
        return _ask(state, "service", "Sure. What would you like to book?", [s["name"] for s in ports.services])
    if "start" not in state:
        turn = _choose_time(state, ports)
        if turn is not None:
            return turn
    start = datetime.fromisoformat(state["start"])
    when = f"{say_day(start.date(), ports.today)} at {say_time(start)}"
    has_contact = bool(state.get("email") or state.get("phone"))
    if "name" not in state or not has_contact:
        if has_contact:
            say = "What name should I put it under?"
        elif "name" in state:
            say = f"Thanks, {state['name']}. What phone number or email can {ports.business_name} reach you on?"
        else:
            say = f"{state['service']}, {when}. What's your name, and a phone number or email?"
        return _ask(state, "details", say)
    contact = " / ".join(state[k] for k in ("phone", "email") if state.get(k))
    question = "Shall I send this request?" if ports.needs_approval else "Shall I book it?"
    return _ask(state, "confirm", f"{state['service']}, {when}, for {state['name']} ({contact}). {question}",
                ["Yes, send it" if ports.needs_approval else "Yes, book it", "No, change the time"])


def _choose_time(state: dict[str, Any], ports: Ports) -> ChatTurn | None:
    """Settle the day and time against the real calendar. None: a free time is chosen."""
    service = state["service"]
    lead = ""
    if "day" in state:
        day = date.fromisoformat(state["day"])
        slots = ports.slots(day, service)
        if slots:
            offered = _spread(slots)
            say = f"{_capital(say_day(day, ports.today))} for {service}: these times are free. Which would you like?"
            if wanted := state.pop("wanted", None):
                hours, minute = wanted
                match = [s for s in slots if s.hour in hours and s.minute == minute]
                if len(match) == 1:
                    state["start"] = match[0].isoformat()
                    return None
                if match:  # "at 9" and both 9 AM and 9 PM are free
                    offered, say = match, "Morning or evening?"
                else:
                    target = min(hours, key=lambda h: min(abs(s.hour - h) for s in slots)) * 60 + minute
                    offered = sorted(sorted(slots, key=lambda s: abs(s.hour * 60 + s.minute - target))[:3])
                    say = f"That time isn't free {say_day(day, ports.today)}. The closest are these. Would one work?"
            state["offered"] = [s.isoformat() for s in offered]
            return _ask(state, "time", say, [say_time(s) for s in offered])
        lead = f"There's nothing free {say_day(day, ports.today)}. "
        state.pop("day")
    days = ports.open_days(service)
    if not days:
        state.clear()
        return ChatTurn(f"There are no free times for {service} right now. Leave your name and a phone number or "
                        f"email, and {ports.business_name} will get back to you.", finished=True)
    return _ask(state, "day", f"{lead}Which day would you like?", [_capital(say_day(d, ports.today)) for d in days])


def _spread(slots: list[datetime]) -> list[datetime]:
    """A handful of times across the whole day, so the afternoon isn't hidden behind the morning."""
    if len(slots) <= MAX_OPTIONS:
        return slots
    gap = (len(slots) - 1) / (MAX_OPTIONS - 1)
    return [slots[round(i * gap)] for i in range(MAX_OPTIONS)]


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _book(state: dict[str, Any], ports: Ports) -> ChatTurn:
    start = datetime.fromisoformat(state["start"])
    result = ports.book(state["service"], start, state["name"], state.get("email"), state.get("phone"))
    if isinstance(result, str):  # most likely someone else took it a moment ago: offer what is left
        state.pop("start", None)
        state.pop("wanted", None)
        turn = _next(state, ports)
        return ChatTurn(f"{result} {turn.say}", turn.options, finished=turn.finished)
    what = f"{state['service']}, {say_day(start.date(), ports.today)} at {say_time(start)}"
    state.clear()
    say = (f"You're booked: {what}." if result.confirmed else
           f"Your request is sent: {what}. It isn't confirmed yet. {ports.business_name} will check it and get back to "
           "you.")
    return ChatTurn(say, finished=True, booked=result)
