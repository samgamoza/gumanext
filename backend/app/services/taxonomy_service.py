"""Business taxonomy: seeding, the database-backed index, classification, and what each business is classified as.

See docs/TAXONOMY.md. The engine (app/domains/taxonomy) is pure; this service gives it the database's taxonomy and
records what it did.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agents.llm_client import build_llm_client
from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.domains.audit.actions import AuditAction
from app.domains.business_profile.enums import ProfileSource
from app.domains.business_profile.industry_catalog import CATALOG, local_wording
from app.domains.taxonomy.classifier import (
    AIRanker,
    ClassificationEngine,
    ClassificationInput,
    ClassificationResult,
    Thresholds,
)
from app.domains.taxonomy.index import IndexNode, IndexTerm, TaxonomyIndex
from app.domains.taxonomy.seed import SeedQuestion, load_seed, seed_index
from app.domains.taxonomy.site_plan import SitePlan, validate_plan
from app.domains.taxonomy.text import normalize, redact
from app.models import (
    Business,
    BusinessAttribute,
    BusinessClassification,
    BusinessOffering,
    BusinessProfile,
    CategoryQuestion,
    CategoryTemplateMapping,
    ClassificationFeedback,
    ClassificationRun,
    TaxonomyAlias,
    TaxonomyLocalization,
    TaxonomyNode,
)
from app.services.support import Actor, audit

logger = logging.getLogger("gumanext.taxonomy")

PRIMARY, SECONDARY = "primary", "secondary"
SUGGESTED, CONFIRMED = "suggested", "confirmed"
ATTRIBUTE_KEYS = ("sales_channel", "business_model", "customer_segment", "service_area")
# A seller or staff member said what the business is: as sure as a listing that names its own category.
CONFIRMED_CONFIDENCE = 0.95

_cache: dict[str, tuple[tuple[Any, ...], TaxonomyIndex, dict[str, SitePlan], list[SeedQuestion]]] = {}


class TaxonomyService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Seeding -------------------------------------------------------------------------------------------
    def seed(self) -> dict[str, int]:
        """Add what the seed file has and the database lacks. A category staff have edited keeps their edit;
        an untouched one takes the file's wording. Nothing is removed: a term or category dropped from the file
        stays until staff deactivate it."""
        seed = load_seed()
        stats = {"nodes_created": 0, "nodes_updated": 0, "aliases_added": 0, "questions_created": 0}
        existing = {n.key: n for n in self.db.scalars(
            select(TaxonomyNode).options(selectinload(TaxonomyNode.aliases),
                                         selectinload(TaxonomyNode.localizations),
                                         selectinload(TaxonomyNode.template_mapping)))}
        for spec in seed.nodes:
            node = existing.get(spec.key)
            fields = dict(name=spec.name, seller_name=spec.seller_name, description=spec.description,
                          examples=list(spec.examples), industry_key=spec.industry,
                          template_category=spec.template_category, services=[list(s) for s in spec.services],
                          countries=list(spec.countries), sort_order=spec.sort_order)
            if node is None:
                node = TaxonomyNode(key=spec.key, source="seed", **fields)
                self.db.add(node)
                existing[spec.key] = node
                stats["nodes_created"] += 1
            elif node.source == "seed":
                changed = any(getattr(node, k) != v for k, v in fields.items())
                for k, v in fields.items():
                    setattr(node, k, v)
                stats["nodes_updated"] += int(changed)
            node.parent = existing[spec.parent_key] if spec.parent_key else None
            have = {a.term for a in node.aliases}
            for term in spec.terms:
                if term.term not in have:
                    node.aliases.append(TaxonomyAlias(term=term.term, kind=term.kind, language=term.language,
                                                      country=term.country, source="seed"))
                    have.add(term.term)
                    stats["aliases_added"] += 1
            have_names = {(loc.language, loc.country) for loc in node.localizations}
            for language, name in spec.names:
                if (language, "") not in have_names:
                    node.localizations.append(TaxonomyLocalization(language=language, country="", name=name))
            if spec.pages and node.template_mapping is None:
                node.template_mapping = CategoryTemplateMapping(
                    pages=[list(p) for p in spec.pages], planned_pages=list(spec.planned_pages),
                    features=list(spec.features), template_category=spec.template_category)
        have_q = set(self.db.scalars(select(CategoryQuestion.key)))
        for q in seed.questions:
            if q.key not in have_q:
                self.db.add(CategoryQuestion(key=q.key, prompt=q.prompt, kind=q.kind, applies_to=list(q.applies_to),
                                             options=[dict(o) for o in q.options], sort_order=q.sort_order))
                stats["questions_created"] += 1
        self.db.flush()
        stats["businesses_linked"] = self.link_existing_businesses()
        self.db.commit()
        return stats

    def link_existing_businesses(self, limit: int = 5000) -> int:
        """Give every profiled business without a category a suggested one, from its name and listing, within
        the industry it already has. Its industry, copy and site don't change: this only makes it visible to
        the taxonomy. Runs as part of seeding; safe to repeat."""
        index = self.index()
        linked = self.db.scalars(select(BusinessClassification.business_id).where(
            BusinessClassification.role == PRIMARY))
        done = set(linked)
        rows = self.db.execute(select(Business, BusinessProfile).join(BusinessProfile,
                                                                      BusinessProfile.business_id == Business.id)
                               .limit(limit)).all()
        count = 0
        for business, profile in rows:
            if business.id in done:
                continue
            key, industry, _ = index.classify_name(business.name, business.industry, business.description)
            if industry != profile.industry or key is None:
                key = index.default_for_industry(profile.industry)
            node = self._node(key) if key else None
            if node is None:
                continue
            self._put(business.id, node, PRIMARY, SUGGESTED, profile.confidence, "migration", None)
            count += 1
        return count

    # --- The index -----------------------------------------------------------------------------------------
    def _snapshot(self) -> tuple[Any, ...]:
        nodes = self.db.execute(select(func.count(TaxonomyNode.id), func.coalesce(func.sum(TaxonomyNode.revision), 0),
                                       func.max(TaxonomyNode.updated_at))).one()
        aliases = self.db.scalar(select(func.count(TaxonomyAlias.id)))
        questions = self.db.execute(select(func.count(CategoryQuestion.id),
                                           func.max(CategoryQuestion.updated_at))).one()
        return (str(self.db.get_bind().url), *nodes, aliases, *questions)

    def _load(self) -> tuple[TaxonomyIndex, dict[str, SitePlan], list[SeedQuestion]]:
        snapshot = self._snapshot()
        cached = _cache.get(snapshot[0])
        if cached and cached[0] == snapshot:
            return cached[1], cached[2], cached[3]
        if snapshot[1] == 0:  # not seeded yet: the seed file is the taxonomy
            seed = load_seed()
            plans = {n.key: SitePlan(n.pages, n.planned_pages, n.features, n.template_category)
                     for n in seed.nodes if n.pages}
            built = (seed_index(), plans, list(seed.questions))
        else:
            nodes = self.db.scalars(select(TaxonomyNode).options(
                selectinload(TaxonomyNode.aliases), selectinload(TaxonomyNode.localizations),
                selectinload(TaxonomyNode.template_mapping))).all()
            keys = {n.id: n.key for n in nodes}
            index = TaxonomyIndex(IndexNode(
                key=n.key, name=n.name, seller_name=n.seller_name, industry=n.industry_key,
                parent_key=keys.get(n.parent_id), description=n.description, examples=tuple(n.examples or ()),
                countries=tuple(n.countries or ()), active=n.is_active, sort_order=n.sort_order,
                names=tuple((loc.language, loc.name) for loc in n.localizations),
                terms=tuple(IndexTerm(a.term, 0.5 if a.kind == "broad" else 1.0, a.language, a.country)
                            for a in n.aliases),
            ) for n in nodes)
            plans = {n.key: SitePlan(tuple(tuple(p) for p in m.pages), tuple(m.planned_pages or ()),
                                     tuple(m.features or ()), m.template_category or n.template_category)
                     for n in nodes if (m := n.template_mapping) is not None}
            questions = [SeedQuestion(q.key, q.prompt, q.kind, tuple(q.applies_to or ()), tuple(q.options or ()),
                                      q.sort_order)
                         for q in self.db.scalars(select(CategoryQuestion).where(CategoryQuestion.is_active)
                                                  .order_by(CategoryQuestion.sort_order))]
            built = (index, plans, questions)
        _cache[snapshot[0]] = (snapshot, *built)
        return built

    def index(self) -> TaxonomyIndex:
        return self._load()[0]

    def plan_for(self, key: str | None) -> SitePlan | None:
        """The category's website plan, or the nearest parent's."""
        if not key:
            return None
        index, plans, _ = self._load()
        for k in [key, *index.ancestors(key)]:
            if k in plans:
                plan = plans[k]
                node = index.node(key)
                if plan.template_category is None and node:
                    plan = SitePlan(plan.pages, plan.planned_pages, plan.features, CATALOG[node.industry].category
                                    if node.industry in CATALOG else None)
                return plan
        return None

    def engine(self, *, use_ai: bool = True) -> ClassificationEngine:
        index, _, questions = self._load()
        ai = None
        if use_ai and self.settings.ai_enabled:
            ai = AIRanker(build_llm_client(self.settings, "interactive"), self.settings.llm_primary_model)
        thresholds = Thresholds(self.settings.classification_high_confidence,
                                self.settings.classification_medium_confidence)
        return ClassificationEngine(index, questions, load_seed().signals, self.plan_for, thresholds, ai)

    # --- Classify ------------------------------------------------------------------------------------------
    def analyze(self, data: ClassificationInput, *, method: str = "describe",
                business_id: uuid.UUID | None = None) -> tuple[ClassificationRun, ClassificationResult]:
        result = self.engine().classify(data)
        run = ClassificationRun(
            business_id=business_id, method=method,
            input={"description": redact(data.description)[:2000],
                   "business_name": data.business_name, "products": list(data.products),
                   "services": list(data.services), "country": data.country, "answers": data.answers},
            candidates=result.candidates,
            result={"primary": result.primary, "secondary": result.secondary, "alternatives": result.alternatives,
                    "attributes": result.attributes, "offerings": [asdict(o) for o in result.offerings],
                    "question": result.question.key if result.question else None},
            primary_key=result.primary, tier=result.tier, confidence=result.confidence, engine=result.engine)
        self.db.add(run)
        self.db.commit()
        return run, result

    def run(self, run_id: uuid.UUID) -> ClassificationRun:
        run = self.db.get(ClassificationRun, run_id)
        if run is None:
            raise NotFoundError("That classification has expired. Describe your business again.")
        return run

    # --- A business's classification -------------------------------------------------------------------
    def _node(self, key: str, *, active_only: bool = False) -> TaxonomyNode | None:
        node = self.db.scalar(select(TaxonomyNode).where(TaxonomyNode.key == key))
        return None if node is None or (active_only and not node.is_active) else node

    def require_node(self, key: str) -> TaxonomyNode:
        if not self.db.scalar(select(TaxonomyNode.id).limit(1)):
            self.seed()  # a fresh database: the seed is the taxonomy until staff change it
        node = self._node(key, active_only=True)
        if node is None:
            raise ValidationFailedError(f"Unknown business category: {key}")
        return node

    def _put(self, business_id: uuid.UUID, node: TaxonomyNode, role: str, status: str, confidence: float,
             source: str, run_id: uuid.UUID | None) -> BusinessClassification:
        row = self.db.scalar(select(BusinessClassification).where(BusinessClassification.business_id == business_id,
                                                                  BusinessClassification.node_id == node.id))
        if row is None:
            row = BusinessClassification(business_id=business_id, node_id=node.id)
            self.db.add(row)
        row.node_key, row.node_name, row.node_revision = node.key, node.name, node.revision
        row.role, row.status, row.confidence, row.source, row.run_id = role, status, confidence, source, run_id
        return row

    def classifications(self, business_id: uuid.UUID) -> list[BusinessClassification]:
        return list(self.db.scalars(select(BusinessClassification)
                                    .where(BusinessClassification.business_id == business_id)
                                    .order_by(BusinessClassification.role, BusinessClassification.created_at)))

    def primary(self, business_id: uuid.UUID) -> BusinessClassification | None:
        return self.db.scalar(select(BusinessClassification).where(
            BusinessClassification.business_id == business_id, BusinessClassification.role == PRIMARY).limit(1))

    def confirmed_plan(self, business_id: uuid.UUID) -> SitePlan | None:
        """The page plan a site follows: only once a seller or staff confirmed the category. A guess from a
        listing name leaves the template's pages as they are."""
        row = self.primary(business_id)
        return self.plan_for(row.node_key) if row and row.status == CONFIRMED else None

    def suggest_from_profile(self, business: Business, profile: BusinessProfile) -> None:
        """After the name-only profile: record the category it implies, unless someone already confirmed one."""
        row = self.primary(business.id)
        if row is not None and row.status == CONFIRMED:
            return
        key, industry, _ = self.index().classify_name(business.name, business.industry, business.description)
        if industry != profile.industry or key is None:
            key = self.index().default_for_industry(profile.industry)
        node = self._node(key) if key else None
        if node is not None:
            if row is not None and row.node_id != node.id:
                self.db.delete(row)
                self.db.flush()
            self._put(business.id, node, PRIMARY, SUGGESTED, profile.confidence, "rules", None)

    def set_classification(self, business: Business, *, primary_key: str, secondary_keys: list[str] | None = None,
                           offerings: list[tuple[str, str]] | None = None,
                           attributes: dict[str, list[str]] | None = None, source: str, actor: Actor,
                           run_id: uuid.UUID | None = None, commit: bool = True) -> list[BusinessClassification]:
        """What the business is, as a seller or staff member confirmed it. Updates the profile the site is built
        from (industry, and the category's services unless the owner wrote their own) and records how this
        compares with what the engine suggested."""
        primary = self.require_node(primary_key)
        secondary = [self.require_node(k) for k in dict.fromkeys(secondary_keys or []) if k != primary_key][:3]
        previous = self.primary(business.id)
        previous_suggestion = previous.node_key if previous is not None and previous.status == SUGGESTED else None
        for row in self.classifications(business.id):
            if row.node_id not in {primary.id, *(n.id for n in secondary)}:
                self.db.delete(row)
        self.db.flush()
        self._put(business.id, primary, PRIMARY, CONFIRMED, CONFIRMED_CONFIDENCE, source, run_id)
        for node in secondary:
            self._put(business.id, node, SECONDARY, CONFIRMED, CONFIRMED_CONFIDENCE, source, run_id)
        if offerings is not None:
            self._set_offerings(business.id, offerings, source)
        if attributes is not None:
            self._set_attributes(business.id, attributes, source)
        self._apply_to_profile(business, primary)
        suggested = None
        if run_id is not None:
            run = self.db.get(ClassificationRun, run_id)
            suggested = run.primary_key if run else None
        else:
            suggested = previous_suggestion
        if suggested is not None or run_id is not None:
            kind = ("seller_confirmed" if suggested == primary.key else
                    "staff_corrected" if source == "staff" else "seller_corrected")
            self.db.add(ClassificationFeedback(run_id=run_id, business_id=business.id, suggested_key=suggested,
                                               chosen_key=primary.key, kind=kind, created_by=actor.user_id))
        if run_id is not None:
            run = self.db.get(ClassificationRun, run_id)
            if run is not None and run.business_id is None:
                run.business_id = business.id
        audit(self.db, actor, AuditAction.BUSINESS_CLASSIFIED, "business", business.id,
              {"primary": primary.key, "secondary": [n.key for n in secondary], "source": source})
        if commit:
            self.db.commit()
        return self.classifications(business.id)

    def _apply_to_profile(self, business: Business, node: TaxonomyNode) -> None:
        profile = self.db.scalar(select(BusinessProfile).where(BusinessProfile.business_id == business.id))
        business.industry = node.industry_key
        if profile is None:
            return
        spec = CATALOG.get(node.industry_key)
        profile.industry = node.industry_key
        profile.category = (node.template_category or (spec.category if spec else profile.category))
        profile.confidence = CONFIRMED_CONFIDENCE
        if profile.source != ProfileSource.MANUAL and node.services:
            profile.services = [local_wording(name, business.country) for name, _ in node.services]

    def _set_offerings(self, business_id: uuid.UUID, offerings: list[tuple[str, str]], source: str) -> None:
        existing = {(o.kind, normalize(o.name)): o for o in self.db.scalars(
            select(BusinessOffering).where(BusinessOffering.business_id == business_id))}
        wanted: dict[tuple[str, str], str] = {}
        for name, kind in offerings[:30]:
            clean = " ".join(name.split())[:120]
            if clean and kind in ("product", "service"):
                wanted.setdefault((kind, normalize(clean)), clean)
        for key, row in existing.items():
            if key not in wanted:
                self.db.delete(row)
        for key, name in wanted.items():
            if key not in existing:
                self.db.add(BusinessOffering(business_id=business_id, kind=key[0], name=name, source=source))

    def _set_attributes(self, business_id: uuid.UUID, attributes: dict[str, list[str]], source: str) -> None:
        for row in self.db.scalars(select(BusinessAttribute).where(BusinessAttribute.business_id == business_id,
                                                                   BusinessAttribute.key.in_(list(attributes)))):
            self.db.delete(row)
        self.db.flush()
        for key, values in attributes.items():
            if key not in ATTRIBUTE_KEYS:
                continue
            for value in dict.fromkeys(v.strip()[:120] for v in values if v and v.strip()):
                self.db.add(BusinessAttribute(business_id=business_id, key=key, value=value, source=source))

    def offerings(self, business_id: uuid.UUID) -> list[BusinessOffering]:
        return list(self.db.scalars(select(BusinessOffering).where(BusinessOffering.business_id == business_id)
                                    .order_by(BusinessOffering.kind, BusinessOffering.created_at)))

    def attributes(self, business_id: uuid.UUID) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for row in self.db.scalars(select(BusinessAttribute).where(BusinessAttribute.business_id == business_id)
                                   .order_by(BusinessAttribute.key, BusinessAttribute.created_at)):
            out.setdefault(row.key, []).append(row.value)
        return out

    # --- Staff: editing the taxonomy -----------------------------------------------------------------------
    def node_or_404(self, key: str) -> TaxonomyNode:
        node = self.db.scalar(select(TaxonomyNode).options(
            selectinload(TaxonomyNode.aliases), selectinload(TaxonomyNode.localizations),
            selectinload(TaxonomyNode.template_mapping)).where(TaxonomyNode.key == key))
        if node is None:
            raise NotFoundError("No such category")
        return node

    def create_node(self, *, key: str, name: str, seller_name: str, parent_key: str | None, industry_key: str,
                    description: str, actor: Actor) -> TaxonomyNode:
        key = normalize(key).replace(" ", "_")
        if not key or self.db.scalar(select(TaxonomyNode.id).where(TaxonomyNode.key == key)):
            raise ValidationFailedError("That key is empty or already used (keys are never reused)")
        if industry_key not in CATALOG:
            raise ValidationFailedError(f"Industry must be one of: {', '.join(CATALOG)}")
        parent = self.node_or_404(parent_key) if parent_key else None
        order = (self.db.scalar(select(func.max(TaxonomyNode.sort_order))) or 0) + 1
        node = TaxonomyNode(key=key, name=name, seller_name=seller_name, description=description, parent=parent,
                            industry_key=industry_key, source="staff", sort_order=order)
        self.db.add(node)
        audit(self.db, actor, AuditAction.TAXONOMY_UPDATED, "taxonomy_node", key, {"created": True})
        self.db.commit()
        return node

    def update_node(self, key: str, changes: dict[str, Any], actor: Actor) -> TaxonomyNode:
        node = self.node_or_404(key)
        before: dict[str, Any] = {}
        if "industry_key" in changes and changes["industry_key"] not in CATALOG:
            raise ValidationFailedError(f"Industry must be one of: {', '.join(CATALOG)}")
        if "parent_key" in changes:
            parent_key = changes.pop("parent_key")
            parent = self.node_or_404(parent_key) if parent_key else None
            if parent is not None and (parent.key == key or key in [parent.key, *self.index().ancestors(parent.key)]):
                raise ValidationFailedError("A category can't sit inside itself")
            before["parent"] = node.parent.key if node.parent else None
            node.parent = parent
        for field in ("name", "seller_name", "description", "examples", "industry_key", "template_category",
                      "services", "countries", "is_active"):
            if field in changes and getattr(node, field) != changes[field]:
                before[field] = getattr(node, field)
                setattr(node, field, changes[field])
        if "pages" in changes or "features" in changes or "planned_pages" in changes:
            mapping = node.template_mapping or CategoryTemplateMapping(node=node, pages=[], features=[],
                                                                       planned_pages=[])
            pages = [tuple(p) for p in changes.get("pages", mapping.pages)]
            features = list(changes.get("features", mapping.features))
            errors = validate_plan(pages, features)
            if errors:
                raise ValidationFailedError("; ".join(errors))
            before["site"] = {"pages": mapping.pages, "features": mapping.features}
            mapping.pages = [list(p) for p in pages]
            mapping.features = features
            mapping.planned_pages = list(changes.get("planned_pages", mapping.planned_pages or []))
            node.template_mapping = mapping
        if before:
            node.revision += 1
            node.source = "staff"
            node.updated_at = datetime.now(UTC)
            audit(self.db, actor, AuditAction.TAXONOMY_UPDATED, "taxonomy_node", key,
                  {"before": _jsonable(before), "revision": node.revision})
        self.db.commit()
        return node

    def add_alias(self, key: str, term: str, *, kind: str, language: str | None, country: str | None,
                  actor: Actor) -> TaxonomyAlias:
        node = self.node_or_404(key)
        clean = normalize(term)
        if not clean or len(clean) > 160:
            raise ValidationFailedError("A term must be 1 to 160 characters")
        if kind not in ("term", "broad", "local"):
            raise ValidationFailedError("Kind must be term, broad or local")
        if any(a.term == clean for a in node.aliases):
            raise ValidationFailedError("This category already has that term")
        alias = TaxonomyAlias(term=clean, kind=kind, language=language or None,
                              country=(country or "").upper() or None, source="staff")
        node.aliases.append(alias)
        self._touch(node, actor, {"alias_added": clean})
        self.db.commit()
        return alias

    def remove_alias(self, key: str, term: str, actor: Actor) -> None:
        node = self.node_or_404(key)
        alias = next((a for a in node.aliases if a.term == normalize(term)), None)
        if alias is None:
            raise NotFoundError("No such term on this category")
        node.aliases.remove(alias)
        self._touch(node, actor, {"alias_removed": alias.term})
        self.db.commit()

    def _touch(self, node: TaxonomyNode, actor: Actor, data: dict[str, Any]) -> None:
        node.revision += 1
        node.source = "staff"
        node.updated_at = datetime.now(UTC)
        audit(self.db, actor, AuditAction.TAXONOMY_UPDATED, "taxonomy_node", node.key,
              {**data, "revision": node.revision})

    def update_question(self, key: str, changes: dict[str, Any], actor: Actor) -> CategoryQuestion:
        q = self.db.scalar(select(CategoryQuestion).where(CategoryQuestion.key == key))
        if q is None:
            raise NotFoundError("No such question")
        index = self.index()
        for k in changes.get("applies_to") or []:
            if index.node(k) is None:
                raise ValidationFailedError(f"Unknown category in applies_to: {k}")
        for option in changes.get("options") or []:
            if not isinstance(option.get("label"), str) or not option["label"].strip():
                raise ValidationFailedError("Every option needs a label")
            unknown = [k for k in option.get("nodes", []) if index.node(k) is None]
            if unknown:
                raise ValidationFailedError(f"Unknown category in an option: {', '.join(unknown)}")
        before = {k: getattr(q, k) for k in changes}
        for k, v in changes.items():
            setattr(q, k, v)
        q.updated_at = datetime.now(UTC)
        audit(self.db, actor, AuditAction.TAXONOMY_UPDATED, "category_question", key, {"before": _jsonable(before)})
        self.db.commit()
        return q

    # --- Staff: feedback -----------------------------------------------------------------------------------
    def feedback(self, *, reviewed: bool | None = None, limit: int = 200) -> list[ClassificationFeedback]:
        stmt = select(ClassificationFeedback).order_by(ClassificationFeedback.created_at.desc()).limit(limit)
        if reviewed is not None:
            stmt = stmt.where(ClassificationFeedback.reviewed_at.is_not(None) if reviewed
                              else ClassificationFeedback.reviewed_at.is_(None))
        return list(self.db.scalars(stmt))

    def review_feedback(self, feedback_id: uuid.UUID, actor: Actor) -> ClassificationFeedback:
        row = self.db.get(ClassificationFeedback, feedback_id)
        if row is None:
            raise NotFoundError("No such feedback")
        row.reviewed_at = datetime.now(UTC)
        row.reviewed_by = actor.user_id
        self.db.commit()
        return row

    def accuracy(self) -> dict[str, Any]:
        """How often sellers kept the engine's suggestion: the measure to tune the thresholds against."""
        rows = self.db.execute(select(ClassificationFeedback.kind, func.count()).group_by(
            ClassificationFeedback.kind)).all()
        counts = {kind: n for kind, n in rows}
        judged = counts.get("seller_confirmed", 0) + counts.get("seller_corrected", 0)
        return {"counts": counts, "seller_kept_suggestion": (counts.get("seller_confirmed", 0) / judged)
                if judged else None}


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value if isinstance(value, (str, int, float, bool)) or value is None else str(value)

