from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import Field, field_validator

from app.interfaces.schemas.common import APIModel


class SettlementRow(APIModel):
    transaction_id: UUID
    assignor_id: UUID
    assignor_name: str
    settlement_currency: str
    total_face_value: Decimal
    total_present_value: Decimal
    total_discount: Decimal
    status: str
    settled_at: date | None
    requested_at: date

    @field_validator("settled_at", "requested_at", mode="before")
    @classmethod
    def convert_datetime_to_date(cls, v: object) -> object:
        if isinstance(v, datetime):
            return v.date()
        return v


class SettlementPageResponse(APIModel):
    rows: list[SettlementRow]
    total: int
    limit: int
    offset: int


class SettlementQueryParams(APIModel):
    start_date: date
    end_date: date
    assignor_id: UUID | None = None
    currency: Annotated[str | None, Field(min_length=3, max_length=3, default=None)]
    limit: Annotated[int, Field(ge=1, le=500, default=50)]
    offset: Annotated[int, Field(ge=0, default=0)]
