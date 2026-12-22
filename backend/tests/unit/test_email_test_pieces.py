"""Pure pieces of the email test: mailbox warm-up, bounce and complaint reports, the test playbook."""

from __future__ import annotations

from datetime import date

import pytest

from app.core.config import Mailbox
from app.domains.outreach.sequence import FOREIGN_FOOTER, render_message
from app.domains.sales.playbooks import EMAIL_TEST_PLAYBOOK, PlaybookError, validate_steps
from app.services.bounce_intake import Feedback, parse_feedback
from app.services.mailboxes import cap_today


def box(**kw) -> Mailbox:
    return Mailbox(address="sam@brand.example", smtp_host="smtp.brand.example", **kw)


def test_a_mailbox_without_a_warmup_date_sends_its_full_cap():
    assert cap_today(box(daily_cap=40), date(2027, 1, 11)) == 40


def test_a_warming_mailbox_starts_at_four_and_grows_by_two_a_day_up_to_its_cap():
    start = date(2027, 1, 18)
    mailbox = box(daily_cap=40, warmup_start=start)
    assert cap_today(mailbox, date(2027, 1, 17)) == 0  # not started
    assert [cap_today(mailbox, date(2027, 1, 18 + d)) for d in (0, 1, 2, 10)] == [4, 6, 8, 24]
    assert cap_today(mailbox, date(2027, 3, 1)) == 40  # warmed up


DSN = b"""From: MAILER-DAEMON@mx.example
To: sam@brand.example
Subject: Delivery Status Notification (Failure)
MIME-Version: 1.0
Content-Type: multipart/report; report-type=delivery-status; boundary="b1"

--b1
Content-Type: text/plain

The address was not found.
--b1
Content-Type: message/delivery-status

Reporting-MTA: dns; mx.example

Final-Recipient: rfc822; Gone@Example.com
Action: failed
Status: 5.1.1
Diagnostic-Code: smtp; 550 5.1.1 user unknown

--b1--
"""

DELAYED = DSN.replace(b"Action: failed", b"Action: delayed").replace(b"Status: 5.1.1", b"Status: 4.4.1")
SOFT_FAIL = DSN.replace(b"Status: 5.1.1", b"Status: 4.2.2")

ARF = b"""From: abuse@isp.example
To: sam@brand.example
Subject: Abuse report
MIME-Version: 1.0
Content-Type: multipart/report; report-type=feedback-report; boundary="b2"

--b2
Content-Type: text/plain

This is an abuse report.
--b2
Content-Type: message/feedback-report

Feedback-Type: abuse
Version: 1
Original-Rcpt-To: owner@example.com

--b2
Content-Type: message/rfc822

From: sam@brand.example
To: owner@example.com
Subject: A website is ready

body
--b2--
"""


def test_a_permanent_failure_is_a_hard_bounce():
    found = parse_feedback(DSN)
    assert found == Feedback("bounced", "gone@example.com", "5.1.1 smtp; 550 5.1.1 user unknown")


def test_a_temporary_failure_or_delay_is_not_a_bounce():
    assert parse_feedback(DELAYED) is None
    assert parse_feedback(SOFT_FAIL) is None


def test_a_spam_report_is_a_complaint():
    assert parse_feedback(ARF) == Feedback("complaint", "owner@example.com", "abuse")


def test_a_reply_or_anything_else_is_ignored():
    reply = b"From: owner@example.com\nTo: sam@brand.example\nSubject: Re: A website is ready\n\nNo thanks.\n"
    assert parse_feedback(reply) is None
    assert parse_feedback(b"") is None


def test_the_test_playbook_is_valid_and_has_two_emails_and_nothing_else():
    steps = validate_steps(EMAIL_TEST_PLAYBOOK["steps"])
    assert [(s["key"], s["channel"]) for s in steps] == [("first", "email"), ("reminder", "email")]
    assert steps[1]["when"] == "not_opened" and steps[1]["ref"] == "first" and steps[1]["hours"] == 96


def test_the_playbook_validator_still_refuses_unknown_variables():
    bad = [{**EMAIL_TEST_PLAYBOOK["steps"][0], "body": "Hi {{ owner_name }}"}]
    with pytest.raises(PlaybookError):
        validate_steps(bad)


def test_the_foreign_footer_names_the_sender_gives_a_postal_address_and_a_way_out():
    _, body = render_message("S", "Hello", {
        "brand": "GumaNext", "sender_name": "Sam Sender", "postal_address": "1 Example Street, Springfield, USA",
        "business_name": "Acme Plumbing", "unsubscribe_url": "https://x.example/u/1"}, footer=FOREIGN_FOOTER)
    assert "Sam Sender, GumaNext" in body and "1 Example Street, Springfield, USA" in body
    assert "Unsubscribe (we will not write again): https://x.example/u/1" in body


def test_the_site_writer_is_told_which_country_the_business_is_in():
    from app.agents.content_agent import PROMPT_VERSION, _facts, system_prompt
    from app.domains.website_factory.content import ContentContext

    assert "in the United States" in system_prompt("US") and "American spelling" in system_prompt("US")
    assert "in New Zealand" in system_prompt("NZ") and "British spelling" in system_prompt("NZ")
    assert "in the Philippines" in system_prompt(None)  # the home country when nothing is known
    assert "Philippines" not in system_prompt("US")
    assert PROMPT_VERSION == "content-v3"  # cached copy written for another country is not reused
    ctx = ContentContext(name="Acme", industry="plumbing", city="Austin", province="Texas", address=None, phone=None,
                         email=None, facebook=None, services=[], target_audience=None, brand_tone=None, country="US")
    assert _facts(ctx)["country"] == "United States"


def test_structured_data_uses_the_business_country():
    from app.domains.seo.generator import SeoInput, generate_seo

    def seo(country: str) -> dict:
        return generate_seo(SeoInput(name="Acme", industry="plumbing", city="Austin", province="Texas", address=None,
                                     phone=None, email=None, facebook=None, services=[], keywords=[],
                                     local_keywords=[], site_url="https://acme.example", country=country))

    assert "\"addressCountry\": \"US\"" in json_of(seo("US")) and "\"addressCountry\": \"PH\"" in json_of(seo("PH"))


def json_of(value: object) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)
