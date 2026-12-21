"""Norway's official register of legal entities (Enhetsregisteret, Brønnøysundregistrene) as a discovery source.

Open data under the Norwegian Licence for Open Government Data (NLOD): free, no key, attribution required.
A search is by activity code (NACE-based SN2007/SN2025) and municipality, so a sweep finds every registered
business of a kind in a town, including the ones no map lists. What the register gives that a map doesn't:
the organisation number, the legal form (an "ENK" is a sole trader: a person, whose data is personal data),
and the official activity. A minority of entries also list a phone, email or website; where one lists only a
website, it is enrichment's
starting point for finding a published contact.

Bankrupt businesses and businesses being wound up are left out.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.domains.business_discovery.providers.base import (
    DiscoveredBusiness,
    DiscoveryError,
    DiscoveryQuery,
    DiscoveryQuotaExceeded,
    usable_email,
)
from app.domains.taxonomy.activity_codes import nace_codes_for

BRREG_ENDPOINT = "https://data.brreg.no/enhetsregisteret/api/enheter"
PAGE_SIZE = 100
# Forms where the business is a person, or people trading together, rather than a company of its own.
PERSONAL_FORMS = frozenset({"ENK", "ANS", "DA"})
# Not trading businesses: bankruptcy estates and estates of the deceased are entities of their own.
NOT_TRADING_FORMS = frozenset({"KBO", "DØDSBO"})


def build_params(query: DiscoveryQuery, codes: list[str], page: int = 0) -> dict[str, Any]:
    params: dict[str, Any] = {"size": min(PAGE_SIZE, query.limit), "page": page, "konkurs": "false",
                              "underAvvikling": "false", "underTvangsavviklingEllerTvangsopplosning": "false"}
    if codes:
        params["naeringskode"] = ",".join(codes)
    if query.city:
        params["forretningsadresse.kommune"] = query.city.strip().upper()
    if query.query:
        params["navn"] = query.query
    return params


def map_entity(entity: dict[str, Any], query: DiscoveryQuery) -> DiscoveredBusiness | None:
    name = entity.get("navn")
    form = (entity.get("organisasjonsform") or {}).get("kode")
    if not name or entity.get("konkurs") or entity.get("underAvvikling") or form in NOT_TRADING_FORMS \
            or "konkursbo" in str(name).lower():
        return None
    address = entity.get("forretningsadresse") or entity.get("postadresse") or {}
    street = ", ".join(address.get("adresse") or [])
    place = " ".join(p for p in (address.get("postnummer"), address.get("poststed")) if p)
    activity = entity.get("naeringskode1") or {}
    website = entity.get("hjemmeside")
    if website and not website.startswith(("http://", "https://")):
        website = f"https://{website}"
    return DiscoveredBusiness(
        name=str(name).title() if str(name).isupper() else str(name),
        source="brreg",
        category=query.category or activity.get("beskrivelse"),
        address=", ".join(p for p in (street, place) if p) or None,
        city=(address.get("poststed") or address.get("kommune") or query.city or "").title() or None,
        phone=entity.get("telefon") or entity.get("mobil"),
        email=usable_email(entity.get("epostadresse")),
        license="NLOD-2.0",
        registry_match="register",
        website=website,
        place_id=f"brreg:{entity.get('organisasjonsnummer')}",
        country="NO",
        registry_id=entity.get("organisasjonsnummer"),
        legal_form=form,
        sole_trader=None if not form else form in PERSONAL_FORMS,
        activity_code=activity.get("kode"),
    )


class BrregDiscoveryProvider:
    id = "brreg"
    name = "Norway business register (Brønnøysund)"

    def __init__(self, client: httpx.Client, *, endpoint: str = BRREG_ENDPOINT, user_agent: str,
                 timeout: float = 20.0) -> None:
        self.client = client
        self.endpoint = endpoint
        self.user_agent = user_agent
        self.timeout = timeout

    def discover(self, query: DiscoveryQuery) -> list[DiscoveredBusiness]:
        if query.country.upper() != "NO":
            raise DiscoveryError("the Norway business register only covers Norway")
        codes = nace_codes_for(query.category)
        if query.category and not codes and not query.query:
            raise DiscoveryError(f"no activity code is known for {query.category!r}; use a code such as 10.71")
        found: list[DiscoveredBusiness] = []
        page = 0
        while len(found) < query.limit:
            try:
                response = self.client.get(self.endpoint, params=build_params(query, codes, page),
                                           headers={"User-Agent": self.user_agent, "Accept": "application/json"},
                                           timeout=self.timeout)
            except httpx.HTTPError as exc:
                raise DiscoveryError(f"Brønnøysund request failed: {exc}") from exc
            if response.status_code == 429:
                raise DiscoveryQuotaExceeded("Brønnøysund rate limit (429); wait before the next query")
            if response.status_code != 200:
                raise DiscoveryError(f"Brønnøysund error {response.status_code}: {response.text[:200]}")
            try:
                data = response.json()
            except ValueError as exc:
                raise DiscoveryError("Brønnøysund returned invalid JSON") from exc
            entities = (data.get("_embedded") or {}).get("enheter") or []
            widened = sorted({c[:4] for c in codes if len(c) > 4})
            if not entities and page == 0 and widened and widened != codes:
                codes = widened  # a class the register splits differently: search its group ("86.2")
                continue
            found += [b for b in (map_entity(e, query) for e in entities) if b is not None]
            total_pages = (data.get("page") or {}).get("totalPages", 0)
            page += 1
            if not entities or page >= total_pages:
                break
        return found[: query.limit]
