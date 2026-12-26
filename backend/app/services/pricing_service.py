"""Which currency a business sees plan prices in, what a plan costs in it, and the admin settings behind both.

The currency of a business, first match wins:

1. what a customer on a paid plan already pays in: changing a setting never moves someone to another currency;
2. the currency chosen for the discovery campaign that found the business, while that currency is turned on;
3. pesos in the Philippines and US dollars everywhere else, while they are turned on;
4. the default currency.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationFailedError
from app.domains.audit.actions import AuditAction
from app.domains.billing.currencies import (
    ABROAD_CURRENCY,
    CURRENCIES,
    DEFAULT_CENTAVOS_PER_USD,
    DEFAULT_CURRENCY,
    HOME_CURRENCY,
    convert,
)
from app.domains.billing.enums import PlanCode
from app.domains.geo.countries import HOME_COUNTRY
from app.models import BillingSettings, Business, Customer, DiscoveryCampaign, DiscoveryRun, Plan
from app.repositories.repositories import PlanRepository, SubscriptionRepository
from app.schemas.customer import PlanRead
from app.services.providers import providers
from app.services.support import Actor, audit

SETTINGS_ID = 1
MAX_PRICE_CENTS = 100_000_000


@dataclass(frozen=True)
class Charge:
    """What the payment gateway is asked for: the price itself, or its value in a currency the gateway takes."""

    amount_cents: int
    currency: str


class PricingService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.plans = PlanRepository(db)

    # --- Settings ---------------------------------------------------------------------------------
    def settings(self) -> BillingSettings:
        """The saved settings, or the defaults (not saved) until an admin changes them."""
        return self.db.get(BillingSettings, SETTINGS_ID) or BillingSettings(
            id=SETTINGS_ID, enabled_currencies=list(CURRENCIES), default_currency=DEFAULT_CURRENCY,
            centavos_per_usd=DEFAULT_CENTAVOS_PER_USD)

    def update_settings(self, *, enabled: list[str], default_currency: str, centavos_per_usd: int,
                        prices: dict[PlanCode, dict[str, int]], actor: Actor) -> BillingSettings:
        unknown = [c for c in [*enabled, default_currency] if c not in CURRENCIES]
        if unknown:
            raise ValidationFailedError(f"Unknown currency: {', '.join(sorted(set(unknown)))}")
        enabled = [c for c in CURRENCIES if c in enabled]
        if not enabled:
            raise ValidationFailedError("Keep at least one currency turned on")
        if default_currency not in enabled:
            raise ValidationFailedError(f"{CURRENCIES[default_currency][0]} is the default, so it must be turned on")

        changed: dict[str, object] = {}
        for plan in self.plans.active():
            for currency, cents in prices.get(plan.code, {}).items():
                if currency not in CURRENCIES:
                    raise ValidationFailedError(f"Unknown currency: {currency}")
                if not plan.price_monthly_cents:
                    raise ValidationFailedError(f"The {plan.name} plan has no price")
                if not 0 < cents <= MAX_PRICE_CENTS:
                    raise ValidationFailedError(f"The {plan.name} plan needs a {currency} price above zero")
                before = self.price(plan, currency)
                if cents == before and (currency == plan.currency or currency in plan.other_prices):
                    continue
                if currency == plan.currency:
                    plan.price_monthly_cents = cents
                else:
                    plan.other_prices = {**plan.other_prices, currency: cents}
                changed[f"{plan.code.value} {currency}"] = [before, cents]

        settings = self.settings()
        for field, value in (("enabled_currencies", enabled), ("default_currency", default_currency),
                             ("centavos_per_usd", centavos_per_usd)):
            if getattr(settings, field) != value:
                changed[field] = [getattr(settings, field), value]
                setattr(settings, field, value)
        settings.updated_by = actor.user_id
        self.db.add(settings)
        if changed:
            audit(self.db, actor, AuditAction.BILLING_SETTINGS_UPDATED, "billing_settings", SETTINGS_ID, changed)
        self.db.commit()
        return settings

    def set_campaign_currency(self, campaign: DiscoveryCampaign, currency: str | None, actor: Actor) -> None:
        """None: follow the default currency."""
        if currency is not None:
            if currency not in CURRENCIES:
                raise ValidationFailedError(f"Unknown currency: {currency}")
            if currency not in self.settings().enabled_currencies:
                raise ValidationFailedError(f"{CURRENCIES[currency][0]} prices are turned off in Settings")
        if campaign.currency != currency:
            audit(self.db, actor, AuditAction.DISCOVERY_CAMPAIGN_UPDATED, "discovery_campaign", campaign.id,
                  {"currency": [campaign.currency, currency]})
            campaign.currency = currency
        self.db.commit()

    # --- Whose currency ---------------------------------------------------------------------------
    def for_business(self, business_id: uuid.UUID) -> str:
        country, chosen = self.db.execute(
            select(Business.country, DiscoveryCampaign.currency)
            .outerjoin(DiscoveryRun, Business.discovery_run_id == DiscoveryRun.id)
            .outerjoin(DiscoveryCampaign, DiscoveryRun.campaign_id == DiscoveryCampaign.id)
            .where(Business.id == business_id)).one()
        if chosen in self.settings().enabled_currencies:
            return chosen
        return self.home_currency() if country in (None, HOME_COUNTRY) else self.abroad_currency()

    def home_currency(self) -> str:
        return self._if_enabled(HOME_CURRENCY)

    def abroad_currency(self) -> str:
        return self._if_enabled(ABROAD_CURRENCY)

    def _if_enabled(self, currency: str) -> str:
        settings = self.settings()
        return currency if currency in settings.enabled_currencies else settings.default_currency

    def for_customer(self, customer: Customer) -> str:
        plan = self.plans.get(customer.plan)
        if plan is not None and plan.price_monthly_cents:
            current = SubscriptionRepository(self.db).current_for_customer(customer.id)
            if current is not None:
                return current.currency
        return self.for_business(customer.business_id)

    # --- Prices -----------------------------------------------------------------------------------
    def price(self, plan: Plan, currency: str) -> int:
        """A month of `plan` in `currency`. One nobody has priced yet is worth its peso price at today's rate."""
        if not plan.price_monthly_cents or currency == plan.currency:
            return plan.price_monthly_cents
        return (plan.other_prices or {}).get(currency) or self.convert(
            plan.price_monthly_cents, plan.currency, currency)

    def convert(self, cents: int, source: str, target: str) -> int:
        return convert(cents, source, target, self.settings().centavos_per_usd)

    def charge(self, cents: int, currency: str) -> Charge:
        gateway = providers.payments
        if gateway is None or currency in gateway.currencies:
            return Charge(cents, currency)
        return Charge(self.convert(cents, currency, HOME_CURRENCY), HOME_CURRENCY)

    def read(self, plan: Plan, currency: str) -> PlanRead:
        cents = self.price(plan, currency)
        charge = self.charge(cents, currency)
        return PlanRead.model_validate(plan).model_copy(update={
            "price_monthly_cents": cents, "currency": currency,
            "charge": {"amount_cents": charge.amount_cents, "currency": charge.currency}
            if cents and charge.currency != currency else None})

    def catalog(self, currency: str | None = None, keeping: PlanCode | None = None) -> list[PlanRead]:
        """The plans on offer, plus the one in `keeping`: a customer's own plan, even if it is no longer sold."""
        currency = currency or self.settings().default_currency
        plans = list(self.plans.active())
        own = self.plans.get(keeping) if keeping else None
        if own is not None and own not in plans:
            plans = sorted([*plans, own], key=lambda p: p.sort_order)
        return [self.read(plan, currency) for plan in plans]
