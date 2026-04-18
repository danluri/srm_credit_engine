"""ExchangeRate — the FX quote used to convert a Money value between currencies.

An ExchangeRate represents the price of ``base_currency`` expressed in
``quote_currency`` (e.g. USD/BRL = 5.12 means 1 USD costs 5.12 BRL).

We keep the rate as a high-precision ``Decimal`` — FX spreads in real markets
have 6+ decimal places and truncating them distorts large-volume calculations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.domain.exceptions.domain_errors import (
    CurrencyMismatchError,
    InvalidMoneyError,
    StaleExchangeRateError,
)
from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class ExchangeRate:
    base_currency: str
    quote_currency: str
    rate: Decimal
    quoted_at: datetime
    source: str = field(default="manual")

    def __post_init__(self) -> None:
        if self.rate <= 0:
            raise InvalidMoneyError("Exchange rate must be positive")

        base = self.base_currency.upper()
        quote = self.quote_currency.upper()
        if base == quote:
            raise CurrencyMismatchError(
                "Cannot build an ExchangeRate between the same currency"
            )

        if self.quoted_at.tzinfo is None:
            raise InvalidMoneyError("quoted_at must be timezone-aware")

        object.__setattr__(self, "base_currency", base)
        object.__setattr__(self, "quote_currency", quote)

    def convert(self, amount: Money) -> Money:
        """Convert money in base→quote or quote→base; rejects unrelated codes."""
        if amount.currency_code == self.base_currency:
            return Money(amount.amount * self.rate, self.quote_currency)
        if amount.currency_code == self.quote_currency:
            return Money(amount.amount / self.rate, self.base_currency)
        raise CurrencyMismatchError(
            f"Rate {self.base_currency}/{self.quote_currency} cannot convert "
            f"{amount.currency_code}"
        )

    def is_fresh(self, max_age_minutes: int) -> bool:
        age = datetime.now(UTC) - self.quoted_at
        return age <= timedelta(minutes=max_age_minutes)

    def convert_strict(self, amount: Money, *, max_age_minutes: int) -> Money:
        """Convert but refuse if the quote is older than ``max_age_minutes``."""
        if not self.is_fresh(max_age_minutes):
            raise StaleExchangeRateError(
                f"Rate {self.base_currency}/{self.quote_currency} quoted at "
                f"{self.quoted_at.isoformat()} exceeds TTL of {max_age_minutes}min"
            )
        return self.convert(amount)
