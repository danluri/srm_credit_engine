# C4 — Level 2: Container View

Zooming into the **SRM Credit Engine** system to show the deployable
containers, their technology choices, and how they talk to each other.

```mermaid
C4Container
    title Container Diagram — SRM Credit Engine

    Person(operator, "Mesa Operator")
    Person(risk, "Risk Analyst")

    System_Boundary(srm, "SRM Credit Engine") {
      Container(web, "Operator Console", "React 18 + Vite + TS", "Single-page app: build tx,\nstatement grid, AI risk page")
      Container(api, "Transactional API", "FastAPI + Python 3.12", "Clean Architecture core:\nHTTP, pricing, settlement, reports")
      Container(ai,  "AI Sidecar",        "Flask + LangChain",   "Risk narrative, with\nheuristic fallback")
      ContainerDb(db, "Credit Database",  "PostgreSQL 16",       "transactions, receivables,\nassignors, exchange_rates")
    }

    System_Ext(llm, "LLM Provider", "OpenAI / Anthropic")
    System_Ext(prom, "Prometheus", "Metrics scraper")

    Rel(operator, web, "Uses", "HTTPS")
    Rel(risk, web, "Uses", "HTTPS")
    Rel(web, api, "JSON over HTTPS", "/api/v1/*")
    Rel(api, ai, "Proxy risk-explanation", "HTTP (internal)")
    Rel(api, db, "SQL (SQLAlchemy write,\nraw SQL read)", "TCP 5432")
    Rel(ai, llm, "LangChain chat completion", "HTTPS")
    Rel(prom, api, "Scrapes /metrics", "HTTPS")
```

## Containers

### 1. Operator Console — `frontend/`
- **Tech:** React 18, TypeScript 5.5, Vite 5, TanStack Query 5, React Router 6.
- **Responsibilities:**
  - Transaction builder (`OperatorPanel`).
  - Paginated statement grid with filters (`StatementPage`).
  - AI risk narrative UI (`AiRiskPage`).
- **Key decisions:**
  - Amounts kept as **strings** in transit to preserve `Decimal`
    precision across JSON.
  - TanStack Query handles retries, caching and stale-while-revalidate
    on reads; write mutations display the returned aggregate version
    for optimistic-lock awareness.

### 2. Transactional API — `backend/app/` (FastAPI)
- **Tech:** FastAPI 0.110+, Pydantic v2, SQLAlchemy 2.0, Alembic,
  `orjson`, `structlog`, `prometheus-client`, `tenacity`.
- **Inner structure (see ADR-002):**
  - `domain/` — pure entities & value objects.
  - `application/` — use cases & ports.
  - `infrastructure/` — SQLAlchemy repos, raw-SQL reader, HTTP clients.
  - `interfaces/api/` — routers, middleware, DI container.
- **Boundary concerns:**
  - API key auth (HMAC-compared).
  - Request-ID correlation via `contextvars`.
  - Centralised error-handler mapping domain errors → HTTP statuses.
  - `/metrics` Prometheus exposition.

### 3. AI Sidecar — `backend/app/ai_service/` (Flask)
- **Tech:** Flask 3, LangChain + provider SDKs (lazy-imported).
- **Endpoints:**
  - `GET /health`
  - `POST /risk-explanation`
- **Fallback:** if `SRM_AI_MODE=mock` or credentials are missing,
  runs a deterministic `HeuristicRiskExplainer` (no network).
- **Why separate:** see ADR-001 & ADR-006 — isolate import surface,
  blast radius, and scaling profile of LLM workloads.

### 4. Credit Database — `postgres:16-alpine`
- **Tech:** PostgreSQL 16.
- **Schemas:** one DB, one schema; tables described in
  [`er-model.md`](er-model.md) and seeded by
  [`docs/sql/init.sql`](../sql/init.sql).
- **Migrations:** Alembic — head is versioned in `backend/migrations/`.

## Cross-cutting concerns

- **Observability** — all containers emit JSON logs with `request_id`.
  The FastAPI container exposes `/metrics`; we can add sidecar
  exporters for Postgres/Flask as needed.
- **Secrets** — environment variables only. In production we expect
  them sourced from a secrets manager (AWS Parameter Store / HashiCorp
  Vault) rather than baked into images.
- **Networking** — the compose file puts everything on one bridge
  network. In production the API is the only container exposed; the
  AI sidecar is internal.
- **Stateful containers** — Postgres is the only one. Both API and AI
  containers are fully stateless and horizontally scalable.
