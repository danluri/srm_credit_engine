"""AI pass-through endpoints — proxy to the Flask LangChain microservice.

Kept under /api/v1/ai/* so API clients have a single base URL; the AI service
itself runs as a separate Flask process (see app/ai_service/flask_app.py)
which is the only place LangChain is imported.
"""

from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field

from app.interfaces.schemas.common import APIModel

router = APIRouter(prefix="/ai", tags=["ai"])


class RiskExplanationRequest(APIModel):
    receivable_type_code: str
    face_value_amount: float  # accepted as float for LLM readability (not for $$$)
    face_value_currency: str
    effective_monthly_rate: float
    term_in_days: int
    settlement_currency: str


class RiskExplanationResponse(APIModel):
    explanation: str
    confidence: str = Field(description="heuristic | high | medium | low")


def _ai_base_url(request: Request) -> str:
    return request.app.state.container.settings.ai_service_url  # type: ignore[no-any-return]


@router.post("/risk-explanation", response_model=RiskExplanationResponse)
async def explain_risk(
    body: RiskExplanationRequest,
    base_url: Annotated[str, Depends(_ai_base_url)],
) -> RiskExplanationResponse:
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(
                f"{base_url}/risk-explanation",
                json=body.model_dump(),
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503, detail=f"AI service unavailable: {exc}"
            ) from exc
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return RiskExplanationResponse(**resp.json())
