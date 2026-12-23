"""Outbound engine A2: enrollment, behaviour-driven follow-ups, guardrails, stopping, and the playbook API."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.domains.compliance.contact_rules import ConsentSource, ContactChannel, ContactSubject
from app.domains.outreach.suppression import SuppressionKind
from app.domains.website_factory.jobs import STALE_LOCK_AFTER, JobKind, JobStatus
from app.models import Business, FactoryJob, OutreachMessage, PlaybookEnrollment, ProspectTask
from app.models.sales import EnrollmentStatus
from app.services.contact_policy_service import ContactPolicyService
from app.services.job_queue import JobQueue
from app.services.notifications import HttpSmsSender
from app.services.outbound_engine import OutboundEngine, run_outbound_job
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.services.support import SYSTEM
from app.services.suppression_scrub import scrub
from app.workers.factory_worker import FactoryWorker

PIPELINE = "/api/v1/pipeline"


@pytest.fixture
def worker(session_factory, settings):
    return FactoryWorker(session_factory, settings, worker_id="test")


@pytest.fixture
def engine_settings(settings, monkeypatch):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)  # no quiet hours unless a test sets them
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    # Emails to a business abroad name their sender and give a postal address (the gate is tested on its own).
    monkeypatch.setattr(settings, "sender_name", "Sam Sender")
    monkeypatch.setattr(settings, "sender_postal_address", "1 Example Street, Springfield, USA")
    return settings


def tick(db, settings, hours: float = 0, base: datetime | None = None) -> dict[str, int]:
    db.expire_all()
    return OutboundEngine(db, settings, now=(base or BASE[0]) + timedelta(hours=hours)).tick()


BASE: list[datetime] = [datetime.now(UTC)]


@pytest.fixture(autouse=True)
def _base_time():
    BASE[0] = datetime.now(UTC)


def enrollment(db) -> PlaybookEnrollment:
    db.expire_all()
    return db.scalar(select(PlaybookEnrollment))


def playbook_emails() -> list[str]:
    return [m.subject for m in providers.email.outbox if "claim" in m.subject.lower() or "website" in m.subject.lower()]


def token_of(db, step: int) -> str:
    return db.scalar(select(OutreachMessage.tracking_token).where(OutreachMessage.step == step))


def test_enrolls_a_ready_prospect_and_sends_the_intro_once(client, published_site, engine_settings, db):
    stats = tick(db, engine_settings)
    assert stats["enrolled"] == 1 and stats["sent"] == 1
    assert providers.email.outbox[-1].subject == "Your website is ready, Santos Plumbing Services"
    assert "/public/outreach/click/" in providers.email.outbox[-1].text  # tracked claim link
    assert "Unsubscribe:" in providers.email.outbox[-1].text
    prospect = ProspectService(db).for_business(uuid.UUID(published_site["business"]["id"]))
    assert prospect.stage.value == "contacted"

    again = tick(db, engine_settings, hours=1)
    assert (again["enrolled"], again["sent"]) == (0, 0)
    assert enrollment(db).steps_done["intro"]["status"] == "sent"


def test_unopened_intro_is_resent_after_48h_but_an_opened_one_is_not(client, published_site, engine_settings, db):
    tick(db, engine_settings)
    assert tick(db, engine_settings, hours=47)["sent"] == 0
    assert tick(db, engine_settings, hours=49)["sent"] == 1
    assert providers.email.outbox[-1].subject == "Santos Plumbing Services: your free website is waiting"


def test_opened_intro_skips_the_resend(client, published_site, engine_settings, db):
    tick(db, engine_settings)
    client.get(f"/api/v1/public/outreach/open/{token_of(db, 1)}.gif")
    tick(db, engine_settings, hours=49)
    assert enrollment(db).steps_done["resend"] == enrollment(db).steps_done["resend"] | {"status": "skipped",
                                                                                         "reason": "opened"}


def test_click_then_abandoned_claim_get_their_own_followups(client, published_site, engine_settings, db):
    tick(db, engine_settings)
    client.get(f"/api/v1/public/outreach/click/{token_of(db, 1)}", follow_redirects=False)
    tick(db, engine_settings, hours=25)
    assert providers.email.outbox[-1].subject == "Your website is still waiting for you"

    client.post("/api/v1/claims", json={"subdomain": published_site["website"]["subdomain"],
                                        "claimant_name": "Jose", "claimant_email": "santos.plumbing@gmail.com"})
    stats = tick(db, engine_settings, hours=50)
    assert stats["sent"] == 1 and providers.email.outbox[-1].subject == "Almost done: finish claiming your website"
    assert enrollment(db).steps_done["resend"]["reason"] == "engaged"  # the click shows they read the intro


def test_claiming_stops_the_enrollment(client, published_site, engine_settings, db):
    tick(db, engine_settings)
    client.post("/api/v1/claims", json={"subdomain": published_site["website"]["subdomain"],
                                        "claimant_name": "Jose", "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"})
    stats = tick(db, engine_settings, hours=3)
    assert stats["stopped"] == 1 and stats["sent"] == 0
    assert (enrollment(db).status, enrollment(db).stop_reason) == (EnrollmentStatus.STOPPED, "stage:claimed")


def test_do_not_contact_stops_and_a_suppressed_address_is_never_mailed(client, admin_headers, published_site,
                                                                     engine_settings, worker, db):
    tick(db, engine_settings)
    client.post("/api/v1/outreach/suppressions", json={"kind": "domain", "value": "gmail.com", "reason": "requested"},
                headers=admin_headers)
    worker.drain()
    sent_before = len(providers.email.outbox)
    stats = tick(db, engine_settings, hours=49)
    assert stats["stopped"] == 1 and len(providers.email.outbox) == sent_before


def test_quiet_hours_and_weekly_cap_defer_instead_of_skipping(client, published_site, settings, monkeypatch, db):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 20)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 8)
    night = datetime(2026, 11, 26, 14, tzinfo=UTC)  # 22:00 in Manila
    stats = OutboundEngine(db, settings, now=night).tick()
    assert (stats["enrolled"], stats["sent"], stats["deferred"]) == (1, 0, 1)
    assert "intro" not in enrollment(db).steps_done
    db.expire_all()
    assert OutboundEngine(db, settings, now=night + timedelta(hours=11)).tick()["sent"] == 1  # 09:00

    monkeypatch.setattr(settings, "outbound_max_touches_per_week", 1)
    db.expire_all()
    stats = OutboundEngine(db, settings, now=night + timedelta(hours=11 + 49)).tick()  # resend is due
    assert (stats["sent"], stats["deferred"]) == (0, 1)


def test_unengaged_high_scorer_gets_a_call_task(client, published_site, engine_settings, db):
    tick(db, engine_settings)
    prospect = ProspectService(db).for_business(uuid.UUID(published_site["business"]["id"]))
    tick(db, engine_settings, hours=73)
    expected = "sent" if (prospect.score or 0) >= 70 else "skipped"
    assert enrollment(db).steps_done["call"]["status"] == expected

    task_titles = [t.title for t in db.scalars(select(ProspectTask))]
    assert task_titles == (["Call Santos Plumbing Services about their free website"] if expected == "sent" else [])


def test_enrollment_rules_drafts_daily_cap_and_manual_campaigns(client, admin_headers, published_site, settings,
                                                                engine_settings, monkeypatch, db):
    monkeypatch.setattr(settings, "outbound_daily_enrollment_limit", 0)
    assert tick(db, engine_settings)["enrolled"] == 0

    monkeypatch.setattr(settings, "outbound_daily_enrollment_limit", 100)
    launched = client.post("/api/v1/outreach/campaign", json={"name": "manual"}, headers=admin_headers).json()
    assert launched["scheduled_messages"] == 4  # a manual campaign owns this business for now
    assert tick(db, engine_settings)["enrolled"] == 0


def test_engine_switch_job_and_playbook_api(client, admin_headers, readonly_headers, published_site, settings,
                                            engine_settings, worker, db):
    assert run_outbound_job(db, settings, {}) == {"skipped": "disabled"}

    queued = client.post(f"{PIPELINE}/outbound/run", headers=admin_headers)
    assert queued.status_code == 202 and queued.json()["status"] == "queued"
    worker.drain()
    books = client.get(f"{PIPELINE}/playbooks", headers=readonly_headers).json()
    assert len(books) == 1 and books[0]["name"] == "Claim your website"
    assert books[0]["enrollments"]["active"] == 1
    intro = next(s for s in books[0]["step_stats"] if s["key"] == "intro")
    assert intro["sent"] == 1

    book_id = books[0]["id"]
    assert client.patch(f"{PIPELINE}/playbooks/{book_id}", headers=readonly_headers,
                        json={"active": False}).status_code == 403
    bad = client.patch(f"{PIPELINE}/playbooks/{book_id}", headers=admin_headers,
                       json={"steps": [{"key": "x", "channel": "fax", "when": "enrolled"}]})
    assert bad.status_code == 422
    paused = client.patch(f"{PIPELINE}/playbooks/{book_id}", headers=admin_headers, json={"active": False})
    assert paused.status_code == 200 and paused.json()["active"] is False


def test_an_error_after_an_email_left_does_not_send_it_again(client, published_site, engine_settings, db,
                                                            monkeypatch):
    original = OutboundEngine.advance

    def advance_then_crash(self, enrollment, playbook):
        original(self, enrollment, playbook)
        raise RuntimeError("boom")

    monkeypatch.setattr(OutboundEngine, "advance", advance_then_crash)
    stats = tick(db, engine_settings)
    assert (stats["sent"], stats["errors"]) == (1, 1)  # the pass survives the error
    sent = len(providers.email.outbox)
    monkeypatch.setattr(OutboundEngine, "advance", original)

    again = tick(db, engine_settings, hours=1)
    assert again["sent"] == 0 and len(providers.email.outbox) == sent
    assert enrollment(db).steps_done["intro"]["status"] == "sent"
    assert db.scalar(select(func.count()).select_from(OutreachMessage)) == 1


def _mail_server_down(message):
    raise ConnectionError("mail server down")


def test_a_failed_email_is_tried_again_after_a_wait(client, published_site, engine_settings, db, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(providers.email, "send", _mail_server_down)
        assert tick(db, engine_settings)["failed"] == 1
        intro = enrollment(db).steps_done["intro"]
        assert (intro["status"], intro["attempts"]) == ("retrying", 1) and "mail server down" in intro["reason"]

    waiting = tick(db, engine_settings, hours=0.1)  # too soon: nothing is attempted
    assert (waiting["sent"], waiting["failed"]) == (0, 0)
    assert tick(db, engine_settings, hours=0.5)["sent"] == 1
    assert providers.email.outbox[-1].subject == "Your website is ready, Santos Plumbing Services"
    assert enrollment(db).steps_done["intro"]["status"] == "sent"
    message = db.scalars(select(OutreachMessage)).one()  # the same message, not a second one
    assert message.status.value == "sent" and message.error is None
    assert tick(db, engine_settings, hours=49)["sent"] == 1  # the follow-up counts from the send that worked


def test_a_failed_email_stops_being_retried_after_three_attempts(client, published_site, engine_settings, db,
                                                               monkeypatch):
    monkeypatch.setattr(providers.email, "send", _mail_server_down)
    assert [tick(db, engine_settings, hours=h)["failed"] for h in (0, 0.5, 3)] == [1, 1, 1]
    found = enrollment(db)
    assert (found.steps_done["intro"]["status"], found.steps_done["intro"]["attempts"]) == ("failed", 3)
    assert found.status is EnrollmentStatus.ACTIVE  # later steps (a click, a claim start) can still fire
    assert tick(db, engine_settings, hours=10)["failed"] == 0
    assert tick(db, engine_settings, hours=49)["failed"] == 0  # the resend is skipped: the intro never went out
    assert enrollment(db).steps_done["resend"]["status"] == "skipped"


def test_stale_jobs_are_requeued_until_their_attempts_run_out(db):
    queue = JobQueue(db)
    job = queue.enqueue(JobKind.CHECK_DOMAINS, {}, max_attempts=2)
    db.commit()
    long_ago = datetime.now(UTC) - STALE_LOCK_AFTER - timedelta(minutes=1)

    assert queue.claim("w1").id == job.id
    assert queue.recover_stale() == 0  # just claimed: alive
    job.locked_at = long_ago
    db.commit()
    queue.heartbeat(job.id, "someone-else")  # only the worker holding the job keeps it alive
    assert db.get(FactoryJob, job.id).locked_at.replace(tzinfo=UTC) == long_ago
    queue.heartbeat(job.id, "w1")
    assert queue.recover_stale() == 0  # a long job with a heartbeat is left alone

    job.locked_at = long_ago
    db.commit()
    assert queue.recover_stale() == 1
    db.refresh(job)
    assert job.status is JobStatus.QUEUED

    assert queue.claim("w1").attempts == 2
    job.locked_at = long_ago
    db.commit()
    assert queue.recover_stale() == 1
    db.refresh(job)
    assert job.status is JobStatus.FAILED and "stopped responding" in job.last_error


# --- Phone first: texts through an SMS gateway ---------------------------------------------------
@pytest.fixture
def texts_reviewed(db):
    """An admin has reviewed the Philippine text message rules and allowed them. Nothing is texted before that."""
    for subject in ContactSubject:
        ContactPolicyService(db).review("PH", ContactChannel.SMS, subject, {"rule": "allowed"}, SYSTEM)


@pytest.fixture
def sms_settings(engine_settings, monkeypatch, texts_reviewed):
    monkeypatch.setattr(engine_settings, "sms_backend", "http")  # a gateway is configured (the sender is a double)
    monkeypatch.setattr(engine_settings, "sms_inbound_token", "gateway-secret")
    return engine_settings


def test_the_text_goes_first_and_the_email_follows(client, published_site, sms_settings, db):
    stats = tick(db, sms_settings)
    assert stats["sent"] == 1 and not playbook_emails()  # one message per pass: the text
    phone, text = providers.sms.outbox[-1]
    assert phone == "639175550102" and "Santos Plumbing Services" in text
    assert "/public/outreach/click/" in text and "Reply STOP" in text
    prospect = ProspectService(db).for_business(uuid.UUID(published_site["business"]["id"]))
    assert prospect.stage.value == "contacted"

    assert tick(db, sms_settings, hours=0.1)["sent"] == 1  # the next pass sends the email
    assert playbook_emails() == ["Your website is ready, Santos Plumbing Services"]
    assert len(providers.sms.outbox) == 1


def test_philippine_texts_wait_until_the_rule_is_reviewed(client, admin_headers, published_site, engine_settings, db,
                                                          monkeypatch):
    monkeypatch.setattr(engine_settings, "sms_backend", "http")
    stats = tick(db, engine_settings)
    assert stats["held_for_consent"] == 1 and not providers.sms.outbox
    assert playbook_emails() == ["Your website is ready, Santos Plumbing Services"]  # the email does not wait for it

    rules = client.get("/api/v1/compliance/contact-rules/PH", headers=admin_headers).json()
    effective = {(r["channel"], r["subject"]): r["effective"] for r in rules}
    assert effective["sms", "company"] == effective["sms", "sole_trader"] == "consent_required"  # and staff can see it

    client.put("/api/v1/compliance/contact-rules/PH/sms/company", json={"rule": "allowed", "note": "Counsel, Jan 2027"},
               headers=admin_headers)
    tick(db, engine_settings, hours=1)
    assert len(providers.sms.outbox) == 1


def test_a_philippine_business_that_said_yes_is_texted_without_a_review(client, published_site, engine_settings, db,
                                                                        monkeypatch):
    monkeypatch.setattr(engine_settings, "sms_backend", "http")
    business = db.get(Business, uuid.UUID(published_site["business"]["id"]))
    ContactPolicyService(db).record_consent(business, ContactChannel.SMS, ConsentSource.STAFF_RECORDED, SYSTEM,
                                            evidence="Signed form at the shop, 3 January")
    db.commit()
    tick(db, engine_settings)
    assert len(providers.sms.outbox) == 1


def test_without_a_gateway_the_text_is_skipped(client, published_site, engine_settings, texts_reviewed, db):
    tick(db, engine_settings)
    assert enrollment(db).steps_done["text"]["reason"] == "sms_unavailable" and not providers.sms.outbox


def test_a_landline_gets_no_text(client, published_site, sms_settings, db):
    db.get(Business, uuid.UUID(published_site["business"]["id"])).phone = "63455551234"
    db.commit()
    tick(db, sms_settings)
    assert enrollment(db).steps_done["text"]["reason"] == "no mobile number" and not providers.sms.outbox
    assert playbook_emails() == ["Your website is ready, Santos Plumbing Services"]


def test_a_stop_reply_ends_the_texts_but_not_the_emails(client, published_site, sms_settings, db):
    tick(db, sms_settings)
    inbound = "/api/v1/public/outreach/sms/inbound"
    assert client.post(inbound, json={"from": "0917 555 0102", "text": "stop"}).status_code == 401
    headers = {"X-Sms-Gateway-Token": "gateway-secret"}
    assert client.post(inbound, json={"from": "0917 555 0102", "text": "ok thanks"}, headers=headers).json() == {
        "opted_out": False}
    assert client.post(inbound, json={"from": "0917 555 0102", "text": " Stop. "}, headers=headers).json() == {
        "opted_out": True}

    tick(db, sms_settings, hours=0.1)  # the intro email still goes
    tick(db, sms_settings, hours=80)
    assert len(providers.sms.outbox) == 1
    assert enrollment(db).steps_done["text_again"]["reason"] == "no mobile number"
    assert playbook_emails()[0] == "Your website is ready, Santos Plumbing Services"


def test_a_failed_text_is_retried(client, published_site, sms_settings, db, monkeypatch):
    def gateway_down(phone, text):
        raise ConnectionError("gateway down")

    with monkeypatch.context() as broken:
        broken.setattr(providers.sms, "send", gateway_down)
        assert tick(db, sms_settings)["failed"] == 1
    assert enrollment(db).steps_done["text"]["status"] == "retrying"
    tick(db, sms_settings, hours=0.5)
    assert enrollment(db).steps_done["text"]["status"] == "sent" and len(providers.sms.outbox) == 1


def test_a_phone_on_the_do_not_contact_list_is_not_a_channel(client, admin_headers, published_site, sms_settings, db):
    added = client.post("/api/v1/outreach/suppressions", headers=admin_headers,
                        json={"kind": "phone", "value": "0917 555 0102", "reason": "unsubscribed"})
    assert added.status_code == 201 and added.json()["value"] == "639175550102"
    tick(db, sms_settings)
    assert enrollment(db).steps_done["text"]["reason"] == "no mobile number" and not providers.sms.outbox
    business = db.get(Business, uuid.UUID(published_site["business"]["id"]))
    assert ProspectService(db).channel_quality(business)[1].name == "NONE"
    assert scrub(db, sms_settings, SuppressionKind.PHONE, "639175550102").businesses_now_skipped_by_outreach == 1


def test_the_http_gateway_sender_posts_the_text_and_raises_on_refusal(settings, monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.headers.get("authorization"), json.loads(request.content)))
        return httpx.Response(202 if len(seen) == 1 else 500)

    monkeypatch.setattr(settings, "sms_gateway_url", "https://sms.example.test/send")
    monkeypatch.setattr(settings, "sms_gateway_token", "key")
    monkeypatch.setattr(settings, "sms_sender_id", "GumaNext")
    sender = HttpSmsSender(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    sender.send("639175550102", "hello")
    assert seen == [("Bearer key", {"to": "+639175550102", "message": "hello", "sender": "GumaNext"})]
    with pytest.raises(httpx.HTTPStatusError):
        sender.send("639175550102", "hello")


def test_staff_can_check_whether_a_phone_number_is_blocked(client, admin_headers):
    check = "/api/v1/outreach/suppressions/check"
    assert client.get(check, params={"phone": "0917 555 0102"}, headers=admin_headers).json()["suppressed"] is False
    client.post("/api/v1/outreach/suppressions", headers=admin_headers,
                json={"kind": "phone", "value": "+63 917 555 0102", "reason": "requested"})
    found = client.get(check, params={"phone": "0917 555 0102"}, headers=admin_headers).json()
    assert (found["suppressed"], found["matched_kind"], found["matched_value"]) == (True, "phone", "639175550102")
    assert client.get(check, headers=admin_headers).status_code == 422


def test_messages_carry_the_brand_name_from_one_setting(client, published_site, engine_settings, db):
    from app.core.brand import BRAND

    tick(db, engine_settings)
    intro = providers.email.outbox[-1]
    assert BRAND == "GumaNext" and f"Regards,\n{BRAND}" in intro.text
    assert "{{" not in intro.text and "GumaWeb" not in intro.text


# --- Country contact rules (app.domains.compliance.contact_rules) ------------------------------------------
def _move(db, published_site, country: str, sole_trader: bool | None = None) -> Business:
    business = db.get(Business, uuid.UUID(published_site["business"]["id"]))
    business.country, business.sole_trader = country, sole_trader
    db.commit()
    return business


def test_a_european_business_is_not_emailed_until_it_has_consented(client, published_site, engine_settings, db):
    from app.domains.compliance.contact_rules import ConsentSource, ContactChannel
    from app.services.contact_policy_service import ContactPolicyService

    business = _move(db, published_site, "DE")
    before = len(providers.email.outbox)
    stats = tick(db, engine_settings)
    assert stats["enrolled"] == 1 and stats["sent"] == 0 and stats["held_for_consent"] >= 1
    assert len(providers.email.outbox) == before
    assert "intro" not in (enrollment(db).steps_done or {})  # waiting, not skipped: it can still go out

    ContactPolicyService(db).record_consent(business, ContactChannel.EMAIL, ConsentSource.STAFF_RECORDED, SYSTEM,
                                            evidence="Owner asked by email on 2026-12-21 for the link.")
    db.commit()
    assert tick(db, engine_settings, hours=1)["sent"] == 1
    assert providers.email.outbox[-1].subject == "Your website is ready, Santos Plumbing Services"


def test_a_reviewed_rule_lets_a_company_be_emailed(client, admin_headers, published_site, engine_settings, db):
    _move(db, published_site, "NO", sole_trader=False)
    reviewed = client.put("/api/v1/compliance/contact-rules/NO/email/company",
                          json={"rule": "allowed", "note": "Checked with counsel"}, headers=admin_headers)
    assert reviewed.status_code == 200, reviewed.text
    assert tick(db, engine_settings)["sent"] == 1


def test_a_us_business_waits_until_it_is_a_decent_hour_everywhere_it_might_be(client, admin_headers, published_site,
                                                                              settings, monkeypatch, db):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 20)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 8)
    monkeypatch.setattr(settings, "sender_name", "Sam Sender")
    monkeypatch.setattr(settings, "sender_postal_address", "1 Example Street, Springfield, USA")
    business = _move(db, published_site, "US", sole_trader=False)
    client.put("/api/v1/compliance/contact-rules/US/email/company", json={"rule": "allowed"}, headers=admin_headers)
    morning = BASE[0].replace(hour=15, minute=0) + timedelta(days=1)  # 10:00 in New York, 05:00 in Honolulu
    first = tick(db, settings, base=morning)
    assert first["sent"] == 0 and first["deferred"] >= 1  # its state isn't known
    db.refresh(business)
    business.province = "New York"
    db.commit()
    assert tick(db, settings, hours=1, base=morning)["sent"] == 1
