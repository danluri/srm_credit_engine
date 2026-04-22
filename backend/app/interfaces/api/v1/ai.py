"""AI pass-through endpoints — proxy to the Flask LangChain microservice.

Kept under /api/v1/ai/* so API clients have a single base URL; the AI service
itself runs as a separate Flask process (see app/ai_service/flask_app.py)
which is the only place LangChain is imported.
"""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import Annotated, ClassVar

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import ConfigDict, Field

from app.ai_service.risk_chain import HeuristicRiskExplainer, RiskInput
from app.interfaces.schemas.common import APIModel

_CURRENCY_FIELD = Annotated[str, Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")]

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger(__name__)

AI_PROXY_TIMEOUT_SECS = float(os.getenv("SRM_AI_PROXY_TIMEOUT_SECS", "240"))


class RiskExplanationRequest(APIModel):
    receivable_type_code: str
    face_value_amount: float  # accepted as float for LLM readability (not for $$$)
    face_value_currency: _CURRENCY_FIELD
    effective_monthly_rate: float
    term_in_days: int
    settlement_currency: _CURRENCY_FIELD

    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_extra={
            "example": {
                "receivable_type_code": "DUPLICATA_MERCANTIL",
                "face_value_amount": 10000.0,
                "face_value_currency": "BRL",
                "effective_monthly_rate": 0.015,
                "term_in_days": 30,
                "settlement_currency": "BRL",
            }
        }
    )


_RISK_EXPLANATION_BODY = Body(
    ...,
    example={
        "receivable_type_code": "DUPLICATA_MERCANTIL",
        "face_value_amount": 10000.00,
        "face_value_currency": "BRL",
        "effective_monthly_rate": 0.015,
        "term_in_days": 30,
        "settlement_currency": "BRL",
    },
)


class RiskExplanationResponse(APIModel):
    explanation: str
    confidence: str = Field(description="heuristic | high | medium | low")


def _ai_base_url(request: Request) -> str:
    return request.app.state.container.settings.ai_service_url  # type: ignore[no-any-return]


def _risk_input_from_request(body: RiskExplanationRequest) -> RiskInput:
    return RiskInput(
        receivable_type_code=body.receivable_type_code,
        face_value_amount=Decimal(str(body.face_value_amount)),
        face_value_currency=body.face_value_currency,
        effective_monthly_rate=Decimal(str(body.effective_monthly_rate)),
        term_in_days=body.term_in_days,
        settlement_currency=body.settlement_currency,
    )


def _heuristic_response(body: RiskExplanationRequest, reason: str) -> RiskExplanationResponse:
    logger.warning("AI proxy fallback: %s", reason)
    explanation = HeuristicRiskExplainer().explain(_risk_input_from_request(body))
    return RiskExplanationResponse(
        explanation=explanation.explanation,
        confidence=explanation.confidence,
    )


@router.post("/risk-explanation", response_model=RiskExplanationResponse)
async def explain_risk(
    base_url: Annotated[str, Depends(_ai_base_url)],
    body: Annotated[RiskExplanationRequest, _RISK_EXPLANATION_BODY],
) -> RiskExplanationResponse:
    try:
        async with httpx.AsyncClient(timeout=AI_PROXY_TIMEOUT_SECS) as client:
            resp = await client.post(
                f"{base_url}/risk-explanation",
                json=body.model_dump(),
            )
    except httpx.HTTPError as exc:
        return _heuristic_response(body, f"AI service unavailable: {exc}")

    if resp.status_code >= 500:
        return _heuristic_response(body, f"AI service error {resp.status_code}: {resp.text}")

    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    return RiskExplanationResponse(**resp.json())
