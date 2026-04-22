"""Receivable pricing endpoints — simulation (stateless) and transactions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status

from app.application.dto.pricing import (
    PriceReceivableCommand,
)
from app.application.use_cases.create_transaction import CreateTransactionUseCase
from app.application.use_cases.price_receivable import PriceReceivableUseCase
from app.interfaces.di.container import Container
from app.interfaces.schemas.common import ErrorResponse
from app.interfaces.schemas.pricing import (
    PriceReceivableRequest,
    PricingResponse,
)

router = APIRouter(prefix="/pricing", tags=["pricing"])

_PRICE_RECEIVABLE_BODY = Body(
    ...,
    openapi_examples={
        "valid_brl": {
            "summary": "Valid BRL simulation",
            "value": {
                "receivable_type_code": "DUPLICATA_MERCANTIL",
                "face_value_amount": "1000.00",
                "face_value_currency": "BRL",
                "settlement_currency": "BRL",
                "issue_date": "2026-04-01",
                "maturity_date": "2026-05-01",
                "base_monthly_rate": "0.01",
            },
        }
    },
)


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


def _price_uc(c: Annotated[Container, Depends(_container)]) -> PriceReceivableUseCase:
    return c.price_receivable


def _create_tx_uc(
    c: Annotated[Container, Depends(_container)],
) -> CreateTransactionUseCase:
    return c.create_transaction


@router.post(
    "/simulate",
    response_model=PricingResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Simulate the price of a single receivable",
    description=(
        "Applies the Strategy Pattern for the given receivable type, converts "
        "at the latest FX rate when cross-currency, and returns PV + discount. "
        "Does NOT persist — intended for the operator's real-time simulator. "
        "Business rules: maturity_date must be strictly after issue_date; "
        "currency codes must be valid uppercase ISO codes."
    ),
)
async def simulate_pricing(
    uc: Annotated[PriceReceivableUseCase, Depends(_price_uc)],
    body: Annotated[PriceReceivableRequest, _PRICE_RECEIVABLE_BODY],
) -> PricingResponse:
    view = uc.execute(
        PriceReceivableCommand(
            receivable_type_code=body.receivable_type_code,
            face_value_amount=body.face_value_amount,
            face_value_currency=body.face_value_currency,
            settlement_currency=body.settlement_currency,
            issue_date=body.issue_date,
            maturity_date=body.maturity_date,
            base_monthly_rate=body.base_monthly_rate,
        )
    )
    return PricingResponse(
        present_value_amount=view.present_value_amount,
        present_value_currency=view.present_value_currency,
        discount_amount=view.discount_amount,
        discount_currency=view.discount_currency,
        effective_monthly_rate=view.effective_monthly_rate,
        applied_exchange_rate=view.applied_exchange_rate,
    )
