"""An owner's change is saved even when the website can't be updated; the portal says so, and a job catches up."""

import re

import pytest
from sqlalchemy import select

from app.domains.website_factory.jobs import JobKind, JobStatus
from app.models import FactoryJob, Website
from app.services.providers import providers
from app.workers.factory_worker import FactoryWorker

CHAT = "/api/v1/customer/chatbot/settings"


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
