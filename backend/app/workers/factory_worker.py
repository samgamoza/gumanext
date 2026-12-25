"""Factory worker: drains the job queue and relays the event outbox.

    python -m app.cli worker            # long-running (Kubernetes Deployment "builder", autoscaled)
    python -m app.cli worker --once     # process what is due and exit (tests, cron)
"""

from __future__ import annotations

import json
import logging
import os
import signal
import socket
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import GumaNextError
from app.domains.website_factory.enums import WebsiteStatus
from app.domains.website_factory.jobs import HEARTBEAT_SECONDS, JobKind
from app.models import Business, DomainEvent, FactoryJob, Website
from app.schemas.website import RegenerateWebsiteRequest
from app.services.claim_service import PUBLISH_AT_CLAIM_STATES
from app.services.job_queue import JobQueue
from app.services.publishing_service import PublishingService
from app.services.site_pipeline import SitePipeline
from app.services.support import SYSTEM
from app.services.website_service import WebsiteService

logger = logging.getLogger("gumanext.worker")

Handler = Callable[[Session, Settings, dict[str, Any]], dict[str, Any]]


def _generate(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    business = db.get(Business, uuid.UUID(payload["business_id"]))
    if business is None:
        return {"skipped": "business deleted"}
    built = SitePipeline(db, settings).build(business, template_slug=payload.get("template_slug"),
                                             publish=payload.get("publish", False),
                                             owner_name=payload.get("owner_name"))
    db.commit()
    return {"website_id": str(built.website.id), "quality": built.website.quality_score,
            "published": built.published, "in_pipeline": built.in_pipeline}


def _regenerate(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    website = db.get(Website, uuid.UUID(payload["website_id"]))
    if website is None:
        return {"skipped": "website deleted"}
    req = RegenerateWebsiteRequest(reset_content=payload.get("reset_content", False),
                                   publish=payload.get("publish", False))
    WebsiteService(db, settings).regenerate(website, req, SYSTEM)
    return {"website_id": str(website.id), "version": website.version}


def _publish(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    website = db.get(Website, uuid.UUID(payload["website_id"]))
    if website is None:
        return {"skipped": "website deleted"}
    if payload.get("only_if_live") and website.status != WebsiteStatus.PUBLISHED:
        return {"skipped": "website is no longer live"}
    if payload.get("at_claim") and website.status not in PUBLISH_AT_CLAIM_STATES:
        return {"skipped": "website was taken down"}
    deployment = PublishingService(db, settings).publish(website, SYSTEM, force=payload.get("force", False))
    db.commit()
    return {"website_id": str(website.id), "version": deployment.version}


def _automation(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.domains.automation.rules import Trigger
    from app.services.automation_service import AutomationService

    return AutomationService(db, settings).run_trigger(
        uuid.UUID(payload["business_id"]), Trigger(payload["trigger"]), payload["subject_type"],
        payload["subject_id"], payload.get("context") or {})


def _webhook(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.integration_service import IntegrationService

    return IntegrationService(db, settings).deliver(uuid.UUID(payload["delivery_id"]))


def _summarize_call(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.voice_service import VoiceService

    return VoiceService(db, settings).polish_summary(uuid.UUID(payload["call_id"]))


def _presence(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.presence_service import PresenceService

    business = db.get(Business, uuid.UUID(payload["business_id"]))
    if business is None or business.website_record is None:
        return {"skipped": "business or website deleted"}
    kit = PresenceService(db, settings).generate(business)
    db.commit()
    return {"presence_version": kit.version}


def _check_domains(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.domain_service import DomainService

    return DomainService(db, settings).recheck(SYSTEM)


def _discover(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.discovery_service import run_discovery_job

    return run_discovery_job(db, settings, payload)


def _enrich(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.enrichment_service import run_enrichment_job

    return run_enrichment_job(db, settings, payload)


def _run_campaign(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.campaign_service import run_campaign_job

    return run_campaign_job(db, settings, payload)


def _scrub_suppression(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.suppression_scrub import run_scrub_job

    return run_scrub_job(db, settings, payload)


def _run_outbound(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.outbound_engine import run_outbound_job

    return run_outbound_job(db, settings, payload)


def _sync_dialer(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.dialer_outcomes import run_sync_job

    return run_sync_job(db, settings, payload)


def _prepare_draft(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.draft_prep import run_prepare_job

    return run_prepare_job(db, settings, payload)


HANDLERS: dict[JobKind, Handler] = {
    JobKind.GENERATE_WEBSITE: _generate,
    JobKind.REGENERATE_WEBSITE: _regenerate,
    JobKind.PUBLISH_WEBSITE: _publish,
    JobKind.RUN_AUTOMATION: _automation,
    JobKind.DELIVER_WEBHOOK: _webhook,
    JobKind.SUMMARIZE_CALL: _summarize_call,
    JobKind.GENERATE_PRESENCE: _presence,
    JobKind.CHECK_DOMAINS: _check_domains,
    JobKind.DISCOVER_BUSINESSES: _discover,
    JobKind.ENRICH_BUSINESS: _enrich,
    JobKind.RUN_CAMPAIGN: _run_campaign,
    JobKind.SCRUB_SUPPRESSION: _scrub_suppression,
    JobKind.RUN_OUTBOUND: _run_outbound,
    JobKind.PREPARE_DRAFT: _prepare_draft,
    JobKind.SYNC_DIALER: _sync_dialer,
}


class FactoryWorker:
    def __init__(self, session_factory: sessionmaker, settings: Settings, worker_id: str | None = None) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}"
        self._stopping = False
        self._last_bounce_check = float("-inf")
        self._last_chat_digest = float("-inf")

    def stop(self, *_: object) -> None:
        logger.info("worker %s stopping after current job", self.worker_id)
        self._stopping = True

    def process_one(self) -> bool:
        """Claim and run one job. Returns False when nothing was due."""
        with self.session_factory() as db:
            queue = JobQueue(db)
            job = queue.claim(self.worker_id)
            if job is None:
                return False
            job_id = job.id
            started = time.perf_counter()
            finished = threading.Event()
            beat = threading.Thread(target=self._heartbeat, args=(job_id, finished), daemon=True,
                                    name=f"heartbeat-{job_id}")
            beat.start()
            try:
                result = HANDLERS[job.kind](db, self.settings, dict(job.payload))
            except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job
                finished.set()
                db.rollback()
                job = db.get(FactoryJob, job_id)
                level = logging.WARNING if isinstance(exc, GumaNextError) else logging.ERROR
                logger.log(level, "job %s (%s) failed: %s", job_id, job.kind, exc, exc_info=level == logging.ERROR)
                queue.fail(job, f"{type(exc).__name__}: {exc}")
                return True
            finally:
                finished.set()
            job = db.get(FactoryJob, job_id)
            result["duration_ms"] = int((time.perf_counter() - started) * 1000)
            queue.complete(job, result)
            return True

    def _heartbeat(self, job_id: uuid.UUID, finished: threading.Event) -> None:
        """Runs beside a job, on its own session: keeps the job's lock fresh until the job ends, so stale-job
        recovery only ever takes over jobs whose worker really died."""
        while not finished.wait(HEARTBEAT_SECONDS):
            try:
                with self.session_factory() as db:
                    JobQueue(db).heartbeat(job_id, self.worker_id)
            except Exception:  # noqa: BLE001 - a missed beat is retried; it must never stop the job
                logger.exception("heartbeat for job %s failed", job_id)

    def drain(self, max_jobs: int | None = None) -> int:
        processed = 0
        while (max_jobs is None or processed < max_jobs) and not self._stopping and self.process_one():
            processed += 1
        return processed

    def relay_events(self, batch_size: int = 500) -> int:
        """Outbox relay: publish unprocessed domain events to the Redis stream `gumanext:events`."""
        if not self.settings.redis_url:
            return 0
        import redis

        client = redis.Redis.from_url(self.settings.redis_url)
        with self.session_factory() as db:
            events = db.scalars(
                select(DomainEvent).where(DomainEvent.processed_at.is_(None))
                .order_by(DomainEvent.occurred_at).limit(batch_size).with_for_update(skip_locked=True)
            ).all()
            for event in events:
                client.xadd(
                    "gumanext:events",
                    {"id": str(event.id), "type": event.event_type, "aggregate": event.aggregate_type,
                     "aggregate_id": event.aggregate_id, "payload": json.dumps(event.payload, default=str),
                     "occurred_at": event.occurred_at.isoformat()},
                    maxlen=1_000_000, approximate=True,
                )
                event.processed_at = datetime.now(UTC)
            db.commit()
            return len(events)

    def automation_tick(self) -> dict[str, int]:
        """Scheduled automations (reminders, idle follow-ups) and stale-call cleanup; idempotent, safe on
        every replica."""
        from app.services.automation_service import AutomationService
        from app.services.voice_service import VoiceService

        try:
            with self.session_factory() as db:
                stats = AutomationService(db, self.settings).tick()
                stats["stale_calls_closed"] = VoiceService(db, self.settings).close_stale()
                # Hourly custom-domain re-verification, as a queued job (retries, visible in admin).
                hour = datetime.now(UTC).strftime("%Y%m%d%H")
                JobQueue(db).enqueue(JobKind.CHECK_DOMAINS, {}, dedupe_key=f"check_domains:{hour}", priority=150)
                if self.settings.outbound_engine_enabled:  # one playbook pass at a time (single flight)
                    JobQueue(db).enqueue(JobKind.RUN_OUTBOUND, {}, dedupe_key="outbound", priority=120)
                if self.settings.email_test_enabled and time.monotonic() - self._last_bounce_check > 600:
                    from app.services.bounce_intake import BounceIntake  # every 10 minutes: bounces stop the test

                    self._last_bounce_check = time.monotonic()
                    stats.update({f"bounces_{k}": v for k, v in BounceIntake(db, self.settings).run().items()})
                if time.monotonic() - self._last_chat_digest > 6 * 3600:  # weekly summaries; checked a few times a day
                    from app.services.chat_notifications import ChatNotifier

                    self._last_chat_digest = time.monotonic()
                    stats.update({f"chat_digest_{k}": v for k, v in ChatNotifier(db, self.settings).weekly().items()})
                if self.settings.payment_provider != "manual":  # renewal links, overdue notices, ended plans
                    from app.services.customer_service import BillingService

                    billing = BillingService(db, self.settings).renewal_tick()
                    stats.update({f"billing_{k}": v for k, v in billing.items()})
                if self.settings.dialer_provider == "gumadial":  # the one dialer whose results we pull
                    JobQueue(db).enqueue(JobKind.SYNC_DIALER, {}, dedupe_key="sync_dialer", priority=120)
                db.commit()
                return stats
        except Exception:
            logger.exception("automation tick failed")
            return {}

    def run_forever(self, poll_seconds: float = 2.0) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        logger.info("worker %s started", self.worker_id)
        last_maintenance = 0.0
        while not self._stopping:
            if time.monotonic() - last_maintenance > 60:
                with self.session_factory() as db:
                    recovered = JobQueue(db).recover_stale()
                if recovered:
                    logger.warning("requeued %d stale jobs", recovered)
                self.automation_tick()
                last_maintenance = time.monotonic()
            try:
                relayed = self.relay_events()
            except Exception:  # Redis outage must not stop site generation
                logger.exception("event relay failed")
                relayed = 0
            if not self.drain(max_jobs=50) and not relayed:
                time.sleep(poll_seconds)
