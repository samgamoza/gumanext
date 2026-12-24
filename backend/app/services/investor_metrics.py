"""The company's own numbers, each with the definition it was counted by.

A value is `None` when it can't be known yet, with the reason beside it, and never a guess or a stand-in zero. Zero
means we looked and there were none.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domains.audit.actions import AuditAction
from app.domains.billing.enums import PaymentStatus, SubscriptionStatus
from app.domains.claims.enums import ClaimStatus
from app.domains.crm.enums import ContactSource
from app.domains.customers.enums import UserRole
from app.domains.usage.events import UsageKind
from app.models import (
    AIGeneration,
    AuditLog,
    ChatConversation,
    ChatMessage,
    Claim,
    ClaimLink,
    Contact,
    Customer,
    Payment,
    Plan,
    ProviderUsage,
    SiteEvent,
    Subscription,
    UsageEvent,
    User,
    Website,
)
from app.services.chat_notifications import ANSWER_STRATEGIES
from app.services.pricing_service import PricingService
from app.services.usage_service import UsageService

ACTIVATION_DAYS = 14


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def metric(key: str, label: str, value: float | int | None, definition: str, *, unit: str = "count",
           missing: str | None = None) -> dict[str, Any]:
    return {"key": key, "label": label, "value": value, "unit": unit, "definition": definition,
            "missing": missing if value is None else None}


class InvestorMetrics:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.pricing = PricingService(db)

    def _n(self, stmt) -> int:
        return int(self.db.scalar(stmt) or 0)

    def report(self, days: int = 30, now: datetime | None = None) -> dict[str, Any]:
        now = now or datetime.now(UTC)
        start = now - timedelta(days=days)
        currency = self.pricing.settings().default_currency
        money = self._subscriptions(start, currency)
        return {
            "days": days, "currency": currency, "ai_cost_currency": self.settings.ai_cost_currency,
            "sections": [
                {"key": "acquisition", "title": "Acquisition", "metrics": self._acquisition(start, now)},
                {"key": "engagement", "title": "Engagement", "metrics": self._engagement(start)},
                {"key": "monetization", "title": "Monetization", "metrics": self._monetization(start, money)},
                {"key": "unit_economics", "title": "Unit economics", "metrics": self._costs(start, money)},
            ],
        }

    # --- Acquisition ---------------------------------------------------------------------------------
    def _acquisition(self, start: datetime, now: datetime) -> list[dict[str, Any]]:
        claimed = self._n(select(func.count(Claim.id)).where(Claim.status == ClaimStatus.APPROVED,
                                                             Claim.verified_at >= start))
        attempts = self._n(select(func.count(Claim.id)).where(Claim.created_at >= start))
        rate, reached, cohort = self._activation(now)
        return [
            metric("websites_generated", "Websites made",
                   self._n(select(func.count(Website.id)).where(Website.generated_at >= start)),
                   "Websites whose latest version was made in this period."),
            metric("previews_opened", "Private previews opened",
                   self._n(select(func.count(ClaimLink.id)).where(ClaimLink.first_opened_at >= start)),
                   "Private claim links opened for the first time. A link opened again isn't counted again."),
            metric("claim_attempts", "Claims started", attempts, "Claims begun, whether or not they were finished."),
            metric("claims", "Claims completed", claimed,
                   "Claims verified and approved, so the business has an owner."),
            metric("activated", "Activated businesses", reached if cohort else None,
                   f"Businesses whose assistant answered a customer within {ACTIVATION_DAYS} days of the claim. "
                   f"Counted over the claims that are at least {ACTIVATION_DAYS} days old.",
                   missing=f"No claim is {ACTIVATION_DAYS} days old yet."),
            metric("activation_rate", "Activation rate", rate, "Activated businesses divided by those claims.",
                   unit="percent", missing=f"No claim is {ACTIVATION_DAYS} days old yet."),
        ]

    def _activation(self, now: datetime) -> tuple[float | None, int, int]:
        cohort = {b: _aware(at) for b, at in self.db.execute(
            select(Customer.business_id, Customer.activated_at)
            .where(Customer.activated_at <= now - timedelta(days=ACTIVATION_DAYS))).all()}
        if not cohort:
            return None, 0, 0
        first = {b: _aware(at) for b, at in self.db.execute(
            select(ChatConversation.business_id, func.min(ChatMessage.created_at)).join(ChatConversation).where(
                ChatConversation.channel == "site", ChatMessage.role == "assistant",
                ChatMessage.strategy.in_((*ANSWER_STRATEGIES, "booking")))
            .group_by(ChatConversation.business_id)).all()}
        reached = sum(1 for b, at in cohort.items() if b in first and first[b] <= at + timedelta(days=ACTIVATION_DAYS))
        return round(100 * reached / len(cohort), 1), reached, len(cohort)

    # --- Engagement ----------------------------------------------------------------------------------
    def _engagement(self, start: datetime) -> list[dict[str, Any]]:
        used = dict(self.db.execute(select(UsageEvent.kind, func.count()).where(
            UsageEvent.occurred_at >= start, UsageEvent.voided_at.is_(None)).group_by(UsageEvent.kind)).all())
        by_customers = (AuditLog.actor_role == UserRole.CUSTOMER.value, AuditLog.created_at >= start)
        owners = set(self.db.scalars(select(Customer.business_id).join(User, Customer.user_id == User.id)
                                     .where(User.last_login_at >= start)))
        contacted = set(self.db.scalars(select(Contact.business_id).join(
            Customer, Customer.business_id == Contact.business_id).where(
            Contact.last_activity_at >= start, Contact.source != ContactSource.MANUAL).distinct()))
        return [
            metric("active_businesses", "Active businesses", len(owners | contacted),
                   "Claimed businesses whose owner signed in, or that heard from a customer, in this period."),
            metric("website_edits", "Website edits by owners",
                   self._n(select(func.count(AuditLog.id)).where(
                       *by_customers, AuditLog.action.in_([AuditAction.CONTENT_UPDATED.value,
                                                           AuditAction.BUSINESS_UPDATED.value]))),
                   "Times an owner saved changes to their website or business details."),
            metric("site_visits", "Website page views",
                   self._n(select(func.count(SiteEvent.id)).where(SiteEvent.event_type == "page_view",
                                                                  SiteEvent.occurred_at >= start)),
                   "Pages opened on published websites."),
            metric("conversations", "Assistant conversations", used.get(UsageKind.AI_CONVERSATION.value, 0),
                   "Visitors who started a conversation with a website assistant."),
            metric("inquiries", "New customer inquiries",
                   self._n(select(func.count(Contact.id)).where(Contact.created_at >= start,
                                                                Contact.source != ContactSource.MANUAL)),
                   "New people who wrote in, booked, chatted or called. One person counts once per business."),
            metric("booking_requests", "Booking requests", used.get(UsageKind.BOOKING_REQUESTED.value, 0),
                   "Bookings asked for on websites, in chats and by phone."),
            metric("bookings_completed", "Bookings completed", used.get(UsageKind.BOOKING_COMPLETED.value, 0),
                   "Bookings the business marked as done after their time."),
        ]

    # --- Money ---------------------------------------------------------------------------------------
    def _subscriptions(self, start: datetime, currency: str) -> dict[str, Any]:
        """Walk each customer's subscriptions in order. Prices are today's list prices, turned into one currency."""
        plans = {p.code: p for p in self.db.scalars(select(Plan))}

        def monthly(sub: Subscription) -> int:
            plan = plans.get(sub.plan_code)
            if plan is None or not plan.price_monthly_cents:
                return 0
            return self.pricing.convert(self.pricing.price(plan, sub.currency), sub.currency, currency)

        history: dict[Any, list[Subscription]] = {}
        for sub in self.db.scalars(select(Subscription).order_by(Subscription.created_at,
                                                                 Subscription.current_period_start)):
            history.setdefault(sub.customer_id, []).append(sub)
        out: dict[str, Any] = {"mrr": 0, "paying": 0, "ever_paid": 0, "customers": self._n(
            select(func.count(Customer.id))), "new_paid": 0, "cancelled": 0, "expansion": 0, "contraction": 0}
        for subs in history.values():
            subs.sort(key=lambda s: _aware(s.current_period_start))
            out["ever_paid"] += any(monthly(s) for s in subs)
            last = subs[-1]
            if monthly(last) and last.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE):
                out["paying"] += 1
                out["mrr"] += monthly(last)
            for before, after in zip([None, *subs], subs, strict=False):
                if _aware(after.created_at) < start:
                    continue
                was, now_pays = monthly(before) if before is not None else 0, monthly(after)
                if now_pays and not was:
                    out["new_paid"] += 1
                elif was and not now_pays:
                    out["cancelled"] += 1
                elif now_pays > was:
                    out["expansion"] += now_pays - was
                elif was > now_pays:
                    out["contraction"] += was - now_pays
        return out

    def _monetization(self, start: datetime, money: dict[str, Any]) -> list[dict[str, Any]]:
        customers = money["customers"]
        return [
            metric("paying", "Paying businesses", money["paying"],
                   "Businesses on a paid plan now, including those whose renewal is late but still in its grace days."),
            metric("conversion", "Free to paid", round(100 * money["ever_paid"] / customers, 1) if customers else None,
                   "Claimed businesses that have ever been on a paid plan, out of all claimed businesses.",
                   unit="percent", missing="No business has been claimed yet."),
            metric("mrr", "Monthly recurring revenue", money["mrr"],
                   "Paying businesses times the monthly price of their plan, at today's prices. Not money received."
                   + ("" if self._online_payment() else " Online payment is off, so plans are changed without paying."),
                   unit="money"),
            metric("received", "Payments received", self._received(start) if self._online_payment() else None,
                   "Checkouts paid in this period.", unit="money", missing="Online payment is not set up."),
            metric("new_paid", "Upgrades from Free", money["new_paid"], "Moves from Free to a paid plan."),
            metric("cancelled", "Cancellations", money["cancelled"], "Moves from a paid plan back to Free."),
            metric("expansion", "Revenue expansion", money["expansion"],
                   "Extra monthly revenue from businesses that moved from one paid plan to a dearer one.",
                   unit="money"),
            metric("contraction", "Revenue contraction", money["contraction"],
                   "Monthly revenue lost to moves from one paid plan to a cheaper one.", unit="money"),
        ]

    def _online_payment(self) -> bool:
        return self.settings.payment_provider != "manual"

    def _received(self, start: datetime) -> int:
        currency = self.pricing.settings().default_currency
        return sum(self.pricing.convert(cents, paid_in, currency) for cents, paid_in in self.db.execute(
            select(Payment.amount_cents, Payment.currency).where(Payment.status == PaymentStatus.PAID,
                                                                 Payment.paid_at >= start)).all())

    # --- Costs ---------------------------------------------------------------------------------------
    def _costs(self, start: datetime, money: dict[str, Any]) -> list[dict[str, Any]]:
        usage = UsageService(self.db, self.settings)
        assistant = self.db.execute(select(func.count(), func.sum(UsageEvent.prompt_tokens),
                                           func.sum(UsageEvent.completion_tokens)).where(
            UsageEvent.kind == UsageKind.AI_ACTION.value, UsageEvent.occurred_at >= start)).one()
        writing = self.db.execute(select(func.count(), func.sum(AIGeneration.prompt_tokens),
                                         func.sum(AIGeneration.completion_tokens)).where(
            AIGeneration.created_at >= start)).one()
        no_rate = "The model's price isn't set (LLM_INPUT_COST_MICROS_PER_1K_TOKENS and the output one)."
        paying = money["paying"]
        hosting, support = self.settings.monthly_hosting_cost_cents, self.settings.monthly_support_cost_cents
        return [
            metric("ai_calls", "AI model calls", assistant[0] + writing[0],
                   "Requests to the AI model by assistants and by website writing."),
            metric("ai_assistant_cost", "AI cost: assistants",
                   usage.price(int(assistant[1] or 0), int(assistant[2] or 0)),
                   "Tokens used by assistants, at the configured price. An estimate.", unit="micros", missing=no_rate),
            metric("ai_generation_cost", "AI cost: making websites",
                   usage.price(int(writing[1] or 0), int(writing[2] or 0)),
                   "Tokens used to write website text, at the configured price. An estimate.", unit="micros",
                   missing=no_rate),
            metric("data_cost", "Business data costs",
                   self._n(select(func.sum(ProviderUsage.cost_micros)).where(ProviderUsage.created_at >= start)),
                   "Paid lookups while finding businesses, at the configured price per request.", unit="micros"),
            metric("hosting_cost", "Hosting, per month", hosting, "Typed in by the team.", unit="money",
                   missing="Not set (MONTHLY_HOSTING_COST_CENTS)."),
            metric("support_cost", "Support, per month", support, "Typed in by the team.", unit="money",
                   missing="Not set (MONTHLY_SUPPORT_COST_CENTS)."),
            metric("revenue_per_paying", "Revenue per paying business", money["mrr"] // paying if paying else None,
                   "Monthly recurring revenue divided by paying businesses.", unit="money",
                   missing="No business is on a paid plan yet."),
            metric("gross_margin", "Gross margin", None,
                   "Revenue left after AI, data, hosting and support costs.", unit="percent",
                   missing="Worked out by hand for now: the costs above are estimates, in more than one currency, and "
                           "don't include payment or message fees."),
        ]
