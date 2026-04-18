"""UpdateExchangeRate — manual/feed-driven FX rate update."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.application.ports.repositories import UnitOfWork
from app.domain.entities.exchange_rate import ExchangeRate


@dataclass(frozen=True, slots=True)
class UpdateExchangeRateCommand:
    base: str
    quote: str
    rate: Decimal
    quoted_at: datetime
    source: str = "manual"


class UpdateExchangeRateUseCase:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self, cmd: UpdateExchangeRateCommand) -> ExchangeRate:
        rate = ExchangeRate(
            base_currency=cmd.base,
            quote_currency=cmd.quote,
            rate=cmd.rate,
            quoted_at=cmd.quoted_at,
            source=cmd.source,
        )
        with self._uow_factory() as uow:
            uow.exchange_rates.save(rate)
            uow.commit()
        return rate
