"""Transaction — the aggregate root for a settlement batch.

The Transaction is the unit of ACID work: when we persist it, every line,
event, and version bump must commit atomically. The infrastructure layer is
responsible for the DB transaction; this entity only enforces *domain*
invariants and produces events.

Optimistic locking: each mutation increments ``version``. Repositories must
include ``version`` in the UPDATE ... WHERE clause to detect races.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from app.domain.events.transaction_events import (
    DomainEvent,
    TransactionCancelled,
    TransactionCreated,
    TransactionLiquidated,
)
from app.domain.exceptions.domain_errors import (
    ConcurrencyConflictError,
    CurrencyMismatchError,
    TransactionStateError,
)
from app.domain.value_objects.money import Money


class TransactionStatus(StrEnum):
    PENDING = "PENDING"
    SETTLED = "SETTLED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class TransactionLine:
    receivable_id: UUID
    face_value: Money
    present_value: Money
    discount: Money
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None = None


@dataclass(slots=True)
class Transaction:
    id: UUID
    assignor_id: UUID
    settlement_currency: str
    lines: list[TransactionLine]
    status: TransactionStatus
    requested_at: datetime
    settled_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str = ""
    version: int = 0
    _events: list[DomainEvent] = field(default_factory=list, repr=False)

    @classmethod
    def open(
        cls,
        *,
        assignor_id: UUID,
        settlement_currency: str,
        lines: list[TransactionLine],
        requested_at: datetime,
    ) -> Transaction:
        if not lines:
            raise TransactionStateError("A transaction needs at least one line")

        normalized_currency = settlement_currency.upper()
        for line in lines:
            if line.present_value.currency_code != normalized_currency:
                raise CurrencyMismatchError(
                    f"Line {line.receivable_id} is in "
                    f"{line.present_value.currency_code}, expected {normalized_currency}"
                )

        tx_id = uuid4()
        tx = cls(
            id=tx_id,
            assignor_id=assignor_id,
            settlement_currency=normalized_currency,
            lines=list(lines),
            status=TransactionStatus.PENDING,
            requested_at=requested_at,
        )
        tx._events.append(
            TransactionCreated(
                transaction_id=tx_id,
                assignor_id=assignor_id,
                total_face_value=tx.total_face_value,
                total_present_value=tx.total_present_value,
            )
        )
        return tx

    @property
    def total_face_value(self) -> Money:
        total = Money.zero(self.settlement_currency)
        for line in self.lines:
            # face may be in a different currency for cross-currency deals;
            # sum only matches when homogeneous.
            if line.face_value.currency_code == self.settlement_currency:
                total = total + line.face_value
            else:
                # Cross-currency: face is reported separately; return PV total here.
                # Controllers can request the original-currency breakdown if needed.
                total = total + line.present_value
        return total

    @property
    def total_present_value(self) -> Money:
        total = Money.zero(self.settlement_currency)
        for line in self.lines:
            total = total + line.present_value
        return total

    @property
    def total_discount(self) -> Money:
        total = Money.zero(self.settlement_currency)
        for line in self.lines:
            if line.discount.currency_code == self.settlement_currency:
                total = total + line.discount
        return total

    def liquidate(self, *, settled_at: datetime) -> None:
        if self.status == TransactionStatus.SETTLED:
            raise TransactionStateError("Transaction already settled")
        if self.status == TransactionStatus.CANCELLED:
            raise TransactionStateError("Cannot liquidate a cancelled transaction")
        self.status = TransactionStatus.SETTLED
        self.settled_at = settled_at
        self.version += 1
        self._events.append(
            TransactionLiquidated(
                transaction_id=self.id,
                settled_at=settled_at,
                total_present_value=self.total_present_value,
            )
        )

    def cancel(self, *, reason: str) -> None:
        if self.status == TransactionStatus.SETTLED:
            raise TransactionStateError("Cannot cancel a settled transaction")
        if self.status == TransactionStatus.CANCELLED:
            raise TransactionStateError("Transaction already cancelled")
        self.status = TransactionStatus.CANCELLED
        self.cancellation_reason = reason
        self.version += 1
        self._events.append(
            TransactionCancelled(transaction_id=self.id, reason=reason)
        )

    def assert_version_is(self, expected: int) -> None:
        if self.version != expected:
            raise ConcurrencyConflictError(
                f"Expected version {expected}, got {self.version}"
            )

    def pull_events(self) -> list[DomainEvent]:
        events = list(self._events)
        self._events.clear()
        return events
