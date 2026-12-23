"""Who may be contacted, how, in which country: the rule every outbound channel checks before it acts.

A rule is kept per country, channel and kind of business (a company, or a sole trader, whom European law
protects as a person). It says the channel is allowed, needs the business's prior consent, or is blocked.

Four things are fixed in code rather than left to settings, because getting them wrong is unlawful:

* An automated or AI marketing call always needs prior consent in the EU/EEA, Switzerland and the UK (ePrivacy
  Directive art. 13(1), UK PECR reg. 19) and in Canada (CRTC automatic dialling rules). No rule can relax that.
  In the United States the only calls that can go without it are those to a confirmed business landline (47 CFR
  64.1200(a) covers mobiles, homes, and health and emergency lines). See `geo.countries.AiCalls`.
* Outside the Philippines, a rule nobody has reviewed counts as "needs consent". The suggested rules below are
  a starting point written without legal advice; staff confirm or change each one, after checking it with
  counsel, before it takes effect.
* A business whose kind is unknown is treated as a sole trader (the stricter case), again outside the Philippines.
* Marketing texts wait for a reviewed rule or consent in the Philippines too: the telecom regulator's circular on
  promotional messages (NTC Memorandum Circular 04-07-2009) appears to ask for written consent first.

For the other channels in the Philippines, with no rule recorded, the product's existing behaviour stands.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domains.geo.countries import AiCalls, Country, country_or_home


class ContactChannel(StrEnum):
    EMAIL = "email"
    SMS = "sms"
    HUMAN_CALL = "human_call"  # a person from the team calls
    AI_CALL = "ai_call"  # an AI agent calls: an automated call in law


class ContactSubject(StrEnum):
    COMPANY = "company"
    SOLE_TRADER = "sole_trader"  # a person trading in their own name (also partnerships of people)


class ContactRuleKind(StrEnum):
    ALLOWED = "allowed"  # allowed without consent; opt-outs and any listed register are still honoured
    CONSENT_REQUIRED = "consent_required"  # only after the business has said yes to this channel
    BLOCKED = "blocked"  # not used at all


class ConsentSource(StrEnum):
    CALLBACK_REQUEST = "callback_request"  # asked on a call to be called back
    INTERESTED_ON_CALL = "interested_on_call"  # asked on a call for the link by text or email
    DIALER_RECORDED = "dialer_recorded"  # the dialer's agent recorded explicit consent to this channel
    STAFF_RECORDED = "staff_recorded"  # recorded by staff, with what the business said or wrote
    INBOUND_REQUEST = "inbound_request"  # the business asked us first (form, email, call)


@dataclass(frozen=True)
class Suggested:
    rule: ContactRuleKind
    screening: str | None = None  # a register to screen numbers or addresses against first
    note: str = ""


A, C, B = ContactRuleKind.ALLOWED, ContactRuleKind.CONSENT_REQUIRED, ContactRuleKind.BLOCKED
E, S, H, AI = ContactChannel.EMAIL, ContactChannel.SMS, ContactChannel.HUMAN_CALL, ContactChannel.AI_CALL
CO, ST = ContactSubject.COMPANY, ContactSubject.SOLE_TRADER

# Starting points for the first campaign countries, from a general reading of each country's rules, NOT legal
# advice. They do nothing until a member of staff reviews them (and should be checked with counsel first).
SUGGESTED: dict[str, dict[tuple[ContactChannel, ContactSubject], Suggested]] = {
    "DE": {
        (E, CO): Suggested(C, note="UWG §7: marketing email needs prior express consent, also between businesses."),
        (E, ST): Suggested(C, note="UWG §7: prior express consent."),
        (S, CO): Suggested(C, note="UWG §7: prior express consent."),
        (S, ST): Suggested(C, note="UWG §7: prior express consent."),
        (H, CO): Suggested(C, note="UWG §7: a call to a business needs at least its presumed consent, judged case "
                                   "by case; treat as consent required."),
        (H, ST): Suggested(C, note="UWG §7: a call to a consumer needs prior express consent."),
    },
    "BE": {
        (E, CO): Suggested(A, note="Generic company addresses (info@...) of legal persons: allowed with an opt-out "
                                   "in every message. Named people's addresses need consent."),
        (E, ST): Suggested(C, note="A sole trader is a natural person: prior consent."),
        (S, CO): Suggested(C), (S, ST): Suggested(C),
        (H, CO): Suggested(A, note="Live B2B calls allowed with an opt-out; honour objections at once."),
        (H, ST): Suggested(A, screening="Do Not Call Me (dncm.be)",
                           note="Screen against the Do Not Call Me register first."),
    },
    "NO": {
        (E, CO): Suggested(A, note="Markedsføringsloven §15 protects natural persons; company addresses allowed "
                                   "with an opt-out."),
        (E, ST): Suggested(C, note="A sole trader (ENK) is a natural person: prior consent."),
        (S, CO): Suggested(C), (S, ST): Suggested(C),
        (H, CO): Suggested(A, note="Live calls to businesses allowed; honour objections."),
        (H, ST): Suggested(A, screening="Reservasjonsregisteret (Brønnøysund)",
                           note="Screen against the reservation register first."),
    },
    "CH": {
        (E, CO): Suggested(C, note="UWG art. 3(1)(o): mass electronic advertising needs prior consent."),
        (E, ST): Suggested(C, note="UWG art. 3(1)(o)."),
        (S, CO): Suggested(C), (S, ST): Suggested(C),
        (H, CO): Suggested(A, screening="Directory entries marked with an asterisk (*)",
                           note="UWG art. 3(1)(u): no calls to numbers marked as not wanting advertising."),
        (H, ST): Suggested(A, screening="Directory entries marked with an asterisk (*)",
                           note="UWG art. 3(1)(u)."),
    },
}
SUGGESTED |= {
    "GB": {
        (E, CO): Suggested(A, note="PECR reg. 22 protects individual subscribers; companies may be emailed with an "
                                   "opt-out. Named people's addresses are still personal data."),
        (E, ST): Suggested(C, note="PECR reg. 22: sole traders and some partnerships count as individuals."),
        (S, CO): Suggested(C), (S, ST): Suggested(C, note="PECR reg. 22: prior consent."),
        (H, CO): Suggested(A, screening="Corporate Telephone Preference Service (CTPS)",
                           note="PECR reg. 21: live calls allowed unless the number is registered or has objected."),
        (H, ST): Suggested(A, screening="Telephone Preference Service (TPS) and CTPS", note="PECR reg. 21."),
        (AI, CO): Suggested(C, note="PECR reg. 19: automated calls need the subscriber's prior consent."),
        (AI, ST): Suggested(C, note="PECR reg. 19."),
    },
    "US": {
        (E, CO): Suggested(A, note="CAN-SPAM: allowed with a working opt-out, a postal address and an honest subject."),
        (E, ST): Suggested(A, note="CAN-SPAM: the same."),
        (S, CO): Suggested(C, note="TCPA: marketing texts need prior written consent."),
        (S, ST): Suggested(C, note="TCPA: prior written consent."),
        (H, CO): Suggested(A, note="Federal do-not-call rules protect homes. State laws vary: check each one."),
        (H, ST): Suggested(A, screening="National Do Not Call Registry", note="A home business may be on a home line."),
        (AI, CO): Suggested(A, note="47 CFR 64.1200(a): consent for mobiles, homes, and health and emergency lines. "
                                    "Allowed here means confirmed business landlines only. Several states are "
                                    "stricter: check each one first."),
        (AI, ST): Suggested(C, note="A sole trader's line may be a home line: prior written consent."),
    },
    "CA": {
        (E, CO): Suggested(C, note="CASL: consent, which may be implied for a business address published without a "
                                   "no-marketing notice when the message is relevant to that business."),
        (E, ST): Suggested(C, note="CASL: the same."),
        (S, CO): Suggested(C, note="CASL."), (S, ST): Suggested(C, note="CASL."),
        (H, CO): Suggested(A, note="Do-not-call rules don't cover calls to businesses; honour objections."),
        (H, ST): Suggested(A, screening="National Do Not Call List (DNCL)", note="A home line may be listed."),
        (AI, CO): Suggested(C, note="CRTC: a sales call by an automatic dialling-announcing device needs express "
                                    "consent for that number, with proof kept."),
        (AI, ST): Suggested(C, note="CRTC: express consent for that number, with proof kept."),
    },
    "AU": {
        (E, CO): Suggested(C, note="Spam Act 2003: consent, which may be inferred from a published business address "
                                   "when the message is relevant to that role."),
        (E, ST): Suggested(C, note="Spam Act 2003: the same."),
        (S, CO): Suggested(C, note="Spam Act 2003."), (S, ST): Suggested(C, note="Spam Act 2003."),
        (H, CO): Suggested(A, note="Business numbers generally can't be on the register. The telemarketing industry "
                                   "standard still sets hours, caller ID and when to end a call."),
        (H, ST): Suggested(A, screening="Do Not Call Register", note="A number used mostly at home may be listed."),
        (AI, CO): Suggested(C, note="No rule specific to AI voices was found. Ask a lawyer before allowing it."),
        (AI, ST): Suggested(C, note="No rule specific to AI voices was found. Ask a lawyer before allowing it."),
    },
    "NZ": {
        (E, CO): Suggested(C, note="Unsolicited Electronic Messages Act 2007: consent, which may be deemed for a "
                                   "published business address when the message is relevant to that role."),
        (E, ST): Suggested(C, note="Unsolicited Electronic Messages Act 2007: the same."),
        (S, CO): Suggested(C, note="Unsolicited Electronic Messages Act 2007."),
        (S, ST): Suggested(C, note="Unsolicited Electronic Messages Act 2007."),
        (H, CO): Suggested(A, note="The Act above doesn't cover phone calls. The Fair Trading Act does: be truthful."),
        (H, ST): Suggested(A, screening="Marketing Association Do Not Call list", note="A home number may be listed."),
        (AI, CO): Suggested(C, note="No rule specific to AI voices was found. Ask a lawyer before allowing it."),
        (AI, ST): Suggested(C, note="No rule specific to AI voices was found. Ask a lawyer before allowing it."),
    },
}
_PH_TEXTS = ("NTC Memorandum Circular 04-07-2009: promotional texts appear to need the subscriber's prior written "
             "consent. Whether that covers a business's listed number is a question for a lawyer.")
_AI_CALLS_NEED_CONSENT = list(SUGGESTED.values())  # not the Philippines, added next: only its texts are held
SUGGESTED["PH"] = {(S, CO): Suggested(C, note=_PH_TEXTS), (S, ST): Suggested(C, note=_PH_TEXTS)}
for _rules in _AI_CALLS_NEED_CONSENT:
    for _subject in ContactSubject:
        _rules.setdefault((AI, _subject), Suggested(C, note="Automated (AI) calls always need prior consent."))


@dataclass(frozen=True)
class RuleRecord:
    """What the decision needs from a stored rule."""

    rule: ContactRuleKind
    reviewed: bool


@dataclass(frozen=True)
class ContactDecision:
    allowed: bool
    rule: ContactRuleKind
    reason: str
    needs_consent: bool = False  # waiting for consent (not refused outright): ask again once it is given


def subject_of(sole_trader: bool | None, country: str | None) -> ContactSubject:
    if sole_trader is True:
        return ContactSubject.SOLE_TRADER
    if sole_trader is False:
        return ContactSubject.COMPANY
    return ContactSubject.SOLE_TRADER if country_or_home(country).needs_review else ContactSubject.COMPANY


def held_until_reviewed(place: Country, channel: ContactChannel) -> bool:
    """Does this channel wait for consent while nobody has reviewed its rule? Every channel abroad; at home, texts."""
    return place.needs_review or channel is ContactChannel.SMS


def ai_call_locked(place: Country, subject: ContactSubject) -> bool:
    """Can no rule let an AI call go without consent? True for most countries, and in the US for sole traders,
    whose line may be a home's."""
    return place.ai_calls is AiCalls.CONSENT or (
        place.ai_calls is AiCalls.LANDLINE and subject is ContactSubject.SOLE_TRADER)


def decide(country: str | None, channel: ContactChannel, subject: ContactSubject, stored: RuleRecord | None,
           has_consent: bool, business_landline: bool = False) -> ContactDecision:
    """`business_landline`: the number was confirmed as one (US AI calls only; app.services.phone_line_service)."""
    place = country_or_home(country)
    if held_until_reviewed(place, channel):
        if stored is None or not stored.reviewed:
            rule, why = ContactRuleKind.CONSENT_REQUIRED, f"{place.name}: contact rules not reviewed yet"
        else:
            rule, why = stored.rule, f"{place.name} rule"
        if channel is ContactChannel.AI_CALL and rule is ContactRuleKind.ALLOWED:
            if ai_call_locked(place, subject):
                rule, why = ContactRuleKind.CONSENT_REQUIRED, f"{place.name}: automated calls need prior consent"
            elif place.ai_calls is AiCalls.LANDLINE and not business_landline:
                rule, why = ContactRuleKind.CONSENT_REQUIRED, f"{place.name}: not a confirmed business landline"
    elif stored is not None and stored.reviewed:
        rule, why = stored.rule, f"{place.name} rule"
    else:
        return ContactDecision(True, ContactRuleKind.ALLOWED, f"{place.name}: no rule recorded")
    if rule is ContactRuleKind.ALLOWED:
        return ContactDecision(True, rule, why)
    if rule is ContactRuleKind.BLOCKED:
        return ContactDecision(False, rule, f"{why}: {channel.value} blocked")
    if has_consent:
        return ContactDecision(True, rule, f"{why}: consent on record")
    return ContactDecision(False, rule, f"{why}: needs consent for {channel.value}", needs_consent=True)


# EU AI Act art. 50: a person must be told when they are talking to an AI system. Every AI call opens with it.
AI_DISCLOSURE = ("Open the call by saying clearly that you are an AI assistant, an automated agent, calling on "
                 "behalf of {brand}, and offer to have a person from the team call back instead. ")


def mentions_ai(script: str) -> bool:
    """Does a call script itself tell the agent to say it is an AI?"""
    text = script.lower()
    return ("ai assistant" in text or "automated agent" in text or "artificial intelligence" in text) \
        and ("say" in text or "tell" in text)


def with_ai_disclosure(script: str, brand: str | None = None) -> str:
    """`script` with the disclosure instruction in front of it, unless it is already there."""
    from app.core.brand import BRAND  # local: keeps this module free of app settings at import time

    opening = AI_DISCLOSURE.format(brand=brand or BRAND)
    return script if script.startswith(opening) else opening + script
