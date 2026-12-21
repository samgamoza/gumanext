"""What website a category gets: which pages, what they are called, and which features fit.

Kept apart from classification on purpose: classification says what a business is, this says what that means for
its website, and staff can change either without touching the other (category_template_mappings).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

# Pages a template can have today (templates/manifests). A plan can rename, reorder or leave out these; it can't
# invent a page the site builder has no sections for, so anything else is listed as planned, not promised.
PAGE_ROLES = ("home", "about", "services", "gallery", "faq", "contact")
REQUIRED_PAGES = ("home", "contact")

# (label, available now, how). Available ones exist today; the rest are recommendations we can't build yet.
FEATURES: dict[str, tuple[str, bool, str]] = {
    "menu": ("Menu", True, "Your dishes and prices, on the menu page"),
    "reservations": ("Reservations", True, "Online booking, on plans that include it"),
    "appointments": ("Appointment booking", True, "Online booking, on plans that include it"),
    "quote_requests": ("Quote requests", True, "Customers ask for a quote through your contact form"),
    "product_catalog": ("Product list", True, "What you sell, on the products page"),
    "bulk_orders": ("Bulk orders", True, "Buyers ask for volume prices through your contact form"),
    "property_listings": ("Property listings", False, "Coming later"),
    "online_shop": ("Online shop", False, "Coming later"),
}


@dataclass(frozen=True)
class SitePlan:
    pages: tuple[tuple[str, str], ...]  # (role, title)
    planned_pages: tuple[str, ...] = ()
    features: tuple[str, ...] = ()
    template_category: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "template_category": self.template_category,
            "pages": [{"role": role, "title": title} for role, title in self.pages],
            "planned_pages": list(self.planned_pages),
            "features": [
                {"key": key, "label": FEATURES[key][0], "available": FEATURES[key][1], "note": FEATURES[key][2]}
                for key in self.features if key in FEATURES
            ],
        }


def validate_plan(pages: list[tuple[str, str]] | tuple[tuple[str, str], ...], features: list[str] | tuple[str, ...]
                  ) -> list[str]:
    errors = []
    roles = [role for role, _ in pages]
    unknown = [r for r in roles if r not in PAGE_ROLES]
    if unknown:
        errors.append(f"unknown page type: {', '.join(unknown)} (use {', '.join(PAGE_ROLES)})")
    if len(set(roles)) != len(roles):
        errors.append("each page type can appear once")
    missing = [r for r in REQUIRED_PAGES if r not in roles]
    if missing:
        errors.append(f"every site needs: {', '.join(missing)}")
    if any(not title.strip() or len(title) > 60 for _, title in pages):
        errors.append("page titles must be 1 to 60 characters")
    bad = [f for f in features if f not in FEATURES]
    if bad:
        errors.append(f"unknown feature: {', '.join(bad)}")
    return errors


def apply_page_plan(template_pages: list[dict[str, Any]], plan: SitePlan | None) -> list[dict[str, Any]]:
    """The template's pages, renamed and ordered by the category's plan. A page the plan leaves out is dropped,
    except home and contact; a page the plan wants but the template lacks is skipped (it has no sections).
    No plan: the template as it is."""
    if plan is None or not plan.pages:
        return template_pages
    by_slug = {p["slug"]: p for p in template_pages}
    out = []
    for role, title in plan.pages:
        page = by_slug.get(role)
        if page is not None:
            page = deepcopy(page)
            page["title"] = title
            out.append(page)
    planned = {role for role, _ in plan.pages}
    for slug in REQUIRED_PAGES:
        if slug in by_slug and slug not in planned:
            out.insert(0 if slug == "home" else len(out), deepcopy(by_slug[slug]))
    out.sort(key=lambda p: p["slug"] != "home")  # home is the site's front page, first in its menu
    return out
