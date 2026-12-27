"""Booking in the website chat: what counts as wanting to book, and the conversation itself."""

from datetime import date, datetime, timedelta

import pytest

from app.domains.booking.availability import DEFAULT_WEEKLY_HOURS, describe_hours
from app.domains.booking.chat_dialog import (
    Booked,
    asks_for_openings,
    find_day,
    find_name,
    find_service,
    find_time,
    step,
    wants_booking,
)

TODAY = date(2026, 12, 21)  # Monday
SALON = [{"name": "Haircut", "duration_minutes": 45}, {"name": "Hair color", "duration_minutes": 120},
         {"name": "Manicure", "duration_minutes": 45}]


class Ports:
    business_name = "Glow Salon"
    country = "PH"
    today = TODAY

    def __init__(self, services=SALON, needs_approval=False, free=None):
        self.services, self.needs_approval, self.booked, self.refuse = services, needs_approval, [], None
        self.free = free  # {day: [hours]}; None: 9 AM to 4 PM on weekdays

    def slots(self, day, service):
        hours = self.free.get(day, []) if self.free is not None else (range(9, 17) if day.weekday() < 5 else [])
        return [datetime(day.year, day.month, day.day, h) for h in hours]

    def open_days(self, service):
        return [d for d in (TODAY + timedelta(days=n) for n in range(14)) if self.slots(d, service)][:5]

    def book(self, service, start, name, email, phone):
        if self.refuse:
            return self.refuse
        self.booked.append((service, start, name, email, phone))
        return Booked(confirmed=not self.needs_approval, link="http://portal.test/booking/x")


def talk(ports, *messages):
    state, turn = {}, None
    for message in messages:
        turn = step(state, message, ports)
    return state, turn


@pytest.mark.parametrize(("text", "expected"), [
    ("I want to book a haircut", True), ("pwede magpa-book bukas?", True), ("Can I make an appointment?", True),
    ("Do I need an appointment?", False), ("cancel my booking", False), ("How much is the booking fee?", False),
    ("Can I reschedule?", False), ("What time do you close?", False), ("Do you take walk-ins or bookings?", False),
    ("Is a reservation required?", False),
])
def test_only_a_wish_to_book_starts_a_booking(text, expected):
    assert wants_booking(text) is expected


def test_asking_for_a_free_time_on_a_day_counts_too():
    assert asks_for_openings("Any slots on Saturday?", TODAY)
    assert not asks_for_openings("Is parking free?", TODAY)


def test_days_and_times_people_type():
    assert find_day("Dec 28 please", TODAY) == date(2026, 12, 28)
    assert find_day("the 5th of January", TODAY) == date(2027, 1, 5)  # already past this year
    assert find_day("day after tomorrow", TODAY) == date(2026, 12, 23)
    assert find_day("February 30", TODAY) is None
    assert find_time("Dec 28 at 2pm") == ({14}, 0)
    assert find_time("10:30 am") == ({10}, 30)
    assert find_time("3 ng hapon") == ({15}, 0)
    assert find_time("book for 2 people") is None  # a number is a time only once we've asked for one
    assert find_time("2", loose=True) == ({2, 14}, 0)
    assert find_time("Dec 28") is None


def test_an_unclear_service_is_asked_about_not_guessed():
    assert find_service("something for my hair", SALON) is None  # two of them are for hair
    assert find_service("hair color", SALON)["name"] == "Hair color"
    assert find_service("the second one", SALON, listed=True)["name"] == "Hair color"


def test_names():
    assert find_name("Maria Peña") == "Maria Peña"
    assert find_name("it's juan dela cruz") == "Juan Dela Cruz"
    assert find_name("what do you need it for?") is None
    assert find_name("yes") is None


def test_a_whole_booking_needs_a_clear_yes():
    ports = Ports()
    state, turn = talk(ports, "I'd like to book")
    assert turn.options == ["Haircut", "Hair color", "Manicure"]
    state, turn = talk(ports, "I'd like to book", "Haircut", "tomorrow", "2 pm", "Maria Santos 0917 555 0142")
    assert "Haircut, tomorrow at 2 PM, for Maria Santos (0917 555 0142)" in turn.say
    assert ports.booked == []  # nothing is booked by describing it
    turn = step(state, "Yes, book it", ports)
    assert ports.booked == [("Haircut", datetime(2026, 12, 22, 14), "Maria Santos", None, "0917 555 0142")]
    assert turn.booked.confirmed and turn.say.startswith("You're booked") and state == {}


def test_everything_in_one_message():
    ports = Ports()
    _, turn = talk(ports, "Book a manicure on Wednesday at 10am. My name is Ana Cruz, ana@example.ph")
    assert "Manicure, Wednesday, December 23 at 10 AM, for Ana Cruz (ana@example.ph)" in turn.say


def test_a_request_is_never_called_booked():
    ports = Ports(needs_approval=True)
    _, turn = talk(ports, "book a haircut tomorrow 9am", "Ben, ben@example.ph", "yes")
    assert ports.booked and "You're booked" not in turn.say
    assert "It isn't confirmed yet" in turn.say


def test_only_free_times_are_offered():
    ports = Ports(free={date(2026, 12, 22): [9, 10, 16]})
    _, turn = talk(ports, "book a haircut tomorrow at 2pm")
    assert turn.options == ["9 AM", "10 AM", "4 PM"] and "isn't free" in turn.say
    _, turn = talk(ports, "book a haircut on Friday")
    assert "nothing free Friday" in turn.say and turn.options == ["Tomorrow"]
    _, turn = talk(Ports(free={}), "book a haircut")
    assert turn.finished and "no free times" in turn.say


def test_a_time_taken_at_the_last_moment():
    ports = Ports()
    state, _ = talk(ports, "book a haircut tomorrow 9am", "Ben, ben@example.ph")
    ports.refuse = "That time is no longer available."
    turn = step(state, "yes", ports)
    assert turn.say.startswith("That time is no longer available.") and turn.options and turn.booked is None


def test_changing_your_mind():
    ports = Ports()
    state, _ = talk(ports, "book a haircut tomorrow 9am", "Ben, ben@example.ph")
    turn = step(state, "yes but make it 3pm", ports)
    assert "at 3 PM" in turn.say and ports.booked == []
    turn = step(state, "No, change the time", ports)
    assert "Which day" in turn.say and state["name"] == "Ben"
    turn = step(state, "never mind", ports)
    assert state == {} and "nothing was booked" in turn.say


def test_questions_in_between_and_giving_up():
    ports = Ports()
    state, _ = talk(ports, "book a haircut")
    turn = step(state, "do you have parking?", ports)
    assert turn.side_question and "Which day" in turn.say and state["service"] == "Haircut"
    for _ in range(3):
        turn = step(state, "hmm", ports)
    assert turn.finished and state == {} and "Leave your name" in turn.say


def test_hours_in_words():
    assert describe_hours(DEFAULT_WEEKLY_HOURS) == \
        "Monday to Friday: 9 AM to 5 PM. Saturday: 9 AM to 12 PM. Sunday: closed."
    assert describe_hours({"mon": [["08:30", "12:00"], ["13:00", "17:00"]]}) == \
        "Monday: 8:30 AM to 12 PM and 1 PM to 5 PM. Tuesday to Sunday: closed."
