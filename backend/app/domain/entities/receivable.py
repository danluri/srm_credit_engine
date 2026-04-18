"""Receivable — an asset purchased by the fund from an Assignor (Cedente).

A Receivable carries its face value, maturity, and the currency in which the
fund will settle with the market. ``settlement_currency`` may differ from
``face_value.currency_code`` (cross-currency deal) — in which case the
PricingStrategy applies an FX conversion at the end.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.domain.exceptions.domain_errors import InvalidReceivableError
from app.domain.value_objects.money import Money

_DAYS_PER_MONTH = Decimal(30)


@dataclass(frozen=True, slots=True)
class Receivable:
    id: UUID
    assignor_id: UUID
    receivable_type_code: str
    face_value: Money
    issue_date: date
    maturity_date: date
    settlement_currency: str
    external_reference: str = ""

    def __post_init__(self) -> None:
        if self.maturity_date <= self.issue_date:
            raise InvalidReceivableError(
                "maturity_date must be strictly after issue_date"
            )
        if not self.face_value.is_positive():
            raise InvalidReceivableError("face_value must be positive")
        if not self.receivable_type_code:
            raise InvalidReceivableError("receivable_type_code is required")
        object.__setattr__(
            self,
            "receivable_type_code",
            self.receivable_type_code.strip().upper(),
        )
        object.__setattr__(
            self,
            "settlement_currency",
            self.settlement_currency.strip().upper(),
        )

    @property
    def term_in_days(self) -> int:
        return (self.maturity_date - self.issue_date).days

    def term_in_months(self) -> Decimal:
        """Convert term to months using the 30-day convention.

        Using a fixed 30-day month avoids edge cases where a 31-day month or
        a leap February would distort price by ~3% in a large portfolio.
        """
        return Decimal(self.term_in_days) / _DAYS_PER_MONTH

    def is_cross_currency(self) -> bool:
        return self.face_value.currency_code != self.settlement_currency
