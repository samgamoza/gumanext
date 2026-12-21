"""new starting prices for plans still at the old placeholder ones (founder/pricing.md)

A price an admin has changed in Settings is left alone. Plan names, features and which plans are offered come
from the catalog, which is seeded on every deploy.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-21 23:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0031'
down_revision: str | None = '0030'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PLANS = sa.table("plans", sa.column("code", sa.String), sa.column("price_monthly_cents", sa.Integer),
                 sa.column("other_prices", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")))
# plan: (old pesos, new pesos, old dollars, new dollars), in cents
PRICES = {"professional": (49900, 64900, 800, 1000), "business": (149900, 184900, 2300, 2900),
          "voice_ai": (499900, 499900, 7800, 7900)}


def _move(old: int, new: int, old_usd: int, new_usd: int) -> None:
    db = op.get_bind()
    for code, prices in PRICES.items():
        # sa.String compares as text on PostgreSQL too, where the code may be a native enum.
        row = db.execute(sa.select(PLANS.c.price_monthly_cents, PLANS.c.other_prices)
                         .where(sa.cast(PLANS.c.code, sa.String) == code)).first()
        if row is None:
            continue
        other = dict(row.other_prices or {})
        if other.get("USD") == prices[old_usd]:
            other["USD"] = prices[new_usd]
        pesos = prices[new] if row.price_monthly_cents == prices[old] else row.price_monthly_cents
        db.execute(PLANS.update().where(sa.cast(PLANS.c.code, sa.String) == code)
                   .values(price_monthly_cents=pesos, other_prices=other))


def upgrade() -> None:
    _move(0, 1, 2, 3)


def downgrade() -> None:
    _move(1, 0, 3, 2)
