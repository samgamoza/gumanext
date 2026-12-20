"""the Free plan's description names the address, not the old product name

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-20 20:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "Hosted website on a GumaNext subdomain."
NEW = "Hosted website on a gumanext.dev address."


def _swap(old: str, new: str) -> None:
    plans = sa.table('plans', sa.column('description', sa.Text()))
    op.get_bind().execute(sa.update(plans).where(plans.c.description == old).values(description=new))


def upgrade() -> None:
    _swap(OLD, NEW)  # only the untouched default text: a description staff rewrote is left alone


def downgrade() -> None:
    _swap(NEW, OLD)
