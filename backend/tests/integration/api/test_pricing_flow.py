"""End-to-end HTTP tests for pricing + transaction endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

_ACME = "11111111-1111-1111-1111-111111111111"


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "srm-credit-engine"}


def test_catalog_lists_seeded_receivable_types(client: TestClient) -> None:
    resp = client.get("/api/v1/catalog/receivable-types")
    assert resp.status_code == 200
    codes = {t["code"] for t in resp.json()}
    assert {"DUPLICATA_MERCANTIL", "CHEQUE_PRE_DATADO", "CONTRATO_MUTUO"}.issubset(codes)


def test_catalog_lists_seeded_assignor(client: TestClient) -> None:
    resp = client.get("/api/v1/catalog/assignors")
    assert resp.status_code == 200
    assert any(a["tax_id"] == "12.345.678/0001-90" for a in resp.json())


def test_simulate_pricing_returns_present_value(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/pricing/simulate",
        json={
            "receivable_type_code": "DUPLICATA_MERCANTIL",
            "face_value_amount": "1000.00",
            "face_value_currency": "BRL",
            "settlement_currency": "BRL",
            "issue_date": "2026-04-01",
            "maturity_date": "2026-05-01",
            "base_monthly_rate": "0.01",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["present_value_currency"] == "BRL"
    # Rate = 1% + 1.5% spread = 2.5% over ~30 days → PV should be < face.
    assert float(body["present_value_amount"]) < 1000.0
    assert float(body["discount_amount"]) > 0


def test_simulate_rejects_inverted_dates(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/pricing/simulate",
        json={
            "receivable_type_code": "DUPLICATA_MERCANTIL",
            "face_value_amount": "1000.00",
            "face_value_currency": "BRL",
            "settlement_currency": "BRL",
            "issue_date": "2026-05-01",
            "maturity_date": "2026-04-01",
            "base_monthly_rate": "0.01",
        },
    )
    assert resp.status_code == 422  # Pydantic validation


def test_create_transaction_requires_api_key(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/transactions",
        json={
            "assignor_id": _ACME,
            "settlement_currency": "BRL",
            "base_monthly_rate": "0.01",
            "lines": [
                {
                    "receivable_type_code": "DUPLICATA_MERCANTIL",
                    "face_value_amount": "1000.00",
                    "face_value_currency": "BRL",
                    "issue_date": "2026-04-01",
                    "maturity_date": "2026-05-01",
                }
            ],
        },
    )
    assert resp.status_code == 401


def test_simulate_rejects_invalid_face_currency_format(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/pricing/simulate",
        json={
            "receivable_type_code": "DUPLICATA_MERCANTIL",
            "face_value_amount": "1000.00",
            "face_value_currency": "rSu",
            "settlement_currency": "BRL",
            "issue_date": "2026-04-01",
            "maturity_date": "2026-05-01",
            "base_monthly_rate": "0.01",
        },
    )
    assert resp.status_code == 422


def test_create_transaction_happy_path(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers={"X-API-Key": "test-api-key-12345"},
        json={
            "assignor_id": _ACME,
            "settlement_currency": "BRL",
            "base_monthly_rate": "0.01",
            "lines": [
                {
                    "receivable_type_code": "DUPLICATA_MERCANTIL",
                    "face_value_amount": "1000.00",
                    "face_value_currency": "BRL",
                    "issue_date": "2026-04-01",
                    "maturity_date": "2026-05-01",
                },
                {
                    "receivable_type_code": "CHEQUE_PRE_DATADO",
                    "face_value_amount": "500.00",
                    "face_value_currency": "BRL",
                    "issue_date": "2026-04-01",
                    "maturity_date": "2026-06-01",
                },
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "SETTLED"
    assert body["settlement_currency"] == "BRL"
    assert len(body["lines"]) == 2
    assert body["version"] == 1  # liquidate() bumps from 0 to 1


def test_create_transaction_cross_currency_uses_fx_rate(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers={"X-API-Key": "test-api-key-12345"},
        json={
            "assignor_id": _ACME,
            "settlement_currency": "BRL",
            "base_monthly_rate": "0.01",
            "lines": [
                {
                    "receivable_type_code": "DUPLICATA_MERCANTIL",
                    "face_value_amount": "1000.00",
                    "face_value_currency": "USD",
                    "issue_date": "2026-04-01",
                    "maturity_date": "2026-05-01",
                }
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    line = body["lines"][0]
    assert line["face_value_currency"] == "USD"
    assert line["present_value_currency"] == "BRL"
    assert line["applied_exchange_rate"] is not None
    # USD → BRL at 5.25 → PV must be in the BRL thousands, not dollars.
    assert float(line["present_value_amount"]) > 4000


def test_openapi_document_is_valid(client: TestClient) -> None:
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    schema = resp.json()
    assert schema["info"]["title"] == "SRM Credit Engine"
    assert "/api/v1/pricing/simulate" in schema["paths"]
    assert "/api/v1/transactions" in schema["paths"]
