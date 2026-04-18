from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app.application.dto.pricing import PriceReceivableCommand
from app.application.use_cases.price_receivable import PriceReceivableUseCase
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.exceptions.domain_errors import (
    ExchangeRateNotFoundError,
    UnknownReceivableTypeError,
)
from app.domain.services.pricing import PricingStrategyRegistry

from tests.fixtures.fakes import InMemoryExchangeRateRepository

pytestmark = pytest.mark.unit


def _registry_with_defaults() -> PricingStrategyRegistry:
    return PricingStrategyRegistry.default()


class TestPriceReceivableUseCase:
    def test_prices_same_currency_without_fx(self) -> None:
        uc = PriceReceivableUseCase(
            strategy_registry=_registry_with_defaults(),
            exchange_rates=InMemoryExchangeRateRepository(),
        )
        view = uc.execute(
            PriceReceivableCommand(
                receivable_type_code="DUPLICATA_MERCANTIL",
                face_value_amount=Decimal("10000"),
                face_value_currency="BRL",
                settlement_currency="BRL",
                issue_date=date(2026, 1, 1),
                maturity_date=date(2026, 3, 2),
                base_monthly_rate=Decimal("0.01"),
            )
        )
        assert view.present_value_currency == "BRL"
        assert view.applied_exchange_rate is None
        assert view.effective_monthly_rate == Decimal("0.025")

    def test_cross_currency_requires_fx_rate(self) -> None:
        rates = InMemoryExchangeRateRepository()
        uc = PriceReceivableUseCase(
            strategy_registry=_registry_with_defaults(),
            exchange_rates=rates,
        )
        with pytest.raises(ExchangeRateNotFoundError):
            uc.execute(
                PriceReceivableCommand(
                    receivable_type_code="DUPLICATA_MERCANTIL",
                    face_value_amount=Decimal("100"),
                    face_value_currency="USD",
                    settlement_currency="BRL",
                    issue_date=date(2026, 1, 1),
                    maturity_date=date(2026, 2, 1),
                    base_monthly_rate=Decimal("0.01"),
                )
            )

    def test_cross_currency_uses_latest_rate(self) -> None:
        rates = InMemoryExchangeRateRepository()
        rates.save(
            ExchangeRate(
                base_currency="USD",
                quote_currency="BRL",
                rate=Decimal("5.00"),
                quoted_at=datetime.now(UTC),
            )
        )
        uc = PriceReceivableUseCase(
            strategy_registry=_registry_with_defaults(),
            exchange_rates=rates,
        )
        view = uc.execute(
            PriceReceivableCommand(
                receivable_type_code="DUPLICATA_MERCANTIL",
                face_value_amount=Decimal("100"),
                face_value_currency="USD",
                settlement_currency="BRL",
                issue_date=date(2026, 1, 1),
                maturity_date=date(2026, 2, 1),
                base_monthly_rate=Decimal("0.01"),
            )
        )
        assert view.present_value_currency == "BRL"
        assert view.applied_exchange_rate == Decimal("5.00")

    def test_unknown_type_raises(self) -> None:
        uc = PriceReceivableUseCase(
            strategy_registry=_registry_with_defaults(),
            exchange_rates=InMemoryExchangeRateRepository(),
        )
        with pytest.raises(UnknownReceivableTypeError):
            uc.execute(
                PriceReceivableCommand(
                    receivable_type_code="NFT_RECEIVABLE",
                    face_value_amount=Decimal("1000"),
                    face_value_currency="BRL",
                    settlement_currency="BRL",
                    issue_date=date(2026, 1, 1),
                    maturity_date=date(2026, 2, 1),
                    base_monthly_rate=Decimal("0.01"),
                )
            )
