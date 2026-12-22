"""Import official classification codes and category mappings from files (docs/TAXONOMY.md).

Codes come only from their publishers' files, never from a model or from memory. An import is all or nothing: one
bad row and nothing is written, so a half-imported revision can't look complete.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationFailedError
from app.domains.audit.actions import AuditAction
from app.models import TaxonomyClassificationCode, TaxonomyCodeMapping, TaxonomyNode
from app.services.support import Actor, audit

SYSTEMS = ("PSIC", "ISIC", "NAICS", "UKSIC", "NACE", "ANZSIC")
RELATIONS = ("exact", "broader", "narrower", "related")
# A section letter, or digits with the separators standards use (01.11, 0111, 31-33, 01.11/1).
_CODE = re.compile(r"^(?:[A-Z]|[0-9][0-9./-]{0,11})$")


@dataclass
class ImportReport:
    rows: int = 0
    created: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)


def _read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]
        return [h.strip().lower() for h in reader.fieldnames or []], rows


def import_codes(db: Session, *, system: str, revision: str, path: Path, source: str, actor: Actor,
                 effective_from: date | None = None, dry_run: bool = False) -> ImportReport:
    """CSV with columns `code,title` and optionally `level,parent_code`. Codes already present for this system
    and revision are updated in place; other revisions are left alone, so each stays as published."""
    system = system.upper()
    if system not in SYSTEMS:
        raise ValidationFailedError(f"System must be one of: {', '.join(SYSTEMS)}")
    if not revision.strip() or not source.strip():
        raise ValidationFailedError("Give the revision and where the file came from (--source)")
    headers, rows = _read(path)
    if not {"code", "title"} <= set(headers):
        raise ValidationFailedError("The file needs columns named code and title")
    report = ImportReport(rows=len(rows))
    seen: set[str] = set()
    for n, row in enumerate(rows, start=2):
        code, title = row.get("code", "").upper(), row.get("title", "")
        if not _CODE.match(code):
            report.errors.append(f"line {n}: '{code}' doesn't look like a {system} code")
        if not title or len(title) > 500:
            report.errors.append(f"line {n}: title must be 1 to 500 characters")
        if code in seen:
            report.errors.append(f"line {n}: {code} appears twice")
        if row.get("level") and not row["level"].isdigit():
            report.errors.append(f"line {n}: level must be a number")
        seen.add(code)
    if report.errors or dry_run:
        return report
    existing = {c.code: c for c in db.scalars(select(TaxonomyClassificationCode).where(
        TaxonomyClassificationCode.system == system, TaxonomyClassificationCode.revision == revision))}
    for row in rows:
        code = row["code"].upper()
        parent = row.get("parent_code", "").upper() or None
        level = int(row["level"]) if row.get("level") else None
        item = existing.get(code)
        if item is None:
            db.add(TaxonomyClassificationCode(system=system, revision=revision, code=code, title=row["title"],
                                              level=level, parent_code=parent, effective_from=effective_from,
                                              source=source))
            report.created += 1
        else:
            item.title, item.level, item.parent_code, item.source = row["title"], level, parent, source
            item.effective_from = effective_from or item.effective_from
            report.updated += 1
    audit(db, actor, AuditAction.TAXONOMY_CODES_IMPORTED, "taxonomy_codes", f"{system}:{revision}",
          {"source": source, "rows": report.rows, "created": report.created, "updated": report.updated})
    db.commit()
    return report


def import_mappings(db: Session, *, path: Path, actor: Actor, dry_run: bool = False) -> ImportReport:
    """CSV with columns `category,system,revision,code` and optionally `relation,note`. Each row links one of our
    categories to one imported official code; both must already exist."""
    headers, rows = _read(path)
    if not {"category", "system", "revision", "code"} <= set(headers):
        raise ValidationFailedError("The file needs columns named category, system, revision and code")
    report = ImportReport(rows=len(rows))
    nodes = {n.key: n for n in db.scalars(select(TaxonomyNode))}
    resolved = []
    for n, row in enumerate(rows, start=2):
        node = nodes.get(row["category"])
        code = db.scalar(select(TaxonomyClassificationCode).where(
            TaxonomyClassificationCode.system == row["system"].upper(),
            TaxonomyClassificationCode.revision == row["revision"],
            TaxonomyClassificationCode.code == row["code"].upper()))
        relation = row.get("relation") or "exact"
        if node is None:
            report.errors.append(f"line {n}: no category {row['category']}")
        if code is None:
            report.errors.append(f"line {n}: {row['system']} {row['revision']} has no code {row['code']} "
                                 f"(import the codes first)")
        if relation not in RELATIONS:
            report.errors.append(f"line {n}: relation must be one of {', '.join(RELATIONS)}")
        resolved.append((node, code, relation, row.get("note") or None))
    if report.errors or dry_run:
        return report
    for node, code, relation, note in resolved:
        assert node is not None and code is not None
        item = db.scalar(select(TaxonomyCodeMapping).where(TaxonomyCodeMapping.node_id == node.id,
                                                           TaxonomyCodeMapping.code_id == code.id))
        if item is None:
            db.add(TaxonomyCodeMapping(node_id=node.id, code_id=code.id, relation=relation, note=note,
                                       created_by=actor.user_id))
            report.created += 1
        else:
            item.relation, item.note = relation, note
            report.updated += 1
    audit(db, actor, AuditAction.TAXONOMY_UPDATED, "taxonomy_mappings", None,
          {"rows": report.rows, "created": report.created, "updated": report.updated})
    db.commit()
    return report
