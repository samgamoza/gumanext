"""plan prices in more than one currency, billing settings, and a currency per campaign and subscription

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-21 21:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0030'
down_revision: str | None = '0029'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    now = sa.text("(CURRENT_TIMESTAMP)")
    op.create_table(
        "billing_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("enabled_currencies", JSON, nullable=False),
        sa.Column("default_currency", sa.String(length=3), nullable=False),
        sa.Column("centavos_per_usd", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL",
                                name=op.f("fk_billing_settings_updated_by_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_billing_settings")),
    )
    op.add_column("plans", sa.Column("other_prices", JSON, server_default="{}", nullable=False))
    op.add_column("discovery_campaigns", sa.Column("currency", sa.String(length=3), nullable=True))
    # Everyone who has paid so far paid in pesos.
    op.add_column("subscriptions", sa.Column("currency", sa.String(length=3), server_default="PHP", nullable=False))
    op.add_column("payments", sa.Column("price_cents", sa.Integer(), nullable=True))
    op.add_column("payments", sa.Column("price_currency", sa.String(length=3), nullable=True))


def downgrade() -> None:
    op.drop_column("payments", "price_currency")
    op.drop_column("payments", "price_cents")
    op.drop_column("subscriptions", "currency")
    op.drop_column("discovery_campaigns", "currency")
    op.drop_column("plans", "other_prices")
    op.drop_table("billing_settings")
