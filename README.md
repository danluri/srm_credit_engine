# SRM Credit Engine

Multi-currency receivables pricing & ACID settlement platform for the **SRM Asset** FIDC fund.
End-to-end solution — FastAPI monolith, Flask/LangChain sidecar for AI narrative,
React operator console, Clean Architecture, Strategy Pattern, optimistic locking,
server-side-paginated analytical reports, Prometheus metrics and structured logs.

> Status: production-grade reference implementation. 101+ tests, 100% of
> critical paths covered (domain, application, HTTP boundary, FX math, AI
> fallback).

---

## Table of Contents

1. [Quickstart](#quickstart)
2. [Architecture at a glance](#architecture-at-a-glance)
3. [How the pricing engine works](#how-the-pricing-engine-works)
4. [Folder layout](#folder-layout)
5. [Running locally](#running-locally)
6. [Testing](#testing)
7. [Observability](#observability)
8. [Git workflow](#git-workflow)
9. [High-scale design (1M tx/min)](#high-scale-design-1m-txmin)
10. [Links to deliverables](#links-to-deliverables)

---

## Quickstart

```bash
# 1. Boot everything (Postgres + FastAPI + Flask + Vite dev server)
docker compose up --build

# 2. UIs & endpoints
open http://localhost:5173                 # React operator console
open http://localhost:8000/docs            # Swagger (FastAPI)
open http://localhost:8000/redoc           # Redoc
curl http://localhost:8000/health
curl http://localhost:8000/metrics         # Prometheus exposition
```

Hot-reload is wired on the backend (uvicorn `--reload`) and on the frontend
(Vite HMR) out of the box. Postgres seeds with two assignors, the three
receivable types (`DUPLICATA_MERCANTIL`, `CHEQUE_PRE_DATADO`, `CONTRATO_MUTUO`)
and a USD/BRL exchange rate so the UI is immediately usable.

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
docker compose up --build
```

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

# AI sidecar
SRM_AI_MODE=mock python -m app.ai_service.flask_app   # port 5001

# Frontend
cd ../frontend
npm install
npm run dev
```

### Environment variables

| Var                              | Default                                           | Purpose                         |
| -------------------------------- | ------------------------------------------------- | ------------------------------- |
| `SRM_DATABASE_URL`               | `postgresql+psycopg://srm:srm_dev_pwd@db/srm_credit` | SQLAlchemy URL              |
| `SRM_API_KEY`                    | `dev-local-key`                                   | protects write endpoints       |
| `SRM_AI_SERVICE_URL`             | `http://ai:5001`                                  | Flask sidecar URL               |
| `SRM_AI_MODE`                    | `mock`                                            | `mock` / `openai` / `anthropic` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | —                                           | LLM creds (optional)           |
| `SRM_EXCHANGE_RATE_MAX_AGE_MINUTES` | `1440`                                         | FX staleness cutoff             |
| `SRM_CORS_ORIGINS`               | `http://localhost:5173`                           | comma-sep list                  |

---

## Testing

```bash
# Backend — 101 tests, unit + integration
cd backend && pytest

# Frontend — typecheck + unit
cd frontend && npm run typecheck && npm test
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
- **High-scale design** — [`docs/high-scale-design.md`](docs/high-scale-design.md)
- **Acceptance criteria** — [`docs/acceptance-criteria.md`](docs/acceptance-criteria.md)

---

## License

MIT — see [`LICENSE`](LICENSE) (if present) or your preferred terms.
