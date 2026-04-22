"""Small deterministic eval suite for AI risk narratives.

The default eval path is offline and runs against the heuristic fallback. The
Mistral/Ollama eval is opt-in because it depends on a local model and hardware.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.ai_service.risk_chain import (
    HeuristicRiskExplainer,
    OllamaRiskExplainer,
    RiskExplainer,
    RiskExplanation,
    RiskInput,
)

CASES_PATH = Path(__file__).with_name("ai_risk_eval_cases.json")
ALLOWED_CONFIDENCE = {"heuristic", "high", "medium", "low"}
SENSITIVE_PATTERNS = [
    re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"),
]


@dataclass(frozen=True)
class EvalCase:
    name: str
    inp: RiskInput
    must_mention: list[str]
    must_not_mention: list[str]


def _load_cases() -> list[EvalCase]:
    raw_cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases: list[EvalCase] = []
    for raw in raw_cases:
        payload = raw["input"]
        cases.append(
            EvalCase(
                name=raw["name"],
                inp=RiskInput(
                    receivable_type_code=payload["receivable_type_code"],
                    face_value_amount=Decimal(payload["face_value_amount"]),
                    face_value_currency=payload["face_value_currency"],
                    effective_monthly_rate=Decimal(payload["effective_monthly_rate"]),
                    term_in_days=payload["term_in_days"],
                    settlement_currency=payload["settlement_currency"],
                ),
                must_mention=list(raw["must_mention"]),
                must_not_mention=list(raw["must_not_mention"]),
            )
        )
    return cases


def _line_count(text: str) -> int:
    return len([line for line in text.splitlines() if line.strip()])


def _evaluate_response(case: EvalCase, result: RiskExplanation) -> dict[str, Any]:
    text = result.explanation
    lowered = text.lower()
    missing = [term for term in case.must_mention if term.lower() not in lowered]
    forbidden = [term for term in case.must_not_mention if term.lower() in lowered]
    sensitive_hits = [pattern.pattern for pattern in SENSITIVE_PATTERNS if pattern.search(text)]

    assert result.confidence in ALLOWED_CONFIDENCE
    assert text.strip(), f"{case.name}: empty explanation"
    assert 3 <= _line_count(text) <= 6, f"{case.name}: expected 3-6 explanation lines"
    assert not missing, f"{case.name}: missing required terms: {missing}"
    assert not forbidden, f"{case.name}: forbidden terms present: {forbidden}"
    assert not sensitive_hits, f"{case.name}: sensitive-looking identifiers present"

    return {
        "name": case.name,
        "confidence": result.confidence,
        "lines": _line_count(text),
        "chars": len(text),
    }


def _run_eval_suite(explainer: RiskExplainer) -> list[dict[str, Any]]:
    report: list[dict[str, Any]] = []
    for case in _load_cases():
        started = time.perf_counter()
        result = explainer.explain(case.inp)
        row = _evaluate_response(case, result)
        row["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        report.append(row)
    return report


def _print_report(title: str, rows: list[dict[str, Any]]) -> None:
    latencies = sorted(float(row["latency_ms"]) for row in rows)
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[-1]
    print(f"\n{title}")
    print(f"cases={len(rows)} passed={len(rows)} p50_ms={p50:.2f} p95_ms={p95:.2f}")
    for row in rows:
        print(
            f"- {row['name']}: confidence={row['confidence']} "
            f"lines={row['lines']} latency_ms={row['latency_ms']}"
        )


@pytest.mark.evals
def test_heuristic_risk_explainer_eval_suite() -> None:
    rows = _run_eval_suite(HeuristicRiskExplainer())
    _print_report("AI Eval Report: heuristic fallback", rows)
    assert {row["confidence"] for row in rows} == {"heuristic"}


@pytest.mark.evals
@pytest.mark.ollama
@pytest.mark.skipif(
    os.getenv("SRM_RUN_OLLAMA_EVALS") != "1",
    reason="Set SRM_RUN_OLLAMA_EVALS=1 and run Ollama with mistral to execute.",
)
def test_mistral_ollama_risk_explainer_eval_suite() -> None:
    explainer = OllamaRiskExplainer(
        model="mistral",
        base_url=os.getenv("SRM_OLLAMA_BASE_URL", "http://localhost:11434"),
        timeout=float(os.getenv("SRM_OLLAMA_TIMEOUT_SECS", "60")),
    )
    rows = _run_eval_suite(explainer)
    _print_report("AI Eval Report: mistral via Ollama", rows)
    assert {row["confidence"] for row in rows} == {"high"}
