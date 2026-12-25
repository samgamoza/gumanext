"""End-to-end MVP flow: discover → generate → publish → claim → verify → customer portal."""

import re

import pytest

from app.services.providers import providers


def _verification_token() -> str:
    message = providers.email.outbox[-1]  # type: ignore[attr-defined]
    return re.search(r"token=([\w-]+)", message.text).group(1)


def test_templates_seeded(client, admin_headers):
    templates = client.get("/api/v1/templates", headers=admin_headers).json()
    assert len(templates) == 14
    components = client.get("/api/v1/templates/components", headers=admin_headers).json()
    assert {"hero-modern", "services-cards", "faq-standard", "contact-split"} <= {c["slug"] for c in components}


def test_generate_and_publish(client, admin_headers, published_site, sites_dir):
    website = published_site["website"]
    assert website["status"] == "published" and website["version"] == 1
    assert website["subdomain"] == "santos-plumbing-services"
    assert website["quality_score"] == 100

    blueprint = client.get(f"/api/v1/websites/{website['id']}/blueprint", headers=admin_headers).json()["blueprint"]
    # plumbing businesses are spread deterministically across the plumbing-capable templates
    assert blueprint["template"]["slug"] in {"plumbing-modern-v1", "contractor-modern-v1"}
    slugs = [p["slug"] for p in blueprint["pages"]]
    assert slugs[0] == "home" and {"about", "services", "faq", "contact"} <= set(slugs)

    home = (sites_dir / website["subdomain"] / "index.html").read_text(encoding="utf-8")
    assert "Plumbing repairs and installation in Angeles City" in home and "Claim this website" in home
    assert (sites_dir / website["subdomain"] / "sitemap.xml").exists()

    deployments = client.get(f"/api/v1/websites/{website['id']}/deployments", headers=admin_headers).json()
    assert deployments[0]["status"] == "succeeded" and deployments[0]["file_count"] >= 8

    business = client.get(f"/api/v1/businesses/{published_site['business']['id']}", headers=admin_headers).json()
    assert business["status"] == "published"

    again = client.post("/api/v1/websites/generate", json={"business_id": business["id"]}, headers=admin_headers)
    assert again.status_code == 409


def test_claim_email_flow_to_customer_portal(client, published_site, sites_dir):
    subdomain = published_site["website"]["subdomain"]
    info = client.get(f"/api/v1/public/sites/{subdomain}").json()
    assert info["business_name"] == "Santos Plumbing Services" and info["masked_email"].startswith("s*")

    started = client.post("/api/v1/claims", json={
        "subdomain": subdomain, "claimant_name": "Jose Santos", "claimant_email": "santos.plumbing@gmail.com"})
    assert started.status_code == 201, started.text
    assert started.json()["status"] == "pending_verification"

    token = _verification_token()
    missing_password = client.post("/api/v1/claims/verify", json={"token": token})
    assert missing_password.status_code == 422 and missing_password.json()["error"] == "password_required"

    verified = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"})
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "approved"
    headers = {"Authorization": f"Bearer {verified.json()['tokens']['access_token']}"}

    # Token is single use
    assert client.post("/api/v1/claims/verify", json={"token": token}).status_code == 404

    dashboard = client.get("/api/v1/customer/dashboard", headers=headers).json()
    assert dashboard["plan"]["code"] == "free"
    assert dashboard["website"]["version"] == 2  # republished without the claim banner
    home = (sites_dir / subdomain / "index.html").read_text(encoding="utf-8")
    assert "Claim this website" not in home

    # Second claim is refused
    again = client.post("/api/v1/claims", json={
        "subdomain": subdomain, "claimant_name": "Someone", "claimant_email": "x@gmail.com"})
    assert again.status_code == 409

    # Customer edits content -> site republished
    edit = client.put("/api/v1/customer/content", headers=headers, json={
        "section_key": "hero", "updates": {"headline": "Angeles City's Friendly Plumbers"}})
    assert edit.status_code == 200, edit.text
    assert "Angeles City&#39;s Friendly Plumbers" in (sites_dir / subdomain / "index.html").read_text(encoding="utf-8")
    hero = next(b for b in edit.json() if b["section_key"] == "hero")
    assert hero["source"] == "customer"

    bad = client.put("/api/v1/customer/content", headers=headers, json={
        "section_key": "hero", "updates": {"headline": ""}})
    assert bad.status_code == 422

    # Profile update syncs contact info
    profile = client.put("/api/v1/customer/profile", headers=headers, json={"phone": "0918 777 1234"})
    assert profile.status_code == 200 and profile.json()["business"]["phone"] == "639187771234"
    assert "+639187771234" in (sites_dir / subdomain / "contact" / "index.html").read_text(encoding="utf-8")

    # Upgrade plan
    upgraded = client.post("/api/v1/customer/subscription", headers=headers, json={"plan": "professional"})
    assert upgraded.status_code == 200 and upgraded.json()["plan_code"] == "professional"
    assert client.get("/api/v1/customer/subscription", headers=headers).json()["plan_code"] == "professional"

    # Customers cannot reach staff APIs
    assert client.get("/api/v1/businesses", headers=headers).status_code == 403


def test_regeneration_preserves_customer_content(client, admin_headers, published_site):
    website_id = published_site["website"]["id"]
    client.put(f"/api/v1/websites/{website_id}/content", headers=admin_headers, json={
        "section_key": "about", "updates": {"company_story": "Family-run since we opened our doors."},
        "republish": False})
    regenerated = client.post(f"/api/v1/websites/{website_id}/regenerate", json={}, headers=admin_headers)
    assert regenerated.status_code == 200 and regenerated.json()["version"] == 2
    blocks = {b["section_key"]: b for b in client.get(f"/api/v1/websites/{website_id}/content",
                                                      headers=admin_headers).json()}
    assert blocks["about"]["content"]["company_story"] == "Family-run since we opened our doors."

    reset = client.post(f"/api/v1/websites/{website_id}/regenerate", json={"reset_content": True},
                        headers=admin_headers)
    assert reset.status_code == 200
    blocks = {b["section_key"]: b for b in client.get(f"/api/v1/websites/{website_id}/content",
                                                      headers=admin_headers).json()}
    assert blocks["about"]["source"] == "template"


def test_high_risk_claim_goes_to_manual_review(client, admin_headers, published_site):
    subdomain = published_site["website"]["subdomain"]
    client.post("/api/v1/claims", json={
        "subdomain": subdomain, "claimant_name": "Rival", "claimant_email": "rival@mailinator.com"})
    token = _verification_token()
    verified = client.post("/api/v1/claims/verify", json={"token": token, "password": "RivalPass!2026"}).json()
    assert verified["status"] == "manual_review" and verified["tokens"] is None

    pending = client.get("/api/v1/claims?status_filter=manual_review", headers=admin_headers).json()
    assert pending["total"] == 1
    claim_id = pending["items"][0]["id"]
    rejected = client.post(f"/api/v1/claims/{claim_id}/reject", json={"notes": "No proof"}, headers=admin_headers)
    assert rejected.json()["status"] == "rejected"


def test_approving_a_claim_does_not_put_back_a_site_staff_took_down(client, admin_headers, published_site, sites_dir):
    site = published_site["website"]
    client.post("/api/v1/claims", json={"subdomain": site["subdomain"], "claimant_name": "Jose",
                                        "claimant_email": "jose@gmail.com"})
    client.post("/api/v1/claims/verify", json={"token": _verification_token(), "password": "OwnerPass!2026"})
    claim = client.get("/api/v1/claims?status_filter=manual_review", headers=admin_headers).json()["items"][0]
    url = f"/api/v1/websites/{site['id']}"
    assert client.post(f"{url}/unpublish", headers=admin_headers).status_code == 200
    assert client.put(f"{url}/content", headers=admin_headers, json={
        "section_key": "hero", "updates": {"headline": "Pipes fixed today"}}).status_code == 200
    approved = client.post(f"/api/v1/claims/{claim['id']}/approve", json={}, headers=admin_headers)
    assert approved.status_code == 200, approved.text
    assert client.get(url, headers=admin_headers).json()["status"] == "unpublished"
    assert not (sites_dir / site["subdomain"]).exists()


@pytest.mark.parametrize("extra", [{}, {"claimant_phone": "0917 555 0102"}],
                         ids=["own email only", "and typing the business's public number"])
def test_a_stranger_cannot_take_over_a_published_site(client, admin_headers, published_site, extra):
    sub = published_site["website"]["subdomain"]
    client.post("/api/v1/claims", json={"subdomain": sub, "claimant_name": "Stranger",
                                         "claimant_email": "stranger@gmail.com", **extra})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    assert client.get("/api/v1/claims/verify-info", params={"token": token}).json()["needs_review"] is True
    verified = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    assert verified["status"] == "manual_review" and verified["tokens"] is None
    assert client.get(f"/api/v1/public/sites/{sub}").json()["is_claimed"] is False

    # The real owner is not kept waiting by it.
    client.post("/api/v1/claims", json={"subdomain": sub, "claimant_name": "Jose Santos",
                                         "claimant_email": "santos.plumbing@gmail.com"})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    owner = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    assert owner["status"] == "approved" and owner["tokens"]


def test_business_identity_claim_approved_by_staff(client, admin_headers, published_site):
    subdomain = published_site["website"]["subdomain"]
    client.post("/api/v1/claims", json={
        "subdomain": subdomain, "claimant_name": "Jose", "claimant_email": "jose@santos.ph",
        "method": "business_identity", "evidence": {"dti_registration": "1234567"}})
    verified = client.post("/api/v1/claims/verify",
                           json={"token": _verification_token(), "password": "OwnerPass!2026"}).json()
    assert verified["status"] == "manual_review"
    approved = client.post(f"/api/v1/claims/{verified['claim_id']}/approve", json={}, headers=admin_headers)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    login = client.post("/api/v1/auth/login", json={"email": "jose@santos.ph", "password": "OwnerPass!2026"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/customer/dashboard", headers=headers).status_code == 200


def test_sms_otp_attempts_are_limited(client, published_site, settings):
    subdomain = published_site["website"]["subdomain"]
    started = client.post("/api/v1/claims", json={
        "subdomain": subdomain, "claimant_name": "Jose", "claimant_email": "jose2@gmail.com",
        "claimant_phone": "0917 555 0102", "method": "sms"}).json()
    otp = re.search(r"\d{6}", providers.sms.outbox[-1][1]).group(0)  # type: ignore[attr-defined]
    wrong = "000000" if otp != "000000" else "111111"
    for _ in range(settings.claim_max_verification_attempts):
        assert client.post("/api/v1/claims/verify",
                           json={"claim_id": started["claim_id"], "otp": wrong}).status_code == 422
    locked = client.post("/api/v1/claims/verify", json={"claim_id": started["claim_id"], "otp": otp,
                                                        "password": "OwnerPass!2026"})
    assert locked.status_code == 403


def test_claim_rate_limit_and_honeypot(client, published_site, settings):
    subdomain = published_site["website"]["subdomain"]
    bot = client.post("/api/v1/claims", json={"subdomain": subdomain, "claimant_name": "Bot",
                                              "claimant_email": "bot@gmail.com", "website": "spam"})
    assert bot.status_code == 422
    statuses = [
        client.post("/api/v1/claims", json={"subdomain": subdomain, "claimant_name": "Spam",
                                            "claimant_email": f"s{i}@gmail.com"}).status_code
        for i in range(settings.claim_rate_limit_per_hour + 1)
    ]
    assert statuses[-1] == 429


def test_unpublish(client, admin_headers, published_site, sites_dir):
    website = published_site["website"]
    response = client.post(f"/api/v1/websites/{website['id']}/unpublish", headers=admin_headers)
    assert response.json()["status"] == "unpublished"
    assert not (sites_dir / website["subdomain"]).exists()
    assert client.get(f"/api/v1/public/sites/{website['subdomain']}").status_code == 404


# --- Phone-only claims, clearer steps and leaving (claim flow review, 2026-12-20) --------------------
CLAIMS = "/api/v1/claims"


def _code() -> str:
    return re.search(r"\d{6}", providers.sms.outbox[-1][1]).group(0)  # type: ignore[attr-defined]


def test_an_owner_can_claim_with_a_mobile_number_and_no_email(client, published_site):
    subdomain = published_site["website"]["subdomain"]
    started = client.post(CLAIMS, json={"subdomain": subdomain, "claimant_name": "Jose Santos", "method": "sms",
                                        "claimant_phone": "0917 555 0102"})
    assert started.status_code == 201, started.text
    body = started.json()
    assert body["sent_to"] == "0102" and body["needs_password"] is True and "ending 0102" in body["message"]
    assert "GumaNext verification code" in providers.sms.outbox[-1][1]  # type: ignore[attr-defined]

    verified = client.post(f"{CLAIMS}/verify", json={"claim_id": body["claim_id"], "otp": _code(),
                                                     "password": "OwnerPass!2026"})
    assert verified.status_code == 200 and verified.json()["status"] == "approved", verified.text
    me = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {verified.json()['tokens']['access_token']}"}).json()
    assert me["email"] is None and me["phone"] == "639175550102"

    # They sign in with the number, written the way they would type it.
    login = client.post("/api/v1/auth/login", json={"email": "0917-555-0102", "password": "OwnerPass!2026"})
    assert login.status_code == 200, login.text
    assert client.post("/api/v1/auth/login", json={"email": "0917 555 0102", "password": "wrong-password"}
                       ).status_code == 401


def test_an_email_is_still_needed_without_sms_and_a_landline_cannot_get_a_code(client, published_site):
    subdomain = published_site["website"]["subdomain"]
    assert client.post(CLAIMS, json={"subdomain": subdomain, "claimant_name": "Jose Santos"}).status_code == 422
    landline = client.post(CLAIMS, json={"subdomain": subdomain, "claimant_name": "Jose Santos", "method": "sms",
                                         "claimant_phone": "12345"})
    assert landline.status_code == 422 and landline.json()["error"] == "invalid_mobile"
    assert "0917 123 4567" in landline.json()["detail"]


def test_a_wrong_code_says_how_many_tries_are_left(client, published_site):
    started = client.post(CLAIMS, json={"subdomain": published_site["website"]["subdomain"], "method": "sms",
                                        "claimant_name": "Jose Santos", "claimant_phone": "0917 555 0102"}).json()
    wrong = "000000" if _code() != "000000" else "111111"
    answer = client.post(f"{CLAIMS}/verify", json={"claim_id": started["claim_id"], "otp": wrong}).json()
    assert answer["error"] == "wrong_code" and "4 tries left" in answer["detail"]


def test_the_emailed_link_says_what_confirming_will_do(client, published_site):
    client.post(CLAIMS, json={"subdomain": published_site["website"]["subdomain"], "claimant_name": "Jose Santos",
                              "claimant_email": "santos.plumbing@gmail.com"})
    token = _verification_token()
    info = client.get(f"{CLAIMS}/verify-info", params={"token": token}).json()
    assert info["business_name"] == "Santos Plumbing Services" and info["claimant_name"] == "Jose Santos"
    assert info["address"].startswith(published_site["website"]["subdomain"] + ".")
    assert info["needs_password"] is True and info["will_publish"] is False and info["needs_review"] is False

    client.post(f"{CLAIMS}/verify", json={"token": token, "password": "OwnerPass!2026"})
    used = client.get(f"{CLAIMS}/verify-info", params={"token": token})
    assert used.status_code == 404 and used.json()["error"] == "link_used"
    again = client.post(f"{CLAIMS}/verify", json={"token": token, "password": "OwnerPass!2026"})
    assert again.status_code == 404 and again.json()["error"] == "link_used"


def test_anyone_can_ask_for_a_published_site_to_be_taken_down(client, admin_headers, published_site):
    subdomain = published_site["website"]["subdomain"]
    url = f"/api/v1/public/sites/{subdomain}/removal-request"
    asked = client.post(url, json={"name": "Jose Santos", "contact": "0917 555 0102", "reason": "Closed last year"})
    assert asked.status_code == 202 and asked.json() == {"received": True}
    tasks = client.get("/api/v1/pipeline/tasks", headers=admin_headers).json()
    assert any(t["title"] == f"Take down {subdomain}: asked by Jose Santos" for t in tasks)
    assert client.post("/api/v1/public/sites/no-such-site/removal-request",
                       json={"name": "Jose Santos", "contact": "0917 555 0102"}).status_code == 404
