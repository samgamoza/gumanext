from pathlib import Path

import pytest

from app.core.config import REPO_ROOT
from app.core.exceptions import ValidationFailedError
from app.domains.business_profile.profiler import ProfileInput, build_profile
from app.domains.customers.content_policy import validate_section_update
from app.domains.publishing.renderer import RenderContext, SiteRenderer, theme_css_variables
from app.domains.publishing.storage import LocalSiteStorage
from app.domains.publishing.subdomain import is_valid_subdomain, subdomain_candidates
from app.domains.seo.generator import SeoInput, generate_seo
from app.domains.template_management.manifest import load_manifests
from app.domains.template_management.resolver import TemplateCandidate, select_template
from app.domains.website_factory.blueprint import BlueprintBusiness, BlueprintTemplate, build_blueprint, content_keys
from app.domains.website_factory.content import ContentContext, TemplateContentGenerator
from app.domains.website_factory.quality import validate_site

TEMPLATES = REPO_ROOT / "templates"


@pytest.mark.parametrize(
    ("name", "hint", "industry", "category"),
    [
        ("ABC Construction", None, "construction", "construction"),
        ("Bella Vista Dental Clinic", None, "dental", "medical"),
        ("Lola Nena's Kitchen", None, "restaurant", "restaurant"),
        ("Juan Dela Cruz", "plumbing", "plumbing", "construction"),
        ("Zeta Holdings", None, "general", "general"),
    ],
)
def test_profiler_classifies(name, hint, industry, category):
    profile = build_profile(ProfileInput(name=name, city="San Fernando", province="Pampanga", industry_hint=hint))
    assert (profile.industry, profile.category) == (industry, category)
    assert profile.services and profile.local_keywords


def test_template_resolution_priority():
    candidates = [
        TemplateCandidate("construction-v1", "construction", 1, True, ("construction",)),
        TemplateCandidate("plumbing-modern-v1", "construction", 1, False, ("plumbing",)),
        TemplateCandidate("general-v1", "general", 1, True, ("general",)),
    ]
    assert select_template(candidates, "plumbing", "construction").slug == "plumbing-modern-v1"
    assert select_template(candidates, "electrical", "construction").slug == "construction-v1"
    assert select_template(candidates, "dental", "medical").slug == "general-v1"
    assert select_template(candidates, "x", "y", requested_slug="nope") is None


def _site_for(manifest, industry: str):
    blueprint = build_blueprint(
        subdomain="demo",
        business=BlueprintBusiness("Demo Biz", industry, "Demo", "Angeles City", "Pampanga", None,
                                   "639171234567", "demo@gmail.com", None),
        template=BlueprintTemplate(manifest.slug, manifest.version, manifest.category, manifest.pages,
                                   manifest.theme),
        services=["Leak Repairs", "Drain Cleaning"], brand_tone="dependable", claimed=False,
    )
    ctx = ContentContext("Demo Biz", industry, "Angeles City", "Pampanga", None, "639171234567",
                         "demo@gmail.com", None, ["Leak Repairs", "Drain Cleaning"], None, None)
    content = TemplateContentGenerator().generate(ctx, content_keys(blueprint)).blocks
    seo = generate_seo(SeoInput("Demo Biz", industry, "Angeles City", "Pampanga", None, "639171234567",
                                "demo@gmail.com", None, ["Leak Repairs"], ["plumbing"], ["plumbing near me"],
                                "http://sites.test/demo/"))
    return blueprint, content, seo


def _contrast(a: str, b: str) -> float:
    def luminance(hex_color: str) -> float:
        channels = [int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize(("stored", "shown"), [
    ("639171234567", "0917 123 4567"),   # a Philippine mobile, written the way customers dial it
    ("6328123456", "+6328123456"),       # anything else stays international
    ("", ""), (None, None),
])
def test_phone_numbers_are_shown_in_local_form(stored, shown):
    from app.domains.publishing.renderer import display_phone
    assert display_phone(stored) == shown


@pytest.mark.parametrize("manifest", load_manifests(TEMPLATES), ids=lambda m: m.slug)
def test_every_palette_is_readable(manifest):
    """The pairs site.css draws text with: button labels, links and eyebrows on both section grounds, body text."""
    p = manifest.theme["palette"]
    pairs = [("primary_contrast", "primary"), ("primary", "background"), ("primary", "surface"),
             ("text", "background"), ("text", "surface"), ("muted", "background"), ("muted", "surface")]
    weak = {f"{a} on {b}": round(_contrast(p[a], p[b]), 2) for a, b in pairs if _contrast(p[a], p[b]) < 4.5}
    assert not weak, f"below WCAG AA 4.5:1: {weak}"


@pytest.mark.parametrize("manifest", load_manifests(TEMPLATES), ids=lambda m: m.slug)
def test_every_template_renders_and_passes_quality(manifest):
    renderer = SiteRenderer(TEMPLATES)
    blueprint, content, seo = _site_for(manifest, (manifest.industries or ["general"])[0])
    report = validate_site(blueprint, content, seo, renderer.available_components())
    assert report.publishable, report.issues
    files = renderer.render(RenderContext("id", blueprint, content, seo, "http://sites.test/demo/",
                                          "http://api.test", "http://portal.test/claim/demo", 1))
    assert {"index.html", "about/index.html", "contact/index.html", "sitemap.xml", "robots.txt"} <= files.keys()
    home = files["index.html"].decode()
    assert "Claim this website" in home and "application/ld+json" in home
    assert 'href="../assets/site.css"' in files["about/index.html"].decode()


def test_faq_meets_minimum_entries():
    ctx = ContentContext("Demo", "plumbing", "Angeles", None, None, None, None, None, ["Leak Repairs"], None, None)
    faq = TemplateContentGenerator().generate(ctx, {"faq"}).blocks["faq"]["items"]
    assert len(faq) >= 9 and all(item["question"] and item["answer"] for item in faq)


def test_content_never_fabricates_testimonials():
    ctx = ContentContext("Demo", "dental", None, None, None, None, None, None, [], None, None)
    assert TemplateContentGenerator().generate(ctx, {"testimonials"}).blocks["testimonials"]["items"] == []


def test_html_is_escaped():
    manifest = load_manifests(TEMPLATES)[0]
    blueprint, content, seo = _site_for(manifest, "construction")
    content["hero"]["headline"] = "<script>alert(1)</script>"
    files = SiteRenderer(TEMPLATES).render(RenderContext("id", blueprint, content, seo, "http://s/", "http://a",
                                                         "http://c", 1))
    assert "<script>alert(1)</script>" not in files["index.html"].decode()


def test_theme_css_rejects_injection():
    css = theme_css_variables({"palette": {"primary": "red;}</style><script>", "accent": "#112233"},
                               "fonts": {"body": "x{}"}})
    assert "script" not in css and "--color-accent: #112233;" in css and "--font-body" not in css


def test_seo_lengths_within_limits():
    seo = generate_seo(SeoInput("A Very Long Business Name Construction And Supply Company", "construction",
                                "San Fernando", "Pampanga", None, "639171234567", None, None,
                                ["General Construction", "Roofing"], ["construction"], [], "http://s/"))
    assert len(seo["page_title"]) <= 60 and 50 <= len(seo["meta_description"]) <= 160
    assert seo["schema_markup"]["@type"] == "HomeAndConstructionBusiness"


def test_subdomains():
    assert not is_valid_subdomain("admin") and is_valid_subdomain("abc-plumbing")
    candidates = subdomain_candidates("admin", "Angeles")
    assert next(candidates) == "admin-site"


def test_local_storage_swaps_and_prunes(tmp_path: Path):
    storage = LocalSiteStorage(tmp_path)
    for version in range(1, 6):
        storage.publish("demo", version, {"index.html": f"v{version}".encode()})
    assert (tmp_path / "demo" / "index.html").read_text() == "v5"
    assert sorted(p.name for p in (tmp_path / "_releases" / "demo").iterdir()) == ["v3", "v4", "v5"]
    with pytest.raises(ValueError):
        storage.publish("demo", 6, {"../escape.html": b"x"})
    storage.unpublish("demo")
    assert not (tmp_path / "demo").exists()


def test_a_live_folder_that_cannot_move_is_updated_file_by_file(tmp_path: Path, monkeypatch):
    """Windows refuses to move a folder while something has a file in it open."""
    storage = LocalSiteStorage(tmp_path)
    storage.publish("demo", 1, {"index.html": b"v1", "old/index.html": b"gone in v2"})

    def refuse(*_):
        raise PermissionError("in use")

    monkeypatch.setattr("app.domains.publishing.storage._rename", refuse)
    storage.publish("demo", 2, {"index.html": b"v2", "assets/site.css": b"css"})
    live = tmp_path / "demo"
    names = sorted(p.relative_to(live).as_posix() for p in live.rglob("*") if p.is_file())
    assert names == ["assets/site.css", "index.html"]
    assert (live / "index.html").read_bytes() == b"v2"
    assert [p.name for p in tmp_path.iterdir() if ".staging-" in p.name] == []


def test_content_policy():
    assert validate_section_update("hero", {"headline": "  Hi  "}) == {"headline": "Hi"}
    with pytest.raises(ValidationFailedError):
        validate_section_update("hero", {"html": "<b>"})
    with pytest.raises(ValidationFailedError):
        validate_section_update("faq", {"items": [{"question": "q"}]})
