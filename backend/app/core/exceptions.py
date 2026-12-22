"""Domain/application exceptions, mapped to HTTP responses in app.main."""

from __future__ import annotations


class GumaNextError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFoundError(GumaNextError):
    status_code = 404
    code = "not_found"


class ConflictError(GumaNextError):
    status_code = 409
    code = "conflict"


class ValidationFailedError(GumaNextError):
    status_code = 422
    code = "validation_failed"


class PaymentRequiredError(GumaNextError):
    status_code = 402
    code = "payment_required"


class ServiceUnavailableError(GumaNextError):
    status_code = 503
    code = "service_unavailable"


class AuthenticationError(GumaNextError):
    status_code = 401
    code = "unauthenticated"


class PermissionDeniedError(GumaNextError):
    status_code = 403
    code = "forbidden"


class RateLimitedError(GumaNextError):
    status_code = 429
    code = "rate_limited"
