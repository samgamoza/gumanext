"""One path for every generated site: private drafts by default, nothing live without a claim or an explicit ask."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app import cli
from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, FactoryJob, Website
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.workers.factory_worker import FactoryWorker

BATCH = "/api/v1/websites/generate-batch"


@pytest.fixture
def worker(session_factory, settings):
    return FactoryWorker(session_factory, settings, worker_id="test")


@pytest.fixture
def run_cli(session_factory, monkeypatch):
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    return lambda *argv: cli.main(list(argv))


def add_business(client, headers, name="Reyes Bakery") -> str:
    created = client.post("/api/v1/businesses", headers=headers, json={
        "name": name, "city": "Angeles City", "industry": "bakery", "phone": "0917 555 0199",
        "email": f"{uuid.uuid4().hex[:6]}@gmail.com", "facebook": "facebook.com/reyes"}).json()
    assert created["generate_candidate"]
    return created["id"]


def site(db, business_id: str) -> Website:
    db.expire_all()
    return db.scalar(select(Website).where(Website.business_id == uuid.UUID(business_id)))


def assert_private_draft(db, business_id: str) -> None:
    website = site(db, business_id)
    assert website.status is WebsiteStatus.BLUEPRINT_READY and website.published_at is None
    assert ProspectService(db).for_business(website.business_id).stage.value == "new"


def test_a_batch_builds_private_drafts_that_enter_the_pipeline(client, admin_headers, worker, db):
    business_id = add_business(client, admin_headers)
    assert client.post(BATCH, json={"limit": 10}, headers=admin_headers).json() == {"enqueued": 1, "skipped": 0}
    worker.drain()
    assert_private_draft(db, business_id)
    kinds = {j.kind.value for j in db.scalars(select(FactoryJob))}
    assert "prepare_draft" in kinds and "publish_website" not in kinds


def test_the_nightly_enqueue_publishes_nothing(client, admin_headers, worker, db, run_cli):
    business_id = add_business(client, admin_headers)
    assert run_cli("enqueue", "--limit", "10") == 0
    worker.drain()
    assert_private_draft(db, business_id)


def test_publishing_a_batch_leaves_other_private_drafts_alone(client, admin_headers, db, run_cli):
    private = add_business(client, admin_headers, "Private Bakery")
    client.post("/api/v1/websites/generate", json={"business_id": private}, headers=admin_headers)
    demo = add_business(client, admin_headers, "Demo Bakery")
    assert run_cli("generate", "--publish") == 0
    assert site(db, demo).status is WebsiteStatus.PUBLISHED
    assert_private_draft(db, private)


def test_generate_publish_retries_a_publish_that_failed(client, admin_headers, db, run_cli, monkeypatch):
    business_id = add_business(client, admin_headers)
    working = providers.storage.publish
    monkeypatch.setattr(providers.storage, "publish", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    run_cli("generate", "--publish")
    assert site(db, business_id).status is not WebsiteStatus.PUBLISHED
    monkeypatch.setattr(providers.storage, "publish", working)
    run_cli("generate", "--publish")
    assert site(db, business_id).status is WebsiteStatus.PUBLISHED


def test_a_site_staff_took_down_does_not_return_as_a_draft_to_email(client, admin_headers, published_site, db):
    website_id = published_site["website"]["id"]
    client.post(f"/api/v1/websites/{website_id}/unpublish", headers=admin_headers)
    assert client.post(f"/api/v1/websites/{website_id}/regenerate", json={}, headers=admin_headers).status_code == 200
    assert db.scalar(select(FactoryJob).where(FactoryJob.kind == "prepare_draft")) is None


def test_staff_asking_to_publish_a_failing_site_see_why(client, admin_headers, db, monkeypatch):
    from app.workflows.website_generation import WebsiteGenerationWorkflow

    original = WebsiteGenerationWorkflow.validate

    def failing(self, website):
        original(self, website)
        website.quality_report = {**website.quality_report, "publishable": False, "issues": ["no hero"]}

    monkeypatch.setattr(WebsiteGenerationWorkflow, "validate", failing)
    business_id = add_business(client, admin_headers)
    response = client.post("/api/v1/websites/generate", json={"business_id": business_id, "publish": True},
                           headers=admin_headers)
    assert response.status_code == 422 and "no hero" in response.text
    assert db.get(Business, uuid.UUID(business_id)) is not None and site(db, business_id) is None
