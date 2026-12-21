"""The United States, United Kingdom, Canada, Australia and New Zealand: places, clocks and AI-call rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core.config import get_settings
from app.domains.business_discovery.normalization import normalize_phone
from app.domains.business_discovery.providers.base import DiscoveryQuery
from app.domains.business_discovery.providers.google_places import text_query
from app.domains.business_discovery.providers.osm import build_query
from app.domains.compliance.contact_rules import SUGGESTED, ConsentSource, ContactChannel
from app.domains.geo.countries import get_country
from app.domains.geo.regions import region_code, region_name, split_place, zones_for
from app.models import PhoneLineCheck
from app.schemas.business import BusinessCreate
from app.services import phone_line_service
from app.services.business_service import BusinessService
from app.services.contact_policy_service import ContactPolicyService
from app.services.phone_line_service import PhoneLineService
from app.services.support import SYSTEM

LANDLINE = {"line_type_intelligence": {"type": "landline"}, "caller_name": {"caller_type": "BUSINESS"}}


# --- Places, numbers and clocks ----------------------------------------------------------------------
@pytest.mark.parametrize(("raw", "country", "expected"), [
    ("(217) 314-9435", "US", "12173149435"), ("1-217-314-9435", "US", "12173149435"),
    ("+1 416 555 0123", "CA", "14165550123"), ("(03) 5264 5082", "AU", "61352645082"),
    ("09 555 1234", "NZ", "6495551234"), ("020 7946 0958", "GB", "442079460958"),
])
def test_numbers(raw, country, expected):
    c = get_country(country)
    assert normalize_phone(raw, c.calling_code, c.trunk_prefix) == expected


def test_regions():
    assert split_place("Springfield, il", "US") == ("Springfield", "IL")
    assert split_place("St. John's, Newfoundland and Labrador", "CA") == ("St. John's", "NL")
    assert split_place("Frankfurt, Oder", "DE") == ("Frankfurt, Oder", None)  # no regions there: left alone
    assert region_code("AU", "AU-VIC") == "VIC" and region_name("US", "US-IL") == "Illinois"
    assert region_code("US", "ON") is None
    with pytest.raises(ValueError, match="not a state"):
        split_place("Springfield, Ilinois", "US")


def test_an_unknown_region_gets_every_clock_of_its_country():
    assert zones_for("US", "Texas") == ("America/Chicago", "America/Denver")
    assert {"America/New_York", "Pacific/Honolulu"} <= set(zones_for("US"))
    assert zones_for("GB") == ("Europe/London",) and zones_for("XX") == ("Asia/Manila",)


def test_searches_stay_inside_the_state():
    q = DiscoveryQuery(category="bakery", city="Springfield, Illinois", country="US")
    assert 'area["ISO3166-2"="US-IL"]' in build_query(q) and '["name"="Springfield"]' in build_query(q)
    assert text_query(q) == "bakery in Springfield, Illinois, United States"


def test_a_campaign_with_an_unknown_state_is_refused(client, operator_headers):
    body = {"name": "US", "country": "US", "categories": ["bakery"], "sources": ["overture"],
            "cities": ["Austin, Texass"]}
    refused = client.post("/api/v1/discovery/campaigns", json=body, headers=operator_headers)
    assert refused.status_code == 422 and "Texass" in refused.text
    made = client.post("/api/v1/discovery/campaigns", json=body | {"cities": ["Austin, Texas"]},
                       headers=operator_headers)
    assert made.status_code == 201 and made.json()["cities"] == ["Austin, Texas"]


def test_the_screens_learn_what_each_country_allows(client, operator_headers):
    got = {c["code"]: c for c in client.get("/api/v1/discovery/countries", headers=operator_headers).json()}
    assert {k: got[k]["ai_calls"] for k in ("GB", "US", "CA", "AU", "NZ", "DE")} == {
        "GB": "consent", "US": "landline", "CA": "consent", "AU": "review", "NZ": "review", "DE": "consent"}
    assert all(got[k]["needs_review"] for k in ("GB", "US", "CA", "AU", "NZ")) and not got["PH"]["needs_review"]
    assert got["US"]["has_regions"] and not got["NZ"]["has_regions"] and not got["US"]["line_lookup"]


# --- AI calls -------------------------------------------------------------------------------------------
@pytest.fixture
def twilio(monkeypatch):
    """A configured lookup service whose answer a test can change; returns the requests it got."""
    settings = get_settings()
    monkeypatch.setattr(settings, "line_lookup_provider", "twilio")
    monkeypatch.setattr(settings, "twilio_account_sid", "AC-test")
    monkeypatch.setattr(settings, "twilio_auth_token", "secret-test")
    state = {"answer": LANDLINE, "status": 200, "seen": []}

    def handler(request):
        state["seen"].append(request)
        return httpx.Response(state["status"], json=state["answer"])

    monkeypatch.setattr(phone_line_service, "http_client_factory",
                        lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return state


def business(db, country="US", **kw):
    return BusinessService(db, get_settings()).create(BusinessCreate(**{
        "name": "Main Street Bakery", "industry": "bakery", "city": "Springfield", "phone": "+12173149435",
        "country": country} | kw), SYSTEM)


def allow(client, headers, country, subject="company"):
    return client.put(f"/api/v1/compliance/contact-rules/{country}/ai_call/{subject}", json={"rule": "allowed"},
                      headers=headers)


def ai(db, b) -> bool:
    return ContactPolicyService(db).permits(b, ContactChannel.AI_CALL).allowed


@pytest.mark.parametrize("country", ["GB", "CA"])
def test_consent_can_not_be_waived_in_the_uk_or_canada(client, db, admin_headers, country):
    refused = allow(client, admin_headers, country)
    assert refused.status_code == 422 and "prior consent" in refused.text
    assert not ai(db, business(db, country, sole_trader=False))


@pytest.mark.parametrize("country", ["AU", "NZ"])
def test_australia_and_new_zealand_wait_for_a_reviewed_rule(client, db, admin_headers, country):
    b = business(db, country, sole_trader=False)
    assert not ai(db, b)
    assert allow(client, admin_headers, country).status_code == 200
    db.expire_all()
    assert ai(db, b)


def test_a_us_business_landline_can_be_called_once_the_rule_is_reviewed(client, db, admin_headers, twilio):
    b = business(db)
    assert not ai(db, b) and not twilio["seen"]  # unreviewed: refused before any paid lookup
    assert allow(client, admin_headers, "US").status_code == 200
    db.expire_all()
    assert ai(db, b) and ai(db, b)
    assert len(twilio["seen"]) == 1  # the answer is kept
    assert twilio["seen"][0].url.path.endswith("/+12173149435")


@pytest.mark.parametrize("answer", [
    {"line_type_intelligence": {"type": "mobile"}, "caller_name": {"caller_type": "BUSINESS"}},
    {"line_type_intelligence": {"type": "landline"}, "caller_name": {"caller_type": "CONSUMER"}},
    {"line_type_intelligence": {"type": "nonFixedVoip"}, "caller_name": {"caller_type": "BUSINESS"}},
    {"line_type_intelligence": None, "caller_name": None},
])
def test_any_other_us_line_waits_for_consent(client, db, admin_headers, twilio, answer):
    twilio["answer"] = answer
    allow(client, admin_headers, "US")
    b = business(db)
    decision = ContactPolicyService(db).permits(b, ContactChannel.AI_CALL)
    assert not decision.allowed and decision.needs_consent
    ContactPolicyService(db).record_consent(b, ContactChannel.AI_CALL, ConsentSource.STAFF_RECORDED, SYSTEM,
                                            evidence="Owner agreed in writing")
    assert ai(db, b)


@pytest.mark.parametrize("kw", [{"sole_trader": True}, {"name": "Bright Smile Dental", "industry": "dental clinic"},
                                {"name": "Corner Pharmacy", "industry": "pharmacy"}, {"phone": None}])
def test_us_sole_traders_and_health_care_are_never_looked_up(client, db, admin_headers, twilio, kw):
    allow(client, admin_headers, "US")
    assert not ai(db, business(db, **kw)) and not twilio["seen"]


def test_a_us_sole_trader_rule_can_not_be_relaxed(client, admin_headers):
    assert allow(client, admin_headers, "US", "sole_trader").status_code == 422


def test_without_a_lookup_service_or_when_it_fails_the_answer_is_no(client, db, admin_headers, twilio, monkeypatch,
                                                                    caplog):
    allow(client, admin_headers, "US")
    b = business(db)
    twilio["status"] = 500
    assert not ai(db, b)
    assert "12173149435" not in caplog.text and "secret-test" not in caplog.text
    monkeypatch.setattr(get_settings(), "line_lookup_provider", "none")
    asked = len(twilio["seen"])
    assert not ai(db, b) and len(twilio["seen"]) == asked


def test_an_old_answer_is_asked_again(db, twilio):
    db.add(PhoneLineCheck(number="12173149435", line_type="landline", owner_type="business", provider="twilio",
                          checked_at=datetime.now(UTC) - timedelta(days=15)))
    db.flush()
    twilio["answer"] = {"line_type_intelligence": {"type": "mobile"}, "caller_name": {"caller_type": "BUSINESS"}}
    assert not PhoneLineService(db).is_business_landline("12173149435") and len(twilio["seen"]) == 1


def test_every_new_country_has_a_full_set_of_suggestions():
    assert all(len(SUGGESTED[c]) == 8 for c in ("GB", "US", "CA", "AU", "NZ"))
