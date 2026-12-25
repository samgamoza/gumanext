"""Staging on Vercel (docs/STAGING_VERCEL.md): no web server for sites and no always-on worker."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db import session
from app.db.session import get_db
from app.domains.publishing.storage import S3SiteStorage
from app.domains.website_factory.jobs import JobKind, JobStatus
from app.main import app, create_app
from app.models import FactoryJob
from app.services.job_queue import JobQueue
from app.services.providers import providers
from tests.conftest import TestingSession
from tests.fakes import FakeS3Client

pytestmark = pytest.mark.usefixtures("client")  # it points the app at the test database


def _client(**settings) -> TestClient:
    hosted = create_app(get_settings().model_copy(update=settings))
    hosted.dependency_overrides[get_db] = app.dependency_overrides[get_db]
    return TestClient(hosted, follow_redirects=False)


@pytest.mark.parametrize("backend", ["local", "s3"])
def test_published_sites_are_served_from_storage(backend):
    if backend == "s3":
        storage = object.__new__(S3SiteStorage)
        storage.bucket, storage.client = "sites", FakeS3Client()
        providers.storage = storage
    page = b"<h1>Santos</h1>"
    providers.storage.publish("santos", 1, {"index.html": page, "assets/site.css": b"a{}", "faq/index.html": b"faq"})
    client = _client(serve_stored_sites=True)

    home = client.get("/sites/santos/")
    assert (home.status_code, home.content) == (200, page)
    assert home.headers["content-type"].startswith("text/html")
    assert client.get("/sites/santos/assets/site.css").headers["content-type"].startswith("text/css")
    assert client.get("/sites/santos/faq/").content == b"faq"
    # Without the slash, the page's own relative links would point to the wrong place.
    assert client.get("/sites/santos").headers["location"] == "/sites/santos/"
    assert client.get("/sites/santos/faq").headers["location"] == "/sites/santos/faq/"

    for missing in ("nobody/", "santos/nothing.html", "_releases/santos/v1/index.html", "_assets/x.png",
                    "santos/%2e%2e/_releases/santos/v1/index.html", "santos//etc/passwd"):
        assert client.get(f"/sites/{missing}").status_code == 404, missing

    providers.storage.unpublish("santos")
    assert client.get("/sites/santos/").status_code == 404


def test_a_request_that_changes_something_runs_due_jobs(db, monkeypatch):
    monkeypatch.setattr(session, "SessionLocal", TestingSession)
    client = _client(run_jobs_in_requests=True)
    JobQueue(db).enqueue(JobKind.CHECK_DOMAINS, {})
    db.commit()

    def status() -> str:
        db.expire_all()
        return db.query(FactoryJob).one().status

    client.get("/api/v1/public/features")
    assert status() == JobStatus.QUEUED  # looking at something never waits for a job
    client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert status() == JobStatus.QUEUED  # nor does a request that failed
    accepted = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert accepted.status_code < 400
    assert status() == JobStatus.SUCCEEDED


def test_a_broken_queue_does_not_break_the_request(monkeypatch):
    def down():
        raise RuntimeError("no database")

    monkeypatch.setattr(session, "SessionLocal", down)
    client = _client(run_jobs_in_requests=True)
    assert client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}).status_code < 400
