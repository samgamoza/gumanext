"""Paid plans through a payment gateway: checkout, confirmation, webhooks and renewals."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.models import Payment, Subscription
from app.services.customer_service import BillingService
from app.services.payment_gateways import Checkout, PaidCheckout, PaymentGatewayError, PayMongoGateway
from app.services.providers import providers

CUSTOMER = "/api/v1/customer"


class FakeGateway:
    name = "paymongo"
    currencies = frozenset({"PHP"})

    def __init__(self) -> None:
        self.created: list[dict] = []
        self.paid_refs: dict[str, PaidCheckout] = {}
        self.down = False

    def create_checkout(self, **kwargs) -> Checkout:
        if self.down:
            raise PaymentGatewayError("gateway down")
        self.created.append(kwargs)
        ref = f"cs_{len(self.created)}"
        return Checkout(ref=ref, url=f"https://checkout.example.test/{ref}")

    def pay(self, ref: str, amount_cents: int, currency: str = "PHP") -> PaidCheckout:
        self.paid_refs[ref] = PaidCheckout(ref=ref, amount_cents=amount_cents, currency=currency)
        return self.paid_refs[ref]

    def paid(self, ref: str) -> PaidCheckout | None:
        return self.paid_refs.get(ref)

    def webhook_paid(self, raw_body: bytes, signature: str | None) -> PaidCheckout | None:
        if signature != "good":
            raise PaymentGatewayError("Webhook signature does not match")
        return self.paid_refs.get(json.loads(raw_body)["ref"])


@pytest.fixture
def gateway(settings, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "paymongo")
    providers.payments = FakeGateway()
    return providers.payments


@pytest.fixture
def owner(client, published_site) -> dict[str, str]:
    client.post("/api/v1/claims", json={"subdomain": published_site["website"]["subdomain"],
                                        "claimant_name": "Jose Santos", "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    verified = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"})
    return {"Authorization": f"Bearer {verified.json()['tokens']['access_token']}"}


def subject_lines() -> list[str]:
    return [m.subject for m in providers.email.outbox]


def test_without_a_gateway_a_plan_change_is_immediate(client, owner):
    assert client.get(f"{CUSTOMER}/billing", headers=owner).json()["online_payment"] is False
    assert client.post(f"{CUSTOMER}/subscription", headers=owner, json={"plan": "professional"}).status_code == 200
    assert client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "business"}).status_code == 422


def test_a_paid_plan_starts_only_when_the_checkout_is_paid(client, owner, gateway):
    refused = client.post(f"{CUSTOMER}/subscription", headers=owner, json={"plan": "professional"})
    assert refused.status_code == 402 and refused.json()["error"] == "payment_required"

    payment = client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"}).json()
    assert payment["status"] == "pending" and payment["amount_cents"] == 64900
    assert payment["checkout_url"] == "https://checkout.example.test/cs_1"
    sent = gateway.created[0]
    assert sent["amount_cents"] == 64900 and sent["currency"] == "PHP" and sent["reference"] == payment["id"]
    assert sent["email"] == "santos.plumbing@gmail.com"
    assert sent["success_url"].endswith(f"/portal/billing?payment={payment['id']}")

    confirm = f"{CUSTOMER}/billing/payments/{payment['id']}/confirm"
    assert client.post(confirm, headers=owner).json()["status"] == "pending"  # back without paying
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "free"

    gateway.pay("cs_1", 64900)
    assert client.post(confirm, headers=owner).json()["status"] == "paid"
    billing = client.get(f"{CUSTOMER}/billing", headers=owner).json()
    assert billing["subscription"]["plan_code"] == "professional" and billing["subscription"]["provider"] == "paymongo"
    assert billing["pending_payment"] is None and [p["status"] for p in billing["payments"]] == ["paid"]
    assert "Payment received: your Professional plan is active" in subject_lines()
    assert client.post(confirm, headers=owner).json()["status"] == "paid"  # asking again changes nothing


def test_the_webhook_activates_the_plan_once_and_rejects_a_bad_signature(client, owner, gateway, db):
    payment = client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "business"}).json()
    hook, body = "/api/v1/public/payments/paymongo/webhook", json.dumps({"ref": "cs_1"})
    gateway.pay("cs_1", 184900)
    assert client.post(hook, content=body, headers={"Paymongo-Signature": "forged"}).status_code == 401
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "free"
    assert client.post(hook, content=body, headers={"Paymongo-Signature": "good"}).json() == {"result": "applied"}
    assert client.post(hook, content=body, headers={"Paymongo-Signature": "good"}).json() == {"result": "duplicate"}
    assert client.post(hook, content=json.dumps({"ref": "cs_other"}),
                       headers={"Paymongo-Signature": "good"}).json() == {"result": "ignored"}
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "business"
    assert db.scalars(select(Payment)).one().status.value == "paid" and payment["status"] == "pending"
    assert len(db.scalars(select(Subscription).where(Subscription.status == "active")).all()) == 1


def test_an_underpayment_does_not_activate_the_plan(client, owner, gateway, settings, db):
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "business"})
    assert BillingService(db, settings).apply_paid(gateway.pay("cs_1", 100)) == "mismatch"
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "free"


def test_a_gateway_that_is_down_charges_nothing_and_says_so(client, owner, gateway):
    gateway.down = True
    failed = client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    assert failed.status_code == 503 and "could not be opened" in failed.json()["detail"]
    assert client.get(f"{CUSTOMER}/billing", headers=owner).json()["pending_payment"] is None


def test_renewal_reminder_past_due_then_back_to_free(client, owner, gateway, settings, db):
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    service = BillingService(db, settings)
    service.apply_paid(gateway.pay("cs_1", 64900))
    start = datetime.now(UTC)

    assert service.renewal_tick(start + timedelta(days=10)) == {"reminded": 0, "past_due": 0, "ended": 0}
    assert service.renewal_tick(start + timedelta(days=26))["reminded"] == 1
    assert "https://checkout.example.test/cs_2" in providers.email.outbox[-1].text
    assert service.renewal_tick(start + timedelta(days=27))["reminded"] == 0  # one reminder, not one a minute

    overdue = service.renewal_tick(start + timedelta(days=31))
    assert overdue["past_due"] == 1 and "Payment overdue" in subject_lines()[-1]
    billing = client.get(f"{CUSTOMER}/billing", headers=owner).json()
    assert billing["subscription"]["status"] == "past_due" and billing["subscription"]["plan_code"] == "professional"
    assert billing["pending_payment"]["purpose"] == "renewal"

    assert service.renewal_tick(start + timedelta(days=36))["ended"] == 1
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "free"
    assert "Your Professional plan has ended" in subject_lines()
    # Paying the old renewal link after all still buys the plan: money received is never ignored.
    assert service.apply_paid(gateway.pay("cs_2", 64900)) == "applied"
    assert client.get(f"{CUSTOMER}/subscription", headers=owner).json()["plan_code"] == "professional"


def test_paying_the_renewal_extends_the_period(client, owner, gateway, settings, db):
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    service = BillingService(db, settings)
    service.apply_paid(gateway.pay("cs_1", 64900))
    first = client.get(f"{CUSTOMER}/subscription", headers=owner).json()
    first_end = datetime.fromisoformat(first["current_period_end"])
    service.renewal_tick(datetime.now(UTC) + timedelta(days=31))  # reminded and past due
    assert service.apply_paid(gateway.pay("cs_2", 64900)) == "applied"
    subscription = client.get(f"{CUSTOMER}/subscription", headers=owner).json()
    assert subscription["status"] == "active" and subscription["plan_code"] == "professional"
    new_end = datetime.fromisoformat(subscription["current_period_end"])
    assert timedelta(days=29) < new_end - first_end < timedelta(days=31)


def test_moving_to_free_needs_no_payment(client, owner, gateway, settings, db):
    client.post(f"{CUSTOMER}/billing/checkout", headers=owner, json={"plan": "professional"})
    BillingService(db, settings).apply_paid(gateway.pay("cs_1", 64900))
    assert client.post(f"{CUSTOMER}/subscription", headers=owner, json={"plan": "free"}).json()["plan_code"] == "free"


def test_the_paymongo_adapter_creates_checkouts_and_verifies_webhooks(settings, monkeypatch):
    seen: list[tuple[str, str, dict | None, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, json.loads(request.content) if request.content else None,
                     request.headers.get("authorization", "")))
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"id": "cs_abc", "attributes": {
                "checkout_url": "https://checkout.paymongo.com/cs_abc"}}})
        return httpx.Response(200, json={"data": {"id": "cs_abc", "attributes": {"status": "active", "payments": [
            {"attributes": {"status": "paid", "amount": 49900, "currency": "PHP"}}]}}})

    monkeypatch.setattr(settings, "paymongo_secret_key", "sk_test_key")
    monkeypatch.setattr(settings, "paymongo_webhook_secret", "whsk_secret")
    gateway = PayMongoGateway(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    checkout = gateway.create_checkout(reference="pay-1", description="GumaNext Professional plan", amount_cents=49900,
                                       currency="PHP", email="o@shop.ph", success_url="https://p/ok",
                                       cancel_url="https://p/no")
    assert (checkout.ref, checkout.url) == ("cs_abc", "https://checkout.paymongo.com/cs_abc")
    method, path, body, auth = seen[0]
    assert (method, path) == ("POST", "/v1/checkout_sessions") and auth.startswith("Basic ")
    attributes = body["data"]["attributes"]
    assert attributes["line_items"] == [{"name": "GumaNext Professional plan", "amount": 49900, "currency": "PHP",
                                         "quantity": 1}]
    assert attributes["payment_method_types"] == ["gcash", "paymaya", "card"]
    assert attributes["reference_number"] == "pay-1" and attributes["billing"] == {"email": "o@shop.ph"}
    assert gateway.paid("cs_abc") == PaidCheckout("cs_abc", 49900, "PHP")

    def event(kind: str) -> bytes:
        return json.dumps({"data": {"id": "evt_1", "attributes": {"type": kind, "data": {
            "id": "cs_abc", "attributes": {"payments": [
                {"attributes": {"status": "paid", "amount": 49900, "currency": "PHP"}}]}}}}}).encode()

    def sign(raw: bytes, at: int, field: str = "te") -> str:
        digest = hmac.new(b"whsk_secret", f"{at}.".encode() + raw, hashlib.sha256).hexdigest()
        return f"t={at},te={digest if field == 'te' else ''},li={digest if field == 'li' else ''}"

    now, paid = int(time.time()), event("checkout_session.payment.paid")
    assert gateway.webhook_paid(paid, sign(paid, now)) == PaidCheckout("cs_abc", 49900, "PHP")
    assert gateway.webhook_paid(paid, sign(paid, now, "li")) == PaidCheckout("cs_abc", 49900, "PHP")
    other = event("payment.failed")
    assert gateway.webhook_paid(other, sign(other, now)) is None
    for bad in (sign(paid, now).replace("te=", "te=0"), sign(paid, now - 3600), "", None, sign(other, now)):
        with pytest.raises(PaymentGatewayError):
            gateway.webhook_paid(paid, bad)
