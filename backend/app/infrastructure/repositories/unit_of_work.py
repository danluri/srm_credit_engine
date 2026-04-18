"""SQLAlchemy-backed UnitOfWork.

Owns a single session for the duration of a business operation.
Commit/rollback are explicit — the session is closed on __exit__.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.application.ports.repositories import UnitOfWork
from app.infrastructure.repositories.sqlalchemy_repositories import (
    SqlAlchemyAssignorRepository,
    SqlAlchemyExchangeRateRepository,
    SqlAlchemyReceivableTypeRepository,
    SqlAlchemyTransactionRepository,
)


class SqlAlchemyUnitOfWork(UnitOfWork):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        self.transactions = SqlAlchemyTransactionRepository(self._session)
        self.exchange_rates = SqlAlchemyExchangeRateRepository(self._session)
        self.receivable_types = SqlAlchemyReceivableTypeRepository(self._session)
        self.assignors = SqlAlchemyAssignorRepository(self._session)
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            if self._session is not None:
                self._session.close()
                self._session = None

    def commit(self) -> None:
        assert self._session is not None, "UoW not entered"
        self._session.commit()

    def rollback(self) -> None:
        if self._session is not None:
            self._session.rollback()
