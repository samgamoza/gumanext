"""Customer Portal + Billing application services."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError, PaymentRequiredError, PermissionDeniedError, ValidationFailedError
from app.domains.analytics.enums import SiteEventType
from app.domains.audit.actions import AuditAction
from app.domains.billing.currencies import format_money
from app.domains.billing.enums import PaymentPurpose, PaymentStatus, PlanCode, SubscriptionStatus
from app.domains.billing.plans import ManualPaymentProvider
from app.domains.business_discovery import normalization as norm
from app.domains.sales import ActivityType
from app.domains.website_factory.enums import ContentSource, WebsiteStatus
from app.models import Customer, Lead, Payment, Plan, SiteEvent, Subscription, User, Website
from app.repositories.repositories import (
    CustomerRepository,
    PlanRepository,
    SubscriptionRepository,
    WebsiteRepository,
)
from app.schemas.analytics import DailyCount
from app.schemas.customer import (
    CustomerDashboard,
    CustomerProfileUpdate,
    DashboardStats,
    DashboardWebsite,
    LeadRead,
    SeoSummary,
)
from app.services.entitlements import refresh_site, site_waiting
from app.services.notifications import EmailMessage
from app.services.payment_gateways import PaidCheckout
from app.services.pricing_service import PricingService
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.services.publishing_service import PublishingService
from app.services.support import SYSTEM, Actor, EventType, audit, record_event
from app.workflows.website_generation import WebsiteGenerationWorkflow

logger = logging.getLogger("gumanext.billing")


class CustomerService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.customers = CustomerRepository(db)
        self.websites = WebsiteRepository(db)
        self.plans = PlanRepository(db)

    def for_user(self, user: User) -> Customer:
        """The owner's business. Staff are refused: anything not opened with `for_member` is the owner's alone."""
        customer = self.customers.by_user(user.id)
        if customer is None:
            from app.services.team_service import TeamService  # local import: avoid a cycle

            if TeamService(self.db, self.settings).membership(user.id) is not None:
                raise PermissionDeniedError("Only the business owner can do this", code="owner_only")
            raise NotFoundError("No claimed business is linked to this account yet", code="no_customer")
        return customer

    def for_member(self, user: User) -> Customer:
        """The business this person owns or was invited to help. For what staff may see and do."""
        from app.services.team_service import TeamService

        team = TeamService(self.db, self.settings)
        member = None if self.customers.by_user(user.id) else team.membership(user.id)
        if member is None:
            return self.for_user(user)
        if not team.has_seat(member):
            raise PermissionDeniedError("The business's current plan doesn't include your login. Ask the owner.",
                                        code="no_staff_seat")
        customer = self.customers.by_business(member.business_id)
        if customer is None:
            raise NotFoundError("This business has no owner account", code="no_customer")
        return customer

    def website(self, customer: Customer) -> Website:
        website = self.websites.by_business(customer.business_id)
        if website is None:
            raise NotFoundError("Website not found")
        return website

    def dashboard(self, customer: Customer) -> CustomerDashboard:
        website = self.websites.by_business(customer.business_id)
        # "Last 30 days" = today and the 29 UTC calendar days before it, so the totals and the daily chart agree.
        today = datetime.now(UTC).date()
        first_day = today - timedelta(days=29)
        since = datetime.combine(first_day, time.min, tzinfo=UTC)
        days = [first_day + timedelta(days=n) for n in range(30)]
        stats = DashboardStats(page_views_30d=0, leads_30d=0, phone_clicks_30d=0,
                               page_views_daily=[DailyCount(day=d, count=0) for d in days])
        leads: list[Lead] = []
        if website:
            counts = dict(
                self.db.execute(
                    select(SiteEvent.event_type, func.count())
                    .where(SiteEvent.website_id == website.id, SiteEvent.occurred_at >= since)
                    .group_by(SiteEvent.event_type)
                ).all()
            )
            leads_30d = self.db.scalar(
                select(func.count(Lead.id)).where(Lead.website_id == website.id, Lead.created_at >= since)
            ) or 0
            per_day: dict = {}
            for ts in self.db.scalars(select(SiteEvent.occurred_at).where(
                    SiteEvent.website_id == website.id, SiteEvent.event_type == SiteEventType.PAGE_VIEW,
                    SiteEvent.occurred_at >= since)):
                day = (ts if ts.tzinfo else ts.replace(tzinfo=UTC)).astimezone(UTC).date()
                per_day[day] = per_day.get(day, 0) + 1
            stats = DashboardStats(
                page_views_30d=counts.get(SiteEventType.PAGE_VIEW, 0),
                leads_30d=leads_30d,
                phone_clicks_30d=counts.get(SiteEventType.PHONE_CLICK, 0),
                page_views_daily=[DailyCount(day=d, count=per_day.get(d, 0)) for d in days],
            )
            leads = list(self.db.scalars(
                select(Lead).where(Lead.website_id == website.id).order_by(Lead.created_at.desc()).limit(5)
            ))
        business = customer.business
        plan = self.plans.get_or_404(customer.plan)
        pricing = PricingService(self.db)
        return CustomerDashboard(
            customer=customer,  # type: ignore[arg-type]
            business={
                "id": str(business.id), "name": business.name, "industry": business.industry,
                "description": business.description, "phone": business.phone, "email": business.email,
                "address": business.address, "city": business.city, "province": business.province,
                "facebook": business.facebook,
            },
            website=DashboardWebsite(
                id=website.id, subdomain=website.subdomain, url=website.url, status=website.status.value,
                version=website.version, quality_score=website.quality_score,
                seo_score=website.seo.seo_score if website.seo else None, published_at=website.published_at,
                site_waiting=site_waiting(self.db, customer.business_id),
            ) if website else None,
            plan=pricing.read(plan, pricing.for_customer(customer)),
            stats=stats,
            recent_leads=[LeadRead.model_validate(lead) for lead in leads],
            seo=SeoSummary(score=website.seo.audit["score"], content_gaps=website.seo.audit["content_gaps"])
            if website and website.seo and website.seo.audit else None,
        )

    def update_profile(self, customer: Customer, data: CustomerProfileUpdate, actor: Actor) -> Customer:
        business = customer.business
        changes = data.model_dump(exclude_unset=True, exclude={"republish"})
        if "phone" in changes:
            changes["phone"] = norm.normalize_phone(changes["phone"], self.settings.default_country_code)
        if "facebook" in changes:
            changes["facebook"] = norm.normalize_url(changes["facebook"])
        for field, value in changes.items():
            setattr(business, field, value)
        website = self.websites.by_business(business.id)
        if website:
            contact = self.websites.content_map(website.id).get("contact")
            if contact:
                synced = {k: changes[k] for k in ("phone", "email", "address", "facebook") if k in changes}
                contact.content = {**contact.content, **synced}
            WebsiteGenerationWorkflow(self.db, self.settings).refresh_business_facts(website)
            if data.republish and website.status == WebsiteStatus.PUBLISHED:
                PublishingService(self.db, self.settings).publish(website, actor, force=True)
        audit(self.db, actor, AuditAction.BUSINESS_UPDATED, "business", business.id,
              {"fields": sorted(changes), "by": "customer"})
        self.db.commit()
        return customer

    def remove_image_references(self, customer: Customer, asset_id: str, actor: Actor) -> None:
        """Before deleting an upload, drop it from the gallery/hero and republish if it was live."""
        website = self.websites.by_business(customer.business_id)
        if website is None:
            return
        changed = False
        for row in self.websites.content_map(website.id).values():
            content = dict(row.content)
            if isinstance(content.get("image"), dict) and content["image"].get("asset_id") == asset_id:
                content.pop("image")
                changed = True
            if isinstance(content.get("images"), list):
                kept = [i for i in content["images"] if i.get("asset_id") != asset_id]
                changed |= len(kept) != len(content["images"])
                content["images"] = kept
            row.content = content
        if changed:
            WebsiteGenerationWorkflow(self.db, self.settings).validate(website)
            if website.status == WebsiteStatus.PUBLISHED:
                PublishingService(self.db, self.settings).publish(website, actor, force=True)

    def leads(self, customer: Customer, limit: int = 100) -> list[Lead]:
        website = self.website(customer)
        return list(self.db.scalars(
            select(Lead).where(Lead.website_id == website.id).order_by(Lead.created_at.desc()).limit(limit)
        ))

    @staticmethod
    def content_source() -> ContentSource:
        return ContentSource.CUSTOMER


class BillingService:
    """Plans, periods and payments.

    Without a payment gateway (`PAYMENT_PROVIDER=manual`) a plan change is free and immediate. With one, a paid
    plan is prepaid by the period: `start_checkout` opens a checkout, and the plan starts (or its period is
    extended) when the gateway confirms the payment, by webhook or when the customer returns (`confirm`).
    `renewal_tick` emails the next period's checkout before the current one ends, marks an unpaid subscription
    past due, and moves it to Free once the grace days are over. Moving to Free never needs a payment.
    """

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.plans = PlanRepository(db)
        self.subscriptions = SubscriptionRepository(db)
        self.payment = ManualPaymentProvider()
        self.pricing = PricingService(db)

    @property
    def gateway(self):
        return providers.payments

    def current(self, customer: Customer) -> Subscription:
        subscription = self.subscriptions.current_for_customer(customer.id)
        if subscription is None:
            raise NotFoundError("No active subscription")
        return subscription

    def _plan(self, target: PlanCode) -> Plan:
        plan = self.plans.get(target)
        if plan is None or not plan.is_active:
            raise ValidationFailedError(f"Plan '{target.value}' is not available")
        return plan

    # --- Changing plan ----------------------------------------------------------------------------
    def change_plan(self, customer: Customer, target: PlanCode, actor: Actor) -> Subscription:
        plan = self._plan(target)
        if customer.plan == target:
            return self.current(customer)
        if plan.price_monthly_cents and self.gateway is not None:
            raise PaymentRequiredError(f"The {plan.name} plan starts when its first payment is received")
        subscription = self._switch(customer, plan, actor, provider=self.payment.name,
                                    provider_ref=self.payment.create_subscription(str(customer.id), target),
                                    currency=self.pricing.for_customer(customer))
        self.db.commit()
        return subscription

    def _switch(self, customer: Customer, plan: Plan, actor: Actor, *, provider: str,
                provider_ref: str | None, currency: str | None = None) -> Subscription:
        """Make `plan` the customer's plan from now, with everything that follows from it. Doesn't commit.
        A paid plan's `currency` is the one it renews in (Free has none, so the settings decide next time)."""
        target, previous = plan.code, customer.plan
        current = self.subscriptions.current_for_customer(customer.id)
        now = datetime.now(UTC)
        if current:
            current.status = SubscriptionStatus.CANCELED
            current.canceled_at = now
            if current.provider_ref and current.provider == self.payment.name:
                self.payment.cancel_subscription(current.provider_ref)
            self.db.flush()
        for open_payment in self._pending(customer):  # a checkout for the old situation must not be paid later
            open_payment.status = PaymentStatus.EXPIRED
        subscription = Subscription(
            customer_id=customer.id, plan_code=target, currency=currency or plan.currency,
            provider=provider, provider_ref=provider_ref,
            current_period_start=now,
            current_period_end=now + timedelta(days=self.settings.billing_period_days)
            if plan.price_monthly_cents else None,
        )
        self.db.add(subscription)
        customer.plan = target
        record_event(self.db, EventType.CUSTOMER_UPGRADED, "customer", customer.id,
                     {"from": previous.value, "to": target.value})
        self.db.flush()
        previous_plan = self.plans.get(previous)
        was_paid = bool(previous_plan and previous_plan.price_monthly_cents)
        if plan.price_monthly_cents or was_paid:  # the sales CRM tracks moves into and out of paid plans
            ProspectService(self.db).record(
                customer.business_id,
                ActivityType.SUBSCRIBED if plan.price_monthly_cents else ActivityType.CHURNED,
                external_id=f"subscription:{subscription.id}", occurred_at=now,
                data={"plan": target.value, "from": previous.value})
        # Plan changes add/remove booking & chat modules on the live site.
        refresh_site(self.db, self.settings, customer.business_id, actor)
        # Phase 5: a downgrade stops custom-domain serving and suspends business email.
        from app.services.domain_service import DomainService
        from app.services.mail_service import MailService

        DomainService(self.db, self.settings).enforce_plan(customer.business_id, actor)
        MailService(self.db, self.settings).enforce_plan(customer.business_id)
        audit(self.db, actor, AuditAction.SUBSCRIPTION_CHANGED, "customer", customer.id,
              {"from": previous.value, "to": target.value})
        return subscription

    # --- Paying -----------------------------------------------------------------------------------
    def _pending(self, customer: Customer) -> list[Payment]:
        return list(self.db.scalars(select(Payment).where(
            Payment.customer_id == customer.id, Payment.status == PaymentStatus.PENDING)
            .order_by(Payment.created_at.desc())))

    def pending_payment(self, customer: Customer) -> Payment | None:
        return next(iter(self._pending(customer)), None)

    def start_checkout(self, customer: Customer, target: PlanCode, actor: Actor) -> Payment:
        """Open a checkout for one period of `target`: a move to that plan, or a renewal of the current one."""
        # A plan that is no longer sold can still be renewed by whoever has it.
        plan = self.plans.get_or_404(target) if target == customer.plan else self._plan(target)
        if self.gateway is None:
            raise ValidationFailedError("Online payment is not set up; plans are changed directly")
        if not plan.price_monthly_cents:
            raise ValidationFailedError("The Free plan needs no payment")
        purpose = PaymentPurpose.RENEWAL if customer.plan == target else PaymentPurpose.UPGRADE
        payment = self._open_checkout(customer, plan, purpose)
        audit(self.db, actor, AuditAction.SUBSCRIPTION_CHANGED, "customer", customer.id,
              {"checkout": plan.code.value, "purpose": purpose.value, "amount_cents": payment.amount_cents})
        self.db.commit()
        return payment

    def _open_checkout(self, customer: Customer, plan: Plan, purpose: PaymentPurpose) -> Payment:
        for old in self._pending(customer):  # one open checkout per customer: the newest
            old.status = PaymentStatus.EXPIRED
        currency = self.pricing.for_customer(customer)
        price = self.pricing.price(plan, currency)
        charge = self.pricing.charge(price, currency)
        converted = charge.currency != currency
        payment = Payment(customer_id=customer.id, plan_code=plan.code, purpose=purpose,
                          amount_cents=charge.amount_cents, currency=charge.currency,
                          price_cents=price if converted else None, price_currency=currency if converted else None,
                          provider=self.gateway.name)
        self.db.add(payment)
        self.db.flush()
        portal = self.settings.frontend_url.rstrip("/")
        checkout = self.gateway.create_checkout(
            reference=str(payment.id),
            description=f"{BRAND} {plan.name} plan, {self.settings.billing_period_days} days",
            amount_cents=payment.amount_cents, currency=payment.currency, email=customer.user.email,
            success_url=f"{portal}/portal/billing?payment={payment.id}",
            cancel_url=f"{portal}/portal/billing?payment=cancelled")
        payment.provider_ref, payment.checkout_url = checkout.ref, checkout.url
        self.db.flush()
        return payment

    def confirm(self, customer: Customer, payment_id: uuid.UUID) -> Payment:
        """The customer is back from the checkout: ask the gateway whether it was paid (webhooks can be late)."""
        payment = self.db.get(Payment, payment_id)
        if payment is None or payment.customer_id != customer.id:
            raise NotFoundError("Payment not found")
        if payment.status is PaymentStatus.PENDING and payment.provider_ref and self.gateway is not None:
            paid = self.gateway.paid(payment.provider_ref)
            if paid is not None:
                self.apply_paid(paid)
        return payment

    def apply_paid(self, paid: PaidCheckout) -> str:
        """Record a payment the gateway confirmed and give the customer what they paid for. Safe to repeat.
        Returns what happened: applied, duplicate, unknown or mismatch."""
        payment = self.db.scalar(select(Payment).where(Payment.provider_ref == paid.ref).with_for_update())
        if payment is None:
            return "unknown"
        if payment.status is PaymentStatus.PAID:
            return "duplicate"
        if paid.amount_cents < payment.amount_cents or paid.currency != payment.currency.upper():
            logger.error("payment %s: gateway reports %s %s, expected %s %s", payment.id, paid.amount_cents,
                         paid.currency, payment.amount_cents, payment.currency)
            return "mismatch"
        customer = self.db.get(Customer, payment.customer_id)
        plan = self.plans.get(payment.plan_code)
        now = datetime.now(UTC)
        payment.status, payment.paid_at = PaymentStatus.PAID, now
        current = self.subscriptions.current_for_customer(customer.id)
        if current is not None and customer.plan == plan.code and current.current_period_end is not None:
            # Another period of the same plan: it starts when the paid-for one ends (or now, if that has passed).
            end = current.current_period_end
            end = end if end.tzinfo else end.replace(tzinfo=UTC)
            current.current_period_end = max(end, now) + timedelta(days=self.settings.billing_period_days)
            current.status = SubscriptionStatus.ACTIVE
        else:
            self._switch(customer, plan, SYSTEM, provider=payment.provider, provider_ref=payment.provider_ref,
                         currency=payment.price_currency or payment.currency)
            payment.status = PaymentStatus.PAID  # `_switch` expires open checkouts; this one is paid
        audit(self.db, SYSTEM, AuditAction.SUBSCRIPTION_CHANGED, "customer", customer.id,
              {"paid": payment.plan_code.value, "amount_cents": payment.amount_cents, "payment_id": str(payment.id)})
        self.db.commit()
        self._email(customer, f"Payment received: your {plan.name} plan is active",
                    f"Thank you. We received your payment of {_money(payment)} for the {plan.name} plan.\n\n"
                    f"It is paid until {self.current(customer).current_period_end:%B %d, %Y}.")
        return "applied"

    # --- Renewals ---------------------------------------------------------------------------------
    def renewal_tick(self, now: datetime | None = None) -> dict[str, int]:
        """Email renewal checkouts, mark unpaid subscriptions past due, and end them after the grace days."""
        stats = {"reminded": 0, "past_due": 0, "ended": 0}
        if self.gateway is None:
            return stats
        now = now or datetime.now(UTC)
        notice = timedelta(days=self.settings.billing_renewal_notice_days)
        grace = timedelta(days=self.settings.billing_grace_days)
        due = self.db.scalars(select(Subscription).where(
            Subscription.status.in_([SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE]),
            Subscription.provider == self.gateway.name, Subscription.current_period_end.is_not(None),
            Subscription.current_period_end <= now + notice)).all()
        for subscription in due:
            customer = self.db.get(Customer, subscription.customer_id)
            plan = self.plans.get(subscription.plan_code)
            end = subscription.current_period_end
            end = end if end.tzinfo else end.replace(tzinfo=UTC)
            try:
                if now > end + grace:
                    self._switch(customer, self._plan(PlanCode.FREE), SYSTEM, provider=self.payment.name,
                                 provider_ref=None)
                    self.db.commit()
                    self._email(customer, f"Your {plan.name} plan has ended",
                                f"We did not receive a payment for the {plan.name} plan, so your website is back "
                                f"on the Free plan. Your site stays online. You can choose a plan again any time "
                                f"from your portal:\n{self._portal()}")
                    stats["ended"] += 1
                    continue
                payment = self.pending_payment(customer)
                if payment is None or payment.purpose is not PaymentPurpose.RENEWAL:
                    payment = self._open_checkout(customer, plan, PaymentPurpose.RENEWAL)
                    self.db.commit()
                    self._email(customer, f"Renew your {plan.name} plan by {end:%B %d}",
                                f"Your {plan.name} plan is paid until {end:%B %d, %Y}. To keep it, pay "
                                f"{_money(payment)} for the next {self.settings.billing_period_days} days here:\n\n"
                                f"{payment.checkout_url}\n\nIf it is not paid within "
                                f"{self.settings.billing_grace_days} days after that date, your website moves to "
                                f"the Free plan. It stays online.")
                    stats["reminded"] += 1
                if now > end and subscription.status is SubscriptionStatus.ACTIVE:
                    subscription.status = SubscriptionStatus.PAST_DUE
                    self.db.commit()
                    self._email(customer, f"Payment overdue for your {plan.name} plan",
                                f"Your {plan.name} plan ended on {end:%B %d, %Y} and has not been renewed. Pay "
                                f"{_money(payment)} here to keep it:\n\n{payment.checkout_url}")
                    stats["past_due"] += 1
            except Exception:  # noqa: BLE001 - one customer's failure must not stop the others
                self.db.rollback()
                logger.exception("billing: renewal of subscription %s failed", subscription.id)
        return stats

    def _portal(self) -> str:
        return f"{self.settings.frontend_url.rstrip('/')}/portal/billing"

    def _email(self, customer: Customer, subject: str, text: str) -> None:
        try:
            if customer.user.email:
                providers.email.send(EmailMessage(to=customer.user.email, subject=subject,
                                                  text=f"{text}\n\n{BRAND}"))
            elif customer.user.phone:  # an SMS-only account: the same notice, by text
                providers.sms.send(customer.user.phone, f"{BRAND}: {subject}. {text}"[:480])
        except Exception:  # noqa: BLE001 - a notice that fails must not undo the billing change
            logger.exception("billing: email to customer %s failed", customer.id)


def _money(payment: Payment) -> str:
    charged = f"{payment.currency} {payment.amount_cents / 100:,.2f}"
    if payment.price_cents and payment.price_currency:
        return f"{charged} (the plan's price of {format_money(payment.price_cents, payment.price_currency)})"
    return charged
