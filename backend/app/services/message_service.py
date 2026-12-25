"""Messages customers send through a website's contact form, for every plan with `contact_form`.

The customer is told their message was sent, so the owner must be able to find it whatever they pay: it is emailed to
them, waits on the overview until somebody deals with it, and stays readable. The customer list built from the same
messages (stages, scores, history) is the paid part, in `crm_service`.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, RateLimitedError
from app.core.rate_limit import get_rate_limiter
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.crm.enums import ActivityType
from app.models import Business, Contact, ContactActivity, Customer, Lead, User, Website
from app.schemas.customer import LeadRead
from app.services.crm_service import CrmService
from app.services.entitlements import plan_for_business
from app.services.notifications import EmailMessage
from app.services.providers import providers

logger = logging.getLogger("gumanext.messages")

EMAILS_PER_HOUR = 20  # the form is public: a flood of messages must not become a flood of emails

# Nobody has dealt with it: no one signed in has done anything with this person since they wrote. (When the owner
# deletes the person, `contact_id` is emptied: that is dealt with too.)
WAITING = and_(Lead.contact_id.is_not(None), ~select(ContactActivity.id).where(
    ContactActivity.contact_id == Lead.contact_id, ContactActivity.created_by.is_not(None),
    ContactActivity.occurred_at >= Lead.created_at).correlate(Lead).exists())


def owner_email(db: Session, business_id: uuid.UUID) -> str | None:
    """Where to write to the owner: their login's address, or the business's. None when we only have a number."""
    customer = db.scalar(select(Customer).where(Customer.business_id == business_id))
    user = db.get(User, customer.user_id) if customer else None
    if user and user.email:
        return user.email
    business = db.get(Business, business_id)
    return business.email if business else None


class MessageService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def recent(self, business_id: uuid.UUID, limit: int = 100) -> list[LeadRead]:
        """Newest first, each with whether it is still waiting."""
        rows = self.db.execute(select(Lead, WAITING).join(Website, Website.id == Lead.website_id)
                               .where(Website.business_id == business_id)
                               .order_by(Lead.created_at.desc()).limit(limit))
        return [LeadRead.model_validate(lead).model_copy(update={"waiting": waiting}) for lead, waiting in rows]

    def waiting(self, business_id: uuid.UUID, limit: int) -> list[tuple[Lead, Contact]]:
        rows = self.db.execute(select(Lead, Contact).join(Website, Website.id == Lead.website_id)
                               .join(Contact, Contact.id == Lead.contact_id)
                               .where(Website.business_id == business_id, WAITING)
                               .order_by(Lead.created_at.desc()).limit(limit))
        return [(lead, contact) for lead, contact in rows]

    def done(self, business_id: uuid.UUID, lead_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """The owner has dealt with it, however they did: we can't see a phone call. Safe to repeat."""
        row = self.db.execute(select(Lead, WAITING).join(Website, Website.id == Lead.website_id)
                              .where(Website.business_id == business_id, Lead.id == lead_id)).first()
        if row is None:
            raise NotFoundError("Message not found")
        lead, waiting = row
        if not waiting:
            return
        activity = CrmService(self.db, self.settings)._log(
            self.db.get_one(Contact, lead.contact_id), ActivityType.NOTE, "Message marked as done", {}, user_id)
        # Dated as the message, so that a newer one from the same person, maybe not seen yet, keeps waiting.
        activity.occurred_at = lead.created_at
        self.db.commit()

    def tell_owner(self, business_id: uuid.UUID, lead: Lead) -> None:
        """Email the owner a new message. It is already saved, so nothing that goes wrong here may reach the form."""
        try:
            features, _ = plan_for_business(self.db, business_id)
            to = owner_email(self.db, business_id)
            if not to or not has_feature(features, Feature.CONTACT_FORM):
                return
            get_rate_limiter().check("message-email", str(business_id), EMAILS_PER_HOUR, 3600)
            business = self.db.get_one(Business, business_id)
            name = " ".join(lead.name.split())  # one line: it goes in the subject
            details = [f"{label}: {value}" for label, value in (("Phone", lead.phone), ("Email", lead.email)) if value]
            answer = (f"To answer, reply to this email. It goes to {lead.email}." if lead.email
                      else "They left no email address, so call or text them.")
            link = f"{self.settings.frontend_url.rstrip('/')}/portal/leads"
            providers.email.send(EmailMessage(
                to=to, subject=f"New message from {name} ({business.name})",
                text=f"{name} sent you a message through your website.\n\n" + "\n".join(details)
                     + f"\n\nThey wrote:\n{lead.message}\n\n{answer}\n\nSee all your messages: {link}\n\n"
                     + self.settings.brand_name,
                headers={"Reply-To": lead.email} if lead.email else {}))
        except RateLimitedError:
            logger.warning("no email for message %s: too many this hour; it is in the portal", lead.id)
        except Exception:
            logger.exception("email about message %s failed", lead.id)
