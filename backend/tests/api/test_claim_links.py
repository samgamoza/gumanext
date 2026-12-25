"""Onboarding funnel A7: private claim links, the draft preview, the details form, and publish at claim."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, Claim, ClaimLink, OutreachEvent, ProspectActivity, Website
from app.services.draft_prep import DraftPrep
from app.services.outbound_engine import OutboundEngine
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.workers.factory_worker import FactoryWorker

START = "/api/v1/public/start"
OWNER_EMAIL = "reyes.bakery@gmail.com"


@pytest.fixture
def engine_settings(settings, monkeypatch):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    return settings


@pytest.fixture
def draft(client, admin_headers, db, settings) -> dict:
    """A private draft that passed the quality gate, in the pipeline (as the lead compiler leaves it)."""
    business = client.post("/api/v1/businesses", headers=admin_headers, json={
        "name": "Reyes Bakery", "city": "Angeles City", "province": "Pampanga", "industry": "bakery",
        "phone": "0917 555 0199", "email": OWNER_EMAIL, "facebook": "facebook.com/reyesbakery"}).json()
    created = client.post("/api/v1/websites/generate", json={"business_id": business["id"], "publish": False},
                          headers=admin_headers)
    assert created.status_code == 201, created.text
    website = db.get(Website, uuid.UUID(created.json()["id"]))
    assert website.status is WebsiteStatus.BLUEPRINT_READY
    assert DraftPrep(db, settings).prepare(website).ready  # polish review (A7b): outreach-ready
    db.commit()
    return {"business_id": uuid.UUID(business["id"]), "website_id": website.id, "subdomain": website.subdomain}


def emailed_token(db, settings) -> str:
    db.expire_all()
    OutboundEngine(db, settings).tick()
    match = re.search(r"/start/([\w-]+)", providers.email.outbox[-1].text)
    assert match, providers.email.outbox[-1].text
    return match.group(1)


def activity_types(db, business_id) -> list[str]:
    prospect = ProspectService(db).for_business(business_id)
    rows = db.scalars(select(ProspectActivity).where(ProspectActivity.prospect_id == prospect.id))
    return [a.type.value for a in rows]


def test_the_engine_emails_a_draft_its_private_link_and_opening_it_is_the_click(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    assert providers.email.outbox[-1].subject == "Your website is ready, Reyes Bakery"
    assert "/public/outreach/click/" not in providers.email.outbox[-1].text  # the draft has no public URL
    link = db.scalar(select(ClaimLink))
    assert link.message_id is not None and link.token_hash != token  # only the hash is stored

    opened = client.get(f"{START}/{token}")
    assert opened.status_code == 200
    assert opened.headers["x-robots-tag"].startswith("noindex") and opened.headers["referrer-policy"] == "no-referrer"
    body = opened.json()
    assert body["status"] == "ready" and body["business_name"] == "Reyes Bakery"
    assert re.fullmatch(r"r\*+@gmail\.com",body["masked_email"]) and body["details"]["email"] is None
    client.get(f"{START}/{token}")  # a second open isn't a second click

    db.expire_all()
    assert ProspectService(db).for_business(draft["business_id"]).stage.value == "engaged"
    clicks = db.scalars(select(OutreachEvent).where(OutreachEvent.event_type == "link_clicked")).all()
    assert len(clicks) == 1 and clicks[0].message_id == link.message_id
    assert db.get(ClaimLink, link.id).open_count == 2


def test_preview_serves_the_draft_privately_without_publishing_it(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    home = client.get(f"{START}/{token}/site/")
    assert home.status_code == 200 and home.headers["content-type"].startswith("text/html")
    assert "Reyes Bakery" in home.text and home.headers["cache-control"] == "private, no-store"
    assert home.headers["content-security-policy"] == "frame-ancestors http://portal.test"  # FRONTEND_URL
    assert "x-frame-options" not in home.headers
    assert client.get(f"{START}/{token}").headers["x-frame-options"] == "DENY"  # everything else stays unframed
    assert client.get(f"{START}/{token}/site/assets/site.css").headers["content-type"].startswith("text/css")
    for missing in ("nope.html", "robots.txt", "../../etc/passwd"):
        assert client.get(f"{START}/{token}/site/{missing}").status_code == 404
    assert client.get(f"{START}/not-a-token/site/").status_code == 404
    lookup = client.get(f"/api/v1/public/sites/{draft['subdomain']}").json()  # found, but still not public
    assert lookup["is_private"] is True and lookup["url"] is None
    db.expire_all()
    assert db.get(Website, draft["website_id"]).status is WebsiteStatus.BLUEPRINT_READY


def test_details_update_the_draft_but_contacts_wait_for_verification(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    saved = client.patch(f"{START}/{token}/details", json={
        "name": "Reyes Family Bakery", "services": ["Ensaymada", "Custom cakes"],
        "phone": "0918 000 1111", "email": "new.owner@example.com"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["details"]["phone"] == "639180001111" and saved.json()["details"]["services"] == [
        "Ensaymada", "Custom cakes"]

    page = client.get(f"{START}/{token}/site/").text
    assert "Reyes Family Bakery" in page
    assert "Reyes Bakery" not in page.replace("Reyes Family Bakery", "")  # copy written with the old name too
    assert "Custom cakes" in client.get(f"{START}/{token}/site/services/").text  # template copy rewritten

    db.expire_all()
    business = db.get(Business, draft["business_id"])
    assert business.name == "Reyes Family Bakery"
    assert (business.email, business.phone) == (OWNER_EMAIL, "639175550199")  # what verification relies on
    assert "claim_started" in activity_types(db, draft["business_id"])
    client.patch(f"{START}/{token}/details", json={"description": "Since 1987."})
    assert activity_types(db, draft["business_id"]).count("claim_started") == 1


def test_claiming_with_the_email_on_record_publishes_at_claim(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    client.patch(f"{START}/{token}/details", json={"phone": "0918 000 1111"})
    started = client.post(f"{START}/{token}/claim", json={"claimant_name": "Ana Reyes", "claimant_email": OWNER_EMAIL})
    assert started.status_code == 201, started.text
    assert started.json()["status"] == "pending_verification"
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    verified = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    assert verified.status_code == 200 and verified.json()["tokens"], verified.text

    db.expire_all()
    website = db.get(Website, draft["website_id"])
    assert website.status is WebsiteStatus.PUBLISHED and website.is_claimed  # claimed and live in one step
    assert db.get(Business, draft["business_id"]).phone == "639180001111"  # owner's answer applied at transfer
    assert ProspectService(db).for_business(draft["business_id"]).stage.value == "claimed"
    assert client.get(f"{START}/{token}").json()["status"] == "claimed"


@pytest.mark.parametrize("taken_down", [False, True])
def test_a_draft_that_cannot_go_live_at_claim_goes_live_later_unless_it_is_taken_down(
        client, draft, engine_settings, db, admin_headers, session_factory, monkeypatch, taken_down):
    def refuse(*_, **__):
        raise PermissionError("in use")

    token = emailed_token(db, engine_settings)
    client.post(f"{START}/{token}/claim", json={"claimant_name": "Ana Reyes", "claimant_email": OWNER_EMAIL})
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    with monkeypatch.context() as broken:
        broken.setattr(type(providers.storage), "publish", refuse)
        verified = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    assert verified.status_code == 200, verified.text
    db.expire_all()
    website = db.get(Website, draft["website_id"])
    assert website.is_claimed and website.status is WebsiteStatus.BLUEPRINT_READY

    if taken_down:
        assert client.post(f"/api/v1/websites/{website.id}/unpublish", headers=admin_headers).status_code == 200
        owner = {"Authorization": f"Bearer {verified.json()['tokens']['access_token']}"}
        saved = client.put("/api/v1/customer/profile", headers=owner, json={"address": "12 Mabini Street"})
        assert saved.json()["website"]["status"] == "blueprint_ready"  # a save must not reopen the way to going live
    worker = FactoryWorker(session_factory, engine_settings, worker_id="test")
    while worker.process_one():
        pass
    db.expire_all()
    assert website.status is (WebsiteStatus.BLUEPRINT_READY if taken_down else WebsiteStatus.PUBLISHED)


@pytest.mark.parametrize("extra", [{}, {"claimant_phone": "0917 555 0199"}],
                         ids=["own email only", "and typing the business's public number"])
def test_a_forwarded_link_cannot_publish_someone_elses_business(client, draft, engine_settings, db, extra):
    token = emailed_token(db, engine_settings)
    started = client.post(f"{START}/{token}/claim", json={"claimant_name": "Someone Else",
                                                           "claimant_email": "someone.else@example.com", **extra})
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    verified = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    assert started.status_code == 201 and verified.json()["status"] == "manual_review"
    db.expire_all()
    assert db.get(Website, draft["website_id"]).status is WebsiteStatus.BLUEPRINT_READY  # nothing published


def test_drafts_are_claimable_only_through_their_link_and_links_expire(client, draft, engine_settings, db):
    claim = {"subdomain": draft["subdomain"], "claimant_name": "Ana Reyes", "claimant_email": OWNER_EMAIL}
    assert client.post("/api/v1/claims", json=claim).status_code == 404

    token = emailed_token(db, engine_settings)
    link = db.scalar(select(ClaimLink))
    link.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    expired = client.get(f"{START}/{token}")
    assert expired.status_code == 410 and expired.json()["error"] == "link_expired"
    assert client.post(f"{START}/{token}/claim", json={"claimant_name": "Ana Reyes",
                                                        "claimant_email": OWNER_EMAIL}).status_code == 410


def test_each_email_carries_a_fresh_link(client, draft, engine_settings, db):
    first = emailed_token(db, engine_settings)
    db.expire_all()
    OutboundEngine(db, engine_settings, now=datetime.now(UTC) + timedelta(hours=49)).tick()  # unopened: resend
    second = re.search(r"/start/([\w-]+)", providers.email.outbox[-1].text).group(1)
    assert first != second and len(db.scalars(select(ClaimLink)).all()) == 2
    assert client.get(f"{START}/{first}").status_code == 200 and client.get(f"{START}/{second}").status_code == 200


# --- "Find my website": a private draft looked up by its address ------------------------------------------
SITES = "/api/v1/public/sites"


def test_looking_up_a_private_draft_offers_its_private_link_and_shows_nothing_else(client, draft):
    info = client.get(f"{SITES}/{draft['subdomain']}").json()
    assert info["business_name"] == "Reyes Bakery" and info["is_private"] is True and info["is_claimed"] is False
    assert info["url"] is None  # no public address, and no preview without the link
    assert info["link_channel"] == "sms" and info["masked_phone"].endswith("0199")
    assert info["masked_email"] is None  # only the place the link would go is hinted at


def test_the_private_link_is_texted_to_the_number_on_record_and_opens_the_draft(client, draft, db):
    sent = client.post(f"{SITES}/{draft['subdomain']}/private-link")
    assert sent.status_code == 200, sent.text
    assert sent.json()["channel"] == "sms" and sent.json()["sent_to"].endswith("0199")
    phone, text = providers.sms.outbox[-1]
    assert phone == "639175550199" and "Reyes Bakery" in text and "STOP" in text
    token = re.search(r"/start/([\w-]+)", text).group(1)
    opened = client.get(f"{START}/{token}")
    assert opened.status_code == 200 and opened.json()["business_name"] == "Reyes Bakery"
    db.expire_all()
    assert db.get(Website, draft["website_id"]).status is WebsiteStatus.BLUEPRINT_READY  # asking publishes nothing


def test_the_private_link_is_emailed_when_there_is_no_mobile_number(client, draft, db):
    business = db.get(Business, draft["business_id"])
    business.phone = None
    db.commit()
    assert client.get(f"{SITES}/{draft['subdomain']}").json()["link_channel"] == "email"
    sent = client.post(f"{SITES}/{draft['subdomain']}/private-link").json()
    assert sent["channel"] == "email" and sent["sent_to"].endswith("@gmail.com") and "reyes" not in sent["sent_to"]
    message = providers.email.outbox[-1]
    assert message.to == OWNER_EMAIL and "/start/" in message.text


def test_a_contact_that_opted_out_is_never_sent_the_link(client, admin_headers, draft, db):
    for kind, value in (("phone", "0917 555 0199"), ("email", OWNER_EMAIL)):
        added = client.post("/api/v1/outreach/suppressions", headers=admin_headers,
                            json={"kind": kind, "value": value, "reason": "requested"})
        assert added.status_code in (200, 201), added.text
    assert client.get(f"{SITES}/{draft['subdomain']}").json()["link_channel"] is None
    before = (len(providers.sms.outbox), len(providers.email.outbox))
    refused = client.post(f"{SITES}/{draft['subdomain']}/private-link")
    assert refused.status_code == 422 and "no_contact" in refused.text
    assert (len(providers.sms.outbox), len(providers.email.outbox)) == before


def test_asking_for_the_link_is_limited_per_website(client, draft):
    for _ in range(3):
        assert client.post(f"{SITES}/{draft['subdomain']}/private-link").status_code == 200
    assert client.post(f"{SITES}/{draft['subdomain']}/private-link").status_code == 429


def test_a_private_draft_still_cannot_be_claimed_without_its_link(client, draft):
    refused = client.post("/api/v1/claims", json={
        "subdomain": draft["subdomain"], "claimant_name": "Somebody", "claimant_phone": "0917 555 0199",
        "method": "sms"})
    assert refused.status_code == 404  # the lookup finds it; only the private link claims it


def test_the_link_is_not_sent_for_a_site_that_does_not_exist(client):
    assert client.post(f"{SITES}/no-such-site/private-link").status_code == 404


# --- No dead ends: an expired link, and a claim our team is checking ---------------------------------------
def expire(db) -> None:
    for link in db.scalars(select(ClaimLink)):
        link.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()


def test_an_expired_link_can_ask_for_a_new_one_sent_to_the_contact_on_record(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    expire(db)
    sent = client.post(f"{START}/{token}/new-link")
    assert sent.status_code == 200, sent.text
    assert sent.json() == {"channel": "sms", "sent_to": "********0199"}  # masked, and never in the answer itself
    phone, text = providers.sms.outbox[-1]
    fresh = re.search(r"/start/([\w-]+)", text).group(1)
    assert phone == "639175550199" and fresh != token and fresh not in sent.text
    assert client.get(f"{START}/{fresh}").status_code == 200
    assert client.get(f"{START}/{token}").status_code == 410  # the old one stays expired


def test_new_links_share_the_limit_with_find_my_website(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    for _ in range(2):
        assert client.post(f"{SITES}/{draft['subdomain']}/private-link").status_code == 200
    assert client.post(f"{START}/{token}/new-link").status_code == 200
    assert client.post(f"{START}/{token}/new-link").status_code == 429


def test_a_new_link_is_not_sent_for_an_unknown_link_or_a_contact_that_opted_out(
        client, admin_headers, draft, engine_settings, db):
    assert client.post(f"{START}/not-a-real-token/new-link").status_code == 404
    token = emailed_token(db, engine_settings)
    for kind, value in (("phone", "0917 555 0199"), ("email", OWNER_EMAIL)):
        client.post("/api/v1/outreach/suppressions", headers=admin_headers,
                    json={"kind": kind, "value": value, "reason": "requested"})
    before = (len(providers.sms.outbox), len(providers.email.outbox))
    refused = client.post(f"{START}/{token}/new-link")
    assert refused.status_code == 422 and "no_contact" in refused.text
    assert (len(providers.sms.outbox), len(providers.email.outbox)) == before


def test_a_claim_that_needs_a_check_says_so_from_the_start_and_until_it_is_decided(
        client, admin_headers, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    started = client.post(f"{START}/{token}/claim", json={"claimant_name": "Someone Else",
                                                           "claimant_email": "someone.else@example.com"}).json()
    assert started["needs_review"] is True
    state = f"/api/v1/claims/{started['claim_id']}/state"
    assert client.get(state).json()["status"] == "pending_verification"

    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    verified = client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"}).json()
    assert "email someone.else@example.com" in verified["message"]  # how they will hear
    now = client.get(state).json()
    assert now == {"status": "manual_review", "message": verified["message"]}
    info = client.get(f"{START}/{token}").json()
    assert info["pending_claim"] == "manual_review" and info["pending_claim_since"]

    client.post(f"/api/v1/claims/{started['claim_id']}/reject", headers=admin_headers, json={})
    assert client.get(state).json()["status"] == "rejected"
    assert client.get(f"{START}/{token}").json()["pending_claim"] is None


def test_the_contact_on_record_needs_no_check_and_a_lapsed_claim_reads_as_expired(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    started = client.post(f"{START}/{token}/claim", json={"claimant_name": "Ana Reyes",
                                                           "claimant_email": OWNER_EMAIL}).json()
    assert started["needs_review"] is False
    claim = db.get(Claim, uuid.UUID(started["claim_id"]))
    claim.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert client.get(f"/api/v1/claims/{started['claim_id']}/state").json()["status"] == "expired"
    assert client.get(f"/api/v1/claims/{uuid.uuid4()}/state").status_code == 404


# --- Validation messages reach people, so they are written for people ---------------------------------------
def test_a_rejected_email_is_explained_in_plain_words(client, draft):
    refused = client.post("/api/v1/claims", json={
        "subdomain": draft["subdomain"], "claimant_name": "Somebody", "claimant_email": "owner@shop.test",
        "method": "email"})
    assert refused.status_code == 422 and refused.json()["error"] == "validation_failed"
    [error] = refused.json()["detail"]
    assert error["msg"] == "That email address doesn't look right. Check it and try again."
    assert error["loc"][-1] == "claimant_email"  # still says which field, for the form
    assert "claimant_email" not in error["msg"] and "special-use" not in error["msg"]


def test_missing_and_short_fields_name_the_field_as_the_form_does(client, admin_headers):
    missing = client.post("/api/v1/claims", json={"subdomain": "x", "method": "sms"}).json()["detail"]
    assert "The name is missing." in [e["msg"] for e in missing]
    short = client.post("/api/v1/admin/users", headers=admin_headers,
                        json={"email": "ops@example.com", "password": "short", "role": "operator"})
    assert short.status_code == 422
    assert any(e["msg"].startswith("The password is too short.") for e in short.json()["detail"])


def test_staff_see_which_business_each_claim_is_for(client, admin_headers, draft):
    token = re.search(r"/start/([\w-]+)", (client.post(f"{SITES}/{draft['subdomain']}/private-link"),
                                           providers.sms.outbox[-1][1])[1]).group(1)
    started = client.post(f"{START}/{token}/claim", json={
        "claimant_name": "Somebody Else", "claimant_phone": "0918 111 2222", "method": "sms"})
    assert started.status_code == 201, started.text
    [claim] = client.get("/api/v1/claims", headers=admin_headers).json()["items"]
    assert claim["business_name"] == "Reyes Bakery" and claim["business_city"] == "Angeles City"
