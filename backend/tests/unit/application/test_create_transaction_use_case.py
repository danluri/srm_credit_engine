from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from app.application.dto.pricing import (
    CreateTransactionCommand,
    TransactionLineCommand,
)
from app.application.use_cases.create_transaction import CreateTransactionUseCase
from app.domain.entities.assignor import Assignor
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable_type import ReceivableType
from app.domain.exceptions.domain_errors import (
    ExchangeRateNotFoundError,
    InvalidReceivableError,
    UnknownReceivableTypeError,
)
from app.domain.services.pricing import PricingStrategyRegistry

from tests.fixtures.fakes import FakeUnitOfWork

pytestmark = pytest.mark.unit


def _uow_with_setup() -> FakeUnitOfWork:
    uow = FakeUnitOfWork()
    uow.assignors.save(
        Assignor(
            id=_ASSIGNOR_ID,
            legal_name="Acme LTDA",
            tax_id="00.000.000/0001-00",
        )
    )
    uow.receivable_types.save(
        ReceivableType(
            code="DUPLICATA_MERCANTIL",
            name="Duplicata Mercantil",
            monthly_spread=Decimal("0.015"),
        )
    )
    uow.receivable_types.save(
        ReceivableType(
            code="CHEQUE_PRE_DATADO",
            name="Cheque Pré-datado",
            monthly_spread=Decimal("0.025"),
        )
    )
    return uow


_ASSIGNOR_ID = uuid4()


class TestCreateTransactionUseCase:
    def test_creates_and_settles_transaction_atomically(self) -> None:
        uow = _uow_with_setup()
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )

        view = uc.execute(
            CreateTransactionCommand(
                assignor_id=_ASSIGNOR_ID,
                settlement_currency="BRL",
                base_monthly_rate=Decimal("0.01"),
                lines=[
                    TransactionLineCommand(
                        receivable_type_code="DUPLICATA_MERCANTIL",
                        face_value_amount=Decimal("10000"),
                        face_value_currency="BRL",
                        issue_date=date(2026, 1, 1),
                        maturity_date=date(2026, 3, 2),
                    )
                ],
            )
        )
        assert view.status == "SETTLED"
        assert view.version == 1  # open=0 → liquidate=1
        assert uow.committed is True
        assert uow.transactions.get(view.id) is not None

    def test_rejects_unknown_assignor(self) -> None:
        uow = _uow_with_setup()
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )
        with pytest.raises(InvalidReceivableError):
            uc.execute(
                CreateTransactionCommand(
                    assignor_id=uuid4(),
                    settlement_currency="BRL",
                    base_monthly_rate=Decimal("0.01"),
                    lines=[
                        TransactionLineCommand(
                            receivable_type_code="DUPLICATA_MERCANTIL",
                            face_value_amount=Decimal("1000"),
                            face_value_currency="BRL",
                            issue_date=date(2026, 1, 1),
                            maturity_date=date(2026, 2, 1),
                        )
                    ],
                )
            )
        assert uow.committed is False

    def test_rejects_unknown_receivable_type(self) -> None:
        uow = _uow_with_setup()
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )
        with pytest.raises(UnknownReceivableTypeError):
            uc.execute(
                CreateTransactionCommand(
                    assignor_id=_ASSIGNOR_ID,
                    settlement_currency="BRL",
                    base_monthly_rate=Decimal("0.01"),
                    lines=[
                        TransactionLineCommand(
                            receivable_type_code="CRYPTO",
                            face_value_amount=Decimal("1000"),
                            face_value_currency="BRL",
                            issue_date=date(2026, 1, 1),
                            maturity_date=date(2026, 2, 1),
                        )
                    ],
                )
            )

    def test_cross_currency_with_fx_rate(self) -> None:
        uow = _uow_with_setup()
        uow.exchange_rates.save(
            ExchangeRate("USD", "BRL", Decimal("5.00"), datetime.now(UTC))
        )
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )
        view = uc.execute(
            CreateTransactionCommand(
                assignor_id=_ASSIGNOR_ID,
                settlement_currency="BRL",
                base_monthly_rate=Decimal("0.01"),
                lines=[
                    TransactionLineCommand(
                        receivable_type_code="DUPLICATA_MERCANTIL",
                        face_value_amount=Decimal("100"),
                        face_value_currency="USD",
                        issue_date=date(2026, 1, 1),
                        maturity_date=date(2026, 2, 1),
                    )
                ],
            )
        )
        assert view.lines[0].applied_exchange_rate == Decimal("5.00")
        assert view.settlement_currency == "BRL"

    def test_cross_currency_without_fx_rolls_back(self) -> None:
        uow = _uow_with_setup()
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )
        with pytest.raises(ExchangeRateNotFoundError):
            uc.execute(
                CreateTransactionCommand(
                    assignor_id=_ASSIGNOR_ID,
                    settlement_currency="BRL",
                    base_monthly_rate=Decimal("0.01"),
                    lines=[
                        TransactionLineCommand(
                            receivable_type_code="DUPLICATA_MERCANTIL",
                            face_value_amount=Decimal("100"),
                            face_value_currency="USD",
                            issue_date=date(2026, 1, 1),
                            maturity_date=date(2026, 2, 1),
                        )
                    ],
                )
            )
        assert uow.committed is False
        assert len(uow.transactions._store) == 0

    def test_empty_lines_rejected(self) -> None:
        uow = _uow_with_setup()
        uc = CreateTransactionUseCase(
            uow_factory=lambda: uow,
            strategy_registry=PricingStrategyRegistry.default(),
        )
        with pytest.raises(InvalidReceivableError):
            uc.execute(
                CreateTransactionCommand(
                    assignor_id=_ASSIGNOR_ID,
                    settlement_currency="BRL",
                    base_monthly_rate=Decimal("0.01"),
                    lines=[],
                )
            )
