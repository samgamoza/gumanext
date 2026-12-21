"""Norwegian map listings joined to the business register. No network: the register is mocked."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.domains.business_discovery.enums import DiscoverySource
from app.domains.business_discovery.providers.base import DiscoveredBusiness
from app.domains.compliance.contact_rules import ContactChannel, ContactSubject, subject_of
from app.models import Business, BusinessContact
from app.services import campaign_service, discovery_service, register_service
from app.services.contact_policy_service import ContactPolicyService
from app.services.discovery_service import DiscoveryService
from app.services.support import SYSTEM

ENTITIES = {
    "111": {"organisasjonsnummer": "111", "navn": "GODT BRØD AS", "organisasjonsform": {"kode": "AS"},
            "telefon": "55 12 34 56", "epostadresse": "post@godtbrod.no", "naeringskode1": {"kode": "10.710"},
            "forretningsadresse": {"postnummer": "5003", "poststed": "BERGEN", "adresse": ["Gate 1"]}},
    "222": {"organisasjonsnummer": "222", "navn": "FRISØR LIEN", "organisasjonsform": {"kode": "ENK"},
            "forretningsadresse": {"postnummer": "5010", "poststed": "BERGEN"}},
    "333": {"organisasjonsnummer": "333", "navn": "STENGT BAKERI AS", "organisasjonsform": {"kode": "AS"},
            "konkurs": True, "forretningsadresse": {"postnummer": "5003"}},
}
UNITS = [{"organisasjonsnummer": "912", "navn": "GODT BRØD FLØYEN", "overordnetEnhet": "111",
          "organisasjonsform": {"kode": "BEDR"}, "beliggenhetsadresse": {"postnummer": "5014"}}]


def register(request: httpx.Request) -> httpx.Response:
    path, name = request.url.path, request.url.params.get("navn", "").lower()
    number = path.rsplit("/", 1)[-1]
    if number.isdigit():
        return httpx.Response(200, json=ENTITIES[number]) if number in ENTITIES else httpx.Response(410)
    if path.endswith("underenheter"):
        return httpx.Response(200, json={"_embedded": {"underenheter": [
            u for u in UNITS if name in u["navn"].lower()]}})
    word = name.split()[0] if name else ""
    return httpx.Response(200, json={"_embedded": {"enheter": [
        e for e in ENTITIES.values() if word in e["navn"].lower().split()]}})


def listing(name, address, phone="+4740000000", **kw) -> DiscoveredBusiness:
    return DiscoveredBusiness(**{"name": name, "source": "overture", "category": "bakery", "address": address,
                                 "city": "Bergen", "phone": phone, "country": "NO", "place_id": f"overture:{name}",
                                 "license": "CDLA-Permissive-2.0"} | kw)


def client(handler=register) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_match_adds_what_the_register_knows():
    r = register_service.confirm_listings([listing("Godt Brød", "Gate 1, 5003")], client(), "t")
    b = r.items[0]
    assert (b.registry_id, b.legal_form, b.sole_trader, b.registry_match) == ("111", "AS", False, "postcode")
    assert b.phone == "+4740000000" and b.email == "post@godtbrod.no"  # its own kept, the missing one filled in
    assert b.license == "CDLA-Permissive-2.0, NLOD-2.0" and (r.checked, r.confirmed) == (1, 1)


def test_a_branch_takes_its_legal_facts_from_the_organisation():
    b = register_service.confirm_listings([listing("Godt Brød Fløyen", "Vei 2, 5014")], client(), "t").items[0]
    assert (b.registry_id, b.legal_form, b.sole_trader) == ("111", "AS", False)


def test_a_sole_trader_stays_protected_and_a_bankrupt_business_is_left_out():
    r = register_service.confirm_listings(
        [listing("Frisør Lien", "Gate 3, 5010"), listing("Stengt Bakeri", "Gate 1, 5003")], client(), "t")
    assert [(b.name, b.sole_trader) for b in r.items] == [("Frisør Lien", True)]
    assert (r.confirmed, r.closed) == (1, 1)
    assert subject_of(r.items[0].sole_trader, "NO") is ContactSubject.SOLE_TRADER


def test_an_unmatched_or_foreign_listing_is_untouched():
    items = [listing("Ukjent", "Gate 1, 5003"), listing("Godt Brød", "Gate 1, 5003", country="SE")]
    r = register_service.confirm_listings(items, client(), "t")
    assert r.items == items and (r.checked, r.confirmed) == (1, 0)


def test_a_register_that_is_down_costs_nothing_but_a_warning():
    calls = []
    items = [listing(f"Bakeri {n}", "Gate 1, 5003") for n in range(50)]
    r = register_service.confirm_listings(
        items, client(lambda q: (calls.append(q), httpx.Response(503))[1]), "t")
    assert r.items == items and "50 of 50" in r.warnings[0]
    assert len(calls) == register_service.BATCH  # the rest wasn't asked for


def test_cancelling_stops_the_checking():
    items = [listing("Godt Brød", "Gate 1, 5003")]
    assert register_service.confirm_listings(items, client(), "t", lambda done, total: False).items == items


@pytest.mark.parametrize(("address", "code"), [("Gate 12, 5003", "5003"), ("Storgata 1234, 5003 Bergen", "5003"),
                                               ("Gate 1", None), (None, None)])
def test_postcodes(address, code):
    assert register_service._postcode(address) == code


def _import(db, items) -> register_service.RegisterResult:
    service = DiscoveryService(db, get_settings())
    result = service.confirm_norwegian(items, client(), SYSTEM, enrichment_tiers=[])
    records, hook = service.import_hook(result.items, SYSTEM, enrichment_tiers=[])
    service_run = campaign_service.BusinessService(db, get_settings()).import_records(
        records, DiscoverySource.OVERTURE, SYSTEM, on_created=hook)
    assert not service_run.errors
    return result


def test_an_entry_imported_earlier_gets_its_phone_instead_of_a_twin(db):
    from app.schemas.business import BusinessCreate
    bare = campaign_service.BusinessService(db, get_settings()).create(BusinessCreate(
        name="Godt Brød As", city="Bergen", country="NO", source=DiscoverySource.BRREG, registry_id="111",
        legal_form="AS", sole_trader=False), SYSTEM)
    result = _import(db, [listing("Godt Brød", "Gate 1, 5003")])
    assert result.merged == 1
    rows = db.scalars(select(Business).where(Business.registry_id == "111")).all()
    assert [r.id for r in rows] == [bare.id] and rows[0].phone == "4740000000"
    assert rows[0].registry_match == "postcode"
    assert db.scalar(select(BusinessContact.value).where(BusinessContact.business_id == bare.id,
                                                         BusinessContact.kind == "phone")) == "4740000000"
    # The organisation's second shop is a place of its own, not a duplicate.
    assert _import(db, [listing("Godt Brød Fløyen", "Vei 2, 5014", "+4741111111")]).merged == 0
    assert len(db.scalars(select(Business).where(Business.registry_id == "111")).all()) == 2


def test_a_sweep_joins_both_sources_and_the_rules_follow(client_api, db, admin_headers, monkeypatch):
    found = {"overture": [listing("Godt Brød", "Gate 1, 5003")],
             "brreg": [DiscoveredBusiness(name="Godt Brød As", source="brreg", city="Bergen", country="NO",
                                          registry_id="111", legal_form="AS", sole_trader=False,
                                          registry_match="register", place_id="brreg:111")]}

    class Provider:
        def __init__(self, source):
            self.source = source

        def discover(self, _):
            return found[self.source]

    monkeypatch.setattr(campaign_service, "build_provider", lambda s, *_: Provider(s))
    monkeypatch.setattr(campaign_service, "sleep", lambda _: None)
    monkeypatch.setattr(discovery_service, "http_client_factory", client)
    service = campaign_service.CampaignService(db, get_settings())
    c = service.create({"name": "Bergen", "country": "NO", "cities": ["Bergen"], "categories": ["bakery"],
                        "sources": ["overture", "brreg"], "enrichment_tiers": []}, SYSTEM)
    run = service.execute(service.start(c, SYSTEM).id)
    assert (run.status.value, run.created_count, run.duplicate_count) == ("completed", 1, 1), run.errors
    assert run.progress["register"] == {"checked": 1, "confirmed": 1, "closed": 0, "merged": 1}
    b = db.scalar(select(Business).where(Business.registry_id == "111"))
    assert b.phone == "4740000000" and b.sole_trader is False
    # Once Norway's rule for companies is reviewed, this confirmed company may be emailed; AI calls still wait.
    client_api.put("/api/v1/compliance/contact-rules/NO/email/company", json={"rule": "allowed"},
                   headers=admin_headers)
    policy = ContactPolicyService(db)
    assert policy.permits(b, ContactChannel.EMAIL).allowed and not policy.permits(b, ContactChannel.AI_CALL).allowed


@pytest.fixture
def client_api(request):
    return request.getfixturevalue("client")
