"""Unauthenticated endpoints called from generated sites, the claim page and outreach emails."""

from __future__ import annotations

import contextlib
import hmac
import json
from datetime import UTC, datetime
from datetime import date as date_type
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Form, Header, Query, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field, ValidationError

from app.api.deps import AppSettings, DbSession, actor_for, client_ip
from app.api.v1.endpoints.claims import claimant_key, started
from app.core.brand import BRAND
from app.core.exceptions import AuthenticationError, NotFoundError, ValidationFailedError
from app.core.rate_limit import get_rate_limiter
from app.domains.audit.actions import AuditAction
from app.domains.business_discovery.normalization import normalize_email
from app.domains.dialer import CallOutcome, DialerEvent
from app.domains.sales import ActivitySource, ActivityType
from app.domains.sales.playbooks import PH_TIME
from app.domains.website_factory.enums import WebsiteStatus
from app.models import ProspectTask
from app.repositories.repositories import WebsiteRepository
from app.schemas.analytics import PrivateLinkSent, PublicSiteInfo, SiteEventIn
from app.schemas.claim import ClaimStarted, RemovalRequest
from app.schemas.engagement import BookingRequest, BookingResult, ChatIn, ChatOut, Reschedule, Slot
from app.schemas.gumachat import GumaChatAction, GumaChatIn, GumaChatOut
from app.schemas.site_request import REQUESTABLE_COUNTRIES, RequestCountry, SiteRequest, SiteRequestAccepted
from app.schemas.start import AssistantIn, AssistantOut, StartClaim, StartDetailsUpdate, StartInfo
from app.services.analytics_service import AnalyticsService
from app.services.booking_service import BookingService
from app.services.chatbot_service import ChatbotService
from app.services.claim_assistant_service import ClaimAssistantService
from app.services.claim_link_service import ClaimLinkService
from app.services.claim_service import CLAIMABLE_DRAFT_STATES, ClaimService
from app.services.customer_service import BillingService
from app.services.dialer_outcomes import DialerOutcomes
from app.services.dialers import vicidial_outcome
from app.services.draft_prep import DraftPrep
from app.services.gumachat_service import GumaChatService
from app.services.message_preferences import MessagePreferences
from app.services.outreach_service import OutreachService
from app.services.payment_gateways import PaymentGatewayError
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.services.site_request_service import SiteRequestService
from app.services.support import audit

router = APIRouter(prefix="/public", tags=["Public"])

# 1x1 transparent GIF
PIXEL = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    return f"{local[0]}{'*' * max(1, len(local) - 1)}@{domain}"


def _mask_phone(phone: str | None) -> str | None:
    return f"{'*' * max(0, len(phone) - 4)}{phone[-4:]}" if phone else None


@router.get("/features", summary="What a claimed free site gets today, so public pages promise only that")
def public_features(settings: AppSettings) -> dict[str, bool]:
    """`free_ai_helper`: the website assistant is switched on at claim. Pages that say a free site answers its
    customers may only say it while this is true."""
    return {"free_ai_helper": settings.free_ai_helper_enabled}


@router.post("/gumachat", response_model=GumaChatOut, summary="Ask GumaChat (AI) on the home page, or ask for a person")
def gumachat(body: GumaChatIn, request: Request, db: DbSession, settings: AppSettings) -> GumaChatOut:
    visitor = client_ip(request) or "unknown"
    get_rate_limiter().check("gumachat", visitor, 60)
    reply = GumaChatService(db, settings).ask(body.message, [(t.role, t.text) for t in body.history], visitor,
                                              person=body.person)
    action = GumaChatAction(label=reply.action[0], href=reply.action[1]) if reply.action else None
    return GumaChatOut(reply=reply.reply, action=action, ask_contact=reply.ask_contact, passed_on=reply.passed_on)


@router.get("/sites/{subdomain}", response_model=PublicSiteInfo, summary="Site info for the claim page")
def site_info(subdomain: str, db: DbSession, settings: AppSettings) -> PublicSiteInfo:
    website = WebsiteRepository(db).by_subdomain(subdomain)
    private = website is not None and website.status in CLAIMABLE_DRAFT_STATES and not website.is_claimed
    if website is None or not (website.status == WebsiteStatus.PUBLISHED or private):
        raise NotFoundError("Site not found")
    b = website.business
    if private:
        # A draft has no public address and is never shown here. All the lookup offers is to send its private
        # link to the contact on record, so it names only where that link would go.
        channel = ClaimLinkService(db, settings).link_channel(b)
        return PublicSiteInfo(
            subdomain=website.subdomain, business_name=b.name, industry=b.industry, city=b.city,
            province=b.province, url=None, is_claimed=False, is_private=True, link_channel=channel,
            masked_email=_mask_email(b.email) if channel == "email" else None,
            masked_phone=_mask_phone(b.phone) if channel == "sms" else None,
        )
    return PublicSiteInfo(
        subdomain=website.subdomain, business_name=b.name, industry=b.industry, city=b.city,
        province=b.province, url=website.url, is_claimed=website.is_claimed,
        masked_email=_mask_email(b.email), masked_phone=_mask_phone(b.phone),
    )


@router.post("/sites/{subdomain}/private-link", response_model=PrivateLinkSent,
             summary="Send an unclaimed draft's private link to the contact on record")
def send_private_link(subdomain: str, request: Request, db: DbSession, settings: AppSettings) -> PrivateLinkSent:
    """For an owner who lost the message, or typed their address into "Find my website". The link goes only to
    the business's own number or email. Limited per website and per visitor, so it cannot be used to pester."""
    limiter = get_rate_limiter()
    limiter.check("private-link-ip", client_ip(request) or "unknown", 10)
    website = WebsiteRepository(db).by_subdomain(subdomain)
    if website is None:
        raise NotFoundError("Site not found")
    limiter.check("private-link-site", subdomain, 3)
    channel, sent_to = ClaimLinkService(db, settings).send_private_link(website)
    db.commit()
    return PrivateLinkSent(channel=channel, sent_to=sent_to)


@router.post("/sites/{subdomain}/events", status_code=status.HTTP_204_NO_CONTENT,
             summary="Analytics beacon (accepts text/plain JSON from navigator.sendBeacon)")
async def site_event(subdomain: str, request: Request, db: DbSession, settings: AppSettings) -> Response:
    ip = client_ip(request)
    get_rate_limiter().check("site-event", f"{ip}:{subdomain}", 300)
    try:
        event = SiteEventIn.model_validate(json.loads((await request.body())[:4096] or b"{}"))
    except (ValueError, ValidationError) as exc:
        raise ValidationFailedError("Invalid event payload") from exc
    AnalyticsService(db, settings).record_site_event(subdomain, event, ip, request.headers.get("user-agent"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sites/{subdomain}/contact", summary="Contact form submission from a generated site")
def contact(
    subdomain: str,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    name: Annotated[str, Form(min_length=1, max_length=200)],
    message: Annotated[str, Form(min_length=1, max_length=2000)],
    email: Annotated[str | None, Form(max_length=320)] = None,
    phone: Annotated[str | None, Form(max_length=32)] = None,
    website: Annotated[str | None, Form()] = None,  # honeypot
) -> Response:
    ip = client_ip(request)
    get_rate_limiter().check("contact", ip or "unknown", 10)
    wants_json = "application/json" in request.headers.get("accept", "")
    if website:  # bot filled the hidden field: pretend success, store nothing
        return JSONResponse({"ok": True}) if wants_json else HTMLResponse("Thank you!")
    site = AnalyticsService(db, settings).record_lead(subdomain, name, normalize_email(email), phone,
                                                      message, ip)
    if wants_json:
        return JSONResponse({"ok": True})
    return RedirectResponse(f"{(site.url or '').rstrip('/')}/contact/?sent=1", status_code=303)


@router.get("/outreach/open/{token}.gif", include_in_schema=False)
def outreach_open(token: str, db: DbSession, settings: AppSettings) -> Response:
    OutreachService(db, settings).track_open(token)
    return Response(content=PIXEL, media_type="image/gif", headers={"Cache-Control": "no-store"})


@router.get("/outreach/click/{token}", include_in_schema=False)
def outreach_click(token: str, db: DbSession, settings: AppSettings) -> Response:
    url = OutreachService(db, settings).track_click(token)
    return RedirectResponse(url or settings.frontend_url, status_code=302)


# --- A7: private claim links (owner-triggered publishing) -----------------------------------------
# The token is the only credential: keep it out of referrers, caches and search engines.
PRIVATE_HEADERS = {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer",
                   "Cache-Control": "private, no-store"}


@router.get("/start/{token}", response_model=StartInfo, summary="Open a private claim link (records the click)")
def start_open(token: str, request: Request, response: Response, db: DbSession, settings: AppSettings) -> StartInfo:
    get_rate_limiter().check("start", client_ip(request) or "unknown", 120)
    response.headers.update(PRIVATE_HEADERS)
    return ClaimLinkService(db, settings).open(token)


@router.post("/start/{token}/new-link", response_model=PrivateLinkSent,
             summary="Replace an expired private link, sent to the contact on record")
def start_new_link(token: str, request: Request, db: DbSession, settings: AppSettings) -> PrivateLinkSent:
    """Shares its limits with "Find my website": together they send at most three links an hour per website."""
    limiter = get_rate_limiter()
    limiter.check("private-link-ip", client_ip(request) or "unknown", 10)
    service = ClaimLinkService(db, settings)
    website = service.website_of(token)
    limiter.check("private-link-site", website.subdomain, 3)
    channel, sent_to = service.send_private_link(website)
    db.commit()
    return PrivateLinkSent(channel=channel, sent_to=sent_to)


@router.get("/start/{token}/site/{path:path}", include_in_schema=False)
def start_preview(token: str, path: str, request: Request, db: DbSession, settings: AppSettings) -> Response:
    get_rate_limiter().check("start-preview", client_ip(request) or "unknown", 600)
    data, media_type = ClaimLinkService(db, settings).preview_file(token, path)
    # Shown in a frame on the claim page (frontend origin) only.
    frontend = urlsplit(settings.frontend_url)
    framer = f"{frontend.scheme}://{frontend.netloc}"
    return Response(content=data, media_type=media_type,
                    headers={**PRIVATE_HEADERS, "Content-Security-Policy": f"frame-ancestors {framer}"})


@router.patch("/start/{token}/details", response_model=StartInfo, summary="Save the owner's answers to the draft")
def start_details(token: str, body: StartDetailsUpdate, request: Request, response: Response, db: DbSession,
                  settings: AppSettings) -> StartInfo:
    get_rate_limiter().check("start-details", client_ip(request) or "unknown", 60)
    response.headers.update(PRIVATE_HEADERS)
    return ClaimLinkService(db, settings).save_details(token, body, actor_for(request))


@router.post("/start/{token}/assistant", response_model=AssistantOut,
             summary="Ask the claim assistant (AI) a question, or ask for a person")
def start_assistant(token: str, body: AssistantIn, request: Request, response: Response, db: DbSession,
                    settings: AppSettings) -> AssistantOut:
    get_rate_limiter().check("start-assistant", client_ip(request) or "unknown", 60)
    response.headers.update(PRIVATE_HEADERS)
    reply = ClaimAssistantService(db, settings).ask(token, body.session_token, body.message, client_ip(request),
                                                    request_person=body.request_person)
    return AssistantOut(session_token=reply.session_token, reply=reply.reply, strategy=reply.strategy,
                        handed_off=reply.handed_off)


@router.post("/start/{token}/claim", response_model=ClaimStarted, status_code=status.HTTP_201_CREATED,
             summary="Claim the draft from its private link (publishes at claim once verified)")
def start_claim(token: str, body: StartClaim, request: Request, db: DbSession, settings: AppSettings) -> ClaimStarted:
    if body.website:  # honeypot
        raise ValidationFailedError("Invalid submission")
    limiter = get_rate_limiter()
    limiter.check("claim-ip", client_ip(request) or "unknown", settings.claim_rate_limit_per_hour)
    limiter.check("claim-email", claimant_key(body.claimant_email, body.claimant_phone),
                  settings.claim_rate_limit_per_hour)
    claim = ClaimLinkService(db, settings).claim(token, body, actor_for(request))
    return started(ClaimService(db, settings), claim)


@router.post("/sites/{subdomain}/removal-request", status_code=status.HTTP_202_ACCEPTED,
             summary="Ask for a published, unclaimed website to be taken down")
def removal_request(subdomain: str, body: RemovalRequest, request: Request, db: DbSession,
                    settings: AppSettings) -> dict:
    """Leaving has to be as easy as claiming: anyone can ask, and a person on our team handles it."""
    if body.website:  # honeypot
        raise ValidationFailedError("Invalid submission")
    get_rate_limiter().check("removal-ip", client_ip(request) or "unknown", 5)
    website = WebsiteRepository(db).by_subdomain(subdomain)
    if website is None or website.status != WebsiteStatus.PUBLISHED or website.is_claimed:
        raise NotFoundError("Website not found")
    prospects = ProspectService(db)
    prospects.record(website.business_id, ActivityType.NOTE, source=ActivitySource.SYSTEM,
                     data={"text": f"Removal requested by {body.name} ({body.contact})", "reason": body.reason})
    prospect = prospects.for_business(website.business_id)
    db.add(ProspectTask(prospect_id=prospect.id, title=f"Take down {subdomain}: asked by {body.name}"[:200],
                        due_at=datetime.now(UTC), assignee_user_id=prospect.owner_user_id))
    audit(db, actor_for(request), AuditAction.BUSINESS_UPDATED, "website", website.id,
          {"removal_requested_by": body.name, "contact": body.contact})
    db.commit()
    return {"received": True}


# --- Self-serve onboarding: an owner asks for a website -------------------------------------------
@router.get("/countries", response_model=list[RequestCountry], summary="Countries an owner can ask for a website in")
def request_countries() -> list[RequestCountry]:
    return [RequestCountry(code=c.code, name=c.name)
            for c in sorted(REQUESTABLE_COUNTRIES.values(), key=lambda c: c.name)]


@router.post("/site-requests", response_model=SiteRequestAccepted, status_code=status.HTTP_202_ACCEPTED,
             summary="Ask for a website (emails a private claim link to the owner)")
def site_request(body: SiteRequest, request: Request, db: DbSession, settings: AppSettings) -> SiteRequestAccepted:
    if body.website:  # honeypot
        raise ValidationFailedError("Invalid submission")
    limiter = get_rate_limiter()
    limiter.check("site-request-ip", client_ip(request) or "unknown", 5)
    limiter.check("site-request-email", body.owner_email.lower(), 3)
    return SiteRequestAccepted(message=SiteRequestService(db, settings).request(body, actor_for(request)))


@router.get("/previews/{token}/{kind}", include_in_schema=False)
def draft_preview_image(token: str, kind: str, db: DbSession, settings: AppSettings) -> Response:
    """Preview image of a draft in an outreach email (A7b). Unguessable name; never indexed."""
    data, media_type = DraftPrep(db, settings).image(token, kind)
    return Response(content=data, media_type=media_type,
                    headers={"X-Robots-Tag": "noindex", "Cache-Control": "public, max-age=86400"})


@router.get("/outreach/unsubscribe/{token}", response_class=HTMLResponse, include_in_schema=False)
def outreach_unsubscribe(token: str, db: DbSession, settings: AppSettings) -> HTMLResponse:
    ok = OutreachService(db, settings).unsubscribe(token)
    text = "You have been unsubscribed and will not receive further emails." if ok else "Link not recognized."
    return HTMLResponse(f"<!doctype html><title>{BRAND}</title><p style='font-family:sans-serif'>{text}</p>")


@router.post("/outreach/unsubscribe/{token}", include_in_schema=False)
def outreach_unsubscribe_one_click(token: str, db: DbSession, settings: AppSettings) -> dict:
    """RFC 8058 one-click unsubscribe: the mail program POSTs here when the person presses its own button."""
    if not OutreachService(db, settings).unsubscribe(token):
        raise NotFoundError("Link not recognized")
    return {"unsubscribed": True}


STOP_WORDS = frozenset({"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "OPTOUT"})


class InboundSms(BaseModel):
    sender: str = Field(alias="from", max_length=32)
    text: str = Field(default="", max_length=2000)


@router.post("/outreach/sms/inbound", summary="A reply to one of our texts, forwarded by the SMS gateway")
def outreach_sms_inbound(body: InboundSms, db: DbSession, settings: AppSettings,
                         token: Annotated[str | None, Header(alias="X-Sms-Gateway-Token")] = None) -> dict:
    """STOP (or UNSUBSCRIBE, CANCEL, END, QUIT) opts the number out of every further text. Other replies are
    acknowledged and ignored."""
    if not settings.sms_inbound_token:
        raise NotFoundError("Not found")
    if not token or not hmac.compare_digest(token, settings.sms_inbound_token):
        raise AuthenticationError("Invalid SMS gateway token")
    words = body.text.strip().upper().split()
    opted_out = bool(words) and words[0].strip(".!") in STOP_WORDS \
        and OutreachService(db, settings).sms_opt_out(body.sender)
    return {"opted_out": opted_out}


# --- Payments ----------------------------------------------------------------------------------
@router.post("/payments/paymongo/webhook", include_in_schema=False)
async def paymongo_webhook(request: Request, db: DbSession, settings: AppSettings) -> dict:
    """PayMongo announces a paid checkout here. The signature is checked against the raw body; anything that
    is not a paid checkout is acknowledged and ignored, so PayMongo does not keep retrying it."""
    gateway = providers.payments
    if gateway is None or gateway.name != "paymongo":
        raise NotFoundError("Not found")
    try:
        paid = gateway.webhook_paid(await request.body(), request.headers.get("Paymongo-Signature"))
    except PaymentGatewayError as exc:
        raise AuthenticationError(str(exc)) from exc
    return {"result": BillingService(db, settings).apply_paid(paid) if paid else "ignored"}


# --- Call results from a dialer (AI call agents) -----------------------------------------------
class CallResult(BaseModel):
    """One finished call, from any dialer or AI calling service. Identify the business by `lead_code` (what
    we gave the dialer), `external_ref` ("gz:business:<id>") or, failing those, `phone`."""

    event_id: str = Field(min_length=1, max_length=120)  # the same id twice is applied once
    outcome: CallOutcome
    lead_code: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=4000)
    captured_email: str | None = Field(default=None, max_length=320)
    owner_name: str | None = Field(default=None, max_length=200)
    callback_at: datetime | None = None
    occurred_at: datetime | None = None
    consented_channels: list[Literal["email", "sms", "human_call", "ai_call"]] = Field(
        default_factory=list, max_length=4,
        description="channels the person explicitly agreed to on this call, as the agent recorded it")


def _dialer_token(settings: AppSettings, presented: str | None) -> None:
    if not settings.dialer_inbound_token:
        raise NotFoundError("Not found")
    if not presented or not hmac.compare_digest(presented, settings.dialer_inbound_token):
        raise AuthenticationError("Invalid dialer token")


@router.post("/dialer/outcomes", summary="A dialer or AI call agent reports how a call ended")
def dialer_outcome(body: CallResult, db: DbSession, settings: AppSettings,
                   token: Annotated[str | None, Header(alias="X-Dialer-Token")] = None) -> dict:
    _dialer_token(settings, token)
    result = DialerOutcomes(db, settings).apply(DialerEvent(
        id=f"{providers.dialer.name}:{body.event_id}", kind="disposition.recorded", external_ref=body.external_ref,
        lead_code=body.lead_code, occurred_at=body.occurred_at or datetime.now(UTC), outcome=body.outcome,
        notes=body.notes, captured_email=body.captured_email, owner_name=body.owner_name,
        callback_at=body.callback_at, phone_e164=body.phone, consented_channels=tuple(body.consented_channels)))
    db.commit()
    return {"result": result}


@router.get("/dialer/vicidial", response_class=PlainTextResponse, include_in_schema=False)
def vicidial_dispo(db: DbSession, settings: AppSettings,
                   token: str = Query(default="", max_length=200),
                   dispo: str = Query(default="", max_length=20),
                   vendor_lead_code: str = Query(default="", max_length=64),
                   phone_number: str = Query(default="", max_length=32),
                   lead_id: str = Query(default="", max_length=32),
                   call_id: str = Query(default="", max_length=64),
                   call_notes: str = Query(default="", max_length=4000),
                   callback_datetime: str = Query(default="", max_length=32),
                   email: str = Query(default="", max_length=320)) -> str:
    """VICIdial's Dispo Call URL lands here (a GET with the campaign's `--A--field--B--` values filled in). A
    status we don't know is logged as a call with no further effect."""
    _dialer_token(settings, token)
    callback = None
    with contextlib.suppress(ValueError):
        callback = datetime.fromisoformat(callback_datetime.replace("+", " ").strip()) if callback_datetime else None
    if callback is not None and callback.tzinfo is None:
        callback = callback.replace(tzinfo=PH_TIME)  # VICIdial reports the agent's local time
    status = dispo.strip().upper()
    result = DialerOutcomes(db, settings).apply(DialerEvent(
        id=f"vicidial:{call_id or lead_id or vendor_lead_code}:{status}", kind="disposition.recorded",
        external_ref=None, lead_code=vendor_lead_code or None, occurred_at=datetime.now(UTC),
        outcome=vicidial_outcome(status, settings.vicidial_status_map),
        notes=f"[{status}] {call_notes}".strip(), captured_email=email or None, callback_at=callback,
        phone_e164=f"{settings.default_country_code}{phone_number}" if phone_number else None))
    db.commit()
    return result


# --- Phase 3: booking + chat (called by the widgets on generated sites) -----------------------
@router.get("/sites/{subdomain}/booking", summary="Bookable services for the booking widget")
def booking_info(subdomain: str, db: DbSession, settings: AppSettings) -> dict:
    return BookingService(db, settings).public_info(subdomain)


@router.get("/sites/{subdomain}/booking/slots", response_model=list[Slot])
def booking_slots(subdomain: str, db: DbSession, settings: AppSettings, date: date_type,
                  service: str = Query(max_length=120)) -> list[Slot]:
    service_obj = BookingService(db, settings)
    slots = service_obj.slots(subdomain, date, service)
    return [Slot.at(s) for s in slots]


@router.post("/sites/{subdomain}/booking", response_model=BookingResult, status_code=status.HTTP_201_CREATED)
def book(subdomain: str, body: BookingRequest, request: Request, db: DbSession, settings: AppSettings) -> BookingResult:
    if body.website:  # honeypot
        raise ValidationFailedError("Invalid submission")
    if not (body.email or body.phone):
        raise ValidationFailedError("Please provide an email address or phone number")
    get_rate_limiter().check("booking", client_ip(request) or "unknown", 10)
    appt, _token = BookingService(db, settings).book(subdomain, body.model_dump())
    sent = " We've emailed you the details." if appt.customer_email else ""
    message = (f"You're booked!{sent}" if appt.status == "confirmed"
               else f"Request sent. It isn't confirmed until the business approves it.{sent}")
    return BookingResult(appointment_id=appt.id, status=appt.status, starts_at=appt.starts_at, message=message)


@router.get("/booking/{token}", summary="Booking details for the manage link")
def booking_details(token: str, db: DbSession, settings: AppSettings) -> dict:
    service = BookingService(db, settings)
    return service.summary(service.by_token(token))


@router.post("/booking/{token}/cancel", summary="Cancel a booking via its manage link")
def booking_cancel(token: str, request: Request, db: DbSession, settings: AppSettings) -> dict:
    get_rate_limiter().check("booking-cancel", client_ip(request) or "unknown", 20)
    service = BookingService(db, settings)
    return service.summary(service.cancel_by_token(token))


@router.get("/booking/{token}/slots", response_model=list[Slot], summary="Free times to move this booking to")
def booking_move_slots(token: str, date: date_type, db: DbSession, settings: AppSettings) -> list[Slot]:
    service = BookingService(db, settings)
    return [Slot.at(s) for s in service.move_slots(service.by_token(token), date)]


@router.post("/booking/{token}/reschedule", summary="Move a booking via its manage link")
def booking_reschedule(token: str, body: Reschedule, request: Request, db: DbSession, settings: AppSettings) -> dict:
    get_rate_limiter().check("booking-move", client_ip(request) or "unknown", 10)
    service = BookingService(db, settings)
    return service.summary(service.reschedule(service.by_token(token), body.start, by_owner=False))


# --- Automatic messages from a claimed business: stop and resume, from the link in every one of them ---------------
@router.get("/messages/{token}", summary="Whose automatic messages this link is about, and whether they are stopped")
def message_preferences(token: str, db: DbSession, settings: AppSettings) -> dict:
    service = MessagePreferences(db, settings)
    return service.describe(service.by_token(token))


@router.post("/messages/{token}/{action}", summary="Stop or resume automatic messages (also RFC 8058 one-click)")
def set_message_preferences(token: str, action: Literal["stop", "resume"], db: DbSession,
                            settings: AppSettings) -> dict:
    service = MessagePreferences(db, settings)
    contact = service.by_token(token)
    (service.stop if action == "stop" else service.resume)(contact, "customer")
    db.commit()
    return service.describe(contact)


@router.post("/sites/{subdomain}/chat", response_model=ChatOut, summary="Website assistant (AI tier)")
def chat(subdomain: str, body: ChatIn, request: Request, db: DbSession, settings: AppSettings) -> ChatOut:
    get_rate_limiter().check("chat", f"{client_ip(request)}:{subdomain}", 60)
    reply = ChatbotService(db, settings).chat(subdomain, body.session_token, body.message, client_ip(request))
    return ChatOut(session_token=reply.session_token, reply=reply.reply, options=reply.options, link=reply.link)
