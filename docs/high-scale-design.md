# High-Scale Design — 1,000,000 transactions / minute

> *"If the SRM Asset fund had to process one million transactions per
> minute, what would change?"* — the case's Staff/Principal-level
> question.

This document describes how the current monolith evolves to handle
~16k tx/sec sustained, with headroom for bursts, without losing the
ACID correctness properties the product is built on today.

## 1. Target & assumptions

- **Throughput**: 1e6 tx/min = ~16.7k tx/sec sustained, 3–5× peak.
- **Transaction size**: 1 to ~50 receivable lines; mean ~5.
- **Latency SLO**: p95 < 200 ms end-to-end for acknowledgement.
  Full settlement visible in read models within 2 s p95.
- **Durability**: zero lost transactions. At-least-once propagation
  between layers; dedup via idempotency keys.
- **Reporting**: analytical queries (statement / AI risk) serve from
  fresh data with acceptable sub-minute staleness.

The monolith today can comfortably do **low thousands of tx/sec** on
a single Postgres primary with optimistic locking (ADR-005). To hit
the target, we shift from *one DB, one API* to *partitioned write,
CQRS read, event backbone*.

## 2. Target topology

```
                    ┌──────────────────────────────────┐
         HTTP ─▶    │  Ingress / API Gateway           │
                    │  (rate limit, auth, idempotency) │
                    └──────────────────────────────────┘
                                │
                                ▼
                    ┌──────────────────────────┐
                    │ Stateless Write API      │  (FastAPI pods, HPA)
                    │  validates + enqueues    │
                    └──────────────────────────┘
                                │
                                ▼
                    ┌──────────────────────────┐
                    │ Kafka: liquidations.v1   │   partitions = 256
                    │    key = assignor_id     │   RF = 3
                    └──────────────────────────┘
                                │
              ┌─────────────────┼──────────────────┐
              ▼                 ▼                  ▼
       ┌───────────┐      ┌───────────┐      ┌───────────┐
       │ Consumer  │ …    │ Consumer  │      │ Consumer  │   (N stateless)
       │ pricer    │      │ pricer    │      │ pricer    │
       └───────────┘      └───────────┘      └───────────┘
              │                 │                  │
              ▼                 ▼                  ▼
       ┌──────────────────────────────────────────────┐
       │  Postgres shards (assignor_id % N)           │   N = 8–16
       │  each shard: primary + 2 standbys            │
       │  outbox table for CDC                        │
       └──────────────────────────────────────────────┘
                                │
                                ▼
                    ┌──────────────────────────┐
                    │ Debezium / CDC           │
                    └──────────────────────────┘
                                │
                                ▼
                    ┌──────────────────────────┐
                    │ Kafka: settlements.cdc   │
                    └──────────────────────────┘
                                │
            ┌───────────────────┼──────────────────┐
            ▼                   ▼                  ▼
      ┌───────────┐       ┌───────────┐      ┌───────────┐
      │ClickHouse │       │ Redis     │      │ Search    │
      │  OLAP     │       │ hot FX +  │      │ OpenSearch│
      │  rollups  │       │ idem keys │      │  (filters)│
      └───────────┘       └───────────┘      └───────────┘
```

## 3. Key design moves

### 3.1 Async write path with event sourcing
- `POST /transactions` becomes **202 Accepted** after the write API
  validates the payload, writes a `LiquidationRequested` event to
  Kafka, and returns a deterministic `transaction_id` + an estimated
  settlement ETA.
- A pool of **stateless consumers** (same pricing code as today, no
  branching) pulls from the topic, runs the Strategy Pattern, and
  commits to the sharded Postgres.
- The **outbox pattern** inside each shard converts domain events
  (`TransactionSettled`, `TransactionFailed`) into an append-only
  table that CDC (Debezium) reads — no 2-phase commit needed.

### 3.2 Partitioning strategy
- **Kafka key = `assignor_id`** so all events for one assignor land
  in the same partition → a single consumer processes them in order.
  This preserves per-assignor invariants (e.g. duplicate detection).
- **Postgres shard = `assignor_id % N`**. Cross-shard transactions
  are not possible by construction — each liquidation is scoped to
  one assignor.

### 3.3 CQRS for reads
- The analytical read path (today `RawSqlSettlementReader`) shifts
  from per-shard Postgres to **ClickHouse**, fed by a projector
  consuming the CDC topic. The reader *port* stays the same; only
  the adapter swaps (see ADR-004).
- Latency for statement queries drops from "scan-and-join across
  shards" to "aggregated columnar read", and we pay it with sub-minute
  staleness.
- The operator console only needs to know which engine to point its
  paginated report at — no UI change.

### 3.4 Idempotency & dedup
- `POST /transactions` requires an `Idempotency-Key` header for at
  this scale. Keys live in **Redis** with a 24h TTL; the key →
  `transaction_id` mapping guarantees retries of the same logical
  operation return the same aggregate.
- Consumer side uses **Kafka's `enable.idempotence=true`** + a
  consumer-side dedup table on `(idempotency_key)` to be safe against
  at-least-once delivery reprocessing.

### 3.5 FX and rate caching
- Redis fronts `exchange_rates:{BASE}/{QUOTE}:latest` with a 30s TTL
  (shorter than the domain's staleness gate). Consumers read from
  Redis first; Postgres is the source of truth for cold reads.
- A dedicated **FX ingestor** service (stateless) subscribes to the
  market feed and writes both to Postgres and Redis with write-behind
  eventual consistency.

### 3.6 Optimistic locking stays — but scope changes
- The optimistic-lock row dance (ADR-005) is still there inside each
  shard. At this scale, we add an **aggregate router** in front of
  the consumer so same-aggregate events serialise through a single
  worker → contention collapses to zero.
- Stale-write events still produce structured-log records for ops.

### 3.7 AI sidecar autoscaling
- The Flask/LangChain sidecar moves to its own horizontal pool. Since
  it's pure-request/response, HPA on CPU + p99 latency is enough.
- Caching: narratives for a given `(assignor_id, date)` key can be
  cached in Redis with a 15-min TTL since the underlying data is
  batch-updated.

### 3.8 Observability must-haves
- **Distributed tracing** (OpenTelemetry) on every hop — API → Kafka
  → consumer → DB → CDC → read store. A single request has one
  trace ID from browser click to statement rollup.
- **Golden signals per service** — request rate, error rate,
  p50/p95/p99 latency, saturation (queue depth, connection pool).
- **Business metrics** — `liquidations_per_sec`,
  `stale_writes_total`, `fx_conversion_failures_total`,
  `ai_fallback_used_total`.

## 4. Failure modes and mitigations

| Failure                                   | Mitigation                                              |
| ----------------------------------------- | ------------------------------------------------------- |
| Kafka broker loss                         | RF=3 across AZs, `min.insync.replicas=2`                |
| Consumer lag / backlog                    | HPA on `consumer_lag_seconds`; priority queue for urgent |
| Shard hotspotting                         | Re-hash plan documented; online rebalance via Vitess-style proxy if we outgrow raw sharding |
| ClickHouse projector lag                  | Alert at 60s; degrade UI to "as of T" banner            |
| LLM provider outage                       | `HeuristicRiskExplainer` fallback, circuit breaker      |
| Postgres primary failure                  | Patroni / Crunchy: automatic failover to sync standby   |
| Duplicate submission under retry storm    | Idempotency keys; dedup table in consumer               |
| Clock skew affecting rate freshness       | All timestamps UTC from a single NTP pool; freshness check uses server time |

## 5. Operational footprint (rough sizing)

- **Write API** — ~30 FastAPI pods, 2 vCPU / 1 GiB each.
- **Kafka** — 9 brokers (3 AZ × 3), 256 partitions, 7-day retention.
- **Pricing consumers** — ~60 workers; each consumes 1–2 partitions
  at ~300 tx/sec.
- **Postgres shards** — 8 primary nodes, r6g.4xlarge each, +2 replicas.
- **ClickHouse** — 6-node cluster, ZooKeeper-less Keeper quorum.
- **Redis** — 6-shard cluster for hot FX + idempotency.
- **AI sidecar** — 5–20 pods with HPA; LLM calls rate-limited and
  cached.

## 6. What stays from the current code

- **Domain** (pure Decimal math, invariants, Strategy Pattern) —
  every pricing rule ships unchanged.
- **Application** use cases — the core orchestration is dropped
  straight into the consumer, minus the HTTP-sync return path.
- **Ports** — `TransactionRepository`, `SettlementReader`,
  `RiskExplainer` interfaces are **exactly** the same; only the
  adapters change.
- **Frontend** — the operator console's networking layer already
  retries on 409 and displays versions; it needs an `202` handler and
  a "processing…" transient state for the write path.

## 7. What changes least (surprisingly)

- **Tests.** Domain & application tests stay green — they never knew
  about HTTP or Kafka in the first place. That's the whole point of
  Clean Architecture.
- **Error catalogue.** Same domain errors, same HTTP mappings, same
  structured logs.
- **Observability baseline.** Same structured-log schema and metric
  names carry over; we just add topic- and projector-specific
  counters.

## 8. Phased rollout

1. **Phase 1 — outbox only.** Keep today's sync write path; write an
   outbox table + CDC to ClickHouse. Statement page switches read
   store. Zero functional change, risk near zero.
2. **Phase 2 — async write.** Introduce Kafka for `LiquidationRequested`.
   Run in **dual-write** mode for two weeks (sync + async) with a
   reconciler proving equivalence.
3. **Phase 3 — retire sync write.** Remove the synchronous path.
   Callers switch to `202 + polling` or webhook. Optimistic-lock
   error becomes a dead-letter event path.
4. **Phase 4 — shard.** Move from 1 Postgres to 8 shards behind a
   thin proxy. The adapter remains the only change in the codebase.

Each phase is independently shippable, independently revertable, and
each delivers measurable latency or capacity wins.
