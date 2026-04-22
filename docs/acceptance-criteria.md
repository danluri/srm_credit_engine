# Acceptance Criteria — SRM Credit Engine

A checklist mapping the case brief's explicit requirements to what
this repository delivers. Use as a review aid.

## 1. Core product rules

| Requirement                                       | Where                                                                                          | Evidence                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Price receivables with `PV = FV / (1+base+spread)^t` | `backend/app/domain/services/pricing.py`                                                       | Unit tests in `backend/tests/unit/domain/test_pricing_strategy.py` |
| Different strategy per receivable type            | `backend/app/domain/services/pricing.py` (`PricingStrategyRegistry`)                           | `test_pricing_strategy.py`                                        |
| Three initial types (Duplicata, Cheque, Contrato) | `DUPLICATA_MERCANTIL`, `CHEQUE_PRE_DATADO`, `CONTRATO_MUTUO` strategies                        | Seeded in `docs/sql/init.sql`; enum in tests                      |
| Multi-currency (BRL, USD)                         | `domain/value_objects/money.py`, `exchange_rate.py`                                            | `test_money.py`, `test_exchange_rate.py`                          |
| Staleness gating for FX rates                     | `ExchangeRate.convert_strict(max_age_minutes=...)`                                             | `backend/tests/unit/domain/test_exchange_rate.py`                 |
| ACID settlement under concurrency                 | Optimistic locking (ADR-005); `SqlAlchemyTransactionRepository.update_with_version`             | Domain/application tests cover version conflict behavior          |
| Domain state machine (DRAFT/PENDING/SETTLED)      | `Transaction` aggregate                                                                         | `backend/tests/unit/domain/test_transaction.py`                   |

## 2. Architecture & code quality

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Clean Architecture / Ports & Adapters             | `backend/app/{domain,application,infrastructure,interfaces}` + ADR-002                         |
| SOLID across boundaries                           | Protocols in `application/ports/`, inheritance-free Strategy, single-responsibility use cases  |
| Strategy Pattern for pricing                      | `backend/app/domain/services/pricing.py` + ADR-003                                             |
| Dependency injection                              | `backend/app/interfaces/di/container.py` (composition root)                                    |
| Decimal end-to-end, no float at domain boundary   | `Money` VO rejects float; ORJSON with `OPT_PASSTHROUGH_DECIMAL`                                |
| Centralised error handling                        | `interfaces/middleware/error_handler.py`                                                       |
| Structured logging with request correlation       | `interfaces/middleware/logging.py`                                                             |

## 3. API surface

| Requirement                                       | Route                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| OpenAPI auto-generated                            | `/docs`, `/redoc`, `/openapi.json`                                                             |
| Health                                            | `GET /health`                                                                                  |
| Reference data                                    | `GET /api/v1/catalog/receivable-types`, `GET /api/v1/catalog/assignors`                       |
| Pricing simulation                                | `POST /api/v1/pricing/simulate`                                                                |
| Create + settle transaction                       | `POST /api/v1/transactions` (auth-required)                                                    |
| Analytical settlement statement (server-side page)| `GET /api/v1/reports/settlement-statement?start_date=...&end_date=...&limit=25&offset=0`       |
| AI risk narrative (proxy to sidecar)              | `POST /api/v1/ai/risk-explanation`                                                             |
| Prometheus metrics                                | `GET /metrics`                                                                                 |
| Auth via API key                                  | `X-API-Key` header, HMAC-compared                                                              |

## 4. Data layer

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| PostgreSQL 16 in Compose                          | `docker-compose.yml`                                                                           |
| DDL + seeds                                       | `docs/sql/init.sql`                                                                            |
| Alembic migrations                                | `backend/migrations/`                                                                          |
| Cross-dialect (SQLite for tests, Postgres prod)   | SQLAlchemy 2.0 `Uuid` type; no `::` casts in raw SQL                                           |
| Raw-SQL analytical reader (CQRS-light)            | `infrastructure/repositories/settlement_reader.py` + ADR-004                                   |

## 5. Frontend

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| React 18 + Vite + TS                              | `frontend/`                                                                                    |
| Operator panel (build + settle tx)                | `frontend/src/pages/OperatorPanel.tsx`                                                          |
| Statement page with server-side pagination        | `frontend/src/pages/StatementPage.tsx`                                                          |
| AI risk page                                      | `frontend/src/pages/AiRiskPage.tsx`                                                             |
| Typed API client + MSW-ready types                | `frontend/src/api/`                                                                             |
| Unit tests (format helpers)                       | `frontend/src/lib/format.test.ts` — 5 tests                                                    |

## 6. AI layer

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| LangChain used                                    | `backend/app/ai_service/risk_chain.py` (`LangChainRiskExplainer`)                               |
| Flask sidecar                                     | `backend/app/ai_service/flask_app.py`                                                           |
| Provider-agnostic                                 | `SRM_AI_MODE` env: `mock` / `openai` / `anthropic` / `ollama`                                  |
| Deterministic fallback                            | `HeuristicRiskExplainer` — no network, used in tests & on credential miss                       |
| Tests run offline                                 | `tests/unit/ai_service/` — 13 collected tests, zero network                                     |
| AI narrative evals                                | `tests/evals/` — offline heuristic eval plus opt-in `ollama` Mistral eval; real Mistral run passed 4/4 cases |

## 7. Observability

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Structured JSON logs                              | `structlog` configured in `interfaces/api/main.py`                                              |
| Request-ID correlation                            | `contextvars`-bound in `LoggingMiddleware`                                                      |
| Prometheus metrics                                | `prometheus-client`, `/metrics` route                                                          |
| Domain-aware error catalogue                      | `interfaces/middleware/error_handler.py`                                                       |

## 8. Resilience

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Retry with backoff on external LLM call           | `tenacity` wrapper in `ai_service/risk_chain.py`                                                |
| Circuit-breaker / fallback                        | `HeuristicRiskExplainer` auto-engages on credential miss, import failure or exhausted runtime call |
| Optimistic-lock 409 handling                       | Domain error → HTTP 409 via error catalogue                                                     |

## 9. Deliverables (Specialist / Staff / Principal)

| Requirement                                       | File                                                                                           |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| ADRs                                              | `docs/adr/001-*.md` … `006-*.md`                                                                |
| C4 Level 1 + Level 2                              | `docs/diagrams/c4-l1-context.md`, `c4-l2-container.md`                                          |
| ER diagram                                        | `docs/diagrams/er-model.md`                                                                    |
| 1M tx/min design                                  | `docs/high-scale-design.md`                                                                    |
| AI usage disclosure                               | `AI_USAGE.md`                                                                                  |
| Git workflow rationale                            | `docs/git-workflow.md`                                                                         |
| Operational runbook                               | `docs/runbook.md`                                                                              |
| This acceptance criteria matrix                   | `docs/acceptance-criteria.md` (this file)                                                      |
| Main README                                       | `README.md`                                                                                    |

## 10. Test & build health at submission

- **Backend**: `pytest -q` — 92 tests green and 1 optional Ollama eval skipped by default; critical paths
  (domain, application, HTTP boundary, FX math, AI fallback) covered.
- **Real Mistral eval**: `docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"` — 4/4 cases passed against `mistral:latest`; latest observed CPU-only latency was about 130-296 seconds per case, with the run completing in roughly 702 seconds.
- **Frontend**: `npm run typecheck && npm test` — typecheck green and
  5 unit tests green.
- **Docker**: `docker-compose --profile ollama up -d --build` — boots
  Postgres, FastAPI (port 8000), Flask sidecar (port 5001), Vite dev server
  (port 5173), and optional Ollama runtime.
- **Seed data**: USD/BRL rate, two assignors, three receivable types
  pre-loaded so the UI is usable from a cold boot.
