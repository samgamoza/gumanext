"""campaigns by country, business-register fields, country contact rules and contact consents

* `discovery_campaigns.country` (default PH, so every existing campaign keeps working as before).
* `businesses.registry_id`, `legal_form`, `sole_trader`, `activity_code`: facts an official register gives.
* `country_contact_rules`: how each channel may reach each kind of business in a country.
* `contact_consents`: what a business agreed to, with evidence; withdrawn, never deleted.
* the `brreg` discovery source (Norway's business register) in the source CHECK constraints.

Downgrade relabels `brreg` businesses and runs `manual` (their `source_ref` keeps "brreg:<orgnr>").

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-21 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0026'
down_revision: str | None = '0025'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_SOURCES = ("manual", "csv_import", "dti", "chamber", "yellow_pages", "google_business", "facebook", "sec",
               "osm", "fixture")
NEW_SOURCES = OLD_SOURCES + ("brreg",)
CHANNELS = ("email", "sms", "human_call", "ai_call")
SUBJECTS = ("company", "sole_trader")
RULES = ("allowed", "consent_required", "blocked")
CONSENT_SOURCES = ("callback_request", "interested_on_call", "dialer_recorded", "staff_recorded", "inbound_request")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _set_check(table: str, column: str, constraint: str, values: tuple[str, ...]) -> None:
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"  # SQLite: copy-and-move
    with op.batch_alter_table(table, recreate=recreate) as batch:
        batch.drop_constraint(op.f(f"ck_{table}_{constraint}"), type_="check")
        batch.create_check_constraint(constraint, _in(column, values))


def upgrade() -> None:
    with op.batch_alter_table("discovery_campaigns") as batch:
        batch.add_column(sa.Column("country", sa.String(length=2), nullable=False, server_default="PH"))
    with op.batch_alter_table("businesses") as batch:
        batch.add_column(sa.Column("registry_id", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("legal_form", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("sole_trader", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("activity_code", sa.String(length=16), nullable=True))
    _set_check("businesses", "source", "discoverysource", NEW_SOURCES)
    _set_check("discovery_runs", "source", "discoverysource", NEW_SOURCES)

    op.create_table(
        "country_contact_rules",
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=32), nullable=False),
        sa.Column("rule", sa.String(length=32), nullable=False),
        sa.Column("screening", sa.String(length=300), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("suggested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"),
                  nullable=False),
        sa.CheckConstraint(_in("channel", CHANNELS), name=op.f("ck_country_contact_rules_contactchannel")),
        sa.CheckConstraint(_in("subject", SUBJECTS), name=op.f("ck_country_contact_rules_contactsubject")),
        sa.CheckConstraint(_in("rule", RULES), name=op.f("ck_country_contact_rules_contactrulekind")),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"],
                                name=op.f("fk_country_contact_rules_reviewed_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_country_contact_rules")),
        sa.UniqueConstraint("country", "channel", "subject",
                            name=op.f("uq_country_contact_rules_country_channel_subject")),
    )
    op.create_index(op.f("ix_country_contact_rules_country"), "country_contact_rules", ["country"])

    op.create_table(
        "contact_consents",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by", sa.Uuid(), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_reason", sa.String(length=200), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"),
                  nullable=False),
        sa.CheckConstraint(_in("channel", CHANNELS), name=op.f("ck_contact_consents_contactchannel")),
        sa.CheckConstraint(_in("source", CONSENT_SOURCES), name=op.f("ck_contact_consents_consentsource")),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"],
                                name=op.f("fk_contact_consents_business_id_businesses"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name=op.f("fk_contact_consents_recorded_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_consents")),
    )
    op.create_index("ix_contact_consents_business_channel", "contact_consents", ["business_id", "channel"])


def downgrade() -> None:
    op.drop_index("ix_contact_consents_business_channel", table_name="contact_consents")
    op.drop_table("contact_consents")
    op.drop_index(op.f("ix_country_contact_rules_country"), table_name="country_contact_rules")
    op.drop_table("country_contact_rules")
    op.execute("UPDATE businesses SET source = 'manual' WHERE source = 'brreg'")
    op.execute("UPDATE discovery_runs SET source = 'manual' WHERE source = 'brreg'")
    _set_check("discovery_runs", "source", "discoverysource", OLD_SOURCES)
    _set_check("businesses", "source", "discoverysource", OLD_SOURCES)
    with op.batch_alter_table("businesses") as batch:
        batch.drop_column("activity_code")
        batch.drop_column("sole_trader")
        batch.drop_column("legal_form")
        batch.drop_column("registry_id")
    with op.batch_alter_table("discovery_campaigns") as batch:
        batch.drop_column("country")
