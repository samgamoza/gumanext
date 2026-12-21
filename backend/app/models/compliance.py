"""Country contact rules and the consent a business has given (app.domains.compliance.contact_rules)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_type
from app.domains.compliance.contact_rules import ConsentSource, ContactChannel, ContactRuleKind, ContactSubject


class CountryContactRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """How one channel may reach one kind of business in one country. Takes effect once reviewed."""

    __tablename__ = "country_contact_rules"
    __table_args__ = (UniqueConstraint("country", "channel", "subject"),)

    country: Mapped[str] = mapped_column(String(2), index=True)
    channel: Mapped[ContactChannel] = mapped_column(enum_type(ContactChannel))
    subject: Mapped[ContactSubject] = mapped_column(enum_type(ContactSubject))
    rule: Mapped[ContactRuleKind] = mapped_column(enum_type(ContactRuleKind))
    screening: Mapped[str | None] = mapped_column(String(300))  # a register to screen against first
    note: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(500))  # where the rule comes from
    suggested: Mapped[bool] = mapped_column(default=False)  # written by us as a starting point, not by staff
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None]


class ContactConsent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A business agreed to be contacted on one channel. Withdrawing it is recorded, never deleted."""

    __tablename__ = "contact_consents"
    __table_args__ = (Index("ix_contact_consents_business_channel", "business_id", "channel"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    channel: Mapped[ContactChannel] = mapped_column(enum_type(ContactChannel))
    source: Mapped[ConsentSource] = mapped_column(enum_type(ConsentSource))
    evidence: Mapped[str | None] = mapped_column(Text)  # what they said or wrote, and where
    granted_at: Mapped[datetime]
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    withdrawn_at: Mapped[datetime | None]
    withdrawn_reason: Mapped[str | None] = mapped_column(String(200))


class PhoneLineCheck(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """What a lookup service said a number is (app.services.phone_line_service). Kept by number, not business:
    the answer is about the line, and one paid lookup serves everyone listed on it."""

    __tablename__ = "phone_line_checks"

    number: Mapped[str] = mapped_column(String(32), unique=True)  # digits with the country code
    line_type: Mapped[str] = mapped_column(String(32))  # landline, mobile, fixedvoip, tollfree, unknown...
    owner_type: Mapped[str] = mapped_column(String(32))  # business, consumer, undetermined, unknown
    provider: Mapped[str] = mapped_column(String(32))
    checked_at: Mapped[datetime]
