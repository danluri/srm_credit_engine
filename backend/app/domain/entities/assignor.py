"""Assignor (Cedente) — the company that sells receivables to the fund."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from app.domain.exceptions.domain_errors import InvalidReceivableError


@dataclass(frozen=True, slots=True)
class Assignor:
    id: UUID
    legal_name: str
    tax_id: str
    country: str = "BR"
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.legal_name.strip():
            raise InvalidReceivableError("Assignor.legal_name is required")
        if not self.tax_id.strip():
            raise InvalidReceivableError("Assignor.tax_id is required")
