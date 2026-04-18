"""Repository interfaces (ports) — owned by the application layer, implemented
by infrastructure. Following hexagonal architecture.

All repositories are synchronous for this MVP; the HTTP layer wraps them in a
thread-pool via FastAPI so async support is still available at the edge.
Moving repositories to async is a future concern tracked in ADR-003.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Protocol
from uuid import UUID

from app.domain.entities.assignor import Assignor
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable_type import ReceivableType
from app.domain.entities.transaction import Transaction


class AssignorRepository(ABC):
    @abstractmethod
    def get(self, assignor_id: UUID) -> Assignor | None: ...

    @abstractmethod
    def list(self) -> list[Assignor]: ...

    @abstractmethod
    def save(self, assignor: Assignor) -> None: ...


class ReceivableTypeRepository(ABC):
    @abstractmethod
    def get(self, code: str) -> ReceivableType | None: ...

    @abstractmethod
    def list(self) -> list[ReceivableType]: ...


class ExchangeRateRepository(ABC):
    @abstractmethod
    def latest(self, base: str, quote: str) -> ExchangeRate | None: ...

    @abstractmethod
    def save(self, rate: ExchangeRate) -> None: ...


class TransactionRepository(ABC):
    @abstractmethod
    def get(self, transaction_id: UUID) -> Transaction | None: ...

    @abstractmethod
    def add(self, transaction: Transaction) -> None:
        """Insert a new transaction. Must persist atomically with its lines."""

    @abstractmethod
    def update_with_version(self, transaction: Transaction, expected_version: int) -> None:
        """Update using optimistic locking. Raises ConcurrencyConflictError on mismatch."""


class UnitOfWork(Protocol):
    """Transactional boundary. Implementations wrap a DB session/transaction."""

    transactions: TransactionRepository
    exchange_rates: ExchangeRateRepository
    receivable_types: ReceivableTypeRepository
    assignors: AssignorRepository

    def __enter__(self) -> UnitOfWork: ...
    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class SettlementStatementReader(ABC):
    """Read-model reader for analytical reports.

    Per spec §3.5 we purposely bypass the ORM and hit raw SQL/Query-Builder for
    this path — see ADR-004. This interface keeps the application layer pure.
    """

    @abstractmethod
    def query(
        self,
        *,
        start_date: date,
        end_date: date,
        assignor_id: UUID | None,
        currency: str | None,
        limit: int,
        offset: int,
    ) -> SettlementStatementPage: ...


# imported at bottom to avoid circular alias
from app.application.dto.reports import SettlementStatementPage  # noqa: E402
