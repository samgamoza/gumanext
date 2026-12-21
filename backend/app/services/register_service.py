"""Confirms Norwegian map listings against the official register (Brønnøysund), and joins the two into one record.

A map source knows how to reach a business; the register knows what it is. Joined, a lead has both: a phone
number, and whether it is a company or a person trading in their own name, which decides its contact rules.
`register_match` says when two records are certainly the same business; everything less keeps the listing as it
was, under the stricter rules.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.domains.business_discovery.enums import DiscoverySource
from app.domains.business_discovery.providers.base import DiscoveredBusiness, DiscoveryError, DiscoveryQuery
from app.domains.business_discovery.providers.brreg import BRREG_ENDPOINT, map_entity
from app.domains.business_discovery.register_match import Listing, RegisterEntry, best_match
from app.models import Business
from app.schemas.business import BusinessUpdate
from app.services.business_service import BusinessService
from app.services.support import Actor

logger = logging.getLogger("gumanext.register")

UNITS_ENDPOINT = BRREG_ENDPOINT.replace("/enheter", "/underenheter")  # the places an organisation trades from
CANDIDATES = 10
BATCH = 20
PARALLEL = 4  # requests at a time: polite to an open public service


@dataclass
class RegisterResult:
    items: list[DiscoveredBusiness]
    confirmed: int = 0
    closed: int = 0  # certainly matched, and bankrupt or being wound up: left out
    merged: int = 0  # duplicates folded into another record
    checked: int = 0
    warnings: list[str] = field(default_factory=list)


def _postcode(address: str | None) -> str | None:
    """The four-digit postcode at the end of a listing's address ("Gate 1, 5003" or "Gate 1, 5003 Bergen")."""
    found = re.findall(r"\b(\d{4})\b(?=\s*(?:[^\W\d].*)?$)", address or "")
    return found[-1] if found else None


def _entry(raw: dict[str, Any]) -> RegisterEntry:
    address = raw.get("beliggenhetsadresse") or raw.get("forretningsadresse") or {}
    return RegisterEntry(
        id=str(raw.get("organisasjonsnummer")), name=str(raw.get("navn") or ""), parent_id=raw.get("overordnetEnhet"),
        phones=tuple(p for p in (raw.get("telefon"), raw.get("mobil")) if p), website=raw.get("hjemmeside"),
        postcode=address.get("postnummer"))


class NorwayRegister:
    def __init__(self, client: httpx.Client, user_agent: str) -> None:
        self.client = client
        self.headers = {"User-Agent": user_agent, "Accept": "application/json"}
        self._by_name: dict[str, list[dict[str, Any]]] = {}  # chains repeat one name many times
        self._lock = threading.Lock()

    def _get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        try:
            response = self.client.get(url, params=params, headers=self.headers, timeout=15.0)
        except httpx.HTTPError as exc:
            raise DiscoveryError(f"Brønnøysund request failed: {exc}") from exc
        if response.status_code in (404, 410):  # unknown, or deleted from the register
            return None
        if response.status_code != 200:
            raise DiscoveryError(f"Brønnøysund error {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise DiscoveryError("Brønnøysund returned invalid JSON") from exc

    def _named(self, name: str) -> list[dict[str, Any]]:
        key = name.strip().lower()
        with self._lock:
            if key in self._by_name:
                return self._by_name[key]
        found: list[dict[str, Any]] = []
        for url, group in ((BRREG_ENDPOINT, "enheter"), (UNITS_ENDPOINT, "underenheter")):
            data = self._get(url, {"navn": name[:180], "size": CANDIDATES}) or {}
            found += (data.get("_embedded") or {}).get(group) or []
        with self._lock:
            self._by_name[key] = found
        return found

    def confirm(self, item: DiscoveredBusiness) -> tuple[DiscoveredBusiness | None, bool]:
        """(the listing with its register facts, True) when certain; (None, True) when the matched business has
        closed; (the listing unchanged, False) otherwise."""
        raw = self._named(item.name)
        match = best_match(Listing(item.name, item.phone, item.website, _postcode(item.address)),
                           [_entry(r) for r in raw])
        if match is None:
            return item, False
        organisation = next((r for r in raw if r.get("organisasjonsnummer") == match.organisation
                             and not r.get("overordnetEnhet")), None) \
            or self._get(f"{BRREG_ENDPOINT}/{match.organisation}")
        if organisation is None or not organisation.get("organisasjonsform"):
            return item, False
        facts = map_entity(organisation, DiscoveryQuery(category=item.category or "business", country="NO"))
        if facts is None or organisation.get("underTvangsavviklingEllerTvangsopplosning") \
                or organisation.get("slettedato"):
            return None, True
        return replace(
            item, registry_id=facts.registry_id, legal_form=facts.legal_form, sole_trader=facts.sole_trader,
            activity_code=facts.activity_code, registry_match=match.evidence, phone=item.phone or facts.phone,
            email=item.email or facts.email, website=item.website or facts.website,
            license=", ".join(x for x in (item.license, facts.license) if x)), True


def confirm_listings(items: list[DiscoveredBusiness], client: httpx.Client, user_agent: str,
                     keep_going: Callable[[int, int], bool] = lambda done, total: True) -> RegisterResult:
    """Look up every Norwegian map listing. Never raises: what can't be checked stays as it was."""
    wanted = [i for i, b in enumerate(items) if b.country == "NO" and not b.registry_id]
    result = RegisterResult(items=list(items))
    if not wanted:
        return result
    register = NorwayRegister(client, user_agent)
    updated: dict[int, DiscoveredBusiness | None] = {}
    failures = 0

    def look(index: int) -> tuple[int, DiscoveredBusiness | None, bool] | DiscoveryError:
        try:
            return index, *register.confirm(items[index])
        except DiscoveryError as exc:
            return exc

    with ThreadPoolExecutor(PARALLEL) as pool:
        for start in range(0, len(wanted), BATCH):
            if not keep_going(start, len(wanted)):
                break
            batch = list(pool.map(look, wanted[start:start + BATCH]))
            errors = [r for r in batch if isinstance(r, DiscoveryError)]
            failures += len(errors)
            for r in batch:
                if not isinstance(r, DiscoveryError):
                    result.checked += 1
                    if r[2]:
                        updated[r[0]] = r[1]
            if len(errors) == len(batch):  # the register is down: don't hammer it with the rest
                failures += len(wanted) - start - len(batch)
                break
    if failures:
        result.warnings.append(f"Norway's business register didn't answer for {failures} of {len(wanted)} listings; "
                               "they keep the stricter contact rules")
    result.confirmed = sum(1 for b in updated.values() if b is not None)
    result.closed = len(updated) - result.confirmed
    result.items = [b for i, b in ((i, updated.get(i, b)) for i, b in enumerate(items)) if b is not None]
    # The register's own entry for a business a map listing has just been joined to says nothing more.
    joined = {b.registry_id for b in updated.values() if b is not None}
    kept = [b for b in result.items if not (b.source == "brreg" and b.registry_id in joined)]
    result.merged = len(result.items) - len(kept)
    result.items = kept
    return result


def merge_known(db: Session, settings: Settings, items: list[DiscoveredBusiness], actor: Actor,
                record_contacts: Callable[[Business, DiscoveredBusiness], None],
                ) -> tuple[list[DiscoveredBusiness], int]:
    """Fold listings into businesses already imported from the register, by organisation number.

    One organisation can trade from many places, so the number alone doesn't make two listings duplicates. Two
    cases do: a register entry for an organisation we already have, and the first reachable listing of one we
    have only from the register, which gives that record its missing contacts."""
    numbers = {b.registry_id for b in items if b.registry_id}
    if not numbers:
        return items, 0
    known: dict[str, list[Business]] = {}
    ordered = sorted(numbers)
    for start in range(0, len(ordered), 500):  # databases cap the length of an IN list
        for row in db.scalars(select(Business).where(Business.country == "NO",
                                                     Business.registry_id.in_(ordered[start:start + 500]))):
            known.setdefault(str(row.registry_id), []).append(row)
    service = BusinessService(db, settings)
    kept: list[DiscoveredBusiness] = []
    for item in items:
        rows = known.get(item.registry_id or "", [])
        bare = next((r for r in rows if r.source is DiscoverySource.BRREG and not r.phone), None)
        if rows and item.source == "brreg":
            continue
        if bare is None or not item.phone:
            kept.append(item)
            continue
        changes = {f: getattr(item, f) for f in ("phone", "email", "website")
                   if getattr(item, f) and not getattr(bare, f)}
        try:
            service.update(bare, BusinessUpdate(**changes), actor)
        except (ConflictError, ValueError) as exc:  # e.g. the same listing was already imported on its own
            db.rollback()
            logger.info("register entry %s not merged: %s", item.registry_id, exc)
            kept.append(item)
            continue
        bare.registry_match, bare.source_license = item.registry_match, item.license
        record_contacts(bare, item)
        db.commit()
    return kept, len(items) - len(kept)
