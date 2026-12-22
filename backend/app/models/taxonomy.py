"""Business taxonomy and classification records (docs/TAXONOMY.md).

The taxonomy is GumaNext's own and independent of official standards: official codes live in their own table,
with their publisher's revision, and are linked to categories by mappings. Categories are never deleted, only
deactivated, so a business classified years ago still points at a real row. Each classification also keeps the
category's key and name as they were, and the category's revision.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TaxonomyNode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "taxonomy_nodes"

    key: Mapped[str] = mapped_column(String(64), unique=True)  # stable; never reused
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="SET NULL"),
                                                        index=True)
    name: Mapped[str] = mapped_column(String(120))  # canonical
    seller_name: Mapped[str] = mapped_column(String(160))  # how a seller would say it
    description: Mapped[str] = mapped_column(Text, default="")
    examples: Mapped[list[Any]] = mapped_column(default=list)
    # The site factory industry (industry_catalog.CATALOG) whose copy, template and photographs this category uses.
    industry_key: Mapped[str] = mapped_column(String(64), index=True)
    template_category: Mapped[str | None] = mapped_column(String(64))
    services: Mapped[list[Any]] = mapped_column(default=list)  # [[name, description]]; empty: the industry's
    countries: Mapped[list[Any]] = mapped_column(default=list)  # ISO codes where the term is used; empty: all
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)  # +1 on every staff edit
    source: Mapped[str] = mapped_column(String(32), default="seed")  # seed | staff

    parent: Mapped[TaxonomyNode | None] = relationship(remote_side="TaxonomyNode.id")
    aliases: Mapped[list[TaxonomyAlias]] = relationship(back_populates="node", cascade="all, delete-orphan")
    localizations: Mapped[list[TaxonomyLocalization]] = relationship(back_populates="node",
                                                                     cascade="all, delete-orphan")
    template_mapping: Mapped[CategoryTemplateMapping | None] = relationship(back_populates="node",
                                                                            cascade="all, delete-orphan")


class TaxonomyLocalization(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "taxonomy_localizations"
    __table_args__ = (UniqueConstraint("node_id", "language", "country"),)

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(16))  # en, fil, ...
    country: Mapped[str] = mapped_column(String(2), default="")  # "" = any country
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)

    node: Mapped[TaxonomyNode] = relationship(back_populates="localizations")


class TaxonomyAlias(UUIDPrimaryKeyMixin, Base):
    """A word or phrase a seller might use for the category, stored normalized (taxonomy.text.normalize)."""

    __tablename__ = "taxonomy_aliases"
    __table_args__ = (UniqueConstraint("node_id", "term"),)

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"))
    term: Mapped[str] = mapped_column(String(160), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="term")  # term | broad (counts half) | local
    language: Mapped[str | None] = mapped_column(String(16))
    country: Mapped[str | None] = mapped_column(String(2))
    source: Mapped[str] = mapped_column(String(32), default="seed")

    node: Mapped[TaxonomyNode] = relationship(back_populates="aliases")


class TaxonomyClassificationCode(UUIDPrimaryKeyMixin, Base):
    """One code from an official standard, exactly as its publisher's file gives it."""

    __tablename__ = "taxonomy_classification_codes"
    __table_args__ = (UniqueConstraint("system", "revision", "code"),)

    system: Mapped[str] = mapped_column(String(16), index=True)  # PSIC, ISIC, NAICS, UKSIC, NACE, ANZSIC
    revision: Mapped[str] = mapped_column(String(32))  # e.g. "2019" for PSIC 2019, "5" for ISIC Rev. 5
    code: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(500))
    level: Mapped[int | None] = mapped_column(Integer)
    parent_code: Mapped[str | None] = mapped_column(String(16))
    effective_from: Mapped[date | None]
    effective_to: Mapped[date | None]
    source: Mapped[str] = mapped_column(String(500))  # where the file came from
    imported_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TaxonomyCodeMapping(UUIDPrimaryKeyMixin, Base):
    """A category <-> official code link. Many-to-many: a category can span codes, a code can cover categories."""

    __tablename__ = "taxonomy_code_mappings"
    __table_args__ = (UniqueConstraint("node_id", "code_id"),)

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"), index=True)
    code_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_classification_codes.id", ondelete="CASCADE"),
                                               index=True)
    relation: Mapped[str] = mapped_column(String(16), default="exact")  # exact | broader | narrower | related
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    code: Mapped[TaxonomyClassificationCode] = relationship()


class CategoryTemplateMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The website a category gets (taxonomy.site_plan). A category without one uses its parent's."""

    __tablename__ = "category_template_mappings"

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"), unique=True)
    pages: Mapped[list[Any]] = mapped_column(default=list)  # [[role, title]]
    planned_pages: Mapped[list[Any]] = mapped_column(default=list)
    features: Mapped[list[Any]] = mapped_column(default=list)
    template_category: Mapped[str | None] = mapped_column(String(64))

    node: Mapped[TaxonomyNode] = relationship(back_populates="template_mapping")


class CategoryQuestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "category_questions"

    key: Mapped[str] = mapped_column(String(64), unique=True)
    prompt: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(16), default="choice")  # choice | text
    applies_to: Mapped[list[Any]] = mapped_column(default=list)  # category keys the question tells apart
    options: Mapped[list[Any]] = mapped_column(default=list)  # [{label, nodes: [keys], attributes: {}}]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class ClassificationRun(UUIDPrimaryKeyMixin, Base):
    """One time the engine classified something: what it read (contact details removed), what it considered,
    and what it answered. The record that lets accuracy be measured against what sellers then chose."""

    __tablename__ = "classification_runs"

    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("businesses.id", ondelete="SET NULL"),
                                                          index=True)
    method: Mapped[str] = mapped_column(String(16))  # describe | clarify | name | staff
    input: Mapped[dict[str, Any]] = mapped_column(default=dict)
    candidates: Mapped[list[Any]] = mapped_column(default=list)
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    primary_key: Mapped[str | None] = mapped_column(String(64), index=True)
    tier: Mapped[str] = mapped_column(String(8))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    engine: Mapped[str] = mapped_column(String(16), default="rules")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class BusinessClassification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "business_classifications"
    __table_args__ = (UniqueConstraint("business_id", "node_id"),
                      Index("ix_business_classifications_business_role", "business_id", "role"))

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"), index=True)
    node_key: Mapped[str] = mapped_column(String(64))  # as it was when classified
    node_name: Mapped[str] = mapped_column(String(160))
    node_revision: Mapped[int] = mapped_column(Integer, default=1)
    role: Mapped[str] = mapped_column(String(16))  # primary | secondary
    status: Mapped[str] = mapped_column(String(16), default="suggested")  # suggested | confirmed
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(16))  # rules | ai | seller | staff | migration
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classification_runs.id", ondelete="SET NULL"))

    node: Mapped[TaxonomyNode] = relationship()


class BusinessOffering(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "business_offerings"
    __table_args__ = (UniqueConstraint("business_id", "kind", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # product | service
    name: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(16), default="seller")  # seller | staff


class BusinessAttribute(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """How a business operates: sales channel, business model, customer segment, service area. Sales channels
    are attributes here rather than a separate table: they share this shape exactly."""

    __tablename__ = "business_attributes"
    __table_args__ = (UniqueConstraint("business_id", "key", "value"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(32))  # sales_channel | business_model | customer_segment | service_area
    value: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(16), default="rules")


class ClassificationFeedback(UUIDPrimaryKeyMixin, Base):
    """A seller or staff member chose something other than what the engine suggested (or confirmed it)."""

    __tablename__ = "classification_feedback"

    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classification_runs.id", ondelete="SET NULL"),
                                                     index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("businesses.id", ondelete="SET NULL"),
                                                          index=True)
    suggested_key: Mapped[str | None] = mapped_column(String(64))
    chosen_key: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(24))  # seller_confirmed | seller_corrected | staff_corrected | report
    comment: Mapped[str | None] = mapped_column(String(1000))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None]
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
