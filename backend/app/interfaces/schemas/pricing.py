from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from app.interfaces.schemas.common import APIModel

_CURRENCY_FIELD = Annotated[
    str,
    Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$"),
]


class PriceReceivableRequest(APIModel):
    receivable_type_code: Annotated[str, Field(min_length=1, max_length=50)]
    face_value_amount: Annotated[Decimal, Field(gt=0)]
    face_value_currency: _CURRENCY_FIELD
    settlement_currency: _CURRENCY_FIELD
    issue_date: date
    maturity_date: date
    base_monthly_rate: Annotated[Decimal, Field(ge=0, lt=1)]

    @model_validator(mode="after")
    def _maturity_after_issue(self) -> PriceReceivableRequest:
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")
        return self


class PricingResponse(APIModel):
    present_value_amount: Decimal
    present_value_currency: str
    discount_amount: Decimal
    discount_currency: str
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None = None


class TransactionLineRequest(APIModel):
    receivable_type_code: Annotated[str, Field(min_length=1, max_length=50)]
    face_value_amount: Annotated[Decimal, Field(gt=0)]
    face_value_currency: _CURRENCY_FIELD
    issue_date: date
    maturity_date: date
    external_reference: Annotated[str, Field(max_length=100, default="")]

    @model_validator(mode="after")
    def _validate_dates(self) -> TransactionLineRequest:
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")
        return self


class CreateTransactionRequest(APIModel):
    assignor_id: UUID
    settlement_currency: _CURRENCY_FIELD
    base_monthly_rate: Annotated[Decimal, Field(ge=0, lt=1)]
    lines: Annotated[list[TransactionLineRequest], Field(min_length=1, max_length=500)]


class TransactionLineResponse(APIModel):
    receivable_id: UUID
    face_value_amount: Decimal
    face_value_currency: str
    present_value_amount: Decimal
    present_value_currency: str
    discount_amount: Decimal
    effective_monthly_rate: Decimal
    applied_exchange_rate: Decimal | None = None


class TransactionResponse(APIModel):
    id: UUID
    assignor_id: UUID
    settlement_currency: str
    status: str
    total_present_value: Decimal
    total_face_value: Decimal
    total_discount: Decimal
    version: int
    lines: list[TransactionLineResponse]


class ReceivableTypeResponse(APIModel):
    code: str
    name: str
    monthly_spread: Decimal
    description: str
