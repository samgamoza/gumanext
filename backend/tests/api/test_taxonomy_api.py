"""Business taxonomy over HTTP: describe, clarify, search, browse; owner and staff corrections; taxonomy admin."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditLog,
    Business,
    BusinessClassification,
    BusinessOffering,
    ClassificationFeedback,
    ClassificationRun,
    TaxonomyClassificationCode,
    TaxonomyCodeMapping,
    TaxonomyNode,
    Website,
)
from app.services.support import SYSTEM
from app.services.taxonomy_codes import import_codes, import_mappings
from app.services.taxonomy_service import TaxonomyService
from app.workers.factory_worker import FactoryWorker
from tests.api.test_factory_claim_flow import _verification_token

API = "/api/v1"


@pytest.fixture
def taxonomy(seeded, settings):
    return TaxonomyService(seeded, settings).seed()


def analyze(client, text: str, **extra) -> dict:
    response = client.post(f"{API}/classification/analyze", json={"description": text, **extra})
    assert response.status_code == 200, response.text
    return response.json()


# --- Describe and clarify -----------------------------------------------------------------------------------
def test_describing_a_business_returns_a_category_a_website_plan_and_the_evidence(client, taxonomy, db):
    body = analyze(client, "We bake custom cakes and pastries. Text 0917 555 1234")
    assert body["tier"] == "high" and body["primary"]["key"] == "bakery"
    assert body["primary"]["path"] == ["Food and drinks"]
    assert "custom cakes" in body["evidence"]
    assert [p["title"] for p in body["website"]["pages"]][:2] == ["Home", "Products"]
    assert {o["name"] for o in body["offerings"]} == {"Custom cakes", "Pastries"}
    stored = db.get(ClassificationRun, uuid.UUID(body["run_id"]))
    assert "0917" not in stored.input["description"]  # contact details are never stored with the run


def test_an_unclear_description_asks_and_the_answer_settles_it(client, taxonomy):
    first = analyze(client, "I sell rice, vegetables, eggs and grocery products.")
    assert first["question"]["key"] == "customers" and first["alternatives"]
    option = first["question"]["options"].index("Restaurants, stores and other businesses")
    second = client.post(f"{API}/classification/clarify",
                         json={"run_id": first["run_id"], "question": "customers", "answer": option}).json()
    assert second["primary"]["key"] == "wholesale_food"
    assert second["attributes"]["customer_segment"] == ["businesses"]


def test_works_before_the_taxonomy_is_seeded(client):
    assert analyze(client, "cake shop")["primary"]["key"] == "bakery"  # the seed file stands in


# --- Search and browse ------------------------------------------------------------------------------------
@pytest.mark.parametrize(("query", "expected"), [
    ("cake shop", "bakery"), ("turo-turo", "carinderia"), ("aircon repair", "aircon_service"),
    ("gumagawa ng website", "web_development"), ("bak", "bakery"), ("izakaya", "bar"),
])
def test_search_finds_categories_by_any_word_sellers_use(client, taxonomy, query, expected):
    results = client.get(f"{API}/taxonomy/search", params={"q": query}).json()
    assert results[0]["category"]["key"] == expected, results[:3]


def test_browsing_opens_one_level_at_a_time(client, taxonomy):
    top = client.get(f"{API}/taxonomy/categories").json()
    assert "food_drink" in [c["key"] for c in top] and all(c["has_children"] or c["key"] == "other_business"
                                                           for c in top)
    food = client.get(f"{API}/taxonomy/categories", params={"parent": "food_drink"}).json()
    assert {"restaurant", "carinderia", "bakery"} <= {c["key"] for c in food}
    detail = client.get(f"{API}/taxonomy/categories/real_estate").json()
    assert detail["website"]["planned_pages"] == ["Property details", "Property listings"]
    assert {f["key"]: f["available"] for f in detail["website"]["features"]}["property_listings"] is False


# --- Get started: the owner's chosen category builds the site -----------------------------------------------
def test_a_requested_site_follows_the_category_the_owner_chose(client, taxonomy, db, session_factory, settings):
    run = analyze(client, "panaderya, cakes and pandesal")
    response = client.post(f"{API}/public/site-requests", json={
        "business_name": "Panaderia ni Aling Rosa", "category_key": "bakery", "country": "US", "city": "Daly City",
        "owner_name": "Rosa Cruz", "owner_email": "rosa.cruz@gmail.com", "classification_run_id": run["run_id"],
        "description": "panaderya, cakes and pandesal",
        "offerings": [{"name": "Pandesal", "kind": "product"}, {"name": "Cakes", "kind": "product"}]})
    assert response.status_code == 202, response.text
    FactoryWorker(session_factory, settings, worker_id="t").drain()

    business = db.scalar(select(Business).where(Business.name == "Panaderia ni Aling Rosa"))
    db.refresh(business)
    row = db.scalar(select(BusinessClassification).where(BusinessClassification.business_id == business.id))
    assert (row.node_key, row.status, row.source) == ("bakery", "confirmed", "seller")
    assert business.profile.industry == "restaurant" and business.profile.confidence == 0.95
    assert business.profile.services[:2] == ["Breads", "Cakes"]  # the bakery's own, not a restaurant's
    website = db.scalar(select(Website).where(Website.business_id == business.id))
    titles = [p["title"] for p in website.blueprint["pages"]]
    assert titles[0] == "Home" and "Products" in titles and "Custom orders and contact" in titles
    assert website.blueprint["business"]["industry_label"] == "Bakery"
    assert {o.name for o in db.scalars(select(BusinessOffering).where(BusinessOffering.business_id == business.id))} \
        == {"Pandesal", "Cakes"}
    feedback = db.scalar(select(ClassificationFeedback).where(ClassificationFeedback.business_id == business.id))
    assert (feedback.suggested_key, feedback.chosen_key, feedback.kind) == ("bakery", "bakery", "seller_confirmed")


def test_an_old_client_sending_an_industry_still_works(client, taxonomy):
    response = client.post(f"{API}/public/site-requests", json={
        "business_name": "Old Form Plumbing", "industry": "plumbing", "country": "US", "city": "Daly City",
        "owner_name": "Ben Dela", "owner_email": "ben.dela@gmail.com"})
    assert response.status_code == 202
    missing = client.post(f"{API}/public/site-requests", json={
        "business_name": "No Type", "country": "US", "city": "Daly City", "owner_name": "Ben Dela",
        "owner_email": "ben2@gmail.com"})
    assert missing.status_code == 422


# --- Owners and staff correct a classification --------------------------------------------------------------
def test_an_owner_corrects_their_category_and_the_correction_is_recorded(client, published_site, taxonomy, db):
    subdomain = published_site["website"]["subdomain"]
    client.post(f"{API}/claims", json={"subdomain": subdomain, "claimant_name": "Jose Santos",
                                       "claimant_email": "santos.plumbing@gmail.com"})
    tokens = client.post(f"{API}/claims/verify", json={"token": _verification_token(),
                                                        "password": "OwnerPass!2026"}).json()["tokens"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    mine = client.get(f"{API}/customer/classification", headers=headers).json()
    assert mine["primary"]["key"] == "plumbing" and mine["primary_status"] == "suggested"
    fixed = client.patch(f"{API}/customer/classification", headers=headers, json={
        "primary": "aircon_service", "secondary": ["plumbing"],
        "offerings": [{"name": "Aircon cleaning", "kind": "service"}],
        "attributes": {"sales_channel": ["home_service"]}})
    assert fixed.status_code == 200, fixed.text
    body = fixed.json()
    assert body["primary"]["key"] == "aircon_service" and body["primary_status"] == "confirmed"
    assert [s["key"] for s in body["secondary"]] == ["plumbing"]
    assert body["attributes"] == {"sales_channel": ["home_service"]}
    feedback = db.scalar(select(ClassificationFeedback).where(ClassificationFeedback.kind == "seller_corrected"))
    assert (feedback.suggested_key, feedback.chosen_key) == ("plumbing", "aircon_service")
    assert client.patch(f"{API}/customer/classification", headers=headers,
                        json={"primary": "no_such_thing"}).status_code == 422
    # an owner can't edit the taxonomy
    assert client.patch(f"{API}/admin/taxonomy/nodes/bakery", headers=headers,
                        json={"name": "Hacked"}).status_code == 403


def test_staff_can_correct_any_business(client, published_site, taxonomy, operator_headers):
    business_id = published_site["business"]["id"]
    got = client.patch(f"{API}/businesses/{business_id}/classification", headers=operator_headers,
                       json={"primary": "general_contractor"})
    assert got.status_code == 200 and got.json()["primary"]["key"] == "general_contractor"
    assert got.json()["classifications"][0]["source"] == "staff"


# --- Taxonomy administration ---------------------------------------------------------------------------------
def test_admins_add_terms_and_search_learns_them_at_once(client, taxonomy, admin_headers, operator_headers, db):
    assert client.post(f"{API}/admin/taxonomy/nodes/bakery/aliases", headers=operator_headers,
                       json={"term": "bibingkahan"}).status_code == 403
    added = client.post(f"{API}/admin/taxonomy/nodes/bakery/aliases", headers=admin_headers,
                        json={"term": "Bibingkahan", "language": "fil"})
    assert added.status_code == 201 and added.json()["revision"] == 2
    assert client.get(f"{API}/taxonomy/search", params={"q": "bibingkahan"}).json()[0]["category"]["key"] == "bakery"
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "taxonomy.updated")) == 1


def test_a_deactivated_category_disappears_but_history_keeps_its_name(client, published_site, taxonomy,
                                                                     admin_headers, operator_headers, db):
    business_id = uuid.UUID(published_site["business"]["id"])
    client.patch(f"{API}/businesses/{business_id}/classification", headers=operator_headers,
                 json={"primary": "plumbing"})
    off = client.patch(f"{API}/admin/taxonomy/nodes/plumbing", headers=admin_headers, json={"is_active": False})
    assert off.status_code == 200 and off.json()["is_active"] is False
    assert all(r["category"]["key"] != "plumbing"
               for r in client.get(f"{API}/taxonomy/search", params={"q": "plumber"}).json())
    row = db.scalar(select(BusinessClassification).where(BusinessClassification.business_id == business_id))
    assert (row.node_key, row.node_name) == ("plumbing", "Plumbing")  # the record still reads as it did
    assert client.get(f"{API}/businesses/{business_id}/classification",
                      headers=operator_headers).status_code == 200


def test_admin_page_plans_are_validated(client, taxonomy, admin_headers):
    bad = client.patch(f"{API}/admin/taxonomy/nodes/bakery", headers=admin_headers,
                       json={"pages": [["home", "Home"], ["shop", "Shop"]]})
    assert bad.status_code == 422
    good = client.patch(f"{API}/admin/taxonomy/nodes/bakery", headers=admin_headers,
                        json={"pages": [["home", "Home"], ["services", "Our breads"], ["contact", "Order"]]})
    assert [p["title"] for p in good.json()["website"]["pages"]] == ["Home", "Our breads", "Order"]


def test_overview_and_feedback_review(client, taxonomy, admin_headers, operator_headers):
    run = analyze(client, "cake shop")
    client.post(f"{API}/public/site-requests", json={
        "business_name": "Cake Corner", "category_key": "cafe", "country": "US", "city": "Daly City",
        "owner_name": "Ana Lim", "owner_email": "ana.lim@gmail.com", "classification_run_id": run["run_id"],
        "description": "cake shop"})
    overview = client.get(f"{API}/admin/taxonomy/overview", headers=operator_headers).json()
    assert overview["categories"] == overview["active_categories"] > 100
    assert overview["feedback"] == {"seller_corrected": 1} and overview["unreviewed_feedback"] == 1
    items = client.get(f"{API}/admin/taxonomy/feedback", headers=operator_headers).json()
    assert items[0]["description"] == "cake shop" and items[0]["suggested_key"] == "bakery"
    reviewed = client.post(f"{API}/admin/taxonomy/feedback/{items[0]['id']}/review", headers=operator_headers)
    assert reviewed.json()["reviewed_at"] is not None


def test_seeding_is_repeatable_and_keeps_staff_edits(client, taxonomy, admin_headers, db, settings):
    client.patch(f"{API}/admin/taxonomy/nodes/bakery", headers=admin_headers, json={"seller_name": "Bakeshop"})
    again = TaxonomyService(db, settings).seed()
    assert again["nodes_created"] == 0 and again["aliases_added"] == 0
    db.expire_all()
    assert db.scalar(select(TaxonomyNode.seller_name).where(TaxonomyNode.key == "bakery")) == "Bakeshop"


# --- Official codes: from files only, all or nothing ---------------------------------------------------------
def test_official_codes_import_from_a_file_and_map_to_categories(db, taxonomy, tmp_path: Path):
    codes = tmp_path / "codes.csv"
    codes.write_text("code,title,level\nI,Section I title,1\n5610,Group title,4\n", encoding="utf-8")
    report = import_codes(db, system="ISIC", revision="5", path=codes, source="test file", actor=SYSTEM)
    assert (report.created, report.errors) == (2, [])
    mappings = tmp_path / "map.csv"
    mappings.write_text("category,system,revision,code,relation\nrestaurant,ISIC,5,5610,broader\n",
                        encoding="utf-8")
    assert import_mappings(db, path=mappings, actor=SYSTEM).created == 1
    assert db.scalar(select(func.count()).select_from(TaxonomyCodeMapping)) == 1

    bad = tmp_path / "bad.csv"
    bad.write_text("code,title\n5610,Fine\nnot a code,Broken\n", encoding="utf-8")
    report = import_codes(db, system="ISIC", revision="6", path=bad, source="test", actor=SYSTEM)
    assert report.errors and report.created == 0
    assert db.scalar(select(func.count()).select_from(TaxonomyClassificationCode).where(
        TaxonomyClassificationCode.revision == "6")) == 0  # one bad row and nothing is written


def test_existing_businesses_are_linked_without_changing_their_industry(client, published_site, db, settings):
    db.execute(BusinessClassification.__table__.delete())
    db.commit()
    stats = TaxonomyService(db, settings).seed()
    assert stats["businesses_linked"] >= 1
    row = db.scalar(select(BusinessClassification).where(
        BusinessClassification.business_id == uuid.UUID(published_site["business"]["id"])))
    assert (row.node_key, row.status, row.source) == ("plumbing", "suggested", "migration")
