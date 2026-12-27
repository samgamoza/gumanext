"""Plan prices in pesos or dollars: the admin setting, a campaign's own currency, and what customers are charged."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db.seed import seed_plans
from app.domains.billing.currencies import convert, format_money
from app.models import AuditLog, Business, Customer, DiscoveryCampaign, DiscoveryRun, Payment, Subscription
from app.services.customer_service import BillingService
from app.services.pricing_service import PricingService
from app.services.providers import providers
from app.services.support import SYSTEM
from tests.api.test_payments import CUSTOMER, gateway, owner  # noqa: F401 - fixtures

SETTINGS = "/api/v1/billing/settings"


def save(client, headers, **changes):
    now = client.get(SETTINGS, headers=headers).json()
    body = {"enabled": [c["code"] for c in now["currencies"] if c["enabled"]],
            "default_currency": now["default_currency"], "pesos_per_usd": now["pesos_per_usd"],
            "prices": {p["code"]: p["prices"] for p in now["plans"]}, **changes}
    return client.put(SETTINGS, headers=headers, json=body)


def public_prices(client) -> dict[str, tuple[int, str]]:
    return {p["code"]: (p["price_monthly_cents"], p["currency"]) for p in client.get("/api/v1/billing/plans").json()}


@pytest.fixture
def campaign(db, published_site) -> DiscoveryCampaign:
    """The campaign that found the published site's business."""
    campaign = DiscoveryCampaign(name="Pampanga trades", cities=["Angeles City"], categories=["plumbing"],
                                 sources=["osm"])
    db.add(campaign)
    db.flush()
    run = DiscoveryRun(source="osm", campaign_id=campaign.id)
    db.add(run)
    db.flush()
    db.scalars(select(Business)).one().discovery_run_id = run.id
    db.commit()
    return campaign


def test_conversion_rounds_to_the_nearest_cent():
    assert convert(800, "USD", "PHP", 6415) == 51320
    assert convert(49900, "PHP", "USD", 6415) == 778
    assert convert(5, "PHP", "PHP", 6415) == 5
    assert (format_money(49900, "PHP"), format_money(750, "USD"), format_money(230000, "usd")) == (
        "₱499", "$7.50", "$2,300")


def test_switching_the_default_changes_the_public_prices_and_back(client, admin_headers, db):
    prices = public_prices(client)  # dollars until an admin chooses otherwise
    assert prices["professional"] == (1000, "USD") and prices["business"] == (2900, "USD")
    assert prices["free"] == (0, "USD")
    saved = save(client, admin_headers, default_currency="PHP")
    assert saved.status_code == 200 and saved.json()["default_currency"] == "PHP"
    assert public_prices(client)["professional"] == (64900, "PHP")
    log = db.scalars(select(AuditLog).where(AuditLog.action == "billing.settings_updated")).one()
    assert log.data == {"default_currency": ["USD", "PHP"]}

    save(client, admin_headers, default_currency="USD")
    assert public_prices(client)["professional"] == (1000, "USD")


def test_admin_prices_survive_the_next_deploy(client, admin_headers, db):
    assert save(client, admin_headers, prices={"professional": {"PHP": 59900, "USD": 999}}).status_code == 200
    seed_plans(db)  # every deploy seeds the catalog again
    assert public_prices(client)["professional"] == (999, "USD")
    save(client, admin_headers, default_currency="PHP")
    assert public_prices(client)["professional"] == (59900, "PHP")


@pytest.mark.parametrize("change,says", [
    ({"enabled": []}, "at least one"),
    ({"enabled": ["PHP"]}, "must be turned on"),
    ({"enabled": ["PHP", "EUR"]}, "Unknown currency"),
    ({"prices": {"professional": {"USD": 0}}}, "above zero"),
    ({"prices": {"free": {"PHP": 100}}}, "has no price"),
])
def test_settings_that_make_no_sense_are_refused(client, admin_headers, change, says):
    refused = save(client, admin_headers, **change)
    assert refused.status_code == 422 and says in refused.json()["detail"]
    assert public_prices(client)["professional"] == (1000, "USD")


def test_only_admins_change_currencies(client, admin_headers, operator_headers, campaign):
    assert client.get(SETTINGS).status_code == 401
    assert client.get(SETTINGS, headers=operator_headers).status_code == 200
    assert save(client, operator_headers, default_currency="PHP").status_code == 403
    assert client.put(f"/api/v1/discovery/campaigns/{campaign.id}/currency", headers=operator_headers,
                      json={"currency": "USD"}).status_code == 403


def test_a_campaign_has_its_own_currency_until_it_is_turned_off(client, admin_headers, campaign, db):
    business = db.scalars(select(Business)).one()
    url = f"/api/v1/discovery/campaigns/{campaign.id}/currency"
    pricing = PricingService(db)
    assert pricing.for_business(business.id) == "PHP"
    # An existing campaign: what it already found follows too.
    assert client.put(url, headers=admin_headers, json={"currency": "USD"}).json()["currency"] == "USD"
    assert pricing.for_business(business.id) == "USD"

    # Turning dollars off sends the campaign back to pesos; it can still be run and edited.
    assert save(client, admin_headers, enabled=["PHP"], default_currency="PHP").status_code == 200
    db.expire_all()
    assert pricing.for_business(business.id) == "PHP"
    refused = client.put(url, headers=admin_headers, json={"currency": "USD"})
    assert refused.status_code == 422 and "turned off" in refused.json()["detail"]
    assert client.put(url, headers=admin_headers, json={"currency": None}).json()["currency"] is None


def test_a_dollar_price_is_charged_in_pesos_and_the_customer_keeps_dollars(
        client, admin_headers, campaign, owner, gateway, settings, db):  # noqa: F811
    client.put(f"/api/v1/discovery/campaigns/{campaign.id}/currency", headers=admin_headers, json={"currency": "USD"})
    plan = client.get(f"{CUSTOMER}/plans", headers=owner).json()[1]
    assert (plan["price_monthly_cents"], plan["currency"]) == (1000, "USD")
    assert plan["charge"] == {"amount_cents": 64150, "currency": "PHP"}

    payment = client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"}).json()
    assert (gateway.created[0]["amount_cents"], gateway.created[0]["currency"]) == (64150, "PHP")
    assert (payment["price_cents"], payment["price_currency"]) == (1000, "USD")
    service = BillingService(db, settings)
    assert service.apply_paid(gateway.pay("cs_1", 64150)) == "applied"
    assert "PHP 641.50 (the plan's price of $10)" in providers.email.outbox[-1].text
    assert db.scalars(select(Subscription).where(Subscription.status == "active")).one().currency == "USD"

    # Later changes don't move a paying customer to another currency, even with dollars turned off.
    client.put(f"/api/v1/discovery/campaigns/{campaign.id}/currency", headers=admin_headers, json={"currency": None})
    save(client, admin_headers, enabled=["PHP"], default_currency="PHP", pesos_per_usd=60)
    dashboard = client.get(f"{CUSTOMER}/dashboard", headers=owner).json()
    assert (dashboard["plan"]["price_monthly_cents"], dashboard["plan"]["currency"]) == (1000, "USD")
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "business"})
    assert (gateway.created[1]["amount_cents"], gateway.created[1]["currency"]) == (174000, "PHP")

    # Revenue is added up in the default currency.
    kpis = client.get("/api/v1/analytics/overview", headers=admin_headers).json()["kpis"]
    assert (kpis["monthly_recurring_revenue_cents"], kpis["currency"]) == (60000, "PHP")


def test_an_existing_peso_customer_stays_in_pesos(client, admin_headers, owner, gateway, settings, db):  # noqa: F811
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    BillingService(db, settings).apply_paid(gateway.pay("cs_1", 64900))
    save(client, admin_headers, enabled=["USD"])
    assert {p["currency"] for p in client.get(f"{CUSTOMER}/plans", headers=owner).json()} == {"PHP"}
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    renewal = db.scalars(select(Payment).where(Payment.status == "pending")).one()
    assert (renewal.amount_cents, renewal.currency, renewal.price_currency) == (64900, "PHP", None)


def test_philippine_owners_see_pesos_and_owners_abroad_dollars(client, admin_headers, campaign, db):
    business = db.scalars(select(Business)).one()
    pricing = PricingService(db)
    assert public_prices(client)["professional"] == (1000, "USD")
    assert pricing.for_business(business.id) == "PHP"  # whatever the public site shows
    assert client.get(SETTINGS, headers=admin_headers).json()["home_currency"] == "PHP"
    save(client, admin_headers, enabled=["USD"])
    db.expire_all()
    assert pricing.for_business(business.id) == "USD"  # pesos are turned off
    save(client, admin_headers, enabled=["PHP", "USD"])
    db.expire_all()
    business.country = "NO"
    db.commit()
    assert pricing.for_business(business.id) == "USD"
    assert client.get(SETTINGS, headers=admin_headers).json()["abroad_currency"] == "USD"
    campaign.currency = "PHP"
    db.commit()
    assert pricing.for_business(business.id) == "PHP"
    campaign.currency = None
    db.commit()
    save(client, admin_headers, enabled=["PHP"], default_currency="PHP")
    db.expire_all()
    assert pricing.for_business(business.id) == "PHP"


def test_plans_no_longer_sold_are_refused_but_kept_by_whoever_has_one(
        client, admin_headers, owner, gateway, settings, db):  # noqa: F811
    for code in ("ai", "voice_ai"):
        assert client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": code}).status_code == 422
    assert "voice_ai" not in {p["code"] for p in client.get(SETTINGS, headers=admin_headers).json()["plans"]}
    assert [p["code"] for p in client.get(f"{CUSTOMER}/plans", headers=owner).json()] == [
        "free", "professional", "business"]

    customer = db.scalars(select(Customer)).one()
    service = BillingService(db, settings)
    service._switch(customer, service.plans.get("ai"), SYSTEM, provider="paymongo", provider_ref=None, currency="PHP")
    db.commit()
    assert [p["code"] for p in client.get(f"{CUSTOMER}/plans", headers=owner).json()] == [
        "free", "professional", "business", "ai"]
    renewal = client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "ai"}).json()
    assert (renewal["purpose"], renewal["amount_cents"]) == ("renewal", 299900)


def test_the_business_plan_includes_the_chat_assistant(client, owner):  # noqa: F811
    assert client.post(f"{CUSTOMER}/subscription", headers=owner, json={"plan": "business"}).status_code == 200
    features = client.get(f"{CUSTOMER}/features", headers=owner).json()["features"]
    assert features["ai_chatbot"] and features["booking"] and features["crm"]
    assert not features.get("voice_receptionist")
