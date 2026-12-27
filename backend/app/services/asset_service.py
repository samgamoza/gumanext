"""Asset library (08): generate once, reuse thousands of times; plus the customer media library (12)."""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.image_client import ProceduralImageGenerator, build_image_generator
from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.domains.website_factory.images import (
    EXTENSIONS,
    PHOTO_SCENES,
    UPLOAD_TYPES,
    GeneratedImage,
    ImageRequest,
    asset_seed,
    image_dimensions,
    library_scenes,
    photo_scenes,
    scene_suits,
    sniff_image,
)
from app.models import Business, MediaAsset
from app.services.providers import providers

logger = logging.getLogger("gumanext.assets")

LIBRARY_PREFIX = "_assets/library"
PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"  # MediaAsset.review_status
UPLOAD_PREFIX = "_assets/business"


def extension_for(mime: str) -> str:
    return next((ext for ext, m in EXTENSIONS.items() if m == mime), "bin")


class AssetService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- Library (generated, shared across businesses) ---------------------------------------
    def library_image(self, *, industry: str, category: str, palette: dict[str, str], style: str,
                      variety_seed: str, industry_confidence: float = 1.0, country: str | None = None) -> MediaAsset:
        """The decorative image for a site: an approved photograph of this industry when there is one, else
        artwork in the template's colors.

        `industry_confidence`: how sure we are of the business's industry (BusinessProfile.confidence). Below
        `photo_min_industry_confidence` the site gets artwork: a photograph of the wrong trade is worse than none.

        Building a site never makes a photograph and never uses one nobody has looked at. Photographs are made
        ahead of time (`build_photo_library`) and wait for staff review; only approved ones are chosen from here.
        An industry with none approved gets artwork, never another industry's photograph, and never one of a scene
        that belongs in another part of the world than `country` (photo_scenes.json)."""
        photo_style = build_image_generator(self.settings).library_style
        if photo_style and industry_confidence >= self.settings.photo_min_industry_confidence:
            approved = [photo for photo in self.db.scalars(
                select(MediaAsset).where(
                    MediaAsset.business_id.is_(None), MediaAsset.industry == industry,
                    MediaAsset.category == category, MediaAsset.review_status == APPROVED,
                    MediaAsset.storage_key.like(f"{LIBRARY_PREFIX}/{industry}/{category}/{photo_style}-%"),
                ).order_by(MediaAsset.storage_key)
            ) if scene_suits(industry, photo.variant, country)]
            if approved:
                chosen = approved[asset_seed(variety_seed) % len(approved)]  # the same site always gets the same one
                chosen.usage_count += 1
                return chosen
        return self._artwork(industry=industry, category=category, palette=palette, style=style,
                             variety_seed=variety_seed)

    def _artwork(self, *, industry: str, category: str, palette: dict[str, str], style: str,
                 variety_seed: str) -> MediaAsset:
        """Abstract artwork in the template's palette: made the first time a (template, variant) is needed."""
        variant = asset_seed(variety_seed) % max(1, self.settings.image_library_variants)
        key_stem = f"{LIBRARY_PREFIX}/{industry}/{category}/{style}-{variant}"
        existing = self.db.scalar(select(MediaAsset).where(MediaAsset.storage_key.like(f"{key_stem}.%")))
        if existing:
            existing.usage_count += 1
            return existing
        image = ProceduralImageGenerator().generate(ImageRequest(
            industry=industry, category=category, palette=palette,
            seed=asset_seed(industry, category, style, str(variant))))
        return self._store(image, f"{key_stem}.{extension_for(image.mime_type)}", industry=industry,
                           category=category, style=style, usage_count=1, quality_score=80)

    def _store(self, image: GeneratedImage, key: str, *, industry: str, category: str, style: str,
               usage_count: int = 0, quality_score: int | None = None, review_status: str = APPROVED,
               variant: int | None = None, scene: str | None = None) -> MediaAsset:
        providers.storage.put_object(key, image.data, image.mime_type)
        asset = MediaAsset(
            business_id=None, industry=industry, category=category, storage_key=key, mime_type=image.mime_type,
            sha256=hashlib.sha256(image.data).hexdigest(), size_bytes=len(image.data), width=image.width,
            height=image.height, tags=[style, image.model], alt_text="", source="generated",
            quality_score=quality_score, usage_count=usage_count, review_status=review_status, variant=variant,
            scene=scene,
        )
        self.db.add(asset)
        self.db.flush()
        return asset

    # --- Photograph library: made ahead of time, reviewed by staff ---------------------------
    def build_photo_library(self, industries: Iterable[str] | None = None, *, redo_rejected: bool = False,
                            category: str = "hero") -> dict[str, int]:
        """Make the photographs each industry is still missing: one per scene, up to `photo_library_size`
        for businesses at home and as many for those abroad (most scenes suit both).

        Safe to run again: a scene that already has a photograph (waiting or approved) is skipped. A rejected one
        is made again only with `redo_rejected`, from a new random seed. New photographs wait for review. Commits
        after each one, so a long run that stops keeps what it made. Raises if the image server fails."""
        generator = build_image_generator(self.settings)
        style = generator.library_style
        if not style:
            raise ValidationFailedError("Photographs need an image backend: set IMAGE_BACKEND=comfyui")
        wanted = list(industries) if industries else sorted(PHOTO_SCENES)
        unknown = [i for i in wanted if not photo_scenes(i)]
        if unknown:
            raise ValidationFailedError(f"No scenes are written for: {', '.join(unknown)} (photo_scenes.json)")
        stats = {"made": 0, "kept": 0, "rejected_left": 0}
        for industry in wanted:
            scenes = photo_scenes(industry)
            for variant in library_scenes(industry, self.settings.photo_library_size):
                stem = f"{LIBRARY_PREFIX}/{industry}/{category}/{style}-{variant}"
                made = self.db.scalars(select(MediaAsset).where(
                    MediaAsset.business_id.is_(None), MediaAsset.industry == industry,
                    MediaAsset.category == category, MediaAsset.variant == variant,
                    MediaAsset.storage_key.like(f"{stem}%"))).all()
                if any(a.review_status != REJECTED for a in made):
                    stats["kept"] += 1
                    continue
                if made and not redo_rejected:
                    stats["rejected_left"] += 1
                    continue
                attempt = len(made)
                image = generator.generate(ImageRequest(
                    industry=industry, category=category, palette={}, scene=scenes[variant],
                    seed=asset_seed(industry, category, style, str(variant), str(attempt))))
                suffix = f"-r{attempt}" if attempt else ""
                self._store(image, f"{stem}{suffix}.{extension_for(image.mime_type)}", industry=industry,
                            category=category, style=style, review_status=PENDING, variant=variant,
                            scene=scenes[variant])
                self.db.commit()
                stats["made"] += 1
                logger.info("photo library: %s scene %d made", industry, variant)
        return stats

    def photos(self, *, review_status: str | None = None, industry: str | None = None) -> Sequence[MediaAsset]:
        stmt = select(MediaAsset).where(MediaAsset.business_id.is_(None), MediaAsset.variant.is_not(None))
        if review_status:
            stmt = stmt.where(MediaAsset.review_status == review_status)
        if industry:
            stmt = stmt.where(MediaAsset.industry == industry)
        return self.db.scalars(stmt.order_by(MediaAsset.industry, MediaAsset.variant, MediaAsset.created_at)).all()

    def photo(self, asset_id: uuid.UUID) -> MediaAsset:
        asset = self.db.get(MediaAsset, asset_id)
        if asset is None or asset.business_id is not None or asset.variant is None:
            raise NotFoundError("Photograph not found")
        return asset

    def review_photo(self, asset_id: uuid.UUID, *, approve: bool) -> MediaAsset:
        """Approve a photograph for use on sites, or reject it. Rejecting one already on sites stops new use;
        those sites keep it until they are regenerated. Doesn't commit."""
        asset = self.photo(asset_id)
        asset.review_status = APPROVED if approve else REJECTED
        asset.reviewed_at = datetime.now(UTC)
        self.db.flush()
        return asset

    def photo_coverage(self) -> list[dict[str, int | str]]:
        """Per industry that has scenes: how many photographs are wanted, approved, waiting and rejected."""
        counts: dict[tuple[str, str], int] = {}
        for asset in self.photos():
            key = (asset.industry or "", asset.review_status)
            counts[key] = counts.get(key, 0) + 1
        return [{"industry": industry, "wanted": len(library_scenes(industry, self.settings.photo_library_size)),
                 "approved": counts.get((industry, APPROVED), 0), "pending": counts.get((industry, PENDING), 0),
                 "rejected": counts.get((industry, REJECTED), 0)}
                for industry in sorted(PHOTO_SCENES)]

    # --- Customer media library ---------------------------------------------------------------
    def upload(self, business: Business, data: bytes, alt_text: str | None) -> MediaAsset:
        if len(data) > self.settings.max_upload_mb * 1024 * 1024:
            raise ValidationFailedError(f"Images must be {self.settings.max_upload_mb} MB or smaller")
        mime = sniff_image(data)
        if mime is None:
            raise ValidationFailedError("Upload a JPEG, PNG or WebP image")
        digest = hashlib.sha256(data).hexdigest()
        duplicate = self.db.scalar(select(MediaAsset).where(MediaAsset.business_id == business.id,
                                                            MediaAsset.sha256 == digest))
        if duplicate:
            return duplicate
        width, height = image_dimensions(data, mime)
        key = f"{UPLOAD_PREFIX}/{business.id}/{uuid.uuid4().hex}.{UPLOAD_TYPES[mime]}"
        providers.storage.put_object(key, data, mime)
        asset = MediaAsset(business_id=business.id, industry=business.industry, category="upload",
                           storage_key=key, mime_type=mime, sha256=digest, size_bytes=len(data), width=width,
                           height=height, alt_text=(alt_text or "")[:255], source="upload")
        self.db.add(asset)
        self.db.commit()
        return asset

    def uploads(self, business: Business) -> Sequence[MediaAsset]:
        return self.db.scalars(
            select(MediaAsset).where(MediaAsset.business_id == business.id, MediaAsset.source == "upload")
            .order_by(MediaAsset.created_at.desc())
        ).all()

    def delete_upload(self, business: Business, asset_id: uuid.UUID) -> MediaAsset:
        asset = self.db.get(MediaAsset, asset_id)
        if asset is None or asset.business_id != business.id:
            raise NotFoundError("Image not found")
        providers.storage.delete_object(asset.storage_key)
        self.db.delete(asset)
        return asset

    def ensure_usable(self, business_id: uuid.UUID, asset_ids: Iterable[str]) -> None:
        """Content may reference the shared library or the business's own uploads only."""
        for raw in asset_ids:
            try:
                asset = self.db.get(MediaAsset, uuid.UUID(str(raw)))
            except ValueError:
                asset = None
            if asset is None or asset.business_id not in (None, business_id):
                raise ValidationFailedError(f"Unknown image {raw}")

    def load(self, asset_ids: Iterable[str]) -> dict[str, tuple[MediaAsset, bytes]]:
        resolved: dict[str, tuple[MediaAsset, bytes]] = {}
        for raw in set(asset_ids):
            try:
                asset = self.db.get(MediaAsset, uuid.UUID(str(raw)))
                if asset is not None:
                    resolved[str(raw)] = (asset, providers.storage.get_object(asset.storage_key))
            except (ValueError, FileNotFoundError, OSError) as exc:
                logger.warning("asset %s unavailable: %s", raw, exc)
        return resolved
