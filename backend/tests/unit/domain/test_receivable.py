"""TDD tests for Receivable and ReceivableType."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.domain.entities.receivable import Receivable
from app.domain.entities.receivable_type import ReceivableType
from app.domain.exceptions.domain_errors import InvalidReceivableError
from app.domain.value_objects.money import Money

pytestmark = pytest.mark.unit


class TestReceivableType:
    def test_creates_with_code_name_and_spread(self) -> None:
        rt = ReceivableType(
            code="DUPLICATA_MERCANTIL",
            name="Duplicata Mercantil",
            monthly_spread=Decimal("0.015"),
        )
        assert rt.code == "DUPLICATA_MERCANTIL"
        assert rt.monthly_spread == Decimal("0.015")

    def test_rejects_negative_spread(self) -> None:
        with pytest.raises(InvalidReceivableError, match="spread"):
            ReceivableType("X", "X", Decimal("-0.01"))

    def test_rejects_empty_code(self) -> None:
        with pytest.raises(InvalidReceivableError):
            ReceivableType("", "X", Decimal("0.01"))

    def test_normalizes_code_uppercase(self) -> None:
        rt = ReceivableType("duplicata_mercantil", "Duplicata", Decimal("0.015"))
        assert rt.code == "DUPLICATA_MERCANTIL"


class TestReceivable:
    def _face(self) -> Money:
        return Money("10000", "BRL")

    def test_creates_valid_receivable(self) -> None:
        rec = Receivable(
            id=uuid4(),
            assignor_id=uuid4(),
            receivable_type_code="DUPLICATA_MERCANTIL",
            face_value=self._face(),
            issue_date=date.today(),
            maturity_date=date.today() + timedelta(days=60),
            settlement_currency="BRL",
        )
        assert rec.term_in_days == 60

    def test_maturity_must_be_after_issue(self) -> None:
        with pytest.raises(InvalidReceivableError, match="maturity"):
            Receivable(
                id=uuid4(),
                assignor_id=uuid4(),
                receivable_type_code="X",
                face_value=self._face(),
                issue_date=date.today(),
                maturity_date=date.today() - timedelta(days=1),
                settlement_currency="BRL",
            )

    def test_face_value_must_be_positive(self) -> None:
        with pytest.raises(InvalidReceivableError):
            Receivable(
                id=uuid4(),
                assignor_id=uuid4(),
                receivable_type_code="X",
                face_value=Money("0", "BRL"),
                issue_date=date.today(),
                maturity_date=date.today() + timedelta(days=30),
                settlement_currency="BRL",
            )

    def test_term_in_months_uses_days_divided_by_30(self) -> None:
        """60 days term should yield 2.0 months (standard financial convention).

        Business rule from the spec: the spread is expressed per month, so the
        formula (1 + base + spread)^t expects ``t`` in months. Using 30-day
        months keeps arithmetic predictable vs calendar-month heuristics.
        """
        rec = Receivable(
            id=uuid4(),
            assignor_id=uuid4(),
            receivable_type_code="DUPLICATA_MERCANTIL",
            face_value=self._face(),
            issue_date=date(2026, 1, 1),
            maturity_date=date(2026, 3, 2),  # 60 days
            settlement_currency="BRL",
        )
        assert rec.term_in_months() == Decimal("2")

    def test_cross_currency_requires_different_settlement(self) -> None:
        rec = Receivable(
            id=uuid4(),
            assignor_id=uuid4(),
            receivable_type_code="X",
            face_value=Money("100", "BRL"),
            issue_date=date.today(),
            maturity_date=date.today() + timedelta(days=30),
            settlement_currency="USD",
        )
        assert rec.is_cross_currency() is True

    def test_same_currency_is_not_cross(self) -> None:
        rec = Receivable(
            id=uuid4(),
            assignor_id=uuid4(),
            receivable_type_code="X",
            face_value=Money("100", "BRL"),
            issue_date=date.today(),
            maturity_date=date.today() + timedelta(days=30),
            settlement_currency="BRL",
        )
        assert rec.is_cross_currency() is False
