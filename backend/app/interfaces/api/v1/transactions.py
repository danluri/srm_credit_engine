"""Transaction (batch liquidation) endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status

from app.application.dto.pricing import CreateTransactionCommand, TransactionLineCommand
from app.application.use_cases.create_transaction import CreateTransactionUseCase
from app.interfaces.di.container import Container
from app.interfaces.middleware.auth import require_api_key
from app.interfaces.schemas.common import ErrorResponse
from app.interfaces.schemas.pricing import (
    CreateTransactionRequest,
    TransactionLineResponse,
    TransactionResponse,
)

router = APIRouter(
    prefix="/transactions",
    tags=["transactions"],
    dependencies=[Depends(require_api_key)],
)

_CREATE_TRANSACTION_BODY = Body(
    ...,
    example={
        "assignor_id": "11111111-1111-1111-1111-111111111111",
        "settlement_currency": "BRL",
        "base_monthly_rate": "0.01",
        "lines": [
            {
                "receivable_type_code": "DUPLICATA_MERCANTIL",
                "face_value_amount": "1000.00",
                "face_value_currency": "BRL",
                "issue_date": "2026-04-01",
                "maturity_date": "2026-05-01",
                "external_reference": "",
            }
        ],
    },
)


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


def _uc(c: Annotated[Container, Depends(_container)]) -> CreateTransactionUseCase:
    return c.create_transaction


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Create and settle a transaction (ACID batch liquidation)",
)
async def create_transaction(
    uc: Annotated[CreateTransactionUseCase, Depends(_uc)],
    body: Annotated[CreateTransactionRequest, _CREATE_TRANSACTION_BODY],
) -> TransactionResponse:
    view = uc.execute(
        CreateTransactionCommand(
            assignor_id=body.assignor_id,
            settlement_currency=body.settlement_currency,
            base_monthly_rate=body.base_monthly_rate,
            lines=[
                TransactionLineCommand(
                    receivable_type_code=line.receivable_type_code,
                    face_value_amount=line.face_value_amount,
                    face_value_currency=line.face_value_currency,
                    issue_date=line.issue_date,
                    maturity_date=line.maturity_date,
                    external_reference=line.external_reference,
                )
                for line in body.lines
            ],
        )
    )
    return TransactionResponse(
        id=view.id,
        assignor_id=view.assignor_id,
        settlement_currency=view.settlement_currency,
        status=view.status,
        total_present_value=view.total_present_value,
        total_face_value=view.total_face_value,
        total_discount=view.total_discount,
        version=view.version,
        lines=[
            TransactionLineResponse(
                receivable_id=line.receivable_id,
                face_value_amount=line.face_value_amount,
                face_value_currency=line.face_value_currency,
                present_value_amount=line.present_value_amount,
                present_value_currency=line.present_value_currency,
                discount_amount=line.discount_amount,
                effective_monthly_rate=line.effective_monthly_rate,
                applied_exchange_rate=line.applied_exchange_rate,
            )
            for line in view.lines
        ],
    )
