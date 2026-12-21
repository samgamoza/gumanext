"""Is this map listing the same business as this entry in Norway's register? Only a certain yes counts.

The answer decides whether a business is treated as a company or as a person trading in their own name, and so
which contact rules protect it. A wrong match could let us contact someone we may not, while a missed one only
leaves the stricter rules in place. So a name is never enough ("Konow" in Bergen is not "KONOW AS" in Tønsberg):
the names must agree and something independent must too.

Accepted:
* the same phone number, and names that share a distinctive word, unless another organisation has the exact name
  (one family can run a company and a sole trader on one number);
* the same name (legal form aside), and the same website or the same postcode.

Refused: anything else, and any listing that two different organisations fit equally well.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from urllib.parse import urlparse

# Legal forms as they appear in names; "avd" (department) introduces a branch.
_FORMS = frozenset({
    "as", "asa", "ans", "da", "enk", "ba", "sa", "nuf", "ks", "iks", "sf", "stiftelse",
})
# Words that describe a trade or place rather than name a business: sharing one proves nothing.
_GENERIC = frozenset({
    "og", "i", "av", "the", "and", "avd", "bergen", "oslo", "trondheim", "stavanger", "norge", "norway", "norsk",
    "frisor", "frisorsalong", "salong", "hair", "har", "bakeri", "baker", "kafe", "cafe", "restaurant", "pizza",
    "tannlege", "tannlegene", "tannklinikk", "tannlegepraksis", "klinikk", "bil", "auto", "bilverksted", "verksted",
    "service", "servicesenter", "senter", "elektro", "elektriker", "elektrisk", "installasjon", "rorlegger", "vvs",
    "regnskap", "revisor", "revisjon", "statsautorisert", "butikk", "handel", "holding", "drift", "invest", "eiendom",
    "gruppen", "group", "bygg", "transport", "consulting", "konsulent", "studio", "shop",
})
# Websites many businesses share: being on the same one proves nothing.
_SHARED_SITES = frozenset({
    "facebook.com", "instagram.com", "linktr.ee", "google.com", "wixsite.com", "wordpress.com", "blogspot.com",
    "gulesider.no", "proff.no", "1881.no", "booksy.com", "fixit.no", "timma.no", "foodora.no", "wolt.com",
})


@dataclass(frozen=True)
class Listing:
    name: str
    phone: str | None = None
    website: str | None = None
    postcode: str | None = None


@dataclass(frozen=True)
class RegisterEntry:
    """One entry: an organisation, or a place it trades from (`parent_id` is then the organisation)."""

    id: str
    name: str
    parent_id: str | None = None
    phones: tuple[str, ...] = field(default=())
    website: str | None = None
    postcode: str | None = None

    @property
    def organisation(self) -> str:
        return self.parent_id or self.id


@dataclass(frozen=True)
class Match:
    organisation: str
    evidence: str  # "phone", "website" or "postcode"


def _plain(text: str) -> str:
    text = text.lower().replace("ø", "o").replace("æ", "ae").replace("å", "a").replace("&", " og ")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def name_tokens(name: str) -> tuple[str, ...]:
    """'10na's Frisør AS' -> ('10nas', 'frisor'): what is left once spelling and legal form are set aside."""
    tokens = re.findall(r"[a-z0-9]+", re.sub(r"['’`´.]", "", _plain(name)))
    while len(tokens) > 1 and tokens[-1] in _FORMS:
        tokens.pop()
    return tuple(tokens)


def _phone(value: str | None) -> str | None:
    """The eight digits of a Norwegian number, however it is written."""
    digits = re.sub(r"\D", "", value or "")
    digits = digits[2:] if digits.startswith("00") else digits
    digits = digits[2:] if len(digits) == 10 and digits.startswith("47") else digits
    return digits if len(digits) == 8 else None


def _site(value: str | None) -> str | None:
    if not value:
        return None
    host = (urlparse(value if "//" in value else f"//{value}").hostname or "").removeprefix("www.")
    return None if not host or any(host == s or host.endswith(f".{s}") for s in _SHARED_SITES) else host


def evidence_for(listing: Listing, entry: RegisterEntry) -> str | None:
    """The proof that they are one business, strongest first, or None."""
    ours, theirs = name_tokens(listing.name), name_tokens(entry.name)
    if not ours or not theirs:
        return None
    phone = _phone(listing.phone)
    distinctive = {t for t in set(ours) & set(theirs) if t not in _GENERIC and len(t) > 2}
    if phone and phone in {_phone(p) for p in entry.phones} and (distinctive or ours == theirs):
        return "phone"
    if ours != theirs:
        return None
    if _site(listing.website) and _site(listing.website) == _site(entry.website):
        return "website"
    if listing.postcode and listing.postcode == entry.postcode:
        return "postcode"
    return None


def best_match(listing: Listing, entries: Iterable[RegisterEntry]) -> Match | None:
    """The one organisation the listing certainly belongs to, or None when none or several fit."""
    entries = list(entries)
    ours = name_tokens(listing.name)
    namesakes = {e.organisation for e in entries if name_tokens(e.name) == ours}
    for kind in ("phone", "website", "postcode"):
        fitting = {e.organisation for e in entries if evidence_for(listing, e) == kind}
        if fitting:
            organisation = min(fitting)
            certain = len(fitting) == 1 and (not namesakes or organisation in namesakes)
            return Match(organisation, kind) if certain else None
    return None
