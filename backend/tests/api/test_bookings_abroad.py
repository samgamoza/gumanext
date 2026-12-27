"""Booking and leaving a number with a business in the Philippines, the US and the UK."""

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.config import get_settings
from app.models import Appointment, AutomationRule, BookingSettings, Business, Contact, User
from app.services.abroad_check import check
from app.services.automation_service import AutomationService
from app.services.booking_service import BookingService
from app.services.providers import providers
from tests.api.test_phase3_platform import _next_weekday, _owner, _plan

PLACES = {
    "PH": {"name": "Reyes Dental Clinic", "city": "Malolos", "province": "Bulacan", "phone": "0917 555 0102"},
    "US": {"name": "Otterbrook Dental", "city": "Springfield", "province": "Illinois", "phone": "(217) 555-0142"},
    "GB": {"name": "Larkmere Dental", "city": "Bristol", "phone": "0117 496 0123"},
    "US?": {"name": "Pinefall Dental", "city": "Springfield", "phone": "(417) 555-0142"},  # which Springfield?
}
ZONES = {"PH": "Asia/Manila", "US": "America/Chicago", "GB": "Europe/London"}
# What a visitor types, and what is saved.
TYPED = {"PH": ("0918 555 0177", "639185550177"), "US": ("(217) 555-0177", "12175550177"),
         "GB": ("0117 496 0177", "441174960177")}
SERVICES = [{"name": "Check-up", "duration_minutes": 60}]
SETTINGS = "/api/v1/customer/booking/settings"


@pytest.fixture
def shop(client, admin_headers):
    """A claimed business on the Business plan in one of the places above, with its owner's sign-in."""
    def make(key: str):
        business = client.post("/api/v1/businesses", headers=admin_headers, json={
            **PLACES[key], "country": key[:2], "industry": "dental clinic", "email": "owner@example.com"}).json()
        website = client.post("/api/v1/websites/generate", headers=admin_headers,
                              json={"business_id": business["id"], "publish": True}).json()
        site = {"business": business, "website": website}
        headers = _owner(client, site, "owner@example.com")
        _plan(client, headers, "business")
        return business, f"/api/v1/public/sites/{website['subdomain']}", headers
    return make


def _on(client, headers, **more):
    return client.put(SETTINGS, headers=headers, json={"enabled": True, "services": SERVICES, **more})


@pytest.mark.parametrize("country", list(ZONES))
def test_a_booking_is_made_by_the_clock_of_the_business(client, shop, db, country):
    business, site, owner = shop(country)
    zone = ZoneInfo(ZONES[country])
    settings = client.get(SETTINGS, headers=owner).json()
    assert settings["timezone"] == ZONES[country] and not settings["timezone_needs_choice"]
    assert _on(client, owner).status_code == 200

    info = client.get(f"{site}/booking").json()
    assert info["timezone"] == ZONES[country] and info["today"] == datetime.now(zone).date().isoformat()
    day = _next_weekday(3)
    slots = client.get(f"{site}/booking/slots", params={"date": day.isoformat(), "service": "Check-up"}).json()
    assert (slots[0]["label"], slots[-1]["label"]) == ("9:00 AM", "4:00 PM")

    typed, stored = TYPED[country]
    made = client.post(f"{site}/booking", json={"service": "Check-up", "start": slots[2]["start"], "name": "Ana Lee",
                                                "email": "ana@example.com", "phone": typed})
    assert made.status_code == 201, made.text
    appt = db.query(Appointment).one()
    starts = appt.starts_at.replace(tzinfo=UTC) if appt.starts_at.tzinfo is None else appt.starts_at
    assert starts == datetime(day.year, day.month, day.day, 10, tzinfo=zone)  # 10 AM there, whatever that is in UTC
    assert appt.customer_phone == stored and db.query(Contact).one().phone == stored

    told = f"{day:%A, %d %B %Y} at 10:00 AM"
    mails = [m for m in providers.email.outbox if told in m.text]
    assert {m.to for m in mails} == {"ana@example.com", "owner@example.com"}
    token = re.search(r"/booking/([\w-]+)", next(m for m in mails if m.to == "ana@example.com").text).group(1)
    page = client.get(f"/api/v1/public/booking/{token}").json()
    assert page["when"] == told and page["timezone"] == ZONES[country]

    # The reminder says the same time, and the customer can move it to another one of theirs.
    client.post("/api/v1/customer/automations/presets/appointment_reminder", headers=owner)
    assert db.query(AutomationRule).count() == 1
    assert AutomationService(db, get_settings()).tick(now=starts - timedelta(hours=20))["reminders"] == 1
    assert told in providers.email.outbox[-1].text
    free = client.get(f"/api/v1/public/booking/{token}/slots", params={"date": day.isoformat()}).json()
    moved = client.post(f"/api/v1/public/booking/{token}/reschedule", json={"start": free[-1]["start"]}).json()
    assert moved["when"].endswith("at 04:00 PM")


@pytest.mark.parametrize("country", list(ZONES))
def test_booking_in_the_chat_with_a_local_number(client, shop, db, country):
    business, site, owner = shop(country)
    assert _on(client, owner).status_code == 200
    client.put("/api/v1/customer/chatbot/settings", headers=owner, json={"enabled": True})
    typed, stored = TYPED[country]
    day = _next_weekday(3)
    session, reply = None, {}
    for message in ("I'd like to book a check-up", f"{day:%B} {day.day}", "10 am", f"Ana Lee, {typed}", "yes"):
        reply = client.post(f"{site}/chat", json={"message": message, "session_token": session}).json()
        session = reply["session_token"]
    assert "You're booked" in reply["reply"], reply
    appt = db.query(Appointment).one()
    starts = appt.starts_at.replace(tzinfo=UTC) if appt.starts_at.tzinfo is None else appt.starts_at
    assert starts == datetime(day.year, day.month, day.day, 10, tzinfo=ZoneInfo(ZONES[country]))
    assert appt.customer_phone == stored and appt.customer_name == "Ana Lee"


@pytest.mark.parametrize("country", list(ZONES))
def test_a_number_left_in_the_chat_or_the_contact_form(client, shop, db, country):
    business, site, owner = shop(country)
    client.put("/api/v1/customer/chatbot/settings", headers=owner, json={"enabled": True})
    typed, stored = TYPED[country]
    reply = client.post(f"{site}/chat", json={"message": f"Please call me, my name is Ana Lee, {typed}"}).json()
    assert "passed your details" in reply["reply"]
    client.post(f"{site}/contact", headers={"Accept": "application/json"},
                data={"name": "Ana Lee", "phone": typed, "message": "Do you have time this week?"})
    contact = db.query(Contact).one()  # the same person both times
    assert contact.phone == stored
    waiting = client.get("/api/v1/customer/follow-ups", headers=owner).json()
    assert {f["contact"]["phone"] for f in waiting if f.get("contact")} == {stored}


def test_an_owner_picks_the_zone_when_the_address_leaves_it_open(client, shop, db):
    business, site, owner = shop("US?")
    settings = client.get(SETTINGS, headers=owner).json()
    assert settings["timezone"] == "" and settings["timezone_needs_choice"] and settings["timezone_suggested"] is None
    assert {"America/New_York", "America/Chicago"} <= set(settings["timezone_choices"])

    refused = _on(client, owner, timezone="")
    assert refused.status_code == 422 and refused.json()["error"] == "timezone_needed"
    assert client.get(f"{site}/booking").status_code == 404
    elsewhere = _on(client, owner, timezone="Asia/Manila")
    assert elsewhere.status_code == 422
    # Everything else can be saved in the meantime.
    assert client.put(SETTINGS, headers=owner, json={"services": SERVICES, "timezone": ""}).status_code == 200

    done = _on(client, owner, timezone="America/Chicago").json()
    assert done["timezone"] == "America/Chicago" and not done["timezone_needs_choice"]
    assert client.get(f"{site}/booking").json()["timezone"] == "America/Chicago"


def test_the_zone_follows_when_the_owner_completes_their_address(client, shop, db):
    business, _, owner = shop("US?")
    assert client.get(SETTINGS, headers=owner).json()["timezone"] == ""
    db.get(Business, uuid.UUID(business["id"])).province = "Missouri"
    db.commit()
    assert client.get(SETTINGS, headers=owner).json()["timezone"] == "America/Chicago"


def test_bookings_saved_on_manila_time_stay_and_are_reported(client, shop, db):
    """What the old code left behind: a clinic in Illinois taking bookings by the clock in Manila."""
    business, site, owner = shop("US")
    business_id = uuid.UUID(business["id"])
    client.get(SETTINGS, headers=owner)
    row = db.get(BookingSettings, business_id)
    row.timezone, row.enabled, row.services = "Asia/Manila", True, SERVICES
    day = date.today() + timedelta(days=5)
    ten = datetime(day.year, day.month, day.day, 10, tzinfo=ZoneInfo("Asia/Manila"))
    db.add(Appointment(business_id=business_id, service_name="Check-up", starts_at=ten.astimezone(UTC),
                       ends_at=(ten + timedelta(hours=1)).astimezone(UTC), status="confirmed", customer_name="Ana",
                       customer_phone="632175550177", manage_token_hash="x" * 64))
    db.commit()

    settings = client.get(SETTINGS, headers=owner).json()
    assert settings["timezone"] == "Asia/Manila" and settings["timezone_needs_choice"]
    assert settings["timezone_suggested"] == "America/Chicago" and settings["upcoming_bookings"] == 1

    report = check(db, get_settings())
    (zone,), (phone,) = report["time_zones"], report["phone_numbers"]
    assert zone["likely_zone"] == "America/Chicago" and zone["booking_on"]
    booking = zone["upcoming_bookings"][0]
    assert booking["customer_was_told"].endswith("10:00 AM")
    assert datetime.fromisoformat(booking["would_become"]) == ten.replace(tzinfo=ZoneInfo("America/Chicago"))
    assert phone["where"] == "appointments.customer_phone" and phone["saved"] == "63******0177"
    assert phone["would_become"].startswith("12") and "5550" not in str(phone["would_become"])

    # The owner picks the right zone: new times are right, and the booking keeps the moment it had.
    assert client.put(SETTINGS, headers=owner, json={"timezone": "America/Chicago"}).status_code == 200
    db.expire_all()
    appt = db.query(Appointment).one()
    starts = appt.starts_at.replace(tzinfo=UTC) if appt.starts_at.tzinfo is None else appt.starts_at
    assert starts == ten and appt.customer_phone == "632175550177"
    assert check(db, get_settings())["time_zones"] == []


def test_a_booking_that_crosses_a_clock_change_keeps_its_length(client, shop, db):
    business, site, owner = shop("US")
    night = {d: [["00:00", "05:00"]] for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    _on(client, owner, weekly_hours=night, services=[{"name": "Night guard", "duration_minutes": 120}])
    service = BookingService(db, get_settings())
    now = datetime(2027, 3, 10, tzinfo=UTC)
    subdomain = site.rsplit("/", 1)[1]
    slots = service.slots(subdomain, date(2027, 3, 14), "Night guard", now)
    appt, _ = service.book(subdomain, {"service": "Night guard", "start": slots[2], "name": "Ana Lee",
                                       "email": "ana@example.com"}, now)
    assert slots[2].strftime("%H:%M") == "01:00" and appt.ends_at - appt.starts_at == timedelta(hours=2)


@pytest.mark.parametrize(("country", "typed", "stored"), [
    ("PH", "0917 555 0102", "639175550102"), ("US", "(217) 555-0142", "12175550142"),
    ("GB", "0117 496 0123", "441174960123")])
def test_an_owner_claims_and_signs_in_with_the_number_they_dial(client, admin_headers, db, country, typed, stored):
    business = client.post("/api/v1/businesses", headers=admin_headers,
                           json={**PLACES[country], "country": country}).json()
    website = client.post("/api/v1/websites/generate", headers=admin_headers,
                          json={"business_id": business["id"], "publish": True}).json()
    claim = client.post("/api/v1/claims", json={"subdomain": website["subdomain"], "claimant_name": "Ana Lee",
                                                "method": "sms", "claimant_phone": typed})
    assert claim.status_code == 201, claim.text
    number, text = providers.sms.outbox[-1]
    assert number == stored
    done = client.post("/api/v1/claims/verify", json={
        "claim_id": claim.json()["claim_id"], "otp": re.search(r"\d{6}", text).group(0),
        "password": "OwnerPass!2026"})
    assert done.status_code == 200, done.text
    assert db.query(User).filter_by(phone=stored).count() == 1
    for written in (typed, f"+{stored}"):
        signed_in = client.post("/api/v1/auth/login", json={"email": written, "password": "OwnerPass!2026"})
        assert signed_in.status_code == 200, (written, signed_in.text)


@pytest.mark.parametrize(("country", "color"), [("PH", "Hair color"), ("US", "Hair color"), ("GB", "Hair colour")])
def test_a_salon_starts_with_services_in_its_own_spelling(client, admin_headers, db, country, color):
    business = Business(name="Ana's Salon", city="Bristol", country=country, industry="hair_salon")
    names = [s["name"] for s in BookingService(db, get_settings()).starter(business)["services"]]
    assert color in names and "Haircut" in names
