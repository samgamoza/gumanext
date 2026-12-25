"""An owner's change is saved even when the website can't be updated; the portal says so, and a job catches up."""

import io
import re
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select, update

from app.domains.website_factory.jobs import JobKind, JobStatus
from app.models import AuditLog, CustomDomain, Customer, FactoryJob, Website
from app.services.entitlements import REPUBLISH_ATTEMPTS
from app.services.providers import providers
from app.workers.factory_worker import FactoryWorker

CHAT = "/api/v1/customer/chatbot/settings"
PLAN = "/api/v1/customer/subscription"


@pytest.fixture
def owner(client, published_site) -> dict[str, str]:
    client.post("/api/v1/claims", json={"subdomain": published_site["website"]["subdomain"], "claimant_name": "Jose",
                                        "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    return {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}


@pytest.fixture
def page(published_site, sites_dir):
    return lambda: (sites_dir / published_site["website"]["subdomain"] / "index.html").read_text(encoding="utf-8")


@pytest.fixture
def broken(monkeypatch):
    """Storage refuses until `broken.undo()`."""
    def refuse(*_, **__):
        raise PermissionError("in use")

    monkeypatch.setattr(type(providers.storage), "publish", refuse)
    return monkeypatch


def _turn_on(client, owner) -> dict:
    response = client.put(CHAT, headers=owner, json={"enabled": True})
    assert response.status_code == 200, response.text
    return response.json()


def _job(db) -> FactoryJob | None:
    return db.scalar(select(FactoryJob).where(FactoryJob.kind == JobKind.PUBLISH_WEBSITE))


def _run(session_factory, settings) -> None:
    worker = FactoryWorker(session_factory, settings, worker_id="test")
    while worker.process_one():
        pass


def test_a_change_that_reaches_the_site_is_not_waiting(client, owner, page, db):
    assert _turn_on(client, owner)["site_waiting"] is False
    assert "chat__toggle" in page() and _job(db) is None


def test_the_setting_is_kept_the_owner_is_told_and_a_job_catches_up(
        client, owner, page, db, broken, session_factory, settings):
    saved = _turn_on(client, owner)
    assert saved["enabled"] is True and saved["site_waiting"] is True
    assert client.get(CHAT, headers=owner).json()["site_waiting"] is True  # still said after a reload
    assert "chat__toggle" not in page()

    broken.undo()
    _run(session_factory, settings)
    assert "chat__toggle" in page()
    assert client.get(CHAT, headers=owner).json()["site_waiting"] is False


def test_saving_again_tries_again_at_once(client, owner, page, broken):
    _turn_on(client, owner)
    broken.undo()
    assert _turn_on(client, owner)["site_waiting"] is False
    assert "chat__toggle" in page()


def test_catching_up_never_puts_back_a_site_that_was_taken_down(client, owner, db, broken, session_factory, settings,
                                                                published_site, admin_headers):
    _turn_on(client, owner)
    broken.undo()
    website = db.scalar(select(Website))
    assert client.post(f"/api/v1/websites/{website.id}/unpublish", headers=admin_headers).status_code == 200
    _run(session_factory, settings)
    db.expire_all()
    assert _job(db).status == JobStatus.SUCCEEDED and _job(db).result["skipped"] == "website is no longer live"
    assert website.status == "unpublished"


def _dashboard_waiting(client, owner) -> bool:
    return client.get("/api/v1/customer/dashboard", headers=owner).json()["website"]["site_waiting"]


def test_a_plan_change_that_cannot_reach_the_site_shows_on_the_dashboard(
        client, owner, db, broken, session_factory, settings):
    assert _dashboard_waiting(client, owner) is False
    assert client.post(PLAN, headers=owner, json={"plan": "business"}).status_code == 200
    assert _dashboard_waiting(client, owner) is True and _job(db) is not None
    broken.undo()
    _run(session_factory, settings)
    assert _dashboard_waiting(client, owner) is False


@pytest.mark.parametrize("works_first", [0, 1])  # the first publish fails, or only the one that takes the domain off
def test_a_downgrade_with_a_domain_is_completed_when_the_site_cannot_be_rebuilt(
        client, owner, db, session_factory, settings, monkeypatch, works_first):
    assert client.post(PLAN, headers=owner, json={"plan": "business"}).status_code == 200
    website = db.scalar(select(Website))
    db.add(CustomDomain(business_id=website.business_id, domain="santosplumbing.ph", verification_token="t" * 32,
                        status="verified", serve_website=True))
    db.commit()
    publish, calls = providers.storage.publish, []

    def flaky(*args, **kwargs):
        calls.append(args)
        if len(calls) > works_first:
            raise PermissionError("in use")
        return publish(*args, **kwargs)

    monkeypatch.setattr(providers.storage, "publish", flaky)
    response = client.post(PLAN, headers=owner, json={"plan": "free"})
    assert response.status_code == 200, response.text
    db.expire_all()
    assert db.scalar(select(Customer.plan)) == "free" and db.scalar(select(CustomDomain.serve_website)) is False
    recorded = db.scalars(select(AuditLog.data).where(AuditLog.action == "subscription.changed")).all()
    assert {"from": "business", "to": "free"} in recorded
    assert len(calls) == 2 and _dashboard_waiting(client, owner) is True

    monkeypatch.setattr(providers.storage, "publish", publish)
    _run(session_factory, settings)
    assert _dashboard_waiting(client, owner) is False


def test_a_site_that_is_not_published_is_not_reported_live(client, owner, db, admin_headers):
    assert _turn_on(client, owner)["site_live"] is True
    website = db.scalar(select(Website))
    assert client.post(f"/api/v1/websites/{website.id}/unpublish", headers=admin_headers).status_code == 200
    saved = client.put(CHAT, headers=owner, json={"greeting": "Kumusta!"}).json()
    assert saved["site_live"] is False and saved["site_waiting"] is False


@pytest.mark.parametrize("method,path,body", [
    ("put", "content", {"section_key": "hero", "updates": {"headline": "Pipes fixed today"}}),
    ("put", "profile", {"address": "12 Mabini Street"}),
    ("put", "chatbot/settings", {"greeting": "Kumusta!"}),
    ("post", "subscription", {"plan": "business"}),
])
def test_a_site_staff_took_down_stays_down_whatever_the_owner_saves(client, owner, db, admin_headers, session_factory,
                                                                   settings, method, path, body):
    website = db.scalar(select(Website))
    assert client.post(f"/api/v1/websites/{website.id}/unpublish", headers=admin_headers).status_code == 200
    saved = getattr(client, method)(f"/api/v1/customer/{path}", headers=owner, json=body)
    assert saved.status_code == 200, saved.text
    _run(session_factory, settings)
    db.expire_all()
    assert website.status == "unpublished"


# --- The owner's own words, details and photos ---------------------------------------------------------------
CUSTOMER = "/api/v1/customer"


def _site(client, owner) -> dict:
    return client.get(f"{CUSTOMER}/dashboard", headers=owner).json()["website"]


def test_content_that_cannot_reach_the_site_is_reported_saved_and_catches_up(
        client, owner, page, db, broken, session_factory, settings):
    response = client.put(f"{CUSTOMER}/content", headers=owner,
                          json={"section_key": "hero", "updates": {"headline": "Pipes fixed today"}})
    assert response.status_code == 200, response.text
    assert next(b for b in response.json() if b["section_key"] == "hero")["content"]["headline"] == "Pipes fixed today"
    site = _site(client, owner)
    assert site["site_waiting"] is True and site["site_retrying"] is True and "Pipes fixed today" not in page()

    broken.undo()
    _run(session_factory, settings)
    site = _site(client, owner)
    assert site["site_waiting"] is False and site["site_retrying"] is False and "Pipes fixed today" in page()


def test_staff_editing_a_live_site_get_the_same(client, owner, admin_headers, page, db, broken, session_factory,
                                                settings):
    website = db.scalar(select(Website))
    response = client.put(f"/api/v1/websites/{website.id}/content", headers=admin_headers,
                          json={"section_key": "hero", "updates": {"headline": "Pipes fixed today"}})
    assert response.status_code == 200, response.text
    history = client.get(f"/api/v1/websites/{website.id}/deployments", headers=admin_headers).json()
    assert "failed" in [d["status"] for d in history] and "Pipes fixed today" not in page()
    broken.undo()
    _run(session_factory, settings)
    assert "Pipes fixed today" in page()


def test_content_the_quality_gate_refuses_is_still_an_error_and_is_not_saved(client, owner, db, monkeypatch):
    from app.workflows.website_generation import WebsiteGenerationWorkflow

    def refuse(_, website):
        website.quality_report = {"publishable": False, "issues": ["too short"]}

    monkeypatch.setattr(WebsiteGenerationWorkflow, "validate", refuse)
    response = client.put(f"{CUSTOMER}/content", headers=owner,
                          json={"section_key": "hero", "updates": {"headline": "Pipes fixed today"}})
    assert response.status_code == 422 and _job(db) is None
    hero = next(b for b in client.get(f"{CUSTOMER}/content", headers=owner).json() if b["section_key"] == "hero")
    assert hero["content"]["headline"] != "Pipes fixed today"


def test_details_that_cannot_reach_the_site_are_reported_saved_and_catch_up(
        client, owner, page, db, broken, session_factory, settings):
    response = client.put(f"{CUSTOMER}/profile", headers=owner, json={"address": "12 Mabini Street"})
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["business"]["address"] == "12 Mabini Street"
    assert saved["website"]["site_waiting"] is True and saved["website"]["site_retrying"] is True
    assert db.scalar(select(AuditLog).where(AuditLog.action == "business.updated")) is not None

    broken.undo()
    _run(session_factory, settings)
    assert _site(client, owner)["site_waiting"] is False and "12 Mabini Street" in page()


def _photo_as_banner(client, owner) -> str:
    image = io.BytesIO()
    Image.new("RGB", (900, 600), (20, 120, 160)).save(image, "JPEG")
    photo = client.post(f"{CUSTOMER}/media", headers=owner, files={"file": ("a.jpg", image.getvalue(), "image/jpeg")})
    assert photo.status_code == 201, photo.text
    used = client.put(f"{CUSTOMER}/content", headers=owner, json={
        "section_key": "hero", "updates": {"image": {"asset_id": photo.json()["id"], "alt": "Our work"}}})
    assert used.status_code == 200, used.text
    return photo.json()["id"]


def test_a_photo_is_deleted_even_when_the_site_cannot_be_updated(client, owner, page, db, broken, session_factory,
                                                                 settings):
    broken.undo()
    photo = _photo_as_banner(client, owner)
    assert photo in page()

    def refuse(*_, **__):
        raise PermissionError("in use")

    broken.setattr(type(providers.storage), "publish", refuse)
    assert client.delete(f"{CUSTOMER}/media/{photo}", headers=owner).status_code == 204
    assert photo not in [m["id"] for m in client.get(f"{CUSTOMER}/media", headers=owner).json()]
    assert _site(client, owner)["site_waiting"] is True and photo in page()

    broken.undo()
    _run(session_factory, settings)
    assert _site(client, owner)["site_waiting"] is False and photo not in page()


def test_a_photo_that_cannot_be_deleted_still_leaves_the_site_catching_up(client, owner, page, db, broken,
                                                                          session_factory, settings):
    """All of storage is down: the photo stays in the library, but it is off the website, and that is saved."""
    broken.undo()
    photo = _photo_as_banner(client, owner)

    def refuse(*_, **__):
        raise PermissionError("in use")

    broken.setattr(type(providers.storage), "publish", refuse)
    broken.setattr(type(providers.storage), "delete_object", refuse)
    with pytest.raises(PermissionError):
        client.delete(f"{CUSTOMER}/media/{photo}", headers=owner)
    broken.undo()
    assert _site(client, owner)["site_retrying"] is True
    _run(session_factory, settings)
    assert _site(client, owner)["site_waiting"] is False and photo not in page()


# --- Giving up -------------------------------------------------------------------------------------------------
def test_once_the_tries_run_out_the_owner_is_no_longer_told_we_keep_trying(client, owner, db, broken,
                                                                           session_factory, settings):
    saved = _turn_on(client, owner)
    assert saved["site_waiting"] is True and saved["site_retrying"] is True
    for _ in range(REPUBLISH_ATTEMPTS):
        assert client.get(CHAT, headers=owner).json()["site_retrying"] is True  # also while it waits between tries
        db.execute(update(FactoryJob).values(run_after=datetime.now(UTC) - timedelta(minutes=1)))
        db.commit()
        _run(session_factory, settings)
    db.expire_all()
    assert _job(db).status == JobStatus.FAILED
    for state in (client.get(CHAT, headers=owner).json(), _site(client, owner)):
        assert state["site_waiting"] is True and state["site_retrying"] is False

    again = _turn_on(client, owner)  # saving again still tries at once, and starts a new round of tries
    assert again["site_waiting"] is True and again["site_retrying"] is True


# --- Claiming --------------------------------------------------------------------------------------------------
def _claim(client, published_site) -> dict[str, str]:
    client.post("/api/v1/claims", json={"subdomain": published_site["website"]["subdomain"], "claimant_name": "Jose",
                                        "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    response = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['tokens']['access_token']}"}


def test_a_live_site_that_cannot_be_rebuilt_at_claim_catches_up(client, published_site, page, broken,
                                                                session_factory, settings):
    before = page()
    owner = _claim(client, published_site)
    assert page() == before and _site(client, owner)["site_waiting"] is True
    broken.undo()
    _run(session_factory, settings)
    assert _site(client, owner)["site_waiting"] is False and page() != before  # the claim banner is gone
