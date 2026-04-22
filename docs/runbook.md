# Operational Runbook

This runbook is the operator-facing checklist for running and diagnosing SRM
Credit Engine locally. It complements the README by focusing on repeatable
operations, health checks and recovery steps.

## 1. Start The Stack

Full review stack, including Ollama/Mistral:

```bash
docker-compose --profile ollama up -d --build
```

If your Docker installation exposes Compose as a plugin:

```bash
docker compose --profile ollama up -d --build
```

Core transactional stack without local AI runtime:

```bash
docker-compose up -d --build
```

The FastAPI AI proxy has deterministic fallback behavior, so pricing and
settlement remain testable even when the Ollama profile is not active.

## 2. Health Checks

```bash
curl http://localhost:8000/health
curl http://localhost:8000/metrics
docker-compose --profile ollama ps
```

Expected local ports:

| Service | URL |
| --- | --- |
| Frontend | `http://localhost:5173` |
| FastAPI Swagger | `http://localhost:8000/docs` |
| FastAPI Redoc | `http://localhost:8000/redoc` |
| Prometheus metrics | `http://localhost:8000/metrics` |
| Flask AI sidecar | `http://localhost:5001` |
| Ollama | `http://localhost:11434` |

## 3. Swagger Authentication

Protected local endpoints require `X-API-Key`.

In Swagger:

1. Open `http://localhost:8000/docs`.
2. Click **Authorize**.
3. Paste the key value only:
   ```text
   dev-local-key
   ```
4. Do not type `X-API-Key` in the field; Swagger adds the header name.

Protected endpoints:

- `POST /api/v1/transactions`
- `POST /api/v1/exchange-rates`
- `GET /api/v1/reports/settlement-statement`

## 4. Core Business Smoke Test

1. Confirm catalog data:
   ```bash
   curl http://localhost:8000/api/v1/catalog/receivable-types
   ```
2. Simulate pricing:
   ```bash
   curl -X POST http://localhost:8000/api/v1/pricing/simulate \
     -H "Content-Type: application/json" \
     -d '{
       "receivable_type_code": "DUPLICATA_MERCANTIL",
       "face_value_amount": "10000.00",
       "face_value_currency": "BRL",
       "settlement_currency": "BRL",
       "issue_date": "2026-04-22",
       "maturity_date": "2026-05-22",
       "base_monthly_rate": "0.0100"
     }'
   ```
3. Create and settle a transaction through Swagger or the frontend.
4. Verify the analytical statement:
   ```bash
   curl "http://localhost:8000/api/v1/reports/settlement-statement?start_date=2026-04-01&end_date=2026-04-30&limit=25&offset=0" \
     -H "X-API-Key: dev-local-key"
   ```

## 5. Quality Gates

Backend:

```bash
cd backend
ruff check app tests
ruff format --check app tests
mypy app
pytest -q
```

Frontend:

```bash
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
```

On Windows or sandboxed shells, Node and Docker may need unsandboxed access to
user-level paths used by Docker Desktop and npm.

## 6. AI Evaluation

Offline eval, suitable for CI:

```bash
docker-compose --profile ollama exec -T backend sh -c "cd /app && pytest tests/evals -m 'evals and not ollama' --no-cov -s -vv"
```

Real Mistral eval:

```bash
docker-compose --profile ollama up -d ollama ollama-init
docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"
```

Latest recorded local result:

```text
cases=4 passed=4 p50_ms=143359.11 p95_ms=296232.85
PASSED
```

This is intentionally opt-in because local Mistral inference is CPU-bound on
many laptops and can take several minutes.

## 7. Logs And Diagnostics

```bash
docker-compose --profile ollama logs -f backend
docker-compose --profile ollama logs -f ai
docker-compose --profile ollama logs -f ollama
docker-compose --profile ollama logs -f frontend
```

Useful checks:

```bash
docker-compose --profile ollama exec -T ollama ollama list
docker-compose --profile ollama exec -T ai python -c "from app.ai_service.risk_chain import build_explainer; print(type(build_explainer()).__name__)"
```

Expected AI explainer with the Ollama profile active:

```text
OllamaRiskExplainer
```

## 8. Common Incidents

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Swagger returns 401 | Missing or wrong API key | Use `Authorize` with `dev-local-key`; do not type the header name |
| `llama2` appears in `ollama list` | Stale Docker volume cache | Run `docker-compose --profile ollama exec -T ollama ollama rm llama2` |
| Ollama eval is very slow | CPU-only inference | Treat as expected for local eval; use GPU/cloud/smaller model for production |
| AI endpoint returns heuristic confidence | Sidecar/model unavailable or provider failed | Check `ai` and `ollama` logs; fallback is expected resilience behavior |
| Docker says `unknown command: docker compose` | Compose plugin unavailable | Use `docker-compose` executable |
| Node fails with permission errors on Windows | Sandbox/user path restriction | Run frontend commands outside restricted shell |

## 9. Recovery Guidance

Restart app services:

```bash
docker-compose --profile ollama restart backend ai frontend
```

Recreate the full local stack:

```bash
docker-compose --profile ollama down
docker-compose --profile ollama up -d --build
```

Preserve database/model volumes unless intentionally resetting local state.
Removing Docker volumes deletes seeded database state and downloaded Ollama
models.

## 10. Production Notes

- Rotate `dev-local-key`; it is a development default only.
- Replace local Ollama CPU inference with GPU-backed inference or a managed
  provider before relying on AI latency in production.
- Add idempotency keys to settlement writes before the high-scale architecture.
- Add domain-specific Prometheus counters for liquidation volume, conflicts,
  FX staleness rejections and AI fallback counts.
- Treat the documented `LangChainDeprecationWarning` as a dependency upgrade
  task: migrate to `langchain-ollama` / `OllamaLLM`.
