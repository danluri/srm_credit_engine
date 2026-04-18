# ADR-005 — Optimistic locking via a `version` column on `transactions`

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

A `Transaction` in the SRM Credit Engine aggregates receivables and
has a state machine:

```
DRAFT ──price/build──▶ PENDING ──liquidate──▶ SETTLED
```

The **liquidation** step is the business-critical moment: we flip the
aggregate to `SETTLED`, compute `settled_at`, capture the FX rate used,
and write final totals. The case explicitly calls out ACID semantics
and race-condition protection.

Two concurrent agents can in principle hit `POST /transactions/{id}/settle`
for the same transaction — retries after a network blip, duplicated
UI clicks, split-brain in a deploy. We need the first to win and the
second to be told clearly.

## Decision

We use **optimistic locking** with a monotonically increasing `version`
column on `transactions`:

```sql
CREATE TABLE transactions (
    id UUID PRIMARY KEY,
    ...
    status VARCHAR NOT NULL,
    version INTEGER NOT NULL DEFAULT 0
);
```

On every write, the repository issues:

```sql
UPDATE transactions
   SET status = :new_status,
       settled_at = :settled_at,
       version = version + 1
 WHERE id = :id
   AND version = :expected_version;
```

- If `rowcount == 0`, the expected version didn't match → a **stale
  write**. The application raises `StaleAggregateError`, which the
  HTTP layer maps to **`409 Conflict`**.
- If `rowcount == 1`, we update the in-memory aggregate's version too
  so a retry from the same caller is consistent.

The `Transaction` aggregate itself enforces the state transitions in
memory (`liquidate()` refuses to run on a non-PENDING state), so we
have both **in-memory invariants** (clean code) and **persistence-level
concurrency control** (ACID).

## Why not…

- **Pessimistic locking (`SELECT … FOR UPDATE`).** Works, but:
  - Holds row-level locks across the HTTP request lifetime, which is
    bad for tail latency under load.
  - Under Postgres + pgBouncer transaction pooling, `FOR UPDATE` is
    fragile.
  - Doesn't compose well with the Unit-of-Work boundary we already
    have — we'd need to hold the DB transaction open across business
    logic that includes FX calls.

- **Advisory locks** (`pg_advisory_xact_lock`). Clever, Postgres-only,
  and hides concurrency intent from a future reader. Breaks if we
  ever ship a second backing store for tests (SQLite).

- **Serialisable isolation.** Solves the race but retry-on-abort is
  harder to reason about, and the serialisation failure code surfaces
  as a generic error that's painful to map to a meaningful 409.

- **Event sourcing with append-only log.** Great for the *future*
  high-scale design, overkill today. Optimistic locking gives us the
  correctness story *now* and doesn't block us from event-sourcing
  the write path later.

## Consequences

- **409 is a first-class response.** The API contract tells clients
  to refresh and retry. The React operator console already does so.
- **Testable without a real DB.** We run this against SQLite in the
  integration suite and it behaves identically because
  `UPDATE WHERE version = ?` is standard SQL.
- **Observability.** Each stale write logs a structured event with
  `aggregate_id` and `expected_version`. Too many = sign of a UI bug
  (double-click) or a retry storm — actionable by operations.
- **Boundary is clear.** Optimistic locking only protects the
  `Transaction` aggregate's settle step. Other mutations (e.g. writing
  a new exchange rate) rely on natural primary keys and don't need it.

## References

- Fowler, *PoEAA*, §"Optimistic Offline Lock"
- Kleppmann, *Designing Data-Intensive Applications*, ch. 7
