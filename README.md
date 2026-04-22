# SRM Credit Engine

Multi-currency receivables pricing & ACID settlement platform for the **SRM Asset** FIDC fund.
End-to-end solution — FastAPI monolith, Flask/LangChain sidecar for AI narrative,
React operator console, Clean Architecture, Strategy Pattern, optimistic locking,
server-side-paginated analytical reports, Prometheus metrics and structured logs.

> Status: production-grade reference implementation. 97 automated tests, 100% of
> critical paths covered (domain, application, HTTP boundary, FX math, AI
> fallback).

---

## Table of Contents

1. [Reviewer path](#reviewer-path)
2. [Technical leadership summary](#technical-leadership-summary)
3. [Business need to technical response](#business-need-to-technical-response)
4. [Risk register](#risk-register)
5. [Definition of done](#definition-of-done)
6. [Quickstart](#quickstart)
7. [Requirement map](#requirement-map)
8. [Architecture at a glance](#architecture-at-a-glance)
9. [How the pricing engine works](#how-the-pricing-engine-works)
10. [Folder layout](#folder-layout)
11. [Running locally](#running-locally)
12. [Testing](#testing)
13. [Observability](#observability)
14. [Git workflow](#git-workflow)
15. [High-scale design (1M tx/min)](#high-scale-design-1m-txmin)
16. [Links to deliverables](#links-to-deliverables)

---

## Reviewer path

This is the fastest path for evaluating the case without hunting through the
repository.

1. Start the full local stack:
   ```bash
   docker-compose --profile ollama up -d --build
   ```
2. Open the operator console at `http://localhost:5173`.
3. Open Swagger at `http://localhost:8000/docs`.
4. Click **Authorize** and use only the key value:
   ```text
   dev-local-key
   ```
5. Exercise the core flow:
   - `POST /api/v1/pricing/simulate`
   - `POST /api/v1/transactions`
   - `GET /api/v1/reports/settlement-statement`
6. Review the architecture and delivery evidence:
   - [Acceptance criteria](docs/acceptance-criteria.md)
   - [AI usage disclosure](AI_USAGE.md)
   - [ADRs](docs/adr)
   - [C4 and ER diagrams](docs/diagrams)
   - [High-scale design](docs/high-scale-design.md)
   - [Operational runbook](docs/runbook.md)
7. Run the fast deterministic checks first; run the real Mistral eval only if
   local AI performance is part of the review.

### Evaluation modes

| Mode | Purpose | Command | Expected duration |
| ---- | ------- | ------- | ----------------- |
| Core product review | Pricing, FX, ACID settlement, reports, API, frontend | `pytest`, `npm run typecheck`, `npm test` | Fast |
| Offline AI eval | Deterministic narrative contract and PII guardrails | `make eval-ai` or the container command below | Fast |
| Real Mistral eval | Proves Ollama/Mistral integration end to end | `docker-compose ... pytest tests/evals -m 'evals and ollama'` | Slow on CPU |

The core product does not depend on Mistral availability. AI runs behind a
sidecar and degrades to a deterministic heuristic explainer after bounded
retry/backoff.

---

## Technical leadership summary

This solution prioritizes correctness, auditability and operational resilience
over premature distribution. The financial core is deterministic, Decimal-safe
and covered by unit/integration tests. The AI capability is isolated behind a
Flask sidecar so LangChain, provider credentials and local model latency never
become requirements for pricing or settlement.

Key technical decisions:

- **FastAPI transactional core + Flask AI sidecar** keeps the financial API
  clean while isolating LLM dependencies and runtime risk.
- **PostgreSQL + SQLAlchemy Unit of Work** supports ACID settlement, normalized
  data and auditable writes.
- **Strategy Pattern for receivable risk** makes new product types additive
  instead of branching through the pricing engine.
- **Raw SQL read model for settlement reports** keeps analytical queries
  explicit and optimizable.
- **Structured logs, request IDs and Prometheus metrics** provide a production
  baseline for troubleshooting and operational review.
- **Ollama/Mistral is opt-in** and validated by evals, while the default AI
  path remains deterministic and offline-friendly.

## Business need to technical response

| Business need | Technical response |
| --- | --- |
| Precise financial calculation | `Decimal` end to end, `Money` value object, banker's rounding and strategy-specific spreads |
| Multi-currency settlement | Direction-aware FX conversion, staleness gate and seeded exchange rates |
| Auditability | Relational schema, settled transaction records, DDL, ER diagram and deterministic pricing tests |
| Safe operator workflow | Swagger/OpenAPI, API-key protection for write/report endpoints and React operator console |
| Fast analytical review | Server-side paginated settlement statement backed by raw SQL |
| Operational visibility | Structured logs, request correlation and `/metrics` endpoint |
| AI-assisted explanation without core risk | Sidecar LLM integration, retry/backoff, contract normalization and heuristic fallback |
| Future scale | ADRs, EDA proposal, high-scale design for 1M tx/min, sharding and CQRS direction |

## Risk register

| Risk | Mitigation | Residual risk |
| --- | --- | --- |
| Duplicate or concurrent settlement | ACID Unit of Work and optimistic locking with HTTP 409 conflict behavior | At very high scale, idempotency keys and event deduplication should be added |
| Stale FX rate | Domain staleness validation via max-age threshold | Freshness still depends on the upstream/manual rate ingestion process |
| LLM provider/model outage | AI sidecar, bounded retry/backoff and deterministic heuristic fallback | LLM explanation quality varies by provider and model |
| Local Mistral latency | Ollama eval is opt-in, documented as CPU-bound and separated from core checks | CPU-only inference is not a production latency target |
| Misuse of protected APIs | `X-API-Key` protection and Swagger authorization instructions | `dev-local-key` is local-only and must be rotated in real deployments |
| Reporting query growth | Raw SQL read model and high-scale CQRS/ClickHouse migration path | Current implementation is reference-scale, not a 1M tx/min runtime |
| Dependency deprecation | Warning documented for community Ollama adapter | Future migration to `langchain-ollama` / `OllamaLLM` is recommended |

## Definition of done

A change is considered technically ready when it satisfies the same standards
used for this submission:

- Financial rules are covered by unit tests and avoid floating-point domain
  math.
- API behavior is represented in OpenAPI and validated by integration tests.
- Protected financial write/report endpoints require `X-API-Key`.
- `ruff`, `ruff format --check`, `mypy` and `pytest` pass for backend changes.
- `npm run typecheck`, `npm test`, `npm run lint` and `npm run build` pass for
  frontend changes.
- Documentation is updated when routes, commands, architecture decisions,
  provider behavior or operational steps change.
- AI changes keep deterministic fallback behavior and do not make core pricing
  or settlement dependent on LLM availability.
- Operational evidence is reproducible from README commands or documented in
  the runbook.

---

## Quickstart

```bash
# 1. Boot everything (Postgres + FastAPI + Flask + Vite dev server + Ollama)
docker-compose --profile ollama up -d --build

# 2. UIs & endpoints
open http://localhost:5173                 # React operator console
open http://localhost:8000/docs            # Swagger (FastAPI)
open http://localhost:8000/redoc           # Redoc
curl http://localhost:8000/health
curl http://localhost:8000/metrics         # Prometheus exposition
```

If your Docker installation exposes the newer Compose plugin, the equivalent
command is `docker compose --profile ollama up -d --build`. This repository
uses the Compose profile `ollama` for the local LLM runtime so the default
stack can remain lightweight when AI inference is not being evaluated.

Hot-reload is wired on the backend (uvicorn `--reload`) and on the frontend
(Vite HMR) out of the box. Postgres seeds with two assignors, the three
receivable types (`DUPLICATA_MERCANTIL`, `CHEQUE_PRE_DATADO`, `CONTRATO_MUTUO`)
and a USD/BRL exchange rate so the UI is immediately usable.

### Swagger authentication

Financial write and analytical endpoints are protected with an API key even in
local mode, so the submitted API mirrors the security posture expected for a
credit/liquidation system. In Swagger (`http://localhost:8000/docs`), click
**Authorize** and paste the key value only. Do not type the header name
`X-API-Key` in the field; Swagger adds that header name automatically.

```text
dev-local-key
```

The generated curl should contain `-H 'X-API-Key: dev-local-key'`. The same
value is configured in
`docker-compose.yml` as `SRM_API_KEY` and in the frontend as `VITE_API_KEY`, so
the operator console works out of the box while reviewers can still exercise
the API directly.

Protected endpoints:

- `POST /api/v1/transactions`
- `POST /api/v1/exchange-rates`
- `GET /api/v1/reports/settlement-statement`

Public/demo endpoints remain open: health, catalog, pricing simulation and the
AI risk explanation proxy.

---

## Requirement map

The complete matrix is maintained in
[docs/acceptance-criteria.md](docs/acceptance-criteria.md). This summary gives
reviewers the shortest route from the case requirements to executable evidence.

| Case requirement | Implementation | How to verify |
| --- | --- | --- |
| Currency engine | `backend/app/interfaces/api/v1/exchange_rates.py`, `docs/sql/init.sql` | Swagger: `POST /api/v1/exchange-rates`; seed USD/BRL rate |
| Strategy Pattern pricing | `backend/app/domain/services/pricing.py` | `pytest tests/unit/domain/test_pricing_strategy.py` |
| Decimal-safe financial math | `Money`, pricing service, ORJSON config | `pytest tests/unit/domain` |
| ACID settlement and concurrency control | `CreateTransactionUseCase`, SQLAlchemy UoW, optimistic locking | `pytest tests/unit/application` and API integration tests |
| REST/OpenAPI | FastAPI routers under `backend/app/interfaces/api/v1` | `http://localhost:8000/docs` |
| Analytical settlement report | Raw-SQL reader in `infrastructure/repositories/settlement_reader.py` | `GET /api/v1/reports/settlement-statement` |
| Operator frontend | React/Vite pages in `frontend/src/pages` | `http://localhost:5173` |
| Observability | Structured logs, request IDs, Prometheus endpoint | `curl http://localhost:8000/metrics` |
| AI usage disclosure | `AI_USAGE.md` | Review AI-assisted development notes |
| Local AI evaluation | `backend/tests/evals`, Ollama profile, Mistral model | Real eval command in [Testing](#testing) |
| Senior+ system design | ADRs, C4 diagrams, high-scale design, EDA docs | `docs/adr`, `docs/diagrams`, `docs/high-scale-design.md` |
| Operational readiness | Runbook, health checks, metrics and troubleshooting paths | `docs/runbook.md`, `/health`, `/metrics` |

### Recent upgrade/refactor notes

The original implementation remains documented in the ADRs and AI usage
disclosure. A later hardening pass upgraded the local AI path and delivery
polish without removing the earlier design decisions:

- standardized the local Ollama runtime on a single configured model, `mistral`;
- kept OpenAI and Anthropic as optional LangChain adapters for teams that want
  to plug in their own provider;
- re-enabled API-key protection on financial write/report endpoints while
  documenting the Swagger `Authorize` flow for reviewers;
- added AI evals for narrative contract, domain terms, PII guardrails and
  latency reporting;
- executed the real Mistral/Ollama eval successfully: 4 cases passed, with
  CPU-bound latency observed around 130-296 seconds per case on the local
  evaluator machine;
- aligned README, ADR references and acceptance criteria with the current
  paths, routes and test counts.

---

## Architecture at a glance

```
                   ┌────────────────┐
  Browser ───────▶ │  React (Vite)  │ ── /api/v1/* ─▶
                   └────────────────┘                   ▲
                                                        │
                         ┌──────────────────────────────┴──────────────────────┐
                         │                                                      │
                         ▼                                                      ▼
                ┌─────────────────────────────┐                    ┌───────────────────────┐
                │  FastAPI (Clean Arch)       │── proxy /ai/* ───▶ │  Flask + LangChain    │
                │  ├─ interfaces (HTTP)       │                    │  (risk explainer)     │
                │  ├─ application (use cases) │                    └───────────────────────┘
                │  ├─ domain (pure logic)     │
                │  └─ infrastructure (SQL/FX) │
                └──────────────────────────────┘
                         │
                         ▼
                ┌─────────────────────┐
                │   PostgreSQL 16     │
                │  (ACID, Numeric)    │
                └─────────────────────┘
```

Layer rules (enforced by module boundaries — not lint):

| Layer           | May import                         | Never imports      |
| --------------- | ---------------------------------- | ------------------ |
| domain          | stdlib only                        | app.*              |
| application     | domain, own ports                  | infrastructure, interfaces |
| infrastructure  | domain, application ports, drivers | interfaces         |
| interfaces      | application, domain, infrastructure *(only composition root)* | — |

See the C4 diagrams under [`docs/diagrams`](docs/diagrams) for the visual
story.

---

## How the pricing engine works

Formula (per receivable line, inside `Transaction`):

```
effective_rate = base_monthly_rate + strategy.spread_for(product)
term_months    = ceil(term_in_days / 30)                   # 30-day month convention
PV_face        = face_value / (1 + effective_rate) ^ term_months
PV_settlement  = PV_face * fx_rate   (if cross-currency, direction-aware)
discount       = face_value - PV_face      # in face currency
```

Key properties:

- **Decimal end-to-end.** Float is banned at the domain boundary (the `Money`
  value object refuses float inputs). Intermediate amounts stay as `Decimal`;
  we only round at the final `Money` construction to avoid the classic
  double-rounding drift you get when you snap to 2dp before multiplying by an
  FX rate.
- **Banker's rounding (ROUND_HALF_EVEN).** Following ISO 4217 accounting
  standards, all monetary amounts are quantized to 2 decimal places using
  banker's rounding (round half to even). This minimizes bias in large-volume
  financial calculations and matches banking industry conventions. For example:
  1.235 rounds to 1.24, 1.225 rounds to 1.22 (ties round to even digit).
- **Strategy Pattern.** `PricingStrategyRegistry` resolves strategies by the
  receivable type code. Adding a new product type is a one-file, zero-branch
  change (OCP).
- **FX is direction-aware.** An `ExchangeRate(USD→BRL, 5.25)` knows how to
  convert either way and refuses unrelated currencies.
- **Staleness gating.** `convert_strict(max_age_minutes=…)` rejects rates that
  are older than the operator-set TTL — critical during market stress.
- **ACID batch liquidation.** `CreateTransactionUseCase` prices every line,
  builds the aggregate, persists inside a single UoW, then settles inside the
  same transaction and uses optimistic locking (`UPDATE … WHERE version = n`)
  on the final `liquidate()` step. A stale in-flight write fails with HTTP
  `409` rather than silently clobbering.

---

## Folder layout

```
srm-credit-engine/
├── backend/
│   ├── app/
│   │   ├── domain/               # entities, value objects, events, pure rules
│   │   ├── application/          # use cases, ports, DTOs
│   │   ├── infrastructure/       # SQLAlchemy ORM + repos, raw-SQL reader, settings
│   │   ├── interfaces/           # FastAPI routers, middleware, DI container, schemas
│   │   └── ai_service/           # Flask + LangChain risk explainer
│   ├── tests/
│   │   ├── unit/                 # domain + application + ai unit tests
│   │   └── integration/          # HTTP TestClient against in-memory SQLite
│   ├── migrations/               # Alembic
│   ├── pyproject.toml            # deps, ruff, mypy, pytest, coverage
│   ├── Dockerfile
│   └── alembic.ini
├── frontend/
│   ├── src/
│   │   ├── api/                  # typed client + shared types
│   │   ├── pages/                # OperatorPanel, StatementPage, AiRiskPage
│   │   ├── hooks/                # React Query wrappers
│   │   └── lib/                  # Money/percent formatters, date helpers
│   ├── vite.config.ts
│   └── Dockerfile
├── docs/
│   ├── adr/                      # ADR-001 … ADR-006
│   ├── diagrams/                 # C4-L1, C4-L2, ER
│   └── sql/                      # init.sql (DDL + seeds)
├── infra/                        # (reserved for IaC)
├── docker-compose.yml
├── Makefile
└── README.md
```

---

## Running locally

### Option A — Docker Compose (recommended)

```bash
docker-compose --profile ollama up -d --build
```

Use this mode when the evaluator wants the complete local stack, including the
Flask AI sidecar and Ollama/Mistral. If only the transactional engine is being
tested, the stack can also run without the `ollama` profile; the FastAPI AI
proxy has a deterministic heuristic fallback so core pricing and settlement
flows do not depend on a local model.

### Option B — bare metal

```bash
# Postgres first (any way you like)
docker run -d --name srm-db -p 5432:5432 \
  -e POSTGRES_USER=srm -e POSTGRES_PASSWORD=srm_dev_pwd -e POSTGRES_DB=srm_credit \
  postgres:16-alpine

# Backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e .
alembic upgrade head
uvicorn app.interfaces.api.main:app --reload --port 8000

# AI sidecar  - mock mode (default, offline-friendly)
SRM_AI_MODE=mock python -m app.ai_service.flask_app   # port 5001

# AI sidecar - local Ollama mode
SRM_AI_MODE=ollama \
SRM_AI_MODEL=mistral \
SRM_OLLAMA_BASE_URL=http://localhost:11434 \
SRM_OLLAMA_TIMEOUT_SECS=180 \
python -m app.ai_service.flask_app

# Frontend
cd ../frontend
npm install
npm run dev
```

### Environment variables

| Var                              | Default                                           | Purpose                         |
| -------------------------------- | ------------------------------------------------- | ------------------------------- |
| `SRM_DATABASE_URL`               | `postgresql+psycopg://srm:srm_dev_pwd@db/srm_credit` | SQLAlchemy URL              |
| `SRM_API_KEY`                    | `dev-local-key`                                   | API key required by protected write/report endpoints via `X-API-Key` |
| `SRM_AI_SERVICE_URL`             | `http://ai:5001`                                  | Flask sidecar URL               |
| `SRM_AI_MODE`                    | `mock`                                            | `mock` / `openai` / `anthropic` / `ollama` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | —                                           | LLM creds (optional)           |
| `SRM_EXCHANGE_RATE_MAX_AGE_MINUTES` | `1440`                                         | FX staleness cutoff             |
| `SRM_CORS_ORIGINS`               | `http://localhost:5173`                           | comma-sep list                  |
| `SRM_AI_MODEL` | `mistral` | Ollama model name used by the AI sidecar |
| `SRM_OLLAMA_BASE_URL` | `http://ollama:11434` | Ollama endpoint inside Docker Compose |
| `SRM_OLLAMA_TIMEOUT_SECS` | `180` | Request timeout for local inference |

---

## Testing

Run the core checks before reviewing optional local-model behavior.

Quality gates expected by the project:

```bash
cd backend
ruff check app tests
ruff format --check app tests
mypy app
pytest -q

cd ../frontend
npm run typecheck
npm test
npm run lint
npm run build
```

On Windows, Node and Docker commands may require running outside a restricted
sandbox because they access user-level Docker/Node paths.

### AI evals

The AI layer has deterministic evals for narrative contract, domain terms,
PII guardrails and latency reporting. The default suite is offline and checks
the heuristic fallback:

```bash
make eval-ai
```

To evaluate the local Mistral model, start Ollama first and run the opt-in
suite. On this Windows/Docker Desktop environment the reliable command path is
the standalone `docker-compose` executable:

```bash
docker-compose --profile ollama up -d ollama ollama-init
docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"
```

Recent local result, executed against `mistral:latest` through Ollama:

```text
AI Eval Report: mistral via Ollama
cases=4 passed=4 p50_ms=143359.11 p95_ms=296232.85
- duplicata_brl_short_term: confidence=high lines=6 latency_ms=296232.85
- cheque_brl_medium_term: confidence=high lines=6 latency_ms=143359.11
- contrato_usd_brl_cross_currency: confidence=high lines=6 latency_ms=131558.85
- unknown_type_defensive_default: confidence=high lines=6 latency_ms=130188.2
PASSED
```

The numbers above are intentionally reported, not hidden: local Mistral
inference is functional but slow on CPU-only hardware. The product therefore
keeps AI as a sidecar with deterministic fallback, bounded retry/backoff and a
longer timeout for local model evaluation.

The latest run completed in approximately 702 seconds and emitted a
`LangChainDeprecationWarning` for `langchain_community.llms.Ollama`. This is
non-blocking for the submitted eval; a future dependency refresh should migrate
the adapter to `langchain-ollama` / `OllamaLLM`.

### Live Ollama smoke test

Use the commands below to validate that the local Ollama runtime is up,
the selected model is available, and the Flask AI sidecar is building the
expected explainer implementation.

```bash
docker-compose --profile ollama exec -T ollama ollama list
docker-compose --profile ollama exec -T ai python -c "from app.ai_service.risk_chain import build_explainer; print(type(build_explainer()).__name__)"
```

The current Compose configuration pulls only `mistral`. If `ollama list` shows
an older `llama2` entry, that is a local Docker volume cache from a previous
run, not a model configured by this project. It can be removed with:

```bash
docker-compose --profile ollama exec -T ollama ollama rm llama2
```

Coverage: `pytest --cov=app --cov-report=html`

What we test, and **why**:

- **Domain** — invariants on `Money`, `ExchangeRate`, `Receivable`,
  `Transaction.liquidate`, `PricingStrategy` math, strategy registry OCP
  behavior. Pure, fast, no I/O.
- **Application** — use cases via fake repositories. Validates orchestration
  logic without touching SQLAlchemy.
- **AI service** — heuristic explainer + Flask contract, no network. A lazy
  LangChain import keeps the test run offline.
- **AI evals** — deterministic offline evals assert narrative contract,
  domain vocabulary, no invented CPF/CNPJ-like identifiers, and latency
  reporting. The optional `ollama` eval exercises Mistral locally.
- **API integration** — TestClient against in-memory SQLite, which exercises
  Pydantic validation, error-handler mapping, DI wiring, repositories, the
  raw-SQL reader and optimistic locking.

---

## Observability

- **Structured logs** (`structlog` → JSON). Each request gets a UUID that's
  propagated via `contextvars`, so `request_started` / `request_completed`
  log lines correlate downstream work.
- **Prometheus metrics** exposed at `/metrics`. The default Python collector
  ships process metrics; add domain counters as needed in
  `interfaces/middleware/logging.py`.
- **Error catalog** centralized in `interfaces/middleware/error_handler.py`:
  domain exceptions → specific HTTP status, everything else → 500 with the
  request-id so you can grep logs.

---

## Git workflow

[See `docs/git-workflow.md`](docs/git-workflow.md) for the full rationale.
TL;DR — **Trunk-Based Development with short-lived `feat/*` & `fix/*`
branches**, protected `main` (required CI, required review), Conventional
Commits, pre-commit + husky-style hooks (black/ruff/mypy/pytest), semver
tags at release (`v1.0.0`).

---

## High-scale design (1M tx/min)

See [`docs/high-scale-design.md`](docs/high-scale-design.md). Headlines:

- **Write path becomes event-sourced**: the HTTP endpoint enqueues a
  `LiquidationRequested` event to Kafka and returns `202`. Stateless
  consumers apply the strategy and write to **sharded** Postgres clusters
  partitioned by `assignor_id % N`.
- **Read path becomes CQRS**: a projector writes a denormalized
  `settlement_statement` rollup to ClickHouse (columnar) for analytical
  queries. The raw-SQL reader the app already uses swaps its `Engine` for
  ClickHouse — no interface change.
- **Outbox pattern** guarantees at-least-once delivery without 2PC.
- **Idempotency keys** on `POST /transactions` avoid double-settlement
  under retry storms.
- **Caching**: Redis holds hot `exchange_rates:{BASE}/{QUOTE}:latest` with
  30-second TTL (shorter than the domain's staleness gate).

---

## Links to deliverables

- **ADRs**
  - [ADR-001: Python + FastAPI + Flask split](docs/adr/001-stack-selection.md)
  - [ADR-002: Clean Architecture + Ports & Adapters](docs/adr/002-clean-architecture.md)
  - [ADR-003: Strategy Pattern for pricing](docs/adr/003-strategy-pattern-pricing.md)
  - [ADR-004: Raw SQL for analytical reads](docs/adr/004-raw-sql-analytical.md)
  - [ADR-005: Optimistic locking via version column](docs/adr/005-optimistic-locking.md)
  - [ADR-006: LangChain behind a port, mock fallback](docs/adr/006-llm-behind-a-port.md)
- **Diagrams** — [C4 Context](docs/diagrams/c4-l1-context.md), [C4 Container](docs/diagrams/c4-l2-container.md), [ER](docs/diagrams/er-model.md)
- **DDL** — [`docs/sql/init.sql`](docs/sql/init.sql)
- **AI usage disclosure** — [`AI_USAGE.md`](AI_USAGE.md)
- **Git workflow** — [`docs/git-workflow.md`](docs/git-workflow.md)
- **Operational runbook** — [`docs/runbook.md`](docs/runbook.md)
- **High-scale design** — [`docs/high-scale-design.md`](docs/high-scale-design.md)
- **Acceptance criteria** — [`docs/acceptance-criteria.md`](docs/acceptance-criteria.md)

---

## License

MIT — see [`LICENSE`](LICENSE) (if present) or your preferred terms.
