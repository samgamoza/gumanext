"""AI call outreach: playbook `ai_call` steps hand prospects to a dialer, and call results come back."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.domains.dialer import (
    CallOutcome,
    DialerContact,
    DialerEvent,
    DialerHealth,
    OutcomePage,
    PushRowResult,
    PushStatus,
)
from app.domains.outreach.suppression import SuppressionKind
from app.models import OutreachMessage, PlaybookEnrollment, ProspectActivity, ProspectTask
from app.services.dialer_outcomes import DialerOutcomes
from app.services.dialers import DialerError, GumaDialDialer, VicidialDialer, vicidial_outcome
from app.services.outbound_engine import OutboundEngine
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.services.suppression_scrub import scrub
from app.services.suppression_service import SuppressionService

START = datetime.now(UTC)


class FakeDialer:
    name = "fake"
    pulls_outcomes = True

    def __init__(self) -> None:
        self.pushed: list[DialerContact] = []
        self.suppressed: list[str] = []
        self.feed: list[DialerEvent] = []
        self.status = PushStatus.CREATED
        self.down = False

    def health(self) -> DialerHealth:
        return DialerHealth(self.name, True, "ok")

    def push_batch(self, batch_ref, list_name, contacts):
        if self.down:
            raise DialerError("dialer down")
        self.pushed += contacts
        return [PushRowResult(c.external_ref, self.status) for c in contacts]

    def fetch_outcomes(self, cursor, limit=200):
        start = int(cursor or 0)
        return OutcomePage(self.feed[start:], str(len(self.feed)))

    def push_suppressions(self, phones_e164, reason):
        self.suppressed += phones_e164


@pytest.fixture
def dialer(settings, monkeypatch):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    monkeypatch.setattr(settings, "sms_backend", "http")
    monkeypatch.setattr(settings, "dialer_inbound_token", "dialer-secret")
    providers.dialer = FakeDialer()
    return providers.dialer


def tick(db, settings, hours: float = 0) -> dict[str, int]:
    db.expire_all()
    return OutboundEngine(db, settings, now=START + timedelta(hours=hours)).tick()


def steps(db) -> dict:
    db.expire_all()
    return db.scalar(select(PlaybookEnrollment)).steps_done


def queue_call(db, settings, dialer) -> DialerContact:
    tick(db, settings)  # the text
    tick(db, settings, hours=0.1)  # the intro email
    tick(db, settings, hours=49)  # no reaction for two days: the AI call
    return dialer.pushed[-1]


def test_without_a_dialer_the_ai_call_step_is_skipped(client, published_site, settings, db, monkeypatch):
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    tick(db, settings)
    tick(db, settings, hours=49)
    assert steps(db)["ai_call"]["reason"] == "dialer_unavailable"


def test_an_unanswered_prospect_is_handed_to_the_dialer_with_a_brief(client, published_site, settings, db, dialer):
    contact = queue_call(db, settings, dialer)
    assert steps(db)["ai_call"]["status"] == "sent" and len(dialer.pushed) == 1
    assert contact.phone_e164 == "+639175550102" and contact.company_name == "Santos Plumbing Services"
    assert contact.external_ref == f"gz:business:{published_site['business']['id']}"
    assert len(contact.lead_code) <= 20 and "Santos Plumbing Services" in contact.dossier["script"]
    assert "/public/outreach/click/" in contact.dossier["claimUrl"]
    message = db.scalar(select(OutreachMessage).where(OutreachMessage.tracking_token == contact.lead_code))
    assert message.channel.value == "voice" and message.status.value == "sent"


def test_a_dialer_that_is_down_is_tried_again_and_a_refused_number_is_skipped(client, published_site, settings, db,
                                                                             dialer):
    dialer.down = True
    tick(db, settings)
    tick(db, settings, hours=49)
    assert steps(db)["ai_call"]["status"] == "retrying" and not dialer.pushed
    dialer.down, dialer.status = False, PushStatus.SUPPRESSED
    tick(db, settings, hours=49.5)
    assert steps(db)["ai_call"] == steps(db)["ai_call"] | {"status": "skipped", "reason": "dialer: suppressed"}


def test_an_interested_call_sends_the_link_at_once_and_keeps_the_email_they_gave(client, published_site, settings,
                                                                               db, dialer, monkeypatch):
    contact = queue_call(db, settings, dialer)
    monkeypatch.setattr(settings, "outbound_max_touches_per_week", 1)  # already used up: the link still goes
    url, headers = "/api/v1/public/dialer/outcomes", {"X-Dialer-Token": "dialer-secret"}
    body = {"event_id": "call-1", "outcome": "CONNECTED_INTERESTED", "lead_code": contact.lead_code,
            "captured_email": "Jose@SantosPlumbing.ph", "owner_name": "Jose", "notes": "Wants the link"}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body, headers=headers).json() == {"result": "applied"}
    assert client.post(url, json=body, headers=headers).json() == {"result": "duplicate"}

    business_id = uuid.UUID(published_site["business"]["id"])
    prospect = ProspectService(db).for_business(business_id)
    db.refresh(prospect)
    assert prospect.stage.value == "conversation"
    texts_before, emails_before = len(providers.sms.outbox), len(providers.email.outbox)
    tick(db, settings, hours=50)
    tick(db, settings, hours=50.1)
    assert "As promised on our call" in providers.sms.outbox[-1][1] and len(providers.sms.outbox) == texts_before + 1
    assert providers.email.outbox[-1].subject == "Santos Plumbing Services: the link to your free website"
    assert len(providers.email.outbox) == emails_before + 1
    assert steps(db)["call_text"]["status"] == steps(db)["call_email"]["status"] == "sent"


def test_not_interested_callback_and_do_not_call(client, published_site, settings, db, dialer):
    contact = queue_call(db, settings, dialer)
    business_id = uuid.UUID(published_site["business"]["id"])
    outcomes = DialerOutcomes(db, settings)

    def event(n: int, outcome: CallOutcome, **extra) -> DialerEvent:
        return DialerEvent(id=f"e{n}", kind="disposition.recorded", external_ref=contact.external_ref,
                           occurred_at=START + timedelta(hours=50 + n), outcome=outcome, **extra)

    assert outcomes.apply(event(1, CallOutcome.NO_ANSWER)) == "applied"
    assert outcomes.apply(event(2, CallOutcome.CALLBACK_REQUESTED, callback_at=START + timedelta(days=3))) == "applied"
    task = db.scalars(select(ProspectTask)).all()[-1]
    assert task.title == "Call back Santos Plumbing Services"

    assert outcomes.apply(event(3, CallOutcome.NOT_INTERESTED)) == "applied"
    prospect = ProspectService(db).for_business(business_id)
    assert prospect.stage.value == "lost" and prospect.cooldown_until is not None

    assert outcomes.apply(event(4, CallOutcome.DO_NOT_CALL)) == "applied"
    db.commit()
    assert SuppressionService(db).is_phone_suppressed("639175550102")
    scrub(db, settings, SuppressionKind.PHONE, "639175550102")  # the queued job: closes the prospect, tells the dialer
    db.refresh(prospect)
    assert prospect.stage.value == "do_not_contact" and dialer.suppressed == ["+639175550102"]
    calls = db.scalars(select(ProspectActivity).where(ProspectActivity.type == "call")).all()
    assert len(calls) == 4 and all(c.source.value == "dialer" for c in calls)


def test_vicidial_reports_results_on_its_dispo_call_url(client, published_site, settings, db, dialer):
    contact = queue_call(db, settings, dialer)
    url = "/api/v1/public/dialer/vicidial"
    params = {"vendor_lead_code": contact.lead_code, "dispo": "SALE", "call_id": "V123", "phone_number": "9175550102"}
    assert client.get(url, params=params | {"token": "wrong"}).status_code == 401
    assert client.get(url, params=params | {"token": "dialer-secret"}).text == "applied"
    assert client.get(url, params=params | {"token": "dialer-secret"}).text == "duplicate"
    assert client.get(url, params=params | {"token": "dialer-secret", "dispo": "ZZTOP", "call_id": "V124"}
                      ).text == "applied"  # an unknown status is still logged
    calls = db.scalars(select(ProspectActivity).where(ProspectActivity.type == "call")
                       .order_by(ProspectActivity.occurred_at)).all()
    assert [c.data.get("outcome") for c in calls] == ["CONNECTED_INTERESTED", None]
    assert vicidial_outcome("aiyes", {"AIYES": "CONNECTED_INTERESTED"}) is CallOutcome.INTERESTED
    assert vicidial_outcome("dnc") is CallOutcome.DO_NOT_CALL and vicidial_outcome("??") is None


def test_a_pulled_feed_is_read_once_from_where_it_stopped(client, published_site, settings, db, dialer):
    contact = queue_call(db, settings, dialer)
    dialer.feed.append(DialerEvent(id="g1", kind="disposition.recorded", external_ref=contact.external_ref,
                                   occurred_at=START + timedelta(hours=50), outcome=CallOutcome.VOICEMAIL))
    assert DialerOutcomes(db, settings).sync()["applied"] == 1
    assert DialerOutcomes(db, settings).sync() == {"applied": 0, "duplicate": 0, "unknown_business": 0, "ignored": 0}
    dialer.feed.append(DialerEvent(id="g2", kind="suppression.added", external_ref=None, phone_e164="+639175550102",
                                   occurred_at=START + timedelta(hours=51)))
    assert DialerOutcomes(db, settings).sync()["applied"] == 1
    assert SuppressionService(db).is_phone_suppressed("639175550102")


def test_the_vicidial_adapter_speaks_the_non_agent_api(settings, monkeypatch):
    seen: list[dict] = []
    answers = iter(["VERSION: 2.14-1|BUILD: 1|", "SUCCESS: add_lead LEAD HAS BEEN ADDED - 9175550102|6666|999|1|8",
                    "ERROR: add_lead DUPLICATE PHONE NUMBER IN LIST - 9175550102|999|1",
                    "ERROR: add_lead USER DOES NOT HAVE PERMISSION TO ADD LEADS TO THE SYSTEM - 6666|0",
                    "ERROR: add_dnc_phone DNC NUMBER ALREADY EXISTS - 6666|9175550102"])

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.url.params))
        return httpx.Response(200, text=next(answers))

    for key, value in {"vicidial_api_url": "https://dialer.example.test/vicidial/non_agent_api.php",
                       "vicidial_user": "apiuser", "vicidial_pass": "apipass", "vicidial_list_id": "1001"}.items():
        monkeypatch.setattr(settings, key, value)
    dialer = VicidialDialer(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    contact = DialerContact(external_ref="gz:business:b1", company_name="Santos Plumbing Services",
                            phone_e164="+639175550102", lead_code="cABCDEFGHIJKLMNOPQRS",
                            dossier={"claimUrl": "https://x.test/start/t", "city": "Angeles"})
    assert dialer.health().connected
    assert dialer.push_batch("b", "list", [contact])[0].status is PushStatus.CREATED
    assert seen[1] == seen[1] | {"function": "add_lead", "phone_number": "9175550102", "phone_code": "63",
                                 "list_id": "1001", "vendor_lead_code": "cABCDEFGHIJKLMNOPQRS", "dnc_check": "Y",
                                 "duplicate_check": "DUPLIST", "add_to_hopper": "Y", "user": "apiuser"}
    assert dialer.push_batch("b", "list", [contact])[0].status is PushStatus.DUPLICATE
    with pytest.raises(DialerError):
        dialer.push_batch("b", "list", [contact])
    dialer.push_suppressions(["+639175550102"], "requested")
    assert seen[4] == seen[4] | {"function": "add_dnc_phone", "phone_number": "9175550102",
                                 "campaign_id": "SYSTEM_INTERNAL"}


def test_the_gumadial_adapter_follows_the_bridge_contract(settings, monkeypatch):
    seen: list[tuple[str, str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        if request.url.path.endswith("/contact-batches"):
            return httpx.Response(200, json={"results": [{"externalRef": "gz:business:b1", "status": "duplicate"}]})
        return httpx.Response(200, json={"nextCursor": "c2", "events": [
            {"id": "d1", "type": "disposition.recorded", "code": "CONNECTED_INTERESTED",
             "externalRef": "gz:business:b1", "capturedEmail": "a@b.ph", "createdAt": "2026-12-20T03:00:00Z"}]})

    monkeypatch.setattr(settings, "gumadial_base_url", "https://gumadial.example.test/")
    monkeypatch.setattr(settings, "gumadial_token", "tok")
    dialer = GumaDialDialer(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    contact = DialerContact(external_ref="gz:business:b1", company_name="Shop", phone_e164="+639175550102",
                            lead_code="c1")
    assert dialer.push_batch("ref", "list", [contact])[0].status is PushStatus.DUPLICATE
    assert seen[0][1] == "/v1/integration/contact-batches" and seen[0][2]["contacts"][0]["phoneE164"] == "+639175550102"
    page = dialer.fetch_outcomes("c1")
    assert page.next_cursor == "c2" and page.events[0].outcome is CallOutcome.INTERESTED
    assert page.events[0].id == "gumadial:d1" and page.events[0].captured_email == "a@b.ph"


def test_staff_can_see_which_dialer_is_connected(client, admin_headers, dialer):
    assert client.get("/api/v1/pipeline/dialer", headers=admin_headers).json() == {
        "provider": "fake", "connected": True, "detail": "ok"}


def test_staff_see_the_outreach_status_and_can_finish_a_task(client, admin_headers, readonly_headers, published_site,
                                                             settings, db, dialer):
    contact = queue_call(db, settings, dialer)
    DialerOutcomes(db, settings).apply(DialerEvent(
        id="cb", kind="disposition.recorded", external_ref=contact.external_ref, occurred_at=START,
        outcome=CallOutcome.CALLBACK_REQUESTED, callback_at=START + timedelta(days=1)))
    db.commit()
    status = client.get("/api/v1/pipeline/status", headers=readonly_headers).json()
    assert status["dialer"] == {"provider": "fake", "connected": True, "detail": "ok"}
    assert status["engine_enabled"] is False and status["call_results_ready"] is True
    assert status["sms_ready"] is False  # http backend but no gateway URL

    task = client.get("/api/v1/pipeline/tasks", headers=readonly_headers).json()[-1]
    assert task["business_name"] == "Santos Plumbing Services" and task["phone"] == "639175550102"
    done = f"/api/v1/pipeline/tasks/{task['id']}/done"
    assert client.post(done, headers=readonly_headers).status_code == 403
    assert client.post(done, headers=admin_headers).json()["done_at"] is not None
    assert all(t["id"] != task["id"] for t in client.get("/api/v1/pipeline/tasks", headers=admin_headers).json())
    timeline = client.get(f"/api/v1/pipeline/prospects/{published_site['business']['id']}",
                          headers=admin_headers).json()["timeline"]
    assert "task_done" in [a["type"] for a in timeline]
    steps_ = client.get("/api/v1/pipeline/playbooks/default-steps", headers=admin_headers).json()
    assert [s["key"] for s in steps_][:2] == ["text", "intro"]
