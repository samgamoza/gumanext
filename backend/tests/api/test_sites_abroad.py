"""Websites made for businesses in the Philippines, the US and the UK, from the record to the published page."""

import uuid

import pytest

from app.core.config import get_settings
from app.models import Business, Customer, Website
from app.schemas.customer import CustomerProfileUpdate
from app.services.customer_service import CustomerService
from app.services.support import SYSTEM
from app.services.taxonomy_service import TaxonomyService

CASES = [
    ("PH", "Reyes Auto Repair", "Angeles City", "0917 555 0102", "639175550102", "0917 555 0102",
     ("Tire Services", "Tire changes, vulcanizing and alignment.", "Aircon Service")),
    ("US", "Otterbrook Auto Repair", "Springfield", "(217) 555-0142", "12175550142", "(217) 555-0142",
     ("Tire Services", "Tire changes, puncture repairs and wheel alignment.", "Air Conditioning Service")),
    ("GB", "Larkmere Auto Repair", "Bristol", "0117 496 0123", "441174960123", "0117 496 0123",
     ("Tyre Services", "Tyre changes, puncture repairs and wheel alignment.", "Air Conditioning Service")),
]


@pytest.mark.parametrize(("country", "name", "city", "typed", "stored", "shown", "said"), CASES,
                         ids=[c[0] for c in CASES])
def test_a_repair_shop_reads_right_in_its_country(client, admin_headers, db, sites_dir, country, name, city, typed,
                                                  stored, shown, said):
    business = client.post("/api/v1/businesses", headers=admin_headers, json={
        "name": name, "city": city, "phone": typed, "country": country, "industry": "auto repair"}).json()
    assert business["phone"] == stored
    made = client.post("/api/v1/websites/generate", headers=admin_headers,
                       json={"business_id": business["id"], "publish": True})
    assert made.status_code == 201, made.text

    site = sites_dir / made.json()["subdomain"]
    pages = "".join(p.read_text(encoding="utf-8") for p in site.rglob("*.html"))
    assert f">{shown}<" in pages.replace("Call ", "") and f"tel:+{stored}" in pages
    assert f'"telephone": "+{stored}"' in pages  # search engines get the full number
    assert f">+{stored}<" not in pages
    for text in said:
        assert text in pages
    if country != "PH":
        assert not any(word in pages.lower() for word in ("vulcaniz", "aircon", "philippine"))


def test_the_ai_writer_is_told_the_business_country(client, admin_headers, monkeypatch):
    from app.domains.website_factory.content import TemplateContentGenerator

    seen = []
    write = TemplateContentGenerator.generate
    monkeypatch.setattr(TemplateContentGenerator, "generate",
                        lambda self, ctx, keys: seen.append(ctx.country) or write(self, ctx, keys))
    for country in ("PH", "US", "GB"):
        business = client.post("/api/v1/businesses", headers=admin_headers, json={
            "name": f"Corner Bakery {country}", "city": "Springfield", "country": country}).json()
        assert client.post("/api/v1/websites/generate", headers=admin_headers,
                           json={"business_id": business["id"]}).status_code == 201
    assert seen == ["PH", "US", "GB"]


def test_a_site_made_before_countries_were_recorded_still_renders(client, admin_headers, db, sites_dir, published_site):
    website = db.get(Website, uuid.UUID(published_site["website"]["id"]))
    blueprint = dict(website.blueprint)
    blueprint["business"] = {k: v for k, v in blueprint["business"].items() if k != "country"}
    website.blueprint = blueprint
    db.commit()
    done = client.post(f"/api/v1/websites/{website.id}/publish", headers=admin_headers)
    assert done.status_code in (200, 201, 202), done.text
    page = (sites_dir / website.subdomain / "contact" / "index.html").read_text(encoding="utf-8")
    assert "0917 555 0102" in page and "tel:+639175550102" in page


def test_an_owner_in_the_us_changes_their_number(client, admin_headers, db):
    row = client.post("/api/v1/businesses", headers=admin_headers, json={
        "name": "Otterbrook Auto Repair", "city": "Springfield", "country": "US"}).json()
    business = db.get(Business, uuid.UUID(row["id"]))
    CustomerService(db, get_settings()).update_profile(
        Customer(business=business), CustomerProfileUpdate(phone="(217) 555-0142"), SYSTEM)
    assert business.phone == "12175550142"


@pytest.mark.parametrize(("country", "city", "service", "remodel"), [
    ("PH", "Malolos", "Takeout", "Renovation & Remodeling"),
    ("US", "Springfield", "Takeout", "Renovation & Remodeling"),
    ("GB", "Bristol", "Takeaway", "Renovation & Remodelling")])
def test_a_site_is_spelled_the_way_its_country_does(client, admin_headers, sites_dir, country, city, service, remodel):
    def site(name, industry):
        business = client.post("/api/v1/businesses", headers=admin_headers, json={
            "name": name, "city": city, "country": country, "industry": industry}).json()
        website = client.post("/api/v1/websites/generate", headers=admin_headers,
                              json={"business_id": business["id"], "publish": True}).json()
        return "".join(p.read_text(encoding="utf-8") for p in (sites_dir / website["subdomain"]).rglob("*.html"))

    cafe, builder = site("Otterbrook Kitchen", "restaurant"), site("Larkmere Builders", "construction")
    assert service in cafe and remodel.replace("&", "&amp;") in builder
    if country == "GB":
        assert "Takeout" not in cafe and "takeout" not in cafe and "Remodeling" not in builder


@pytest.mark.parametrize(("country", "pages"), [
    ("US", ("Programs", "Enrollment FAQ", "Enroll or inquire")),
    ("GB", ("Programmes", "Enrolment FAQ", "Enrol or enquire"))])
def test_the_page_names_of_a_category_follow_too(client, admin_headers, db, country, pages):
    row = client.post("/api/v1/businesses", headers=admin_headers, json={
        "name": "Larkmere School", "city": "Bristol", "country": country, "industry": "school"}).json()
    business = db.get(Business, uuid.UUID(row["id"]))
    TaxonomyService(db, get_settings()).set_classification(business, primary_key="school", source="staff", actor=SYSTEM)
    website = client.post("/api/v1/websites/generate", headers=admin_headers, json={"business_id": row["id"]}).json()
    titles = [p["title"] for p in db.get(Website, uuid.UUID(website["id"])).blueprint["pages"]]
    assert set(pages) <= set(titles)
