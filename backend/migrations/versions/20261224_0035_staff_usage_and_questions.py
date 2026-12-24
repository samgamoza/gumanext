"""staff logins, the usage and outcome ledger, questions the assistant missed, moved bookings, stopped messages

Additive only: new tables, and new columns that are empty or have a default.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-24 08:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0035'
down_revision: str | None = '0034'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
WHEN = sa.DateTime(timezone=True)


def _timestamps() -> list[sa.Column]:
    return [sa.Column("created_at", WHEN, server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", WHEN, server_default=sa.func.now(), nullable=False)]


def upgrade() -> None:
    op.create_table(
        "business_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("expires_at", WHEN, nullable=True),
        sa.Column("accepted_at", WHEN, nullable=True),
        sa.Column("removed_at", WHEN, nullable=True),
        sa.Column("invited_by", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE",
                                name=op.f("fk_business_members_business_id_businesses")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE",
                                name=op.f("fk_business_members_user_id_users")),
        sa.ForeignKeyConstraint(["invited_by"], ["users.id"], ondelete="SET NULL",
                                name=op.f("fk_business_members_invited_by_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_members")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_business_members_token_hash")),
    )
    op.create_index(op.f("ix_business_members_business_id"), "business_members", ["business_id"])
    current = sa.text("removed_at IS NULL")
    op.create_index("uq_business_members_business_email_open", "business_members", ["business_id", "email"],
                    unique=True, postgresql_where=current, sqlite_where=current)
    op.create_index("uq_business_members_user_open", "business_members", ["user_id"],
                    unique=True, postgresql_where=current, sqlite_where=current)

    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completion_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cost_micros", sa.BigInteger(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("data", JSON, nullable=False),
        sa.Column("occurred_at", WHEN, server_default=sa.func.now(), nullable=False),
        sa.Column("voided_at", WHEN, nullable=True),
        sa.Column("void_reason", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE",
                                name=op.f("fk_usage_events_business_id_businesses")),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL",
                                name=op.f("fk_usage_events_actor_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usage_events")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_usage_events_idempotency_key")),
    )
    op.create_index("ix_usage_events_business_kind_time", "usage_events", ["business_id", "kind", "occurred_at"])
    op.create_index("ix_usage_events_kind_time", "usage_events", ["kind", "occurred_at"])

    op.create_table(
        "unanswered_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("question", sa.String(length=1000), nullable=False),
        sa.Column("question_key", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("times_asked", sa.Integer(), nullable=False),
        sa.Column("last_asked_at", WHEN, server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("knowledge_entry_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", WHEN, nullable=True),
        sa.Column("resolved_by", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE",
                                name=op.f("fk_unanswered_questions_business_id_businesses")),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.id"], ondelete="SET NULL",
                                name=op.f("fk_unanswered_questions_conversation_id_chat_conversations")),
        sa.ForeignKeyConstraint(["knowledge_entry_id"], ["knowledge_entries.id"], ondelete="SET NULL",
                                name=op.f("fk_unanswered_questions_knowledge_entry_id_knowledge_entries")),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL",
                                name=op.f("fk_unanswered_questions_resolved_by_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_unanswered_questions")),
    )
    waiting = sa.text("status = 'open'")
    op.create_index("uq_unanswered_questions_open", "unanswered_questions", ["business_id", "question_key"],
                    unique=True, postgresql_where=waiting, sqlite_where=waiting)
    op.create_index("ix_unanswered_questions_business_status", "unanswered_questions",
                    ["business_id", "status", "last_asked_at"])

    op.create_table(
        "message_stops",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("address_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", WHEN, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE",
                                name=op.f("fk_message_stops_business_id_businesses")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_stops")),
        sa.UniqueConstraint("business_id", "address_hash", name=op.f("uq_message_stops_business_id_address_hash")),
    )

    with op.batch_alter_table("chat_conversations") as batch:
        batch.add_column(sa.Column("booking_state", JSON, server_default="{}", nullable=False))
    with op.batch_alter_table("chatbot_settings") as batch:
        batch.add_column(sa.Column("question_notified_at", WHEN, nullable=True))
    with op.batch_alter_table("contacts") as batch:
        batch.add_column(sa.Column("messages_stopped_at", WHEN, nullable=True))
        batch.add_column(sa.Column("messages_stopped_by", sa.String(length=16), nullable=True))
    with op.batch_alter_table("appointments") as batch:
        batch.add_column(sa.Column("source", sa.String(length=16), server_default="website", nullable=False))
        batch.add_column(sa.Column("reschedule_count", sa.Integer(), server_default="0", nullable=False))
        batch.add_column(sa.Column("rescheduled_at", WHEN, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("appointments") as batch:
        batch.drop_column("rescheduled_at")
        batch.drop_column("reschedule_count")
        batch.drop_column("source")
    with op.batch_alter_table("contacts") as batch:
        batch.drop_column("messages_stopped_by")
        batch.drop_column("messages_stopped_at")
    with op.batch_alter_table("chatbot_settings") as batch:
        batch.drop_column("question_notified_at")
    with op.batch_alter_table("chat_conversations") as batch:
        batch.drop_column("booking_state")
    op.drop_table("message_stops")
    op.drop_table("unanswered_questions")
    op.drop_table("usage_events")
    op.drop_table("business_members")
