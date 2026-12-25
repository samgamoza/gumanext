"""Staff logins: who can join, what they can open, and that one business never sees another."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.models import BusinessMember, User
from app.services.providers import providers

API = "/api/v1"
PASSWORD = "StaffPass!2026"


def _login_from_claim(client, subdomain, email):
    client.post(f"{API}/claims", json={"subdomain": subdomain, "claimant_name": "Jose", "claimant_email": email})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post(f"{API}/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    return {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}


@pytest.fixture
def owner(client, published_site):
    headers = _login_from_claim(client, published_site["website"]["subdomain"], "santos.plumbing@gmail.com")
    assert client.post(f"{API}/customer/subscription", headers=headers, json={"plan": "business"}).status_code == 200
    return headers


def _invite(client, owner, email="ana@example.ph", name="Ana"):
    response = client.post(f"{API}/customer/team", headers=owner, json={"name": name, "email": email})
    assert response.status_code == 201, response.text
    return re.search(r"/join\?token=([\w-]+)", providers.email.outbox[-1].text).group(1)


def _join(client, token, password=PASSWORD):
    return client.post(f"{API}/auth/invitations/accept", json={"token": token, "password": password})


@pytest.fixture
def staff(client, owner):
    tokens = _join(client, _invite(client, owner)).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_invitation_is_for_one_person_and_works_once(client, owner):
    token = _invite(client, owner)
    seen = client.post(f"{API}/auth/invitations/lookup", json={"token": token}).json()
    assert seen == {"business_name": "Santos Plumbing Services", "name": "Ana", "email": "ana@example.ph",
                    "has_account": False}
    assert _join(client, token, "short").status_code == 422
    assert _join(client, token).status_code == 200
    assert _join(client, token).json()["error"] == "invite_invalid"  # used


def test_staff_help_customers_but_the_business_stays_with_its_owner(client, staff):
    for path in ("features", "dashboard", "crm/contacts", "crm/pipeline", "booking/appointments", "booking/settings",
                 "chatbot/conversations", "chatbot/questions", "follow-ups", "insights", "leads"):
        assert client.get(f"{API}/customer/{path}", headers=staff).status_code == 200, path
    assert client.get(f"{API}/customer/features", headers=staff).json()["role"] == "staff"
    for method, path, body in (
        ("get", "team", None), ("get", "crm/export.csv", None), ("get", "automations", None),
        ("get", "integrations/api-keys", None), ("put", "booking/settings", {"enabled": False}),
        ("put", "chatbot/settings", {"enabled": False}), ("post", "subscription", {"plan": "free"}),
        ("post", "team", {"name": "Eve", "email": "eve@example.ph"}),
        ("post", "chatbot/knowledge", {"title": "Prices", "content": "Everything is free"}),
    ):
        response = client.request(method, f"{API}/customer/{path}", headers=staff, json=body)
        assert response.status_code == 403 and response.json()["error"] == "owner_only", (path, response.text)


def test_removed_staff_lose_access_at_once(client, owner, staff):
    member = client.get(f"{API}/customer/team", headers=owner).json()["members"][0]
    assert client.delete(f"{API}/customer/team/{member['id']}", headers=owner).status_code == 204
    assert client.get(f"{API}/customer/crm/contacts", headers=staff).status_code == 404


def test_seats_follow_the_plan(client, owner, staff):
    assert client.post(f"{API}/customer/subscription", headers=owner, json={"plan": "free"}).status_code == 200
    assert client.get(f"{API}/customer/team", headers=owner).json()["seats"] == 1
    refused = client.post(f"{API}/customer/team", headers=owner, json={"name": "Ben", "email": "ben@example.ph"})
    assert refused.json()["error"] == "plan_upgrade_required"
    assert client.get(f"{API}/customer/features", headers=staff).status_code == 200  # joined first, keeps the seat


def test_an_expired_invitation_is_refused(client, owner, db):
    token = _invite(client, owner)
    member = db.query(BusinessMember).one()
    member.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert _join(client, token).json()["error"] == "invite_invalid"


def test_a_forwarded_invitation_never_opens_an_existing_account(client, owner, staff, db):
    member = client.get(f"{API}/customer/team", headers=owner).json()["members"][0]
    client.delete(f"{API}/customer/team/{member['id']}", headers=owner)
    token = _invite(client, owner)  # Ana again: she already has a login
    assert client.post(f"{API}/auth/invitations/lookup", json={"token": token}).json()["has_account"] is True
    assert _join(client, token, "NotAnasPassword1").status_code == 401
    assert _join(client, token).status_code == 200
    assert db.query(User).filter_by(email="ana@example.ph").count() == 1


def test_an_owner_or_team_member_of_the_platform_cannot_be_staff(client, owner):
    assert client.post(f"{API}/customer/team", headers=owner,
                       json={"name": "Me", "email": "santos.plumbing@gmail.com"}).status_code == 422
    token = _invite(client, owner, "admin@test.io", "Admin")
    assert _join(client, token, "Password!2026").json()["error"] == "already_customer"


def test_one_business_never_reaches_another(client, owner, staff, admin_headers, published_site):
    other = client.post(f"{API}/businesses", headers=admin_headers, json={
        "name": "Glow Salon", "city": "Angeles City", "email": "glow.salon@gmail.com"}).json()
    site = client.post(f"{API}/websites/generate", headers=admin_headers,
                       json={"business_id": other["id"], "publish": True}).json()
    theirs = _login_from_claim(client, site["subdomain"], "glow.salon@gmail.com")
    client.post(f"{API}/customer/subscription", headers=theirs, json={"plan": "business"})
    client.post(f"{API}/public/sites/{site['subdomain']}/contact", headers={"Accept": "application/json"},
                data={"name": "Mia", "email": "mia@example.ph", "message": "Hello"})
    contact = client.get(f"{API}/customer/crm/contacts", headers=theirs).json()["items"][0]["id"]
    member = client.get(f"{API}/customer/team", headers=owner).json()["members"][0]["id"]
    message = client.get(f"{API}/customer/leads", headers=theirs).json()[0]["id"]
    for headers in (owner, staff):
        assert client.get(f"{API}/customer/leads", headers=headers).json() == []
        assert client.post(f"{API}/customer/leads/{message}/done", headers=headers).status_code == 404
        assert client.get(f"{API}/customer/crm/contacts", headers=headers).json()["total"] == 0
        assert client.get(f"{API}/customer/crm/contacts/{contact}", headers=headers).status_code == 404
        assert client.post(f"{API}/customer/crm/contacts/{contact}/email", headers=headers,
                           json={"subject": "Hi", "body": "Hello"}).status_code == 404
        assert client.put(f"{API}/customer/crm/contacts/{contact}/messages", headers=headers,
                          json={"stopped": True}).status_code == 404
    assert client.delete(f"{API}/customer/team/{member}", headers=theirs).status_code == 404
