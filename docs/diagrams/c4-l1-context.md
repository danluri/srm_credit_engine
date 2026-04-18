# C4 — Level 1: System Context

Who uses the **SRM Credit Engine** and what external systems it talks to.

```mermaid
C4Context
    title System Context — SRM Credit Engine

    Person(operator, "Mesa Operator", "Builds & settles receivables\noperations for the FIDC fund")
    Person(risk, "Risk Analyst", "Reads analytical\nstatement + AI narrative")

    System_Boundary(srm, "SRM Credit Engine") {
      System(core, "SRM Credit Engine", "Prices receivables, runs ACID settlement,\nexposes REST API + operator console")
    }

    System_Ext(llm, "LLM Provider", "OpenAI / Anthropic\n(used by AI sidecar)")
    System_Ext(fx,  "FX Data (manual today)", "Exchange rates ingested\nby operator or market feed")
    System_Ext(metrics, "Prometheus / Grafana", "Collects /metrics exposition\nand request logs")

    Rel(operator, core, "Builds & settles operations", "HTTPS")
    Rel(risk, core, "Reads statement & risk narrative", "HTTPS")
    Rel(core, llm, "Generates risk narrative (optional)", "HTTPS")
    Rel(core, fx, "Pulls FX rate (future feed)", "HTTPS")
    Rel(metrics, core, "Scrapes /metrics, collects logs", "HTTPS")
```

## Actors

- **Mesa Operator** — the primary user. Works inside the operator
  console (React) to build transactions from assignor + receivables,
  simulate pricing, submit for settlement, and correct errors.
- **Risk Analyst** — read-heavy user. Consumes the paginated
  settlement statement, downloads slices by date/assignor/currency,
  and uses the AI risk narrative to prepare committee memos.

## External systems

- **LLM Provider** — OpenAI or Anthropic, reached through LangChain.
  Optional: when keys are missing, the AI sidecar returns a
  deterministic heuristic narrative.
- **FX Data** — today an operator-maintained table of exchange rates.
  The architecture anticipates replacing this with a B3 / Reuters
  feed, gated by the `exchange_rates.max_age_minutes` staleness rule.
- **Observability stack** — Prometheus scrapes `/metrics`; structured
  JSON logs flow to whatever log aggregator is present (stdout today).

## What the SRM Credit Engine is responsible for

- Canonical source of truth for **transactions**, **receivables**,
  **assignors**, **exchange rates**.
- Pricing by product type (Duplicata, Cheque, Contrato).
- Multi-currency conversion (BRL ↔ USD) with staleness gating.
- ACID settlement with optimistic locking.
- Analytical reporting (server-side pagination, date/currency filters).
- AI narrative generation (via the Flask sidecar).

## What it is NOT responsible for

- Onboarding assignors (assumed done upstream in a CRM).
- Movement of money (this is an accounting-of-record system; the
  actual payment rails live outside this repository).
- Compliance / KYC checks (delegated to an external service we
  anticipate plugging in behind a port).
