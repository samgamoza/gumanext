"""Is a data vendor worth paying for? Judges a sample file against what Overture Maps already gives for free.

The score is one plain number: the share of the sample's businesses for which the vendor has a working-looking phone
or email that Overture doesn't. A phone that merely differs from Overture's isn't counted as added, because the
file can't say which of the two is right; those are listed for someone to call. With a small sample the true share
could be far from the one measured, so it always comes with its range.

Everything here is pure; `app.services.vendor_check_service` reads Overture.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from email_validator import EmailNotValidError, validate_email

from app.domains.business_discovery.normalization import normalize_phone
from app.domains.geo.countries import get_country
from app.domains.geo.regions import REGIONS, region_name

MAX_ROWS = 500
MIN_FOR_A_VERDICT = 30

# What vendors call their columns, once spelling is set aside. The first column that fits is used.
_COLUMNS: dict[str, tuple[str, ...]] = {
    "name": ("companyname", "businessname", "name", "company", "business", "organisation", "organization",
             "organisationname", "organizationname", "tradename", "legalname", "firma", "firmenname", "bedrijfsnaam"),
    "city": ("city", "town", "locality", "municipality", "place", "suburb", "stad", "ort", "plaats", "by", "poststed"),
    "region": ("state", "province", "region", "stateprovince", "county", "territory"),
    "postcode": ("postcode", "postalcode", "zip", "zipcode", "plz", "postnummer"),
    "phone": ("phone", "phonenumber", "telephone", "telephonenumber", "tel", "companyphone", "businessphone",
              "mainphone", "telefon", "telefoon", "landline"),
    "mobile": ("mobile", "mobilephone", "mobilenumber", "cell", "cellphone", "mobil"),
    "email": ("email", "emailaddress", "companyemail", "businessemail", "mail", "generalemail", "contactemail"),
    "website": ("website", "web", "url", "domain", "homepage", "companywebsite", "websiteurl"),
}
_FORMS = frozenset({
    "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc", "llp", "plc", "pty", "pte",
    "as", "asa", "ans", "da", "enk", "ab", "aps", "oy", "gmbh", "ag", "kg", "ug", "ohg", "ek", "ev", "gbr", "mbh",
    "bv", "nv", "bvba", "srl", "sprl", "sa", "sarl", "sas", "vof", "cv", "comm", "commv", "spa", "sl", "the", "and",
    "und", "en", "et", "og", "opc"})
_SHARED_SITES = ("facebook.com", "instagram.com", "linkedin.com", "google.com", "linktr.ee", "wixsite.com",
                 "wordpress.com", "business.site", "yelp.com")


class SampleError(ValueError):
    """The file can't be judged; the message says why."""


@dataclass(frozen=True)
class SampleRow:
    line: int
    name: str
    place: str | None  # city, with its state or province where the country has them
    postcode: str | None = None
    phone: str | None = None  # normalized; None when missing or unusable
    email: str | None = None
    website: str | None = None
    problems: tuple[str, ...] = ()  # "phone masked", "phone invalid", "email masked", "email invalid"


@dataclass(frozen=True)
class Sample:
    rows: list[SampleRow]
    columns: dict[str, str]  # our field -> the file's own heading
    skipped: int  # lines without a business name
    duplicates: int
    truncated: bool


def _plain(text: str) -> str:
    text = text.lower()
    for a, b in (("ø", "o"), ("æ", "ae"), ("å", "a"), ("ß", "ss"), ("&", " ")):
        text = text.replace(a, b)
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def tokens(name: str) -> tuple[str, ...]:
    """The words that identify a business: 'Bäckerei Müller GmbH & Co. KG' -> ('backerei', 'muller')."""
    found = re.findall(r"[a-z0-9]+", re.sub(r"['’`´.]", "", _plain(name)))
    return tuple(t for t in found if t not in _FORMS) or tuple(found)


def site(value: str | None) -> str | None:
    if not value:
        return None
    try:
        host = (urlparse(value if "//" in value else f"//{value}").hostname or "").removeprefix("www.")
    except ValueError:
        return None
    return None if "." not in host or any(host == s or host.endswith(f".{s}") for s in _SHARED_SITES) else host


def _phone(raw: str, country: str) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    if "*" in raw or re.search(r"[xX•]{2,}", raw):  # samples often hide part of the number
        return None, "phone masked"
    c = get_country(country)
    number = normalize_phone(raw, c.calling_code, c.trunk_prefix)
    if number is None or len(set(number.removeprefix(c.calling_code))) <= 2:  # 0000000, 1111111
        return None, "phone invalid"
    return number, None


def _email(raw: str) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    if "*" in raw or "•" in raw:
        return None, "email masked"
    try:
        return validate_email(raw, check_deliverability=False).normalized.lower(), None
    except EmailNotValidError:
        return None, "email invalid"


def read_sample(data: bytes, country: str) -> Sample:
    """The vendor's CSV, whatever its separator, encoding and headings."""
    if data[:4] == b"PK\x03\x04" or data[:4] == b"\xd0\xcf\x11\xe0":
        raise SampleError("This is an Excel file. Open it, choose Save as, and pick CSV.")
    for encoding in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    heading = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t|", key=heading.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    lines = [(reader.line_num, row) for row in reader if any(cell.strip() for cell in row)]
    if len(lines) < 2:
        raise SampleError("The file has no businesses in it.")
    headings = [h.strip() for h in lines[0][1]]
    keys = [re.sub(r"[^a-z]", "", _plain(h)) for h in headings]
    where = {f: next((keys.index(n) for n in names if n in keys), None) for f, names in _COLUMNS.items()}
    if where["name"] is None or where["city"] is None:
        missing = " and ".join(w for w, f in (("the business name", "name"), ("the city", "city")) if where[f] is None)
        raise SampleError(f"No column for {missing} was found. The first line must hold headings such as Company "
                          f"name, City, Phone and Email. It holds: {', '.join(h for h in headings if h)[:200]}")

    def cell(row: Sequence[str], name: str) -> str:
        index = where[name]
        return row[index].strip() if index is not None and index < len(row) else ""

    rows: list[SampleRow] = []
    seen: set[tuple[Any, ...]] = set()
    skipped = duplicates = 0
    for line, row in lines[1:]:
        name = cell(row, "name")
        if not name:
            skipped += 1
            continue
        phone, phone_problem = _phone(cell(row, "phone"), country)
        if phone is None and cell(row, "mobile"):
            phone, mobile_problem = _phone(cell(row, "mobile"), country)
            phone_problem = None if phone else phone_problem or mobile_problem
        email, email_problem = _email(cell(row, "email"))
        city = cell(row, "city") or None
        region = region_name(country, cell(row, "region")) if country in REGIONS else None
        key = (tokens(name), (city or "").lower(), phone)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append(SampleRow(
            line=line, name=name[:255], place=f"{city}, {region}" if city and region and "," not in city else city,
            postcode=cell(row, "postcode")[:16] or None, phone=phone, email=email,
            website=cell(row, "website")[:500] or None,
            problems=tuple(p for p in (phone_problem, email_problem) if p)))
    if not rows:
        raise SampleError("No line of the file has a business name.")
    return Sample(rows[:MAX_ROWS], {f: headings[i] for f, i in where.items() if i is not None}, skipped, duplicates,
                  len(rows) > MAX_ROWS)


# --- Comparing ----------------------------------------------------------------------------------------------
def find_place(row: SampleRow, places: Iterable[dict[str, Any]], country: str) -> dict[str, Any] | None:
    """The Overture listing of the same business, or None: the same phone or website and a word of the name in
    common, or the same name in the same city. The listing with the strongest proof wins."""
    ours = tokens(row.name)
    best: tuple[int, dict[str, Any]] | None = None
    for place in places:
        theirs = tokens(str(place.get("name") or ""))
        shared = set(ours) & set(theirs)
        address = place.get("address") or {}
        rank = 0
        if row.phone and shared and _phone(str(place.get("phone") or ""), country)[0] == row.phone:
            rank = 4
        elif site(row.website) and shared and site(place.get("website")) == site(row.website):
            rank = 3
        elif ours == theirs:
            rank = 2 if row.postcode and address.get("postcode") == row.postcode else 1
        if rank and (best is None or rank > best[0]):
            best = (rank, place)
    return best[1] if best else None


def _compare(vendor: str | None, overture: str | None) -> str:
    if vendor and overture:
        return "same" if vendor == overture else "different"
    return "vendor_only" if vendor else "overture_only" if overture else "neither"


def judge(row: SampleRow, place: dict[str, Any] | None, country: str) -> dict[str, Any]:
    """One business: what each side has."""
    place = place or {}
    phone = _phone(str(place.get("phone") or ""), country)[0]
    email = _email(str(place.get("email") or ""))[0]
    contact = {"phone": _compare(row.phone, phone), "email": _compare(row.email, email)}
    if "vendor_only" not in contact.values() and any(p.endswith("masked") for p in row.problems):
        # Hidden in the sample, not missing: counting it against the vendor would be unfair.
        return unchecked(row, "The vendor hid contact details in the sample. Ask for this one in full.")
    return {"line": row.line, "name": row.name, "place": row.place, "status": "found" if place else "new",
            "overture_name": place.get("name"), **contact, "vendor_phone": row.phone, "overture_phone": phone,
            "vendor_email": row.email, "overture_email": email, "problems": list(row.problems),
            "adds": "vendor_only" in contact.values()}


def unchecked(row: SampleRow, reason: str) -> dict[str, Any]:
    return {"line": row.line, "name": row.name, "place": row.place, "status": "unchecked", "reason": reason,
            "overture_name": None, "phone": None, "email": None, "vendor_phone": row.phone, "overture_phone": None,
            "vendor_email": row.email, "overture_email": None, "problems": list(row.problems), "adds": False}


def likely_range(hits: int, total: int) -> tuple[float, float]:
    """Where the true share probably lies (95% Wilson interval): 3 of 10 could be anything from 11% to 60%."""
    if not total:
        return 0.0, 1.0
    z = 1.96
    share, square = hits / total, z * z
    middle = (share + square / (2 * total)) / (1 + square / total)
    spread = z * math.sqrt(share * (1 - share) / total + square / (4 * total * total)) / (1 + square / total)
    return max(0.0, middle - spread), min(1.0, middle + spread)


def summarize(results: Sequence[dict[str, Any]], price_per_record: float | None = None) -> dict[str, Any]:
    """The verdict on the whole sample. `results` come from `judge` and `unchecked`."""
    checked = [r for r in results if r["status"] != "unchecked"]
    total = len(checked)
    adds = sum(1 for r in checked if r["adds"])
    low, high = likely_range(adds, total)

    def count(field: str, *values: str) -> int:
        return sum(1 for r in checked if r[field] in values)

    def contacts(field: str) -> dict[str, int]:
        return {"vendor": count(field, "same", "different", "vendor_only"),
                "overture": count(field, "same", "different", "overture_only"),
                "added": count(field, "vendor_only"), "same": count(field, "same"),
                "different": count(field, "different")}

    if total < MIN_FOR_A_VERDICT:
        verdict = "too_small"
    elif low >= 0.5:
        verdict = "worth_it"
    elif high < 0.3:
        verdict = "little"
    else:
        verdict = "mixed"
    share = adds / total if total else 0.0
    return {"checked": total, "unchecked": len(results) - total, "score": round(share * 100),
            "score_low": round(low * 100), "score_high": round(high * 100), "verdict": verdict, "adds": adds,
            "new_businesses": sum(1 for r in checked if r["status"] == "new"),
            "phone": contacts("phone"), "email": contacts("email"),
            "unusable": sum(1 for r in results if r["problems"]),
            "cost_per_added": round(price_per_record / share, 2) if price_per_record and share else None}
