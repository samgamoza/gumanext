"""Normalize + deduplicate stage of the discovery pipeline (Crawl → Normalize → Deduplicate)."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from app.domains.geo.countries import COUNTRIES, HOME_COUNTRY, country_or_home

_LEGAL_SUFFIXES = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited",
    "llc", "opc", "enterprise", "enterprises", "and", "the",
}
_FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.com.ph", "ymail.com", "outlook.com", "hotmail.com",
    "live.com", "icloud.com", "aol.com", "proton.me", "protonmail.com", "mail.com",
}
_SOCIAL_HOSTS = ("facebook.com", "fb.com", "instagram.com", "tiktok.com", "linktr.ee")


def _ascii(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def normalize_name_key(name: str) -> str:
    """Canonical comparison key: 'ABC Construction, Inc.' -> 'abc construction'."""
    tokens = re.findall(r"[a-z0-9]+", _ascii(name).lower())
    meaningful = [t for t in tokens if t not in _LEGAL_SUFFIXES]
    return " ".join(meaningful or tokens)


_EXTRA_TRUNKS = {"370": ("8",)}  # Lithuania still sees numbers written with its old "8" trunk prefix


def normalize_phone(phone: str | None, default_country_code: str = "63", trunk_prefix: str = "0") -> str | None:
    """Return digits in international format without '+', e.g. '639171234567' or '4722123456'.

    A number written with "+" or "00" is already international and is kept as it is. Otherwise it is a
    national number of the country whose calling code is `default_country_code`: its trunk prefix (the "0"
    dialled inside most European countries; none in Norway or Italy) is dropped and the calling code added."""
    if not phone:
        return None
    international = phone.strip().startswith("+")
    digits = re.sub(r"\D", "", phone)
    if not digits:
        return None
    if international:
        # "+44 (0)117 496 0123": the 0 in brackets is only for calls inside the country.
        digits = re.sub(r"\D", "", re.sub(r"\(\s*0\s*\)", "", phone, count=1))
    elif digits.startswith("00"):
        digits = digits[2:]
    elif trunk_prefix and digits.startswith(trunk_prefix):
        digits = default_country_code + digits[len(trunk_prefix):]
    elif any(digits.startswith(t) for t in _EXTRA_TRUNKS.get(default_country_code, ())):
        digits = default_country_code + digits[1:]
    elif len(digits) <= 10 and not digits.startswith(default_country_code):
        digits = default_country_code + digits
    elif not trunk_prefix and not digits.startswith(default_country_code):
        digits = default_country_code + digits  # e.g. an Italian landline "06 1234 5678"
    return digits if 8 <= len(digits) <= 15 else None


def normalize_local_phone(phone: str | None, country: str | None, home_calling_code: str = "63") -> str | None:
    """A business's number as someone in its own country types it: "(217) 555-0142" in the US -> 12175550142."""
    if country in (None, HOME_COUNTRY):
        return normalize_phone(phone, home_calling_code)
    where = country_or_home(country)
    return normalize_phone(phone, where.calling_code, where.trunk_prefix)


def phone_readings(phone: str | None, home_calling_code: str = "63") -> list[str]:
    """Every number this may be when nothing says which country it was typed in, the home country's reading first.
    For looking up a number we already have; never for saving one."""
    readings = (normalize_local_phone(phone, code, home_calling_code) for code in COUNTRIES)
    return list(dict.fromkeys(number for number in readings if number))


def is_mobile(phone: str | None, default_country_code: str = "63") -> bool:
    """Can this normalized number receive a text? Philippine mobiles are 639XXXXXXXXX; landlines are not.
    Numbers of other countries are not judged here."""
    if not phone or not phone.isdigit():
        return False
    if default_country_code == "63" and phone.startswith("63"):
        return len(phone) == 12 and phone[2] == "9"
    return True


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    email = email.strip().lower()
    return email if re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", email) else None


def email_domain(email: str | None) -> str | None:
    return email.rsplit("@", 1)[1] if email and "@" in email else None


def is_free_email(email: str | None) -> bool:
    domain = email_domain(email)
    return bool(domain and domain in _FREE_EMAIL_DOMAINS)


def normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parsed = urlparse(url)
    if not parsed.netloc or "." not in parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}"


def url_host(url: str | None) -> str | None:
    if not url:
        return None
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host or None


def is_real_website(url: str | None) -> bool:
    """A Facebook page or link-in-bio is not an owned website."""
    host = url_host(url)
    return bool(host) and not any(host == s or host.endswith("." + s) for s in _SOCIAL_HOSTS)


def slugify(value: str, max_length: int = 63) -> str:
    """DNS-label-safe slug (RFC 1123): lowercase alnum and hyphens, max 63 chars."""
    slug = re.sub(r"[^a-z0-9]+", "-", _ascii(value).lower()).strip("-")
    slug = slug[:max_length].rstrip("-")
    return slug or "business"


def build_dedupe_key(name: str, city: str | None, phone: str | None, country: str | None = None) -> str:
    """Records with the same canonical name+city (or name+phone) are the same business. Outside the home
    country the country is part of the key, so a "Bakery" in Basel and one in a same-named town elsewhere
    stay apart; home-country keys keep their old form, so existing businesses still match."""
    city_key = normalize_name_key(city) if city else ""
    key = f"{normalize_name_key(name)}|{city_key}|{phone or ''}"
    if country and country.upper() != "PH":
        key += f"|{country.upper()}"
    return key[:255]
