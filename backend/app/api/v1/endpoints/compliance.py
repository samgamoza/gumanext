"""Countries a campaign can target, their contact rules, and the consent each business has given.

Reading is for staff; reviewing a country's rules is for admins (a reviewed rule decides who is contacted);
recording a consent needs what the business said, so it can be shown later.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field

from app.api.deps import Admin, AppSettings, DbSession, Staff, StaffReader, actor_for
from app.domains.compliance.contact_rules import (
    ConsentSource,
    ContactChannel,
    ContactRuleKind,
    ContactSubject,
    ai_call_locked,
    held_until_reviewed,
)
from app.domains.geo.countries import AiCalls, Country, country_choices, get_country
from app.domains.geo.regions import REGIONS
from app.services.contact_policy_service import ContactPolicyService
from app.services.discovery_service import DiscoveryService
from app.services.phone_line_service import PhoneLineService

router = APIRouter(tags=["Compliance"])


class CountryRead(BaseModel):
    code: str
    name: str
    calling_code: str
    timezone: str
    european: bool  # EU/EEA, Switzerland or UK
    needs_review: bool  # contact waits for consent until its rules are reviewed (everywhere but the Philippines)
    ai_calls: AiCalls  # what the law leaves open for an AI agent's call
    line_lookup: bool  # a number lookup service is configured (US AI calls need one)
    has_regions: bool  # a city may name its state or province
    sources: list[str]  # discovery source ids that cover it
    rules_reviewed: int  # of the 8 channel x kind-of-business rules
    rules_total: int


class ContactRuleRead(BaseModel):
    country: str
    channel: ContactChannel
    subject: ContactSubject
    rule: ContactRuleKind
    screening: str | None = None
    note: str | None = None
    source_url: str | None = None
    suggested: bool
    reviewed: bool
    reviewed_at: datetime | None = None
    effective: ContactRuleKind  # what is enforced now (an unreviewed European rule counts as consent required)
    locked: bool  # AI calls where the law always requires consent


class ContactRuleReview(BaseModel):
    rule: ContactRuleKind
    screening: str | None = Field(None, max_length=300)
    note: str | None = Field(None, max_length=2000)
    source_url: str | None = Field(None, max_length=500)


class ConsentRead(BaseModel):
    id: uuid.UUID
    channel: ContactChannel
    source: ConsentSource
    evidence: str | None
    granted_at: datetime
    withdrawn_at: datetime | None
    withdrawn_reason: str | None


class ConsentWrite(BaseModel):
    channel: ContactChannel
    evidence: str = Field(min_length=10, max_length=2000,
                          description="what the business said or wrote, when, and where it is kept")
    source: Literal["staff_recorded", "inbound_request"] = "staff_recorded"


class ConsentWithdraw(BaseModel):
    reason: str = Field(min_length=3, max_length=200)
    channels: list[ContactChannel] | None = None


def _rule_read(row, place: Country) -> ContactRuleRead:  # noqa: ANN001 - a CountryContactRule
    reviewed = row.reviewed_at is not None
    locked = row.channel is ContactChannel.AI_CALL and place.needs_review and ai_call_locked(place, row.subject)
    in_force = reviewed or not held_until_reviewed(place, row.channel)
    effective = row.rule if in_force else ContactRuleKind.CONSENT_REQUIRED
    if locked and effective is ContactRuleKind.ALLOWED:
        effective = ContactRuleKind.CONSENT_REQUIRED
    return ContactRuleRead(country=row.country, channel=row.channel, subject=row.subject, rule=row.rule,
                           screening=row.screening, note=row.note, source_url=row.source_url,
                           suggested=bool(row.suggested), reviewed=reviewed, reviewed_at=row.reviewed_at,
                           effective=effective, locked=locked)


@router.get("/discovery/countries", response_model=list[CountryRead], summary="Countries a campaign can target")
def countries(_: StaffReader, db: DbSession, settings: AppSettings) -> list[CountryRead]:
    sources = DiscoveryService(db, settings).sources()
    policy = ContactPolicyService(db)
    lookup = PhoneLineService(db, settings).configured
    out = []
    for c in country_choices():
        rows = policy.rules(c.code)
        out.append(CountryRead(code=c.code, name=c.name, calling_code=c.calling_code, timezone=c.timezone,
                               european=c.european, needs_review=c.needs_review, ai_calls=c.ai_calls,
                               line_lookup=lookup, has_regions=c.code in REGIONS,
                               sources=[s.id for s in sources
                                        if s.configured and (not s.countries or c.code in s.countries)],
                               rules_reviewed=sum(1 for r in rows if r.reviewed_at is not None),
                               rules_total=len(rows)))
    return out


@router.get("/compliance/contact-rules/{country}", response_model=list[ContactRuleRead],
            summary="How each channel may reach each kind of business in a country")
def contact_rules(country: str, _: StaffReader, db: DbSession) -> list[ContactRuleRead]:
    place = get_country(country)
    return [_rule_read(r, place) for r in ContactPolicyService(db).rules(place.code)]


@router.put("/compliance/contact-rules/{country}/{channel}/{subject}", response_model=ContactRuleRead,
            summary="Review a contact rule: from now on it is enforced (admins)")
def review_contact_rule(country: str, channel: ContactChannel, subject: ContactSubject, body: ContactRuleReview,
                        request: Request, user: Admin, db: DbSession) -> ContactRuleRead:
    place = get_country(country)
    row = ContactPolicyService(db).review(place.code, channel, subject, body.model_dump(exclude_unset=True),
                                          actor_for(request, user))
    return _rule_read(row, place)


@router.get("/businesses/{business_id}/consents", response_model=list[ConsentRead])
def business_consents(business_id: uuid.UUID, _: StaffReader, db: DbSession) -> list[ConsentRead]:
    policy = ContactPolicyService(db)
    policy.business_or_404(business_id)
    return [ConsentRead.model_validate(c, from_attributes=True) for c in policy.consents(business_id)]


@router.post("/businesses/{business_id}/consents", response_model=ConsentRead, status_code=status.HTTP_201_CREATED,
             summary="Record that a business agreed to be contacted on a channel, with what they said")
def record_consent(business_id: uuid.UUID, body: ConsentWrite, request: Request, user: Staff,
                   db: DbSession) -> ConsentRead:
    policy = ContactPolicyService(db)
    consent = policy.record_consent(policy.business_or_404(business_id), body.channel, ConsentSource(body.source),
                                    actor_for(request, user), evidence=body.evidence)
    db.commit()
    return ConsentRead.model_validate(consent, from_attributes=True)


@router.post("/businesses/{business_id}/consents/withdraw", summary="Withdraw a business's consent")
def withdraw_consent(business_id: uuid.UUID, body: ConsentWithdraw, request: Request, user: Staff,
                     db: DbSession) -> dict[str, int]:
    policy = ContactPolicyService(db)
    policy.business_or_404(business_id)
    count = policy.withdraw(business_id, actor_for(request, user), body.reason, body.channels)
    db.commit()
    return {"withdrawn": count}
