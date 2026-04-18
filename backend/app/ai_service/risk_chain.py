"""LangChain-powered risk explanation chain with a deterministic fallback.

Design
------
- ``RiskExplainer`` is a port: the Flask app depends on it, not on LangChain.
- ``LangChainRiskExplainer`` is the real adapter (requires an API key).
- ``HeuristicRiskExplainer`` is an offline-safe adapter used in demo/tests.
- ``build_explainer`` is the composition root that picks one based on env.

Keeping LangChain behind a port lets unit tests run without any LLM call
and lets the container swap the provider without touching the HTTP layer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class RiskInput:
    """Read-only DTO sent by the FastAPI proxy.

    Kept minimal on purpose: the LLM should never receive customer PII.
    """

    receivable_type_code: str
    face_value_amount: Decimal
    face_value_currency: str
    effective_monthly_rate: Decimal
    term_in_days: int
    settlement_currency: str

    @property
    def is_cross_currency(self) -> bool:
        return self.face_value_currency != self.settlement_currency


@dataclass(frozen=True)
class RiskExplanation:
    explanation: str
    confidence: str  # heuristic | high | medium | low


class RiskExplainer(Protocol):
    """Port — anything that can turn a ``RiskInput`` into natural-language text."""

    def explain(self, inp: RiskInput) -> RiskExplanation: ...


# --------------------------------------------------------------------------- #
# Heuristic (offline) adapter                                                 #
# --------------------------------------------------------------------------- #

_RISK_TIERS: dict[str, str] = {
    "DUPLICATA_MERCANTIL": "low",
    "CHEQUE_PRE_DATADO": "medium",
    "CONTRATO_MUTUO": "high",
}


class HeuristicRiskExplainer:
    """Rule-based explainer used when no LLM credentials are present.

    The bullets mirror the same narrative an analyst would write, so the
    frontend gets a consistent UX regardless of backing provider.
    """

    def explain(self, inp: RiskInput) -> RiskExplanation:
        tier = _RISK_TIERS.get(inp.receivable_type_code, "medium")
        if inp.term_in_days <= 30:
            duration = "short"
        elif inp.term_in_days <= 90:
            duration = "medium"
        else:
            duration = "long"
        rate_pct = inp.effective_monthly_rate * 100
        bullets: list[str] = [
            f"Instrument: {inp.receivable_type_code} — intrinsic tier '{tier}'.",
            f"Term of {inp.term_in_days} days ({duration} duration).",
            f"Effective monthly rate applied: {rate_pct:.3f}% — "
            "higher rates compensate greater perceived risk.",
        ]
        if inp.is_cross_currency:
            bullets.append(
                f"Cross-currency exposure: face in {inp.face_value_currency}, "
                f"settlement in {inp.settlement_currency}. "
                "FX volatility must be hedged or priced into the spread."
            )
        else:
            bullets.append("Single-currency settlement — no FX risk.")
        return RiskExplanation(
            explanation="\n".join(f"• {b}" for b in bullets),
            confidence="heuristic",
        )


# --------------------------------------------------------------------------- #
# LangChain adapter                                                           #
# --------------------------------------------------------------------------- #


class LangChainRiskExplainer:
    """LangChain-powered adapter.

    The import is lazy so that the module can be loaded in unit tests /
    environments where ``langchain`` is not installed.
    """

    _PROMPT_TEMPLATE = (
        "You are a senior credit analyst at a Brazilian FIDC.\n"
        "Explain, in 3 to 5 bullet points, the main risk drivers of the "
        "receivable below. Be concrete, no hedging language, no apologies.\n\n"
        "Receivable type: {receivable_type_code}\n"
        "Face value: {face_value_amount} {face_value_currency}\n"
        "Settlement currency: {settlement_currency}\n"
        "Effective monthly rate: {effective_monthly_rate}\n"
        "Term (days): {term_in_days}\n"
        "Cross-currency: {cross}\n"
    )

    def __init__(self, *, model: str, provider: str, api_key: str) -> None:
        self._model = model
        self._provider = provider
        self._api_key = api_key

    def explain(self, inp: RiskInput) -> RiskExplanation:
        # Lazy import — keeps langchain out of the hot path for tests.
        from langchain_core.prompts import ChatPromptTemplate  # type: ignore

        prompt = ChatPromptTemplate.from_template(self._PROMPT_TEMPLATE)
        llm = self._build_llm()
        chain = prompt | llm
        message = chain.invoke(
            {
                "receivable_type_code": inp.receivable_type_code,
                "face_value_amount": f"{inp.face_value_amount:.2f}",
                "face_value_currency": inp.face_value_currency,
                "settlement_currency": inp.settlement_currency,
                "effective_monthly_rate": f"{inp.effective_monthly_rate:.6f}",
                "term_in_days": inp.term_in_days,
                "cross": "yes" if inp.is_cross_currency else "no",
            }
        )
        text = getattr(message, "content", str(message))
        return RiskExplanation(explanation=text, confidence="high")

    def _build_llm(self) -> Any:
        if self._provider == "openai":
            from langchain_openai import ChatOpenAI  # type: ignore

            return ChatOpenAI(model=self._model, api_key=self._api_key, temperature=0.2)
        if self._provider == "anthropic":
            from langchain_anthropic import ChatAnthropic  # type: ignore

            return ChatAnthropic(
                model=self._model, api_key=self._api_key, temperature=0.2
            )
        raise ValueError(f"Unsupported AI provider: {self._provider}")


def build_explainer() -> RiskExplainer:
    """Composition root — picks an adapter from environment variables.

    Environment
    -----------
    SRM_AI_MODE       : "mock" (default) | "openai" | "anthropic"
    SRM_AI_MODEL      : model id (defaults per-provider)
    OPENAI_API_KEY    : required when mode=openai
    ANTHROPIC_API_KEY : required when mode=anthropic
    """

    mode = os.getenv("SRM_AI_MODE", "mock").lower()
    if mode == "mock":
        return HeuristicRiskExplainer()
    if mode == "openai":
        key = os.getenv("OPENAI_API_KEY", "")
        if not key:
            return HeuristicRiskExplainer()
        return LangChainRiskExplainer(
            model=os.getenv("SRM_AI_MODEL", "gpt-4o-mini"),
            provider="openai",
            api_key=key,
        )
    if mode == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            return HeuristicRiskExplainer()
        return LangChainRiskExplainer(
            model=os.getenv("SRM_AI_MODEL", "claude-3-5-sonnet-latest"),
            provider="anthropic",
            api_key=key,
        )
    return HeuristicRiskExplainer()
