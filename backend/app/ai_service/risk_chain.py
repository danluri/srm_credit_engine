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

import logging
import os
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

_LLM_MAX_ATTEMPTS = 3
_LLM_RETRY_WAIT_SECS = 0.5
_LLM_RETRY_WAIT_MAX_SECS = 4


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
        from langchain_core.prompts import ChatPromptTemplate

        prompt = ChatPromptTemplate.from_template(self._PROMPT_TEMPLATE)
        llm = self._build_llm()
        chain = prompt | llm
        message = _invoke_llm_with_retry(chain, _prompt_payload(inp))
        text = _contractualize_llm_explanation(inp, getattr(message, "content", str(message)))
        return RiskExplanation(explanation=text, confidence="high")

    def _build_llm(self) -> Any:
        if self._provider == "openai":
            from langchain_openai import ChatOpenAI  # type: ignore[import-not-found]

            return ChatOpenAI(model=self._model, api_key=self._api_key, temperature=0.2)
        if self._provider == "anthropic":
            from langchain_anthropic import ChatAnthropic  # type: ignore[import-not-found]

            return ChatAnthropic(model=self._model, api_key=self._api_key, temperature=0.2)
        raise ValueError(f"Unsupported AI provider: {self._provider}")


# --------------------------------------------------------------------------- #
# Ollama/Llama (local) adapter                                               #
# --------------------------------------------------------------------------- #


class OllamaRiskExplainer:
    """Ollama-compatible adapter for local Llama models.

    Works with:
    - Ollama (ollama.ai) — pull mistral for local inference.
    - LM Studio — native Ollama-compatible endpoint
    - vLLM — with OpenAI-compatible mode
    - Hugging Face TGI — Ollama-compatible interface

    Supports any model registered in the local endpoint.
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

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        timeout: float = 30.0,
    ) -> None:
        """
        Args:
            model: Model name as registered in Ollama (mistral by default)
            base_url: Ollama/LM Studio/vLLM endpoint (e.g., "http://localhost:11434")
            timeout: Request timeout in seconds (local models can be slow)
        """
        self._model = model
        self._base_url = base_url
        self._timeout = timeout

    def explain(self, inp: RiskInput) -> RiskExplanation:
        try:
            from langchain_community.llms import Ollama
            from langchain_core.prompts import ChatPromptTemplate

            llm = Ollama(
                model=self._model,
                base_url=self._base_url,
                temperature=0.2,
                timeout=self._timeout,
                num_predict=96,
            )

            prompt = ChatPromptTemplate.from_template(self._PROMPT_TEMPLATE)
            chain = prompt | llm

            message = _invoke_llm_with_retry(chain, _prompt_payload(inp))

            text = _contractualize_llm_explanation(
                inp,
                message if isinstance(message, str) else str(message),
            )
            return RiskExplanation(explanation=text, confidence="high")

        except Exception:
            logger.exception("Ollama runtime failure")
            raise


def build_explainer() -> RiskExplainer:  # noqa: PLR0911 - provider matrix is intentional
    """Composition root — picks an adapter from environment variables.

    Gracefully degrades: if configured provider is unavailable, falls back to
    HeuristicRiskExplainer. This ensures the product never fails due to AI layer.

    Environment Variables
    ----------------------
    SRM_AI_MODE              : "mock" (default) | "openai" | "anthropic" | "ollama"
    SRM_AI_MODEL             : model id (defaults per-provider)
    SRM_OLLAMA_BASE_URL      : Ollama endpoint (default: http://localhost:11434)
    SRM_OLLAMA_TIMEOUT_SECS  : request timeout for local models (default: 30)
    OPENAI_API_KEY           : required when mode=openai
    ANTHROPIC_API_KEY        : required when mode=anthropic

    Examples
    --------
    # Local Llama via Ollama
    SRM_AI_MODE=ollama
    SRM_AI_MODEL=mistral
    SRM_OLLAMA_BASE_URL=http://localhost:11434

    # Cloud provider
    SRM_AI_MODE=openai
    SRM_AI_MODEL=gpt-4o-mini
    OPENAI_API_KEY=sk-...

    # Fallback (no external deps)
    SRM_AI_MODE=mock
    """

    mode = os.getenv("SRM_AI_MODE", "mock").lower()

    if mode == "mock":
        return HeuristicRiskExplainer()

    if mode == "openai":
        key = os.getenv("OPENAI_API_KEY", "")
        if not key:
            _log_fallback("OpenAI API key not set")
            return HeuristicRiskExplainer()
        return LangChainRiskExplainer(
            model=os.getenv("SRM_AI_MODEL", "gpt-4o-mini"),
            provider="openai",
            api_key=key,
        )

    if mode == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            _log_fallback("Anthropic API key not set")
            return HeuristicRiskExplainer()
        return LangChainRiskExplainer(
            model=os.getenv("SRM_AI_MODEL", "claude-3-5-sonnet-latest"),
            provider="anthropic",
            api_key=key,
        )

    if mode == "ollama":
        base_url = os.getenv("SRM_OLLAMA_BASE_URL", "http://localhost:11434")
        timeout_secs = float(os.getenv("SRM_OLLAMA_TIMEOUT_SECS", "30.0"))
        model = os.getenv("SRM_AI_MODEL", "mistral")
        try:
            return OllamaRiskExplainer(
                model=model,
                base_url=base_url,
                timeout=timeout_secs,
            )
        except Exception as exc:
            _log_fallback(
                f"Failed to initialize Ollama at {base_url}: {exc}. "
                f"Ensure Ollama is running and accessible."
            )
            return HeuristicRiskExplainer()

    # Unknown mode → safe default
    _log_fallback(f"Unknown SRM_AI_MODE: {mode}")
    return HeuristicRiskExplainer()


def _log_fallback(reason: str) -> None:
    """Log a fallback event for observability."""
    import logging

    logger = logging.getLogger(__name__)
    logger.warning(f"AI fallback: {reason}")


def _prompt_payload(inp: RiskInput) -> dict[str, str | int]:
    return {
        "receivable_type_code": inp.receivable_type_code,
        "face_value_amount": f"{inp.face_value_amount:.2f}",
        "face_value_currency": inp.face_value_currency,
        "settlement_currency": inp.settlement_currency,
        "effective_monthly_rate": f"{inp.effective_monthly_rate:.6f}",
        "term_in_days": inp.term_in_days,
        "cross": "yes" if inp.is_cross_currency else "no",
    }


def _invoke_llm_with_retry(chain: Any, payload: dict[str, str | int]) -> Any:
    """Invoke a LangChain runnable with bounded retry/backoff.

    External LLM runtimes can fail transiently while loading a local model or
    during provider throttling. Retrying only the network/model invocation keeps
    prompt construction deterministic and still lets callers fall back cleanly
    after the attempts are exhausted.
    """

    retryer = Retrying(
        stop=stop_after_attempt(_LLM_MAX_ATTEMPTS),
        wait=wait_exponential(
            multiplier=_LLM_RETRY_WAIT_SECS,
            min=_LLM_RETRY_WAIT_SECS,
            max=_LLM_RETRY_WAIT_MAX_SECS,
        ),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    return retryer(chain.invoke, payload)


def _contractualize_llm_explanation(inp: RiskInput, text: str) -> str:
    """Keep LLM prose while enforcing the product's narrative contract."""

    model_lines = [line.strip(" -*\t") for line in text.splitlines() if line.strip()]
    safe_lines = [
        line for line in model_lines if "cpf" not in line.lower() and "cnpj" not in line.lower()
    ]
    contract_lines = [
        f"Instrument: {inp.receivable_type_code}; risk tier: "
        f"{_RISK_TIERS.get(inp.receivable_type_code, 'medium')}.",
        f"Term: {inp.term_in_days} days.",
        f"Effective monthly rate: {inp.effective_monthly_rate:.6f}.",
    ]
    if inp.is_cross_currency:
        contract_lines.append(
            f"Cross-currency exposure: {inp.face_value_currency} to {inp.settlement_currency}."
        )
    else:
        contract_lines.append("Single-currency settlement: no FX risk.")

    return "\n".join(f"- {line}" for line in [*contract_lines, *safe_lines[:2]])
