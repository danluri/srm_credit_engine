"""Money value object — the single arithmetic primitive for currency in the domain.

Design rules:
- Backed by ``Decimal``; ``float`` is never accepted to avoid IEEE-754 drift.
- ISO 4217 currency codes only; this MVP whitelists BRL and USD.
- Rounding follows banker's rounding (ROUND_HALF_EVEN), the default in ISO 4217
  accounting practice.
- Cross-currency arithmetic is a domain error; callers must convert via an
  ExchangeRate first.
- Instances are immutable (``frozen=True``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import ClassVar, Final

from app.domain.exceptions.domain_errors import (
    CurrencyMismatchError,
    InvalidMoneyError,
)

# Currency registry. Exponent = number of minor-unit decimals.
# Source: ISO 4217. Stored here for the MVP; in production, read from the DB.
_CURRENCY_EXPONENTS: Final[dict[str, int]] = {
    "BRL": 2,
    "USD": 2,
    "EUR": 2,
}


@dataclass(frozen=True, slots=True)
class Money:
    """An exact monetary amount paired with its ISO 4217 currency."""

    amount: Decimal
    currency_code: str

    # Disallow float silently — caller must pre-convert to Decimal/str/int.
    _allowed_amount_types: ClassVar[tuple[type, ...]] = (Decimal, str, int)

    def __init__(self, amount: Decimal | str | int, currency_code: str) -> None:
        if isinstance(amount, float):
            raise InvalidMoneyError(
                "Money must be constructed from Decimal/str/int, never float"
            )
        if not isinstance(amount, self._allowed_amount_types):
            raise InvalidMoneyError(f"Unsupported amount type: {type(amount).__name__}")

        normalized_code = currency_code.upper() if isinstance(currency_code, str) else ""
        if normalized_code not in _CURRENCY_EXPONENTS:
            raise InvalidMoneyError(
                f"Currency '{currency_code}' is not a supported ISO 4217 code"
            )

        try:
            decimal_amount = Decimal(amount)
        except InvalidOperation as exc:
            raise InvalidMoneyError(f"Cannot coerce {amount!r} to Decimal") from exc

        quantized = decimal_amount.quantize(
            Decimal(10) ** -_CURRENCY_EXPONENTS[normalized_code],
            rounding=ROUND_HALF_EVEN,
        )
        object.__setattr__(self, "amount", quantized)
        object.__setattr__(self, "currency_code", normalized_code)

    @classmethod
    def zero(cls, currency_code: str) -> Money:
        return cls(Decimal(0), currency_code)

    def _assert_same_currency(self, other: Money) -> None:
        if self.currency_code != other.currency_code:
            raise CurrencyMismatchError(
                f"Cannot combine {self.currency_code} with {other.currency_code}"
            )

    def __add__(self, other: Money) -> Money:
        self._assert_same_currency(other)
        return Money(self.amount + other.amount, self.currency_code)

    def __sub__(self, other: Money) -> Money:
        self._assert_same_currency(other)
        return Money(self.amount - other.amount, self.currency_code)

    def __mul__(self, factor: Decimal | int) -> Money:
        if isinstance(factor, float):
            raise InvalidMoneyError("Cannot multiply Money by float")
        return Money(self.amount * Decimal(factor), self.currency_code)

    def __truediv__(self, divisor: Decimal | int) -> Money:
        if isinstance(divisor, float):
            raise InvalidMoneyError("Cannot divide Money by float")
        return Money(self.amount / Decimal(divisor), self.currency_code)

    def __lt__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount >= other.amount

    def __abs__(self) -> Money:
        return Money(abs(self.amount), self.currency_code)

    def __neg__(self) -> Money:
        return Money(-self.amount, self.currency_code)

    def is_zero(self) -> bool:
        return self.amount == 0

    def is_positive(self) -> bool:
        return self.amount > 0

    def is_negative(self) -> bool:
        return self.amount < 0

    def __str__(self) -> str:
        return f"{self.amount} {self.currency_code}"
