"""Campaigns outside the Philippines: numbers, queries, Norway's register, and the country contact rules."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.domains.business_discovery.normalization import build_dedupe_key, normalize_phone
from app.domains.business_discovery.providers.base import DiscoveryError, DiscoveryQuery
from app.domains.business_discovery.providers.brreg import BrregDiscoveryProvider, build_params, map_entity
from app.domains.business_discovery.providers.google_places import GooglePlacesDiscoveryProvider
from app.domains.business_discovery.providers.osm import build_query
from app.domains.compliance.contact_rules import (
    ContactChannel,
    ContactRuleKind,
    ContactSubject,
    RuleRecord,
    decide,
    mentions_ai,
    subject_of,
    with_ai_disclosure,
)
from app.domains.geo.countries import COUNTRIES, UnknownCountryError, country_or_home, get_country
from app.domains.sales.playbooks import DEFAULT_PLAYBOOK, PlaybookError, in_quiet_hours, validate_steps
from app.domains.taxonomy.activity_codes import as_nace, nace_codes_for


# --- Phone numbers ---------------------------------------------------------------------------------
@pytest.mark.parametrize(("raw", "country", "expected"), [
    ("0917 123 4567", "PH", "639171234567"),        # home country: unchanged
    ("+63 917 123 4567", "PH", "639171234567"),
    ("22 12 34 56", "NO", "4722123456"),            # Norway: no trunk prefix
    ("+47 22 12 34 56", "NO", "4722123456"),         # already international: kept, not given a "63"
    ("030 1234567", "DE", "49301234567"),            # Germany: trunk 0 dropped
    ("+49 89 92745290", "DE", "498992745290"),
    ("044 668 18 00", "CH", "41446681800"),
    ("02 555 12 34", "BE", "3225551234"),
    ("06 1234 5678", "IT", "390612345678"),          # Italy: the 0 is part of the number
    ("0041 44 668 18 00", "DE", "41446681800"),      # 00: international, whatever the country
])
def test_numbers_are_read_in_their_own_country(raw, country, expected):
    c = get_country(country)
    code, trunk = ("63", "0") if country == "PH" else (c.calling_code, c.trunk_prefix)
    assert normalize_phone(raw, code, trunk) == expected


def test_a_plus_number_is_never_given_the_home_country_code():
    assert normalize_phone("+47 22 12 34 56") == "4722123456"  # was "634722123456" before


def test_dedupe_keys_keep_their_old_form_at_home_and_add_the_country_abroad():
    assert build_dedupe_key("Bakery", "Oslo", None) == build_dedupe_key("Bakery", "Oslo", None, "PH")
    assert build_dedupe_key("Bakery", "Oslo", None, "NO").endswith("|NO")


def test_countries():
    assert get_country("no").name == "Norway" and get_country(None).code == "PH"
    assert all(COUNTRIES[c].european for c in ("BE", "NO", "CH", "DE", "GB"))
    assert not COUNTRIES["PH"].european
    with pytest.raises(UnknownCountryError):
        get_country("XX")
    assert country_or_home("XX").code == "PH"


# --- Queries ------------------------------------------------------------------------------------------
def test_osm_looks_a_european_city_up_by_exact_name_inside_its_country():
    ql = build_query(DiscoveryQuery(category="bakery", city="München", country="DE"))
    assert 'area["ISO3166-1"="DE"]["admin_level"="2"]->.country;' in ql
    assert '["name"="München"]' in ql and '["name:en"="München"]' in ql
    assert "[timeout:90]" in ql


def test_osm_never_uses_a_philippine_bounding_box_abroad():
    assert "14.55" not in build_query(DiscoveryQuery(category="bakery", city="Manila", country="DE"))
    assert "14.55" in build_query(DiscoveryQuery(category="bakery", city="Manila"))


def test_google_places_searches_the_campaign_country():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"places": [{"id": "p1", "displayName": {"text": "Baker"},
                                                     "nationalPhoneNumber": "22 12 34 56"}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        found = GooglePlacesDiscoveryProvider(client, "k").discover(
            DiscoveryQuery(category="bakery", city="Oslo", country="NO"))
    body = seen[0].read().decode()
    assert '"regionCode":"NO"' in body.replace(" ", "") and "Oslo, Norway" in body
    assert found[0].country == "NO"


# --- Norway's register ----------------------------------------------------------------------------
ENTITY = {"organisasjonsnummer": "927464527", "navn": "ISMAIL BAKERI",
          "organisasjonsform": {"kode": "ENK"}, "naeringskode1": {"kode": "47.240", "beskrivelse": "Bakervarer"},
          "forretningsadresse": {"adresse": ["Tokerudberget 1"], "postnummer": "0986", "poststed": "OSLO"},
          "hjemmeside": "www.example.no"}


def test_a_register_entry_becomes_a_business_with_its_legal_facts():
    b = map_entity(ENTITY, DiscoveryQuery(category="bakery", city="Oslo", country="NO"))
    assert b is not None and b.name == "Ismail Bakeri" and b.city == "Oslo"
    assert (b.registry_id, b.legal_form, b.sole_trader, b.activity_code) == ("927464527", "ENK", True, "47.240")
    assert b.website == "https://www.example.no" and b.country == "NO" and b.place_id == "brreg:927464527"
    company = map_entity({**ENTITY, "organisasjonsform": {"kode": "AS"}}, DiscoveryQuery(category="x", country="NO"))
    assert company is not None and company.sole_trader is False


@pytest.mark.parametrize("entity", [
    {**ENTITY, "konkurs": True}, {**ENTITY, "underAvvikling": True},
    {**ENTITY, "organisasjonsform": {"kode": "KBO"}}, {**ENTITY, "navn": "Bakeri As Konkursbo"},
])
def test_bankrupt_and_closing_businesses_are_left_out(entity):
    assert map_entity(entity, DiscoveryQuery(category="bakery", country="NO")) is None


def test_a_register_entry_keeps_its_contacts_and_survives_a_bad_email():
    q = DiscoveryQuery(category="bakery", country="NO")
    good = map_entity({**ENTITY, "telefon": "22 12 34 56", "epostadresse": "post@example.no"}, q)
    bad = map_entity({**ENTITY, "epostadresse": "vidar@-example.no"}, q)
    assert good is not None and (good.phone, good.email) == ("22 12 34 56", "post@example.no")
    assert bad is not None and bad.email is None


def test_the_register_is_searched_by_activity_code_and_municipality():
    params = build_params(DiscoveryQuery(category="bakery", city="Bergen", country="NO", limit=20), ["10.71"])
    assert params["naeringskode"] == "10.71" and params["forretningsadresse.kommune"] == "BERGEN"
    assert params["konkurs"] == "false" and params["size"] == 20


def test_the_register_widens_a_code_that_finds_nothing_to_its_group():
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        code = parse_qs(urlparse(str(request.url)).query)["naeringskode"][0]
        asked.append(code)
        if code == "86.23":
            return httpx.Response(200, json={"_embedded": {"enheter": []}, "page": {"totalPages": 0}})
        return httpx.Response(200, json={"_embedded": {"enheter": [ENTITY]}, "page": {"totalPages": 1}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        found = BrregDiscoveryProvider(client, user_agent="test").discover(
            DiscoveryQuery(category="dental clinic", city="Oslo", country="NO", limit=5))
    assert asked == ["86.23", "86.2"] and len(found) == 1


def test_the_register_only_covers_norway():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client, \
            pytest.raises(DiscoveryError, match="only covers Norway"):
        BrregDiscoveryProvider(client, user_agent="test").discover(DiscoveryQuery(category="bakery", country="DE"))


@pytest.mark.parametrize(("category", "codes"), [
    ("bakery", ["10.71"]), ("dental clinic", ["86.23"]), ("auto repair", ["95.31"]), ("10.71", ["10.71"]),
    ("zzzz", []),
])
def test_activity_codes_for_a_category(category, codes):
    assert nace_codes_for(category) == codes


def test_isic_codes_become_nace_codes():
    assert (as_nace("1071"), as_nace("10"), as_nace("C")) == ("10.71", "10", None)


# --- Contact rules ------------------------------------------------------------------------------------
REVIEWED_ALLOWED = RuleRecord(ContactRuleKind.ALLOWED, reviewed=True)


def test_home_country_without_rules_keeps_working_as_before():
    assert decide("PH", ContactChannel.AI_CALL, ContactSubject.COMPANY, None, False).allowed


def test_an_unreviewed_european_rule_waits_for_consent():
    d = decide("DE", ContactChannel.EMAIL, ContactSubject.COMPANY, RuleRecord(ContactRuleKind.ALLOWED, False), False)
    assert not d.allowed and d.needs_consent and "not reviewed" in d.reason


def test_a_reviewed_rule_is_enforced():
    assert decide("NO", ContactChannel.EMAIL, ContactSubject.COMPANY, REVIEWED_ALLOWED, False).allowed
    blocked = decide("NO", ContactChannel.SMS, ContactSubject.COMPANY,
                     RuleRecord(ContactRuleKind.BLOCKED, True), True)
    assert not blocked.allowed and not blocked.needs_consent


@pytest.mark.parametrize("country", ["BE", "NO", "CH", "DE", "GB", "FR"])
def test_an_ai_call_in_europe_always_needs_consent(country):
    d = decide(country, ContactChannel.AI_CALL, ContactSubject.COMPANY, REVIEWED_ALLOWED, has_consent=False)
    assert not d.allowed and d.needs_consent
    assert decide(country, ContactChannel.AI_CALL, ContactSubject.COMPANY, REVIEWED_ALLOWED, has_consent=True).allowed


def test_an_unknown_kind_of_business_is_a_sole_trader_in_europe():
    assert subject_of(None, "DE") is ContactSubject.SOLE_TRADER
    assert subject_of(None, "PH") is ContactSubject.COMPANY
    assert subject_of(False, "DE") is ContactSubject.COMPANY


# --- AI disclosure and local time ----------------------------------------------------------------------
def test_every_ai_call_opens_by_saying_it_is_an_ai():
    script = with_ai_disclosure("Ask for the owner.", "GumaNext")
    assert script.startswith("Open the call by saying clearly that you are an AI assistant")
    assert with_ai_disclosure(script, "GumaNext") == script  # not added twice


def test_an_ai_call_step_must_disclose():
    validate_steps(DEFAULT_PLAYBOOK["steps"])
    assert mentions_ai(next(s["script"] for s in DEFAULT_PLAYBOOK["steps"] if s["channel"] == "ai_call"))
    with pytest.raises(PlaybookError, match="AI assistant"):
        validate_steps([{"key": "c", "channel": "ai_call", "when": "enrolled", "script": "Ask for the owner."}])


def test_quiet_hours_are_local():
    noon_utc = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)  # 20:00 in Manila, 13:00 in Oslo
    assert in_quiet_hours(noon_utc, 20, 8)
    assert not in_quiet_hours(noon_utc, 20, 8, "Europe/Oslo")
