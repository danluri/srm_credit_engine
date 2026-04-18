"""TDD tests for ExchangeRate — conversion between currencies with precision."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.exceptions.domain_errors import (
    CurrencyMismatchError,
    InvalidMoneyError,
    StaleExchangeRateError,
)
from app.domain.value_objects.money import Money

pytestmark = pytest.mark.unit


def _now() -> datetime:
    return datetime.now(UTC)


class TestExchangeRateConstruction:
    def test_rate_must_be_positive(self) -> None:
        with pytest.raises(InvalidMoneyError, match="positive"):
            ExchangeRate(
                base_currency="USD",
                quote_currency="BRL",
                rate=Decimal("-1"),
                quoted_at=_now(),
            )

    def test_currencies_must_differ(self) -> None:
        with pytest.raises(CurrencyMismatchError, match="same currency"):
            ExchangeRate(
                base_currency="BRL",
                quote_currency="BRL",
                rate=Decimal("1"),
                quoted_at=_now(),
            )

    def test_currencies_are_normalized_uppercase(self) -> None:
        rate = ExchangeRate("usd", "brl", Decimal("5.12"), _now())
        assert rate.base_currency == "USD"
        assert rate.quote_currency == "BRL"


class TestExchangeRateConversion:
    def test_converts_base_to_quote(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5.00"), _now())
        assert rate.convert(Money("10", "USD")) == Money("50.00", "BRL")

    def test_converts_inversely_from_quote_to_base(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5.00"), _now())
        assert rate.convert(Money("50", "BRL")) == Money("10.00", "USD")

    def test_refuses_unrelated_currency(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5.00"), _now())
        with pytest.raises(CurrencyMismatchError):
            rate.convert(Money("10", "EUR"))  # type: ignore[arg-type]


class TestExchangeRateFreshness:
    def test_rate_is_fresh_within_default_ttl(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5"), _now() - timedelta(minutes=30))
        assert rate.is_fresh(max_age_minutes=60) is True

    def test_rate_is_stale_past_ttl(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5"), _now() - timedelta(hours=4))
        assert rate.is_fresh(max_age_minutes=60) is False

    def test_raises_if_stale_when_strict_conversion_requested(self) -> None:
        rate = ExchangeRate("USD", "BRL", Decimal("5"), _now() - timedelta(days=2))
        with pytest.raises(StaleExchangeRateError):
            rate.convert_strict(Money("10", "USD"), max_age_minutes=60)
