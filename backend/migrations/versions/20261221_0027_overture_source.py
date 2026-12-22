"""Overture Maps as a discovery source, and the licence each business record came under

Downgrade relabels `overture` businesses and runs `manual` (their `source_ref` keeps "overture:<id>").

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-21 15:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0027'
down_revision: str | None = '0026'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_SOURCES = ("manual", "csv_import", "dti", "chamber", "yellow_pages", "google_business", "facebook", "sec",
               "osm", "fixture", "brreg")
NEW_SOURCES = OLD_SOURCES + ("overture",)


def _set_check(table: str, values: tuple[str, ...]) -> None:
    condition = "source IN (" + ", ".join(f"'{v}'" for v in values) + ")"
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"  # SQLite: copy-and-move
    with op.batch_alter_table(table, recreate=recreate) as batch:
        batch.drop_constraint(op.f(f"ck_{table}_discoverysource"), type_="check")
        batch.create_check_constraint("discoverysource", condition)


def upgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.add_column(sa.Column("source_license", sa.String(length=120), nullable=True))
    _set_check("businesses", NEW_SOURCES)
    _set_check("discovery_runs", NEW_SOURCES)


def downgrade() -> None:
    op.execute("UPDATE businesses SET source = 'manual' WHERE source = 'overture'")
    op.execute("UPDATE discovery_runs SET source = 'manual' WHERE source = 'overture'")
    _set_check("discovery_runs", OLD_SOURCES)
    _set_check("businesses", OLD_SOURCES)
    with op.batch_alter_table("businesses") as batch:
        batch.drop_column("source_license")
