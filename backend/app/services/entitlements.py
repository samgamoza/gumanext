"""Resolve plan entitlements and site features for a business, and keep published sites in sync."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.domains.billing.entitlements import Feature, has_feature, require
from app.domains.publishing.enums import DeploymentStatus
from app.domains.website_factory.enums import WebsiteStatus
from app.domains.website_factory.jobs import JobKind
from app.models import BookingSettings, ChatbotSettings, Customer, Deployment, Plan, Website
from app.repositories.repositories import CustomerRepository, WebsiteRepository
from app.services.job_queue import JobQueue
from app.services.support import Actor

logger = logging.getLogger("gumanext.entitlements")

REPUBLISH_ATTEMPTS = 10  # with the queue's growing waits, about three hours of trying


def plan_for_business(db: Session, business_id: uuid.UUID) -> tuple[dict[str, Any], str]:
    """(features, plan name). Unclaimed businesses have no paid features."""
    customer: Customer | None = CustomerRepository(db).by_business(business_id)
    if customer is None:
        return {}, "unclaimed"
    plan = db.get(Plan, customer.plan)
    return (plan.features if plan else {}), (plan.name if plan else customer.plan.value)


def require_feature(db: Session, business_id: uuid.UUID, feature: Feature) -> None:
    features, name = plan_for_business(db, business_id)
    require(features, feature, name)


def site_features(db: Session, business_id: uuid.UUID) -> dict[str, Any]:
    """Interactive modules rendered into the generated site (needs both the plan and the owner's switch)."""
    features, _ = plan_for_business(db, business_id)
    out: dict[str, Any] = {"booking": False, "chat": None}
    booking = db.get(BookingSettings, business_id)
    if booking and booking.enabled and booking.services and has_feature(features, Feature.BOOKING):
        out["booking"] = True
    chat = db.get(ChatbotSettings, business_id)
    if chat and chat.enabled and has_feature(features, Feature.AI_CHATBOT):
        out["chat"] = {"greeting": chat.greeting}
    return out


def refresh_site(db: Session, settings: Settings, business_id: uuid.UUID, actor: Actor) -> None:
    """Rebuild the blueprint (feature sections/widgets) and republish if the site is live."""
    from app.workflows.website_generation import WebsiteGenerationWorkflow

    website = WebsiteRepository(db).by_business(business_id)
    if website is None:
        return
    WebsiteGenerationWorkflow(db, settings).refresh_business_facts(website)
    publish_change(db, settings, website, actor)


def publish_change(db: Session, settings: Settings, website: Website, actor: Actor, *, force: bool = True) -> None:
    """Bring a live site up to date with a change. When that fails the change is kept, a job tries again, and
    `site_waiting` says so until the site has caught up. Without `force`, a change the quality gate refuses is
    raised before anything is saved. The caller commits."""
    from app.services.publishing_service import PublishingService

    if website.status != WebsiteStatus.PUBLISHED:
        return
    try:
        PublishingService(db, settings).publish(website, actor, force=force)
    except ValidationFailedError:
        raise
    except Exception:  # a storage hiccup must not undo the change
        logger.exception("republish after a change failed for %s", website.subdomain)
        queue_republish(db, website)


def republish_key(website: Website) -> str:
    return f"republish:{website.id}"


def queue_republish(db: Session, website: Website, *, at_claim: bool = False) -> None:
    """Publishing failed: the workers try again, unless the site is taken down first. `at_claim`: the site may still
    be the private draft that was to go live when its owner claimed it."""
    JobQueue(db).enqueue(JobKind.PUBLISH_WEBSITE,
                         {"website_id": str(website.id), "force": True,
                          "at_claim" if at_claim else "only_if_live": True},
                         dedupe_key=republish_key(website), max_attempts=REPUBLISH_ATTEMPTS)


def site_waiting(db: Session, business_id: uuid.UUID) -> bool:
    """The live site doesn't show the owner's latest change yet: the last try to publish it failed."""
    last = db.scalar(select(Deployment.status).join(Website, Website.id == Deployment.website_id)
                     .where(Website.business_id == business_id, Website.status == WebsiteStatus.PUBLISHED,
                            Deployment.finished_at.is_not(None))
                     .order_by(Deployment.finished_at.desc()).limit(1))
    return last == DeploymentStatus.FAILED


def site_retrying(db: Session, business_id: uuid.UUID) -> bool:
    """The workers are still trying to publish. False once they have given up: then only a new save tries again."""
    website = WebsiteRepository(db).by_business(business_id)
    return website is not None and JobQueue(db).is_active(republish_key(website))


def site_live(db: Session, business_id: uuid.UUID) -> bool:
    """There is a published website for a saved change to show on."""
    website = WebsiteRepository(db).by_business(business_id)
    return website is not None and website.status == WebsiteStatus.PUBLISHED
