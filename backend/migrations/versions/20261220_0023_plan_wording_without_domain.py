"""the Free plan's description no longer names a domain

Earlier defaults named the product or the site domain, and both have changed. The description now reads the
same whatever the domain is, so a future domain change needs no migration.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-20 23:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0023'
down_revision: str | None = '0022'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW = "Hosted website on a free GumaNext address."


def upgrade() -> None:
    # Only the untouched defaults, whichever name or domain they carried: a description staff rewrote is left alone.
    plans = sa.table('plans', sa.column('description', sa.Text()))
    op.get_bind().execute(
        sa.update(plans)
        .where(sa.or_(plans.c.description.like("Hosted website on a % subdomain."),
                      plans.c.description.like("Hosted website on a % address.")))
        .values(description=NEW)
    )


def downgrade() -> None:
    pass  # the earlier wording named a domain that no longer applies; nothing to restore
