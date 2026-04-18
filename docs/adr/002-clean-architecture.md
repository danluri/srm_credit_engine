# ADR-002 — Clean Architecture + Ports & Adapters for the backend

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

The case asks for SOLID, dependency inversion, explicit domain rules
and a code shape that lets us evolve (new pricing strategies, new
persistence, new channels) without rewriting the core. The pricing
engine has genuinely non-trivial domain logic (Decimal math, FX,
optimistic locking, multi-line invariants), so an "anemic domain
model" where logic leaks into services would be a long-term liability.

## Decision

We use **Clean Architecture** (aka **Hexagonal** / **Onion**) with four
concentric layers. All compile-time dependencies point **inward**:

```
 interfaces  (FastAPI routers, middlewares, DI wiring)
   ├───▶ application (use cases, ports, DTOs)
   │       ├───▶ domain (entities, value objects, events, pure rules)
   └───▶ infrastructure (SQLAlchemy repos, raw-SQL reader, HTTP clients)
            └───▶ domain
```

Key conventions enforced by folder layout and code review:

| Layer           | May import                         | Never imports              |
| --------------- | ---------------------------------- | -------------------------- |
| `domain`        | stdlib only                        | anything under `app.*`     |
| `application`   | `domain`, own `ports`              | `infrastructure`, `interfaces` |
| `infrastructure`| `domain`, `application.ports`, drivers | `interfaces`            |
| `interfaces`    | `application`, `domain`, `infrastructure` *(composition root only)* | — |

- **Ports** are `Protocol` classes in `application/ports/`. They
  describe *what* the use case needs ("I need a way to load an
  Assignor by id, and a way to write a Transaction atomically"), not
  *how*.
- **Adapters** in `infrastructure/` implement the ports:
  `SqlAlchemyAssignorRepository`, `SqlAlchemyTransactionRepository`,
  `RawSqlSettlementReader`, `FxRateExternalClient`, etc.
- **Composition root** is `interfaces/api/container.py`. It's the *only*
  place where concrete adapters are wired to ports. Use cases receive
  their dependencies via constructor injection.

## Why not…

- **Layered MVC (controller → service → model).** Easy to start, hard
  to evolve — ends up with a thicket of services calling services.
  The dependency graph becomes impossible to reason about.
- **Domain-driven everything with events for CRUD.** Over-engineering
  for a monolith. We use DDD building blocks (value objects, aggregates,
  domain events) where they pay for themselves and ORM-mapped entities
  where they don't.
- **Framework coupling (Django-style).** Would bind our domain to
  Django's ORM semantics and make the FastAPI/Flask split painful.

## Consequences

- **Testability is excellent.** Domain and application tests run in
  <1s with zero infra. Integration tests hit an in-memory SQLite via
  the same SQLAlchemy port.
- **Swappability.** Changing the database, the AI provider or the HTTP
  framework is an adapter swap, not a rewrite.
- **Cost.** Engineers need to know where each kind of code lives. We
  mitigate this with folder READMEs and consistent naming. Brand-new
  contributors lose maybe half a day; the benefit compounds over years.
- **Enforcement.** We rely on code review and folder boundaries today.
  A future fitness function (`import-linter` config, enforced in CI)
  will make violations impossible to merge.

## References

- Robert C. Martin, *Clean Architecture* (2017)
- Alistair Cockburn, *Hexagonal Architecture* (2005)
- Vaughn Vernon, *Implementing Domain-Driven Design* (2013)
