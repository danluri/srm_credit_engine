"""Analytical report endpoints (two-layer access per spec §3.6)."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.application.use_cases.get_settlement_statement import (
    GetSettlementStatementQuery,
    GetSettlementStatementUseCase,
)
from app.interfaces.di.container import Container
from app.interfaces.middleware.auth import require_api_key
from app.interfaces.schemas.reports import SettlementPageResponse, SettlementRow

router = APIRouter(
    prefix="/reports",
    tags=["reports"],
    dependencies=[Depends(require_api_key)],
)


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


def _uc(c: Annotated[Container, Depends(_container)]) -> GetSettlementStatementUseCase:
    return c.settlement_statement


@router.get(
    "/settlement-statement",
    response_model=SettlementPageResponse,
    summary="Paginated analytical statement of settlements",
)
async def settlement_statement(
    uc: Annotated[GetSettlementStatementUseCase, Depends(_uc)],
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    assignor_id: Annotated[UUID | None, Query()] = None,
    currency: Annotated[str | None, Query(min_length=3, max_length=3)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SettlementPageResponse:
    page = uc.execute(
        GetSettlementStatementQuery(
            start_date=start_date,
            end_date=end_date,
            assignor_id=assignor_id,
            currency=currency,
            limit=limit,
            offset=offset,
        )
    )
    return SettlementPageResponse(
        rows=[
            SettlementRow(
                transaction_id=r.transaction_id,
                assignor_id=r.assignor_id,
                assignor_name=r.assignor_name,
                settlement_currency=r.settlement_currency,
                total_face_value=r.total_face_value,
                total_present_value=r.total_present_value,
                total_discount=r.total_discount,
                status=r.status,
                settled_at=r.settled_at,
                requested_at=r.requested_at,
            )
            for r in page.rows
        ],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )
