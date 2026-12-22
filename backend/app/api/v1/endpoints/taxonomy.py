"""Business taxonomy and classification (docs/TAXONOMY.md).

Public: describe a business, answer a question, search and browse categories. Owners: see and correct their own
business's classification. Staff: the same for any business, and the taxonomy itself (admins edit).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import Admin, AppSettings, CustomerUser, DbSession, Staff, StaffReader, actor_for, client_ip
from app.core.exceptions import NotFoundError
from app.core.rate_limit import get_rate_limiter
from app.domains.taxonomy.classifier import ClassificationInput, ClassificationResult
from app.domains.taxonomy.index import TaxonomyIndex
from app.models import (
    Business,
    BusinessClassification,
    CategoryQuestion,
    ClassificationFeedback,
    ClassificationRun,
    TaxonomyAlias,
    TaxonomyClassificationCode,
    TaxonomyCodeMapping,
    TaxonomyNode,
)
from app.schemas.taxonomy import (
    AdminNodeCreate,
    AdminNodeRead,
    AdminNodeUpdate,
    AliasCreate,
    AliasRead,
    AnalyzeRequest,
    BusinessIntelligenceProfile,
    CategoryBrief,
    CategoryDetail,
    CategorySearchResult,
    ClarifyingQuestion,
    ClarifyRequest,
    ClassificationOut,
    ClassificationReport,
    ClassificationUpdate,
    CodeMappingRead,
    CodeSetSummary,
    FeedbackRead,
    OfferingIn,
    QuestionRead,
    QuestionUpdate,
    TaxonomyOverview,
    WebsitePlan,
)
from app.services.customer_service import CustomerService
from app.services.taxonomy_service import TaxonomyService

router = APIRouter(tags=["Business taxonomy"])
customer_router = APIRouter(prefix="/customer/classification", tags=["Customer Portal"])
staff_router = APIRouter(prefix="/businesses", tags=["Business taxonomy"])
admin_router = APIRouter(prefix="/admin/taxonomy", tags=["Administration"])


# --- Shaping -----------------------------------------------------------------------------------------------
def brief(index: TaxonomyIndex, key: str) -> CategoryBrief:
    node = index.node(key)
    if node is None:
        raise NotFoundError("No such category")
    path = [index.nodes[k].seller_name for k in reversed(index.ancestors(key))]
    return CategoryBrief(key=node.key, name=node.name, seller_name=node.seller_name, description=node.description,
                         examples=list(node.examples), path=path, industry=node.industry,
                         has_children=bool(index.active_children(node.key)))


def website(service: TaxonomyService, key: str | None) -> WebsitePlan | None:
    plan = service.plan_for(key)
    return WebsitePlan(**plan.as_dict()) if plan else None


def shape(service: TaxonomyService, run: ClassificationRun, result: ClassificationResult) -> ClassificationOut:
    index = service.index()
    q = result.question
    return ClassificationOut(
        run_id=run.id, tier=result.tier, confidence=result.confidence,
        primary=brief(index, result.primary) if result.primary else None,
        secondary=[brief(index, k) for k in result.secondary],
        alternatives=[brief(index, k) for k in result.alternatives],
        evidence=result.evidence.get(result.primary, []) if result.primary else [],
        question=ClarifyingQuestion(key=q.key, prompt=q.prompt, kind=q.kind, options=q.options) if q else None,
        offerings=[OfferingIn(name=o.name, kind=o.kind) for o in result.offerings],
        attributes=result.attributes, website=website(service, result.primary), engine=result.engine)


def profile_for(service: TaxonomyService, business: Business) -> BusinessIntelligenceProfile:
    index = service.index()
    rows = service.classifications(business.id)
    primary = next((r for r in rows if r.role == "primary"), None)

    def safe(key: str) -> CategoryBrief | None:
        return brief(index, key) if index.node(key) else None

    return BusinessIntelligenceProfile(
        business_id=business.id, business_name=business.name, city=business.city, province=business.province,
        industry=business.profile.industry if business.profile else business.industry,
        primary=safe(primary.node_key) if primary else None, primary_status=primary.status if primary else None,
        secondary=[b for r in rows if r.role == "secondary" and (b := safe(r.node_key))],
        classifications=rows,
        offerings=[OfferingIn(name=o.name, kind=o.kind) for o in service.offerings(business.id)],
        attributes=service.attributes(business.id),
        website=website(service, primary.node_key if primary else None))


def _update(service: TaxonomyService, business: Business, body: ClassificationUpdate, source: str,
            request: Request, user: Any) -> BusinessIntelligenceProfile:
    service.set_classification(
        business, primary_key=body.primary, secondary_keys=body.secondary,
        offerings=[(o.name, o.kind) for o in body.offerings] if body.offerings is not None else None,
        attributes=body.attributes, source=source, actor=actor_for(request, user), run_id=body.run_id)
    return profile_for(service, business)


# --- Public ------------------------------------------------------------------------------------------------
@router.post("/classification/analyze", response_model=ClassificationOut,
             summary="What kind of business is this? From the seller's own description")
def analyze(body: AnalyzeRequest, request: Request, db: DbSession, settings: AppSettings) -> ClassificationOut:
    get_rate_limiter().check("classify", client_ip(request) or "unknown", 60)
    service = TaxonomyService(db, settings)
    run, result = service.analyze(ClassificationInput(
        description=body.description, business_name=body.business_name, products=tuple(body.products),
        services=tuple(body.services), country=body.country.upper(), language=body.language))
    return shape(service, run, result)


@router.post("/classification/clarify", response_model=ClassificationOut,
             summary="Answer the question an earlier analysis asked, and classify again")
def clarify(body: ClarifyRequest, request: Request, db: DbSession, settings: AppSettings) -> ClassificationOut:
    get_rate_limiter().check("classify", client_ip(request) or "unknown", 60)
    service = TaxonomyService(db, settings)
    earlier = service.run(body.run_id)
    if earlier.business_id is not None:
        raise NotFoundError("That classification has expired. Describe your business again.")
    data = earlier.input or {}
    answers = {**(data.get("answers") or {}), body.question: body.answer}
    run, result = service.analyze(ClassificationInput(
        description=data.get("description", ""), business_name=data.get("business_name"),
        products=tuple(data.get("products") or ()), services=tuple(data.get("services") or ()),
        country=data.get("country") or "PH", answers=answers), method="clarify")
    return shape(service, run, result)


@router.get("/taxonomy/categories", response_model=list[CategoryBrief],
            summary="Browse: the categories inside a parent (top level without one)")
def categories(db: DbSession, settings: AppSettings, parent: str | None = None,
               country: Annotated[str | None, Query(max_length=2)] = None) -> list[CategoryBrief]:
    index = TaxonomyService(db, settings).index()
    if parent and index.node(parent) is None:
        raise NotFoundError("No such category")
    nodes = index.active_children(parent)
    if country:  # a category used only elsewhere ("bigasan" outside the Philippines) moves to the end
        nodes.sort(key=lambda n: bool(n.countries) and country.upper() not in n.countries)
    return [brief(index, n.key) for n in nodes]


@router.get("/taxonomy/search", response_model=list[CategorySearchResult],
            summary="Search categories by any word a seller might use")
def search(db: DbSession, settings: AppSettings, q: Annotated[str, Query(min_length=1, max_length=100)],
           country: Annotated[str | None, Query(max_length=2)] = None, language: str | None = None,
           limit: Annotated[int, Query(ge=1, le=30)] = 12) -> list[CategorySearchResult]:
    index = TaxonomyService(db, settings).index()
    return [CategorySearchResult(category=brief(index, m.node_key), matched=m.matched)
            for m in index.search(q, country=(country or "").upper() or None, language=language, limit=limit)]


@router.get("/taxonomy/categories/{key}", response_model=CategoryDetail,
            summary="One category: what it covers and the website it gets")
def category(key: str, db: DbSession, settings: AppSettings) -> CategoryDetail:
    service = TaxonomyService(db, settings)
    index = service.index()
    node = index.node(key)
    if node is None or not node.active:
        raise NotFoundError("No such category")
    return CategoryDetail(**brief(index, key).model_dump(), names=dict(node.names), website=website(service, key),
                          children=[brief(index, c.key) for c in index.active_children(key)])


# --- Owner -------------------------------------------------------------------------------------------------
def _owned(db: DbSession, settings: AppSettings, user: Any) -> Business:
    customer = CustomerService(db, settings).for_user(user)
    business = db.get(Business, customer.business_id)
    if business is None:
        raise NotFoundError("No business on this account")
    return business


@customer_router.get("", response_model=BusinessIntelligenceProfile, summary="What we understand your business to be")
def my_classification(user: CustomerUser, db: DbSession, settings: AppSettings) -> BusinessIntelligenceProfile:
    return profile_for(TaxonomyService(db, settings), _owned(db, settings, user))


@customer_router.patch("", response_model=BusinessIntelligenceProfile, summary="Correct or confirm it")
def correct_my_classification(body: ClassificationUpdate, request: Request, user: CustomerUser, db: DbSession,
                              settings: AppSettings) -> BusinessIntelligenceProfile:
    return _update(TaxonomyService(db, settings), _owned(db, settings, user), body, "seller", request, user)


@customer_router.post("/feedback", status_code=204, summary="Tell us none of the categories fit")
def report_my_classification(body: ClassificationReport, request: Request, user: CustomerUser, db: DbSession,
                             settings: AppSettings) -> None:
    business = _owned(db, settings, user)
    primary = TaxonomyService(db, settings).primary(business.id)
    db.add(ClassificationFeedback(business_id=business.id, suggested_key=primary.node_key if primary else None,
                                  kind="report", comment=body.comment, created_by=user.id))
    db.commit()


# --- Staff: one business -----------------------------------------------------------------------------------
def _business(db: DbSession, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)
    if business is None:
        raise NotFoundError("Business not found")
    return business


@staff_router.get("/{business_id}/classification", response_model=BusinessIntelligenceProfile)
def business_classification(business_id: uuid.UUID, _: StaffReader, db: DbSession,
                            settings: AppSettings) -> BusinessIntelligenceProfile:
    return profile_for(TaxonomyService(db, settings), _business(db, business_id))


@staff_router.patch("/{business_id}/classification", response_model=BusinessIntelligenceProfile)
def correct_business_classification(business_id: uuid.UUID, body: ClassificationUpdate, request: Request,
                                    user: Staff, db: DbSession, settings: AppSettings) -> BusinessIntelligenceProfile:
    return _update(TaxonomyService(db, settings), _business(db, business_id), body, "staff", request, user)


# --- Staff: the taxonomy -----------------------------------------------------------------------------------
def _admin_node(service: TaxonomyService, node: TaxonomyNode) -> AdminNodeRead:
    db = service.db
    codes = db.execute(select(TaxonomyClassificationCode, TaxonomyCodeMapping.relation)
                       .join(TaxonomyCodeMapping, TaxonomyCodeMapping.code_id == TaxonomyClassificationCode.id)
                       .where(TaxonomyCodeMapping.node_id == node.id)).all()
    businesses = db.scalar(select(func.count()).select_from(BusinessClassification)
                           .where(BusinessClassification.node_id == node.id)) or 0
    return AdminNodeRead(
        key=node.key, name=node.name, seller_name=node.seller_name, description=node.description,
        examples=list(node.examples or []), parent_key=node.parent.key if node.parent else None,
        industry_key=node.industry_key, template_category=node.template_category,
        services=[list(s) for s in node.services or []], countries=list(node.countries or []),
        is_active=node.is_active, revision=node.revision, source=node.source, businesses=businesses,
        aliases=[AliasRead.model_validate(a) for a in sorted(node.aliases, key=lambda a: a.term)],
        names={loc.language: loc.name for loc in node.localizations},
        website=website(service, node.key), has_own_website_plan=node.template_mapping is not None,
        codes=[CodeMappingRead(system=c.system, revision=c.revision, code=c.code, title=c.title, relation=rel)
               for c, rel in codes])


@admin_router.get("/overview", response_model=TaxonomyOverview)
def overview(_: StaffReader, db: DbSession, settings: AppSettings) -> TaxonomyOverview:
    service = TaxonomyService(db, settings)
    sets = db.execute(select(TaxonomyClassificationCode.system, TaxonomyClassificationCode.revision,
                             func.count(), func.max(TaxonomyClassificationCode.source),
                             func.max(TaxonomyClassificationCode.imported_at))
                      .group_by(TaxonomyClassificationCode.system, TaxonomyClassificationCode.revision)).all()
    accuracy = service.accuracy()
    return TaxonomyOverview(
        categories=db.scalar(select(func.count(TaxonomyNode.id))) or 0,
        active_categories=db.scalar(select(func.count(TaxonomyNode.id)).where(TaxonomyNode.is_active)) or 0,
        terms=db.scalar(select(func.count(TaxonomyAlias.id))) or 0,
        questions=db.scalar(select(func.count(CategoryQuestion.id))) or 0,
        classified_businesses=db.scalar(select(func.count(BusinessClassification.id))
                                        .where(BusinessClassification.role == "primary")) or 0,
        confirmed_businesses=db.scalar(select(func.count(BusinessClassification.id)).where(
            BusinessClassification.role == "primary", BusinessClassification.status == "confirmed")) or 0,
        code_sets=[CodeSetSummary(system=s, revision=r, codes=n, source=src, imported_at=at)
                   for s, r, n, src, at in sets],
        mappings=db.scalar(select(func.count(TaxonomyCodeMapping.id))) or 0,
        runs_by_tier=dict(db.execute(select(ClassificationRun.tier, func.count())
                                     .group_by(ClassificationRun.tier)).all()),
        feedback=accuracy["counts"], seller_kept_suggestion=accuracy["seller_kept_suggestion"],
        unreviewed_feedback=db.scalar(select(func.count(ClassificationFeedback.id))
                                      .where(ClassificationFeedback.reviewed_at.is_(None))) or 0)


@admin_router.get("/nodes", response_model=list[AdminNodeRead], summary="Every category, inactive ones too")
def admin_nodes(_: StaffReader, db: DbSession, settings: AppSettings) -> list[AdminNodeRead]:
    service = TaxonomyService(db, settings)
    nodes = db.scalars(select(TaxonomyNode).options(
        selectinload(TaxonomyNode.aliases), selectinload(TaxonomyNode.localizations),
        selectinload(TaxonomyNode.template_mapping), selectinload(TaxonomyNode.parent))
        .order_by(TaxonomyNode.sort_order)).all()
    return [_admin_node(service, n) for n in nodes]


@admin_router.get("/nodes/{key}", response_model=AdminNodeRead)
def admin_node(key: str, _: StaffReader, db: DbSession, settings: AppSettings) -> AdminNodeRead:
    service = TaxonomyService(db, settings)
    return _admin_node(service, service.node_or_404(key))


@admin_router.post("/nodes", response_model=AdminNodeRead, status_code=201)
def create_node(body: AdminNodeCreate, request: Request, user: Admin, db: DbSession,
                settings: AppSettings) -> AdminNodeRead:
    service = TaxonomyService(db, settings)
    node = service.create_node(key=body.key, name=body.name, seller_name=body.seller_name,
                               parent_key=body.parent_key, industry_key=body.industry_key,
                               description=body.description, actor=actor_for(request, user))
    return _admin_node(service, service.node_or_404(node.key))


@admin_router.patch("/nodes/{key}", response_model=AdminNodeRead,
                    summary="Edit a category (deactivate with is_active=false; categories are never deleted)")
def update_node(key: str, body: AdminNodeUpdate, request: Request, user: Admin, db: DbSession,
                settings: AppSettings) -> AdminNodeRead:
    service = TaxonomyService(db, settings)
    node = service.update_node(key, body.model_dump(exclude_unset=True), actor_for(request, user))
    return _admin_node(service, service.node_or_404(node.key))


@admin_router.post("/nodes/{key}/aliases", response_model=AdminNodeRead, status_code=201)
def add_alias(key: str, body: AliasCreate, request: Request, user: Admin, db: DbSession,
              settings: AppSettings) -> AdminNodeRead:
    service = TaxonomyService(db, settings)
    service.add_alias(key, body.term, kind=body.kind, language=body.language, country=body.country,
                      actor=actor_for(request, user))
    return _admin_node(service, service.node_or_404(key))


@admin_router.delete("/nodes/{key}/aliases/{term}", response_model=AdminNodeRead)
def remove_alias(key: str, term: str, request: Request, user: Admin, db: DbSession,
                 settings: AppSettings) -> AdminNodeRead:
    service = TaxonomyService(db, settings)
    service.remove_alias(key, term, actor_for(request, user))
    return _admin_node(service, service.node_or_404(key))


@admin_router.get("/questions", response_model=list[QuestionRead])
def questions(_: StaffReader, db: DbSession) -> list[CategoryQuestion]:
    return list(db.scalars(select(CategoryQuestion).order_by(CategoryQuestion.sort_order)))


@admin_router.patch("/questions/{key}", response_model=QuestionRead)
def update_question(key: str, body: QuestionUpdate, request: Request, user: Admin, db: DbSession,
                    settings: AppSettings) -> CategoryQuestion:
    return TaxonomyService(db, settings).update_question(key, body.model_dump(exclude_unset=True),
                                                         actor_for(request, user))


@admin_router.get("/feedback", response_model=list[FeedbackRead],
                  summary="Where sellers and staff disagreed with the engine, newest first")
def feedback(_: StaffReader, db: DbSession, settings: AppSettings, reviewed: bool | None = None) -> list[FeedbackRead]:
    rows = TaxonomyService(db, settings).feedback(reviewed=reviewed)
    runs = {r.id: r for r in db.scalars(select(ClassificationRun).where(
        ClassificationRun.id.in_([f.run_id for f in rows if f.run_id])))}
    return [FeedbackRead.model_validate(f).model_copy(update={
        "description": (runs[f.run_id].input or {}).get("description") if f.run_id in runs else None})
        for f in rows]


@admin_router.post("/feedback/{feedback_id}/review", response_model=FeedbackRead)
def review_feedback(feedback_id: uuid.UUID, request: Request, user: Staff, db: DbSession,
                    settings: AppSettings) -> FeedbackRead:
    return FeedbackRead.model_validate(TaxonomyService(db, settings).review_feedback(feedback_id,
                                                                                    actor_for(request, user)))

