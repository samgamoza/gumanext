from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.api.deps import Admin, DbSession, StaffReader, actor_for
from app.domains.billing.currencies import CURRENCIES
from app.domains.billing.enums import PlanCode
from app.schemas.customer import PlanRead
from app.services.pricing_service import PricingService
from app.services.providers import providers

router = APIRouter(prefix="/billing", tags=["Billing"])


class CurrencyRead(BaseModel):
    code: str
    name: str
    symbol: str
    enabled: bool


class PlanPrices(BaseModel):
    code: PlanCode
    name: str
    prices: dict[str, int]  # cents a month, by currency


class BillingSettingsRead(BaseModel):
    currencies: list[CurrencyRead]
    default_currency: str
    home_currency: str  # businesses in the Philippines, unless their campaign has its own
    abroad_currency: str  # businesses outside the Philippines, unless their campaign has its own
    pesos_per_usd: float
    plans: list[PlanPrices]  # the paid ones
    online_payment: bool
    charged_in: list[str]  # what the payment gateway takes; other prices are charged as their value in pesos
    updated_at: datetime | None


class BillingSettingsWrite(BaseModel):
    enabled: list[str] = Field(description="currency codes that are turned on")
    default_currency: str = Field(min_length=3, max_length=3)
    pesos_per_usd: float = Field(ge=10, le=500)
    prices: dict[PlanCode, dict[str, int]] = Field(default_factory=dict, description="cents a month, by currency")


@router.get("/plans", response_model=list[PlanRead], summary="Public plan catalog, in the default currency")
def list_plans(db: DbSession) -> list[PlanRead]:
    return PricingService(db).catalog()


def _read(service: PricingService) -> BillingSettingsRead:
    settings, gateway = service.settings(), providers.payments
    return BillingSettingsRead(
        currencies=[CurrencyRead(code=code, name=name, symbol=symbol, enabled=code in settings.enabled_currencies)
                    for code, (name, symbol) in CURRENCIES.items()],
        default_currency=settings.default_currency, home_currency=service.home_currency(),
        abroad_currency=service.abroad_currency(),
        pesos_per_usd=settings.centavos_per_usd / 100,
        plans=[PlanPrices(code=p.code, name=p.name, prices={c: service.price(p, c) for c in CURRENCIES})
               for p in service.plans.active() if p.price_monthly_cents],
        online_payment=gateway is not None, charged_in=sorted(gateway.currencies) if gateway else [],
        updated_at=settings.updated_at)


@router.get("/settings", response_model=BillingSettingsRead, summary="Currencies, plan prices and the peso rate")
def get_settings(_: StaffReader, db: DbSession) -> BillingSettingsRead:
    return _read(PricingService(db))


@router.put("/settings", response_model=BillingSettingsRead,
            summary="Turn currencies on or off, choose the default, and set plan prices (admins)")
def update_settings(body: BillingSettingsWrite, request: Request, user: Admin, db: DbSession) -> BillingSettingsRead:
    service = PricingService(db)
    service.update_settings(enabled=body.enabled, default_currency=body.default_currency,
                            centavos_per_usd=round(body.pesos_per_usd * 100), prices=body.prices,
                            actor=actor_for(request, user))
    return _read(service)
