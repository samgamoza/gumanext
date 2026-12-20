"""payments: one row per checkout for a period of a plan

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-20 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0020'
down_revision: str | None = '0019'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'payments',
        sa.Column('customer_id', sa.Uuid(), nullable=False),
        sa.Column('plan_code', sa.Enum('free', 'professional', 'business', 'ai', 'voice_ai', name='plancode',
                                       native_enum=False, create_constraint=True, length=32), nullable=False),
        sa.Column('purpose', sa.Enum('upgrade', 'renewal', name='paymentpurpose', native_enum=False,
                                     create_constraint=True, length=32), nullable=False),
        sa.Column('status', sa.Enum('pending', 'paid', 'expired', name='paymentstatus', native_enum=False,
                                    create_constraint=True, length=32), nullable=False),
        sa.Column('amount_cents', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('provider_ref', sa.String(length=255), nullable=True),
        sa.Column('checkout_url', sa.String(length=1000), nullable=True),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'),
                  nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'),
                  nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], name=op.f('fk_payments_customer_id_customers'),
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['plan_code'], ['plans.code'], name=op.f('fk_payments_plan_code_plans')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_payments')),
        sa.UniqueConstraint('provider_ref', name=op.f('uq_payments_provider_ref')),
    )
    op.create_index('ix_payments_customer_id_status', 'payments', ['customer_id', 'status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_payments_customer_id_status', table_name='payments')
    op.drop_table('payments')
