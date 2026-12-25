"""The one path every generated site takes, whoever asked for it (owner-triggered publishing, plan §1.1):

    queue -> build -> quality gate -> private draft -> owner sees it -> claim (ClaimService) -> live

Entry points only differ in who asks: the lead compiler, the factory batch (nightly job, admin, CLI), staff building
one site, or an owner's own request. They all call `enqueue` or `build`, and `draft_ready` decides what a good draft
does next:

* found by us: it enters the sales pipeline and is prepared (polish review, preview images) for outreach;
* requested by its owner: the private claim link goes straight to them, with no outreach.

Publishing an unclaimed site is never a default: it takes an explicit `publish=True` (demo data, or staff choosing to).
A draft that fails the gate waits; improving or regenerating it runs `draft_ready` again.
Nothing here commits.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domains.sales import ActivityType
from app.domains.website_factory.enums import WebsiteStatus
from app.domains.website_factory.jobs import JobKind
from app.models import Business, FactoryJob, Website
from app.services.job_queue import JobQueue
from app.services.prospect_service import ProspectService
from app.services.publishing_service import PublishingService
from app.services.support import SYSTEM, Actor
from app.workflows.website_generation import WebsiteGenerationWorkflow

PREPARE_PRIORITY = 150  # after interactive work (default 100), before bulk backfills


def is_publishable(website: Website) -> bool:
    return bool((website.quality_report or {}).get("publishable"))


@dataclass(frozen=True)
class BuildResult:
    website: Website
    published: bool
    in_pipeline: bool  # the draft passed the gate and moved on (outreach preparation, or the owner's email)


class SitePipeline:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Intake -------------------------------------------------------------------------------------
    def candidates(self, limit: int) -> Sequence[uuid.UUID]:
        """Businesses worth a site that have none yet, best opportunity first."""
        return self.db.scalars(
            select(Business.id)
            .where(Business.generate_candidate.is_(True), Business.id.not_in(select(Website.business_id)))
            .order_by(Business.score.desc().nulls_last()).limit(limit)
        ).all()

    def enqueue(self, business_id: uuid.UUID, *, source: str, publish: bool = False, priority: int = 100,
                **extra: Any) -> FactoryJob | None:
        """Queue a build. None when one is already queued or running for this business."""
        return JobQueue(self.db).enqueue(
            JobKind.GENERATE_WEBSITE,
            {"business_id": str(business_id), "publish": publish, "source": source, **extra},
            dedupe_key=f"generate:{business_id}", priority=priority)

    # --- Build --------------------------------------------------------------------------------------
    def build(self, business: Business, *, template_slug: str | None = None, publish: bool = False,
              strict: bool = False, actor: Actor = SYSTEM, owner_name: str | None = None) -> BuildResult:
        """Generate the site and move it on. With `publish`, a site that fails the quality gate stays a draft,
        unless `strict`: then the failure is raised (staff asked for this one and should see why)."""
        website = WebsiteGenerationWorkflow(self.db, self.settings).run(business, template_slug=template_slug)
        if website.status == WebsiteStatus.UNPUBLISHED:  # staff took it down: a batch or a retried job won't undo that
            return BuildResult(website, published=False, in_pipeline=False)
        if publish and (strict or is_publishable(website)):
            PublishingService(self.db, self.settings).publish(website, actor)
            return BuildResult(website, published=True, in_pipeline=True)
        moved_on = self.draft_ready(website, owner_name=owner_name)
        if not moved_on:
            self._held(website, owner_name)
        return BuildResult(website, published=False, in_pipeline=moved_on)

    def draft_ready(self, website: Website, *, owner_name: str | None = None) -> bool:
        """Move a private draft on if it passes the quality gate. Safe to call after every change to a draft.
        Sites that are, or ever were, live don't come back through here: staff took those down on purpose."""
        if (website.is_claimed or website.published_at is not None or website.status == WebsiteStatus.UNPUBLISHED
                or not is_publishable(website)):
            return False
        ProspectService(self.db).record(
            website.business_id, ActivityType.DRAFT_READY, external_id=f"website:{website.id}:draft_ready",
            data={"quality": website.quality_score, "template": (website.quality_report or {}).get("template")})
        requests = self._site_requests()
        if requests.is_self_requested(website.business):
            requests.send_link(website, owner_name)
        else:  # polish review + preview images first: the outbound engine only emails prepared drafts
            JobQueue(self.db).enqueue(JobKind.PREPARE_DRAFT, {"website_id": str(website.id)},
                                      dedupe_key=f"prepare:{website.id}", priority=PREPARE_PRIORITY)
        return True

    def _held(self, website: Website, owner_name: str | None) -> None:
        requests = self._site_requests()
        if not website.is_claimed and requests.is_self_requested(website.business):
            requests.send_held(website.business, owner_name)

    def _site_requests(self):
        from app.services.site_request_service import SiteRequestService  # local: it queues builds through here

        return SiteRequestService(self.db, self.settings)
