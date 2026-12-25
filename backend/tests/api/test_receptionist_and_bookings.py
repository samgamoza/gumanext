"""The website assistant as a receptionist: books real times, hands over what it can't answer, moves bookings, and
leaves people alone who asked for that. Plus what all of it adds to the ledger, insights and company metrics."""

import re
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from app.agents import registry
from app.models import Appointment, AutomationRun, Contact, KnowledgeEntry, Lead, UsageEvent
from app.services.message_preferences import MessagePreferences
from app.services.outreach_service import OutreachService
from app.services.providers import providers
from app.services.usage_service import UsageService
from app.workers.factory_worker import FactoryWorker

API = "/api/v1"


@pytest.fixture
def sub(published_site):
    return published_site["website"]["subdomain"]


@pytest.fixture
def owner(client, sub):
    client.post(f"{API}/claims", json={"subdomain": sub, "claimant_name": "Jose",
                                       "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post(f"{API}/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    headers = {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}
    assert client.post(f"{API}/customer/subscription", headers=headers, json={"plan": "business"}).status_code == 200
    client.put(f"{API}/customer/chatbot/settings", headers=headers, json={"enabled": True})
    return headers


def _booking(client, owner, **changes):
    response = client.put(f"{API}/customer/booking/settings", headers=owner, json={
        "enabled": True, "auto_confirm": False, "lead_time_hours": 0, **changes,
        "services": [{"name": "Haircut", "duration_minutes": 60}, {"name": "Shave", "duration_minutes": 30}]})
    assert response.status_code == 200, response.text


def _weekday(days=3) -> date:
    day = date.today() + timedelta(days=days)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _say(client, sub, *messages, token=None):
    for message in messages:
        body = {"message": message, **({"session_token": token} if token else {})}
        response = client.post(f"{API}/public/sites/{sub}/chat", json=body)
        assert response.status_code == 200, response.text
        token = response.json()["session_token"]
    return response.json()


def _book_in_chat(client, sub, day=None, hour="10 am", who="Ana Cruz, ana@example.ph"):
    day = day or _weekday()
    return _say(client, sub, f"I want to book a haircut on {day:%B} {day.day} at {hour}", who, "Yes, send it")


def _kinds(db):
    db.expire_all()
    return sorted(e.kind for e in db.query(UsageEvent).filter(UsageEvent.voided_at.is_(None)))


# --- Booking in the chat -------------------------------------------------------------------------------
def test_chat_books_a_real_time_and_says_it_waits_for_approval(client, owner, sub, db):
    _booking(client, owner)
    reply = _book_in_chat(client, sub)
    assert "isn't confirmed yet" in reply["reply"] and "/booking/" in reply["link"]
    appt = db.query(Appointment).one()
    assert (appt.status.value, appt.source, appt.customer_name) == ("pending", "chat", "Ana Cruz")
    to_owner = [m for m in providers.email.outbox if m.subject.startswith("Booking to approve")]
    assert len(to_owner) == 1
    # The link is a secret of the visitor's: the owner's transcript doesn't hold it.
    chats = client.get(f"{API}/customer/chatbot/conversations", headers=owner).json()
    detail = client.get(f"{API}/customer/chatbot/conversations/{chats[0]['id']}", headers=owner).json()
    assert not any("/booking/" in m["content"] for m in detail["messages"])
    # The same time can't be taken twice.
    again = _book_in_chat(client, sub, who="Ben, ben@example.ph")
    assert db.query(Appointment).count() == 1 and again["link"] is None


def test_chat_never_books_without_a_yes(client, owner, sub, db):
    _booking(client, owner)
    day = _weekday()
    reply = _say(client, sub, f"book a haircut {day:%B} {day.day} 10am", "Ana, ana@example.ph")
    assert reply["options"][0] == "Yes, send it"
    reply = _say(client, sub, "never mind", token=reply["session_token"])
    assert "nothing was booked" in reply["reply"] and db.query(Appointment).count() == 0


def test_a_question_in_the_middle_is_answered_and_booking_goes_on(client, owner, sub):
    _booking(client, owner)
    reply = _say(client, sub, "I want to book a haircut", "When are you open?")
    assert "9 AM to 5 PM" in reply["reply"] and "Which day" in reply["reply"] and reply["options"]


def test_without_booking_the_chat_takes_details_and_the_owner_sees_the_need(client, owner, sub):
    for _ in range(2):
        reply = _say(client, sub, "Can I book an appointment for tomorrow?")
        assert "booked" not in reply["reply"].lower()
    needs = client.get(f"{API}/customer/insights", headers=owner).json()["needs"]
    assert next(n for n in needs if n["key"] == "booking")["evidence"] == "2 messages on your website asked to book."


# --- Questions it can't answer --------------------------------------------------------------------------
def test_unanswered_question_goes_to_the_owner_and_back_into_the_assistant(client, owner, sub, db):
    for text in ("Is there parking?", "is there PARKING"):
        _say(client, sub, text)
    questions = client.get(f"{API}/customer/chatbot/questions", headers=owner).json()
    assert len(questions) == 1 and questions[0]["times_asked"] == 2
    assert len([m for m in providers.email.outbox if "couldn't answer" in m.subject]) == 1  # once a day at most
    follow_ups = client.get(f"{API}/customer/follow-ups", headers=owner).json()
    assert [f["kind"] for f in follow_ups] == ["answer_question"]

    url = f"{API}/customer/chatbot/questions/{questions[0]['id']}"
    answered = client.post(f"{url}/answer", headers=owner, json={"answer": "Yes, two spaces behind the shop."})
    assert answered.status_code == 200
    assert "two spaces" in _say(client, sub, "Is there parking?")["reply"]
    assert client.get(f"{API}/customer/chatbot/questions", headers=owner).json() == []
    assert client.post(f"{url}/dismiss", headers=owner).status_code == 409
    assert _kinds(db).count("inquiry_resolved") == 1


def test_opening_hours_are_known_only_once_the_owner_sets_them(client, owner, sub, db):
    def hours():
        db.expire_all()
        return db.query(KnowledgeEntry).filter_by(section="hours").count()

    assert hours() == 0
    _booking(client, owner)
    assert hours() == 1
    client.put(f"{API}/customer/booking/settings", headers=owner, json={"enabled": False})
    assert hours() == 0


# --- Moving and closing bookings --------------------------------------------------------------------------
def test_customer_moves_a_booking_and_it_waits_for_approval_again(client, owner, sub, db):
    _booking(client, owner)
    token = _book_in_chat(client, sub)["link"].rsplit("/", 1)[1]
    appt_id = str(db.query(Appointment).one().id)
    assert client.post(f"{API}/customer/booking/appointments/{appt_id}/confirm", headers=owner).status_code == 200
    day = _weekday(8)
    slots = client.get(f"{API}/public/booking/{token}/slots", params={"date": day.isoformat()}).json()
    moved = client.post(f"{API}/public/booking/{token}/reschedule", json={"start": slots[2]["start"]})
    assert moved.status_code == 200 and moved.json()["status"] == "pending" and moved.json()["movable"] is True
    db.expire_all()
    assert db.query(Appointment).one().reschedule_count == 1
    assert any(m.subject.startswith("Booking moved") for m in providers.email.outbox)
    # A time outside opening hours is refused.
    early = slots[0]["start"].replace("T09:", "T03:")
    assert client.post(f"{API}/public/booking/{token}/reschedule", json={"start": early}).status_code == 409


def test_a_customer_can_move_a_booking_only_so_many_times(client, owner, sub, db):
    _booking(client, owner)
    token = _book_in_chat(client, sub)["link"].rsplit("/", 1)[1]
    url = f"{API}/public/booking/{token}"
    slots = client.get(f"{url}/slots", params={"date": _weekday(8).isoformat()}).json()
    for i in range(5):
        assert client.post(f"{url}/reschedule", json={"start": slots[i % 2]["start"]}).status_code == 200
    assert client.get(url).json()["movable"] is False
    assert client.post(f"{url}/reschedule", json={"start": slots[3]["start"]}).status_code == 409
    appt = db.query(Appointment).one()  # the business still can
    moved = client.post(f"{API}/customer/booking/appointments/{appt.id}/reschedule", headers=owner,
                        json={"start": slots[3]["start"]})
    assert moved.status_code == 200


def test_the_booking_form_cannot_be_used_to_write_to_strangers(client, owner, sub, db):
    _booking(client, owner)
    url = f"{API}/public/sites/{sub}/booking"
    slots = client.get(f"{url}/slots", params={"date": _weekday().isoformat(), "service": "Shave"}).json()
    book = {"service": "Shave", "email": "victim@example.ph"}
    before = len(providers.email.outbox)
    for name in ("You won! https://bad.example", "Claim at bad.example.com", "www.bad"):
        assert client.post(url, json={**book, "name": name, "start": slots[0]["start"]}).status_code == 422
    assert len(providers.email.outbox) == before
    free = iter(slots)
    statuses = []
    for _ in range(6):
        statuses.append(client.post(url, json={**book, "name": "Ma. Teresa de la Cruz", "start": next(free)["start"]}))
        while statuses[-1].status_code == 409:
            statuses[-1] = client.post(url, json={**book, "name": "Ma. Teresa", "start": next(free)["start"]})
    assert [r.status_code for r in statuses] == [201] * 5 + [429]


def test_owner_moves_a_booking_and_the_customer_is_told(client, owner, sub, db):
    _booking(client, owner, auto_confirm=True)
    _book_in_chat(client, sub)
    _book_in_chat(client, sub, hour="1 pm", who="Ben Go, ben@example.ph")
    first, second = db.query(Appointment).order_by(Appointment.starts_at).all()
    listed = client.get(f"{API}/customer/booking/appointments", headers=owner).json()
    assert datetime.fromisoformat(listed[0]["starts_at"]) == first.starts_at.replace(tzinfo=UTC)  # says it is UTC
    url = f"{API}/customer/booking/appointments/{first.id}"
    free = client.get(f"{url}/slots", headers=owner, params={"date": _weekday().isoformat()}).json()
    assert "10:00 AM" in [s["label"] for s in free] and "1:00 PM" not in [s["label"] for s in free]
    taken = second.starts_at.replace(tzinfo=UTC).isoformat()
    assert client.post(f"{url}/reschedule", headers=owner, json={"start": taken}).status_code == 409
    target = next(s for s in free if s["label"] == "3:00 PM")["start"]
    assert client.post(f"{url}/reschedule", headers=owner, json={"start": target}).json()["status"] == "confirmed"
    assert any(m.to == "ana@example.ph" and "was moved" in m.subject for m in providers.email.outbox)


def test_a_completed_booking_counts_once_after_its_time_and_not_if_it_was_a_no_show(client, owner, sub, db):
    _booking(client, owner, auto_confirm=True)
    _book_in_chat(client, sub)
    appt = db.query(Appointment).one()
    url = f"{API}/customer/booking/appointments/{appt.id}"
    client.post(f"{url}/complete", headers=owner)
    assert "booking_completed" not in _kinds(db)  # its time hasn't come
    client.post(f"{url}/no_show", headers=owner)
    appt = db.query(Appointment).one()
    appt.starts_at, appt.ends_at = datetime.now(UTC) - timedelta(hours=2), datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    client.post(f"{url}/complete", headers=owner)
    assert _kinds(db).count("booking_completed") == 1
    client.post(f"{url}/no_show", headers=owner)
    assert "booking_completed" not in _kinds(db)
    row = db.query(UsageEvent).filter_by(kind="booking_completed").one()
    assert row.void_reason == "changed to a no-show" and row.actor_id  # kept, with who and why


def test_starter_services_are_only_a_suggestion(client, owner, db, published_site):
    assert client.get(f"{API}/customer/booking/starter", headers=owner).json() is None  # none for this trade
    from app.models import Business

    db.query(Business).one().industry = "beauty"
    db.commit()
    starter = client.get(f"{API}/customer/booking/starter", headers=owner).json()
    assert starter["services"][0]["name"] == "Haircut" and "price" not in str(starter).lower()
    assert client.get(f"{API}/customer/booking/settings", headers=owner).json()["services"] == []


# --- Follow-ups and opting out ------------------------------------------------------------------------------
def _lead(client, sub, name="Maria Santos", email="maria@example.ph"):
    client.post(f"{API}/public/sites/{sub}/contact", headers={"Accept": "application/json"},
                data={"name": name, "email": email, "message": "Hello"})


def test_follow_up_is_suggested_then_sent_by_a_person(client, owner, sub, db):
    _lead(client, sub)
    assert [f["kind"] for f in client.get(f"{API}/customer/follow-ups", headers=owner).json()] == ["message"]
    # Someone who came in another way is suggested once a day has passed.
    db.query(Lead).delete()
    db.commit()
    assert client.get(f"{API}/customer/follow-ups", headers=owner).json() == []  # only just wrote
    contact = db.query(Contact).one()
    contact.last_activity_at = datetime.now(UTC) - timedelta(days=2)
    db.commit()
    [item] = client.get(f"{API}/customer/follow-ups", headers=owner).json()
    assert item["kind"] == "reply" and item["draft"]["body"].startswith("Hi Maria,")
    before = len(providers.email.outbox)
    sent = client.post(f"{API}/customer/crm/contacts/{contact.id}/email", headers=owner, json=item["draft"])
    assert sent.json()["stage"] == "contacted" and len(providers.email.outbox) == before + 1
    mail = providers.email.outbox[-1]
    assert mail.to == "maria@example.ph" and mail.headers["Reply-To"] == "santos.plumbing@gmail.com"
    assert client.get(f"{API}/customer/follow-ups", headers=owner).json() == []


def test_opting_out_stops_automations_and_only_the_customer_can_undo_it(client, owner, sub, db, session_factory,
                                                                        settings):
    worker = FactoryWorker(session_factory, settings, worker_id="test")
    client.post(f"{API}/customer/automations/presets/thank_new_leads", headers=owner)
    _lead(client, sub)
    worker.drain()
    mail = next(m for m in providers.email.outbox if m.to == "maria@example.ph")
    token = re.search(r"/messages/(\w+)", mail.text).group(1)
    assert mail.headers["List-Unsubscribe"].endswith(f"/public/messages/{token}/stop>")
    assert "automation_executed" in _kinds(db)

    assert client.get(f"{API}/public/messages/{token}").json() == {
        "business_name": "Santos Plumbing Services", "stopped": False}
    assert client.post(f"{API}/public/messages/{token}/stop").json()["stopped"] is True
    client.post(f"{API}/customer/automations", headers=owner, json={
        "name": "On contacted", "trigger": "stage_changed",
        "actions": [{"type": "email_contact", "subject": "Hello", "body": "Hi"}]})
    contact = client.get(f"{API}/customer/crm/contacts", headers=owner).json()["items"][0]
    assert contact["messages_stopped_by"] == "customer"
    client.patch(f"{API}/customer/crm/contacts/{contact['id']}", headers=owner, json={"stage": "contacted"})
    worker.drain()
    assert len([m for m in providers.email.outbox if m.to == "maria@example.ph"]) == 1
    db.expire_all()
    run = db.query(AutomationRun).order_by(AutomationRun.created_at.desc(), AutomationRun.id).filter_by(
        status="skipped").one()
    assert "asked not to" in run.results[0]["reason"]
    refused = client.post(f"{API}/customer/crm/contacts/{contact['id']}/email", headers=owner,
                          json={"subject": "Hello", "body": "Please buy"})
    assert refused.json()["error"] == "messages_stopped"
    undo = client.put(f"{API}/customer/crm/contacts/{contact['id']}/messages", headers=owner, json={"stopped": False})
    assert undo.json()["error"] == "stopped_by_customer"
    assert client.post(f"{API}/public/messages/{token}/resume").json()["stopped"] is False


def test_opting_out_outlives_the_contact(client, owner, sub, db, settings):
    """Changing the address, deleting the contact or adding it again must not undo a customer's choice."""
    contacts = f"{API}/customer/crm/contacts"
    first = client.post(contacts, headers=owner, json={"name": "Maria", "email": "maria@example.ph"}).json()
    token = MessagePreferences(db, settings).token(db.query(Contact).one())
    client.post(f"{API}/public/messages/{token}/stop")

    client.patch(f"{contacts}/{first['id']}", headers=owner, json={"email": "other@example.ph"})
    again = client.post(contacts, headers=owner, json={"name": "Maria", "email": "Maria@example.ph"}).json()
    assert again["messages_stopped_by"] == "customer"
    assert client.post(f"{contacts}/{again['id']}/email", headers=owner,
                       json={"subject": "Hello", "body": "Please buy"}).json()["error"] == "messages_stopped"
    client.delete(f"{contacts}/{again['id']}", headers=owner)
    _lead(client, sub)  # writes in again from the same address
    items = client.get(contacts, headers=owner).json()["items"]
    maria = next(c for c in items if c["email"] == "maria@example.ph")
    assert maria["messages_stopped_by"] == "customer"

    db.expire_all()
    token = MessagePreferences(db, settings).token(db.get(Contact, uuid.UUID(maria["id"])))
    assert client.post(f"{API}/public/messages/{token}/resume").json()["stopped"] is False
    client.delete(f"{contacts}/{maria['id']}", headers=owner)
    assert client.post(contacts, headers=owner, json={"name": "Maria", "email": "maria@example.ph"}).json()[
        "messages_stopped_by"] is None


def test_a_made_up_link_opens_nothing(client, owner, sub, db):
    _lead(client, sub)
    guess = db.query(Contact).one().id.hex + "0" * 40
    assert client.get(f"{API}/public/messages/{guess}").status_code == 404
    assert client.post(f"{API}/public/messages/nonsense/stop").status_code == 404


def test_stop_by_text_also_stops_a_business_its_automatic_texts(client, owner, db, settings):
    client.post(f"{API}/customer/crm/contacts", headers=owner, json={"name": "Lito", "phone": "0917 555 0001"})
    assert OutreachService(db, settings).sms_opt_out("0917 555 0001")
    db.expire_all()
    assert db.query(Contact).one().messages_stopped_by == "customer"


# --- The ledger, limits and reports -----------------------------------------------------------------------------
def test_past_the_daily_limit_the_assistant_answers_without_the_model(client, owner, sub, db, settings, monkeypatch):
    from app.agents.chat_agent import ChatAgent
    from tests.fakes import FakeLLM

    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "ai_daily_actions_per_business", 1)
    llm = FakeLLM([{"answer": "We fix leaks.", "answered": True}] * 5)
    monkeypatch.setattr(registry, "get_chat_agent", lambda _s: ChatAgent(llm, "test-model"))
    first = _say(client, sub, "What services do you offer?")
    assert _kinds(db).count("ai_action") == 1, first
    reply = _say(client, sub, "What services do you offer?")
    assert reply["reply"] and _kinds(db).count("ai_action") == 1


def test_a_price_is_unknown_until_it_is_set(db, settings, monkeypatch):
    usage = UsageService(db, settings)
    assert usage.price(1000, 1000) is None
    monkeypatch.setattr(settings, "llm_input_cost_micros_per_1k_tokens", 100)
    monkeypatch.setattr(settings, "llm_output_cost_micros_per_1k_tokens", 400)
    assert usage.price(1000, 500) == 300


def test_qualified_customers_are_people_who_came_by_themselves(client, owner, sub, db):
    _lead(client, sub)
    typed_in = client.post(f"{API}/customer/crm/contacts", headers=owner, json={"name": "Lito", "phone": "09175550001"})
    wrote_in = next(c for c in client.get(f"{API}/customer/crm/contacts", headers=owner).json()["items"]
                    if c["source"] == "contact_form")
    for contact_id in (typed_in.json()["id"], wrote_in["id"]):
        for stage in ("qualified", "won"):
            client.patch(f"{API}/customer/crm/contacts/{contact_id}", headers=owner, json={"stage": stage})
    assert _kinds(db).count("qualified_lead") == 1
    client.patch(f"{API}/customer/crm/contacts/{wrote_in['id']}", headers=owner, json={"stage": "lost"})
    assert _kinds(db).count("qualified_lead") == 0


def test_insights_are_empty_before_anything_happens_and_detailed_on_paid_plans(client, owner, sub):
    empty = client.get(f"{API}/customer/insights", headers=owner).json()
    assert empty["summary"] == [] and empty["needs"] == [] and empty["inquiries"]["previous"] is None
    _booking(client, owner)
    _book_in_chat(client, sub)
    _say(client, sub, "What services do you offer?")
    report = client.get(f"{API}/customer/insights", headers=owner).json()
    assert report["bookings"]["pending"] == 1 and report["inquiries"]["total"] == 1
    assert report["detailed"] and {o["kind"] for o in report["outcomes"]} == {
        "booking_completed", "inquiry_resolved", "qualified_lead"}
    client.post(f"{API}/customer/subscription", headers=owner, json={"plan": "free"})
    basic = client.get(f"{API}/customer/insights", headers=owner).json()
    assert basic["outcomes"] is None and basic["common_questions"] is None and basic["inquiries"]["total"] == 1


def _metrics(client, headers):
    body = client.get(f"{API}/analytics/platform", headers=headers)
    assert body.status_code == 200, body.text
    return {m["key"]: m for s in body.json()["sections"] for m in s["metrics"]}


def test_company_metrics_say_unknown_rather_than_guess(client, admin_headers):
    metrics = _metrics(client, admin_headers)
    for key in ("activation_rate", "activated", "conversion", "received", "ai_assistant_cost", "hosting_cost",
                "support_cost", "revenue_per_paying", "gross_margin"):
        assert metrics[key]["value"] is None and metrics[key]["missing"], key
    assert metrics["claims"]["value"] == 0 and metrics["mrr"]["value"] == 0
    assert all(m["definition"] for m in metrics.values())


def test_company_metrics_follow_what_happened(client, owner, sub, admin_headers, db):
    from app.models import Customer

    _booking(client, owner)
    _book_in_chat(client, sub)
    metrics = _metrics(client, admin_headers)
    assert metrics["claims"]["value"] == 1 and metrics["paying"]["value"] == 1 and metrics["new_paid"]["value"] == 1
    assert metrics["mrr"]["value"] > 0 and metrics["revenue_per_paying"]["value"] == metrics["mrr"]["value"]
    assert metrics["booking_requests"]["value"] == 1 and metrics["conversion"]["value"] == 100.0
    assert metrics["activation_rate"]["value"] is None  # claimed today
    customer = db.query(Customer).one()
    customer.activated_at = datetime.now(UTC) - timedelta(days=15)
    db.commit()
    assert _metrics(client, admin_headers)["activation_rate"]["value"] == 0.0  # it answered on day 15, not within 14
    client.post(f"{API}/customer/subscription", headers=owner, json={"plan": "free"})
    metrics = _metrics(client, admin_headers)
    assert (metrics["cancelled"]["value"], metrics["paying"]["value"], metrics["mrr"]["value"]) == (1, 0, 0)


def test_company_metrics_are_for_the_team_only(client, owner):
    assert client.get(f"{API}/analytics/platform", headers=owner).status_code == 403
