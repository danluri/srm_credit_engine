"""Catalog endpoints: list of receivable types and assignors."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.interfaces.di.container import Container
from app.interfaces.schemas.pricing import ReceivableTypeResponse

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


@router.get("/receivable-types", response_model=list[ReceivableTypeResponse])
async def receivable_types(
    container: Annotated[Container, Depends(_container)],
) -> list[ReceivableTypeResponse]:
    with container.uow_factory() as uow:
        items = uow.receivable_types.list()
    return [
        ReceivableTypeResponse(
            code=i.code,
            name=i.name,
            monthly_spread=i.monthly_spread,
            description=i.description,
        )
        for i in items
    ]


@router.get("/assignors")
async def assignors(
    container: Annotated[Container, Depends(_container)],
) -> list[dict[str, object]]:
    with container.uow_factory() as uow:
        items = uow.assignors.list()
    return [
        {
            "id": str(a.id),
            "legal_name": a.legal_name,
            "tax_id": a.tax_id,
            "country": a.country,
            "is_active": a.is_active,
        }
        for a in items
    ]
