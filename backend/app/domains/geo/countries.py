"""The countries a discovery campaign can target, and what each one changes.

Each country brings its own telephone calling code and trunk prefix (the "0" dialled inside the country and
dropped internationally), its business timezone (quiet hours and calling hours are local), and whether
European marketing law applies (`european`): EU and EEA members, Switzerland and the United Kingdom, where
an automated marketing call needs the callee's prior consent (ePrivacy Directive art. 13; UK PECR reg. 19).

The United Kingdom, United States, Canada, Australia and New Zealand each have their own rule for AI calls
(`AiCalls`), and those that span several time zones have regions (app.domains.geo.regions).

The list is not exhaustive. A country is added here, with its calling facts checked, before a campaign can
target it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AiCalls(StrEnum):
    """What the law of a country leaves open for an AI agent's sales call. Fixed here, not in settings."""

    CONSENT = "consent"  # always needs prior consent: Europe, the UK, Canada (CRTC rules on automatic dialling)
    LANDLINE = "landline"  # no consent needed for a confirmed business landline, and only that: the United States
    REVIEW = "review"  # no clear rule found: staff decide after taking advice, and until then it needs consent


@dataclass(frozen=True)
class Country:
    code: str  # ISO 3166-1 alpha-2
    name: str
    calling_code: str  # without "+", e.g. "49"
    trunk_prefix: str  # dropped when dialling from abroad: "0" in most of Europe, "" in Norway, Italy...
    timezone: str  # IANA name of the main business timezone
    european: bool  # EU/EEA, Switzerland or the UK: European marketing-consent rules apply
    ai_calls: AiCalls = AiCalls.CONSENT

    @property
    def needs_review(self) -> bool:
        """Contact rules must be reviewed before they take effect: everywhere but the home country."""
        return self.code != HOME_COUNTRY


def _c(code: str, name: str, calling: str, trunk: str, tz: str, european: bool = True,
       ai_calls: AiCalls = AiCalls.CONSENT) -> Country:
    return Country(code, name, calling, trunk, tz, european, ai_calls)


COUNTRIES: dict[str, Country] = {c.code: c for c in (
    _c("PH", "Philippines", "63", "0", "Asia/Manila", european=False, ai_calls=AiCalls.REVIEW),
    # European Union
    _c("AT", "Austria", "43", "0", "Europe/Vienna"),
    _c("BE", "Belgium", "32", "0", "Europe/Brussels"),
    _c("BG", "Bulgaria", "359", "0", "Europe/Sofia"),
    _c("HR", "Croatia", "385", "0", "Europe/Zagreb"),
    _c("CY", "Cyprus", "357", "", "Asia/Nicosia"),
    _c("CZ", "Czechia", "420", "", "Europe/Prague"),
    _c("DK", "Denmark", "45", "", "Europe/Copenhagen"),
    _c("EE", "Estonia", "372", "", "Europe/Tallinn"),
    _c("FI", "Finland", "358", "0", "Europe/Helsinki"),
    _c("FR", "France", "33", "0", "Europe/Paris"),
    _c("DE", "Germany", "49", "0", "Europe/Berlin"),
    _c("GR", "Greece", "30", "", "Europe/Athens"),
    _c("HU", "Hungary", "36", "06", "Europe/Budapest"),
    _c("IE", "Ireland", "353", "0", "Europe/Dublin"),
    _c("IT", "Italy", "39", "", "Europe/Rome"),  # the leading 0 of Italian landlines is part of the number
    _c("LV", "Latvia", "371", "", "Europe/Riga"),
    # Lithuania is moving from its old "8" trunk prefix to "0"; normalize_phone accepts both.
    _c("LT", "Lithuania", "370", "0", "Europe/Vilnius"),
    _c("LU", "Luxembourg", "352", "", "Europe/Luxembourg"),
    _c("MT", "Malta", "356", "", "Europe/Malta"),
    _c("NL", "Netherlands", "31", "0", "Europe/Amsterdam"),
    _c("PL", "Poland", "48", "", "Europe/Warsaw"),
    _c("PT", "Portugal", "351", "", "Europe/Lisbon"),
    _c("RO", "Romania", "40", "0", "Europe/Bucharest"),
    _c("SK", "Slovakia", "421", "0", "Europe/Bratislava"),
    _c("SI", "Slovenia", "386", "0", "Europe/Ljubljana"),
    _c("ES", "Spain", "34", "", "Europe/Madrid"),
    _c("SE", "Sweden", "46", "0", "Europe/Stockholm"),
    # EEA, Switzerland and the United Kingdom
    _c("IS", "Iceland", "354", "", "Atlantic/Reykjavik"),
    _c("LI", "Liechtenstein", "423", "", "Europe/Vaduz"),
    _c("NO", "Norway", "47", "", "Europe/Oslo"),
    _c("CH", "Switzerland", "41", "0", "Europe/Zurich"),
    _c("GB", "United Kingdom", "44", "0", "Europe/London"),
    # Elsewhere. The time zone is the most populous one; regions.py has the others.
    _c("US", "United States", "1", "1", "America/New_York", european=False, ai_calls=AiCalls.LANDLINE),
    _c("CA", "Canada", "1", "1", "America/Toronto", european=False),
    _c("AU", "Australia", "61", "0", "Australia/Sydney", european=False, ai_calls=AiCalls.REVIEW),
    _c("NZ", "New Zealand", "64", "0", "Pacific/Auckland", european=False, ai_calls=AiCalls.REVIEW),
)}

HOME_COUNTRY = "PH"  # where the product started: its existing behaviour is the default


class UnknownCountryError(ValueError):
    pass


def get_country(code: str | None) -> Country:
    country = COUNTRIES.get((code or HOME_COUNTRY).strip().upper())
    if country is None:
        raise UnknownCountryError(f"Unsupported country: {code!r}")
    return country


def country_or_home(code: str | None) -> Country:
    """For reading stored data: an unsupported code falls back to the home country instead of failing."""
    try:
        return get_country(code)
    except UnknownCountryError:
        return COUNTRIES[HOME_COUNTRY]


def is_home(code: str | None) -> bool:
    """Is this business in the home country? One with no country recorded is."""
    return country_or_home(code).code == HOME_COUNTRY


def american_spelling(code: str | None) -> bool:
    """Does this country write "tire" and "color"? The others we cover write "tyre" and "colour".
    Canada mixes the two ("tire" but "colour"); it gets the American one."""
    return country_or_home(code).code in ("US", "PH", "CA")


def country_choices() -> list[Country]:
    """Home country first, then the rest by name."""
    return [COUNTRIES[HOME_COUNTRY], *sorted((c for c in COUNTRIES.values() if c.code != HOME_COUNTRY),
                                             key=lambda c: c.name)]
