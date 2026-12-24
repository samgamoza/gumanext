"""People an owner lets into their portal: invite, accept, remove. What they may open is decided by each endpoint
(`CustomerService.for_member`), so this file only decides who they are."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Settings
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError, ValidationFailedError
from app.core.security import generate_url_token, hash_password, hash_token, verify_password
from app.domains.audit.actions import AuditAction
from app.domains.billing.entitlements import PlanUpgradeRequired
from app.domains.customers.enums import UserRole
from app.models import Business, BusinessMember, Customer, User
from app.repositories.repositories import CustomerRepository, UserRepository
from app.schemas.auth import TokenPair
from app.services.auth_service import issue_tokens
from app.services.entitlements import plan_for_business
from app.services.notifications import EmailMessage
from app.services.providers import providers
from app.services.support import Actor, audit

logger = logging.getLogger("gumanext.team")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class TeamService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def seats(self, business_id: uuid.UUID) -> int:
        """How many people besides the owner the plan lets in."""
        features, _ = plan_for_business(self.db, business_id)
        return int(features.get("staff_seats") or 0)

    def members(self, business_id: uuid.UUID) -> Sequence[BusinessMember]:
        return self.db.scalars(select(BusinessMember).where(
            BusinessMember.business_id == business_id, BusinessMember.removed_at.is_(None))
            .order_by(BusinessMember.created_at, BusinessMember.id)).all()

    def membership(self, user_id: uuid.UUID) -> BusinessMember | None:
        return self.db.scalar(select(BusinessMember).where(
            BusinessMember.user_id == user_id, BusinessMember.removed_at.is_(None),
            BusinessMember.accepted_at.is_not(None)))

    def has_seat(self, member: BusinessMember) -> bool:
        """After a move to a smaller plan the people who joined first keep their place."""
        earlier = self.db.scalar(select(func.count()).select_from(BusinessMember).where(
            BusinessMember.business_id == member.business_id, BusinessMember.removed_at.is_(None),
            BusinessMember.accepted_at.is_not(None), BusinessMember.accepted_at < member.accepted_at)) or 0
        return earlier < self.seats(member.business_id)

    # --- Owner -----------------------------------------------------------------------------------
    def invite(self, customer: Customer, name: str, email: str, actor: Actor) -> BusinessMember:
        email = email.strip().lower()
        if customer.user.email and customer.user.email.lower() == email:
            raise ValidationFailedError("That's your own email address")
        current = self.members(customer.business_id)
        member = next((m for m in current if m.email == email), None)
        if member is not None and member.accepted_at is not None:
            raise ConflictError(f"{member.name} already has access", code="already_member")
        if member is None:
            limit = self.seats(customer.business_id)
            if len(current) >= limit:
                raise PlanUpgradeRequired(f"Your plan includes {limit} staff login{'' if limit == 1 else 's'}. "
                                          "Remove someone, or change your plan")
            member = BusinessMember(business_id=customer.business_id, email=email, name=name.strip())
            self.db.add(member)
        token = generate_url_token()  # inviting again replaces the old link
        hours = self.settings.team_invite_ttl_hours
        member.name, member.token_hash = name.strip(), hash_token(token)
        member.expires_at = datetime.now(UTC) + timedelta(hours=hours)
        member.invited_by = actor.user_id
        self.db.flush()
        audit(self.db, actor, AuditAction.TEAM_INVITED, "business_member", member.id,
              {"business_id": str(customer.business_id), "email": email})
        self.db.commit()
        business = customer.business
        link = f"{self.settings.frontend_url.rstrip('/')}/join?token={token}"
        try:
            providers.email.send(EmailMessage(
                to=email, subject=f"{business.name} invited you to help answer customers",
                text=f"Hi {member.name},\n\n{business.name} uses {BRAND} for its website, and wants you to help with "
                     f"customer messages and bookings.\n\nSet up your login here:\n{link}\n\nThe link works once, for "
                     f"{hours} hours. If you don't know {business.name}, ignore this email.\n\n{BRAND}"))
        except Exception as exc:
            logger.exception("staff invitation for business %s could not be sent", customer.business_id)
            raise ConflictError("The invitation is saved, but the email could not be sent. Try sending it again in a "
                                "few minutes.", code="email_failed") from exc
        return member

    def remove(self, customer: Customer, member_id: uuid.UUID, actor: Actor) -> None:
        member = self.db.get(BusinessMember, member_id)
        if member is None or member.business_id != customer.business_id or member.removed_at is not None:
            raise NotFoundError("Person not found")
        member.removed_at, member.token_hash = datetime.now(UTC), None
        audit(self.db, actor, AuditAction.TEAM_REMOVED, "business_member", member.id,
              {"business_id": str(customer.business_id), "email": member.email})
        self.db.commit()

    # --- The invited person ----------------------------------------------------------------------
    def by_token(self, token: str, lock: bool = False) -> BusinessMember:
        stmt = select(BusinessMember).where(BusinessMember.token_hash == hash_token(token))
        member = self.db.scalar(stmt.with_for_update() if lock else stmt)
        if member is None or member.removed_at is not None or member.expires_at is None \
                or _aware(member.expires_at) < datetime.now(UTC):
            raise ValidationFailedError("This invitation has expired or was already used. Ask for a new one.",
                                        code="invite_invalid")
        return member

    def invitation(self, token: str) -> dict[str, object]:
        member = self.by_token(token)
        business = self.db.get(Business, member.business_id)
        return {"business_name": business.name if business else "", "name": member.name, "email": member.email,
                "has_account": UserRepository(self.db).by_email(member.email) is not None}

    def accept(self, token: str, password: str, actor: Actor) -> TokenPair:
        """The link proves the email address. Someone who already has an account must also know its password: a
        forwarded invitation must never sign a stranger in to it."""
        member = self.by_token(token, lock=True)
        user = UserRepository(self.db).by_email(member.email)
        if user is None:
            if len(password) < 10:
                raise ValidationFailedError("Choose a password with at least 10 characters", code="password_too_short")
            user = User(email=member.email, password_hash=hash_password(password), full_name=member.name,
                        role=UserRole.CUSTOMER, is_email_verified=True)
            self.db.add(user)
            self.db.flush()
        else:
            if not user.is_active or not user.password_hash or not verify_password(password, user.password_hash):
                raise AuthenticationError("That password doesn't match the account for this email address")
            if user.role != UserRole.CUSTOMER or CustomerRepository(self.db).by_user(user.id):
                raise ConflictError("This email address already has its own account here. Ask to be invited with a "
                                    "different one.", code="already_customer")
            if self.membership(user.id) is not None:
                raise ConflictError("This account already helps another business", code="already_member")
        member.user_id, member.accepted_at = user.id, datetime.now(UTC)
        member.token_hash = member.expires_at = None
        audit(self.db, Actor(user=user, ip=actor.ip), AuditAction.TEAM_JOINED, "business_member", member.id,
              {"business_id": str(member.business_id)})
        self.db.commit()
        return issue_tokens(user)
