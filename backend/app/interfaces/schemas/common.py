"""Shared Pydantic schemas used across the API surface."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    """Base model — strict, lossless decimal serialization for financial data."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        str_strip_whitespace=True,
        use_enum_values=True,
    )


class ErrorResponse(APIModel):
    code: str = Field(description="Stable machine-readable error code")
    message: str = Field(description="Human-readable description")
    details: dict[str, object] | None = Field(default=None, description="Extra structured info")


class MoneyOut(APIModel):
    amount: Decimal
    currency: str
