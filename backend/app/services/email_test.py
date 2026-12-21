"""The English-market email test (founder/email-test-plan.md): its stop rules and its report.

The test is an ordinary playbook (`EMAIL_TEST_PLAYBOOK`) run by the outbound engine for businesses in the countries
named in `EMAIL_TEST_COUNTRIES`. This module answers two questions about it:

* **Is it healthy?** The plan says to stop at once when more than 2% of emails hard-bounce or more than 0.1% are
  marked as spam. `health()` measures both from what the mailboxes reported back (`OutreachMessage.feedback`, filled
  by bounce intake) and the engine sends nothing while it says no. The rules only apply once a minimum number of
  emails has gone out, so one early bounce does not stop a pilot.
* **Is it working?** `report()` counts, by step, country and business category, how many emails went out, bounced,
  were unsubscribed, were clicked, started or finished a claim, and were paid for: the numbers the plan's decision
  rule (go / change / stop) is read from.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domains.billing.enums import PaymentPurpose, PaymentStatus
from app.domains.outreach.enums import MessageStatus, OutreachEventType
from app.domains.sales.playbooks import EMAIL_TEST_PLAYBOOK
from app.models import (
    Business,
    Customer,
    OutreachEvent,
    OutreachMessage,
    Payment,
    Playbook,
    PlaybookEnrollment,
)
from app.services.mailboxes import MailboxPool

EMAIL_TEST_NAME: str = EMAIL_TEST_PLAYBOOK["name"]


@dataclass(frozen=True)
class Health:
    sent: int
    bounced: int
    complaints: int
    ok: bool
    reason: str | None = None

    @property
    def bounce_rate(self) -> float:
        return self.bounced / self.sent if self.sent else 0.0

    @property
    def complaint_rate(self) -> float:
        return self.complaints / self.sent if self.sent else 0.0


class EmailTest:
    def __init__(self, db: Session, settings: Settings, now: datetime | None = None) -> None:
        self.db = db
        self.settings = settings
        self.now = now

    def playbook(self) -> Playbook | None:
        return self.db.scalar(select(Playbook).where(Playbook.name == EMAIL_TEST_NAME))

    def campaign_id(self) -> Any:
        playbook = self.playbook()
        return playbook.campaign_id if playbook else None

    def enrolled_total(self) -> int:
        playbook = self.playbook()
        if playbook is None:
            return 0
        return self.db.scalar(select(func.count()).select_from(PlaybookEnrollment).where(
            PlaybookEnrollment.playbook_id == playbook.id)) or 0

    # --- Stop rules --------------------------------------------------------------------------------
    def health(self) -> Health:
        campaign_id = self.campaign_id()
        if campaign_id is None:
            return Health(0, 0, 0, True)
        rows = dict(self.db.execute(
            select(OutreachMessage.feedback, func.count()).where(
                OutreachMessage.campaign_id == campaign_id, OutreachMessage.status == MessageStatus.SENT)
            .group_by(OutreachMessage.feedback)).all())
        bounced, complaints = rows.get("bounced", 0), rows.get("complaint", 0)
        sent = sum(rows.values())
        s = self.settings
        if sent >= s.email_test_min_sample:
            if bounced / sent > s.email_test_max_bounce_rate:
                return Health(sent, bounced, complaints, False,
                              f"{bounced / sent:.1%} of emails bounced (limit {s.email_test_max_bounce_rate:.1%})")
            if complaints / sent > s.email_test_max_complaint_rate:
                return Health(sent, bounced, complaints, False,
                              f"{complaints / sent:.2%} of emails were marked as spam "
                              f"(limit {s.email_test_max_complaint_rate:.2%})")
        return Health(sent, bounced, complaints, True)

    # --- Report ------------------------------------------------------------------------------------
    def report(self) -> dict[str, Any]:
        playbook = self.playbook()
        health = self.health()
        base: dict[str, Any] = {
            "enabled": self.settings.email_test_enabled, "countries": sorted(self.settings.email_test_country_codes),
            "enrolled": self.enrolled_total(), "limit": self.settings.email_test_total_limit,
            "health": {"sent": health.sent, "bounced": health.bounced, "complaints": health.complaints,
                       "bounce_rate": round(health.bounce_rate, 4), "complaint_rate": round(health.complaint_rate, 4),
                       "ok": health.ok, "reason": health.reason},
            "mailboxes": [{"address": m.address, "cap": m.cap, "sent_today": m.sent_today}
                          for m in MailboxPool(self.db, self.settings, self.now).status()],
        }
        if playbook is None or playbook.campaign_id is None:
            return base | {"totals": _empty(), "by_step": [], "by_country": [], "by_category": []}
        campaign_id = playbook.campaign_id
        names = [s["key"] for s in playbook.steps]

        in_test = select(OutreachMessage.business_id).where(OutreachMessage.campaign_id == campaign_id)
        businesses = {b.id: b for b in self.db.scalars(select(Business).where(Business.id.in_(in_test)))}
        by_step: dict[str, dict[str, int]] = {name: _empty() for name in names}
        by_country: dict[str, dict[str, int]] = defaultdict(_empty)
        by_category: dict[str, dict[str, int]] = defaultdict(_empty)
        totals = _empty()

        def add(country: str, category: str, step: str | None, counter: str, n: int = 1) -> None:
            for table in (totals, by_country[country], by_category[category]):
                table[counter] += n
            if step is not None:
                by_step[step][counter] += n

        messages = self.db.execute(
            select(OutreachMessage.business_id, OutreachMessage.step, OutreachMessage.status,
                   OutreachMessage.feedback).where(OutreachMessage.campaign_id == campaign_id)).all()
        for business_id, step_index, status, feedback in messages:
            business = businesses.get(business_id)
            if business is None or status is not MessageStatus.SENT:
                continue
            country, category = business.country or "PH", business.industry or "other"
            step = names[step_index] if step_index < len(names) else None
            add(country, category, step, "sent")
            if feedback == "bounced":
                add(country, category, step, "bounced")
            elif feedback == "complaint":
                add(country, category, step, "complaints")

        # One count per business, whichever email it came from.
        seen: set[tuple[str, Any]] = set()
        wanted = {OutreachEventType.UNSUBSCRIBED: "unsubscribed", OutreachEventType.LINK_CLICKED: "clicked",
                  OutreachEventType.CLAIM_STARTED: "claims_started",
                  OutreachEventType.CLAIM_COMPLETED: "claims_completed"}
        for business_id, event_type in self.db.execute(
                select(OutreachEvent.business_id, OutreachEvent.event_type).where(
                    OutreachEvent.campaign_id == campaign_id, OutreachEvent.event_type.in_(wanted)).distinct()).all():
            business = businesses.get(business_id)
            if business is not None and (wanted[event_type], business_id) not in seen:
                seen.add((wanted[event_type], business_id))
                add(business.country or "PH", business.industry or "other", None, wanted[event_type])
        paid = self.db.scalars(
            select(Customer.business_id).join(Payment, Payment.customer_id == Customer.id).where(
                Customer.business_id.in_(businesses), Payment.status == PaymentStatus.PAID,
                Payment.purpose == PaymentPurpose.UPGRADE).distinct()).all()
        for business_id in paid:
            business = businesses[business_id]
            add(business.country or "PH", business.industry or "other", None, "paid")

        return base | {
            "totals": totals,
            "by_step": [{"step": name, **by_step[name]} for name in names],
            "by_country": [{"country": c, **v} for c, v in sorted(by_country.items())],
            "by_category": [{"category": c, **v}
                            for c, v in sorted(by_category.items(), key=lambda kv: -kv[1]["sent"])],
        }


def _empty() -> dict[str, int]:
    return dict.fromkeys(("sent", "bounced", "complaints", "unsubscribed", "clicked", "claims_started",
                          "claims_completed", "paid"), 0)
