"""SQLAlchemy implementations of the domain repository ports.

Mapping rules:
- ORM ↔ domain conversions happen in private `_to_domain` / `_to_orm` helpers.
- We never leak ORM objects across the ports.
- Optimistic locking uses ``version`` column + WHERE clause on UPDATE.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.application.ports.repositories import (
    AssignorRepository,
    ExchangeRateRepository,
    ReceivableTypeRepository,
    TransactionRepository,
)
from app.domain.entities.assignor import Assignor
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable_type import ReceivableType
from app.domain.entities.transaction import (
    Transaction,
    TransactionLine,
    TransactionStatus,
)
from app.domain.exceptions.domain_errors import ConcurrencyConflictError
from app.domain.value_objects.money import Money
from app.infrastructure.orm.models import (
    AssignorORM,
    ExchangeRateORM,
    ReceivableTypeORM,
    TransactionLineORM,
    TransactionORM,
)


class SqlAlchemyAssignorRepository(AssignorRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, assignor_id: UUID) -> Assignor | None:
        row = self._s.get(AssignorORM, assignor_id)
        return _assignor_to_domain(row) if row else None

    def list(self) -> list[Assignor]:
        rows = self._s.execute(select(AssignorORM)).scalars().all()
        return [_assignor_to_domain(r) for r in rows]

    def save(self, assignor: Assignor) -> None:
        existing = self._s.get(AssignorORM, assignor.id)
        if existing is None:
            self._s.add(
                AssignorORM(
                    id=assignor.id,
                    legal_name=assignor.legal_name,
                    tax_id=assignor.tax_id,
                    country=assignor.country,
                    is_active=assignor.is_active,
                    created_at=assignor.created_at,
                )
            )
        else:
            existing.legal_name = assignor.legal_name
            existing.tax_id = assignor.tax_id
            existing.country = assignor.country
            existing.is_active = assignor.is_active


class SqlAlchemyReceivableTypeRepository(ReceivableTypeRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, code: str) -> ReceivableType | None:
        row = self._s.get(ReceivableTypeORM, code.upper())
        return _rt_to_domain(row) if row else None

    def list(self) -> list[ReceivableType]:
        rows = self._s.execute(select(ReceivableTypeORM)).scalars().all()
        return [_rt_to_domain(r) for r in rows]


class SqlAlchemyExchangeRateRepository(ExchangeRateRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def latest(self, base: str, quote: str) -> ExchangeRate | None:
        stmt = (
            select(ExchangeRateORM)
            .where(
                ExchangeRateORM.base_currency == base.upper(),
                ExchangeRateORM.quote_currency == quote.upper(),
            )
            .order_by(ExchangeRateORM.quoted_at.desc())
            .limit(1)
        )
        row = self._s.execute(stmt).scalars().first()
        return _rate_to_domain(row) if row else None

    def save(self, rate: ExchangeRate) -> None:
        self._s.add(
            ExchangeRateORM(
                base_currency=rate.base_currency,
                quote_currency=rate.quote_currency,
                rate=rate.rate,
                quoted_at=rate.quoted_at,
                source=rate.source,
            )
        )


class SqlAlchemyTransactionRepository(TransactionRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, transaction_id: UUID) -> Transaction | None:
        row = self._s.get(TransactionORM, transaction_id)
        return _tx_to_domain(row) if row else None

    def add(self, transaction: Transaction) -> None:
        orm = TransactionORM(
            id=transaction.id,
            assignor_id=transaction.assignor_id,
            settlement_currency=transaction.settlement_currency,
            status=transaction.status.value,
            total_face_value=transaction.total_face_value.amount,
            total_present_value=transaction.total_present_value.amount,
            total_discount=transaction.total_discount.amount,
            requested_at=transaction.requested_at,
            settled_at=transaction.settled_at,
            cancelled_at=transaction.cancelled_at,
            cancellation_reason=transaction.cancellation_reason,
            version=transaction.version,
            lines=[
                TransactionLineORM(
                    receivable_id=line.receivable_id,
                    face_value_amount=line.face_value.amount,
                    face_value_currency=line.face_value.currency_code,
                    present_value_amount=line.present_value.amount,
                    present_value_currency=line.present_value.currency_code,
                    discount_amount=line.discount.amount,
                    discount_currency=line.discount.currency_code,
                    effective_monthly_rate=line.effective_monthly_rate,
                    applied_exchange_rate=line.applied_exchange_rate,
                )
                for line in transaction.lines
            ],
        )
        self._s.add(orm)

    def update_with_version(
        self, transaction: Transaction, expected_version: int
    ) -> None:
        stmt = (
            update(TransactionORM)
            .where(
                TransactionORM.id == transaction.id,
                TransactionORM.version == expected_version,
            )
            .values(
                status=transaction.status.value,
                settled_at=transaction.settled_at,
                cancelled_at=transaction.cancelled_at,
                cancellation_reason=transaction.cancellation_reason,
                version=transaction.version,
            )
        )
        result = self._s.execute(stmt)
        rowcount = getattr(result, "rowcount", 0)
        if rowcount == 0:
            raise ConcurrencyConflictError(
                f"Transaction {transaction.id} modified since version {expected_version}"
            )


# ---------- mappers ----------


def _assignor_to_domain(row: AssignorORM) -> Assignor:
    return Assignor(
        id=row.id,
        legal_name=row.legal_name,
        tax_id=row.tax_id,
        country=row.country,
        is_active=row.is_active,
        created_at=_ensure_utc(row.created_at),
    )


def _rt_to_domain(row: ReceivableTypeORM) -> ReceivableType:
    return ReceivableType(
        code=row.code,
        name=row.name,
        monthly_spread=row.monthly_spread,
        description=row.description,
    )


def _rate_to_domain(row: ExchangeRateORM) -> ExchangeRate:
    return ExchangeRate(
        base_currency=row.base_currency,
        quote_currency=row.quote_currency,
        rate=row.rate,
        quoted_at=_ensure_utc(row.quoted_at),
        source=row.source,
    )


def _ensure_utc(value: datetime) -> datetime:
    """Backfill UTC tzinfo on naive datetimes.

    Some DB drivers (notably SQLite in the integration tests) strip timezone
    information when round-tripping ``DateTime(timezone=True)`` columns. We
    treat rows as UTC on read — safe since we always write UTC — to keep the
    domain invariant ``quoted_at.tzinfo is not None`` satisfied.
    """

    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _tx_to_domain(row: TransactionORM) -> Transaction:
    lines = [
        TransactionLine(
            receivable_id=lr.receivable_id,
            face_value=Money(lr.face_value_amount, lr.face_value_currency),
            present_value=Money(lr.present_value_amount, lr.present_value_currency),
            discount=Money(lr.discount_amount, lr.discount_currency),
            effective_monthly_rate=lr.effective_monthly_rate,
            applied_exchange_rate=lr.applied_exchange_rate,
        )
        for lr in row.lines
    ]
    return Transaction(
        id=row.id,
        assignor_id=row.assignor_id,
        settlement_currency=row.settlement_currency,
        lines=lines,
        status=TransactionStatus(row.status),
        requested_at=row.requested_at,
        settled_at=row.settled_at,
        cancelled_at=row.cancelled_at,
        cancellation_reason=row.cancellation_reason,
        version=row.version,
    )
