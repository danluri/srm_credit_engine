"""ReceivableType — product catalog entry describing an asset class risk.

The ``monthly_spread`` is the additional risk premium applied on top of the
base rate when pricing a receivable of this type (see PricingStrategy).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.exceptions.domain_errors import InvalidReceivableError


@dataclass(frozen=True, slots=True)
class ReceivableType:
    code: str
    name: str
    monthly_spread: Decimal
    description: str = ""

    def __post_init__(self) -> None:
        if not self.code or not self.code.strip():
            raise InvalidReceivableError("ReceivableType.code cannot be empty")
        if self.monthly_spread < 0:
            raise InvalidReceivableError("ReceivableType.monthly_spread must be >= 0")
        object.__setattr__(self, "code", self.code.strip().upper())
