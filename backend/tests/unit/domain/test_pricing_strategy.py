"""TDD tests for the pricing Strategy Pattern.

Formula (from the spec):
    PV = FV / (1 + base_rate + spread) ^ term_months

For cross-currency deals, apply FX conversion after discounting.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable import Receivable
from app.domain.exceptions.domain_errors import PricingError
from app.domain.services.pricing import (
    ChequePreDatadoStrategy,
    DuplicataMercantilStrategy,
    PricingContext,
    PricingStrategy,
    PricingStrategyRegistry,
)
from app.domain.value_objects.money import Money

pytestmark = pytest.mark.unit


def _receivable(
    *,
    face: Money,
    settlement_currency: str,
    months: int,
    type_code: str,
) -> Receivable:
    today = date(2026, 1, 1)
    return Receivable(
        id=uuid4(),
        assignor_id=uuid4(),
        receivable_type_code=type_code,
        face_value=face,
        issue_date=today,
        maturity_date=today + timedelta(days=30 * months),
        settlement_currency=settlement_currency,
    )


class TestDuplicataMercantilStrategy:
    def test_applies_spread_1_5_percent_monthly(self) -> None:
        """FV=10_000, base=1% a.m., spread=1.5%, t=2m → PV = 10_000 / 1.025^2."""
        rec = _receivable(
            face=Money("10000", "BRL"),
            settlement_currency="BRL",
            months=2,
            type_code="DUPLICATA_MERCANTIL",
        )
        ctx = PricingContext(base_monthly_rate=Decimal("0.01"), exchange_rate=None)

        strategy = DuplicataMercantilStrategy()
        result = strategy.price(rec, ctx)

        expected = Decimal("10000") / (Decimal("1.025") ** Decimal("2"))
        assert result.present_value.amount == Money(expected, "BRL").amount
        assert result.discount.amount == Money(
            Decimal("10000") - expected, "BRL"
        ).amount

    def test_reports_applied_rate(self) -> None:
        rec = _receivable(
            face=Money("1000", "BRL"),
            settlement_currency="BRL",
            months=1,
            type_code="DUPLICATA_MERCANTIL",
        )
        ctx = PricingContext(base_monthly_rate=Decimal("0.01"), exchange_rate=None)
        result = DuplicataMercantilStrategy().price(rec, ctx)
        assert result.effective_monthly_rate == Decimal("0.025")


class TestChequePreDatadoStrategy:
    def test_applies_2_5_percent_spread(self) -> None:
        rec = _receivable(
            face=Money("10000", "BRL"),
            settlement_currency="BRL",
            months=2,
            type_code="CHEQUE_PRE_DATADO",
        )
        ctx = PricingContext(base_monthly_rate=Decimal("0.01"), exchange_rate=None)
        result = ChequePreDatadoStrategy().price(rec, ctx)
        expected = Decimal("10000") / (Decimal("1.035") ** Decimal("2"))
        assert result.present_value.amount == Money(expected, "BRL").amount


class TestCrossCurrencyPricing:
    def test_discounts_in_face_currency_then_converts(self) -> None:
        """Face=100 USD, 1m@3.5%, rate=5 BRL/USD → PV(USD)*5 = PV(BRL)."""
        rec = _receivable(
            face=Money("100", "USD"),
            settlement_currency="BRL",
            months=1,
            type_code="CHEQUE_PRE_DATADO",
        )
        fx = ExchangeRate(
            base_currency="USD",
            quote_currency="BRL",
            rate=Decimal("5"),
            quoted_at=datetime.now(UTC),
        )
        ctx = PricingContext(base_monthly_rate=Decimal("0.01"), exchange_rate=fx)
        result = ChequePreDatadoStrategy().price(rec, ctx)

        pv_usd = Decimal("100") / Decimal("1.035")
        expected_pv_brl = pv_usd * Decimal("5")
        assert result.present_value.currency_code == "BRL"
        assert result.present_value.amount == Money(expected_pv_brl, "BRL").amount

    def test_raises_when_cross_currency_but_rate_missing(self) -> None:
        rec = _receivable(
            face=Money("100", "USD"),
            settlement_currency="BRL",
            months=1,
            type_code="CHEQUE_PRE_DATADO",
        )
        ctx = PricingContext(base_monthly_rate=Decimal("0.01"), exchange_rate=None)
        with pytest.raises(PricingError, match="exchange rate"):
            ChequePreDatadoStrategy().price(rec, ctx)


class TestPricingStrategyRegistry:
    def test_resolves_by_type_code(self) -> None:
        registry = PricingStrategyRegistry.default()
        strat = registry.for_type("DUPLICATA_MERCANTIL")
        assert isinstance(strat, DuplicataMercantilStrategy)

    def test_raises_for_unknown_type(self) -> None:
        registry = PricingStrategyRegistry.default()
        with pytest.raises(PricingError, match="unknown receivable type"):
            registry.for_type("CRYPTO_RWA")

    def test_register_custom_strategy(self) -> None:
        class FakeStrategy(PricingStrategy):
            type_code = "TEST"

            def _spread(self, ctx: PricingContext) -> Decimal:
                return Decimal("0.05")

        registry = PricingStrategyRegistry()
        registry.register(FakeStrategy())
        assert isinstance(registry.for_type("TEST"), FakeStrategy)

    def test_is_extension_point_open_closed(self) -> None:
        """OCP: adding a new product should not require editing existing strategies."""
        registry = PricingStrategyRegistry.default()
        assert "DUPLICATA_MERCANTIL" in registry.known_codes()
        assert "CHEQUE_PRE_DATADO" in registry.known_codes()
