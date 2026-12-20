"""SMS outreach: the sms_sent event and activity, and phone numbers on the do-not-contact list

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-20 12:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0018'
down_revision: str | None = '0017'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, column, constraint name, values before, values added)
CHECKS = (
    ('outreach_events', 'event_type', 'outreacheventtype',
     ("email_sent", "email_opened", "link_clicked", "website_visited", "claim_started", "claim_completed",
      "unsubscribed"), ("sms_sent",)),
    ('prospect_activities', 'type', 'activitytype',
     ("draft_ready", "site_published", "email_sent", "email_opened", "link_clicked", "unsubscribed",
      "claim_started", "claim_approved", "claim_rejected", "subscribed", "churned", "suppressed", "call", "note",
      "stage_changed", "assigned", "task_done", "assistant_chat", "handoff_requested"), ("sms_sent",)),
    ('outreach_suppressions', 'kind', 'suppressionkind', ("email", "domain"), ("phone",)),
)


def _set_check(table: str, column: str, name: str, values: tuple[str, ...]) -> None:
    """Enum values live in named CHECK constraints (ADR-4): rewrite them by hand."""
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table(table, recreate=recreate) as batch:
        batch.drop_constraint(op.f(f'ck_{table}_{name}'), type_='check')
        batch.create_check_constraint(name, f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")")


def upgrade() -> None:
    for table, column, name, old, added in CHECKS:
        _set_check(table, column, name, old + added)


def downgrade() -> None:
    op.execute("DELETE FROM outreach_events WHERE event_type = 'sms_sent'")
    op.execute("DELETE FROM prospect_activities WHERE type = 'sms_sent'")
    op.execute("DELETE FROM outreach_suppressions WHERE kind = 'phone'")
    for table, column, name, old, _added in CHECKS:
        _set_check(table, column, name, old)
