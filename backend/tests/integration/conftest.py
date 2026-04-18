"""Integration-test fixtures — a full app wired to in-memory SQLite.

The goal is to exercise the HTTP boundary, Pydantic validation, DI container,
SQLAlchemy repositories and raw-SQL reader against the same ORM schema used
in production. SQLite's ``Uuid`` dialect mapping (CHAR(32)) keeps parity with
the PostgreSQL type without needing a container at test time.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.application.use_cases.create_transaction import CreateTransactionUseCase
from app.application.use_cases.get_settlement_statement import (
    GetSettlementStatementUseCase,
)
from app.application.use_cases.price_receivable import PriceReceivableUseCase
from app.application.use_cases.update_exchange_rate import UpdateExchangeRateUseCase
from app.domain.services.pricing import PricingStrategyRegistry
from app.infrastructure.orm.base import Base
from app.infrastructure.orm.models import (
    AssignorORM,
    CurrencyORM,
    ExchangeRateORM,
    ReceivableTypeORM,
)
from app.infrastructure.repositories.settlement_reader import (
    SqlAlchemySettlementReader,
)
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.settings import Settings
from app.interfaces.api.main import create_app
from app.interfaces.di.container import Container
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite+pysqlite:///:memory:",
        api_key="test-api-key-12345",
        ai_service_url="http://localhost:9",
        cors_origins="http://localhost:5173",
    )


@pytest.fixture()
def engine(settings: Settings) -> Iterator[Engine]:
    # StaticPool keeps all sessions/connections on the SAME in-memory DB.
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        pool_pre_ping=False,
        future=True,
    )

    # Force foreign-key enforcement on SQLite — off by default.
    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def seeded_session_factory(engine: Engine):
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        session.add_all(
            [
                CurrencyORM(code="BRL", name="Brazilian Real", exponent=2),
                CurrencyORM(code="USD", name="US Dollar", exponent=2),
                CurrencyORM(code="EUR", name="Euro", exponent=2),
            ]
        )
        session.add_all(
            [
                ReceivableTypeORM(
                    code="DUPLICATA_MERCANTIL",
                    name="Duplicata Mercantil",
                    monthly_spread=Decimal("0.015"),
                    description="Low-risk trade receivable.",
                ),
                ReceivableTypeORM(
                    code="CHEQUE_PRE_DATADO",
                    name="Cheque Pré-Datado",
                    monthly_spread=Decimal("0.025"),
                    description="Post-dated check.",
                ),
                ReceivableTypeORM(
                    code="CONTRATO_MUTUO",
                    name="Contrato de Mútuo",
                    monthly_spread=Decimal("0.035"),
                    description="Loan contract receivable.",
                ),
            ]
        )
        session.add(
            AssignorORM(
                id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
                legal_name="Acme Comércio Ltda.",
                tax_id="12.345.678/0001-90",
                country="BR",
                is_active=True,
                created_at=datetime.now(UTC),
            )
        )
        session.add(
            ExchangeRateORM(
                id=uuid.uuid4(),
                base_currency="USD",
                quote_currency="BRL",
                rate=Decimal("5.2500"),
                quoted_at=datetime.now(UTC),
                source="manual",
            )
        )
        session.commit()
    return factory


@pytest.fixture()
def container(settings: Settings, engine: Engine, seeded_session_factory) -> Container:
    registry = PricingStrategyRegistry.default()

    def uow_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(seeded_session_factory)

    class _RatesAdapter:
        def latest(self, base: str, quote: str):
            with uow_factory() as uow:
                return uow.exchange_rates.latest(base, quote)

        def save(self, rate):
            with uow_factory() as uow:
                uow.exchange_rates.save(rate)
                uow.commit()

    price_uc = PriceReceivableUseCase(
        strategy_registry=registry,
        exchange_rates=_RatesAdapter(),  # type: ignore[arg-type]
        max_rate_age_minutes=settings.exchange_rate_max_age_minutes,
    )
    return Container(
        settings=settings,
        engine=engine,
        session_factory=seeded_session_factory,
        strategy_registry=registry,
        uow_factory=uow_factory,
        price_receivable=price_uc,
        create_transaction=CreateTransactionUseCase(
            uow_factory=uow_factory, strategy_registry=registry
        ),
        update_exchange_rate=UpdateExchangeRateUseCase(uow_factory=uow_factory),
        settlement_statement=GetSettlementStatementUseCase(
            reader=SqlAlchemySettlementReader(engine)
        ),
    )


@pytest.fixture()
def client(container: Container) -> Iterator[TestClient]:
    app = create_app()
    # Install our pre-seeded container and skip the production lifespan
    # hook (which would try to connect to Postgres). Using TestClient as a
    # plain object rather than a context manager prevents lifespan from
    # firing.
    app.state.container = container
    app.router.lifespan_context = None  # type: ignore[assignment]
    yield TestClient(app)
