"""Self-serve onboarding: a business owner asks for a website.

Outreach only reaches businesses discovery found. This is the way in for everyone else, and it reuses the private
claim link flow rather than inventing a second sign-up:

1. the owner gives the business name, type, country, town and their own contact details;
2. we create the business (source `manual`, `source_ref="self_request"`) and queue its draft in the normal site
   pipeline, ahead of batches. When the draft passes the quality gate, the pipeline calls back here to issue a
   private claim link (`/start/<token>`); a held draft gets an honest "we're working on it", then the link once fixed;
3. the link goes to the email the owner gave, so opening it proves they control that address. The address is the
   business email on record, which is what lets the owner's claim go through without manual review.

A request for a business we already have creates nothing: the owner gets an email pointing at the existing claim
path instead. The HTTP response is identical either way, so the form can't be used to probe which businesses exist.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Settings
from app.domains.audit.actions import AuditAction
from app.domains.business_discovery import normalization as norm
from app.domains.business_discovery.enums import DiscoverySource
from app.domains.business_profile.enums import ProfileSource
from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, ClaimLink, ClassificationRun, Website
from app.repositories.repositories import WebsiteRepository
from app.schemas.business import BusinessCreate
from app.schemas.site_request import SiteRequest
from app.services.business_service import BusinessService, ProfileService
from app.services.claim_link_service import ClaimLinkService
from app.services.notifications import EmailMessage
from app.services.providers import providers
from app.services.site_pipeline import SitePipeline
from app.services.support import Actor, audit
from app.services.taxonomy_service import TaxonomyService

logger = logging.getLogger("gumanext.site_requests")
SOURCE_REF = "self_request"
REQUEST_PRIORITY = 50  # an owner is waiting: ahead of every batch
ACCEPTED = ("Thanks! Check your email: we'll send you a private link to your new website within a few minutes. "
            "If it isn't there, look in your spam folder.")


class SiteRequestService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.websites = WebsiteRepository(db)

    def request(self, data: SiteRequest, actor: Actor) -> str:
        email = data.owner_email.lower()
        existing = self._existing(data.business_name, data.city, data.country)
        if existing is not None:
            if (self.is_self_requested(existing) and existing.email == email
                    and self.websites.by_business(existing.id) is None):
                return ACCEPTED  # sent twice: their site is still being built and its link is on the way
            self._email_existing(existing, data.owner_name, email)
            return ACCEPTED

        taxonomy = TaxonomyService(self.db, self.settings)
        category = taxonomy.require_node(data.category_key) if data.category_key else None
        business = BusinessService(self.db, self.settings).create(
            BusinessCreate(name=data.business_name, industry=category.industry_key if category else data.industry,
                           country=data.country, city=data.city, province=data.province, phone=data.owner_phone,
                           email=email, description=data.description, source=DiscoverySource.MANUAL,
                           source_ref=SOURCE_REF),
            actor, commit=False,
        )
        if category is not None:  # the owner chose it: confirmed, and the site follows its page plan
            run = self.db.get(ClassificationRun, data.classification_run_id) if data.classification_run_id else None
            taxonomy.set_classification(
                business, primary_key=category.key, secondary_keys=data.secondary_keys,
                offerings=[(o.name, o.kind) for o in data.offerings],
                attributes=(run.result or {}).get("attributes") if run and run.business_id is None else None,
                source="seller", actor=actor, run_id=run.id if run and run.business_id is None else None,
                commit=False)
        if data.services:
            profile = ProfileService(self.db, self.settings).ensure(business)
            profile.services = data.services[:12]
            profile.source = ProfileSource.MANUAL  # owner-supplied: never re-profiled over
        SitePipeline(self.db, self.settings).enqueue(business.id, source=SOURCE_REF, priority=REQUEST_PRIORITY,
                                                     owner_name=data.owner_name)
        audit(self.db, actor, AuditAction.BUSINESS_CREATED, "business", business.id, {"via": SOURCE_REF})
        self.db.commit()
        return ACCEPTED

    # --- Called by the site pipeline (don't commit) -------------------------------------------------
    @staticmethod
    def is_self_requested(business: Business) -> bool:
        return business.source_ref == SOURCE_REF

    def send_link(self, website: Website, owner_name: str | None = None) -> bool:
        """Email the owner their private link, once. Links issued for outreach messages don't count."""
        if self.db.scalar(select(ClaimLink.id).where(ClaimLink.website_id == website.id,
                                                     ClaimLink.message_id.is_(None)).limit(1)):
            return False
        links = ClaimLinkService(self.db, self.settings)
        _, token = links.issue(website)
        business = website.business
        self._email_link(business, owner_name or "there", business.email, links.start_url(token))
        return True

    def send_held(self, business: Business, owner_name: str | None = None) -> None:
        """The quality gate held the draft: tell the owner the truth. `send_link` follows once staff fix it."""
        logger.warning("self-requested draft held by the quality gate", extra={"business_id": str(business.id)})
        self._email_held(business, owner_name or "there", business.email)

    # --- Lookup -----------------------------------------------------------------------------------
    def _existing(self, name: str, city: str, country: str) -> Business | None:
        """Same canonical name in the same town of the same country, whatever phone either record has."""
        key = norm.build_dedupe_key(norm.clean_text(name), norm.clean_text(city), None)  # "name|city|"
        return self.db.scalar(select(Business).where(Business.country == country,
                                                     Business.dedupe_key.startswith(key, autoescape=True)).limit(1))

    # --- Emails -----------------------------------------------------------------------------------
    def _send(self, to: str, subject: str, text: str) -> None:
        providers.email.send(EmailMessage(to=to, subject=subject, text=text))

    def _email_link(self, business: Business, owner: str, to: str, url: str) -> None:
        days = self.settings.claim_link_ttl_days
        self._send(to, f"Your website is ready, {business.name}", (
            f"Hi {owner},\n\nThanks for asking us to make a website for {business.name}. It's ready for you to see:\n\n"
            f"{url}\n\nThis link is private: only people you share it with can open it. Take a look, fix anything we "
            f"got wrong, and claim it when you're happy. Claiming is free, and your website goes live when you do.\n\n"
            f"The link works for {days} days.\n\n{BRAND}"
        ))

    def _email_existing(self, business: Business, owner: str, to: str) -> None:
        website = self.websites.by_business(business.id)
        if website is not None and website.status is WebsiteStatus.PUBLISHED and not website.is_claimed:
            next_step = (f"There's already a {BRAND} website for this business. If it's yours, you can claim it here:"
                         f"\n\n{self.settings.frontend_url.rstrip('/')}/claim/{website.subdomain}")
        elif website is not None and website.is_claimed:
            next_step = ("This business's website has already been claimed. If you think that's a mistake, reply to "
                         "this email and our team will look into it.")
        else:
            next_step = ("We already have this business in our records. Reply to this email and our team will send "
                         "you a private link to its website.")
        self._send(to, f"About your website request for {business.name}",
                   f"Hi {owner},\n\nThanks for asking us to make a website for {business.name}.\n\n{next_step}\n\n"
                   f"If you didn't ask for this, you can ignore this email.\n\n{BRAND}")

    def _email_held(self, business: Business, owner: str, to: str) -> None:
        self._send(to, f"We're working on your website, {business.name}",
                   f"Hi {owner},\n\nThanks for asking us to make a website for {business.name}. Our team needs to "
                   f"check a few things before it's ready. We'll email you a private link as soon as it is.\n\n"
                   f"{BRAND}")
