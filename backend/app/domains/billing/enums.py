from enum import StrEnum


class PlanCode(StrEnum):
    """Product ladder from 14-monetization."""

    FREE = "free"
    PROFESSIONAL = "professional"
    BUSINESS = "business"
    AI = "ai"
    VOICE_AI = "voice_ai"


class PaymentStatus(StrEnum):
    PENDING = "pending"  # a checkout is open
    PAID = "paid"
    EXPIRED = "expired"  # replaced by a newer checkout, or never paid


class PaymentPurpose(StrEnum):
    UPGRADE = "upgrade"  # moving to a plan
    RENEWAL = "renewal"  # another period of the current plan


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
