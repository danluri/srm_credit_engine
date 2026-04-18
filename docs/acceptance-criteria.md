# Acceptance Criteria — SRM Credit Engine

A checklist mapping the case brief's explicit requirements to what
this repository delivers. Use as a review aid.

## 1. Core product rules

| Requirement                                       | Where                                                                                          | Evidence                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Price receivables with `PV = FV / (1+base+spread)^t` | `backend/app/domain/entities/transaction.py`, `pricing_strategies/*`                           | Unit tests in `backend/tests/unit/domain/test_pricing.py`         |
| Different strategy per receivable type            | `domain/services/pricing_strategies/registry.py`                                               | `test_pricing_strategy_registry.py`                               |
| Three initial types (Duplicata, Cheque, Contrato) | `DUPLICATA_MERCANTIL`, `CHEQUE_PRE_DATADO`, `CONTRATO_MUTUO` strategies                        | Seeded in `docs/sql/init.sql`; enum in tests                      |
| Multi-currency (BRL, USD)                         | `domain/value_objects/money.py`, `exchange_rate.py`                                            | `test_money.py`, `test_exchange_rate.py`                          |
| Staleness gating for FX rates                     | `ExchangeRate.convert_strict(max_age_minutes=...)`                                              | `test_exchange_rate_staleness`                                    |
| ACID settlement under concurrency                 | Optimistic locking (ADR-005); `SqlAlchemyTransactionRepository.liquidate`                      | Integration test `test_optimistic_conflict_returns_409`           |
| Domain state machine (DRAFT/PENDING/SETTLED)      | `Transaction` aggregate                                                                         | `test_transaction_state_machine.py`                               |

## 2. Architecture & code quality

| Requirement                                       | Where                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Clean Architecture / Ports & Adapters             | `backend/app/{domain,application,infrastructure,interfaces}` + ADR-002                         |
| SOLID across boundaries                           | Protocols in `application/ports/`, inheritance-free Strategy, single-responsibility use cases  |
| Strategy Pattern for pricing                      | `domain/services/pricing_strategies/` + ADR-003                                                |
| Dependency injection                              | `interfaces/api/container.py` (composition root)                                               |
| Decimal end-to-end, no float at domain boundary   | `Money` VO rejects float; ORJSON with `OPT_PASSTHROUGH_DECIMAL`                                |
| Centralised error handling                        | `interfaces/middleware/error_handler.py`                                                       |
| Structured logging with request correlation       | `interfaces/middleware/logging.py`                                                             |

## 3. API surface

| Requirement                                       | Route                                                                                          |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| OpenAPI auto-generated                            | `/docs`, `/redoc`, `/openapi.json`                                                             |
| Health                                            | `GET /health`                                                                                  |
| Reference data                                    | `GET /api/v1/receivable-types`, `GET /api/v1/assignors`                                        |
| Pricing simulation                                | `POST /api/v1/pricing/simulate`                                                                |
| Create + settle transaction                       | `POST /api/v1/transactions` (auth-required)                                                    |
| Analytical settlement statement (server-side page)| `GET /api/v1/reports/settlement-statement?page=1&size=25&...`                                  |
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
| Provider-agnostic                                 | `SRM_AI_MODE` env: `mock` / `openai` / `anthropic`                                              |
| Deterministic fallback                            | `HeuristicRiskExplainer` — no network, used in tests & on credential miss                       |
| Tests run offline                                 | `tests/unit/ai_service/` — 13 tests, zero network                                               |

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
| Circuit-breaker / fallback                        | `HeuristicRiskExplainer` auto-engages on credential miss or import failure                     |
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
| This acceptance criteria matrix                   | `docs/acceptance-criteria.md` (this file)                                                      |
| Main README                                       | `README.md`                                                                                    |

## 10. Test & build health at submission

- **Backend**: `pytest -q` — all tests green; 100% of critical paths
  (domain, application, HTTP boundary, FX math, AI fallback) covered.
- **Frontend**: `npm run typecheck && npm test && npm run build` —
  all green.
- **Docker**: `docker compose up --build` — boots Postgres, FastAPI
  (port 8000), Flask sidecar (port 5001), Vite dev server (port 5173).
- **Seed data**: USD/BRL rate, two assignors, three receivable types
  pre-loaded so the UI is usable from a cold boot.
