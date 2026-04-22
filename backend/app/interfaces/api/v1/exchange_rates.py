"""Exchange-rate management endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status

from app.application.use_cases.update_exchange_rate import (
    UpdateExchangeRateCommand,
    UpdateExchangeRateUseCase,
)
from app.interfaces.di.container import Container
from app.interfaces.middleware.auth import require_api_key
from app.interfaces.schemas.common import ErrorResponse
from app.interfaces.schemas.exchange_rates import (
    ExchangeRateResponse,
    UpdateExchangeRateRequest,
)

router = APIRouter(
    prefix="/exchange-rates",
    tags=["exchange-rates"],
)

_UPDATE_EXCHANGE_RATE_BODY = Body(
    ...,
    example={
        "base": "USD",
        "quote": "BRL",
        "rate": 5.25,
        "quoted_at": "2026-04-21T23:47:43.476Z",
        "source": "manual",
    },
)


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


def _uc(c: Annotated[Container, Depends(_container)]) -> UpdateExchangeRateUseCase:
    return c.update_exchange_rate


@router.post(
    "",
    response_model=ExchangeRateResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}},
    summary="Publish a new FX rate (manual or feed-fed)",
)
async def upsert_rate(
    _: Annotated[None, Depends(require_api_key)],
    uc: Annotated[UpdateExchangeRateUseCase, Depends(_uc)],
    body: Annotated[UpdateExchangeRateRequest, _UPDATE_EXCHANGE_RATE_BODY],
) -> ExchangeRateResponse:
    rate = uc.execute(
        UpdateExchangeRateCommand(
            base=body.base,
            quote=body.quote,
            rate=body.rate,
            quoted_at=body.quoted_at,
            source=body.source,
        )
    )
    return ExchangeRateResponse(
        base=rate.base_currency,
        quote=rate.quote_currency,
        rate=rate.rate,
        quoted_at=rate.quoted_at,
        source=rate.source,
    )


@router.get(
    "/{base}/{quote}/latest",
    response_model=ExchangeRateResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get the latest rate for a currency pair",
)
async def latest_rate(
    base: str,
    quote: str,
    container: Annotated[Container, Depends(_container)],
) -> ExchangeRateResponse:
    with container.uow_factory() as uow:
        rate = uow.exchange_rates.latest(base, quote)
    if rate is None:
        from fastapi import HTTPException  # local import — deliberate

        raise HTTPException(status_code=404, detail="No rate for this pair")
    return ExchangeRateResponse(
        base=rate.base_currency,
        quote=rate.quote_currency,
        rate=rate.rate,
        quoted_at=rate.quoted_at,
        source=rate.source,
    )
