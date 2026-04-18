# Entity-Relationship Model

Logical data model for the SRM Credit Engine. The physical DDL lives
in [`docs/sql/init.sql`](../sql/init.sql) and the authoritative
migration chain is under `backend/migrations/`.

```mermaid
erDiagram
    ASSIGNORS ||--o{ TRANSACTIONS : "originates"
    ASSIGNORS {
        UUID   id PK
        TEXT   document_number
        TEXT   display_name
        TIMESTAMPTZ created_at
    }

    RECEIVABLE_TYPES ||--o{ RECEIVABLES : "classifies"
    RECEIVABLE_TYPES {
        UUID   id PK
        TEXT   code   "DUPLICATA_MERCANTIL|CHEQUE_PRE_DATADO|CONTRATO_MUTUO"
        TEXT   display_name
        NUMERIC base_monthly_rate
    }

    CURRENCIES ||--o{ RECEIVABLES : "face currency"
    CURRENCIES ||--o{ TRANSACTIONS : "settlement currency"
    CURRENCIES ||--o{ EXCHANGE_RATES : "base / quote"
    CURRENCIES {
        TEXT code PK "BRL|USD"
        TEXT display_name
    }

    TRANSACTIONS ||--|{ RECEIVABLES : "contains"
    TRANSACTIONS {
        UUID   id PK
        UUID   assignor_id FK
        TEXT   settlement_currency_code FK
        TEXT   status "DRAFT|PENDING|SETTLED|FAILED"
        NUMERIC total_face_value
        NUMERIC total_present_value
        NUMERIC total_discount
        NUMERIC fx_rate_applied
        TIMESTAMPTZ created_at
        TIMESTAMPTZ settled_at
        INTEGER version  "optimistic-lock"
    }

    RECEIVABLES {
        UUID   id PK
        UUID   transaction_id FK
        UUID   receivable_type_id FK
        TEXT   face_currency_code FK
        NUMERIC face_value
        NUMERIC effective_rate
        NUMERIC present_value
        NUMERIC discount
        INTEGER term_days
        DATE    due_date
    }

    EXCHANGE_RATES {
        UUID   id PK
        TEXT   base_currency_code  FK
        TEXT   quote_currency_code FK
        NUMERIC rate
        TIMESTAMPTZ quoted_at
        TIMESTAMPTZ recorded_at
    }
```

## Key invariants

- **Currency strictness** — every monetary column carries its currency
  via the `currencies.code` FK. The domain `Money` value object
  refuses arithmetic across currencies; this is modelled at the
  database level to prevent silent data drift.
- **Transaction state machine** — `status` transitions are enforced in
  domain code (`Transaction` aggregate) and by the repository writes.
  The `version` column (see ADR-005) backstops concurrent updates at
  the database layer.
- **Rate freshness** — `exchange_rates.quoted_at` is always stored in
  UTC. Reads apply a `max_age_minutes` staleness gate (default
  1440m, configurable via `SRM_EXCHANGE_RATE_MAX_AGE_MINUTES`).
- **Monetary columns** are all `NUMERIC` (Postgres) / `DECIMAL`
  (SQLite test dialect). Never `DOUBLE PRECISION`.

## Index strategy (write path)

- `transactions(assignor_id, status, settled_at)` — speeds up the
  statement report's most common filter.
- `receivables(transaction_id)` — foreign-key lookups.
- `exchange_rates(base_currency_code, quote_currency_code, quoted_at DESC)`
  — the "latest rate" query.

## Analytical read shape

The settlement statement is materialised at read time by
`RawSqlSettlementReader` (see ADR-004). It joins
`transactions ⋈ receivables ⋈ assignors ⋈ exchange_rates` and applies
date / assignor / currency filters via bound parameters. The
projection is intentionally narrow (around 10 columns) so that a
single page (default 25 rows) fits in a fast plan.

## Why UUID primary keys?

- Safe to generate client-side and server-side without coordination.
- No information leak (sequential IDs expose volume).
- Forward-compatible with sharded architectures (see
  [`docs/high-scale-design.md`](../high-scale-design.md)).
