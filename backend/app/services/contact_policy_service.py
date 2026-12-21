"""Applies the country contact rules (app.domains.compliance.contact_rules) to real businesses.

`permits` is the one question every outbound channel asks before it acts. `record_consent` is how a yes gets
on record: from a call outcome, or from staff, always with what the business said. Rules are seeded from the
suggestions as unreviewed rows; a member of staff reviewing one is what makes it take effect.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationFailedError
from app.domains.audit.actions import AuditAction
from app.domains.compliance.contact_rules import (
    SUGGESTED,
    ConsentSource,
    ContactChannel,
    ContactDecision,
    ContactRuleKind,
    ContactSubject,
    RuleRecord,
    ai_call_locked,
    decide,
    subject_of,
)
from app.domains.geo.countries import AiCalls, country_or_home, get_country
from app.domains.taxonomy.seed import load_seed, seed_index
from app.models import Business, ContactConsent, CountryContactRule
from app.services.phone_line_service import PhoneLineService
from app.services.support import Actor, audit

# The outbound engine's playbook channels, as contact channels.
PLAYBOOK_CHANNELS: dict[str, ContactChannel] = {
    "email": ContactChannel.EMAIL, "sms": ContactChannel.SMS,
    "ai_call": ContactChannel.AI_CALL, "call_task": ContactChannel.HUMAN_CALL,
}


def _in_health_care(business: Business) -> bool:
    """47 CFR 64.1200(a)(1) protects lines of doctors' offices and health care facilities even when they are
    landlines."""
    key = seed_index().classify_name(business.name, business.industry)[0]
    return key == "pharmacy" or any(n.key == key and "health" in (n.key, n.parent_key) for n in load_seed().nodes)


class ContactPolicyService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- the question -----------------------------------------------------------------------------
    def permits(self, business: Business, channel: ContactChannel) -> ContactDecision:
        country = business.country or "PH"
        subject = subject_of(business.sole_trader, country)
        row = self.rule(country, channel, subject)
        stored = RuleRecord(row.rule, row.reviewed_at is not None) if row is not None else None
        decision = decide(country, channel, subject, stored, self.has_consent(business.id, channel))
        if decision.allowed or channel is not ContactChannel.AI_CALL \
                or country_or_home(country).ai_calls is not AiCalls.LANDLINE:
            return decision
        return self._landline_call(business, country) or decision

    def country_allows(self, country: str, channel: ContactChannel) -> bool:
        """Would a business in this country, with nothing known about it and no consent, be allowed this
        channel today? False while the country's rule is unreviewed. A cheap pre-check; `permits` decides."""
        subject = subject_of(None, country)
        row = self.rule(country, channel, subject)
        stored = RuleRecord(row.rule, row.reviewed_at is not None) if row is not None else None
        return decide(country, channel, subject, stored, False).allowed

    def _landline_call(self, business: Business, country: str) -> ContactDecision | None:
        """A US AI call without consent: only when the reviewed rule allows it for companies, the business isn't
        known to be a sole trader or in health care, and its number is a confirmed business landline. The paid
        number lookup comes last, so it is only spent on a call it can decide."""
        row = self.rule(country, ContactChannel.AI_CALL, ContactSubject.COMPANY)
        if row is None or row.reviewed_at is None or row.rule is not ContactRuleKind.ALLOWED \
                or business.sole_trader is True or _in_health_care(business) \
                or not PhoneLineService(self.db).is_business_landline(business.phone):
            return None
        return decide(country, ContactChannel.AI_CALL, ContactSubject.COMPANY, RuleRecord(row.rule, True), False,
                      business_landline=True)

    def rule(self, country: str, channel: ContactChannel, subject: ContactSubject) -> CountryContactRule | None:
        return self.db.scalar(select(CountryContactRule).where(
            CountryContactRule.country == country.upper(), CountryContactRule.channel == channel,
            CountryContactRule.subject == subject))

    def has_consent(self, business_id: uuid.UUID, channel: ContactChannel) -> bool:
        return self.db.scalar(select(ContactConsent.id).where(
            ContactConsent.business_id == business_id, ContactConsent.channel == channel,
            ContactConsent.withdrawn_at.is_(None)).limit(1)) is not None

    # --- consent ----------------------------------------------------------------------------------
    def record_consent(self, business: Business, channel: ContactChannel, source: ConsentSource, actor: Actor, *,
                       evidence: str | None = None, at: datetime | None = None) -> ContactConsent:
        """A yes, on record. Doesn't commit. Staff must say what the business said or wrote."""
        if source is ConsentSource.STAFF_RECORDED and not (evidence or "").strip():
            raise ValidationFailedError("Say what the business said or wrote, and when, so the consent can be shown")
        existing = self.db.scalar(select(ContactConsent).where(
            ContactConsent.business_id == business.id, ContactConsent.channel == channel,
            ContactConsent.withdrawn_at.is_(None)))
        if existing is not None:
            return existing
        consent = ContactConsent(business_id=business.id, channel=channel, source=source,
                                 evidence=(evidence or None) and evidence[:2000], granted_at=at or datetime.now(UTC),
                                 recorded_by=actor.user_id)
        self.db.add(consent)
        self.db.flush()
        audit(self.db, actor, AuditAction.CONSENT_RECORDED, "business", business.id,
              {"channel": channel.value, "source": source.value})
        return consent

    def withdraw(self, business_id: uuid.UUID, actor: Actor, reason: str,
                 channels: Sequence[ContactChannel] | None = None) -> int:
        """Withdraw consent (all channels by default), e.g. when they ask not to be contacted. Doesn't commit."""
        stmt = select(ContactConsent).where(ContactConsent.business_id == business_id,
                                            ContactConsent.withdrawn_at.is_(None))
        if channels:
            stmt = stmt.where(ContactConsent.channel.in_(list(channels)))
        rows = list(self.db.scalars(stmt))
        now = datetime.now(UTC)
        for row in rows:
            row.withdrawn_at, row.withdrawn_reason = now, reason[:200]
        if rows:
            audit(self.db, actor, AuditAction.CONSENT_WITHDRAWN, "business", business_id,
                  {"reason": reason[:200], "channels": [r.channel.value for r in rows]})
        return len(rows)

    def consents(self, business_id: uuid.UUID) -> Sequence[ContactConsent]:
        return self.db.scalars(select(ContactConsent).where(ContactConsent.business_id == business_id)
                               .order_by(ContactConsent.granted_at.desc())).all()

    # --- rules ------------------------------------------------------------------------------------
    def seed_suggestions(self) -> int:
        """Add the suggested rules that aren't there yet, unreviewed. Never touches a row staff have edited."""
        added = 0
        for country, rules in SUGGESTED.items():
            for (channel, subject), suggestion in rules.items():
                if self.rule(country, channel, subject) is None:
                    self.db.add(CountryContactRule(country=country, channel=channel, subject=subject,
                                                   rule=suggestion.rule, screening=suggestion.screening,
                                                   note=suggestion.note or None, suggested=True))
                    added += 1
        self.db.flush()
        return added

    def rules(self, country: str) -> list[CountryContactRule]:
        """Every channel and kind of business for `country`: stored rows, with unstored ones as blank defaults."""
        code = get_country(country).code
        stored = {(r.channel, r.subject): r for r in self.db.scalars(
            select(CountryContactRule).where(CountryContactRule.country == code))}
        out = []
        for channel in ContactChannel:
            for subject in ContactSubject:
                out.append(stored.get((channel, subject)) or CountryContactRule(
                    country=code, channel=channel, subject=subject, rule=ContactRuleKind.CONSENT_REQUIRED,
                    suggested=False))
        return out

    def review(self, country: str, channel: ContactChannel, subject: ContactSubject, data: dict[str, Any],
               actor: Actor) -> CountryContactRule:
        """Staff confirm or change a rule; from now on it is enforced. Commits."""
        place = get_country(country)
        rule = ContactRuleKind(data["rule"])
        if channel is ContactChannel.AI_CALL and rule is ContactRuleKind.ALLOWED and ai_call_locked(place, subject):
            who = " to a sole trader" if place.ai_calls is AiCalls.LANDLINE else ""
            raise ValidationFailedError(f"In {place.name} an automated (AI) call{who} always needs prior consent")
        row = self.rule(place.code, channel, subject)
        if row is None:
            row = CountryContactRule(country=place.code, channel=channel, subject=subject, rule=rule)
            self.db.add(row)
        before = {"rule": row.rule.value if row.rule else None, "reviewed": row.reviewed_at is not None}
        row.rule = rule
        for field in ("screening", "note", "source_url"):
            if field in data:
                setattr(row, field, (data[field] or None) and str(data[field])[:2000])
        row.suggested = False
        row.reviewed_by, row.reviewed_at = actor.user_id, datetime.now(UTC)
        self.db.flush()
        audit(self.db, actor, AuditAction.CONTACT_RULE_REVIEWED, "country_contact_rule", row.id,
              {"country": place.code, "channel": channel.value, "subject": subject.value, "rule": rule.value,
               "before": before})
        self.db.commit()
        return row

    def business_or_404(self, business_id: uuid.UUID) -> Business:
        business = self.db.get(Business, business_id)
        if business is None:
            raise NotFoundError("Business not found")
        return business
