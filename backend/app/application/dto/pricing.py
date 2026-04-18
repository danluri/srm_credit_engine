"""DTOs for pricing use cases — keep controllers decoupled from domain objects."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PriceReceivableCommand:
    receivable_type_code: str
    face_value_amount: Decimal
    face_value_currency: str
    settlement_currency: str
    issue_date: date
    maturity_date: date
    base_monthly_rate: Decimal


@dataclass(frozen=True, slots=True)
class PricingView:
    present_value_amount: Decimal
    present_value_currency: str
    discount_amount: Decimal
    discount_currency: str
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None


@dataclass(frozen=True, slots=True)
class TransactionLineCommand:
    receivable_type_code: str
    face_value_amount: Decimal
    face_value_currency: str
    issue_date: date
    maturity_date: date
    external_reference: str = ""


@dataclass(frozen=True, slots=True)
class CreateTransactionCommand:
    assignor_id: UUID
    settlement_currency: str
    base_monthly_rate: Decimal
    lines: list[TransactionLineCommand]


@dataclass(frozen=True, slots=True)
class TransactionLineView:
    receivable_id: UUID
    face_value_amount: Decimal
    face_value_currency: str
    present_value_amount: Decimal
    present_value_currency: str
    discount_amount: Decimal
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None


@dataclass(frozen=True, slots=True)
class TransactionView:
    id: UUID
    assignor_id: UUID
    settlement_currency: str
    status: str
    total_present_value: Decimal
    total_face_value: Decimal
    total_discount: Decimal
    version: int
    lines: list[TransactionLineView]
