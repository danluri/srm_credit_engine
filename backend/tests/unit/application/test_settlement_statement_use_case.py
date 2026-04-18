from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from app.application.dto.reports import SettlementStatementRow
from app.application.use_cases.get_settlement_statement import (
    GetSettlementStatementQuery,
    GetSettlementStatementUseCase,
)

from tests.fixtures.fakes import InMemorySettlementReader

pytestmark = pytest.mark.unit


class TestGetSettlementStatement:
    def _reader(self) -> InMemorySettlementReader:
        reader = InMemorySettlementReader()
        reader.rows = [
            SettlementStatementRow(
                transaction_id=uuid4(),
                assignor_id=uuid4(),
                assignor_name="Acme",
                settlement_currency="BRL",
                total_face_value=Decimal("1000"),
                total_present_value=Decimal("950"),
                total_discount=Decimal("50"),
                status="SETTLED",
                settled_at=date(2026, 1, 10),
                requested_at=date(2026, 1, 10),
            ),
            SettlementStatementRow(
                transaction_id=uuid4(),
                assignor_id=uuid4(),
                assignor_name="Beta",
                settlement_currency="USD",
                total_face_value=Decimal("2000"),
                total_present_value=Decimal("1800"),
                total_discount=Decimal("200"),
                status="SETTLED",
                settled_at=date(2026, 2, 15),
                requested_at=date(2026, 2, 15),
            ),
        ]
        return reader

    def test_filters_by_currency(self) -> None:
        uc = GetSettlementStatementUseCase(self._reader())
        page = uc.execute(
            GetSettlementStatementQuery(
                start_date=date(2026, 1, 1),
                end_date=date(2026, 12, 31),
                currency="brl",
            )
        )
        assert page.total == 1
        assert page.rows[0].settlement_currency == "BRL"

    def test_rejects_inverted_date_range(self) -> None:
        uc = GetSettlementStatementUseCase(self._reader())
        with pytest.raises(ValueError, match="start_date"):
            uc.execute(
                GetSettlementStatementQuery(
                    start_date=date(2026, 2, 1),
                    end_date=date(2026, 1, 1),
                )
            )

    def test_clamps_limit(self) -> None:
        uc = GetSettlementStatementUseCase(self._reader())
        page = uc.execute(
            GetSettlementStatementQuery(
                start_date=date(2026, 1, 1),
                end_date=date(2026, 12, 31),
                limit=10_000,
            )
        )
        assert page.limit == GetSettlementStatementUseCase.MAX_LIMIT
