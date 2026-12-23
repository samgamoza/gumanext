"""Outbound playbooks (A2): behaviour-driven, multi-channel follow-up, as pure rules.

A playbook is a list of steps. Each step is a rule that fires **at most once** per enrolled prospect, when its
trigger (`when`) has happened and its delay (`hours`) has passed:

| when                  | delay counts from   | fires if                      | skipped if                 |
|-----------------------|---------------------|-------------------------------|----------------------------|
| `enrolled`            | enrollment          | always                        | —                          |
| `not_opened` (`ref`)  | step `ref` was sent | no open, click or claim start | engaged; ref not sent      |
| `clicked_not_claimed` | first click         | no claim started since        | a claim was started        |
| `claim_abandoned`     | first claim start   | not claimed yet               | —                          |
| `no_engagement`       | enrollment          | no open, click or claim start | engaged; score too low     |
| `call_interested`     | the call            | a call ended "interested"     | —                          |

Channels: `sms` (a text to a mobile number; skipped when no SMS gateway is configured, or the number is a landline
or opted out. Texts have no open tracking, so `not_opened` on a text means "no click or claim start");
`email`; `ai_call` (hands the prospect to the dialer, whose AI agents place the call: skipped when no dialer is
connected; its optional `script` briefs the agent); `call_task` (creates a task for a person; not a touch).
A `call_interested` step is something the owner asked for on the call, so it is not held back by quiet hours or
the weekly cap. Guardrails (quiet hours, weekly touch cap)
defer a step, never skip it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.domains.compliance.contact_rules import mentions_ai
from app.domains.outreach.sequence import MESSAGE_VARIABLES, check_template

TASK_VARIABLES = frozenset({"brand", "business_name", "city"})  # what a call task's title is rendered with
WHEN = ("enrolled", "not_opened", "clicked_not_claimed", "claim_abandoned", "no_engagement", "call_interested")
CHANNELS = ("email", "sms", "ai_call", "call_task")
TOUCH_CHANNELS = ("email", "sms")  # what counts toward the weekly cap and quiet hours
PH_TIME = timezone(timedelta(hours=8))
# A failed email is retried (`outreach.sequence.EMAIL_RETRY_AFTER`). Until its attempts run out its step is
# recorded as "retrying", which is not an outcome: steps that refer to it wait.

# The default onboarding playbook. Wording follows owner-triggered publishing: "ready", never "live".
DEFAULT_PLAYBOOK: dict[str, Any] = {
    "name": "Claim your website",
    "max_days": 21,
    "steps": [
        # Phone first: most businesses without a website are listed with a mobile number and no email.
        {"key": "text", "channel": "sms", "when": "enrolled", "hours": 0,
         # {{ site_pitch }} reads "a free website for your business", or says the site answers the owner's customers
         # once that is true (outreach.sequence.pitch_variables).
         "body": ("Hi {{ business_name }}! We made {{ site_pitch }}. See it and claim it: "
                  "{{ claim_url }} Reply STOP to opt out. -{{ brand }}")},
        {"key": "intro", "channel": "email", "when": "enrolled", "hours": 0,
         "subject": "Your website is ready, {{ business_name }}",
         "body": ("Hi {{ business_name }},\n\nYour website is ready. We built it from your public business "
                  "listing, and it's yours to claim for free.{% if assistant_line %} {{ assistant_line }}{% endif %}"
                  "\n\nSee it and claim it here:\n{{ claim_url }}\n\n"
                  "It takes about a minute.\n\nRegards,\n{{ brand }}")},
        {"key": "resend", "channel": "email", "when": "not_opened", "ref": "intro", "hours": 48,
         "subject": "{{ business_name }}: your free website is waiting",
         "body": ("Hi {{ business_name }},\n\nWe made you a website, and it's free to claim. Here it is again:\n\n"
                  "{{ claim_url }}\n\nRegards,\n{{ brand }}")},
        {"key": "waiting", "channel": "email", "when": "clicked_not_claimed", "hours": 24,
         "subject": "Your website is still waiting for you",
         "body": ("Hi {{ business_name }},\n\nYou had a look at your website but haven't claimed it yet. It's free, it "
                  "takes about a minute, and you can change anything afterwards.\n\n{{ claim_url }}\n\n"
                  "Regards,\n{{ brand }}")},
        {"key": "almost", "channel": "email", "when": "claim_abandoned", "hours": 2,
         "subject": "Almost done: finish claiming your website",
         "body": ("Hi {{ business_name }},\n\nYou started claiming your website but didn't finish. "
                  "You can pick it up here:\n\n"
                  "{{ claim_url }}\n\nIf something didn't work, just reply to this email.\n\nRegards,\n{{ brand }}")},
        {"key": "text_again", "channel": "sms", "when": "not_opened", "ref": "text", "hours": 72,
         "body": ("{{ business_name }}: your free website is still waiting. Claim it here: {{ claim_url }} "
                  "Reply STOP to opt out. -{{ brand }}")},
        # No reaction to the text or the emails after two days: an AI agent calls (needs a dialer).
        {"key": "ai_call", "channel": "ai_call", "when": "no_engagement", "hours": 48,
         "script": ("Say at the start that you are an AI assistant calling for {{ brand }}, and offer a call back from "
                    "a person instead. You are calling {{ business_name }} in {{ city }}. We made them a free website "
                    "from their public listing. Ask for the owner, say it is ready and free to claim, and offer "
                    "to send the link by text or email. If they give an email address, record it. If they ask "
                    "not to be called, mark do not call.")},
        {"key": "call", "channel": "call_task", "when": "no_engagement", "hours": 72, "min_score": 70,
         "title": "Call {{ business_name }} about their free website"},
        # They said yes on the call: send the link at once, by text and (if they gave an address) by email.
        {"key": "call_text", "channel": "sms", "when": "call_interested", "hours": 0,
         "body": ("Hi {{ business_name }}! As promised on our call, here is your free website: {{ claim_url }} "
                  "Reply STOP to opt out. -{{ brand }}")},
        {"key": "call_email", "channel": "email", "when": "call_interested", "hours": 0,
         "subject": "{{ business_name }}: the link to your free website",
         "body": ("Hi {{ business_name }},\n\nThank you for taking our call. Here is your website, ready to "
                  "claim for free:\n\n{{ claim_url }}\n\nRegards,\n{{ brand }}")},
    ],
}


# The English-market email test (founder/email-test-plan.md): two plain emails, no texts, no calls. The footer
# (sender, postal address, unsubscribe) is added to each email; the day-4 email goes to those who haven't claimed.
EMAIL_TEST_PLAYBOOK: dict[str, Any] = {
    "name": "English email test",
    "max_days": 10,
    "steps": [
        {"key": "first", "channel": "email", "when": "enrolled", "hours": 0,
         "subject": "A website for {{ business_name }} is ready",
         "body": ("Hi {{ business_name }} team,\n\nI'm {{ sender_name }} at {{ brand }}. We found {{ business_name }} "
                  "in public business listings and saw it has no website, so we built a draft from that public "
                  "information.{% if assistant_line %} {{ assistant_line }}{% endif %}\n\nIt's private. Only people "
                  "with this link can see it, and nothing is published "
                  "unless you claim it.\nSee your draft: {{ claim_url }}\n\nClaiming is free. If this isn't for "
                  "you, ignore this email or use the unsubscribe link below and we won't write again.")},
        {"key": "reminder", "channel": "email", "when": "not_opened", "ref": "first", "hours": 96,
         "subject": "Your draft website for {{ business_name }}",
         "body": ("Hi, a quick reminder: your draft is still waiting at {{ claim_url }}. It's free to claim, and you "
                  "can change anything afterwards. If it's not useful, just unsubscribe below and that's the last "
                  "you'll hear from us.")},
    ],
}


class PlaybookError(ValueError):
    pass


def validate_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys: set[str] = set()
    for step in steps:
        key, channel, when = step.get("key"), step.get("channel"), step.get("when")
        if not key or key in keys:
            raise PlaybookError(f"each step needs a unique key (got {key!r})")
        if channel not in CHANNELS:
            raise PlaybookError(f"step {key}: channel must be one of {', '.join(CHANNELS)}")
        if when not in WHEN:
            raise PlaybookError(f"step {key}: when must be one of {', '.join(WHEN)}")
        if not isinstance(step.get("hours", 0), int | float) or step.get("hours", 0) < 0:
            raise PlaybookError(f"step {key}: hours must be a non-negative number")
        if when == "not_opened" and step.get("ref") not in keys:
            raise PlaybookError(f"step {key}: not_opened needs ref to an earlier step")
        if channel == "sms" and "stop" not in str(step.get("body") or "").lower():
            raise PlaybookError(f"step {key}: a text must say how to opt out (for example: Reply STOP to opt out)")
        if channel in ("email", "sms") and not step.get("body"):
            raise PlaybookError(f"step {key}: a message step needs a body")
        if channel == "email" and not step.get("subject"):
            raise PlaybookError(f"step {key}: an email step needs a subject")
        if channel == "call_task" and not step.get("title"):
            raise PlaybookError(f"step {key}: a call task needs a title")
        if channel == "ai_call" and not mentions_ai(str(step.get("script") or "")):
            raise PlaybookError(f"step {key}: an AI call script must tell the agent to say it is an AI assistant "
                                "at the start of the call (the dialer adds this line anyway)")
        # A template that cannot render would fail for every prospect at send time: refuse it here instead.
        fields = {"call_task": (("title", TASK_VARIABLES),), "sms": (("body", MESSAGE_VARIABLES),),
                  "ai_call": (("script", TASK_VARIABLES),)}.get(
            channel, (("subject", MESSAGE_VARIABLES), ("body", MESSAGE_VARIABLES)))
        for field, allowed in fields:
            if step.get(field) is None:
                continue
            try:
                check_template(step[field], allowed)
            except ValueError as exc:
                raise PlaybookError(f"step {key}: {field}: {exc}") from exc
        keys.add(key)
    return steps


@dataclass(frozen=True)
class Facts:
    """What has happened to one enrolled prospect, as the rules need it."""

    now: datetime
    enrolled_at: datetime
    done: dict[str, dict[str, Any]]  # step key -> {"status": "sent"|"skipped"|"failed"|"retrying", "at": iso, ...}
    opened_refs: frozenset[str]  # keys of sent email steps whose message was opened
    first_click_at: datetime | None
    first_claim_start_at: datetime | None
    engaged: bool  # any open, click, claim start or interested call since enrollment
    score: int | None
    interested_call_at: datetime | None = None  # the first call since enrollment that ended "interested"


@dataclass(frozen=True)
class Decision:
    action: str  # "fire" | "skip" | "wait"
    reason: str = ""


def decide(step: dict[str, Any], facts: Facts) -> Decision:
    when, delay = step["when"], timedelta(hours=float(step.get("hours", 0)))

    def due(anchor: datetime | None) -> bool:
        return anchor is not None and facts.now >= anchor + delay

    if when == "enrolled":
        return Decision("fire") if due(facts.enrolled_at) else Decision("wait")
    if when == "not_opened":
        ref = facts.done.get(step["ref"])
        if ref is None or ref.get("status") == "retrying":
            return Decision("wait")
        if ref.get("status") != "sent":
            return Decision("skip", f"{step['ref']} was not sent")
        if not due(datetime.fromisoformat(ref["at"])):
            return Decision("wait")
        if step["ref"] in facts.opened_refs:
            return Decision("skip", "opened")
        # A click or claim start shows they read it even when the open pixel was blocked (images off).
        return Decision("skip", "engaged") if facts.engaged else Decision("fire")
    if when == "clicked_not_claimed":
        if not due(facts.first_click_at):
            return Decision("wait")
        return Decision("skip", "claim started") if facts.first_claim_start_at else Decision("fire")
    if when == "call_interested":
        return Decision("fire") if due(facts.interested_call_at) else Decision("wait")
    if when == "claim_abandoned":
        return Decision("fire") if due(facts.first_claim_start_at) else Decision("wait")
    # no_engagement
    if facts.engaged:
        return Decision("skip", "engaged")
    if not due(facts.enrolled_at):
        return Decision("wait")
    if step.get("min_score") is not None and (facts.score or 0) < step["min_score"]:
        return Decision("skip", "score below threshold")
    return Decision("fire")


def in_quiet_hours(now: datetime, start_hour: int, end_hour: int, tz: str | None = None) -> bool:
    """Quiet hours in the business's local time (`tz`, an IANA name; Philippine time when not given). The
    window may wrap midnight (e.g. 20 → 8)."""
    hour = now.astimezone(ZoneInfo(tz) if tz else PH_TIME).hour
    if start_hour == end_hour:
        return False
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour
