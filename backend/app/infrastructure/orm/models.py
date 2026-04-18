"""ORM models — intentionally decoupled from domain entities.

Mapping is done by repository implementations (not SQLAlchemy ``Mapped``
hydration into domain objects) so the domain stays persistence-ignorant.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.orm.base import Base

# SQLAlchemy 2.0+ ``Uuid`` auto-maps to PostgreSQL's UUID type and to
# CHAR(32) on SQLite. This keeps prod-fidelity while allowing the test
# suite to run against in-memory SQLite with no schema diffs.
PgUUID = Uuid


class AssignorORM(Base):
    __tablename__ = "assignors"

    id: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_id: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    country: Mapped[str] = mapped_column(CHAR(2), nullable=False, default="BR")
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CurrencyORM(Base):
    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(CHAR(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    exponent: Mapped[int] = mapped_column(Integer, nullable=False, default=2)


class ReceivableTypeORM(Base):
    __tablename__ = "receivable_types"

    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    monthly_spread: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)

    __table_args__ = (
        CheckConstraint("monthly_spread >= 0", name="spread_non_negative"),
    )


class ExchangeRateORM(Base):
    __tablename__ = "exchange_rates"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    base_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    quote_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    quoted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")

    __table_args__ = (
        CheckConstraint("rate > 0", name="rate_positive"),
        CheckConstraint("base_currency <> quote_currency", name="different_currencies"),
        Index("ix_exchange_rates_pair_time", "base_currency", "quote_currency", "quoted_at"),
    )


class TransactionORM(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True)
    assignor_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assignors.id"), nullable=False
    )
    settlement_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    total_face_value: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    total_present_value: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    total_discount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    lines: Mapped[list[TransactionLineORM]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','SETTLED','CANCELLED')", name="status_enum"
        ),
        Index("ix_transactions_requested_at", "requested_at"),
        Index("ix_transactions_assignor", "assignor_id"),
    )


class TransactionLineORM(Base):
    __tablename__ = "transaction_lines"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
    )
    receivable_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), nullable=False, unique=True
    )
    face_value_amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    face_value_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code"), nullable=False
    )
    present_value_amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    present_value_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code"), nullable=False
    )
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    discount_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code"), nullable=False
    )
    effective_monthly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False)
    applied_exchange_rate: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)

    transaction: Mapped[TransactionORM] = relationship(back_populates="lines")
