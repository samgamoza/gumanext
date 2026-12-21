"""The English-market email test: who is enrolled, what may go out, the stop rules and the report.

Nothing here can reach a real mailbox: the email sender is the in-memory test double, and the test itself is off
unless a test switches it on.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.domains.outreach.enums import MessageStatus
from app.domains.sales import ActivityType
from app.models import Business, OutreachMessage, PlaybookEnrollment
from app.services.outbound_engine import OutboundEngine
from app.services.prospect_service import ProspectService
from app.services.providers import providers

# Monday 11 January 2027, noon in New York; and the Saturday before it.
MONDAY = datetime(2027, 1, 11, 17, 0, tzinfo=UTC)
SATURDAY = datetime(2027, 1, 9, 17, 0, tzinfo=UTC)
MAILBOX = {"address": "sam@brand.example", "name": "Sam", "smtp_host": "smtp.brand.example", "daily_cap": 5}


@pytest.fixture
def test_on(settings, monkeypatch):
    """The test switched on, with a named sender and one mailbox; the only thing missing is the rule review."""
    monkeypatch.setattr(settings, "outbound_quiet_hours_start", 0)
    monkeypatch.setattr(settings, "outbound_quiet_hours_end", 0)
    monkeypatch.setattr(settings, "email_test_enabled", True)
    monkeypatch.setattr(settings, "email_test_countries", "US")
    monkeypatch.setattr(settings, "sender_name", "Sam Sender")
    monkeypatch.setattr(settings, "sender_postal_address", "1 Example Street, Springfield, USA")
    monkeypatch.setattr(settings, "email_mailboxes", json.dumps([MAILBOX]))
    return settings


def review_us_email(client, admin_headers) -> None:
    for subject in ("company", "sole_trader"):
        done = client.put(f"/api/v1/compliance/contact-rules/US/email/{subject}",
                          json={"rule": "allowed", "note": "Checked with counsel"}, headers=admin_headers)
        assert done.status_code == 200, done.text


def make_us(db, site: dict) -> Business:
    business = db.get(Business, uuid.UUID(site["business"]["id"]))
    business.country, business.sole_trader = "US", False
    db.commit()
    return business


def another_site(client, admin_headers, db, name: str, email: str) -> Business:
    created = client.post("/api/v1/businesses", json={"name": name, "city": "Austin", "province": "Texas",
                                                      "phone": "0917 555 0111", "email": email},
                          headers=admin_headers).json()
    site = client.post("/api/v1/websites/generate", json={"business_id": created["id"], "publish": True},
                       headers=admin_headers)
    assert site.status_code == 201, site.text
    return make_us(db, {"business": created})


def tick(db, settings, base: datetime = MONDAY, hours: float = 0) -> dict[str, int]:
    db.expire_all()
    return OutboundEngine(db, settings, now=base + timedelta(hours=hours)).tick()


def enrollments(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(PlaybookEnrollment)) or 0


def test_the_test_does_not_exist_while_it_is_off(client, admin_headers, published_site, settings, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    before = len(providers.email.outbox)
    stats = tick(db, settings)
    assert stats["sent"] == 0 and len(providers.email.outbox) == before  # no sender named: held, as before
    assert client.get("/api/v1/pipeline/email-test", headers=admin_headers).json()["enrolled"] == 0
    assert "English email test" not in [p["name"] for p in
                                         client.get("/api/v1/pipeline/playbooks", headers=admin_headers).json()]


def test_an_unreviewed_country_enrolls_nobody_and_the_everyday_playbook_leaves_it_alone(
        client, published_site, test_on, db):
    make_us(db, published_site)
    before = len(providers.email.outbox)
    assert tick(db, test_on)["enrolled"] == 0
    assert enrollments(db) == 0 and len(providers.email.outbox) == before


def test_the_email_is_held_until_the_sender_is_named(client, admin_headers, published_site, test_on, monkeypatch, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    monkeypatch.setattr(test_on, "sender_postal_address", "")
    before = len(providers.email.outbox)
    stats = tick(db, test_on)
    assert stats["enrolled"] == 1 and stats["sent"] == 0 and stats["held_no_sender"] >= 1
    assert len(providers.email.outbox) == before
    monkeypatch.setattr(test_on, "sender_postal_address", "1 Example Street, Springfield, USA")
    assert tick(db, test_on, hours=1)["sent"] == 1  # nothing was lost by waiting


def test_the_test_refuses_to_use_the_single_smtp_account(client, admin_headers, published_site, test_on,
                                                         monkeypatch, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    monkeypatch.setattr(test_on, "email_mailboxes", "")
    before = len(providers.email.outbox)
    stats = tick(db, test_on)
    assert stats["sent"] == 0 and stats["held_no_sender"] >= 1 and len(providers.email.outbox) == before


def test_the_first_email_names_the_sender_has_no_tracker_and_offers_one_click_unsubscribe(
        client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    stats = tick(db, test_on)
    assert stats["enrolled"] == 1 and stats["sent"] == 1
    mail = providers.email.outbox[-1]
    assert mail.subject == "A website for Santos Plumbing Services is ready"
    assert "Sam Sender, GumaNext" in mail.text and "1 Example Street, Springfield, USA" in mail.text
    assert "Unsubscribe (we will not write again): http" in mail.text
    assert "/public/outreach/open/" not in (mail.html or "")  # no open pixel for a business abroad
    assert mail.mailbox is not None and mail.mailbox.address == MAILBOX["address"]
    assert mail.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert mail.headers["List-Unsubscribe"].startswith("<http") and "/unsubscribe/" in mail.headers["List-Unsubscribe"]
    sent = db.scalar(select(OutreachMessage))
    assert sent.sent_from == MAILBOX["address"] and sent.status is MessageStatus.SENT


def test_the_one_click_link_unsubscribes_and_stops_the_reminder(client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    token = db.scalar(select(OutreachMessage.tracking_token))
    assert client.post(f"/api/v1/public/outreach/unsubscribe/{token}").json() == {"unsubscribed": True}
    assert client.post("/api/v1/public/outreach/unsubscribe/nope").status_code == 404
    before = len(providers.email.outbox)
    tick(db, test_on, hours=97)
    assert len(providers.email.outbox) == before


def test_the_reminder_goes_four_days_later_unless_they_clicked(client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    assert tick(db, test_on, hours=90)["sent"] == 0
    assert tick(db, test_on, hours=97)["sent"] == 1
    assert providers.email.outbox[-1].subject == "Your draft website for Santos Plumbing Services"


def test_a_click_cancels_the_reminder(client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    business_id = uuid.UUID(published_site["business"]["id"])
    ProspectService(db).record(business_id, ActivityType.LINK_CLICKED, occurred_at=MONDAY + timedelta(hours=2))
    db.commit()
    assert tick(db, test_on, hours=97)["sent"] == 0


def test_nothing_goes_out_at_the_weekend_in_the_business_own_time(client, admin_headers, published_site,
                                                                   test_on, db):
    business = make_us(db, published_site)
    business.province = "New York"
    db.commit()
    review_us_email(client, admin_headers)
    stats = tick(db, test_on, base=SATURDAY)
    assert stats["sent"] == 0 and stats["held_weekend"] >= 1
    assert tick(db, test_on, base=MONDAY)["sent"] == 1


def test_a_mailbox_stops_at_its_daily_cap_and_carries_on_tomorrow(client, admin_headers, published_site, test_on,
                                                                   monkeypatch, db):
    monkeypatch.setattr(test_on, "email_mailboxes", json.dumps([{**MAILBOX, "daily_cap": 1}]))
    make_us(db, published_site)
    another_site(client, admin_headers, db, "Lone Star Plumbing", "lonestar@gmail.com")
    review_us_email(client, admin_headers)
    first = tick(db, test_on)
    assert first["enrolled"] == 2 and first["sent"] == 1 and first["waiting_for_mailbox"] >= 1
    assert tick(db, test_on, hours=1)["sent"] == 0  # same day: the mailbox is full
    assert tick(db, test_on, hours=24)["sent"] == 1  # tomorrow: the other business


def test_a_mailbox_warms_up_before_it_may_send(client, admin_headers, published_site, test_on, monkeypatch, db):
    monkeypatch.setattr(test_on, "email_mailboxes", json.dumps([{**MAILBOX, "warmup_start": "2027-01-18"}]))
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    stats = tick(db, test_on)  # a week before the mailbox's first day
    assert stats["sent"] == 0 and stats["waiting_for_mailbox"] >= 1


def test_high_bounces_pause_the_whole_test(client, admin_headers, published_site, test_on, monkeypatch, db):
    monkeypatch.setattr(test_on, "email_test_min_sample", 1)
    monkeypatch.setattr(test_on, "email_test_max_bounce_rate", 0.5)
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    assert tick(db, test_on)["sent"] == 1
    message = db.scalar(select(OutreachMessage))
    message.feedback = "bounced"
    db.commit()
    another_site(client, admin_headers, db, "Lone Star Plumbing", "lonestar@gmail.com")
    before = len(providers.email.outbox)
    stats = tick(db, test_on, hours=1)
    assert stats["paused_unhealthy"] >= 1 and stats["sent"] == 0 and len(providers.email.outbox) == before
    report = client.get("/api/v1/pipeline/email-test", headers=admin_headers).json()
    assert report["health"]["ok"] is False and "bounced" in report["health"]["reason"]


def test_a_few_bounces_in_a_small_pilot_do_not_stop_it(client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    db.scalar(select(OutreachMessage)).feedback = "bounced"
    db.commit()
    report = client.get("/api/v1/pipeline/email-test", headers=admin_headers).json()
    assert report["health"]["ok"] is True and report["health"]["bounced"] == 1  # under the 100-email minimum


def test_the_cohort_can_be_limited_to_some_industries(client, admin_headers, published_site, test_on, monkeypatch, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    monkeypatch.setattr(test_on, "email_test_industries", "restaurant")
    assert tick(db, test_on)["enrolled"] == 0
    monkeypatch.setattr(test_on, "email_test_industries", "")
    assert tick(db, test_on)["enrolled"] == 1


def test_the_test_never_enrolls_more_than_its_total(client, admin_headers, published_site, test_on, monkeypatch, db):
    monkeypatch.setattr(test_on, "email_test_total_limit", 1)
    make_us(db, published_site)
    another_site(client, admin_headers, db, "Lone Star Plumbing", "lonestar@gmail.com")
    review_us_email(client, admin_headers)
    assert tick(db, test_on)["enrolled"] == 1
    assert tick(db, test_on, hours=48)["enrolled"] == 0


def test_philippine_businesses_are_untouched_by_the_test(client, published_site, test_on, db):
    stats = tick(db, test_on)
    assert stats["enrolled"] == 1  # the everyday playbook, as before
    assert providers.email.outbox[-1].mailbox is None and providers.email.outbox[-1].headers
    assert "Sam Sender" not in providers.email.outbox[-1].text


def test_the_report_counts_by_step_country_and_category(client, admin_headers, published_site, test_on, db):
    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    token = db.scalar(select(OutreachMessage.tracking_token))
    client.get(f"/api/v1/public/outreach/click/{token}", follow_redirects=False)
    report = client.get("/api/v1/pipeline/email-test", headers=admin_headers).json()
    assert report["enrolled"] == 1 and report["countries"] == ["US"]
    assert report["totals"]["sent"] == 1 and report["totals"]["clicked"] == 1 and report["totals"]["paid"] == 0
    assert [(s["step"], s["sent"]) for s in report["by_step"]] == [("first", 1), ("reminder", 0)]
    assert report["by_country"][0]["country"] == "US" and report["by_country"][0]["sent"] == 1
    assert len(report["by_category"]) == 1
    assert report["mailboxes"][0]["address"] == MAILBOX["address"]


def test_the_report_is_for_staff_only(client):
    assert client.get("/api/v1/pipeline/email-test").status_code in (401, 403)


class FakeReader:
    def __init__(self, raw: list[bytes]) -> None:
        self.raw, self.asked = raw, []

    def fetch_unseen(self, mailbox) -> list[bytes]:
        self.asked.append(mailbox.address)
        return self.raw


def dsn_for(address: str) -> bytes:
    return (f"From: MAILER-DAEMON@mx.example\nTo: {MAILBOX['address']}\n"
            "Subject: Delivery Status Notification (Failure)\n"
            "MIME-Version: 1.0\nContent-Type: multipart/report; report-type=delivery-status; boundary=\"b1\"\n\n"
            "--b1\nContent-Type: text/plain\n\nNot found.\n--b1\nContent-Type: message/delivery-status\n\n"
            f"Reporting-MTA: dns; mx.example\n\nFinal-Recipient: rfc822; {address}\nAction: failed\n"
            "Status: 5.1.1\n\n--b1--\n").encode()


def test_a_bounce_in_the_mailbox_blocks_the_address_marks_the_email_and_stops_the_reminder(
        client, admin_headers, published_site, test_on, monkeypatch, db):
    from app.services.bounce_intake import BounceIntake
    from app.services.suppression_service import SuppressionService

    make_us(db, published_site)
    review_us_email(client, admin_headers)
    tick(db, test_on)
    monkeypatch.setattr(test_on, "email_mailboxes", json.dumps([{**MAILBOX, "imap_host": "imap.brand.example"}]))
    reader = FakeReader([dsn_for("Santos.Plumbing@gmail.com"), b"not a report"])
    stats = BounceIntake(db, test_on, now=MONDAY, reader=reader).run()
    assert stats["read"] == 2 and stats["bounced"] == 1 and reader.asked == [MAILBOX["address"]]
    db.expire_all()
    message = db.scalar(select(OutreachMessage))
    assert message.feedback == "bounced" and message.feedback_at is not None
    assert SuppressionService(db).is_suppressed("santos.plumbing@gmail.com")
    before = len(providers.email.outbox)
    assert tick(db, test_on, hours=97)["sent"] == 0 and len(providers.email.outbox) == before
    report = client.get("/api/v1/pipeline/email-test", headers=admin_headers).json()
    assert report["totals"]["bounced"] == 1 and report["by_step"][0]["bounced"] == 1


def test_a_mailbox_that_cannot_be_read_does_not_stop_the_others(client, test_on, monkeypatch, db):
    from app.services.bounce_intake import BounceIntake

    class Broken:
        def fetch_unseen(self, mailbox):
            raise OSError("connection refused")

    monkeypatch.setattr(test_on, "email_mailboxes", json.dumps([{**MAILBOX, "imap_host": "imap.brand.example"}]))
    assert BounceIntake(db, test_on, reader=Broken()).run()["errors"] == 1
