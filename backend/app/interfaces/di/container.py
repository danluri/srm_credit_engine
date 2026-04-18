"""Application composition root — wires ports to adapters.

This is the ONE place that knows about both domain use-cases and infrastructure.
FastAPI dependency-injection reads from here via lightweight `Depends(...)`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.application.ports.repositories import UnitOfWork
from app.application.use_cases.create_transaction import CreateTransactionUseCase
from app.application.use_cases.get_settlement_statement import (
    GetSettlementStatementUseCase,
)
from app.application.use_cases.price_receivable import PriceReceivableUseCase
from app.application.use_cases.update_exchange_rate import UpdateExchangeRateUseCase
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.services.pricing import PricingStrategyRegistry
from app.infrastructure.database.session import build_engine, build_session_factory
from app.infrastructure.repositories.settlement_reader import (
    SqlAlchemySettlementReader,
)
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.settings import Settings, get_settings


@dataclass
class Container:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    strategy_registry: PricingStrategyRegistry
    uow_factory: Callable[[], UnitOfWork]
    price_receivable: PriceReceivableUseCase
    create_transaction: CreateTransactionUseCase
    update_exchange_rate: UpdateExchangeRateUseCase
    settlement_statement: GetSettlementStatementUseCase


def build_container(settings: Settings | None = None) -> Container:
    cfg = settings or get_settings()
    engine = build_engine(cfg)
    session_factory = build_session_factory(engine)
    strategy_registry = PricingStrategyRegistry.default()

    def uow_factory() -> UnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    # Use-case instances are stateless → safe to share across requests.
    #
    # For PriceReceivable we give it a short-lived repository per request via a
    # lambda wrapper executed inside its own session; here we use a class that
    # spins a repo via the UoW.
    class _RatesAdapter:
        def latest(self, base: str, quote: str) -> ExchangeRate | None:
            with uow_factory() as uow:
                return uow.exchange_rates.latest(base, quote)

        def save(self, rate: ExchangeRate) -> None:
            with uow_factory() as uow:
                uow.exchange_rates.save(rate)
                uow.commit()

    price_uc = PriceReceivableUseCase(
        strategy_registry=strategy_registry,
        exchange_rates=_RatesAdapter(),  # type: ignore[arg-type]
        max_rate_age_minutes=cfg.exchange_rate_max_age_minutes,
    )
    create_tx_uc = CreateTransactionUseCase(
        uow_factory=uow_factory,
        strategy_registry=strategy_registry,
    )
    update_rate_uc = UpdateExchangeRateUseCase(uow_factory=uow_factory)
    statement_uc = GetSettlementStatementUseCase(
        reader=SqlAlchemySettlementReader(engine)
    )

    return Container(
        settings=cfg,
        engine=engine,
        session_factory=session_factory,
        strategy_registry=strategy_registry,
        uow_factory=uow_factory,
        price_receivable=price_uc,
        create_transaction=create_tx_uc,
        update_exchange_rate=update_rate_uc,
        settlement_statement=statement_uc,
    )
