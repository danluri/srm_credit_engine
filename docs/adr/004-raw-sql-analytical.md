# ADR-004 — Raw SQL for the analytical settlement-statement read path

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

The operator console needs a **paginated, filterable, date-ranged**
settlement statement that joins:

- `transactions` (settled state, fx_rate applied, totals)
- `receivables` (line items, type, currency, face value)
- `assignors` (display name, document)
- `exchange_rates` (effective rate used on the day)

The write path already uses SQLAlchemy with a rich aggregate mapping
for correctness under concurrency (optimistic locking, UoW). Running
the *analytical* read through the same mapping is wrong:

1. SQLAlchemy's ORM loads *objects* — we pay the cost of hydrating
   relationships, building Python instances and managing identity
   per row, multiplied by page size. Dashboards return 100–1000 rows
   where only 6 columns matter.
2. The aggregate is shaped for writes (invariants, methods,
   relationships), which is the opposite of what a reporting query
   wants.
3. Ad-hoc filters (date ranges, currency, assignor, free-text search)
   push you toward dynamic query building that's simpler expressed
   in SQL than in SQLAlchemy filter chains.

## Decision

We introduce a dedicated read adapter — `RawSqlSettlementReader` —
that:

- Lives in `infrastructure/repositories/settlement_reader.py`.
- Uses `sqlalchemy.text(...)` **parameterised** queries against the
  same Engine the write side uses.
- Returns **plain dataclasses / DTOs**, never ORM entities.
- Applies `LIMIT`/`OFFSET` for server-side pagination and dynamically
  composes a safe `WHERE` fragment based on which filters are set
  (no string concatenation on user input — always bound parameters).
- Runs against a read-only connection in production; locally it
  shares the same pool.

This is the CQRS idea at the read-model level, scoped pragmatically:
we don't introduce a separate datastore yet, we just split the
**query shape** from the aggregate shape.

## Why not…

- **SQLAlchemy ORM with `.query(Transaction).options(joinedload(...))`.**
  Works, but the SQL generated is optimised for object loading, not
  for dashboard aggregates. And every new filter is another Python
  chain step, harder to read than the equivalent `AND column = :val`.

- **A prebuilt materialised view.** Reasonable on Postgres but adds
  operational burden (refresh cadence, lag) for a dataset that today
  fits comfortably in a live query. Plus the case-level target is
  hundreds of thousands of rows — not tens of millions.

- **Going straight to ClickHouse / column store.** That's the
  **future** design described in `docs/high-scale-design.md` (1M tx/min).
  At current scale, a well-indexed Postgres outperforms the added
  complexity. The reader interface (`SettlementReader` port) is
  already a swap point — we change the adapter when the numbers
  demand it.

## Consequences

- **Two mental models for data access:** ORM for writes, SQL for
  reads. We think the tradeoff is worth it; the boundary is clear
  and tested.
- **Cross-dialect care.** The SQL avoids Postgres-specific idioms
  so the integration test suite can run the same query against
  SQLite. That's enforced by the test suite itself — if you add a
  `::date` cast or a CTE that SQLite doesn't grok, CI fails.
- **Injection safety** is handled by always binding parameters via
  SQLAlchemy's `text(":param")` mechanism. Review rule: no `.format()`
  or f-string interpolation of user input into SQL, ever.
- When we *do* move analytics off Postgres, the migration is:
  1. Write a projector that fills the new store.
  2. Swap the adapter behind `SettlementReader`.
  3. Delete the raw-SQL implementation.
  Use-case code doesn't change.

## References

- Fowler, *CQRS* (https://martinfowler.com/bliki/CQRS.html)
- Young & Nijof, *Patterns, Principles, and Practices of DDD*, ch. on CQRS
