"""Pricing strategies — the Strategy Pattern in action.

Each ``PricingStrategy`` subclass encodes the risk profile (spread) of one
receivable type. The abstract base owns the discount formula so new product
types only need to declare the spread.

Formula:
    PV = FV / (1 + base_rate + spread) ^ t_months
    if cross-currency: PV = FX.convert(PV_face)

We expose a ``PricingStrategyRegistry`` so application/interfaces layers
resolve strategies by type-code without importing each concrete class.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable import Receivable
from app.domain.exceptions.domain_errors import PricingError
from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class PricingContext:
    """Inputs needed to price a receivable that don't belong to the receivable itself."""

    base_monthly_rate: Decimal
    exchange_rate: ExchangeRate | None = None


@dataclass(frozen=True, slots=True)
class PricingResult:
    present_value: Money
    discount: Money
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None = None


class PricingStrategy(ABC):
    type_code: str = ""

    @abstractmethod
    def _spread(self, ctx: PricingContext) -> Decimal:
        """Return the monthly spread (e.g. 0.015 = 1.5% a.m.) for this product."""

    def price(self, receivable: Receivable, ctx: PricingContext) -> PricingResult:
        """Apply discount then (optionally) FX. We keep full Decimal precision
        through the intermediate steps and only snap to the currency exponent
        at the final Money construction — this avoids double-rounding errors
        that accumulate visibly on large portfolios.
        """
        spread = self._spread(ctx)
        effective_rate = ctx.base_monthly_rate + spread
        term = receivable.term_in_months()
        denominator = (Decimal(1) + effective_rate) ** term
        if denominator == 0:
            raise PricingError("Zero denominator in discount formula")

        face_currency = receivable.face_value.currency_code
        raw_pv_face: Decimal = receivable.face_value.amount / denominator

        if receivable.is_cross_currency():
            if ctx.exchange_rate is None:
                raise PricingError(
                    "Cross-currency pricing requires an exchange rate in context"
                )
            if ctx.exchange_rate.base_currency == face_currency:
                raw_pv_settlement: Decimal = raw_pv_face * ctx.exchange_rate.rate
            elif ctx.exchange_rate.quote_currency == face_currency:
                raw_pv_settlement = raw_pv_face / ctx.exchange_rate.rate
            else:
                raise PricingError(
                    f"ExchangeRate does not cover {face_currency} → "
                    f"{receivable.settlement_currency}"
                )
            present_value = Money(raw_pv_settlement, receivable.settlement_currency)
        else:
            present_value = Money(raw_pv_face, face_currency)

        # Discount stays in face currency — it's a direct subtraction before FX.
        discount = Money(
            receivable.face_value.amount - raw_pv_face, face_currency
        )

        return PricingResult(
            present_value=present_value,
            discount=discount,
            effective_monthly_rate=effective_rate,
            applied_exchange_rate=(
                ctx.exchange_rate.rate if ctx.exchange_rate else None
            ),
        )


class DuplicataMercantilStrategy(PricingStrategy):
    type_code = "DUPLICATA_MERCANTIL"

    def _spread(self, ctx: PricingContext) -> Decimal:
        return Decimal("0.015")


class ChequePreDatadoStrategy(PricingStrategy):
    type_code = "CHEQUE_PRE_DATADO"

    def _spread(self, ctx: PricingContext) -> Decimal:
        return Decimal("0.025")


class ContratoMutuoStrategy(PricingStrategy):
    """Higher-risk bilateral loan contract — illustrates OCP extensibility."""

    type_code = "CONTRATO_MUTUO"

    def _spread(self, ctx: PricingContext) -> Decimal:
        return Decimal("0.035")


class NotaPromissoriaStrategy(PricingStrategy):
    """Promissory note — sits between duplicata and cheque in the risk curve."""

    type_code = "NOTA_PROMISSORIA"

    def _spread(self, ctx: PricingContext) -> Decimal:
        return Decimal("0.022")


class PricingStrategyRegistry:
    """Resolves strategies by type-code. Lets us add products without editing callers."""

    def __init__(self) -> None:
        self._strategies: dict[str, PricingStrategy] = {}

    def register(self, strategy: PricingStrategy) -> None:
        code = strategy.type_code.upper()
        if not code:
            raise PricingError("Strategy must declare a type_code")
        self._strategies[code] = strategy

    def for_type(self, type_code: str) -> PricingStrategy:
        code = type_code.upper()
        if code not in self._strategies:
            raise PricingError(f"No pricing strategy for unknown receivable type: {code}")
        return self._strategies[code]

    def known_codes(self) -> list[str]:
        return sorted(self._strategies.keys())

    @classmethod
    def default(cls) -> PricingStrategyRegistry:
        reg = cls()
        reg.register(DuplicataMercantilStrategy())
        reg.register(ChequePreDatadoStrategy())
        reg.register(ContratoMutuoStrategy())
        reg.register(NotaPromissoriaStrategy())
        return reg
