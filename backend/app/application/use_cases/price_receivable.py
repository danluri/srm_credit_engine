"""PriceReceivable — pure simulation, no persistence.

Used by the frontend's real-time price calculator in the Operator Panel.
"""

from __future__ import annotations

from uuid import uuid4

from app.application.dto.pricing import PriceReceivableCommand, PricingView
from app.application.ports.repositories import ExchangeRateRepository
from app.domain.entities.receivable import Receivable
from app.domain.exceptions.domain_errors import (
    ExchangeRateNotFoundError,
    UnknownReceivableTypeError,
)
from app.domain.services.pricing import PricingContext, PricingStrategyRegistry
from app.domain.value_objects.money import Money


class PriceReceivableUseCase:
    def __init__(
        self,
        *,
        strategy_registry: PricingStrategyRegistry,
        exchange_rates: ExchangeRateRepository,
        max_rate_age_minutes: int = 60 * 24,
    ) -> None:
        self._strategies = strategy_registry
        self._rates = exchange_rates
        self._max_rate_age = max_rate_age_minutes

    def execute(self, cmd: PriceReceivableCommand) -> PricingView:
        receivable = Receivable(
            id=uuid4(),
            assignor_id=uuid4(),  # simulation — no real assignor
            receivable_type_code=cmd.receivable_type_code,
            face_value=Money(cmd.face_value_amount, cmd.face_value_currency),
            issue_date=cmd.issue_date,
            maturity_date=cmd.maturity_date,
            settlement_currency=cmd.settlement_currency,
        )

        try:
            strategy = self._strategies.for_type(cmd.receivable_type_code)
        except Exception as exc:
            raise UnknownReceivableTypeError(str(exc)) from exc

        fx = None
        if receivable.is_cross_currency():
            fx = self._rates.latest(
                base=receivable.face_value.currency_code,
                quote=receivable.settlement_currency,
            )
            if fx is None:
                # try inverted pair
                fx = self._rates.latest(
                    base=receivable.settlement_currency,
                    quote=receivable.face_value.currency_code,
                )
            if fx is None:
                raise ExchangeRateNotFoundError(
                    f"No FX rate between {receivable.face_value.currency_code} "
                    f"and {receivable.settlement_currency}"
                )

        ctx = PricingContext(
            base_monthly_rate=cmd.base_monthly_rate, exchange_rate=fx
        )
        result = strategy.price(receivable, ctx)

        return PricingView(
            present_value_amount=result.present_value.amount,
            present_value_currency=result.present_value.currency_code,
            discount_amount=result.discount.amount,
            discount_currency=result.discount.currency_code,
            effective_monthly_rate=result.effective_monthly_rate,
            applied_exchange_rate=result.applied_exchange_rate,
        )
