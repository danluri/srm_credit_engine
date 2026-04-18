"""HTTP contract tests for the Flask AI microservice.

Runs against the Flask ``test_client`` — no real network, no LLM calls.
"""

from __future__ import annotations

from typing import Any

import pytest
from app.ai_service.flask_app import create_app
from app.ai_service.risk_chain import RiskExplanation, RiskInput


class _RecordingExplainer:
    """Records the last input and returns a canned explanation."""

    def __init__(self) -> None:
        self.last_input: RiskInput | None = None

    def explain(self, inp: RiskInput) -> RiskExplanation:
        self.last_input = inp
        return RiskExplanation(explanation="canned text", confidence="high")


def _valid_payload() -> dict[str, Any]:
    return {
        "receivable_type_code": "DUPLICATA_MERCANTIL",
        "face_value_amount": "1000.00",
        "face_value_currency": "BRL",
        "effective_monthly_rate": "0.015",
        "term_in_days": 30,
        "settlement_currency": "BRL",
    }


@pytest.fixture()
def client():
    explainer = _RecordingExplainer()
    app = create_app(explainer=explainer)
    app.config["TESTING"] = True
    return app.test_client(), explainer


def test_health_returns_ok(client: Any) -> None:
    http, _ = client
    resp = http.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "service": "srm-ai"}


def test_risk_explanation_happy_path(client: Any) -> None:
    http, explainer = client
    resp = http.post("/risk-explanation", json=_valid_payload())

    assert resp.status_code == 200
    body = resp.get_json()
    assert body == {"explanation": "canned text", "confidence": "high"}
    assert explainer.last_input is not None
    assert explainer.last_input.receivable_type_code == "DUPLICATA_MERCANTIL"


def test_risk_explanation_rejects_missing_fields(client: Any) -> None:
    http, _ = client
    payload = _valid_payload()
    payload.pop("face_value_amount")
    resp = http.post("/risk-explanation", json=payload)

    assert resp.status_code == 400
    body = resp.get_json()
    assert body["error"] == "missing_fields"
    assert "face_value_amount" in body["fields"]


def test_risk_explanation_rejects_malformed_decimal(client: Any) -> None:
    http, _ = client
    payload = _valid_payload()
    payload["face_value_amount"] = "not-a-number"
    resp = http.post("/risk-explanation", json=payload)

    assert resp.status_code == 400
    assert resp.get_json()["error"] == "invalid_payload"


def test_risk_explanation_uppercases_currency_codes(client: Any) -> None:
    http, explainer = client
    payload = _valid_payload()
    payload["face_value_currency"] = "brl"
    payload["settlement_currency"] = "usd"

    resp = http.post("/risk-explanation", json=payload)

    assert resp.status_code == 200
    assert explainer.last_input is not None
    assert explainer.last_input.face_value_currency == "BRL"
    assert explainer.last_input.settlement_currency == "USD"
