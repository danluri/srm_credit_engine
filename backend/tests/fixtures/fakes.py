"""In-memory fakes for repositories and UoW — used by application-layer unit tests.

These are fast, deterministic, and mirror the ports' contracts exactly. If a
repository contract changes, these fakes must change in lockstep.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as date_t
from uuid import UUID

from app.application.dto.reports import (
    SettlementStatementPage,
    SettlementStatementRow,
)
from app.application.ports.repositories import (
    AssignorRepository,
    ExchangeRateRepository,
    ReceivableTypeRepository,
    SettlementStatementReader,
    TransactionRepository,
    UnitOfWork,
)
from app.domain.entities.assignor import Assignor
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable_type import ReceivableType
from app.domain.entities.transaction import Transaction
from app.domain.exceptions.domain_errors import ConcurrencyConflictError


class InMemoryAssignorRepository(AssignorRepository):
    def __init__(self) -> None:
        self._store: dict[UUID, Assignor] = {}

    def get(self, assignor_id: UUID) -> Assignor | None:
        return self._store.get(assignor_id)

    def list(self) -> list[Assignor]:
        return list(self._store.values())

    def save(self, assignor: Assignor) -> None:
        self._store[assignor.id] = assignor


class InMemoryReceivableTypeRepository(ReceivableTypeRepository):
    def __init__(self) -> None:
        self._store: dict[str, ReceivableType] = {}

    def get(self, code: str) -> ReceivableType | None:
        return self._store.get(code.upper())

    def list(self) -> list[ReceivableType]:
        return list(self._store.values())

    def save(self, rt: ReceivableType) -> None:
        self._store[rt.code] = rt


class InMemoryExchangeRateRepository(ExchangeRateRepository):
    def __init__(self) -> None:
        self._store: dict[tuple[str, str], list[ExchangeRate]] = {}

    def latest(self, base: str, quote: str) -> ExchangeRate | None:
        rates = self._store.get((base.upper(), quote.upper()), [])
        return max(rates, key=lambda r: r.quoted_at) if rates else None

    def save(self, rate: ExchangeRate) -> None:
        key = (rate.base_currency, rate.quote_currency)
        self._store.setdefault(key, []).append(rate)


class InMemoryTransactionRepository(TransactionRepository):
    def __init__(self) -> None:
        self._store: dict[UUID, tuple[Transaction, int]] = {}

    def get(self, transaction_id: UUID) -> Transaction | None:
        rec = self._store.get(transaction_id)
        return rec[0] if rec else None

    def add(self, transaction: Transaction) -> None:
        if transaction.id in self._store:
            raise ValueError(f"Duplicate transaction id {transaction.id}")
        self._store[transaction.id] = (transaction, transaction.version)

    def update_with_version(self, transaction: Transaction, expected_version: int) -> None:
        rec = self._store.get(transaction.id)
        if rec is None:
            raise KeyError(transaction.id)
        if rec[1] != expected_version:
            raise ConcurrencyConflictError(
                f"Tx {transaction.id} version drifted: stored={rec[1]} expected={expected_version}"
            )
        self._store[transaction.id] = (transaction, transaction.version)


@dataclass
class FakeUnitOfWork(UnitOfWork):
    transactions: InMemoryTransactionRepository = field(
        default_factory=InMemoryTransactionRepository
    )
    exchange_rates: InMemoryExchangeRateRepository = field(
        default_factory=InMemoryExchangeRateRepository
    )
    receivable_types: InMemoryReceivableTypeRepository = field(
        default_factory=InMemoryReceivableTypeRepository
    )
    assignors: InMemoryAssignorRepository = field(default_factory=InMemoryAssignorRepository)
    committed: bool = False
    rolled_back: bool = False

    def __enter__(self) -> FakeUnitOfWork:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if exc_type is not None and not self.committed:
            self.rollback()

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


class InMemorySettlementReader(SettlementStatementReader):
    def __init__(self) -> None:
        self.rows: list[SettlementStatementRow] = []

    def query(
        self,
        *,
        start_date: date_t,
        end_date: date_t,
        assignor_id: UUID | None,
        currency: str | None,
        limit: int,
        offset: int,
    ) -> SettlementStatementPage:
        filtered = [
            r
            for r in self.rows
            if start_date <= r.requested_at <= end_date
            and (assignor_id is None or r.assignor_id == assignor_id)
            and (currency is None or r.settlement_currency == currency)
        ]
        page = filtered[offset : offset + limit]
        return SettlementStatementPage(rows=page, total=len(filtered), limit=limit, offset=offset)
