"""Offline unit tests for the heuristic risk explainer.

These tests must never hit the network — they cover the rule-based fallback
that the Flask app falls back to whenever ``SRM_AI_MODE=mock`` or no API key
is available.
"""

from __future__ import annotations

from decimal import Decimal

import app.ai_service.risk_chain as risk_chain
import pytest
from app.ai_service.risk_chain import (
    HeuristicRiskExplainer,
    RiskExplanation,
    RiskInput,
    build_explainer,
)


def _single_currency_input() -> RiskInput:
    return RiskInput(
        receivable_type_code="DUPLICATA_MERCANTIL",
        face_value_amount=Decimal("1000.00"),
        face_value_currency="BRL",
        effective_monthly_rate=Decimal("0.015"),
        term_in_days=30,
        settlement_currency="BRL",
    )


def _cross_currency_input() -> RiskInput:
    return RiskInput(
        receivable_type_code="CONTRATO_MUTUO",
        face_value_amount=Decimal("5000.00"),
        face_value_currency="USD",
        effective_monthly_rate=Decimal("0.035"),
        term_in_days=180,
        settlement_currency="BRL",
    )


def test_heuristic_explainer_tags_known_receivable_tier() -> None:
    result = HeuristicRiskExplainer().explain(_single_currency_input())

    assert isinstance(result, RiskExplanation)
    assert "DUPLICATA_MERCANTIL" in result.explanation
    assert "'low'" in result.explanation  # tier mapping
    assert result.confidence == "heuristic"


def test_heuristic_explainer_mentions_fx_when_cross_currency() -> None:
    result = HeuristicRiskExplainer().explain(_cross_currency_input())

    assert "Cross-currency" in result.explanation
    assert "USD" in result.explanation and "BRL" in result.explanation


def test_heuristic_explainer_notes_absence_of_fx_risk_for_single_currency() -> None:
    result = HeuristicRiskExplainer().explain(_single_currency_input())

    assert "no FX risk" in result.explanation.lower() or "no fx risk" in result.explanation.lower()


def test_heuristic_classifies_unknown_receivable_as_medium() -> None:
    inp = RiskInput(
        receivable_type_code="UNMAPPED_XYZ",
        face_value_amount=Decimal("500"),
        face_value_currency="BRL",
        effective_monthly_rate=Decimal("0.02"),
        term_in_days=45,
        settlement_currency="BRL",
    )
    result = HeuristicRiskExplainer().explain(inp)

    assert "'medium'" in result.explanation


@pytest.mark.parametrize(
    "mode_env,expected_type",
    [
        ("mock", HeuristicRiskExplainer),
        ("unknown_mode_value", HeuristicRiskExplainer),  # defensive default
    ],
)
def test_build_explainer_picks_heuristic_in_mock_mode(
    monkeypatch: pytest.MonkeyPatch, mode_env: str, expected_type: type
) -> None:
    monkeypatch.setenv("SRM_AI_MODE", mode_env)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    explainer = build_explainer()
    assert isinstance(explainer, expected_type)


def test_build_explainer_falls_back_to_heuristic_without_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # If the operator asks for openai but forgets the key we must NOT crash
    # on startup — we degrade gracefully.
    monkeypatch.setenv("SRM_AI_MODE", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    explainer = build_explainer()
    assert isinstance(explainer, HeuristicRiskExplainer)


def test_llm_invoke_retries_transient_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(risk_chain, "_LLM_RETRY_WAIT_SECS", 0)
    monkeypatch.setattr(risk_chain, "_LLM_RETRY_WAIT_MAX_SECS", 0)

    class FlakyChain:
        def __init__(self) -> None:
            self.calls = 0

        def invoke(self, payload: dict[str, str | int]) -> str:
            self.calls += 1
            if self.calls < 3:
                raise RuntimeError("temporary provider failure")
            return f"ok:{payload['receivable_type_code']}"

    chain = FlakyChain()
    result = risk_chain._invoke_llm_with_retry(
        chain,
        {
            "receivable_type_code": "DUPLICATA_MERCANTIL",
            "face_value_amount": "1000.00",
            "face_value_currency": "BRL",
            "settlement_currency": "BRL",
            "effective_monthly_rate": "0.015000",
            "term_in_days": 30,
            "cross": "no",
        },
    )

    assert result == "ok:DUPLICATA_MERCANTIL"
    assert chain.calls == 3
