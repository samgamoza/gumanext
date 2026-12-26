from __future__ import annotations

import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.domains.geo.countries import COUNTRIES
from app.schemas.taxonomy import OfferingIn

# The trades the profiler and the template catalog know (app/domains/business_profile/industry_catalog.py).
REQUESTABLE_INDUSTRIES = (
    "restaurant", "beauty", "auto_repair", "dental", "medical_clinic", "retail", "construction", "plumbing",
    "electrical", "education", "resort", "legal", "accounting", "general",
)

# GumaNext doesn't launch in the Philippines (GumaKart serves it), so owners there can't ask for a site.
# Businesses already on record there are unaffected.
REQUESTABLE_COUNTRIES = {code: c for code, c in COUNTRIES.items() if code != "PH"}


class SiteRequest(BaseModel):
    """A business owner asking for a website (self-serve onboarding, for businesses outreach never found)."""

    business_name: str = Field(min_length=2, max_length=255)
    # Either a taxonomy category (the smart discovery flow) or, from older clients, one of the industries.
    category_key: str | None = Field(None, max_length=64)
    secondary_keys: list[str] = Field(default_factory=list, max_length=3)
    description: str | None = Field(None, max_length=2000)
    classification_run_id: uuid.UUID | None = None
    offerings: list[OfferingIn] = Field(default_factory=list, max_length=30)
    industry: str | None = Field(None, max_length=64)
    # Asked, never assumed: it decides how the phone number is read, the prices shown and which contact rules apply.
    country: str = Field(min_length=2, max_length=2)
    city: str = Field(min_length=2, max_length=120)
    province: str | None = Field(None, max_length=120)
    owner_name: str = Field(min_length=2, max_length=200)
    owner_email: EmailStr
    owner_phone: str | None = Field(None, max_length=32)
    services: list[str] = Field(default_factory=list, max_length=12)
    website: str | None = Field(None, description="Honeypot: must be empty")

    @field_validator("industry")
    @classmethod
    def _known_industry(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if value not in REQUESTABLE_INDUSTRIES:
            raise ValueError("choose one of the listed types of business")
        return value

    @field_validator("country")
    @classmethod
    def _supported_country(cls, value: str) -> str:
        value = value.upper()
        if value not in REQUESTABLE_COUNTRIES:
            raise ValueError("choose one of the listed countries")
        return value

    @field_validator("services")
    @classmethod
    def _short_services(cls, value: list[str]) -> list[str]:
        cleaned = [s.strip() for s in value if s.strip()]
        if any(len(s) > 80 for s in cleaned):
            raise ValueError("each service must be at most 80 characters")
        return cleaned

    @model_validator(mode="after")
    def _says_what_it_is(self) -> SiteRequest:
        if not self.category_key and not self.industry:
            raise ValueError("tell us what kind of business it is")
        return self


class SiteRequestAccepted(BaseModel):
    message: str


class RequestCountry(BaseModel):
    code: str
    name: str
