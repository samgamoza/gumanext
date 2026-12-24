"""Plan catalog and entitlements (02-business-model, 14-monetization).

The prices here are the starting ones, and placeholders pending commercial sign-off. An admin changes them in
Settings; seeding again never overwrites a saved price. Where they come from: founder/pricing.md.
"""

from __future__ import annotations

from typing import Any, Protocol

from app.domains.billing.enums import PlanCode

# Each tier adds to the one below it (the product ladder in doc 14), so higher plans never lose features.
# The free site's AI helper: conversations it will answer each calendar month before it only takes a visitor's
# details for the owner. A placeholder until a pilot measures what a conversation costs (docs/FREE_AI_HELPER_SCOPE.md).
# Business has no limit; the number lives in the plan's features so each plan can differ.
FREE_CHAT_MONTHLY_CONVERSATIONS = 30
# `staff_seats`: logins besides the owner's. Placeholders, like the allowance above: nobody has signed them off.

_FREE = {"subdomain": True, "hosting": True, "content_editing": "basic", "seo": "basic", "contact_form": True,
         "social_kit": True, "storage_mb": 100, "max_pages": 5, "staff_seats": 1,
         "ai_chatbot": True, "ai_chat_monthly_conversations": FREE_CHAT_MONTHLY_CONVERSATIONS}
_PROFESSIONAL = {**_FREE, "custom_domain": True, "business_email": True, "presence_kit": True,
                 "mailboxes": 5, "content_editing": "advanced", "staff_seats": 3, "business_insights": True,
                 "seo": "advanced", "analytics": True, "storage_mb": 2000, "max_pages": 15}
_BUSINESS = {**_PROFESSIONAL, "crm": True, "booking": True, "lead_management": True, "customer_database": True,
             "lead_intelligence": True, "automation": True, "integrations": True,
             "ai_chatbot": True, "ai_content_writer": True, "knowledge_base": True, "lead_assistant": True,
             "mailboxes": 20, "staff_seats": 10, "storage_mb": 20000, "max_pages": 50,
             "ai_chat_monthly_conversations": None}
_VOICE = {**_BUSINESS, "voice_receptionist": True, "appointment_booking": True, "call_routing": True,
          "call_summaries": True, "storage_mb": 50000, "max_pages": 100}

# Offered: Free, Professional and Business. The other two stay so that whoever has one keeps it:
# AI was merged into Business, and Voice AI waits until a phone line is connected (docs/SYSTEM_ARCHITECTURE.md 12.4)
# and its minutes are limited. To offer Voice AI, set its `is_active` to True.
PLAN_CATALOG: list[dict[str, Any]] = [
    {"code": PlanCode.FREE, "name": "Free", "price_monthly_cents": 0, "sort_order": 0, "is_active": True,
     "description": "Your website on a free GumaNext address, with an AI chat assistant for your visitors "
                    "(a monthly allowance).", "features": _FREE},
    {"code": PlanCode.PROFESSIONAL, "name": "Professional", "price_monthly_cents": 64900, "other_prices": {"USD": 1000},
     "sort_order": 1, "is_active": True,
     "description": "Use your own domain and business email, see how many people visit your site, and get ready-made "
                    "posts, text for your Google listing and a plan for showing up in local searches.",
     "features": _PROFESSIONAL},
    {"code": PlanCode.BUSINESS, "name": "Business", "price_monthly_cents": 184900, "other_prices": {"USD": 2900},
     "sort_order": 2, "is_active": True,
     "description": "For when customers want to book and you can't always reply: bookings, a customer list, "
                    "automatic follow-ups, and a website assistant with no monthly limit.", "features": _BUSINESS},
    {"code": PlanCode.AI, "name": "AI", "price_monthly_cents": 299900, "other_prices": {"USD": 4700},
     "sort_order": 3, "is_active": False,
     "description": "AI chatbot, AI content writer and knowledge base.", "features": _BUSINESS},
    {"code": PlanCode.VOICE_AI, "name": "Voice AI", "price_monthly_cents": 499900, "other_prices": {"USD": 7900},
     "sort_order": 4, "is_active": False,
     "description": "AI receptionist with call routing and summaries.", "features": _VOICE},
]

PLAN_ORDER = [p["code"] for p in PLAN_CATALOG]


def is_upgrade(current: PlanCode, target: PlanCode) -> bool:
    return PLAN_ORDER.index(target) > PLAN_ORDER.index(current)


class PaymentProvider(Protocol):
    """Seam for a payment gateway (e.g. PayMongo/Xendit for PH). Phase 1 uses manual invoicing."""

    name: str

    def create_subscription(self, customer_id: str, plan: PlanCode) -> str: ...

    def cancel_subscription(self, provider_ref: str) -> None: ...


class ManualPaymentProvider:
    name = "manual"

    def create_subscription(self, customer_id: str, plan: PlanCode) -> str:
        return f"manual:{customer_id}:{plan.value}"

    def cancel_subscription(self, provider_ref: str) -> None:
        return None
