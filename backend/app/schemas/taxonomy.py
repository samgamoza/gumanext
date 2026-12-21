from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OfferingKind = Literal["product", "service"]


class CategoryBrief(BaseModel):
    key: str
    name: str
    seller_name: str
    description: str = ""
    examples: list[str] = []
    path: list[str] = []  # seller-facing names of its parents, top first
    industry: str
    has_children: bool = False


class SitePage(BaseModel):
    role: str
    title: str


class SiteFeature(BaseModel):
    key: str
    label: str
    available: bool
    note: str


class WebsitePlan(BaseModel):
    template_category: str | None = None
    pages: list[SitePage] = []
    planned_pages: list[str] = []
    features: list[SiteFeature] = []


class ClarifyingQuestion(BaseModel):
    key: str
    prompt: str
    kind: Literal["choice", "text"]
    options: list[str] = []


class OfferingIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: OfferingKind


class AnalyzeRequest(BaseModel):
    description: str = Field(min_length=2, max_length=2000)
    business_name: str | None = Field(None, max_length=255)
    products: list[str] = Field(default_factory=list, max_length=30)
    services: list[str] = Field(default_factory=list, max_length=30)
    country: str = Field("PH", min_length=2, max_length=2)
    language: str | None = Field(None, max_length=16)

    @field_validator("products", "services")
    @classmethod
    def _short(cls, value: list[str]) -> list[str]:
        return [v.strip()[:120] for v in value if v and v.strip()]


class ClarifyRequest(BaseModel):
    run_id: uuid.UUID
    question: str = Field(max_length=64)
    answer: int | str  # option index for a choice question; the seller's words for a text one

    @field_validator("answer")
    @classmethod
    def _bounded(cls, value: int | str) -> int | str:
        if isinstance(value, str):
            value = value.strip()
            if not 1 <= len(value) <= 300:
                raise ValueError("answer must be 1 to 300 characters")
        elif value < 0:
            raise ValueError("choose one of the options")
        return value


class ClassificationOut(BaseModel):
    run_id: uuid.UUID
    tier: Literal["high", "medium", "low", "none"]
    confidence: float
    primary: CategoryBrief | None
    secondary: list[CategoryBrief] = []
    alternatives: list[CategoryBrief] = []
    evidence: list[str] = []  # why the primary was chosen: the seller's words it matched
    question: ClarifyingQuestion | None = None
    offerings: list[OfferingIn] = []
    attributes: dict[str, list[str]] = {}
    website: WebsitePlan | None = None
    engine: str


class CategorySearchResult(BaseModel):
    category: CategoryBrief
    matched: str


class CategoryDetail(CategoryBrief):
    names: dict[str, str] = {}
    website: WebsitePlan | None = None
    children: list[CategoryBrief] = []


class BusinessClassificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    node_key: str
    node_name: str
    role: str
    status: str
    confidence: float
    source: str
    node_revision: int
    created_at: datetime


class BusinessIntelligenceProfile(BaseModel):
    business_id: uuid.UUID
    business_name: str
    city: str | None
    province: str | None
    industry: str | None
    primary: CategoryBrief | None
    primary_status: str | None
    secondary: list[CategoryBrief] = []
    classifications: list[BusinessClassificationRead] = []
    offerings: list[OfferingIn] = []
    attributes: dict[str, list[str]] = {}
    website: WebsitePlan | None = None


class ClassificationUpdate(BaseModel):
    primary: str = Field(max_length=64)
    secondary: list[str] = Field(default_factory=list, max_length=3)
    offerings: list[OfferingIn] | None = Field(None, max_length=30)
    attributes: dict[str, list[str]] | None = None
    run_id: uuid.UUID | None = None


class ClassificationReport(BaseModel):
    comment: str = Field(min_length=3, max_length=1000)


# --- Staff ----------------------------------------------------------------------------------------------
class AliasRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    term: str
    kind: str
    language: str | None
    country: str | None
    source: str


class AliasCreate(BaseModel):
    term: str = Field(min_length=1, max_length=160)
    kind: Literal["term", "broad", "local"] = "term"
    language: str | None = Field(None, max_length=16)
    country: str | None = Field(None, min_length=2, max_length=2)


class CodeMappingRead(BaseModel):
    system: str
    revision: str
    code: str
    title: str
    relation: str


class AdminNodeRead(BaseModel):
    key: str
    name: str
    seller_name: str
    description: str
    examples: list[str]
    parent_key: str | None
    industry_key: str
    template_category: str | None
    services: list[list[str]]
    countries: list[str]
    is_active: bool
    revision: int
    source: str
    businesses: int = 0
    aliases: list[AliasRead] = []
    names: dict[str, str] = {}
    website: WebsitePlan | None = None
    has_own_website_plan: bool = False
    codes: list[CodeMappingRead] = []


class AdminNodeCreate(BaseModel):
    key: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    seller_name: str = Field(min_length=2, max_length=160)
    parent_key: str | None = Field(None, max_length=64)
    industry_key: str = Field(max_length=64)
    description: str = Field("", max_length=1000)


class AdminNodeUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    seller_name: str | None = Field(None, min_length=2, max_length=160)
    description: str | None = Field(None, max_length=1000)
    examples: list[str] | None = Field(None, max_length=10)
    parent_key: str | None = Field(None, max_length=64)
    industry_key: str | None = Field(None, max_length=64)
    template_category: str | None = Field(None, max_length=64)
    services: list[list[str]] | None = Field(None, max_length=12)
    countries: list[str] | None = None
    is_active: bool | None = None
    pages: list[list[str]] | None = Field(None, max_length=8)
    planned_pages: list[str] | None = Field(None, max_length=8)
    features: list[str] | None = Field(None, max_length=10)


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID | None
    business_id: uuid.UUID | None
    suggested_key: str | None
    chosen_key: str | None
    kind: str
    comment: str | None
    created_at: datetime
    reviewed_at: datetime | None
    description: str | None = None  # what the seller wrote, contact details removed


class CodeSetSummary(BaseModel):
    system: str
    revision: str
    codes: int
    source: str
    imported_at: datetime | None


class QuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    prompt: str
    kind: str
    applies_to: list[str]
    options: list[dict[str, Any]]
    is_active: bool


class QuestionUpdate(BaseModel):
    prompt: str | None = Field(None, min_length=3, max_length=300)
    options: list[dict[str, Any]] | None = Field(None, max_length=10)
    applies_to: list[str] | None = None
    is_active: bool | None = None


class TaxonomyOverview(BaseModel):
    categories: int
    active_categories: int
    terms: int
    questions: int
    classified_businesses: int
    confirmed_businesses: int
    code_sets: list[CodeSetSummary]
    mappings: int
    runs_by_tier: dict[str, int]
    feedback: dict[str, int]
    seller_kept_suggestion: float | None
    unreviewed_feedback: int
