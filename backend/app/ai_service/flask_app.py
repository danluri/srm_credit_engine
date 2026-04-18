"""Flask HTTP facade for the AI microservice.

Minimal on purpose: the business brain is in ``risk_chain``; this module only
deals with HTTP plumbing (JSON parsing, status codes, health endpoint).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from flask import Flask, jsonify, request

from app.ai_service.risk_chain import RiskExplainer, RiskInput, build_explainer

_REQUIRED_FIELDS = (
    "receivable_type_code",
    "face_value_amount",
    "face_value_currency",
    "effective_monthly_rate",
    "term_in_days",
    "settlement_currency",
)


def create_app(explainer: RiskExplainer | None = None) -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False
    resolved_explainer = explainer or build_explainer()

    @app.get("/health")
    def health() -> Any:
        return jsonify(status="ok", service="srm-ai"), 200

    @app.post("/risk-explanation")
    def risk_explanation() -> Any:
        payload = request.get_json(silent=True) or {}
        missing = [f for f in _REQUIRED_FIELDS if f not in payload]
        if missing:
            return jsonify(error="missing_fields", fields=missing), 400
        try:
            inp = RiskInput(
                receivable_type_code=str(payload["receivable_type_code"]),
                face_value_amount=Decimal(str(payload["face_value_amount"])),
                face_value_currency=str(payload["face_value_currency"]).upper(),
                effective_monthly_rate=Decimal(str(payload["effective_monthly_rate"])),
                term_in_days=int(payload["term_in_days"]),
                settlement_currency=str(payload["settlement_currency"]).upper(),
            )
        except (InvalidOperation, ValueError, TypeError) as exc:
            return jsonify(error="invalid_payload", message=str(exc)), 400

        result = resolved_explainer.explain(inp)
        return jsonify(
            explanation=result.explanation,
            confidence=result.confidence,
        ), 200

    return app


app = create_app()


if __name__ == "__main__":
    import os

    host = os.getenv("AI_HOST", "0.0.0.0")
    port = int(os.getenv("AI_PORT", "5001"))
    app.run(host=host, port=port, debug=False)
