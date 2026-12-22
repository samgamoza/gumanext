"""Activity codes (NACE in Europe, which shares its four-digit classes with ISIC) for a campaign category.

A business register is searched by activity code, not by words: "bakery" means NACE 10.71 (making bread)
and 47.24 (selling it). The category is matched to one of our business types, and the type's codes come from
the drafted ISIC Rev. 5 links (`mappings/isic5_draft.csv`, docs/ISIC5_MAPPING_REVIEW.md). Those links are only
used to choose what to search for; nothing official is claimed for a business from them.

A category written as a code ("10.71", "47") is used as it is.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from app.domains.taxonomy.seed import seed_index

DRAFT = Path(__file__).with_name("mappings") / "isic5_draft.csv"
# Where European NACE (Rev. 2.1) splits an ISIC class, the NACE codes of our category. ISIC 8620 is doctors
# and dentists together; NACE has general practice 86.21, specialists 86.22 and dentists 86.23.
NACE_OVERRIDES: dict[str, tuple[str, ...]] = {
    "dental_clinic": ("86.23",),
    "medical_clinic": ("86.21", "86.22"),
}
_CODE = re.compile(r"^\d{2}(\.\d{1,3})?$")


@lru_cache(maxsize=1)
def _isic_by_category() -> dict[str, tuple[str, ...]]:
    found: dict[str, list[str]] = {}
    if DRAFT.exists():
        with DRAFT.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("system") == "ISIC" and row.get("relation") != "related":
                    found.setdefault(row["category"], []).append(row["code"])
    return {k: tuple(v) for k, v in found.items()}


def as_nace(isic: str) -> str | None:
    """ISIC "1071" -> NACE "10.71"; a two-digit division stays as it is; a section letter has no code."""
    if re.fullmatch(r"\d{4}", isic):
        return f"{isic[:2]}.{isic[2:]}"
    if re.fullmatch(r"\d{2}", isic):
        return isic
    return None


def nace_codes_for(category: str | None) -> list[str]:
    """The NACE codes (or prefixes) to search a register with for `category`; [] when nothing matches."""
    text = (category or "").strip()
    if not text:
        return []
    if _CODE.fullmatch(text):
        return [text]
    matches = seed_index().search(text, limit=1)
    if not matches:
        return []
    key = matches[0].node_key
    if key in NACE_OVERRIDES:
        return list(NACE_OVERRIDES[key])
    codes = [as_nace(c) for c in _isic_by_category().get(key, ())]
    return list(dict.fromkeys(c for c in codes if c))
