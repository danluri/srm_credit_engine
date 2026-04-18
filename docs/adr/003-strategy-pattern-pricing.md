# ADR-003 — Strategy Pattern for pricing across receivable types

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

The product prices three receivable types today:

- `DUPLICATA_MERCANTIL`
- `CHEQUE_PRE_DATADO`
- `CONTRATO_MUTUO`

Each type has a **different risk profile**, which in the formula
`PV = FV / (1 + base_rate + spread)^t` manifests as a **different
`spread`**. Business expects new types to appear (e.g. `FIANCA_LOCATICIA`,
`NOTA_PROMISSORIA`) over the product's lifetime.

A naïve implementation would `if/elif` on the type code inside the use
case. That's a textbook Open/Closed violation: the use case would have
to be re-opened for every new product. It also scatters the
"this is how we price X" knowledge across a growing list of call sites.

## Decision

We implement the **Strategy Pattern** with a runtime registry:

```python
class PricingStrategy(Protocol):
    code: str
    def spread_for(self, product: ReceivableType) -> Decimal: ...

class PricingStrategyRegistry:
    def register(self, strategy: PricingStrategy) -> None: ...
    def resolve(self, type_code: str) -> PricingStrategy: ...
```

- Each strategy lives in its own module under
  `domain/services/pricing_strategies/`.
- Strategies are pure (no I/O) — they take a `ReceivableType` and return
  a `Decimal` spread. Pricing math (`PV = FV / (1+r)^t`) stays in a
  single method on the `Transaction` aggregate so strategies only decide
  the rate component.
- The registry is populated **once** at startup from the composition
  root. Adding a new type is a one-file change plus a one-line
  registration — zero branches in existing code.
- `resolve(code)` raises `UnknownReceivableTypeError` for unknown codes
  so we fail fast instead of returning a default spread that could
  mask a misconfiguration.

## Why not…

- **`if/elif` in the use case.** Violates OCP, scatters knowledge,
  and makes unit tests for each type awkward (you have to build the
  entire use case to test a formula).
- **Inheritance of a base `PricingStrategy` class.** Protocols are
  lighter — they don't force an inheritance tree and play better with
  mypy's structural typing.
- **Table-driven spreads in Postgres only.** The spread is a
  *business rule* that can be non-linear (e.g. "for CHEQUE, spread
  depends on days-to-maturity"). Data in a row can't express that.
  The strategy object can.
- **A rules engine (Drools/ODM-style).** Massive dependency for a
  three-strategy problem. We'd bring in a runtime, a DSL and a whole
  new observability story to save ten lines of Python.

## Consequences

- **Adding a product type is trivial.** `class NotaPromissoriaPricing:
  code = "NOTA_PROMISSORIA"; def spread_for(...)` + register.
- **Unit tests are tiny and fast** — one class, one file.
- **Discoverability** costs a tiny tax: you can't grep for
  `type_code == "DUP_MERC"`. We mitigate with a `registry.list()`
  helper and the registry populating from a central factory.
- The pricing *math* stays in the aggregate, so strategies can't
  accidentally cause inconsistent formulae across types.

## References

- Gamma, Helm, Johnson, Vlissides — *Design Patterns* (1994), p.315
- Fowler, *Patterns of Enterprise Application Architecture*, §"Strategy"
