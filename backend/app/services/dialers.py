"""Dialer adapters: where AI call agents (and people) actually place the calls.

GumaNext picks who is worth calling and reacts to what happened; the dialer owns the call itself: its AI or
human agents, pacing, calling window, retries and its own do-not-call list (`app/domains/dialer`).

* `VicidialDialer`: VICIdial's Non-Agent API (`non_agent_api.php`). Leads are added to one list with
  `add_lead`; the campaign that dials that list is where the AI agent is attached (as remote agents, or by
  routing answered calls to the AI's in-group). Results come back on the campaign's *Dispo Call URL*, which
  calls `GET /public/dialer/vicidial` here. VICIdial has no feed to pull.
* `GumaDialDialer`: GumaDial's Integration API, written against the v1 contract in
  docs/OUTREACH_DIALER_BRIDGE_PLAN.md §4. GumaDial has not shipped that API yet, so this adapter is untested
  against a real server. Results are pulled (`fetch_outcomes`).

Any other dialer or AI calling service can report results to `POST /public/dialer/outcomes`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.core.config import Settings
from app.domains.dialer import (
    CallOutcome,
    Dialer,
    DialerContact,
    DialerEvent,
    DialerHealth,
    NullDialer,
    OutcomePage,
    PushRowResult,
    PushStatus,
)


class DialerError(RuntimeError):
    """The dialer refused or could not be reached: the caller records the failure and tries again later."""


class VicidialDialer:
    name = "vicidial"
    pulls_outcomes = False

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        if not (settings.vicidial_api_url and settings.vicidial_user and settings.vicidial_pass):
            raise ValueError("DIALER_PROVIDER=vicidial needs VICIDIAL_API_URL, VICIDIAL_USER and VICIDIAL_PASS")
        self.settings = settings
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)

    def _call(self, function: str, **params: Any) -> str:
        s = self.settings
        query = {"source": "gumanext", "user": s.vicidial_user, "pass": s.vicidial_pass, "function": function,
                 **{k: v for k, v in params.items() if v not in (None, "")}}
        try:
            response = self.client.get(s.vicidial_api_url or "", params=query)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            # Never echo the URL: it carries the password.
            raise DialerError(f"VICIdial {function}: {type(exc).__name__}") from exc
        return response.text.strip()

    def _national(self, phone_e164: str, code: str | None = None) -> str:
        digits = phone_e164.lstrip("+")
        code = code or self.settings.default_country_code
        return digits[len(code):] if digits.startswith(code) else digits

    def health(self) -> DialerHealth:
        try:
            text = self._call("version")
        except DialerError as exc:
            return DialerHealth(self.name, False, str(exc))
        return DialerHealth(self.name, text.startswith("VERSION:"), text[:200])

    def push_batch(self, batch_ref: str, list_name: str, contacts: list[DialerContact]) -> list[PushRowResult]:
        s = self.settings
        results = []
        for contact in contacts:
            text = self._call(
                "add_lead", phone_number=self._national(contact.phone_e164, contact.calling_code),
                phone_code=contact.calling_code or s.default_country_code,
                list_id=s.vicidial_list_id, campaign_id=s.vicidial_campaign_id,
                vendor_lead_code=contact.lead_code[:20], source_id=contact.external_ref[:50],
                first_name=contact.company_name[:30], city=str(contact.dossier.get("city") or "")[:50],
                comments=str(contact.dossier.get("claimUrl") or "")[:255],
                duplicate_check="DUPLIST", dnc_check="Y",
                add_to_hopper="Y" if s.vicidial_add_to_hopper else "N")
            results.append(PushRowResult(contact.external_ref, self._push_status(text)))
        return results

    @staticmethod
    def _push_status(text: str) -> PushStatus:
        upper = text.upper()
        if upper.startswith("SUCCESS"):
            return PushStatus.CREATED
        if "DUPLICATE" in upper:
            return PushStatus.DUPLICATE
        if "DNC" in upper:
            return PushStatus.SUPPRESSED
        if "INVALID PHONE" in upper:
            return PushStatus.INVALID
        raise DialerError(f"VICIdial add_lead: {text[:200]}")

    def fetch_outcomes(self, cursor: str | None, limit: int = 200) -> OutcomePage:
        return OutcomePage(events=[], next_cursor=cursor)  # results arrive on the Dispo Call URL instead

    def push_suppressions(self, phones_e164: list[str], reason: str) -> None:
        for phone in phones_e164:
            text = self._call("add_dnc_phone", phone_number=self._national(phone),
                              campaign_id=self.settings.vicidial_dnc_campaign_id)
            if not text.upper().startswith("SUCCESS") and "ALREADY EXISTS" not in text.upper():
                raise DialerError(f"VICIdial add_dnc_phone: {text[:200]}")


# VICIdial's stock statuses. A campaign can define its own: add them with VICIDIAL_STATUS_MAP.
VICIDIAL_STATUSES: dict[str, CallOutcome] = {
    "SALE": CallOutcome.INTERESTED, "XFER": CallOutcome.INTERESTED,
    "NI": CallOutcome.NOT_INTERESTED, "DEC": CallOutcome.NOT_INTERESTED,
    "N": CallOutcome.NO_ANSWER, "NA": CallOutcome.NO_ANSWER, "B": CallOutcome.NO_ANSWER,
    "AB": CallOutcome.NO_ANSWER, "DROP": CallOutcome.NO_ANSWER, "PDROP": CallOutcome.NO_ANSWER,
    "A": CallOutcome.VOICEMAIL, "AA": CallOutcome.VOICEMAIL, "AM": CallOutcome.VOICEMAIL,
    "AL": CallOutcome.VOICEMAIL,
    "DC": CallOutcome.WRONG_NUMBER, "ADC": CallOutcome.WRONG_NUMBER, "WN": CallOutcome.WRONG_NUMBER,
    "DNC": CallOutcome.DO_NOT_CALL, "DNCL": CallOutcome.DO_NOT_CALL, "DNCC": CallOutcome.DO_NOT_CALL,
    "CALLBK": CallOutcome.CALLBACK_REQUESTED, "CBHOLD": CallOutcome.CALLBACK_REQUESTED,
}


def vicidial_outcome(status: str, overrides: dict[str, str] | None = None) -> CallOutcome | None:
    """The outcome a VICIdial status stands for; None for one we don't know (it is still logged)."""
    key = status.strip().upper()
    custom = {k.upper(): v for k, v in (overrides or {}).items()}
    if key in custom:
        try:
            return CallOutcome(custom[key])
        except ValueError:
            return None
    return VICIDIAL_STATUSES.get(key)


class GumaDialDialer:
    name = "gumadial"
    pulls_outcomes = True

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        if not (settings.gumadial_base_url and settings.gumadial_token):
            raise ValueError("DIALER_PROVIDER=gumadial needs GUMADIAL_BASE_URL and GUMADIAL_TOKEN")
        self.base = settings.gumadial_base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)
        self.headers = {"Authorization": f"Bearer {settings.gumadial_token}"}

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self.client.request(method, f"{self.base}{path}", headers=self.headers, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise DialerError(f"GumaDial {method} {path}: {type(exc).__name__}") from exc

    def health(self) -> DialerHealth:
        try:
            self._request("GET", "/v1/integration/outcomes", params={"limit": 1})
        except DialerError as exc:
            return DialerHealth(self.name, False, str(exc))
        return DialerHealth(self.name, True, "Connected.")

    def push_batch(self, batch_ref: str, list_name: str, contacts: list[DialerContact]) -> list[PushRowResult]:
        body = {"batchRef": batch_ref, "listName": list_name, "contacts": [
            {"externalRef": c.external_ref, "leadCode": c.lead_code, "companyName": c.company_name,
             "firstName": c.first_name, "phoneE164": c.phone_e164, "timezone": c.timezone, "score": c.score,
             "dossier": c.dossier} for c in contacts]}
        rows = self._request("POST", "/v1/integration/contact-batches", json=body).get("results", [])
        by_ref = {row.get("externalRef"): row.get("status") for row in rows}
        return [PushRowResult(c.external_ref, PushStatus(by_ref.get(c.external_ref, "created"))) for c in contacts]

    def fetch_outcomes(self, cursor: str | None, limit: int = 200) -> OutcomePage:
        params = {"limit": limit, **({"after": cursor} if cursor else {})}
        data = self._request("GET", "/v1/integration/outcomes", params=params)
        return OutcomePage([_gumadial_event(e) for e in data.get("events", [])], data.get("nextCursor") or cursor)

    def push_suppressions(self, phones_e164: list[str], reason: str) -> None:
        self._request("POST", "/v1/integration/suppressions",
                      json={"suppressions": [{"phoneE164": p, "reason": reason} for p in phones_e164]})


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


CONSENT_CHANNELS = ("email", "sms", "human_call", "ai_call")


def _gumadial_event(raw: dict[str, Any]) -> DialerEvent:
    code = raw.get("code") or raw.get("disposition")
    try:
        outcome = CallOutcome(code) if code else None
    except ValueError:
        outcome = None
    return DialerEvent(
        id=f"gumadial:{raw['id']}", kind=raw.get("type") or raw.get("kind") or "disposition.recorded",
        external_ref=raw.get("externalRef"), lead_code=raw.get("leadCode"),
        occurred_at=_when(raw.get("createdAt") or raw.get("occurredAt")) or datetime.now().astimezone(),
        outcome=outcome, notes=raw.get("notes"), captured_email=raw.get("capturedEmail"),
        owner_name=raw.get("ownerName"), callback_at=_when(raw.get("callbackAt")), phone_e164=raw.get("phoneE164"),
        approved=raw.get("approved"),
        consented_channels=tuple(c for c in raw.get("consentedChannels") or () if c in CONSENT_CHANNELS))


def build(settings: Settings) -> Dialer:
    if settings.dialer_provider == "vicidial":
        return VicidialDialer(settings)
    if settings.dialer_provider == "gumadial":
        return GumaDialDialer(settings)
    return NullDialer()
