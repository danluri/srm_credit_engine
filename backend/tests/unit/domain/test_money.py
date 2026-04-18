"""TDD tests for the Money value object.

Money is the foundation of all financial calculations in the SRM Credit Engine.
Because float arithmetic is unsafe for currency, we require Decimal throughout.
"""

from decimal import Decimal

import pytest
from app.domain.exceptions.domain_errors import (
    CurrencyMismatchError,
    InvalidMoneyError,
)
from app.domain.value_objects.money import Money

pytestmark = pytest.mark.unit


class TestMoneyConstruction:
    def test_creates_money_from_decimal_and_currency_code(self) -> None:
        price = Money(Decimal("1234.56"), "BRL")
        assert price.amount == Decimal("1234.56")
        assert price.currency_code == "BRL"

    def test_rejects_float_input_to_avoid_precision_loss(self) -> None:
        with pytest.raises(InvalidMoneyError, match="Decimal"):
            Money(0.1 + 0.2, "BRL")  # type: ignore[arg-type]

    def test_rejects_non_iso_currency_codes(self) -> None:
        with pytest.raises(InvalidMoneyError, match="ISO 4217"):
            Money(Decimal("10"), "BITCOIN")

    def test_accepts_str_and_int_and_coerces_to_decimal(self) -> None:
        assert Money("100", "BRL").amount == Decimal("100")
        assert Money(100, "BRL").amount == Decimal("100")

    def test_normalizes_currency_to_uppercase(self) -> None:
        assert Money(Decimal("10"), "brl").currency_code == "BRL"

    def test_rounds_to_currency_exponent_bankers_rounding(self) -> None:
        # BRL exponent is 2 → 1.005 rounds half-even to 1.00
        assert Money(Decimal("1.005"), "BRL").amount == Decimal("1.00")
        # JPY has exponent 0 (hypothetical extension) not supported — only BRL/USD
        assert Money(Decimal("1.006"), "USD").amount == Decimal("1.01")


class TestMoneyArithmetic:
    def test_adds_money_of_same_currency(self) -> None:
        assert Money("1.00", "BRL") + Money("2.50", "BRL") == Money("3.50", "BRL")

    def test_subtracts_money_of_same_currency(self) -> None:
        assert Money("5.00", "BRL") - Money("2.50", "BRL") == Money("2.50", "BRL")

    def test_raises_on_cross_currency_arithmetic(self) -> None:
        with pytest.raises(CurrencyMismatchError):
            Money("1", "BRL") + Money("1", "USD")

    def test_multiplies_by_scalar(self) -> None:
        assert Money("100", "BRL") * Decimal("1.5") == Money("150.00", "BRL")

    def test_divides_by_scalar(self) -> None:
        assert Money("100", "BRL") / Decimal("4") == Money("25.00", "BRL")

    def test_is_immutable(self) -> None:
        original = Money("100", "BRL")
        _ = original + Money("50", "BRL")
        assert original == Money("100", "BRL")


class TestMoneyComparison:
    def test_equality_requires_matching_amount_and_currency(self) -> None:
        assert Money("10", "BRL") == Money("10", "BRL")
        assert Money("10", "BRL") != Money("10", "USD")
        assert Money("10", "BRL") != Money("10.01", "BRL")

    def test_orders_by_amount_within_same_currency(self) -> None:
        assert Money("1", "BRL") < Money("2", "BRL")
        assert Money("3", "BRL") > Money("2", "BRL")

    def test_refuses_ordering_cross_currency(self) -> None:
        with pytest.raises(CurrencyMismatchError):
            _ = Money("1", "BRL") < Money("1", "USD")


class TestMoneyZeroAndSign:
    def test_detects_zero_negative_positive(self) -> None:
        assert Money("0", "BRL").is_zero()
        assert Money("-1", "BRL").is_negative()
        assert Money("1", "BRL").is_positive()

    def test_abs_returns_positive(self) -> None:
        assert abs(Money("-5", "BRL")) == Money("5", "BRL")
