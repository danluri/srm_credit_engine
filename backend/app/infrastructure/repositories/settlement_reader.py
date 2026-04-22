"""Raw-SQL reader for the Settlement Statement report.

Per ADR-004 we bypass the ORM here. The ORM's eager-loading + object hydration
would allocate per-row Python objects (including list-of-lines for each tx)
and slow the analytical path by 5-10x on large result sets. We build a
parametrized SQL query and stream back flat rows.

Dialect notes
-------------
The query is intentionally written without Postgres-specific ``::`` casts
so the same statement works against SQLite in the integration suite. Filters
are appended only when their value is non-null — avoiding the ``CAST(:param
AS uuid)`` trick we'd otherwise need to satisfy Postgres' strict parameter
typing.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.application.dto.reports import (
    SettlementStatementPage,
    SettlementStatementRow,
)
from app.application.ports.repositories import SettlementStatementReader

_SELECT_COLUMNS = """
SELECT
    t.id                   AS transaction_id,
    t.assignor_id          AS assignor_id,
    a.legal_name           AS assignor_name,
    t.settlement_currency  AS settlement_currency,
    t.total_face_value     AS total_face_value,
    t.total_present_value  AS total_present_value,
    t.total_discount       AS total_discount,
    t.status               AS status,
    CAST(t.settled_at AS DATE)    AS settled_at,
    CAST(t.requested_at AS DATE)  AS requested_at
"""

_FROM_JOIN = """
FROM transactions t
JOIN assignors a ON a.id = t.assignor_id
"""


def _build_where(assignor_id: UUID | None, currency: str | None) -> str:
    """Assemble a safe WHERE clause without string-interpolated user data."""

    clauses = ["CAST(t.requested_at AS DATE) BETWEEN :start_date AND :end_date"]
    if assignor_id is not None:
        clauses.append("t.assignor_id = :assignor_id")
    if currency is not None:
        clauses.append("t.settlement_currency = :currency")
    return "WHERE " + " AND ".join(clauses)


class SqlAlchemySettlementReader(SettlementStatementReader):
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def query(
        self,
        *,
        start_date: date,
        end_date: date,
        assignor_id: UUID | None,
        currency: str | None,
        limit: int,
        offset: int,
    ) -> SettlementStatementPage:
        where = _build_where(assignor_id, currency)
        base_sql = (
            f"{_SELECT_COLUMNS}{_FROM_JOIN}{where} "
            "ORDER BY t.requested_at DESC LIMIT :limit OFFSET :offset"
        )
        count_sql = f"SELECT COUNT(*) {_FROM_JOIN}{where}"

        params: dict[str, object] = {
            "start_date": start_date,
            "end_date": end_date,
            "limit": limit,
            "offset": offset,
        }
        if assignor_id is not None:
            params["assignor_id"] = assignor_id
        if currency is not None:
            params["currency"] = currency

        with self._engine.connect() as conn:
            total = conn.execute(text(count_sql), params).scalar_one()
            rows = conn.execute(text(base_sql), params).mappings().all()

        return SettlementStatementPage(
            rows=[
                SettlementStatementRow(
                    transaction_id=_as_uuid(r["transaction_id"]),
                    assignor_id=_as_uuid(r["assignor_id"]),
                    assignor_name=r["assignor_name"],
                    settlement_currency=r["settlement_currency"],
                    total_face_value=r["total_face_value"],
                    total_present_value=r["total_present_value"],
                    total_discount=r["total_discount"],
                    status=r["status"],
                    settled_at=_as_date(r["settled_at"]),
                    requested_at=_as_required_date(r["requested_at"]),
                )
                for r in rows
            ],
            total=int(total),
            limit=limit,
            offset=offset,
        )


def _as_uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


def _as_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    # Handle datetime objects (fallback for older data or different DB configs)
    from datetime import datetime

    if isinstance(value, datetime):
        return value.date()
    # SQLite returns ISO strings for DATETIME columns in some configurations.
    return date.fromisoformat(str(value)[:10])


def _as_required_date(value: object) -> date:
    if isinstance(value, date):
        return value
    # Handle datetime objects (fallback for older data or different DB configs)
    from datetime import datetime

    if isinstance(value, datetime):
        return value.date()
    # SQLite returns ISO strings for DATETIME columns in some configurations.
    parsed = date.fromisoformat(str(value)[:10])
    if parsed is None:
        raise ValueError("Expected non-null date in required column")
    return parsed
