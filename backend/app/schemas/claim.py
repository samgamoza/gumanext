from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.domains.claims.enums import ClaimStatus, VerificationMethod
from app.schemas.auth import TokenPair
from app.schemas.common import ORMModel


class ClaimStart(BaseModel):
    subdomain: str = Field(max_length=63)
    claimant_name: str = Field(min_length=2, max_length=200)
    claimant_email: EmailStr | None = None  # optional when verifying by SMS code
    claimant_phone: str | None = Field(None, max_length=32)
    method: VerificationMethod = VerificationMethod.EMAIL
    evidence: dict[str, Any] = Field(default_factory=dict, description="Registration no., official links, ...")
    ref: str | None = Field(None, max_length=64, description="Outreach tracking token, for attribution")
    website: str | None = Field(None, description="Honeypot: must be empty")

    @model_validator(mode="after")
    def _phone_for_sms(self) -> ClaimStart:
        if self.method == VerificationMethod.SMS and not self.claimant_phone:
            raise ValueError("claimant_phone is required for SMS verification")
        if self.method != VerificationMethod.SMS and not self.claimant_email:
            raise ValueError("claimant_email is required unless you verify by SMS code")
        return self


class ClaimStarted(BaseModel):
    claim_id: uuid.UUID
    status: ClaimStatus
    method: VerificationMethod
    expires_at: datetime
    message: str
    sent_to: str | None = None  # the email address, or the last four digits of the mobile number
    needs_password: bool = True  # False when an account already exists for this email or number
    needs_review: bool = False  # confirming hands the claim to our team instead of finishing it


class ClaimState(BaseModel):
    """Where a claim stands, for the browser that started it (it holds the claim's id)."""

    status: ClaimStatus
    message: str


class ClaimVerifyInfo(BaseModel):
    """What an emailed verification link is about to do, shown before the owner confirms."""

    business_name: str
    address: str  # e.g. my-shop.gumanext.dev
    claimant_name: str
    needs_password: bool
    will_publish: bool  # the site is not public yet and goes public on confirmation
    needs_review: bool  # our team checks this claim before the owner gets the site


class RemovalRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact: str = Field(min_length=5, max_length=200, description="A phone number or email we can reply to")
    reason: str | None = Field(None, max_length=1000)
    website: str | None = Field(None, description="Honeypot: must be empty")


class ClaimVerify(BaseModel):
    token: str | None = Field(None, max_length=200)
    claim_id: uuid.UUID | None = None
    otp: str | None = Field(None, pattern=r"^\d{6}$")
    password: str | None = Field(None, min_length=10, max_length=200)

    @model_validator(mode="after")
    def _token_or_otp(self) -> ClaimVerify:
        if not self.token and not (self.claim_id and self.otp):
            raise ValueError("provide either token, or claim_id and otp")
        return self


class ClaimVerified(BaseModel):
    claim_id: uuid.UUID
    status: ClaimStatus
    message: str
    tokens: TokenPair | None = None


class ClaimRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    business_city: str | None
    website_id: uuid.UUID | None
    user_id: uuid.UUID | None
    claimant_name: str
    claimant_email: str | None
    claimant_phone: str | None
    method: VerificationMethod
    status: ClaimStatus
    risk_score: int
    risk_factors: list[str]
    evidence: dict[str, Any]
    verified_at: datetime | None
    reviewed_at: datetime | None
    review_notes: str | None
    expires_at: datetime
    created_at: datetime


class ClaimReview(BaseModel):
    notes: str | None = Field(None, max_length=2000)
