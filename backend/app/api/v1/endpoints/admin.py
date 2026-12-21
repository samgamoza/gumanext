from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import select

from app.agents.image_client import build_image_generator
from app.api.deps import Admin, AppSettings, DbSession, Pagination, Staff, StaffReader, actor_for
from app.core.exceptions import NotFoundError
from app.domains.audit.actions import AuditAction
from app.domains.business_profile.industry_catalog import CATALOG, get_industry
from app.domains.customers.enums import UserRole
from app.domains.website_factory.images import photo_scenes
from app.domains.website_factory.jobs import JobStatus
from app.models import AuditLog, DomainEvent, FactoryJob, MediaAsset, User
from app.repositories.repositories import AuditRepository, DomainEventRepository, UserRepository
from app.schemas.analytics import AuditLogRead, DomainEventRead
from app.schemas.auth import UserCreate, UserRead, UserUpdate
from app.schemas.common import Page
from app.schemas.website import JobRead, LibraryPhotoRead, PhotoCoverage, PhotoLibraryOverview, PhotoReview
from app.services.asset_service import AssetService
from app.services.auth_service import AuthService
from app.services.job_queue import JobQueue
from app.services.providers import providers
from app.services.support import audit

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/users", response_model=Page[UserRead])
def list_users(_: Admin, db: DbSession, paging: Pagination, role: UserRole | None = None) -> Page[UserRead]:
    stmt = select(User).order_by(User.created_at.desc())
    if role:
        stmt = stmt.where(User.role == role)
    items, total = UserRepository(db).paginate(stmt, paging.page, paging.page_size)
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request, admin: Admin, db: DbSession) -> User:
    return AuthService(db).create_user(body, actor_for(request, admin))


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request, admin: Admin, db: DbSession) -> User:
    user = UserRepository(db).get_or_404(user_id)
    return AuthService(db).update_user(user, body, actor_for(request, admin))


@router.get("/jobs", response_model=list[JobRead], summary="Factory job queue")
def list_jobs(_: StaffReader, db: DbSession, status_filter: JobStatus | None = None,
              limit: int = Query(100, ge=1, le=500)) -> list[FactoryJob]:
    return list(JobQueue(db).recent(status_filter, limit))


@router.get("/jobs/stats", response_model=dict[str, int])
def job_stats(_: StaffReader, db: DbSession) -> dict[str, int]:
    return JobQueue(db).counts()


@router.post("/jobs/{job_id}/retry", response_model=JobRead)
def retry_job(job_id: uuid.UUID, _: Staff, db: DbSession) -> FactoryJob:
    queue = JobQueue(db)
    job = queue.get(job_id)
    if job is None:
        raise NotFoundError("Job not found")
    return queue.retry(job)


@router.get("/audit-logs", response_model=Page[AuditLogRead])
def audit_logs(_: StaffReader, db: DbSession, paging: Pagination, action: str | None = None,
               entity_type: str | None = None, entity_id: str | None = None) -> Page[AuditLogRead]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    items, total = AuditRepository(db).paginate(stmt, paging.page, paging.page_size)
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/events", response_model=Page[DomainEventRead], summary="Domain event outbox")
def domain_events(_: StaffReader, db: DbSession, paging: Pagination,
                  event_type: str | None = None) -> Page[DomainEventRead]:
    stmt = select(DomainEvent).order_by(DomainEvent.occurred_at.desc())
    if event_type:
        stmt = stmt.where(DomainEvent.event_type == event_type)
    items, total = DomainEventRepository(db).paginate(stmt, paging.page, paging.page_size)
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


# --- Photograph library: staff look at every photograph before a site may use it -----------------
@router.get("/photo-library", response_model=PhotoLibraryOverview, summary="Photographs wanted, approved and waiting")
def photo_library(_: StaffReader, db: DbSession, settings: AppSettings) -> PhotoLibraryOverview:
    coverage = AssetService(db, settings).photo_coverage()
    return PhotoLibraryOverview(
        backend=settings.image_backend, photos_in_use=build_image_generator(settings).library_style is not None,
        industries=[PhotoCoverage(label=get_industry(str(c["industry"])).label, **c) for c in coverage],
        without_scenes=sorted(spec.label for key, spec in CATALOG.items() if not photo_scenes(key)),
    )


@router.get("/photo-library/photos", response_model=list[LibraryPhotoRead])
def library_photos(_: StaffReader, db: DbSession, settings: AppSettings,
                   review_status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
                   industry: str | None = Query(None, max_length=64)) -> list[MediaAsset]:
    return list(AssetService(db, settings).photos(review_status=review_status, industry=industry))


@router.get("/photo-library/photos/{asset_id}/file", summary="The photograph itself")
def library_photo_file(asset_id: uuid.UUID, _: StaffReader, db: DbSession, settings: AppSettings) -> Response:
    asset = AssetService(db, settings).photo(asset_id)
    return Response(providers.storage.get_object(asset.storage_key), media_type=asset.mime_type,
                    headers={"Cache-Control": "private, max-age=3600", "Content-Security-Policy": "default-src 'none'"})


@router.post("/photo-library/photos/{asset_id}/review", response_model=LibraryPhotoRead,
             summary="Approve a photograph for use on sites, or reject it")
def review_library_photo(asset_id: uuid.UUID, body: PhotoReview, request: Request, user: Staff, db: DbSession,
                         settings: AppSettings) -> MediaAsset:
    asset = AssetService(db, settings).review_photo(asset_id, approve=body.decision == "approve")
    audit(db, actor_for(request, user), AuditAction.PHOTO_REVIEWED, "media_asset", asset.id,
          {"decision": body.decision, "industry": asset.industry, "variant": asset.variant})
    db.commit()
    return asset
