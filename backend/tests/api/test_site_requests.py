"""Self-serve onboarding: an owner asks for a website and gets a private claim link by email."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import func, select

from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, SiteEvent, Website
from app.services.outbound_engine import OutboundEngine
from app.services.providers import providers
from app.workers.factory_worker import FactoryWorker

REQUESTS = "/api/v1/public/site-requests"
START = "/api/v1/public/start"
OWNER_EMAIL = "nena.cruz@gmail.com"


def request_body(**overrides) -> dict:
    return {"business_name": "Aling Nena's Bakery", "industry": "restaurant", "country": "US",
            "city": "Daly City", "province": "California", "owner_name": "Nena Cruz", "owner_email": OWNER_EMAIL,
            "owner_phone": "(650) 555-0300", "services": ["Pandesal", "Ensaymada", "Custom cakes"], **overrides}


@pytest.fixture
def worker(session_factory, settings):
    return FactoryWorker(session_factory, settings, worker_id="test")


def emailed_start_token() -> str:
    match = re.search(r"/start/([\w-]+)", providers.email.outbox[-1].text)
    assert match, providers.email.outbox[-1].text
    return match.group(1)


def test_a_request_builds_a_private_draft_and_emails_its_link(client, db, worker):
    response = client.post(REQUESTS, json=request_body())
    assert response.status_code == 202, response.text
    assert "Check your email" in response.json()["message"]
    assert providers.email.outbox == []  # the worker builds it: the owner's browser doesn't wait
    worker.drain()

    sent = providers.email.outbox[-1]
    assert sent.to == OWNER_EMAIL and sent.subject == "Your website is ready, Aling Nena's Bakery"
    business = db.scalar(select(Business).where(Business.name == "Aling Nena's Bakery"))
    assert business.source.value == "manual" and business.source_ref == "self_request"
    assert business.email == OWNER_EMAIL  # the address the link went to is the one on record
    website = db.scalar(select(Website).where(Website.business_id == business.id))
    assert website.status is WebsiteStatus.BLUEPRINT_READY  # private draft: nothing is public yet

    opened = client.get(f"{START}/{emailed_start_token()}").json()
    assert opened["status"] == "ready" and opened["business_name"] == "Aling Nena's Bakery"
    assert opened["details"]["services"] == ["Pandesal", "Ensaymada", "Custom cakes"]


def test_the_owner_claims_their_requested_site_and_it_goes_live(client, db, worker):
    client.post(REQUESTS, json=request_body())
    worker.drain()
    token = emailed_start_token()
    started = client.post(f"{START}/{token}/claim", json={"claimant_name": "Nena Cruz", "claimant_email": OWNER_EMAIL})
    assert started.status_code == 201, started.text
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    verified = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    assert verified.status_code == 200 and verified.json()["tokens"], verified.text

    db.expire_all()
    website = db.scalar(select(Website))
    assert website.status is WebsiteStatus.PUBLISHED and website.is_claimed


def test_a_known_business_is_not_duplicated_and_the_answer_does_not_reveal_it(client, db, worker):
    first = client.post(REQUESTS, json=request_body())
    worker.drain()
    again = client.post(REQUESTS, json=request_body(owner_email="someone.else@example.com", owner_phone=None,
                                                    business_name="ALING NENA'S  BAKERY"))
    assert again.status_code == 202 and again.json() == first.json()  # same answer either way
    assert db.scalar(select(func.count()).select_from(Business)) == 1
    sent = providers.email.outbox[-1]
    assert sent.to == "someone.else@example.com" and sent.subject.startswith("About your website request")
    assert "/start/" not in sent.text  # never hand another person the private draft


def test_a_request_from_abroad_is_saved_under_its_own_country(client, db, worker):
    client.post(REQUESTS, json=request_body(
        business_name="Main Street Bakery", country="us", city="Birmingham", province="Alabama",
        owner_phone="(205) 555-0123"))
    worker.drain()
    business = db.scalar(select(Business))
    assert business.country == "US" and business.phone == "12055550123"  # read as an American number

    started = client.post(f"{START}/{emailed_start_token()}/claim",
                          json={"claimant_name": "Nena Cruz", "claimant_email": OWNER_EMAIL})
    assert started.status_code == 201, started.text
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    db.expire_all()
    assert db.scalar(select(Website)).status is WebsiteStatus.PUBLISHED


def test_an_owner_in_the_philippines_can_ask_for_a_website(client, db, worker):
    asked = client.post(REQUESTS, json=request_body(
        country="PH", city="Marikina", province="Metro Manila", owner_phone="0917 555 0300"))
    assert asked.status_code == 202
    worker.drain()
    business = db.scalar(select(Business))
    assert business.country == "PH" and business.phone == "639175550300"  # read as a Philippine number
    assert [m.subject for m in providers.email.outbox] == ["Your website is ready, Aling Nena's Bakery"]


def test_the_same_name_and_town_in_another_country_is_another_business(client, db, worker):
    for country in ("US", "GB"):
        client.post(REQUESTS, json=request_body(business_name="Main Street Bakery", city="Birmingham", province=None,
                                                owner_phone=None, country=country))
    worker.drain()
    assert set(db.scalars(select(Business.country))) == {"US", "GB"}
    assert [m.subject for m in providers.email.outbox] == ["Your website is ready, Main Street Bakery"] * 2


def test_the_country_must_be_given_and_be_one_on_the_list(client, db):
    listed = client.get("/api/v1/public/countries").json()
    assert {"code": "US", "name": "United States"} in listed
    assert [c["name"] for c in listed] == sorted(c["name"] for c in listed)
    assert {"code": "PH", "name": "Philippines"} in listed
    without = request_body()
    del without["country"]
    assert client.post(REQUESTS, json=without).status_code == 422  # never assumed
    assert client.post(REQUESTS, json=request_body(country="ZZ")).status_code == 422
    assert db.scalar(select(func.count()).select_from(Business)) == 0


def test_bad_requests_are_refused_without_creating_anything(client, db):
    assert client.post(REQUESTS, json=request_body(industry="casino")).status_code == 422
    assert client.post(REQUESTS, json=request_body(owner_email="not-an-email")).status_code == 422
    assert client.post(REQUESTS, json=request_body(website="http://spam.example")).status_code >= 400  # honeypot
    assert db.scalar(select(func.count()).select_from(Business)) == 0
    assert providers.email.outbox == []


def test_requests_are_rate_limited_per_email(client):
    for n in range(3):
        ok = client.post(REQUESTS, json=request_body(business_name=f"Shop Number {n}"))
        assert ok.status_code == 202, ok.text
    limited = client.post(REQUESTS, json=request_body(business_name="Shop Number 9"))
    assert limited.status_code == 429


def test_the_new_owners_dashboard_has_a_zero_filled_daily_visits_series(client, db, worker):
    client.post(REQUESTS, json=request_body())
    worker.drain()
    token = emailed_start_token()
    client.post(f"{START}/{token}/claim", json={"claimant_name": "Nena Cruz", "claimant_email": OWNER_EMAIL})
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"}).json()
    headers = {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}
    subdomain = db.scalar(select(Website.subdomain))
    for _ in range(2):
        beacon = client.post(f"/api/v1/public/sites/{subdomain}/events", content='{"event_type": "page_view"}')
        assert beacon.status_code == 204, beacon.text

    stats = client.get("/api/v1/customer/dashboard", headers=headers).json()["stats"]
    daily = stats["page_views_daily"]
    assert len(daily) == 30 and daily == sorted(daily, key=lambda d: d["day"])
    assert daily[-1]["count"] == 2 and sum(d["count"] for d in daily) == stats["page_views_30d"] == 2


def test_a_beacon_from_a_private_draft_is_dropped_quietly(client, db, worker):
    client.post(REQUESTS, json=request_body())
    worker.drain()
    subdomain = db.scalar(select(Website.subdomain))
    for target in (subdomain, "no-such-site"):
        beacon = client.post(f"/api/v1/public/sites/{target}/events", content='{"event_type": "page_view"}')
        assert beacon.status_code == 204, beacon.text
    assert db.scalar(select(func.count(SiteEvent.id))) == 0


def test_sending_the_form_twice_emails_one_link(client, db, worker):
    client.post(REQUESTS, json=request_body())
    assert client.post(REQUESTS, json=request_body()).status_code == 202
    assert providers.email.outbox == []  # no confusing "we already know this business" while it is being built
    worker.drain()
    assert [m.subject for m in providers.email.outbox] == ["Your website is ready, Aling Nena's Bakery"]


def test_a_held_request_gets_its_link_once_staff_fix_the_draft(client, db, worker, admin_headers, monkeypatch):
    from app.services import site_pipeline

    client.post(REQUESTS, json=request_body())
    monkeypatch.setattr(site_pipeline, "is_publishable", lambda website: False)
    worker.drain()
    assert providers.email.outbox[-1].subject.startswith("We're working on your website")
    monkeypatch.undo()

    website = db.scalar(select(Website))
    for _ in range(2):  # the promised follow-up, and only once
        fixed = client.post(f"/api/v1/websites/{website.id}/regenerate", json={}, headers=admin_headers)
        assert fixed.status_code == 200, fixed.text
    assert [m.subject.split(",")[0] for m in providers.email.outbox] == ["We're working on your website",
                                                                        "Your website is ready"]
    assert emailed_start_token()


def test_a_requested_site_is_never_cold_emailed(client, db, worker, settings, monkeypatch):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    client.post(REQUESTS, json=request_body())
    worker.drain()
    assert OutboundEngine(db, settings).tick()["enrolled"] == 0
    assert len(providers.email.outbox) == 1  # just the link they asked for
