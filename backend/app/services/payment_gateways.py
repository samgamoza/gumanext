"""Payment gateways: where a customer actually pays for a plan.

The gateway only does three things: open a hosted checkout for an amount, say whether that checkout has been
paid, and authenticate the webhook that announces a payment. Everything about plans, periods and renewals lives
in `BillingService`, so adding a gateway (Stripe for international customers, decision E6) is one more class here.

`PayMongoGateway` uses PayMongo's Checkout Session API. A session is a one-time payment, which is what GCash,
Maya and QR Ph support, so a paid plan is prepaid month by month: each period is one checkout (services/
customer_service.py handles the renewal reminders).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class PaymentGatewayError(RuntimeError):
    """The gateway refused or could not be reached. Nothing was charged."""


@dataclass(frozen=True)
class Checkout:
    ref: str  # the gateway's id for this checkout
    url: str  # where the customer pays


@dataclass(frozen=True)
class PaidCheckout:
    ref: str
    amount_cents: int
    currency: str


class PaymentGateway(Protocol):
    name: str
    currencies: frozenset[str]  # what it can charge; a price in another one is charged as its value in pesos

    def create_checkout(self, *, reference: str, description: str, amount_cents: int, currency: str,
                        email: str | None, success_url: str, cancel_url: str) -> Checkout: ...

    def paid(self, ref: str) -> PaidCheckout | None:
        """Ask the gateway directly whether this checkout has been paid (None: not yet)."""
        ...

    def webhook_paid(self, raw_body: bytes, signature: str | None) -> PaidCheckout | None:
        """Authenticate a webhook delivery. Returns the paid checkout it announces, or None for any other
        event. Raises PaymentGatewayError when the signature does not verify."""
        ...


def _paid_from_session(session: dict[str, Any]) -> PaidCheckout | None:
    """A checkout session is paid when one of its payments is: the session itself is only active or expired."""
    for payment in (session.get("attributes") or {}).get("payments") or []:
        attributes = payment.get("attributes") or {}
        if attributes.get("status") == "paid":
            return PaidCheckout(ref=session["id"], amount_cents=int(attributes.get("amount") or 0),
                                currency=str(attributes.get("currency") or "PHP").upper())
    return None


class PayMongoGateway:
    name = "paymongo"
    currencies = frozenset({"PHP"})  # GCash, Maya and QR Ph are peso wallets
    SIGNATURE_TOLERANCE_SECONDS = 600

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        if not settings.paymongo_secret_key:
            raise ValueError("PAYMENT_PROVIDER=paymongo needs PAYMONGO_SECRET_KEY")
        self.settings = settings
        self.base = settings.paymongo_api_url.rstrip("/")
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)
        self.auth = (settings.paymongo_secret_key, "")  # the secret key is the username; no password

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self.client.request(method, f"{self.base}{path}", auth=self.auth, **kwargs)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            detail = ""
            if isinstance(exc, httpx.HTTPStatusError):
                detail = f" ({exc.response.status_code}: {exc.response.text[:300]})"
            raise PaymentGatewayError(f"PayMongo {method} {path} failed{detail}") from exc

    def create_checkout(self, *, reference: str, description: str, amount_cents: int, currency: str,
                        email: str | None, success_url: str, cancel_url: str) -> Checkout:
        attributes: dict[str, Any] = {
            "line_items": [{"name": description, "amount": amount_cents, "currency": currency, "quantity": 1}],
            "payment_method_types": list(self.settings.paymongo_payment_methods),
            "description": description, "reference_number": reference, "metadata": {"reference": reference},
            "success_url": success_url, "cancel_url": cancel_url, "send_email_receipt": bool(email),
        }
        if email:
            attributes["billing"] = {"email": email}
        data = self._request("POST", "/checkout_sessions", json={"data": {"attributes": attributes}}).get("data") or {}
        url = (data.get("attributes") or {}).get("checkout_url")
        if not data.get("id") or not url:
            raise PaymentGatewayError("PayMongo did not return a checkout link")
        return Checkout(ref=data["id"], url=url)

    def paid(self, ref: str) -> PaidCheckout | None:
        return _paid_from_session(self._request("GET", f"/checkout_sessions/{ref}").get("data") or {})

    def webhook_paid(self, raw_body: bytes, signature: str | None) -> PaidCheckout | None:
        secret = self.settings.paymongo_webhook_secret
        if not secret:
            raise PaymentGatewayError("PAYMONGO_WEBHOOK_SECRET is not set")
        parts = dict(p.split("=", 1) for p in (signature or "").split(",") if "=" in p)
        timestamp = parts.get("t", "")
        expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
        # `te` signs test-mode events and `li` live ones; only one is filled in.
        if not timestamp or not any(hmac.compare_digest(expected, parts.get(k) or "") for k in ("te", "li")):
            raise PaymentGatewayError("Webhook signature does not match")
        if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > self.SIGNATURE_TOLERANCE_SECONDS:
            raise PaymentGatewayError("Webhook timestamp is too old")
        try:
            event = (json.loads(raw_body).get("data") or {}).get("attributes") or {}
        except ValueError as exc:
            raise PaymentGatewayError("Webhook body is not JSON") from exc
        if event.get("type") != "checkout_session.payment.paid":
            return None
        return _paid_from_session(event.get("data") or {})


def build(settings: Settings) -> PaymentGateway | None:
    """None: no gateway (plan changes are free and immediate, as before)."""
    if settings.payment_provider == "paymongo":
        return PayMongoGateway(settings)
    return None
