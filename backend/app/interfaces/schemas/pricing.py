from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, ClassVar
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.interfaces.schemas.common import APIModel

_SUPPORTED_CURRENCIES = {"BRL", "USD", "EUR"}

_CURRENCY_FIELD = Annotated[
    str,
    Field(
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
        description="3-letter uppercase ISO currency code, e.g. BRL, USD, EUR",
    ),
]


def _ensure_supported_currency(value: str, field_name: str) -> None:
    if value not in _SUPPORTED_CURRENCIES:
        allowed = ", ".join(sorted(_SUPPORTED_CURRENCIES))
        raise ValueError(f"{field_name} must be one of: {allowed}")


class PriceReceivableRequest(APIModel):
    receivable_type_code: Annotated[str, Field(min_length=1, max_length=50)]
    face_value_amount: Annotated[Decimal, Field(gt=0)]
    face_value_currency: _CURRENCY_FIELD
    settlement_currency: _CURRENCY_FIELD
    issue_date: date
    maturity_date: date
    base_monthly_rate: Annotated[Decimal, Field(ge=0, lt=1)]

    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_extra={
            "example": {
                "receivable_type_code": "DUPLICATA_MERCANTIL",
                "face_value_amount": "1000.00",
                "face_value_currency": "BRL",
                "settlement_currency": "BRL",
                "issue_date": "2026-04-01",
                "maturity_date": "2026-05-01",
                "base_monthly_rate": "0.01",
            }
        }
    )

    @model_validator(mode="after")
    def _validate_business_rules(self) -> PriceReceivableRequest:
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")

        _ensure_supported_currency(self.face_value_currency, "face_value_currency")
        _ensure_supported_currency(self.settlement_currency, "settlement_currency")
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

    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_extra={
            "example": {
                "receivable_type_code": "DUPLICATA_MERCANTIL",
                "face_value_amount": "1000.00",
                "face_value_currency": "BRL",
                "issue_date": "2026-04-01",
                "maturity_date": "2026-05-01",
                "external_reference": "",
            }
        }
    )

    @model_validator(mode="after")
    def _validate_dates_and_currency(self) -> TransactionLineRequest:
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")

        _ensure_supported_currency(self.face_value_currency, "face_value_currency")
        return self


class CreateTransactionRequest(APIModel):
    assignor_id: UUID
    settlement_currency: _CURRENCY_FIELD
    base_monthly_rate: Annotated[Decimal, Field(ge=0, lt=1)]
    lines: Annotated[list[TransactionLineRequest], Field(min_length=1, max_length=500)]

    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_extra={
            "example": {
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
            }
        }
    )

    @model_validator(mode="after")
    def _validate_settlement_currency(self) -> CreateTransactionRequest:
        _ensure_supported_currency(self.settlement_currency, "settlement_currency")
        return self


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
