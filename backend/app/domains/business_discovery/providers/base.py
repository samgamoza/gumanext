"""Discovery provider port: one interface over every business-listing source.

Ported from guma_os `@guma/provider` (`DiscoveryProvider`, `DiscoveredBusiness`, `DiscoveryQuery`). A
provider only fetches and maps listings; normalization, dedupe, scoring and storage stay in
`BusinessService.import_records`, so every source goes through the same pipeline as a CSV import.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from email_validator import EmailNotValidError, validate_email

from app.domains.business_discovery.enums import DiscoverySource
from app.domains.business_discovery.sources import RawBusinessRecord
from app.domains.geo.regions import split_place


class SourceCategory(StrEnum):
    """How a source finds businesses (for grouping in the admin source picker)."""

    DIRECTORY = "directory"  # map/listing directories: OSM, Google Places
    REGISTRY = "registry"  # membership or government registries: chambers of commerce
    TEST = "test"  # offline fixtures


class DiscoveryError(Exception):
    """The source could not answer (HTTP error, bad response). The run is recorded as failed."""


class DiscoveryQuotaExceeded(DiscoveryError):
    """The source refused for quota/rate reasons (e.g. Google 429). Retry later, not sooner."""


def usable_email(value: str | None) -> str | None:
    """A usable address, or None: one malformed email must not lose the whole business on import."""
    try:
        return validate_email((value or "").strip(), check_deliverability=False).normalized if value else None
    except EmailNotValidError:
        return None


@dataclass(frozen=True)
class DiscoveryQuery:
    category: str | None = None  # e.g. "dental clinic"
    city: str | None = None  # e.g. "Cebu City"
    query: str | None = None  # free text; overrides category/city where the source supports it
    limit: int = 30
    country: str = "PH"  # ISO 3166-1 alpha-2: where to look

    def __post_init__(self) -> None:
        if not (self.category or self.city or self.query):
            raise ValueError("give at least a category, a city or a query")
        if not 1 <= self.limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        split_place(self.city, self.country)  # "Springfield, Illinois": the region must exist


@dataclass(frozen=True)
class DiscoveredBusiness:
    """One listing as a source reports it: facts only, no score (scoring happens on import)."""

    name: str
    source: str  # provider id
    category: str | None = None
    address: str | None = None
    city: str | None = None
    province: str | None = None
    phone: str | None = None
    website: str | None = None
    rating: float | None = None
    review_count: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    place_id: str | None = None  # provider-native id (Google place id, "osm:node/123"); stored as source_ref
    owner: str | None = None  # a named person, when the source lists one
    email: str | None = None
    facebook: str | None = None
    license: str | None = None  # the licence(s) this record is published under, where it varies by record
    country: str = "PH"
    # From an official business register, when the source is one:
    registry_id: str | None = None  # e.g. a Norwegian organisasjonsnummer
    legal_form: str | None = None  # the register's own code, e.g. "ENK", "AS"
    sole_trader: bool | None = None  # a person trading in their own name: personal data under GDPR
    registry_match: str | None = None  # how it was tied to its register entry: "register" (it came from there),
    #                                    or the proof of the match: "phone", "website" or "postcode"
    activity_code: str | None = None  # the register's activity code (NACE-based in Europe), e.g. "10.710"

    def to_raw_record(self) -> RawBusinessRecord:
        return RawBusinessRecord(
            name=self.name,
            industry=self.category,
            city=self.city,
            province=self.province,
            address=self.address,
            phone=self.phone,
            website=self.website,
            email=self.email,
            facebook=self.facebook,
            source_license=self.license,
            registry_match=self.registry_match,
            source_ref=self.place_id,
            latitude=str(self.latitude) if self.latitude is not None else None,
            longitude=str(self.longitude) if self.longitude is not None else None,
            country=self.country,
            registry_id=self.registry_id,
            legal_form=self.legal_form,
            sole_trader=None if self.sole_trader is None else str(self.sole_trader).lower(),
            activity_code=self.activity_code,
        )


@dataclass(frozen=True)
class SourceDescriptor:
    id: str
    name: str
    category: SourceCategory
    discovery_source: DiscoverySource  # how businesses from it are labelled
    requires_key: bool
    configured: bool  # usable right now (key present, not disabled)
    billed: bool = False  # each call can cost money
    note: str | None = None
    countries: tuple[str, ...] | None = None  # the only countries it covers; None: any


class DiscoveryProvider(Protocol):
    id: str
    name: str

    def discover(self, query: DiscoveryQuery) -> list[DiscoveredBusiness]: ...
