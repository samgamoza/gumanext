"""Password hashing, JWT issuance/verification and secure token helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

TokenType = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_token(subject: str, token_type: TokenType, extra: dict[str, Any] | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    lifetime = (
        timedelta(minutes=settings.access_token_expire_minutes)
        if token_type == "access"
        else timedelta(days=settings.refresh_token_expire_days)
    )
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": now,
        "exp": now + lifetime,
        "jti": uuid.uuid4().hex,
        **(extra or {}),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired token") from exc
    if payload.get("type") != expected_type:
        raise AuthenticationError("Invalid token type")
    return payload


def session_ended(payload: dict[str, Any], valid_from: datetime | None) -> bool:
    """Did this token's session begin before the account's password was reset? Token times are whole seconds."""
    if valid_from is None:
        return False
    started = valid_from if valid_from.tzinfo else valid_from.replace(tzinfo=UTC)
    return int(payload.get("iat", 0)) < int(started.timestamp())


def generate_url_token() -> str:
    """High-entropy token for email verification links."""
    return secrets.token_urlsafe(32)


def generate_otp(length: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def hash_token(token: str) -> str:
    """One-way hash for storing verification tokens/OTPs (never stored in plaintext)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _id_signature(purpose: str, value: uuid.UUID) -> str:
    key = get_settings().jwt_secret_key.encode()
    return hmac.new(key, f"{purpose}:{value.hex}".encode(), hashlib.sha256).hexdigest()[:40]


def sign_id(purpose: str, value: uuid.UUID) -> str:
    """A link token that names one record for one purpose, so it needs no column of its own. It can't be made without
    the server's key, or used for another purpose. It never expires: only for things as harmless as opting out."""
    return f"{value.hex}{_id_signature(purpose, value)}"


def read_signed_id(purpose: str, token: str) -> uuid.UUID | None:
    if len(token) != 72 or not token.isascii():
        return None
    try:
        value = uuid.UUID(hex=token[:32])
    except ValueError:
        return None
    return value if hmac.compare_digest(token[32:], _id_signature(purpose, value)) else None


def tokens_match(candidate: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    return hmac.compare_digest(hash_token(candidate), stored_hash)
