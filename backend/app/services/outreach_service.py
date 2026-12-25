"""Outreach Engine (13): campaigns, Day 0/3/7/14 sequences, tracking, unsubscribe."""

from __future__ import annotations

import contextlib
import html
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.brand import BRAND
from app.core.config import Mailbox, Settings
from app.core.exceptions import ConflictError, ValidationFailedError
from app.domains.audit.actions import AuditAction
from app.domains.business_discovery.enums import BusinessStatus
from app.domains.business_discovery.normalization import is_mobile, normalize_phone
from app.domains.compliance.contact_rules import AI_DISCLOSURE, ContactChannel, with_ai_disclosure
from app.domains.dialer import DialerContact, PushStatus, external_ref, to_e164
from app.domains.geo.countries import country_or_home
from app.domains.geo.regions import zones_for
from app.domains.outreach.enums import CampaignStatus, MessageStatus, OutreachChannel, OutreachEventType
from app.domains.outreach.sequence import (
    DEFAULT_SEQUENCE,
    EMAIL_RETRY_AFTER,
    FOREIGN_FOOTER,
    pitch_variables,
    render_message,
    validate_sequence,
)
from app.domains.outreach.suppression import SuppressionKind, SuppressionReason
from app.domains.sales import ActivityType
from app.domains.website_factory.enums import WebsiteStatus
from app.models import (
    Business,
    OutreachCampaign,
    OutreachEvent,
    OutreachMessage,
    Website,
)
from app.repositories.repositories import OutreachRepository
from app.schemas.outreach import CampaignCreate, CampaignStats, DispatchResult, LaunchResult
from app.services.contact_policy_service import ContactPolicyService
from app.services.mailboxes import MailboxPool
from app.services.message_preferences import MessagePreferences
from app.services.notifications import EmailMessage
from app.services.prospect_service import ProspectService, outreach_external_id
from app.services.providers import providers
from app.services.support import SYSTEM, Actor, EventType, audit, record_event
from app.services.suppression_service import SuppressionService, not_suppressed


class EmailBlocked(RuntimeError):
    """An email to a business abroad may not go out yet (sender details or mailbox missing, mailboxes full)."""

    def __init__(self, reason: str, *, capacity: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.capacity = capacity  # True: only today's mailbox room is used up; it clears tomorrow


class OutreachService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.repo = OutreachRepository(db)
        self.suppressions = SuppressionService(db)

    def _api(self, path: str) -> str:
        return f"{self.settings.api_public_url.rstrip('/')}{self.settings.api_v1_prefix}{path}"

    def create(self, data: CampaignCreate, actor: Actor) -> OutreachCampaign:
        if data.channel != OutreachChannel.EMAIL:
            raise ValidationFailedError("Only the email channel is available in Phase 1")
        sequence = [s.model_dump() for s in data.sequence] if data.sequence else DEFAULT_SEQUENCE
        try:
            sequence = validate_sequence(sequence)
        except Exception as exc:
            raise ValidationFailedError(f"Invalid sequence: {exc}") from exc
        campaign = self.repo.add(
            OutreachCampaign(name=data.name, channel=data.channel, sequence=sequence,
                             target_filter=data.target_filter.model_dump(exclude_none=True),
                             created_by=actor.user_id)
        )
        audit(self.db, actor, AuditAction.CAMPAIGN_CREATED, "outreach_campaign", campaign.id)
        self.db.commit()
        return campaign

    def launch(self, campaign: OutreachCampaign, actor: Actor) -> LaunchResult:
        """Enroll eligible businesses and schedule every sequence step."""
        if campaign.status not in (CampaignStatus.DRAFT, CampaignStatus.PAUSED, CampaignStatus.ACTIVE):
            raise ConflictError(f"Campaign is {campaign.status.value}")
        f = campaign.target_filter or {}
        enrolled_ids = select(OutreachMessage.business_id).where(OutreachMessage.campaign_id == campaign.id)
        stmt = (
            select(Business, Website)
            .join(Website, Website.business_id == Business.id)
            .where(
                Website.status == WebsiteStatus.PUBLISHED,
                Website.is_claimed.is_(False),
                Business.status != BusinessStatus.ARCHIVED,
                Business.email.is_not(None),
                not_suppressed(Business.email),
                Business.id.not_in(enrolled_ids),
            )
            .order_by(Business.score.desc().nulls_last())
            .limit(int(f.get("limit", 500)))
        )
        if f.get("industry"):
            stmt = stmt.where(Business.industry == f["industry"])
        if f.get("city"):
            stmt = stmt.where(Business.city.ilike(f["city"]))
        if f.get("min_score") is not None:
            stmt = stmt.where(Business.score >= f["min_score"])

        now = datetime.now(UTC)
        businesses = scheduled = 0
        for business, website in self.db.execute(stmt).all():
            businesses += 1
            for step in campaign.sequence:
                token = secrets.token_urlsafe(24)
                variables = {
                    "brand": BRAND,
                    "business_name": business.name,
                    "city": business.city or "your area",
                    "website_url": self._api(f"/public/outreach/click/{token}"),
                    "claim_url": f"{self.settings.frontend_url.rstrip('/')}/claim/{website.subdomain}?ref={token}",
                    "unsubscribe_url": self._api(f"/public/outreach/unsubscribe/{token}"),
                    **pitch_variables(self.settings.free_ai_helper_enabled),
                }
                subject, body = render_message(step["subject"], step["body"], variables)
                self.db.add(OutreachMessage(
                    campaign_id=campaign.id, business_id=business.id, website_id=website.id,
                    channel=campaign.channel, step=step["step"], recipient=business.email, subject=subject,
                    body=body, tracking_token=token, scheduled_at=now + timedelta(days=step["day"]),
                ))
                scheduled += 1
        campaign.status = CampaignStatus.ACTIVE
        campaign.started_at = campaign.started_at or now
        audit(self.db, actor, AuditAction.CAMPAIGN_DISPATCHED, "outreach_campaign", campaign.id,
              {"enrolled": businesses, "scheduled": scheduled})
        self.db.commit()
        return LaunchResult(campaign_id=campaign.id, enrolled_businesses=businesses, scheduled_messages=scheduled)

    def dispatch_due(self, campaign: OutreachCampaign | None = None, now: datetime | None = None,
                     batch_size: int = 500) -> DispatchResult:
        """Send messages whose scheduled time has passed. Run by a CronJob or the admin UI."""
        now = now or datetime.now(UTC)
        stmt = (
            select(OutreachMessage)
            .join(OutreachCampaign, OutreachCampaign.id == OutreachMessage.campaign_id)
            .where(OutreachMessage.status == MessageStatus.SCHEDULED, OutreachMessage.scheduled_at <= now,
                   OutreachCampaign.status == CampaignStatus.ACTIVE)
            .order_by(OutreachMessage.scheduled_at)
            .limit(batch_size)
        )
        if campaign is not None:
            stmt = stmt.where(OutreachMessage.campaign_id == campaign.id)
        sent = skipped = failed = 0
        for message in self.db.scalars(stmt).all():
            website = self.db.get(Website, message.website_id) if message.website_id else None
            if website is None or website.is_claimed or self.suppressions.is_suppressed(message.recipient):
                message.status = MessageStatus.SKIPPED
                skipped += 1
                continue
            if self._deliver(message, now):
                sent += 1
            else:
                failed += 1
                if message.attempts <= len(EMAIL_RETRY_AFTER):  # tried again on a later run; else it stays failed
                    message.status = MessageStatus.SCHEDULED
                    message.scheduled_at = now + EMAIL_RETRY_AFTER[message.attempts - 1]
        self._complete_finished_campaigns()
        self.db.commit()
        return DispatchResult(sent=sent, skipped=skipped, failed=failed)

    def abroad(self, business: Business) -> bool:
        """Is this business outside the home country? Its emails then carry the sender's name and postal address,
        leave from a warmed-up mailbox, and have no open pixel."""
        return country_or_home(business.country).code != country_or_home(None).code

    def email_blocker(self, business: Business, now: datetime | None = None, *,
                      require_mailbox: bool = False) -> EmailBlocked | None:
        """Why an email to this business can't go out right now, or None. Only businesses abroad are held: the
        sender must be named with a postal address, and when mailboxes are configured (the email test requires
        them) one must have room today."""
        if not self.abroad(business):
            return None
        if not self.settings.sender_ready:
            return EmailBlocked("sender name and postal address are not set (SENDER_NAME, SENDER_POSTAL_ADDRESS)")
        pool = MailboxPool(self.db, self.settings, now)
        if not pool.configured:
            return EmailBlocked("no mailbox is configured (EMAIL_MAILBOXES)") if require_mailbox else None
        if pool.pick() is None:
            return EmailBlocked("every mailbox has reached its limit for today", capacity=True)
        return None

    def _deliver(self, message: OutreachMessage, now: datetime, showcase: dict[str, str] | None = None, *,
                 mailbox: Mailbox | None = None) -> bool:
        """Send one message (an email with its open pixel, or a text); record it. Returns False (message marked
        failed) on error.

        `showcase` (a private draft, A7b): `claim_url`, `business_name` and any preview image URLs; the HTML part
        then leads with the picture of their site and a button. The plain-text part is always the full message."""
        sms = message.channel is OutreachChannel.SMS
        try:
            if sms:
                providers.sms.send(message.recipient, message.body)
            else:
                text_html = (f"<div style=\"white-space:pre-wrap;font-family:sans-serif\">"
                             f"{html.escape(message.body)}</div>")
                body_html = _showcase_html(message.subject or "", text_html, showcase) if showcase else text_html
                if self.settings.outreach_open_tracking and mailbox is None:  # never for a business abroad
                    pixel = self._api(f"/public/outreach/open/{message.tracking_token}.gif")
                    body_html += f"<img src=\"{pixel}\" width=\"1\" height=\"1\" alt=\"\">"
                unsubscribe = self._api(f"/public/outreach/unsubscribe/{message.tracking_token}")
                providers.email.send(EmailMessage(
                    to=message.recipient, subject=message.subject or "", text=message.body, html=body_html,
                    headers={"List-Unsubscribe": f"<{unsubscribe}>",
                             "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
                    mailbox=mailbox,
                ))
                message.sent_from = mailbox.address if mailbox else message.sent_from
        except Exception as exc:
            message.status = MessageStatus.FAILED
            message.error = str(exc)[:1000]
            message.attempts = (message.attempts or 0) + 1
            return False
        message.status = MessageStatus.SENT
        message.sent_at = now
        message.error = None
        self._event(message, OutreachEventType.SMS_SENT if sms else OutreachEventType.EMAIL_SENT)
        record_event(self.db, EventType.OUTREACH_SENT, "outreach_message", message.id)
        return True

    def sms_recipient(self, business: Business) -> str | None:
        """The number a text may go to: a mobile that has not opted out. None otherwise."""
        phone = business.phone
        if not is_mobile(phone, self.settings.default_country_code) or self.suppressions.is_phone_suppressed(phone):
            return None
        return phone

    def send_now(self, campaign: OutreachCampaign, business: Business, website: Website, *, step: int,
                 body: str, subject: str = "", channel: OutreachChannel = OutreachChannel.EMAIL,
                 now: datetime | None = None) -> OutreachMessage | None:
        """Send one email or text immediately (outbound engine playbooks). Doesn't commit.

        Returns None when there is no address or number, or it is suppressed (checked again here, at send
        time); otherwise the message, whose status says whether delivery worked."""
        sms = channel is OutreachChannel.SMS
        # The country's contact rules, checked again here at send time (the engine checks them first).
        if not ContactPolicyService(self.db).permits(
                business, ContactChannel.SMS if sms else ContactChannel.EMAIL).allowed:
            return None
        if sms:
            recipient = self.sms_recipient(business)
        else:
            recipient = business.email if not self.suppressions.is_suppressed(business.email) else None
        if not recipient or website.is_claimed:
            return None
        now = now or datetime.now(UTC)
        abroad = not sms and self.abroad(business)
        mailbox = None
        if abroad:
            blocked = self.email_blocker(business, now, require_mailbox=bool(campaign.target_filter.get("test")))
            if blocked is not None:
                raise blocked  # the engine checks first; this is the backstop for any other caller
            mailbox = MailboxPool(self.db, self.settings, now).pick()
        # A retry reuses the message that failed: one message per campaign, business and step.
        message = self.db.scalar(select(OutreachMessage).where(
            OutreachMessage.campaign_id == campaign.id, OutreachMessage.business_id == business.id,
            OutreachMessage.step == step, OutreachMessage.status == MessageStatus.FAILED))
        if message is None:
            message = OutreachMessage(campaign_id=campaign.id, business_id=business.id, website_id=website.id,
                                      channel=channel, step=step, subject="", body="",
                                      tracking_token=secrets.token_urlsafe(24))
            self.db.add(message)
        message.recipient, message.status, message.scheduled_at, message.error = (
            recipient, MessageStatus.SCHEDULED, now, None)
        token = message.tracking_token
        self.db.flush()
        showcase = None
        claim_url = self._claim_url(message, website, now)
        if website.status != WebsiteStatus.PUBLISHED and not sms:
            from app.services.draft_prep import DraftPrep  # local: it imports this module's neighbours

            prep = DraftPrep(self.db, self.settings)
            showcase = {"claim_url": claim_url, "business_name": business.name,
                        **prep.image_urls(prep.for_website(website.id))}
        variables = {
            "brand": BRAND,
            "business_name": business.name,
            "city": business.city or "your area",
            "website_url": claim_url,
            "claim_url": claim_url,
            "unsubscribe_url": self._api(f"/public/outreach/unsubscribe/{token}"),
            "sender_name": self.settings.sender_name,
            "postal_address": self.settings.sender_postal_address,
            **pitch_variables(self.settings.free_ai_helper_enabled),
        }
        message.subject, message.body = render_message(subject, body, variables,
                                                       footer=FOREIGN_FOOTER if abroad else None)
        self._deliver(message, now, showcase, mailbox=mailbox)
        return message

    def _claim_url(self, message: OutreachMessage, website: Website, now: datetime) -> str:
        if website.status == WebsiteStatus.PUBLISHED:  # click-tracked; lands on the live site
            return self._api(f"/public/outreach/click/{message.tracking_token}")
        # A private draft: a fresh private claim link (A7); opening it records the click.
        from app.services.claim_link_service import ClaimLinkService  # local: it imports the claim service

        links = ClaimLinkService(self.db, self.settings, now=now)
        return links.start_url(links.issue(website, message_id=message.id)[1])

    def call_recipient(self, business: Business) -> str | None:
        """The number a dialer may be given, in E.164: any phone that is not on the do-not-contact list."""
        if self.suppressions.is_phone_suppressed(business.phone):
            return None
        return to_e164(business.phone)

    def push_call(self, campaign: OutreachCampaign, business: Business, website: Website, *, step: int,
                  script: str = "", score: int | None = None, reasons: list[Any] | None = None,
                  now: datetime | None = None) -> OutreachMessage | None:
        """Hand one business to the dialer for a call by its AI (or human) agents. Doesn't commit.

        The dialer decides whether and when the call happens. Returns None when there is no usable number;
        otherwise the message: sent (queued at the dialer), skipped (the dialer refused the number: its own
        do-not-call list, or an invalid number) or failed (the dialer could not be reached: retried)."""
        # An AI call needs the business's prior consent wherever European rules apply: checked here again,
        # whoever asks for the call.
        if not ContactPolicyService(self.db).permits(business, ContactChannel.AI_CALL).allowed:
            return None
        phone = self.call_recipient(business)
        if not phone or website.is_claimed:
            return None
        now = now or datetime.now(UTC)
        message = self.db.scalar(select(OutreachMessage).where(
            OutreachMessage.campaign_id == campaign.id, OutreachMessage.business_id == business.id,
            OutreachMessage.step == step, OutreachMessage.status == MessageStatus.FAILED))
        if message is None:
            # The token doubles as the dialer's lead code, which VICIdial limits to 20 characters.
            message = OutreachMessage(campaign_id=campaign.id, business_id=business.id, website_id=website.id,
                                      channel=OutreachChannel.VOICE, step=step, subject="", body="",
                                      tracking_token=f"c{secrets.token_urlsafe(14)}"[:20])
            self.db.add(message)
        message.recipient, message.status, message.scheduled_at, message.error = (
            phone.lstrip("+"), MessageStatus.SCHEDULED, now, None)
        self.db.flush()
        claim_url = self._claim_url(message, website, now)
        message.body = with_ai_disclosure(render_message("", script, {"brand": BRAND, "business_name": business.name,
                                                                      "city": business.city or "your area"})[1])
        country = country_or_home(business.country)
        zones = zones_for(country.code, business.province)  # the dialer gets one only when it is certain
        contact = DialerContact(
            external_ref=external_ref(business.id), company_name=business.name, lead_code=message.tracking_token,
            phone_e164=phone, score=score, timezone=zones[0] if len(zones) == 1 else None,
            calling_code=country.calling_code,
            dossier={"claimUrl": claim_url, "city": business.city, "industry": business.industry,
                     "country": country.code, "script": message.body,
                     "aiDisclosure": AI_DISCLOSURE.format(brand=BRAND).strip(),
                     "reasons": list(reasons or [])})
        try:
            status = providers.dialer.push_batch(f"gz:call:{message.id}:{message.attempts or 0}", campaign.name,
                                                 [contact])[0].status
        except Exception as exc:
            message.status = MessageStatus.FAILED
            message.error = str(exc)[:1000]
            message.attempts = (message.attempts or 0) + 1
            return message
        if status in (PushStatus.SUPPRESSED, PushStatus.INVALID):
            message.status, message.error = MessageStatus.SKIPPED, f"dialer: {status.value}"
            return message
        message.status, message.sent_at = MessageStatus.SENT, now
        record_event(self.db, EventType.OUTREACH_SENT, "outreach_message", message.id)
        ProspectService(self.db).record(
            business.id, ActivityType.NOTE, external_id=outreach_external_id(message.id, "call_queued"),
            occurred_at=now, create=False,
            data={"text": f"Queued for an AI call ({providers.dialer.name})", "lead_code": message.tracking_token})
        return message

    def _complete_finished_campaigns(self) -> None:
        pending = select(OutreachMessage.campaign_id).where(OutreachMessage.status == MessageStatus.SCHEDULED)
        self.db.execute(
            update(OutreachCampaign)
            .where(OutreachCampaign.status == CampaignStatus.ACTIVE, OutreachCampaign.id.not_in(pending),
                   OutreachCampaign.started_at.is_not(None))
            .values(status=CampaignStatus.COMPLETED)
        )

    # --- Tracking -------------------------------------------------------------------
    def _event(self, message: OutreachMessage, event_type: OutreachEventType) -> None:
        event = OutreachEvent(business_id=message.business_id, campaign_id=message.campaign_id,
                              message_id=message.id, channel=message.channel, event_type=event_type)
        self.db.add(event)
        ProspectService(self.db).record_outreach(event, message)  # the sales CRM timeline and stage

    def track_open(self, token: str) -> None:
        message = self.repo.message_by_token(token)
        if message:
            self._event(message, OutreachEventType.EMAIL_OPENED)
            self.db.commit()

    def track_click(self, token: str) -> str | None:
        """Record the click and return the destination website URL."""
        message = self.repo.message_by_token(token)
        if message is None or message.website_id is None:
            return None
        website = self.db.get(Website, message.website_id)
        self._event(message, OutreachEventType.LINK_CLICKED)
        self._event(message, OutreachEventType.WEBSITE_VISITED)
        self.db.commit()
        return website.url if website else None

    def unsubscribe(self, token: str) -> bool:
        message = self.repo.message_by_token(token)
        if message is None:
            return False
        self._opt_out(message)
        self.db.commit()
        return True

    def sms_opt_out(self, phone: str) -> bool:
        """A STOP reply: no more texts to this number. True when it was a number we know how to read."""
        number = normalize_phone(phone, self.settings.default_country_code)
        if number is None:
            return False
        message = self.db.scalar(select(OutreachMessage).where(
            OutreachMessage.channel == OutreachChannel.SMS, OutreachMessage.recipient == number)
            .order_by(OutreachMessage.scheduled_at.desc()).limit(1))
        if message is not None:
            self._opt_out(message)
        else:  # never texted by a playbook (a claim code, say): still honoured
            self.suppressions.add(SuppressionKind.PHONE, number, SuppressionReason.UNSUBSCRIBED, SYSTEM, commit=False)
        MessagePreferences(self.db, self.settings).stop_phone(number)  # texts from claimed businesses use it too
        self.db.commit()
        return True

    def _opt_out(self, message: OutreachMessage) -> None:
        kind = SuppressionKind.PHONE if message.channel is OutreachChannel.SMS else SuppressionKind.EMAIL
        # Always record the address itself, even if its domain is already suppressed: removing a domain
        # suppression later must not silently re-subscribe someone who unsubscribed personally.
        with contextlib.suppress(ValidationFailedError):  # not a valid address: the messages are still skipped
            self.suppressions.add(kind, message.recipient, SuppressionReason.UNSUBSCRIBED, SYSTEM, commit=False)
        self.db.execute(
            update(OutreachMessage)
            .where(OutreachMessage.recipient == message.recipient,
                   OutreachMessage.status == MessageStatus.SCHEDULED)
            .values(status=MessageStatus.SKIPPED, error="unsubscribed")
        )
        self._event(message, OutreachEventType.UNSUBSCRIBED)

    def stats(self, campaign: OutreachCampaign) -> CampaignStats:
        counts = dict(self.db.execute(
            select(OutreachEvent.event_type, func.count(func.distinct(OutreachEvent.business_id)))
            .where(OutreachEvent.campaign_id == campaign.id)
            .group_by(OutreachEvent.event_type)
        ).all())
        sent = self.db.scalar(select(func.count(OutreachMessage.id)).where(
            OutreachMessage.campaign_id == campaign.id, OutreachMessage.status == MessageStatus.SENT)) or 0
        return CampaignStats(
            campaign_id=campaign.id,
            outreach_sent=sent,
            opens=counts.get(OutreachEventType.EMAIL_OPENED, 0),
            clicks=counts.get(OutreachEventType.LINK_CLICKED, 0),
            claims=counts.get(OutreachEventType.CLAIM_STARTED, 0),
            conversions=counts.get(OutreachEventType.CLAIM_COMPLETED, 0),
            unsubscribes=counts.get(OutreachEventType.UNSUBSCRIBED, 0),
        )


def _showcase_html(subject: str, text_html: str, showcase: dict[str, str]) -> str:
    """The HTML part for a private draft: headline, the preview of their site (linked), the message, a button.
    Works with images blocked: the headline, alt text and button carry it."""
    url = html.escape(showcase["claim_url"], quote=True)
    name = html.escape(showcase.get("business_name", ""))
    pictures = ""
    if showcase.get("desktop"):
        phone = (f'<td width="120" valign="bottom" style="padding-left:12px"><a href="{url}"><img '
                 f'src="{html.escape(showcase["phone"], quote=True)}" width="120" alt="Your website on a phone" '
                 'style="display:block;width:120px;border:1px solid #e4e4e4;border-radius:12px"></a></td>'
                 if showcase.get("phone") else "")
        pictures = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:16px 0"><tr>'
                    f'<td valign="bottom"><a href="{url}"><img src="{html.escape(showcase["desktop"], quote=True)}" '
                    f'width="440" alt="Preview of the {name} website" style="display:block;width:100%;'
                    f'max-width:440px;border:1px solid #e4e4e4;border-radius:8px"></a></td>{phone}</tr></table>')
    button = (f'<p style="margin:20px 0"><a href="{url}" style="display:inline-block;background:#1f6be0;color:#fff;'
              'padding:12px 20px;border-radius:8px;text-decoration:none;font-family:sans-serif;font-weight:600">'
              'See and claim your website</a></p>')
    return (f'<div style="max-width:600px;font-family:sans-serif;color:#111">'
            f'<h1 style="font-size:20px;margin:0 0 4px">{html.escape(subject)}</h1>{pictures}{button}'
            f'{text_html}</div>')
