"""Domain/application exceptions, mapped to HTTP responses in app.main."""

from __future__ import annotations


class GumazeusError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFoundError(GumazeusError):
    status_code = 404
    code = "not_found"


class ConflictError(GumazeusError):
    status_code = 409
    code = "conflict"


class ValidationFailedError(GumazeusError):
    status_code = 422
    code = "validation_failed"


class PaymentRequiredError(GumazeusError):
    status_code = 402
    code = "payment_required"


class ServiceUnavailableError(GumazeusError):
    status_code = 503
    code = "service_unavailable"


class AuthenticationError(GumazeusError):
    status_code = 401
    code = "unauthenticated"


class PermissionDeniedError(GumazeusError):
    status_code = 403
    code = "forbidden"


class RateLimitedError(GumazeusError):
    status_code = 429
    code = "rate_limited"
