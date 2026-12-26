"""Emails to the team about something that waits for a person."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Settings
from app.domains.claims.enums import VerificationMethod
from app.domains.customers.enums import STAFF_ROLES
from app.models import Claim, User
from app.services.notifications import EmailMessage
from app.services.providers import providers

logger = logging.getLogger("gumanext.staff_alerts")


def recipients(db: Session, settings: Settings) -> list[str]:
    """`STAFF_ALERT_EMAILS`, or every active admin and operator (read-only staff can't approve anything)."""
    chosen = [e.strip() for e in settings.staff_alert_emails.split(",") if e.strip()]
    return chosen or list(db.scalars(select(User.email).where(
        User.role.in_(STAFF_ROLES), User.is_active.is_(True), User.email.is_not(None)).order_by(User.email)))


def claim_needs_review(db: Session, settings: Settings, claim: Claim) -> None:
    """An owner has confirmed their claim and is waiting. Never raises: the claim is already saved."""
    try:
        how = {VerificationMethod.SMS: f"a code texted to {claim.claimant_phone}",
               VerificationMethod.BUSINESS_IDENTITY: f"a link emailed to {claim.claimant_email}, with a registration "
                                                     "number to check"}.get(
                                                         claim.method, f"a link emailed to {claim.claimant_email}")
        subject = f"Claim to check: {claim.business_name}"
        text = (f"{claim.claimant_name} says they own {claim.business_name} and is waiting for an answer.\n\n"
                f"They confirmed with {how}. That isn't enough to hand the website over by itself, so nothing "
                f"happens until someone approves or rejects the claim.\n\n"
                f"Check it here:\n{settings.frontend_url.rstrip('/')}/admin/claims\n\n{BRAND}")
    except Exception:
        logger.exception("could not write the alert for claim %s", claim.id)
        return
    for to in recipients(db, settings):
        try:
            providers.email.send(EmailMessage(to=to, subject=subject, text=text))
        except Exception:  # one bad mailbox must not keep the others from hearing
            logger.exception("claim alert for %s to one recipient failed", claim.id)


def visitor_wants_person(db: Session, settings: Settings, contact: dict[str, str],
                         chat: list[tuple[str, str]]) -> bool:
    """Someone on the home page asked GumaChat for a person. This email is the only record of it, so the caller is
    told whether anyone got it."""
    lines = "\n".join(f"{'Visitor' if role == 'user' else 'GumaChat'}: {text}" for role, text in chat)
    details = "\n".join(f"{name.capitalize()}: {value}" for name, value in contact.items())
    text = (f"Someone on the {BRAND} home page asked to talk to a person.\n\n{details}\n\n"
            f"The end of their chat:\n\n{lines}\n\n{BRAND}")
    sent = False
    for to in recipients(db, settings):
        try:
            providers.email.send(EmailMessage(to=to, subject="A visitor wants to talk to a person", text=text))
            sent = True
        except Exception:  # one bad mailbox must not keep the others from hearing
            logger.exception("home page visitor alert to one recipient failed")
    return sent
