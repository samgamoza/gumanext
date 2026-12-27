"""GumaChat on the home page: answers business owners who are looking around, and passes them to a person on request.

It reuses the site assistant's agent (BM25 retrieval, optionally phrased by the model under the same grounding
guardrails) with the facts in `domains/sales/gumachat.py` and the plan catalogue. With AI off it answers with the
matching fact as written.

Nothing is stored: a visitor here belongs to no business, so the page sends the last few turns back with each
question. Those turns come from the browser, so they are treated as what the visitor says, never as facts. When the
visitor asks for a person and leaves a number or an email, the team is emailed, and the reply says so only if that
email was accepted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.agents import registry
from app.agents.chat_agent import ChatAgent
from app.core.config import Settings
from app.core.exceptions import RateLimitedError
from app.core.rate_limit import get_rate_limiter
from app.domains.chatbot.guardrails import clean_message, extract_contact
from app.domains.chatbot.knowledge import KnowledgeItem
from app.domains.claims.assistant import wants_person
from app.domains.geo.countries import HOME_COUNTRY
from app.domains.sales import gumachat as facts
from app.services import staff_alerts
from app.services.pricing_service import PricingService

DAY = 24 * 3600


@dataclass(frozen=True)
class GumaChatReply:
    reply: str
    action: tuple[str, str] | None = None  # (label, link): the next step to offer as a button
    ask_contact: bool = False  # waiting for a name and a number or email
    passed_on: bool = False  # the team has been emailed


# Where a visitor to our own page may be typing a number from. Nobody has told us their country.
PHONE_COUNTRIES = (HOME_COUNTRY, "US", "GB", "AU", "NZ", "IE")


class GumaChatService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def ask(self, message: str, history: list[tuple[str, str]], visitor: str, person: bool = False) -> GumaChatReply:
        """`person`: the visitor pressed "Talk to a person", or was just asked for their details."""
        text = clean_message(message)
        said = [t for role, t in history if role == "user"]
        taglish = facts.speaks_taglish(text)
        contact = extract_contact(text, *PHONE_COUNTRIES)
        reachable = bool(contact.get("email") or contact.get("phone"))
        person = person or wants_person(text)
        # "Maria Santos, 0917..." has no language of its own: carry on in the one they were using.
        theirs = taglish or facts.speaks_taglish(" ".join(said))
        if person and reachable:
            return self._pass_on(text, history, contact, visitor, theirs)
        if person and (not text or wants_person(text)):
            return GumaChatReply(facts.ASK_CONTACT.to(theirs), ask_contact=True)

        # Their own number or address is not part of the question ("juan@example.com" isn't asking for an example).
        question = re.sub("|".join(re.escape(contact[k]) for k in ("email", "phone") if k in contact), " ", text,
                          flags=re.IGNORECASE) if reachable else text
        known = {f.key: f for f in self._facts()}
        answer = self._agent().answer(
            business=facts.BRAND, question=question, history=history,
            knowledge=[KnowledgeItem(f.key, f.title, f.says.to(taglish)) for f in known.values()],
            search=facts.search_words(question, list(known.values())),
            greeting=facts.GREETING.to(taglish), handoff=facts.UNKNOWN.to(taglish), system_prompt=facts.SYSTEM_PROMPT)
        if answer.strategy == "handoff" and reachable:  # not a question: they left their details without being asked
            return self._pass_on(text, history, contact, visitor, theirs)
        action = known[answer.sources[0]].action if answer.sources else None
        return GumaChatReply(answer.text, facts.ACTIONS[action] if action else None)

    # --- Internals -----------------------------------------------------------------------------------
    def _facts(self) -> list[facts.Fact]:
        plans = [{"code": p.code.value, "name": p.name, "description": p.description, "currency": p.currency,
                  "price_monthly_cents": p.price_monthly_cents} for p in PricingService(self.db).catalog()]
        return [*facts.platform_facts(site_domain=self.settings.public_site_domain,
                                      free_helper=self.settings.free_ai_helper_enabled), *facts.plan_facts(plans)]

    def _agent(self) -> ChatAgent:
        """The usage ledger counts per business and there is none here, so the home page has its own daily ceiling, as
        large as one business's. Past it, it still answers, by lookup instead of the model."""
        if self.settings.ai_enabled:
            try:
                get_rate_limiter().check("gumachat-model", "all", self.settings.ai_daily_actions_per_business, DAY)
            except RateLimitedError:
                return ChatAgent(None, None)
        return registry.get_chat_agent(self.settings)

    def _pass_on(self, text: str, history: list[tuple[str, str]], contact: dict[str, str], visitor: str,
                 taglish: bool) -> GumaChatReply:
        get_rate_limiter().check("gumachat-person", visitor, 5)
        if staff_alerts.visitor_wants_person(self.db, self.settings, contact, [*history, ("user", text)]):
            return GumaChatReply(facts.PASSED_ON.to(taglish), passed_on=True)
        return GumaChatReply(facts.NOT_PASSED_ON.to(taglish), ask_contact=True)
