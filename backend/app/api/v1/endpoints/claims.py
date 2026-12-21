from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.api.deps import AppSettings, DbSession, Pagination, Staff, StaffReader, actor_for, client_ip
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.rate_limit import get_rate_limiter
from app.domains.claims.enums import ClaimStatus, VerificationMethod
from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, Claim, Website
from app.repositories.repositories import ClaimRepository
from app.schemas.claim import (
    ClaimRead,
    ClaimReview,
    ClaimStart,
    ClaimStarted,
    ClaimVerified,
    ClaimVerify,
    ClaimVerifyInfo,
)
from app.schemas.common import Page
from app.services.auth_service import issue_tokens
from app.services.claim_service import ClaimService

router = APIRouter(prefix="/claims", tags=["Claims"])


def claimant_key(email: str | None, phone: str | None) -> str:
    """What a claim is rate-limited by: the email, or the number for an SMS-only claim."""
    return (email or phone or "unknown").strip().lower()


def started(service: ClaimService, claim: Claim) -> ClaimStarted:
    """The answer to a started claim: where the code or link went, and whether a password is still needed."""
    sms = claim.method == VerificationMethod.SMS
    sent_to = (claim.claimant_phone or "")[-4:] if sms else claim.claimant_email
    message = {
        ClaimStatus.MANUAL_REVIEW: ("Your claim is with our team for a quick check. "
                                    "We will contact you once it is approved."),
        ClaimStatus.PENDING_VERIFICATION: (
            f"We sent a 6-digit code to the number ending {sent_to}." if sms
            else f"We sent a link to {sent_to}. Open it to finish."),
    }.get(claim.status, "Claim received.")
    return ClaimStarted(claim_id=claim.id, status=claim.status, method=claim.method, expires_at=claim.expires_at,
                        message=message, sent_to=sent_to, needs_password=service.account_for(claim) is None)


@router.post("", response_model=ClaimStarted, status_code=status.HTTP_201_CREATED,
             summary="Start a claim (public, rate limited)")
def start_claim(body: ClaimStart, request: Request, db: DbSession, settings: AppSettings) -> ClaimStarted:
    if body.website:  # honeypot field filled => bot
        raise ValidationFailedError("Invalid submission")
    limiter = get_rate_limiter()
    limiter.check("claim-ip", client_ip(request) or "unknown", settings.claim_rate_limit_per_hour)
    limiter.check("claim-email", claimant_key(body.claimant_email, body.claimant_phone),
                  settings.claim_rate_limit_per_hour)
    service = ClaimService(db, settings)
    return started(service, service.start(body, actor_for(request)))


@router.get("/verify-info", response_model=ClaimVerifyInfo,
            summary="What an emailed verification link will do, before the owner confirms")
def verify_info(request: Request, db: DbSession, settings: AppSettings,
                token: str = Query(min_length=10, max_length=200)) -> ClaimVerifyInfo:
    get_rate_limiter().check("claim-verify", client_ip(request) or "unknown", 30)
    service = ClaimService(db, settings)
    claim = service.by_link(token)
    website = db.get(Website, claim.website_id) if claim.website_id else None
    business = db.get(Business, claim.business_id)
    if website is None or business is None:
        raise NotFoundError("This link has already been used, or it has expired.", code="link_used")
    return ClaimVerifyInfo(
        business_name=business.name, address=f"{website.subdomain}.{settings.public_site_domain}",
        claimant_name=claim.claimant_name, needs_password=service.account_for(claim) is None,
        will_publish=website.status != WebsiteStatus.PUBLISHED, needs_review=service.needs_review(claim))


@router.post("/verify", response_model=ClaimVerified, summary="Verify a claim via email token or SMS OTP")
def verify_claim(body: ClaimVerify, request: Request, db: DbSession, settings: AppSettings) -> ClaimVerified:
    get_rate_limiter().check("claim-verify", client_ip(request) or "unknown", 30)
    claim, user = ClaimService(db, settings).verify(body, actor_for(request))
    if claim.status == ClaimStatus.APPROVED and user is not None:
        return ClaimVerified(claim_id=claim.id, status=claim.status, tokens=issue_tokens(user),
                             message="Confirmed. This website is yours.")
    return ClaimVerified(claim_id=claim.id, status=claim.status,
                         message=("Confirmed. Our team checks claims like this one before handing the site over; "
                                  "we will contact you soon."))


@router.get("", response_model=Page[ClaimRead])
def list_claims(_: StaffReader, db: DbSession, paging: Pagination,
                status_filter: ClaimStatus | None = None) -> Page[ClaimRead]:
    stmt = select(Claim).options(joinedload(Claim.business)).order_by(Claim.created_at.desc())
    if status_filter:
        stmt = stmt.where(Claim.status == status_filter)
    repo = ClaimRepository(db)
    items, total = repo.paginate(stmt, paging.page, paging.page_size)
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/{claim_id}", response_model=ClaimRead)
def get_claim(claim_id: uuid.UUID, _: StaffReader, db: DbSession) -> Claim:
    return ClaimRepository(db).get_or_404(claim_id)


@router.post("/{claim_id}/approve", response_model=ClaimRead)
def approve_claim(claim_id: uuid.UUID, body: ClaimReview, request: Request, user: Staff, db: DbSession,
                  settings: AppSettings) -> Claim:
    claim = ClaimRepository(db).get_or_404(claim_id)
    return ClaimService(db, settings).approve(claim, actor_for(request, user), body.notes)


@router.post("/{claim_id}/reject", response_model=ClaimRead)
def reject_claim(claim_id: uuid.UUID, body: ClaimReview, request: Request, user: Staff, db: DbSession,
                 settings: AppSettings) -> Claim:
    claim = ClaimRepository(db).get_or_404(claim_id)
    return ClaimService(db, settings).reject(claim, actor_for(request, user), body.notes)
