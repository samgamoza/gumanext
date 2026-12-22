"""Reads the seed taxonomy (taxonomy_seed.json) into plain records, resolving what children inherit.

The seed is the starting point and the fallback when the database has no taxonomy yet. Once seeded, staff edit the
taxonomy in the database; running the seed again adds what is new in the file and never undoes an edit.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.domains.taxonomy.index import IndexNode, IndexTerm, TaxonomyIndex
from app.domains.taxonomy.text import normalize

SEED_PATH = Path(__file__).with_name("taxonomy_seed.json")


@dataclass(frozen=True)
class SeedTerm:
    term: str
    kind: str  # term | broad | local
    language: str | None = None
    country: str | None = None

    @property
    def weight(self) -> float:
        return 0.5 if self.kind == "broad" else 1.0


@dataclass(frozen=True)
class SeedNode:
    key: str
    name: str
    seller_name: str
    description: str
    examples: tuple[str, ...]
    parent_key: str | None
    industry: str
    template_category: str | None
    countries: tuple[str, ...]
    terms: tuple[SeedTerm, ...]
    names: tuple[tuple[str, str], ...]
    services: tuple[tuple[str, str], ...]
    pages: tuple[tuple[str, str], ...]
    planned_pages: tuple[str, ...]
    features: tuple[str, ...]
    sort_order: int


@dataclass(frozen=True)
class SeedQuestion:
    key: str
    prompt: str
    kind: str
    applies_to: tuple[str, ...]
    options: tuple[dict[str, Any], ...]
    sort_order: int


@dataclass(frozen=True)
class Seed:
    version: str
    nodes: tuple[SeedNode, ...]
    questions: tuple[SeedQuestion, ...]
    signals: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)


def _terms(raw: dict[str, Any]) -> list[SeedTerm]:
    out = [SeedTerm(normalize(t), "term") for t in raw.get("terms", [])]
    out += [SeedTerm(normalize(t), "broad") for t in raw.get("broad", [])]
    out += [SeedTerm(normalize(t), "term", language="fil") for t in raw.get("fil", [])]
    for country, words in (raw.get("local") or {}).items():
        out += [SeedTerm(normalize(t), "local", country=country) for t in words]
    unique: dict[str, SeedTerm] = {}
    for term in out:
        if term.term and term.term not in unique:
            unique[term.term] = term
    return list(unique.values())


@lru_cache(maxsize=4)
def load_seed(path: Path = SEED_PATH) -> Seed:
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes: list[SeedNode] = []

    def walk(raw: dict[str, Any], parent: SeedNode | None) -> None:
        site = raw.get("site")
        node = SeedNode(
            key=raw["key"], name=raw["name"], seller_name=raw.get("seller", raw["name"]),
            description=raw.get("desc", ""), examples=tuple(raw.get("examples", [])),
            parent_key=parent.key if parent else None,
            industry=raw.get("industry") or (parent.industry if parent else "general"),
            template_category=raw.get("template") or (parent.template_category if parent else None),
            countries=tuple(raw.get("countries") or ()),
            terms=tuple(_terms(raw)),
            names=tuple(sorted((raw.get("names") or {}).items())),
            services=tuple(tuple(s) for s in raw.get("services", [])) or (parent.services if parent else ()),
            pages=tuple(tuple(p) for p in site["pages"]) if site else (parent.pages if parent else ()),
            planned_pages=tuple(site.get("planned", [])) if site else (parent.planned_pages if parent else ()),
            features=tuple(site.get("features", [])) if site else (parent.features if parent else ()),
            sort_order=len(nodes),
        )
        nodes.append(node)
        for child in raw.get("children", []):
            walk(child, node)

    for top in data["nodes"]:
        walk(top, None)
    questions = tuple(
        SeedQuestion(key=q["key"], prompt=q["prompt"], kind=q.get("kind", "choice"),
                     applies_to=tuple(q.get("applies_to", [])), options=tuple(q.get("options", [])), sort_order=i)
        for i, q in enumerate(data.get("questions", []))
    )
    signals = {
        group: {value: tuple(normalize(w) for w in words) for value, words in values.items()}
        for group, values in data.get("signals", {}).items() if not group.startswith("_")
    }
    return Seed(version=data["version"], nodes=tuple(nodes), questions=questions, signals=signals)


def index_node(node: SeedNode) -> IndexNode:
    return IndexNode(
        key=node.key, name=node.name, seller_name=node.seller_name, industry=node.industry,
        parent_key=node.parent_key, description=node.description, examples=node.examples,
        countries=node.countries, names=node.names, sort_order=node.sort_order,
        terms=tuple(IndexTerm(t.term, t.weight, t.language, t.country) for t in node.terms),
    )


@lru_cache(maxsize=1)
def seed_index() -> TaxonomyIndex:
    """The taxonomy as the seed file has it: for code with no database at hand, and before the first seed."""
    return TaxonomyIndex(index_node(n) for n in load_seed().nodes)
