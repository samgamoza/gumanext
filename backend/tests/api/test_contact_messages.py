"""Messages from a website's contact form: every plan reads them, is told about them, and sees what is waiting."""

import re

import pytest

from app.models import Contact, Customer, User
from app.services.message_service import EMAILS_PER_HOUR
from app.services.providers import providers

API = "/api/v1"
PLANS = ("free", "professional", "business")


@pytest.fixture
def owner(client, published_site) -> dict[str, str]:
    client.post(f"{API}/claims", json={"subdomain": published_site["website"]["subdomain"], "claimant_name": "Jose",
                                       "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post(f"{API}/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    providers.email.outbox.clear()
    return {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}


@pytest.fixture
def write(client, published_site):
    def send(name="Maria Santos", email="maria@example.ph", phone="", message="Do you fix water heaters?"):
        response = client.post(f"{API}/public/sites/{published_site['website']['subdomain']}/contact",
                               headers={"Accept": "application/json"},
                               data={"name": name, "email": email, "phone": phone, "message": message})
        assert response.status_code == 200, response.text
        assert response.json() == {"ok": True}
    return send


def _plan(client, owner, plan):
    assert client.post(f"{API}/customer/subscription", headers=owner, json={"plan": plan}).status_code == 200
    providers.email.outbox.clear()


def _waiting(client, headers):
    return [f for f in client.get(f"{API}/customer/follow-ups", headers=headers).json() if f["kind"] == "message"]


@pytest.mark.parametrize("plan", PLANS)
def test_every_plan_is_told_reads_the_message_and_sees_it_waiting(client, owner, write, plan):
    _plan(client, owner, plan)
    write(phone="0917 555 0001")

    [mail] = providers.email.outbox
    assert mail.to == "santos.plumbing@gmail.com" and mail.headers == {"Reply-To": "maria@example.ph"}
    assert mail.subject == "New message from Maria Santos (Santos Plumbing Services)"
    for part in ("Do you fix water heaters?", "0917 555 0001", "maria@example.ph", "http://portal.test/portal/leads"):
        assert part in mail.text

    [message] = client.get(f"{API}/customer/leads", headers=owner).json()
    assert (message["name"], message["email"], message["phone"], message["message"], message["waiting"]) == (
        "Maria Santos", "maria@example.ph", "0917 555 0001", "Do you fix water heaters?", True)
    assert message["created_at"]

    [item] = client.get(f"{API}/customer/follow-ups", headers=owner).json()  # at once, and only once
    assert item["kind"] == "message" and item["detail"] == "Do you fix water heaters?"
    assert item["contact"]["phone"] == "639175550001"
    assert bool(item["draft"]) is (plan == "business")  # sending from the portal is part of the customer list

    for _ in range(2):  # pressing twice is harmless
        assert client.post(f"{API}/customer/leads/{message['id']}/done", headers=owner).status_code == 204
    assert client.get(f"{API}/customer/follow-ups", headers=owner).json() == []
    [message] = client.get(f"{API}/customer/leads", headers=owner).json()
    assert message["waiting"] is False  # dealt with, and still readable


@pytest.mark.parametrize("plan", ("free", "professional"))
def test_the_customer_list_stays_on_business(client, owner, write, plan):
    _plan(client, owner, plan)
    write()
    for path in ("crm/contacts", "crm/pipeline", "crm/export.csv", "automations"):
        response = client.get(f"{API}/customer/{path}", headers=owner)
        assert response.status_code == 403 and response.json()["error"] == "plan_upgrade_required", path


def test_marking_one_done_leaves_a_newer_message_from_the_same_person_waiting(client, owner, write):
    write(message="First")
    write(message="Second")
    newest, oldest = client.get(f"{API}/customer/leads", headers=owner).json()
    client.post(f"{API}/customer/leads/{oldest['id']}/done", headers=owner)
    assert [f["detail"] for f in _waiting(client, owner)] == ["Second"]
    client.post(f"{API}/customer/leads/{newest['id']}/done", headers=owner)
    write(message="Third")
    assert [f["detail"] for f in _waiting(client, owner)] == ["Third"]


def test_the_number_to_call_is_the_one_in_the_message(client, owner, write):
    write(phone="0917 555 0001", message="First")
    write(phone="0917 555 0009", message="My new number")
    assert [f["contact"]["phone"] for f in _waiting(client, owner)] == ["639175550009", "639175550001"]


def test_answering_from_the_customer_list_counts_as_done(client, owner, write, db):
    _plan(client, owner, "business")
    write()
    contact = db.query(Contact).one()
    draft = _waiting(client, owner)[0]["draft"]
    assert client.post(f"{API}/customer/crm/contacts/{contact.id}/email", headers=owner, json=draft).status_code == 200
    assert _waiting(client, owner) == []


@pytest.mark.parametrize("plan", PLANS)
def test_a_failed_email_never_breaks_the_form(client, owner, write, monkeypatch, plan):
    _plan(client, owner, plan)

    def down(_message):
        raise OSError("mail server unreachable")

    monkeypatch.setattr(providers.email, "send", down)
    write()
    assert len(client.get(f"{API}/customer/leads", headers=owner).json()) == 1


def test_without_an_email_address_the_message_still_waits_in_the_portal(client, owner, write, db):
    """An owner who claimed with a mobile number: no email, and no text either (that would cost money)."""
    db.query(User).filter_by(email="santos.plumbing@gmail.com").one().email = None
    db.query(Customer).one().business.email = None
    db.commit()
    texts = len(providers.sms.outbox)
    write()
    assert providers.email.outbox == [] and len(providers.sms.outbox) == texts
    assert len(_waiting(client, owner)) == 1


def test_a_message_with_only_a_number_says_to_call(client, owner, write):
    write(name="Ben\r\nBcc: x@example.ph", email="", phone="0917 555 0002")
    [mail] = providers.email.outbox
    assert mail.headers == {} and "call or text them" in mail.text and "\n" not in mail.subject


def test_a_flood_of_messages_is_not_a_flood_of_emails(client, owner, write, monkeypatch):
    monkeypatch.setattr("app.api.v1.endpoints.public.get_rate_limiter", lambda: type(
        "Open", (), {"check": lambda *_a, **_k: None})())  # as if from many addresses
    for n in range(EMAILS_PER_HOUR + 2):
        write(message=f"Message {n}")
    assert len(providers.email.outbox) == EMAILS_PER_HOUR
    assert len(client.get(f"{API}/customer/leads", headers=owner).json()) == EMAILS_PER_HOUR + 2


def test_nobody_is_told_about_a_website_without_an_owner(published_site, write):
    before = len(providers.email.outbox)
    write()
    assert len(providers.email.outbox) == before
