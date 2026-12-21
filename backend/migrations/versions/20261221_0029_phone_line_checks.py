"""what a lookup service said a phone number is (US AI calls go only to confirmed business landlines)

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-21 19:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0029'
down_revision: str | None = '0028'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    now = sa.text("(CURRENT_TIMESTAMP)")
    op.create_table(
        "phone_line_checks",
        sa.Column("number", sa.String(length=32), nullable=False),
        sa.Column("line_type", sa.String(length=32), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_phone_line_checks")),
        sa.UniqueConstraint("number", name=op.f("uq_phone_line_checks_number")),
    )


def downgrade() -> None:
    op.drop_table("phone_line_checks")
