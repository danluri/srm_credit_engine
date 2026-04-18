from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.interfaces.schemas.common import APIModel


class UpdateExchangeRateRequest(APIModel):
    base: Annotated[str, Field(min_length=3, max_length=3)]
    quote: Annotated[str, Field(min_length=3, max_length=3)]
    rate: Annotated[Decimal, Field(gt=0)]
    quoted_at: datetime
    source: Annotated[str, Field(max_length=50, default="manual")]


class ExchangeRateResponse(APIModel):
    base: str
    quote: str
    rate: Decimal
    quoted_at: datetime
    source: str
