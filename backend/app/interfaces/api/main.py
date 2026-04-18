"""FastAPI application composition and lifecycle."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from starlette.responses import Response

from app.infrastructure.settings import get_settings
from app.interfaces.api.v1 import ai, catalog, exchange_rates, pricing, reports, transactions
from app.interfaces.di.container import build_container
from app.interfaces.middleware.error_handler import register_exception_handlers
from app.interfaces.middleware.logging import (
    RequestContextMiddleware,
    configure_logging,
)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    container = build_container(settings)
    app.state.container = container
    try:
        yield
    finally:
        container.engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SRM Credit Engine",
        description=(
            "Multi-currency receivables pricing & ACID settlement platform "
            "for the SRM Asset fund. Strategy Pattern for risk, raw-SQL reads "
            "for analytics, structured logs and Prometheus metrics."
        ),
        version="1.0.0",
        default_response_class=ORJSONResponse,
        lifespan=_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)

    # Health & metrics ---------------------------------------------------------

    @app.get("/health", tags=["infra"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "srm-credit-engine"}

    @app.get("/metrics", tags=["infra"])
    async def metrics() -> Response:
        from prometheus_client import generate_latest

        return Response(generate_latest(), media_type="text/plain; version=0.0.4")

    # v1 routes ---------------------------------------------------------------
    app.include_router(catalog.router, prefix="/api/v1")
    app.include_router(pricing.router, prefix="/api/v1")
    app.include_router(transactions.router, prefix="/api/v1")
    app.include_router(exchange_rates.router, prefix="/api/v1")
    app.include_router(reports.router, prefix="/api/v1")
    app.include_router(ai.router, prefix="/api/v1")

    return app


app = create_app()
