"""Content generation (07-content-generation-engine).

`ContentGenerator` is the seam between the pipeline and copywriting strategies:
- `TemplateContentGenerator` composes copy deterministically from the industry
  catalog (zero inference cost, reproducible, always available).
- `agents.content_agent.LLMContentGenerator` (Phase 2) asks a local Qwen model
  for copy, has DeepSeek review it, and accepts each section only if it passes
  the quality gates - falling back to the template copy per section.

Integrity rule: generated copy must not invent facts (years in business, awards,
reviews, prices), nor praise or a mission the owner never gave us ("trusted",
"reliable", "free consultation"). Testimonials/gallery stay empty until real data exists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.domains.business_profile.industry_catalog import COMMON_FAQ, get_industry, local_wording
from app.domains.presence.facts import join_names
from app.domains.website_factory.enums import ContentSource


@dataclass(frozen=True)
class ContentContext:
    name: str
    industry: str
    city: str | None
    province: str | None
    address: str | None
    phone: str | None
    email: str | None
    facebook: str | None
    services: list[str]
    target_audience: str | None
    brand_tone: str | None
    country: str | None = None  # ISO code of the business's country; None is the home country


@dataclass
class ContentResult:
    blocks: dict[str, dict[str, Any]]
    sources: dict[str, ContentSource]  # provenance per section
    notes: list[str] = field(default_factory=list)  # why AI copy was rejected, cache hits, ...


class ContentGenerator(Protocol):
    name: str

    def generate(self, ctx: ContentContext, section_keys: set[str]) -> ContentResult: ...


def _join(items: list[str]) -> str:
    """"Leak Repairs", "LPG Delivery" -> "leak repairs and LPG delivery"."""
    items = [" ".join(w if len(w) > 1 and w.isupper() else w.lower() for w in i.split()) for i in items]
    return join_names(items, "and")


class TemplateContentGenerator:
    name = "template-v1"

    def generate(self, ctx: ContentContext, section_keys: set[str]) -> ContentResult:
        blocks = self.blocks(ctx, section_keys)
        return ContentResult(blocks=blocks, sources=dict.fromkeys(blocks, ContentSource.TEMPLATE))

    def blocks(self, ctx: ContentContext, section_keys: set[str]) -> dict[str, dict[str, Any]]:
        spec = get_industry(ctx.industry, ctx.country)
        service_lookup = dict(spec.services)
        services = ctx.services or [n for n, _ in spec.services]
        where = f" in {ctx.city}" if ctx.city else ""
        ask = "call us or send a message" if ctx.phone else "send us a message"
        builders = {
            "hero": lambda: {
                "headline": f"{spec.headline or ctx.name}{where}",
                "subheadline": f"{ctx.name} offers {_join(services[:3])}.",
                "cta_label": "Send us a message" if spec.category != "restaurant" else "How to find us",
                "cta_target": "contact",
            },
            "about": lambda: {
                "heading": f"About {ctx.name}",
                "company_story": (
                    f"{ctx.name} is {spec.noun}{where}{f', {ctx.province}' if ctx.city and ctx.province else ''}. "
                    f"If there's anything you'd like to know, {ask}."
                ),
                "mission_statement": "",  # the owner's to write; the page leaves it out until then
                "service_summary": f"We offer {_join(services)}.",
            },
            "services": lambda: {
                "heading": "Our services",
                "intro": f"What you can get at {ctx.name}.",
                "items": [
                    {"name": s, "description": service_lookup.get(local_wording(s, ctx.country),
                                                                  f"Ask us about {_join([s])}.")}
                    for s in services
                ],
            },
            "faq": lambda: {"heading": "Questions people ask", "items": self._faq(ctx, spec, services)},
            "cta": lambda: {
                "heading": f"Have a question for {ctx.name}?",
                "text": "Tell us what you need and we'll get back to you.",
                "button_label": "Contact us",
                "button_target": "contact",
            },
            "contact": lambda: {
                "heading": "Contact us",
                "intro": "Send us a message and we'll get back to you.",
                "phone": ctx.phone,
                "email": ctx.email,
                "address": ctx.address,
                "city": ctx.city,
                "province": ctx.province,
                "facebook": ctx.facebook,
                "show_form": True,
            },
            "testimonials": lambda: {"heading": "What our customers say", "items": []},
            "gallery": lambda: {"heading": "Gallery", "images": []},
            "booking": lambda: {"heading": "Book an appointment",
                                "intro": "Pick a service and a time that suits you."},
        }
        return {key: builders[key]() for key in section_keys if key in builders}

    @staticmethod
    def _faq(ctx: ContentContext, spec: Any, services: list[str]) -> list[dict[str, str]]:
        values = {
            "name": ctx.name,
            "city": ctx.city,
            "province_suffix": f", {ctx.province}" if ctx.province else "",
            "service_list": _join(services),
        }
        entries = [(q, a) for q, a in (*spec.faq, *COMMON_FAQ) if ctx.city or "{city}" not in a]
        return [{"question": q.format(**values), "answer": a.format(**values)} for q, a in entries]
