# Evolution to Event-Driven Architecture (EDA)

> **Status:** Proposal — targets the path from the current modular monolith
> (FastAPI + Postgres) to a streaming, event-first platform able to scale
> beyond 1 M settlements/min and to unlock real-time analytics, ML scoring,
> and cross-team integrations without tight coupling.

This document is the *target* architecture. It complements
[`high-scale-design.md`](./high-scale-design.md) (capacity plan) and the
[ADRs](./adr/). Nothing here replaces the current codebase — it describes
the **incremental evolution** that we already designed the monolith to
support (domain events already exist — see
`app/domain/events/transaction_events.py`).

---

## 1. Why EDA

| Driver | Current pain | EDA solves |
| --- | --- | --- |
| **Scale** | Every write is synchronous through Postgres; downstream consumers (analytics, risk, reconciliation) poll. | Producer–consumer decoupling; N independent consumers; horizontal scale per topic. |
| **Latency** | Reporting joins run on the OLTP DB; contention risk. | Materialized read models populated asynchronously, OLTP stays hot for writes. |
| **Resilience** | A downstream dependency (e.g. CRM) being down blocks the ingestion path. | Events buffered in Kafka; consumers resume from offset. |
| **Audit / replay** | Only structured logs; hard to reprocess a settlement. | Event log *is* the source of truth; replay any window at will. |
| **AI / ML** | Model features built from ad-hoc queries. | Feature stores fed by event streams; models subscribe the same way analysts do. |

---

## 2. Event storming

Event storming session (2 h, whiteboard) distilled the following **bounded
contexts** and **domain events** across the case's "liquidação" lifecycle.

```
┌────────────────────────────────────────────────────────────────────┐
│                  Receivables & Settlement Context                  │
│                                                                    │
│  commands                policies                 events           │
│  ────────                ────────                 ──────           │
│  RegisterAssignor  ─▶                     ─▶  AssignorRegistered   │
│  QuotePricing      ─▶  (read-only query)                           │
│  CreateTransaction ─▶  validate FX rate   ─▶  TransactionCreated   │
│                    ─▶  atomic persistence ─▶  TransactionLiquidated│
│  CancelTransaction ─▶  idempotent         ─▶  TransactionCancelled │
│  UpdateExchangeRate─▶                     ─▶  ExchangeRateQuoted   │
│                                                                    │
└────────────────────────────────────────────────────────────────────┘
      ▲                                              │
      │                                              ▼
┌────────────┐                          ┌──────────────────────────┐
│  Risk &    │                          │  Reporting & Analytics   │
│  Pricing   │◀──── ExchangeRateQuoted  │  (CQRS-light today,      │
│  Context   │                          │   materialized views     │
│            │                          │   tomorrow)              │
└────────────┘                          └──────────────────────────┘
      ▲
      │
      ▼
┌──────────────┐           ┌──────────────────────┐
│  AI / LLM    │           │  External partners   │
│  (risk       │           │  (ERP, CRM, BI, ...) │
│  narratives) │           └──────────────────────┘
└──────────────┘
```

### Domain events (implemented today, still in-process)

The aggregate already publishes:

| Event | Published when | Fields (excerpt) |
| --- | --- | --- |
| `TransactionCreated` | `Transaction.open()` | transaction_id, assignor_id, totals |
| `TransactionLiquidated` | `Transaction.liquidate()` | transaction_id, settled_at, total_present_value |
| `TransactionCancelled` | `Transaction.cancel()` | transaction_id, reason |

See `app/domain/events/transaction_events.py`. They bubble up to
`pull_events()` on the aggregate but are **not yet dispatched** — that is
exactly the extension point this proposal targets.

### Commands (synchronous, HTTP today; async-able tomorrow)

| Command | Entry point | Notes |
| --- | --- | --- |
| `RegisterAssignor` | POST /api/v1/catalog/assignors (WIP) | Outbox-ready |
| `CreateTransaction` | POST /api/v1/transactions | ACID, outbox |
| `UpdateExchangeRate` | POST /api/v1/exchange-rates | Outbox |
| `CancelTransaction` | POST /api/v1/transactions/{id}/cancel (planned) | Idempotency key = transaction_id |

### Policies (reactive — what listens to events)

| On event | Policy | Result |
| --- | --- | --- |
| `TransactionLiquidated` | Materialize settlement statement row | Faster reporting |
| `TransactionLiquidated` | Publish to partner webhooks (CRM/ERP) | Integration |
| `TransactionCreated` | Compute risk embeddings via LLM sidecar | Feature store row |
| `ExchangeRateQuoted` | Refresh pricing cache | Reduced DB reads |
| `TransactionCancelled` | Reverse ledger entries | Accounting |

---

## 3. Target topology

```
                      ┌─────────────────────────────────────┐
                      │             Kafka cluster           │
                      │                                     │
 ┌──────────┐  write  │  transactions.events  (compacted?   │
 │  Credit  │────────▶│                        no — log)    │
 │  Engine  │         │                                     │   ┌────────────────────┐
 │  (FastAPI│         │  fx.quotes            (compacted)   │──▶│  Reporting (Click- │
 │   + outbox│◀─CDC──│  assignors.events     (compacted)   │   │  House / Pinot)    │
 └──────────┘         │  risk.features       (log, TTL 7d)  │   └────────────────────┘
      ▲              │  dlq.<topic>          (per producer) │
      │              └─────────────────────────────────────┘
  POST /v1/                   │            │            │
  transactions         ┌──────┘            │            └──────┐
                       ▼                   ▼                   ▼
               ┌──────────────┐   ┌─────────────────┐   ┌──────────────┐
               │  Webhook     │   │  LLM Feature    │   │  Partner     │
               │  dispatcher  │   │  extractor      │   │  connectors  │
               │  (sagas)     │   │  (enrichment)   │   │  (idempotent │
               │              │   │                 │   │   HTTP push) │
               └──────────────┘   └─────────────────┘   └──────────────┘
```

### Topic catalog

| Topic | Key | Retention | Partitions (v1) | Compaction |
| --- | --- | --- | --- | --- |
| `transactions.events` | `transaction_id` | 90 d | 32 | no (log-style) |
| `fx.quotes` | `base-quote` pair | ∞ | 8 | yes (latest wins) |
| `assignors.events` | `assignor_id` | ∞ | 8 | yes |
| `risk.features` | `transaction_id` | 7 d | 16 | no |
| `dlq.*` | original key | 30 d | same as source | no |

**Key choice** is deliberate: partitioning by `transaction_id` gives us
per-transaction ordering (good for the liquidate/cancel sequence) and
natural scale by transaction id hash. `fx.quotes` uses the currency pair
so consumers can `seek` to the latest rate cheaply.

---

## 4. Reliable publish: transactional outbox

We cannot `db.commit()` *and* `kafka.produce()` atomically — that is the
classic dual-write problem. The Credit Engine already owns the DB
transaction (see `CreateTransactionUseCase.execute`), so we reuse it.

### Schema

```sql
CREATE TABLE event_outbox (
    id             UUID PRIMARY KEY,
    aggregate_id   UUID NOT NULL,
    aggregate_type TEXT NOT NULL,           -- 'Transaction' | 'ExchangeRate' | ...
    event_type     TEXT NOT NULL,           -- 'TransactionLiquidated' | ...
    payload        JSONB NOT NULL,
    headers        JSONB NOT NULL DEFAULT '{}',
    occurred_at    TIMESTAMPTZ NOT NULL,
    published_at   TIMESTAMPTZ           -- NULL until relayed
);
CREATE INDEX ix_event_outbox_unpublished
    ON event_outbox (occurred_at)
    WHERE published_at IS NULL;
```

### Producer integration

```python
# inside UnitOfWork.commit(), after SQLAlchemy flush:
for event in aggregate.pull_events():
    session.add(EventOutboxRow(
        id=event.event_id,
        aggregate_id=event.transaction_id,
        aggregate_type="Transaction",
        event_type=type(event).__name__,
        payload=event_to_jsonable(event),
        occurred_at=event.occurred_at,
    ))
session.commit()  # rows + outbox in the same DB tx
```

### Relayer

Two acceptable designs:

1. **Polling relayer** (simpler, fine until ~5 k events/s):
   - a worker queries `WHERE published_at IS NULL ORDER BY occurred_at LIMIT 500`;
   - produces each record with `enable.idempotence=true`, `acks=all`;
   - UPDATE outbox SET published_at=now() WHERE id=ANY(...).

2. **CDC relayer with Debezium** (preferred at target scale):
   - Debezium Postgres connector streams the WAL;
   - `ExtractNewRecordState` SMT flattens the outbox row;
   - `RegexRouter` SMT maps `event_outbox` → `transactions.events`;
   - no relayer code to own; backpressure handled by Kafka Connect.

Either way, consumers must be **idempotent** — same event may arrive
twice after crash (at-least-once). Idempotency key = `event_id`.

---

## 5. Schema evolution

### Format: Avro on a Schema Registry

- Strong, machine-readable contracts shared with external teams.
- Compatibility checks (`BACKWARD_TRANSITIVE` default) prevent breaking consumers.
- Compact binary; faster than JSON for high-throughput topics.

### Example — `TransactionLiquidated` v1

```json
{
  "type": "record",
  "name": "TransactionLiquidated",
  "namespace": "com.srm.credit.transactions.v1",
  "fields": [
    {"name": "event_id", "type": {"type": "string", "logicalType": "uuid"}},
    {"name": "occurred_at", "type": {"type": "long", "logicalType": "timestamp-micros"}},
    {"name": "transaction_id", "type": {"type": "string", "logicalType": "uuid"}},
    {"name": "settled_at", "type": {"type": "long", "logicalType": "timestamp-micros"}},
    {"name": "total_present_value", "type": {
        "type": "record", "name": "Money", "fields": [
          {"name": "amount", "type": {"type": "bytes", "logicalType": "decimal", "precision": 20, "scale": 4}},
          {"name": "currency_code", "type": "string"}
        ]
    }}
  ]
}
```

### Evolution rules

- **Additive-only** fields (must have defaults) to preserve backward compatibility.
- Breaking changes ship a new namespace version (`.v2`) and run side-by-side
  until consumers drain the old topic.
- Deprecation window: **≥ 90 days** communicated in CHANGELOG + `#srm-platform`.

---

## 6. Consumers

### 6.1 Reporting projections (ClickHouse)

```
transactions.events  ─▶  flink-job  ─▶  settlement_rows (ClickHouse)
fx.quotes            ─▶             ─▶  fx_daily         (ClickHouse)
```

- Reporting read path today hits Postgres raw SQL (ADR-004).
  Phase 2: the same statement is served off ClickHouse projections,
  freeing the OLTP for writes.
- Flink (or ksqlDB) owns JOINs — pure streaming, no OLTP contention.

### 6.2 Risk / LLM enrichment

- `TransactionCreated` → feature extractor consumer:
  - computes `effective_monthly_rate`, `cross_currency_flag`, `tier`;
  - emits `risk.features` (same key, TTL 7 d);
  - an async LLM worker tails `risk.features` and stores narrative in a
    document store for the explanation endpoint (today it's synchronous).

### 6.3 Partner integrations (sagas)

- Webhook dispatcher consumes `transactions.events`, fans out to partners
  with per-subscriber offsets;
- On 4xx → drop (log), on 5xx → retry with exponential backoff up to N,
  then move the record to `dlq.webhooks` for manual review.

---

## 7. Migration plan (quarterly)

| Quarter | Work | Shipping order | Risk gate |
| --- | --- | --- | --- |
| **Q1** | Introduce outbox table & polling relayer; publish `TransactionLiquidated` only; dual-read: reporting still on Postgres. | Flag-gated topic producer; feature flag `OUTBOX_ENABLED`. | Event replay parity vs. Postgres rows — automated test. |
| **Q2** | Debezium replaces polling relayer; add `TransactionCreated`, `TransactionCancelled`; consumer: webhook dispatcher for internal teams. | Kafka Connect deployment; first internal consumer onboarded. | Mean delivery lag p99 < 2 s. |
| **Q3** | ClickHouse projection; switch `/reports/settlement-statement` to read from projection behind flag. | Dual-write → dual-read → read-only ClickHouse. | Report row-parity job runs nightly. |
| **Q4** | External partner topic (`transactions.public.v1`) with masked PII; schema registry promoted to `FULL` compatibility. | Public contract freeze. | Partner integration SLO: 99.95 % delivery. |

Each step is **reversible**: kill the consumer, drain the topic, retention
keeps events for replay. The monolith is never the weak link because the
outbox guarantees producer correctness even if Kafka is down.

---

## 8. Operational concerns

### 8.1 Observability

- Each event carries `request_id` in headers (already propagated by
  `RequestContextMiddleware`) → end-to-end trace across async consumers.
- Golden-signal dashboards per topic: p99 delivery lag, consumer lag,
  DLQ volume, producer error rate.
- Alert thresholds: consumer lag > 30 s for 5 min = page.

### 8.2 Security

- TLS + SASL/OAUTHBEARER between producers/consumers and Kafka.
- PII-bearing topics (`assignors.events`) encrypted at application layer
  (AES-GCM with keys from KMS); public topic variants carry *masked* payloads.

### 8.3 Testing

- **Contract tests**: producer builds Avro payload → registry validates → published to an ephemeral topic → consumer deserializes. Runs in CI.
- **Replayability tests**: given a seeded log of 10 k events, the projection job must produce the same read model every time — deterministic.
- **Chaos drills**: kill Kafka broker; outbox keeps accumulating, relayer resumes without data loss.

---

## 9. Open decisions (for reviewers)

1. **Kafka vs. Redpanda** — same protocol; Redpanda simpler ops but newer.
   Recommending managed Kafka (MSK) for v1, revisit after 12 months.
2. **Flink vs. ksqlDB** — Flink wins on expressiveness and state size.
   ksqlDB wins on ops simplicity. Start with ksqlDB, escalate if needed.
3. **Schema registry** — Confluent's vs. Apicurio. We lean Apicurio
   (Apache 2.0, no vendor lock-in) unless we adopt Confluent Cloud.

---

## 10. TL;DR for the exec review

> Keep the monolith, add an **outbox** inside the same DB transaction, bolt
> **Debezium** onto the WAL, publish to **Kafka** with strict Avro
> contracts, and build every future downstream (reporting, risk, partners)
> as a consumer — never a direct DB client. The transition is **reversible
> at each step**, the cost is **one extra table + one connector**, and the
> payoff is horizontal scale, real-time analytics, and zero-downtime
> partner integrations.
