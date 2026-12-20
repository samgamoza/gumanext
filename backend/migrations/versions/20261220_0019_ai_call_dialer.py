"""AI call outreach: the sync_dialer job kind and the cursor of pulled feeds

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-20 15:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0019'
down_revision: str | None = '0018'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_JOB_KINDS = ("generate_website", "regenerate_website", "publish_website", "run_automation", "deliver_webhook",
                 "summarize_call", "generate_presence", "check_domains", "discover_businesses", "enrich_business",
                 "run_campaign", "scrub_suppression", "run_outbound", "prepare_draft")
NEW_JOB_KINDS = OLD_JOB_KINDS + ("sync_dialer",)


def _set_job_kinds(values: tuple[str, ...]) -> None:
    """Enum values live in a named CHECK constraint (ADR-4): rewrite it by hand."""
    condition = "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")"
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table("factory_jobs", recreate=recreate) as batch:
        batch.drop_constraint(op.f("ck_factory_jobs_jobkind"), type_="check")
        batch.create_check_constraint("jobkind", condition)


def upgrade() -> None:
    op.create_table(
        'integration_cursors',
        sa.Column('name', sa.String(length=64), nullable=False),
        sa.Column('cursor', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'),
                  nullable=False),
        sa.PrimaryKeyConstraint('name', name=op.f('pk_integration_cursors')),
    )
    _set_job_kinds(NEW_JOB_KINDS)


def downgrade() -> None:
    op.execute("DELETE FROM factory_jobs WHERE kind = 'sync_dialer'")
    _set_job_kinds(OLD_JOB_KINDS)
    op.drop_table('integration_cursors')
