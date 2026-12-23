"""European campaigns through the API: countries, campaign validation, contact rules and consent."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.domains.compliance.contact_rules import ContactChannel
from app.domains.dialer import CallOutcome, DialerEvent, external_ref
from app.models import Business, ContactConsent
from app.schemas.business import BusinessCreate
from app.services.business_service import BusinessService
from app.services.contact_policy_service import ContactPolicyService
from app.services.dialer_outcomes import DialerOutcomes
from app.services.outreach_service import OutreachService
from app.services.support import SYSTEM

CAMPAIGN = {"name": "Oslo bakeries", "cities": ["Oslo"], "categories": ["bakery"], "sources": ["brreg", "osm"],
            "country": "NO", "enrichment_tiers": []}


def _business(db, country="DE", sole_trader=None, name="Bäckerei Test") -> Business:
    return BusinessService(db, get_settings()).create(
        BusinessCreate(name=name, city="Berlin", phone="030 1234567", country=country, sole_trader=sole_trader),
        SYSTEM)


def test_countries_list_their_sources_and_rules(client, operator_headers):
    countries = {c["code"]: c for c in client.get("/api/v1/discovery/countries", headers=operator_headers).json()}
    assert next(iter(countries)) == "PH"
    assert "brreg" in countries["NO"]["sources"] and "brreg" not in countries["DE"]["sources"]
    assert "osm" in countries["DE"]["sources"]
    assert countries["NO"]["european"] and not countries["PH"]["european"]
    assert countries["DE"]["rules_reviewed"] == 0 and countries["DE"]["rules_total"] == 8


def test_a_campaign_targets_a_country_its_sources_cover(client, operator_headers):
    made = client.post("/api/v1/discovery/campaigns", json=CAMPAIGN, headers=operator_headers)
    assert made.status_code == 201, made.text
    assert made.json()["country"] == "NO"
    wrong = client.post("/api/v1/discovery/campaigns", json={**CAMPAIGN, "country": "DE"}, headers=operator_headers)
    assert wrong.status_code == 422 and "Not available for Germany" in wrong.text
    unknown = client.post("/api/v1/discovery/campaigns", json={**CAMPAIGN, "country": "XX"}, headers=operator_headers)
    assert unknown.status_code == 422
    old = client.post("/api/v1/discovery/campaigns", json={k: v for k, v in CAMPAIGN.items() if k != "country"}
                      | {"sources": ["osm"]}, headers=operator_headers)
    assert old.json()["country"] == "PH"  # a campaign that names no country is a Philippine one, as before


def test_suggested_rules_do_nothing_until_an_admin_reviews_them(client, db, admin_headers, operator_headers):
    assert ContactPolicyService(db).seed_suggestions() == 74  # 9 countries x 8 rules, and Philippine texts x 2
    db.commit()
    assert ContactPolicyService(db).seed_suggestions() == 0  # idempotent
    rules = client.get("/api/v1/compliance/contact-rules/DE", headers=operator_headers).json()
    assert len(rules) == 8
    assert all(r["effective"] == "consent_required" and not r["reviewed"] for r in rules)
    assert all(r["suggested"] for r in rules)  # seeded as a starting point

    url = "/api/v1/compliance/contact-rules/NO/email/company"
    assert client.put(url, json={"rule": "allowed"}, headers=operator_headers).status_code == 403
    reviewed = client.put(url, json={"rule": "allowed", "note": "Checked with counsel 2026-12-21"},
                          headers=admin_headers)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json() | {"reviewed_at": None} == reviewed.json() | {
        "reviewed": True, "effective": "allowed", "suggested": False, "reviewed_at": None}


def test_an_ai_call_rule_in_europe_cannot_be_relaxed(client, admin_headers):
    r = client.put("/api/v1/compliance/contact-rules/DE/ai_call/company", json={"rule": "allowed"},
                   headers=admin_headers)
    assert r.status_code == 422 and "prior consent" in r.text


def test_staff_record_consent_with_evidence(client, db, operator_headers):
    business = _business(db)
    url = f"/api/v1/businesses/{business.id}/consents"
    assert client.post(url, json={"channel": "ai_call", "evidence": "yes"}, headers=operator_headers).status_code == 422
    made = client.post(url, json={"channel": "ai_call",
                                  "evidence": "Owner emailed on 2026-12-21 asking us to call; mail kept in CRM."},
                       headers=operator_headers)
    assert made.status_code == 201, made.text
    assert ContactPolicyService(db).permits(business, ContactChannel.AI_CALL).allowed
    gone = client.post(f"{url}/withdraw", json={"reason": "Changed their mind"}, headers=operator_headers)
    assert gone.json() == {"withdrawn": 1}
    assert not ContactPolicyService(db).permits(business, ContactChannel.AI_CALL).allowed


def test_an_ai_call_is_refused_without_consent_in_europe(db):
    business = _business(db)
    decision = ContactPolicyService(db).permits(business, ContactChannel.AI_CALL)
    assert not decision.allowed and decision.needs_consent
    # The outreach service refuses on its own, whoever asks: nothing reaches the dialer.
    assert OutreachService(db, get_settings()).push_call(None, business, None, step=0) is None  # type: ignore[arg-type]


def test_a_philippine_business_is_unaffected(db):
    business = _business(db, country="PH", name="Kusina Test")
    assert ContactPolicyService(db).permits(business, ContactChannel.AI_CALL).allowed


def test_a_call_records_consent_and_a_refusal_withdraws_it(db):
    business = _business(db)
    outcomes = DialerOutcomes(db, get_settings())
    now = datetime.now(UTC)
    outcomes.apply(DialerEvent(id="d:1", kind="disposition.recorded", external_ref=external_ref(business.id),
                               occurred_at=now, outcome=CallOutcome.CALLBACK_REQUESTED, notes="Call me Monday",
                               consented_channels=("ai_call",)))
    db.flush()
    kinds = {c.channel for c in db.scalars(select(ContactConsent).where(ContactConsent.business_id == business.id))}
    assert kinds == {ContactChannel.HUMAN_CALL, ContactChannel.AI_CALL}
    outcomes.apply(DialerEvent(id="d:2", kind="disposition.recorded", external_ref=external_ref(business.id),
                               occurred_at=now, outcome=CallOutcome.DO_NOT_CALL, phone_e164="+49301234567"))
    db.flush()
    assert not ContactPolicyService(db).has_consent(business.id, ContactChannel.AI_CALL)


def test_a_callback_request_alone_is_not_consent_to_ai_calls(db):
    business = _business(db)
    DialerOutcomes(db, get_settings()).apply(DialerEvent(
        id="d:3", kind="disposition.recorded", external_ref=external_ref(business.id), occurred_at=datetime.now(UTC),
        outcome=CallOutcome.CALLBACK_REQUESTED))
    db.flush()
    policy = ContactPolicyService(db)
    assert policy.has_consent(business.id, ContactChannel.HUMAN_CALL)
    assert not policy.has_consent(business.id, ContactChannel.AI_CALL)


def test_imported_european_numbers_are_read_in_their_country(db):
    b = BusinessService(db, get_settings()).create(
        BusinessCreate(name="Oslo Bakeri", city="Oslo", phone="22 12 34 56", country="NO"), SYSTEM)
    assert b.phone == "4722123456" and b.country == "NO"


def test_an_overture_sweep_keeps_contacts_and_licence(client, db, operator_headers, monkeypatch):
    import httpx

    from app.domains.business_discovery.providers import overture
    from app.models import BusinessContact
    from app.services import campaign_service, discovery_service

    class Reader:
        def __init__(self, *_):
            pass

        def load(self, *_):
            pass

        def search(self, names, cities, limit):
            return [{"id": "abc", "name": "Bakkerij Test", "phone": "+3232311250", "email": "info@bakkerij.be",
                     "website": None, "socials": None, "category": "bakery", "lat": 51.2, "lon": 4.4,
                     "address": {"freeform": "Meir 1", "locality": "ANTWERPEN", "postcode": "2000"},
                     "licenses": ["Apache-2.0"]}]

    def answer(request):
        found = [{"name": "Antwerpen", "boundingbox": ["51.1", "51.4", "4.2", "4.5"]}]
        return httpx.Response(200, json=found if "nominatim" in request.url.host else {"latest": "2026-12-16.0"})

    monkeypatch.setattr(overture, "DuckDbPlacesReader", Reader)
    monkeypatch.setattr(campaign_service, "sleep", lambda _: None)
    monkeypatch.setattr(discovery_service, "http_client_factory",
                        lambda: httpx.Client(transport=httpx.MockTransport(answer)))
    made = client.post("/api/v1/discovery/campaigns", headers=operator_headers, json={
        **CAMPAIGN, "name": "Antwerp", "country": "BE", "cities": ["Antwerp"], "sources": ["overture"]})
    assert made.status_code == 201, made.text
    service = campaign_service.CampaignService(db, get_settings())
    run = service.execute(service.start(service.list()[0], SYSTEM).id)
    assert (run.status.value, run.created_count, run.errors) == ("completed", 1, [])
    b = db.scalar(select(Business).where(Business.name == "Bakkerij Test"))
    assert (b.phone, b.email, b.country, b.city) == ("3232311250", "info@bakkerij.be", "BE", "Antwerpen")
    assert (b.source.value, b.source_ref, b.source_license) == ("overture", "overture:abc", "Apache-2.0")
    kinds = {c.kind.value for c in db.scalars(select(BusinessContact).where(BusinessContact.business_id == b.id))}
    assert kinds == {"phone", "email"}
    assert not ContactPolicyService(db).permits(b, ContactChannel.AI_CALL).allowed  # still waits for consent
