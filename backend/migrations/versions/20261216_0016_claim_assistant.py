"""claim assistant (A7c): claim-channel chat conversations, the ai activity source and two activity types

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-16 13:40:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_TYPES = ("draft_ready", "site_published", "email_sent", "email_opened", "link_clicked", "unsubscribed",
             "claim_started", "claim_approved", "claim_rejected", "subscribed", "churned", "suppressed", "call",
             "note", "stage_changed", "assigned", "task_done")
NEW_TYPES = OLD_TYPES + ("assistant_chat", "handoff_requested")
OLD_SOURCES = ("system", "manual", "dialer")
NEW_SOURCES = OLD_SOURCES + ("ai",)


def _set_checks(types: tuple[str, ...], sources: tuple[str, ...]) -> None:
    """Enum values live in named CHECK constraints (ADR-4): rewrite them by hand."""
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table('prospect_activities', recreate=recreate) as batch:
        batch.drop_constraint(op.f('ck_prospect_activities_activitytype'), type_='check')
        batch.create_check_constraint('activitytype', "type IN (" + ", ".join(f"'{v}'" for v in types) + ")")
        batch.drop_constraint(op.f('ck_prospect_activities_activitysource'), type_='check')
        batch.create_check_constraint('activitysource',
                                      "source IN (" + ", ".join(f"'{v}'" for v in sources) + ")")


def upgrade() -> None:
    with op.batch_alter_table('chat_conversations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('channel', sa.String(length=16), server_default='site', nullable=False))
        batch_op.add_column(sa.Column('claim_link_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('handoff_requested_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index(batch_op.f('ix_chat_conversations_claim_link_id'), ['claim_link_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_chat_conversations_claim_link_id_claim_links'), 'claim_links',
                                    ['claim_link_id'], ['id'], ondelete='CASCADE')
    _set_checks(NEW_TYPES, NEW_SOURCES)


def downgrade() -> None:
    op.execute("DELETE FROM prospect_activities WHERE type IN ('assistant_chat', 'handoff_requested') "
               "OR source = 'ai'")
    _set_checks(OLD_TYPES, OLD_SOURCES)
    op.execute("DELETE FROM chat_conversations WHERE channel = 'claim'")
    with op.batch_alter_table('chat_conversations', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_chat_conversations_claim_link_id_claim_links'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_chat_conversations_claim_link_id'))
        batch_op.drop_column('handoff_requested_at')
        batch_op.drop_column('claim_link_id')
        batch_op.drop_column('channel')
