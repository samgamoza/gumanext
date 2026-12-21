"""Outbound engine (A2): enroll ready prospects in playbooks and run their follow-ups, unattended.

One pass (`tick`) runs as a queued job about once a minute while `OUTBOUND_ENGINE_ENABLED` is on (single flight via
its dedupe key), or on demand from the admin API / CLI. Each pass:

1. **Enrolls** ready prospects (best priority score first) up to the daily enrollment cap. Eligible: ready
   (`ProspectService.ready_query`), an unclaimed site that is live (earlier flow) or a private draft, and no
   manual campaign has messages queued for them. A draft's emails carry a fresh private claim link (A7,
   `claim_link_service`).
2. **Advances** every active enrollment: stops it when the prospect converted or closed, completes it when every
   step fired or was skipped or its time ran out, otherwise applies the step rules (`domains/sales/playbooks.py`).

Guardrails: quiet hours and the weekly touch cap defer a message (it goes out on a later pass); at most one message
per prospect per pass; suppression is checked again at send time; a channel the prospect can't be reached on skips
its step. `ai_call` steps hand the prospect to the dialer (`DIALER_PROVIDER`), whose AI agents place the call
within the dialer's own calling hours and pacing; the result comes back through `services/dialer_outcomes.py`.
Texts need an SMS gateway (`SMS_BACKEND=http`) and a mobile number that has not opted out; without a gateway their
steps are skipped. Every email, text or call is an outreach message of the playbook's campaign, so tracking,
unsubscribe, the C1 timeline and stage moves all work unchanged.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Settings
from app.domains.compliance.contact_rules import ContactChannel
from app.domains.dialer import CallOutcome
from app.domains.geo.countries import country_or_home
from app.domains.geo.regions import zones_for
from app.domains.outreach.enums import CampaignStatus, MessageStatus, OutreachChannel, OutreachEventType
from app.domains.outreach.sequence import EMAIL_RETRY_AFTER, render_message
from app.domains.sales import CLOSED_STAGES, CONVERTED_STAGES, ActivityType
from app.domains.sales.playbooks import DEFAULT_PLAYBOOK, EMAIL_TEST_PLAYBOOK, Facts, decide, in_quiet_hours
from app.domains.website_factory.enums import WebsiteStatus
from app.models import (
    Business,
    DraftPreview,
    OutreachCampaign,
    OutreachEvent,
    OutreachMessage,
    Playbook,
    PlaybookEnrollment,
    Prospect,
    ProspectActivity,
    ProspectTask,
    Website,
)
from app.models.sales import EnrollmentStatus
from app.services.claim_service import CLAIMABLE_DRAFT_STATES
from app.services.contact_policy_service import PLAYBOOK_CHANNELS, ContactPolicyService
from app.services.email_test import EMAIL_TEST_NAME, EmailTest, Health
from app.services.lead_compiler import day_start
from app.services.outreach_service import OutreachService
from app.services.prospect_service import ProspectService
from app.services.providers import providers

logger = logging.getLogger("gumanext.outbound")
TOUCH_TYPES = (ActivityType.EMAIL_SENT, ActivityType.SMS_SENT)  # calls are paced by the dialer, not this cap


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _is_weekend(now: datetime, zone: str) -> bool:
    return now.astimezone(ZoneInfo(zone)).weekday() >= 5


class OutboundEngine:
    def __init__(self, db: Session, settings: Settings, now: datetime | None = None) -> None:
        self.db = db
        self.settings = settings
        self.now = now or datetime.now(UTC)
        self.outreach = OutreachService(db, settings)
        self.policy = ContactPolicyService(db)
        self.stats: dict[str, int] = {"enrolled": 0, "sent": 0, "failed": 0, "skipped": 0, "deferred": 0,
                                      "tasks": 0, "stopped": 0, "completed": 0, "errors": 0,
                                      "held_for_consent": 0, "held_no_sender": 0, "held_weekend": 0,
                                      "paused_unhealthy": 0, "waiting_for_mailbox": 0}
        self._health: Health | None = None

    # --- Playbooks ---------------------------------------------------------------------------------
    def ensure_default_playbook(self) -> Playbook:
        playbook = self.db.scalar(select(Playbook).where(Playbook.name == DEFAULT_PLAYBOOK["name"]))
        if playbook is not None:
            return playbook
        campaign = OutreachCampaign(name=f"Playbook: {DEFAULT_PLAYBOOK['name']}", channel=OutreachChannel.EMAIL,
                                    status=CampaignStatus.ACTIVE, sequence=[],
                                    target_filter={"playbook": DEFAULT_PLAYBOOK["name"]})
        self.db.add(campaign)
        self.db.flush()
        playbook = Playbook(name=DEFAULT_PLAYBOOK["name"], steps=DEFAULT_PLAYBOOK["steps"],
                            max_days=DEFAULT_PLAYBOOK["max_days"], campaign_id=campaign.id)
        self.db.add(playbook)
        self.db.flush()
        return playbook

    def ensure_email_test_playbook(self) -> Playbook | None:
        """The English-market email test's playbook; made only once the test is switched on."""
        playbook = self.db.scalar(select(Playbook).where(Playbook.name == EMAIL_TEST_NAME))
        if playbook is not None or not self.settings.email_test_enabled:
            return playbook
        campaign = OutreachCampaign(name=f"Playbook: {EMAIL_TEST_NAME}", channel=OutreachChannel.EMAIL,
                                    status=CampaignStatus.ACTIVE, sequence=[],
                                    target_filter={"playbook": EMAIL_TEST_NAME, "test": True})
        self.db.add(campaign)
        self.db.flush()
        playbook = Playbook(name=EMAIL_TEST_NAME, steps=EMAIL_TEST_PLAYBOOK["steps"],
                            max_days=EMAIL_TEST_PLAYBOOK["max_days"], campaign_id=campaign.id)
        self.db.add(playbook)
        self.db.flush()
        return playbook

    def _test_health(self) -> Health:
        if self._health is None:
            self._health = EmailTest(self.db, self.settings, self.now).health()
        return self._health

    # --- One pass ----------------------------------------------------------------------------------
    def tick(self) -> dict[str, int]:
        playbook = self.ensure_default_playbook()
        if playbook.active:
            self.enroll(playbook)
        test = self.ensure_email_test_playbook()
        if test is not None and test.active and self.settings.email_test_enabled:
            self.enroll(test)
        self.db.commit()
        active = self.db.execute(
            select(PlaybookEnrollment.id, PlaybookEnrollment.playbook_id)
            .join(Playbook, Playbook.id == PlaybookEnrollment.playbook_id)
            .where(PlaybookEnrollment.status == EnrollmentStatus.ACTIVE, Playbook.active.is_(True))
            .order_by(PlaybookEnrollment.enrolled_at)
        ).all()
        # Each prospect is its own transaction: an email that left is recorded before the next prospect is
        # touched, so one prospect's error (or a crash mid-pass) can never undo that record and send it again.
        for enrollment_id, playbook_id in active:
            try:
                enrollment = self.db.get(PlaybookEnrollment, enrollment_id)
                book = self.db.get(Playbook, playbook_id)
                if enrollment is not None and book is not None:
                    self.advance(enrollment, book)
                self.db.commit()
            except Exception:  # noqa: BLE001 - one prospect must not stop the pass; it is tried again next pass
                self.db.rollback()
                self.stats["errors"] += 1
                logger.exception("outbound: enrollment %s failed", enrollment_id)
        logger.info("outbound tick: %s", self.stats)
        return self.stats

    def enroll(self, playbook: Playbook) -> int:
        test = playbook.name == EMAIL_TEST_NAME
        enrolled_today = self.db.scalar(select(func.count()).select_from(PlaybookEnrollment).where(
            PlaybookEnrollment.playbook_id == playbook.id,
            PlaybookEnrollment.enrolled_at >= day_start(self.now))) or 0
        room = (self.settings.email_test_daily_enrollment_limit if test
                else self.settings.outbound_daily_enrollment_limit) - enrolled_today
        if test:
            room = min(room, self.settings.email_test_total_limit - EmailTest(self.db, self.settings).enrolled_total())
        if room <= 0:
            return 0
        already = select(PlaybookEnrollment.prospect_id).where(PlaybookEnrollment.playbook_id == playbook.id)
        # A live unclaimed site (earlier flow), or a private draft that passed the polish review (A7b), which
        # emails reach by a private claim link.
        ready_drafts = select(DraftPreview.website_id).where(DraftPreview.ready.is_(True))
        claimable = select(Website.business_id).where(
            Website.is_claimed.is_(False),
            or_(Website.status == WebsiteStatus.PUBLISHED,
                Website.status.in_(CLAIMABLE_DRAFT_STATES) & Website.id.in_(ready_drafts)))
        manual_queue = exists().where(OutreachMessage.business_id == Prospect.business_id,
                                      OutreachMessage.status == MessageStatus.SCHEDULED)
        stmt = (ProspectService(self.db).ready_query(self.now)
                .where(Prospect.id.not_in(already), Prospect.business_id.in_(claimable), ~manual_queue))
        in_test = self.settings.email_test_country_codes
        if test:
            # Only the test's countries, only businesses with an email address, and only where that country's
            # email rule allows it today (an unreviewed rule enrolls nobody).
            allowed = [c for c in sorted(in_test) if self.policy.country_allows(c, ContactChannel.EMAIL)]
            if not allowed:
                return 0
            stmt = (stmt.join(Business, Business.id == Prospect.business_id)
                    .where(Business.country.in_(allowed), Business.email.is_not(None)))
            if industries := self.settings.email_test_industry_keys:
                stmt = stmt.where(Business.industry.in_(industries))
        elif self.settings.email_test_enabled and in_test:
            # The test's countries are the test's: the everyday playbook leaves them alone.
            stmt = stmt.join(Business, Business.id == Prospect.business_id).where(Business.country.not_in(in_test))
        count = 0
        for prospect in self.db.scalars(stmt.limit(room * 3 if test else room)).all():
            if count >= room:
                break
            if test:
                business = self.db.get(Business, prospect.business_id)
                if business is None or not self.policy.permits(business, ContactChannel.EMAIL).allowed:
                    continue
            self.db.add(PlaybookEnrollment(playbook_id=playbook.id, prospect_id=prospect.id, enrolled_at=self.now,
                                           steps_done={}))
            count += 1
        self.db.flush()
        self.stats["enrolled"] += count
        return count

    def advance(self, enrollment: PlaybookEnrollment, playbook: Playbook) -> None:
        prospect = self.db.get(Prospect, enrollment.prospect_id)
        if prospect is None or prospect.stage in CONVERTED_STAGES or prospect.stage in CLOSED_STAGES:
            self._finish(enrollment, EnrollmentStatus.STOPPED, f"stage:{prospect.stage.value if prospect else 'gone'}")
            return
        enrolled_at = _utc(enrollment.enrolled_at)
        if self.now > enrolled_at + timedelta(days=playbook.max_days):
            self._finish(enrollment, EnrollmentStatus.COMPLETED, "expired")
            return

        done: dict[str, dict[str, Any]] = dict(enrollment.steps_done or {})
        facts = self._facts(prospect, enrolled_at, done)
        business = self.db.get(Business, prospect.business_id)
        website = self.db.scalar(select(Website).where(Website.business_id == prospect.business_id))
        country = country_or_home(business.country if business else None)
        # Quiet hours are the business's own local time; where the zone isn't certain, all it might be in.
        quiet = any(in_quiet_hours(self.now, self.settings.outbound_quiet_hours_start,
                                   self.settings.outbound_quiet_hours_end, zone)
                    for zone in zones_for(country.code, business.province if business else None))
        touches = self.db.scalar(select(func.count()).select_from(ProspectActivity).where(
            ProspectActivity.prospect_id == prospect.id, ProspectActivity.type.in_(TOUCH_TYPES),
            ProspectActivity.occurred_at >= self.now - timedelta(days=7))) or 0
        touched = False
        for index, step in enumerate(playbook.steps):
            key = step["key"]
            previous = done.get(key)
            if previous is not None and not self._retry_due(previous):
                continue
            decision = decide(step, facts)
            if decision.action == "wait":
                continue
            if decision.action == "skip":
                done[key] = self._outcome("skipped", reason=decision.reason)
                self.stats["skipped"] += 1
                continue
            channel = step["channel"]
            # The country's contact rules come first: a channel that needs consent waits for it (not
            # recorded, so the step runs once consent is on record); a blocked channel is skipped.
            permit = self.policy.permits(business, PLAYBOOK_CHANNELS[channel]) if business is not None else None
            if permit is not None and not permit.allowed:
                if permit.needs_consent:
                    self.stats["held_for_consent"] += 1
                else:
                    done[key] = self._outcome("skipped", reason=permit.reason)
                    self.stats["skipped"] += 1
                continue
            if channel == "email" and business is not None and self.outreach.abroad(business):
                if playbook.name == EMAIL_TEST_NAME and not self._test_health().ok:
                    self.stats["paused_unhealthy"] += 1  # bounces or spam reports are too high: nothing goes out
                    continue
                if playbook.name == EMAIL_TEST_NAME and self.settings.email_test_weekdays_only and any(
                        _is_weekend(self.now, zone) for zone in zones_for(country.code, business.province)):
                    self.stats["held_weekend"] += 1
                    continue
                blocker = self.outreach.email_blocker(business, self.now,
                                                      require_mailbox=playbook.name == EMAIL_TEST_NAME)
                if blocker is not None:  # sender details or a mailbox missing, or today's mailbox room used up
                    self.stats["waiting_for_mailbox" if blocker.capacity else "held_no_sender"] += 1
                    continue
            if channel == "call_task":
                done[key] = self._call_task(step, prospect, business)
            elif reason := self._unreachable(channel, prospect, business, website):
                done[key] = self._outcome("skipped", reason=reason)
                self.stats["skipped"] += 1
            # Held back by quiet hours and the caps, except what they asked for on a call, and handing a
            # prospect to the dialer: the dialer has its own calling hours, pacing and retries.
            # Outside the Philippines calls keep to local business hours too, whoever makes them.
            elif step["when"] != "call_interested" and (channel != "ai_call" or (country.needs_review and quiet)) and (
                    quiet or touched or touches >= self.settings.outbound_max_touches_per_week):
                self.stats["deferred"] += 1  # not recorded: tried again on a later pass
            else:
                done[key] = self._message(playbook, step, index, prospect, business, website, previous)
                enrollment.steps_done = dict(done)
                self.db.commit()  # the attempt is on record before anything else can fail
                if done[key]["status"] == "sent" and channel != "ai_call":
                    touches += 1
                    touched = True
        enrollment.steps_done = done
        if all(done.get(step["key"], {}).get("status") not in (None, "retrying") for step in playbook.steps):
            self._finish(enrollment, EnrollmentStatus.COMPLETED, "all_steps")

    # --- Pieces ------------------------------------------------------------------------------------
    def _facts(self, prospect: Prospect, enrolled_at: datetime, done: dict[str, dict[str, Any]]) -> Facts:
        firsts = dict(self.db.execute(
            select(ProspectActivity.type, func.min(ProspectActivity.occurred_at))
            .where(ProspectActivity.prospect_id == prospect.id, ProspectActivity.occurred_at >= enrolled_at,
                   ProspectActivity.type.in_([ActivityType.EMAIL_OPENED, ActivityType.LINK_CLICKED,
                                              ActivityType.CLAIM_STARTED]))
            .group_by(ProspectActivity.type)
        ).all())
        message_ids = {key: o["message_id"] for key, o in done.items() if o.get("message_id")}
        opened = set()
        if message_ids:
            opened_ids = {str(i) for i in self.db.scalars(select(OutreachEvent.message_id).where(
                OutreachEvent.message_id.in_([uuid.UUID(m) for m in message_ids.values()]),
                OutreachEvent.event_type == OutreachEventType.EMAIL_OPENED))}
            opened = {key for key, mid in message_ids.items() if str(mid) in opened_ids}
        click, claim = firsts.get(ActivityType.LINK_CLICKED), firsts.get(ActivityType.CLAIM_STARTED)
        calls = self.db.execute(
            select(ProspectActivity.occurred_at, ProspectActivity.data)
            .where(ProspectActivity.prospect_id == prospect.id, ProspectActivity.type == ActivityType.CALL,
                   ProspectActivity.occurred_at >= enrolled_at).order_by(ProspectActivity.occurred_at)).all()
        interested = next((_utc(at) for at, data in calls
                           if (data or {}).get("outcome") == CallOutcome.INTERESTED.value), None)
        return Facts(now=self.now, enrolled_at=enrolled_at, done=done, opened_refs=frozenset(opened),
                     first_click_at=_utc(click) if click else None,
                     first_claim_start_at=_utc(claim) if claim else None,
                     engaged=bool(firsts) or interested is not None, score=prospect.score,
                     interested_call_at=interested)

    def _outcome(self, status: str, **extra: Any) -> dict[str, Any]:
        return {"status": status, "at": self.now.isoformat(), **{k: v for k, v in extra.items() if v is not None}}

    def _retry_due(self, outcome: dict[str, Any]) -> bool:
        """A failed email that still has attempts left, and whose wait is over."""
        return outcome.get("status") == "retrying" and self.now >= _utc(datetime.fromisoformat(outcome["retry_at"]))

    def _unreachable(self, channel: str, prospect: Prospect, business: Business | None,
                     website: Website | None) -> str | None:
        """Why this prospect can't get an email or a text at all (the step is skipped), or None."""
        if business is None or website is None:
            return f"no {channel} channel"
        if channel == "email":
            return None if "email" in (prospect.channels or []) else "no email channel"
        if channel == "ai_call":
            if providers.dialer.name == "none":
                return "dialer_unavailable"
            return None if self.outreach.call_recipient(business) else "no phone channel"
        if self.settings.sms_backend == "console":
            return "sms_unavailable"  # no gateway configured
        return None if self.outreach.sms_recipient(business) else "no mobile number"

    def _message(self, playbook: Playbook, step: dict[str, Any], index: int, prospect: Prospect,
                 business: Business, website: Website, previous: dict[str, Any] | None = None) -> dict[str, Any]:
        campaign = self.db.get(OutreachCampaign, playbook.campaign_id) if playbook.campaign_id else None
        if campaign is None:
            self.stats["skipped"] += 1
            return self._outcome("skipped", reason="playbook has no campaign")
        if step["channel"] == "ai_call":
            message = self.outreach.push_call(campaign, business, website, step=index, now=self.now,
                                              script=step.get("script", ""), score=prospect.score,
                                              reasons=prospect.score_reasons)
        else:
            message = self.outreach.send_now(campaign, business, website, step=index, body=step["body"],
                                             subject=step.get("subject", ""),
                                             channel=OutreachChannel(step["channel"]), now=self.now)
        if message is None or message.status is MessageStatus.SKIPPED:
            self.stats["skipped"] += 1
            return self._outcome("skipped", reason=(message.error if message else None) or "suppressed or claimed")
        if message.status is MessageStatus.FAILED:
            self.stats["failed"] += 1
            attempts = int((previous or {}).get("attempts", 0)) + 1
            retry_at = (self.now + EMAIL_RETRY_AFTER[attempts - 1]).isoformat() \
                if attempts <= len(EMAIL_RETRY_AFTER) else None
            return self._outcome("retrying" if retry_at else "failed", message_id=str(message.id),
                                 reason=(message.error or "")[:200], attempts=attempts, retry_at=retry_at)
        self.stats["sent"] += 1
        return self._outcome("sent", message_id=str(message.id))

    def _call_task(self, step: dict[str, Any], prospect: Prospect, business: Business) -> dict[str, Any]:
        if "phone" not in (prospect.channels or []):
            self.stats["skipped"] += 1
            return self._outcome("skipped", reason="no phone channel")
        title = render_message(step["title"], "", {"brand": BRAND, "business_name": business.name,
                                                   "city": business.city or ""})[0][:200]
        task = ProspectTask(prospect_id=prospect.id, title=title, due_at=self.now,
                            assignee_user_id=prospect.owner_user_id)
        self.db.add(task)
        self.db.flush()
        self.stats["tasks"] += 1
        return self._outcome("sent", task_id=str(task.id))

    def _finish(self, enrollment: PlaybookEnrollment, status: EnrollmentStatus, reason: str) -> None:
        enrollment.status = status
        enrollment.stop_reason = reason
        enrollment.finished_at = self.now
        self.stats["stopped" if status is EnrollmentStatus.STOPPED else "completed"] += 1


def run_outbound_job(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    """Factory worker handler for JobKind.RUN_OUTBOUND. `force` runs even while the engine is switched off."""
    if not settings.outbound_engine_enabled and not payload.get("force"):
        return {"skipped": "disabled"}
    return OutboundEngine(db, settings).tick()
