"""What a call's result does in GumaNext, whichever dialer or AI agent placed the call.

Results arrive three ways and all end in `apply`: VICIdial's Dispo Call URL, any dialer posting to
`/public/dialer/outcomes`, or the feed pulled from GumaDial (`sync`).

| outcome                  | effect                                                                            |
|--------------------------|-----------------------------------------------------------------------------------|
| CONNECTED_INTERESTED     | call on the timeline; stage "conversation"; an email they gave becomes a contact;  |
|                          | the playbook's `call_interested` steps send the claim link                         |
| CONNECTED_NOT_INTERESTED | call on the timeline; prospect lost, with a cooldown                               |
| NO_ANSWER / VOICEMAIL    | call on the timeline (the dialer owns retries)                                     |
| CALLBACK_REQUESTED       | call on the timeline; a task for a person at the callback time                     |
| WRONG_NUMBER             | call on the timeline; the stored phone contact is marked invalid                   |
| DO_NOT_CALL              | the number joins the do-not-contact list, which closes the prospect on every channel |

Applying the same event twice is a no-op (the event id is the activity's `external_id`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.domains.business_discovery.contacts import ContactKind, ContactObservation, ValueType, VerificationStatus
from app.domains.business_discovery.normalization import normalize_email, normalize_local_phone, phone_readings
from app.domains.compliance.contact_rules import ConsentSource, ContactChannel
from app.domains.dialer import CallOutcome, DialerEvent
from app.domains.outreach.suppression import SuppressionKind, SuppressionReason
from app.domains.sales import CONVERTED_STAGES, ActivitySource, ActivityType, ProspectStage, auto_advance
from app.models import Business, BusinessContact, IntegrationCursor, OutreachMessage, Prospect, ProspectTask
from app.services.contact_policy_service import ContactPolicyService
from app.services.contact_service import ContactService
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from app.services.support import SYSTEM
from app.services.suppression_service import SuppressionService

EXTERNAL_REF_PREFIX = "gz:business:"


class DialerOutcomes:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.prospects = ProspectService(db)

    # --- Finding the business ------------------------------------------------------------------------
    def _business(self, event: DialerEvent) -> Business | None:
        if event.lead_code:
            business_id = self.db.scalar(
                select(OutreachMessage.business_id).where(OutreachMessage.tracking_token == event.lead_code))
            if business_id:
                return self.db.get(Business, business_id)
        if event.external_ref and event.external_ref.startswith(EXTERNAL_REF_PREFIX):
            try:
                return self.db.get(Business, uuid.UUID(event.external_ref.removeprefix(EXTERNAL_REF_PREFIX)))
            except ValueError:
                return None
        if event.phone_e164:  # last resort, and only when exactly one prospect has this number
            found = self.db.scalars(select(Business).join(Prospect, Prospect.business_id == Business.id)
                                    .where(Business.phone.in_(phone_readings(
                                        event.phone_e164, self.settings.default_country_code))).limit(2)).all()
            return found[0] if len(found) == 1 else None
        return None

    # --- One result ----------------------------------------------------------------------------------
    def apply(self, event: DialerEvent) -> str:
        """Returns what happened: applied, duplicate, unknown_business or ignored. Doesn't commit."""
        if event.kind == "suppression.added":
            return self._suppress(event.phone_e164)
        business = self._business(event)
        if business is None:
            return "unknown_business"
        if event.kind == "contact.reviewed":
            if event.approved is not False:
                return "ignored"
            data: dict[str, Any] = {"text": "The dialer's supervisor declined this contact; it will not be called."}
            recorded = self.prospects.record(business.id, ActivityType.NOTE, source=ActivitySource.DIALER,
                                             external_id=f"dialer:{event.id}", occurred_at=event.occurred_at,
                                             data=data, create=False)
            return "applied" if recorded else "duplicate"

        data = {"outcome": event.outcome.value if event.outcome else None, "notes": (event.notes or "")[:2000],
                "owner_name": event.owner_name, "lead_code": event.lead_code,
                "callback_at": event.callback_at.isoformat() if event.callback_at else None}
        recorded = self.prospects.record(business.id, ActivityType.CALL, source=ActivitySource.DIALER,
                                         external_id=f"dialer:{event.id}", occurred_at=event.occurred_at,
                                         data={k: v for k, v in data.items() if v not in (None, "")})
        if recorded is None:
            return "duplicate"
        prospect = self.prospects.for_business(business.id)
        email = normalize_email(event.captured_email)
        if email:  # the strongest contact there is: the owner said it. It joins the email steps from here on
            ContactService(self.db).record(business, [ContactObservation(
                ContactKind.EMAIL, email, source="dialer", value_type=ValueType.USER_SUPPLIED,
                source_ref=event.id)])
        handler = {
            CallOutcome.INTERESTED: self._interested, CallOutcome.NOT_INTERESTED: self._not_interested,
            CallOutcome.CALLBACK_REQUESTED: self._callback, CallOutcome.WRONG_NUMBER: self._wrong_number,
            CallOutcome.DO_NOT_CALL: self._do_not_call,
        }.get(event.outcome) if event.outcome else None
        if handler is not None and prospect is not None:
            handler(prospect, business, event)
        self._consent(business, event)
        self.db.flush()
        self.prospects.rescore(business.id)
        return "applied"

    def _consent(self, business: Business, event: DialerEvent) -> None:
        """What the call put on record about consent (app.domains.compliance.contact_rules)."""
        policy = ContactPolicyService(self.db)
        evidence = f"Dialer event {event.id} at {event.occurred_at.isoformat()}: {(event.notes or '')[:300]}".strip()
        if event.outcome is CallOutcome.DO_NOT_CALL:
            policy.withdraw(business.id, SYSTEM, "asked on a call not to be contacted")
            return
        given: dict[ContactChannel, ConsentSource] = {}
        if event.outcome is CallOutcome.CALLBACK_REQUESTED:
            given[ContactChannel.HUMAN_CALL] = ConsentSource.CALLBACK_REQUEST  # a person calls back
        if event.outcome is CallOutcome.INTERESTED:  # they asked for the link: send it as promised
            given[ContactChannel.SMS] = ConsentSource.INTERESTED_ON_CALL
            if event.captured_email:
                given[ContactChannel.EMAIL] = ConsentSource.INTERESTED_ON_CALL
        for name in event.consented_channels:
            given[ContactChannel(name)] = ConsentSource.DIALER_RECORDED
        for channel, source in given.items():
            policy.record_consent(business, channel, source, SYSTEM, evidence=evidence, at=event.occurred_at)

    def _interested(self, prospect: Prospect, business: Business, event: DialerEvent) -> None:
        stage = auto_advance(prospect.stage, ProspectStage.CONVERSATION)
        if stage is not prospect.stage:
            prospect.stage, prospect.stage_changed_at = stage, event.occurred_at
        prospect.last_touch_at = event.occurred_at

    def _not_interested(self, prospect: Prospect, business: Business, event: DialerEvent) -> None:
        if prospect.stage in CONVERTED_STAGES or prospect.stage is ProspectStage.DO_NOT_CONTACT:
            return
        prospect.stage, prospect.stage_changed_at = ProspectStage.LOST, event.occurred_at
        prospect.lost_reason = "Not interested (call)"
        prospect.cooldown_until = event.occurred_at + timedelta(days=self.settings.call_not_interested_cooldown_days)

    def _callback(self, prospect: Prospect, business: Business, event: DialerEvent) -> None:
        self.db.add(ProspectTask(prospect_id=prospect.id, title=f"Call back {business.name}"[:200],
                                 due_at=event.callback_at or event.occurred_at,
                                 assignee_user_id=prospect.owner_user_id))

    def _wrong_number(self, prospect: Prospect, business: Business, event: DialerEvent) -> None:
        # `Business.phone` stays: it is the public number on their site. Only our stored contact is marked.
        for contact in self.db.scalars(select(BusinessContact).where(
                BusinessContact.business_id == business.id, BusinessContact.kind == ContactKind.PHONE,
                BusinessContact.value == business.phone)):
            contact.verification_status = VerificationStatus.INVALID

    def _do_not_call(self, prospect: Prospect, business: Business, event: DialerEvent) -> None:
        # VICIdial sends the number without its country code: it is one from the business's country.
        self._suppress(normalize_local_phone(event.phone_e164, business.country, self.settings.default_country_code)
                       or business.phone)

    def _suppress(self, phone: str | None) -> str:
        """A refusal on a call means the business, not just the number: reason `requested` blocks every channel."""
        try:
            _, created = SuppressionService(self.db).add(SuppressionKind.PHONE, phone or "",
                                                         SuppressionReason.REQUESTED, SYSTEM, commit=False)
        except ValidationFailedError:
            return "ignored"
        return "applied" if created else "duplicate"

    # --- Pulled feeds (GumaDial) ---------------------------------------------------------------------
    def sync(self, max_pages: int = 20) -> dict[str, int]:
        dialer = providers.dialer
        stats = {"applied": 0, "duplicate": 0, "unknown_business": 0, "ignored": 0}
        if not dialer.pulls_outcomes:
            return stats
        name = f"dialer:{dialer.name}"
        row = self.db.get(IntegrationCursor, name)
        if row is None:
            row = IntegrationCursor(name=name)
            self.db.add(row)
        for _ in range(max_pages):
            page = dialer.fetch_outcomes(row.cursor)
            for event in page.events:
                stats[self.apply(event)] += 1
            done = not page.events or page.next_cursor == row.cursor
            row.cursor, row.updated_at = page.next_cursor, datetime.now(UTC)
            self.db.commit()  # each page is kept: a failure later re-reads only what follows
            if done:
                break
        return stats


def run_sync_job(db: Session, settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    """Factory worker handler for JobKind.SYNC_DIALER."""
    return DialerOutcomes(db, settings).sync()
