from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field, field_validator

# The trades the profiler and the template catalog know (app/domains/business_profile/industry_catalog.py).
REQUESTABLE_INDUSTRIES = (
    "restaurant", "beauty", "auto_repair", "dental", "medical_clinic", "retail", "construction", "plumbing",
    "electrical", "education", "resort", "legal", "accounting", "general",
)


class SiteRequest(BaseModel):
    """A business owner asking for a website (self-serve onboarding, for businesses outreach never found)."""

    business_name: str = Field(min_length=2, max_length=255)
    industry: str = Field(max_length=64)
    city: str = Field(min_length=2, max_length=120)
    province: str | None = Field(None, max_length=120)
    owner_name: str = Field(min_length=2, max_length=200)
    owner_email: EmailStr
    owner_phone: str | None = Field(None, max_length=32)
    services: list[str] = Field(default_factory=list, max_length=12)
    website: str | None = Field(None, description="Honeypot: must be empty")

    @field_validator("industry")
    @classmethod
    def _known_industry(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in REQUESTABLE_INDUSTRIES:
            raise ValueError("choose one of the listed types of business")
        return value

    @field_validator("services")
    @classmethod
    def _short_services(cls, value: list[str]) -> list[str]:
        cleaned = [s.strip() for s in value if s.strip()]
        if any(len(s) > 80 for s in cleaned):
            raise ValueError("each service must be at most 80 characters")
        return cleaned


class SiteRequestAccepted(BaseModel):
    message: str
