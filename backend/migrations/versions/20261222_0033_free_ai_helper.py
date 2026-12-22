"""the free AI helper: a monthly allowance per site and the emails that tell the owner what it did

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-22 14:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0033'
down_revision: str | None = '0032'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("chatbot_settings") as batch:
        batch.add_column(sa.Column("notify_owner", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("first_answer_notified_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_digest_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("allowance_notified_month", sa.String(length=7), nullable=True))
    with op.batch_alter_table("chat_conversations") as batch:
        batch.add_column(sa.Column("over_allowance", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_index("ix_chat_conversations_business_started", ["business_id", "started_at"])


def downgrade() -> None:
    with op.batch_alter_table("chat_conversations") as batch:
        batch.drop_index("ix_chat_conversations_business_started")
        batch.drop_column("over_allowance")
    with op.batch_alter_table("chatbot_settings") as batch:
        batch.drop_column("allowance_notified_month")
        batch.drop_column("last_digest_at")
        batch.drop_column("first_answer_notified_at")
        batch.drop_column("notify_owner")
