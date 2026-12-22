"""Turn the UN's ISIC Rev. 5 structure file into the CSV `taxonomy-import-codes` reads (docs/TAXONOMY.md).

The UN file (ISIC_Rev_5_english_structure.csv, linked from unstats.un.org/unsd/classifications/Econ/ISIC) has two
columns, code and title, and is encoded as Windows-1252. Codes and titles are copied as published. Level and
parent come from the code's shape, which is how ISIC is built:

    A      section   level 1
    01     division  level 2, parent = the section listed above it
    011    group     level 3, parent = its first two digits
    0111   class     level 4, parent = its first three digits

The only change to the text is that non-breaking spaces become ordinary spaces. Any row that doesn't fit the
pattern stops the conversion, so nothing is guessed.

    python -I scripts/convert_isic_structure.py IN.csv OUT.csv
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

_SHAPES = {1: re.compile(r"^[A-Z]$"), 2: re.compile(r"^\d{2}$"), 3: re.compile(r"^\d{3}$"), 4: re.compile(r"^\d{4}$")}


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def convert(src: Path, dst: Path) -> dict[int, int]:
    rows = list(csv.reader(_decode(src.read_bytes()).splitlines()))
    header, body = rows[0], [r for r in rows[1:] if any(cell.strip() for cell in r)]
    if [h.strip().lower() for h in header] != ["isic rev 5 code", "isic rev 5 title"]:
        raise SystemExit(f"Unexpected columns {header}; this converter is for the ISIC Rev. 5 structure file")
    out, seen, counts, section = [], set(), {1: 0, 2: 0, 3: 0, 4: 0}, None
    for n, row in enumerate(body, start=2):
        if len(row) != 2:
            raise SystemExit(f"line {n}: expected 2 columns, got {len(row)}")
        code, title = row[0].strip(), " ".join(row[1].replace("\xa0", " ").split())
        level = len(code)
        if level not in _SHAPES or not _SHAPES[level].match(code):
            raise SystemExit(f"line {n}: '{code}' is not a section, division, group or class code")
        if level == 1:
            section, parent = code, ""
        elif level == 2:
            if section is None:
                raise SystemExit(f"line {n}: division {code} comes before any section")
            parent = section
        else:
            parent = code[: level - 1]
        if parent and parent not in seen:
            raise SystemExit(f"line {n}: {code}'s parent {parent} is not listed above it")
        if code in seen:
            raise SystemExit(f"line {n}: {code} appears twice")
        seen.add(code)
        counts[level] += 1
        out.append({"code": code, "title": title, "level": level, "parent_code": parent})
    with dst.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["code", "title", "level", "parent_code"])
        writer.writeheader()
        writer.writerows(out)
    return counts


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    c = convert(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"sections {c[1]}, divisions {c[2]}, groups {c[3]}, classes {c[4]}")
