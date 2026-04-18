"""TDD tests for the Transaction aggregate root.

A Transaction represents a settlement batch — one or more receivables bought
from one Assignor in one currency, all priced together. It is the
transactional unit of work for ACID liquidation.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from app.domain.entities.transaction import (
    Transaction,
    TransactionLine,
    TransactionStatus,
)
from app.domain.events.transaction_events import (
    TransactionCreated,
    TransactionLiquidated,
)
from app.domain.exceptions.domain_errors import (
    ConcurrencyConflictError,
    CurrencyMismatchError,
    TransactionStateError,
)
from app.domain.value_objects.money import Money

pytestmark = pytest.mark.unit


def _line(face: str = "1000", pv: str = "950", currency: str = "BRL") -> TransactionLine:
    return TransactionLine(
        receivable_id=uuid4(),
        face_value=Money(face, currency),
        present_value=Money(pv, currency),
        discount=Money(str(Decimal(face) - Decimal(pv)), currency),
        effective_monthly_rate=Decimal("0.025"),
        applied_exchange_rate=None,
    )


class TestTransactionCreation:
    def test_starts_in_pending_status_and_emits_created_event(self) -> None:
        tx = Transaction.open(
            assignor_id=uuid4(),
            settlement_currency="BRL",
            lines=[_line()],
            requested_at=datetime.now(UTC),
        )
        assert tx.status == TransactionStatus.PENDING
        assert any(isinstance(e, TransactionCreated) for e in tx.pull_events())

    def test_empty_lines_rejected(self) -> None:
        with pytest.raises(TransactionStateError, match="at least one line"):
            Transaction.open(
                assignor_id=uuid4(),
                settlement_currency="BRL",
                lines=[],
                requested_at=datetime.now(UTC),
            )

    def test_all_lines_must_match_settlement_currency(self) -> None:
        with pytest.raises(CurrencyMismatchError):
            Transaction.open(
                assignor_id=uuid4(),
                settlement_currency="BRL",
                lines=[_line(currency="BRL"), _line(currency="USD")],
                requested_at=datetime.now(UTC),
            )

    def test_totals_sum_lines(self) -> None:
        tx = Transaction.open(
            assignor_id=uuid4(),
            settlement_currency="BRL",
            lines=[_line("1000", "900"), _line("2000", "1800")],
            requested_at=datetime.now(UTC),
        )
        assert tx.total_face_value == Money("3000", "BRL")
        assert tx.total_present_value == Money("2700", "BRL")
        assert tx.total_discount == Money("300", "BRL")


class TestTransactionLiquidation:
    def _tx(self) -> Transaction:
        return Transaction.open(
            assignor_id=uuid4(),
            settlement_currency="BRL",
            lines=[_line()],
            requested_at=datetime.now(UTC),
        )

    def test_liquidation_moves_to_settled_and_emits_event(self) -> None:
        tx = self._tx()
        _ = tx.pull_events()
        tx.liquidate(settled_at=datetime.now(UTC))
        assert tx.status == TransactionStatus.SETTLED
        events = tx.pull_events()
        assert any(isinstance(e, TransactionLiquidated) for e in events)

    def test_cannot_liquidate_twice(self) -> None:
        tx = self._tx()
        tx.liquidate(settled_at=datetime.now(UTC))
        with pytest.raises(TransactionStateError, match="already settled"):
            tx.liquidate(settled_at=datetime.now(UTC))

    def test_cannot_cancel_after_liquidation(self) -> None:
        tx = self._tx()
        tx.liquidate(settled_at=datetime.now(UTC))
        with pytest.raises(TransactionStateError):
            tx.cancel(reason="test")

    def test_cancel_from_pending(self) -> None:
        tx = self._tx()
        tx.cancel(reason="cedente desistiu")
        assert tx.status == TransactionStatus.CANCELLED


class TestOptimisticLocking:
    def test_version_starts_at_zero_and_increments_on_mutation(self) -> None:
        tx = Transaction.open(
            assignor_id=uuid4(),
            settlement_currency="BRL",
            lines=[_line()],
            requested_at=datetime.now(UTC),
        )
        assert tx.version == 0
        tx.liquidate(settled_at=datetime.now(UTC))
        assert tx.version == 1

    def test_assert_version_raises_on_mismatch(self) -> None:
        tx = Transaction.open(
            assignor_id=uuid4(),
            settlement_currency="BRL",
            lines=[_line()],
            requested_at=datetime.now(UTC),
        )
        with pytest.raises(ConcurrencyConflictError):
            tx.assert_version_is(99)
