"""how a business was tied to its official register entry

`businesses.registry_match`: "register" when it came from the register, or the proof that a map listing is the
same business: "phone", "website" or "postcode". Businesses already imported from Norway's register are marked.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-21 17:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0028'
down_revision: str | None = '0027'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.add_column(sa.Column("registry_match", sa.String(length=16), nullable=True))
    op.execute("UPDATE businesses SET registry_match = 'register', source_license = 'NLOD-2.0' WHERE source = 'brreg'")


def downgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.drop_column("registry_match")
