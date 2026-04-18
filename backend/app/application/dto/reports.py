"""DTOs for analytical reports. Kept as plain dataclasses so they are framework-free."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SettlementStatementRow:
    transaction_id: UUID
    assignor_id: UUID
    assignor_name: str
    settlement_currency: str
    total_face_value: Decimal
    total_present_value: Decimal
    total_discount: Decimal
    status: str
    settled_at: date | None
    requested_at: date


@dataclass(frozen=True, slots=True)
class SettlementStatementPage:
    rows: list[SettlementStatementRow]
    total: int
    limit: int
    offset: int
