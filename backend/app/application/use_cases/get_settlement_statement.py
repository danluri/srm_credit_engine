"""GetSettlementStatement — analytical read model (two-layer per spec §3.6).

Skips the domain layer entirely — it's a read-only aggregate of big volumes,
and going through ORM hydration would waste cycles. We use a SQL/query-builder
reader exposed via the SettlementStatementReader port.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.application.dto.reports import SettlementStatementPage
from app.application.ports.repositories import SettlementStatementReader


@dataclass(frozen=True, slots=True)
class GetSettlementStatementQuery:
    start_date: date
    end_date: date
    assignor_id: UUID | None = None
    currency: str | None = None
    limit: int = 50
    offset: int = 0


class GetSettlementStatementUseCase:
    MAX_LIMIT = 500

    def __init__(self, reader: SettlementStatementReader) -> None:
        self._reader = reader

    def execute(self, q: GetSettlementStatementQuery) -> SettlementStatementPage:
        if q.start_date > q.end_date:
            msg = "start_date must be <= end_date"
            raise ValueError(msg)
        limit = min(max(q.limit, 1), self.MAX_LIMIT)
        offset = max(q.offset, 0)
        return self._reader.query(
            start_date=q.start_date,
            end_date=q.end_date,
            assignor_id=q.assignor_id,
            currency=q.currency.upper() if q.currency else None,
            limit=limit,
            offset=offset,
        )
