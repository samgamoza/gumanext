"""accounts and claims without an email: an owner who claims by SMS code signs in with their mobile number

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-20 21:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0022'
down_revision: str | None = '0021'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.alter_column('email', existing_type=sa.String(length=320), nullable=True)
    with op.batch_alter_table('claims', schema=None) as batch_op:
        batch_op.alter_column('claimant_email', existing_type=sa.String(length=320), nullable=True)


def downgrade() -> None:
    # Accounts and claims made without an email cannot exist in the old schema.
    op.execute("DELETE FROM claims WHERE claimant_email IS NULL")
    op.execute("DELETE FROM users WHERE email IS NULL")
    with op.batch_alter_table('claims', schema=None) as batch_op:
        batch_op.alter_column('claimant_email', existing_type=sa.String(length=320), nullable=False)
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.alter_column('email', existing_type=sa.String(length=320), nullable=False)
