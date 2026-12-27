from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ConflictError, ValidationFailedError
from app.core.security import (
    create_token,
    decode_token,
    generate_url_token,
    hash_password,
    hash_token,
    session_ended,
    verify_password,
)
from app.domains.audit.actions import AuditAction
from app.domains.business_discovery.normalization import phone_readings
from app.domains.customers.enums import UserRole
from app.models import PasswordReset, User
from app.repositories.repositories import UserRepository
from app.schemas.auth import TokenPair, UserCreate, UserUpdate
from app.services.notifications import EmailMessage
from app.services.providers import providers
from app.services.support import Actor, audit

logger = logging.getLogger("gumanext.auth")


def issue_tokens(user: User) -> TokenPair:
    settings = get_settings()
    claims = {"role": user.role.value}
    return TokenPair(
        access_token=create_token(str(user.id), "access", claims),
        refresh_token=create_token(str(user.id), "refresh"),
        expires_in=settings.access_token_expire_minutes * 60,
    )


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def _by_identifier(self, identifier: str) -> User | None:
        identifier = identifier.strip()
        if "@" in identifier:
            return self.users.by_email(identifier)
        # an owner who claimed by SMS code signs in with that mobile number
        return self.users.by_local_phone(phone_readings(identifier, get_settings().default_country_code))

    def authenticate(self, email: str, password: str, actor: Actor) -> TokenPair:
        user = self._by_identifier(email)
        if (
            user is None
            or not user.password_hash
            or not verify_password(password, user.password_hash)
            or not user.is_active
        ):
            audit(self.db, actor, AuditAction.LOGIN_FAILED, "user", user.id if user else None,
                  {"email": email.lower()})
            self.db.commit()
            raise AuthenticationError("That email or mobile number and password don't match")
        user.last_login_at = datetime.now(UTC)
        audit(self.db, Actor(user=user, ip=actor.ip), AuditAction.LOGIN_SUCCEEDED, "user", user.id)
        self.db.commit()
        return issue_tokens(user)

    def refresh(self, refresh_token: str) -> TokenPair:
        payload = decode_token(refresh_token, "refresh")
        user = self.users.get(uuid.UUID(payload["sub"]))
        if user is None or not user.is_active or session_ended(payload, user.sessions_valid_from):
            raise AuthenticationError("User not found or inactive")
        return issue_tokens(user)

    # --- Forgotten password -------------------------------------------------------------------------
    def request_reset(self, identifier: str, actor: Actor) -> Callable[[], None] | None:
        """Make a reset link for this account and return what sends it, or None when there is no such account. The
        caller sends it after answering, so neither the answer nor its timing tells who has an account."""
        user = self._by_identifier(identifier)
        if user is None or not user.is_active:
            return None
        settings = get_settings()
        token = generate_url_token()
        minutes = settings.password_reset_ttl_minutes
        self.db.add(PasswordReset(user_id=user.id, token_hash=hash_token(token),
                                  expires_at=datetime.now(UTC) + timedelta(minutes=minutes)))
        audit(self.db, actor, AuditAction.PASSWORD_RESET_REQUESTED, "user", user.id)
        self.db.commit()
        link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"
        user_id, email, phone = user.id, user.email, user.phone

        def send() -> None:
            try:
                if email:
                    providers.email.send(EmailMessage(
                        to=email, subject=f"Choose a new {BRAND} password",
                        text=(f"Someone asked to reset the password for this {BRAND} account.\n\n"
                              f"Choose a new password here:\n{link}\n\n"
                              f"The link works once, for {minutes} minutes. If you did not ask for this, ignore this "
                              f"email: your password stays the same.\n\n{BRAND}")))
                elif phone:
                    providers.sms.send(phone, f"{BRAND}: choose a new password here: {link} It works once, for "
                                              f"{minutes} minutes. Didn't ask? Ignore this text.")
            except Exception:
                logger.exception("password reset message for user %s failed", user_id)

        return send

    def reset_password(self, token: str, new_password: str, actor: Actor) -> TokenPair:
        now = datetime.now(UTC)
        row = self.db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(token))
                             .with_for_update())  # one press, one new password
        user = self.users.get(row.user_id) if row else None
        expires = row.expires_at if row is None or row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
        if row is None or user is None or not user.is_active or row.used_at is not None or expires < now:
            raise ValidationFailedError("This link has expired or was already used. Ask for a new one.",
                                        code="reset_link_invalid")
        user.password_hash = hash_password(new_password)
        user.sessions_valid_from = now  # whoever was signed in with the old password no longer is
        if user.email:
            user.is_email_verified = True  # they opened a link we sent there
        self.db.execute(update(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
                        .values(used_at=now))
        audit(self.db, Actor(user=user, ip=actor.ip), AuditAction.PASSWORD_RESET, "user", user.id)
        self.db.commit()
        self._tell_password_changed(user)
        return issue_tokens(user)

    def _tell_password_changed(self, user: User) -> None:
        text = f"The password for your {BRAND} account was just changed. If this wasn't you, reset it again now: " \
               f"{get_settings().frontend_url.rstrip('/')}/forgot-password"
        try:
            if user.email:
                providers.email.send(EmailMessage(to=user.email, subject=f"Your {BRAND} password was changed",
                                                  text=f"{text}\n\n{BRAND}"))
            elif user.phone:
                providers.sms.send(user.phone, f"{BRAND}: {text}")
        except Exception:
            logger.exception("password change notice for user %s failed", user.id)

    def change_password(self, user: User, current: str, new: str, actor: Actor) -> None:
        if not user.password_hash or not verify_password(current, user.password_hash):
            raise ValidationFailedError("Current password is incorrect")
        user.password_hash = hash_password(new)
        audit(self.db, actor, AuditAction.PASSWORD_CHANGED, "user", user.id)
        self.db.commit()

    def create_user(self, data: UserCreate, actor: Actor) -> User:
        if self.users.by_email(data.email):
            raise ConflictError("A user with this email already exists")
        user = self.users.add(
            User(
                email=data.email.lower(),
                password_hash=hash_password(data.password),
                full_name=data.full_name,
                role=data.role,
                is_email_verified=True,
            )
        )
        audit(self.db, actor, AuditAction.USER_CREATED, "user", user.id, {"role": data.role.value})
        self.db.commit()
        return user

    def update_user(self, user: User, data: UserUpdate, actor: Actor) -> User:
        changes = data.model_dump(exclude_unset=True)
        if actor.user and actor.user.id == user.id and (
            changes.get("is_active") is False or changes.get("role", user.role) != user.role
        ):
            raise ValidationFailedError("You cannot deactivate or change the role of your own account")
        for field, value in changes.items():
            setattr(user, field, value)
        audit(self.db, actor, AuditAction.USER_UPDATED, "user", user.id,
              {k: str(v) for k, v in changes.items()})
        self.db.commit()
        return user

    def ensure_admin(self, email: str, password: str) -> User:
        """Idempotent bootstrap of the first administrator."""
        user = self.users.by_email(email)
        if user is None:
            user = self.users.add(
                User(email=email.lower(), password_hash=hash_password(password), full_name="Administrator",
                     role=UserRole.ADMIN, is_email_verified=True)
            )
            self.db.commit()
        return user
