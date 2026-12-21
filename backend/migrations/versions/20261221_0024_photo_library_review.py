"""library photographs are reviewed before use: review status, and the scene each one was asked to show

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-21 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0024'
down_revision: str | None = '0023'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('media_assets', schema=None) as batch_op:
        # Everything already in the library (artwork, owners' uploads) stays usable.
        batch_op.add_column(sa.Column('review_status', sa.String(length=16), server_default='approved',
                                      nullable=False))
        batch_op.add_column(sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('variant', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('scene', sa.String(length=500), nullable=True))
        batch_op.create_index(batch_op.f('ix_media_assets_review_status'), ['review_status'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('media_assets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_media_assets_review_status'))
        batch_op.drop_column('scene')
        batch_op.drop_column('variant')
        batch_op.drop_column('reviewed_at')
        batch_op.drop_column('review_status')
