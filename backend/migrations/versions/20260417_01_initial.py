"""initial schema

Revision ID: 20260417_01
Revises:
Create Date: 2026-04-17 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PgUUID

revision: str = "20260417_01"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "currencies",
        sa.Column("code", sa.CHAR(3), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("exponent", sa.Integer, nullable=False, server_default="2"),
    )

    op.create_table(
        "assignors",
        sa.Column("id", PgUUID(as_uuid=True), primary_key=True),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("tax_id", sa.String(30), nullable=False, unique=True),
        sa.Column("country", sa.CHAR(2), nullable=False, server_default="BR"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "receivable_types",
        sa.Column("code", sa.String(50), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("monthly_spread", sa.Numeric(10, 6), nullable=False),
        sa.Column("description", sa.String(500), nullable=False, server_default=""),
        sa.CheckConstraint("monthly_spread >= 0", name="ck_receivable_types_spread_non_negative"),
    )

    op.create_table(
        "exchange_rates",
        sa.Column("id", PgUUID(as_uuid=True), primary_key=True),
        sa.Column("base_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("quote_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("rate", sa.Numeric(20, 8), nullable=False),
        sa.Column("quoted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(50), nullable=False, server_default="manual"),
        sa.CheckConstraint("rate > 0", name="ck_exchange_rates_rate_positive"),
        sa.CheckConstraint(
            "base_currency <> quote_currency",
            name="ck_exchange_rates_different_currencies",
        ),
    )
    op.create_index(
        "ix_exchange_rates_pair_time",
        "exchange_rates",
        ["base_currency", "quote_currency", "quoted_at"],
    )

    op.create_table(
        "transactions",
        sa.Column("id", PgUUID(as_uuid=True), primary_key=True),
        sa.Column("assignor_id", PgUUID(as_uuid=True), sa.ForeignKey("assignors.id"), nullable=False),
        sa.Column("settlement_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_face_value", sa.Numeric(20, 4), nullable=False),
        sa.Column("total_present_value", sa.Numeric(20, 4), nullable=False),
        sa.Column("total_discount", sa.Numeric(20, 4), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("version", sa.Integer, nullable=False, server_default="0"),
        sa.CheckConstraint(
            "status IN ('PENDING','SETTLED','CANCELLED')", name="ck_transactions_status_enum"
        ),
    )
    op.create_index("ix_transactions_requested_at", "transactions", ["requested_at"])
    op.create_index("ix_transactions_assignor", "transactions", ["assignor_id"])

    op.create_table(
        "transaction_lines",
        sa.Column("id", PgUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "transaction_id",
            PgUUID(as_uuid=True),
            sa.ForeignKey("transactions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("receivable_id", PgUUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("face_value_amount", sa.Numeric(20, 4), nullable=False),
        sa.Column("face_value_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("present_value_amount", sa.Numeric(20, 4), nullable=False),
        sa.Column("present_value_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("discount_amount", sa.Numeric(20, 4), nullable=False),
        sa.Column("discount_currency", sa.CHAR(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("effective_monthly_rate", sa.Numeric(10, 6), nullable=False),
        sa.Column("applied_exchange_rate", sa.Numeric(20, 8), nullable=True),
    )

    op.execute(
        """
        INSERT INTO currencies (code, name, exponent) VALUES
          ('BRL', 'Brazilian Real', 2),
          ('USD', 'US Dollar', 2),
          ('EUR', 'Euro', 2)
        """
    )
    op.execute(
        """
        INSERT INTO receivable_types (code, name, monthly_spread, description) VALUES
          ('DUPLICATA_MERCANTIL', 'Duplicata Mercantil', 0.015, 'Trade-based commercial receivable'),
          ('CHEQUE_PRE_DATADO', 'Cheque Pré-datado', 0.025, 'Post-dated personal/business cheque'),
          ('CONTRATO_MUTUO', 'Contrato de Mútuo', 0.035, 'Bilateral private loan contract')
        """
    )


def downgrade() -> None:
    op.drop_table("transaction_lines")
    op.drop_table("transactions")
    op.drop_table("exchange_rates")
    op.drop_table("receivable_types")
    op.drop_table("assignors")
    op.drop_table("currencies")
