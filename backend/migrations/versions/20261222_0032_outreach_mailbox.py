"""outreach messages remember which mailbox sent them and any bounce or complaint reported back (email test)

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-22 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0032'
down_revision: str | None = '0031'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("outreach_messages") as batch:
        batch.add_column(sa.Column("sent_from", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("feedback", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_index("ix_outreach_messages_sent_from_sent_at", ["sent_from", "sent_at"])


def downgrade() -> None:
    with op.batch_alter_table("outreach_messages") as batch:
        batch.drop_index("ix_outreach_messages_sent_from_sent_at")
        batch.drop_column("feedback_at")
        batch.drop_column("feedback")
        batch.drop_column("sent_from")
