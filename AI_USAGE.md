# AI Usage Disclosure — SRM Credit Engine

This document fulfils the mandatory **AI Usage** deliverable requested in
the case brief. It describes, honestly and in detail, how AI tools
were used while designing and building this repository.

## Tools used

- **Claude Code** (Anthropic, Opus-class model) — the primary AI coding
  assistant. Used via the official Claude Code CLI.
- **LangChain** — present *inside the product itself* (`ai_service/`),
  not used to generate code.

No other code-generation AI tools (Copilot, Cursor, Codeium, Cody,
etc.) were used in the authoring of this repository.

## Where AI helped

### 1. Architecture exploration
- Early conversations pressure-tested the decision to split
  FastAPI + Flask (ADR-001) versus a single-framework monolith. The
  model surfaced the "blast-radius / scaling profile" argument that
  ultimately tipped the decision.
- The Strategy Pattern registry (ADR-003) was human-authored but the
  model suggested the OCP-aligned protocol-plus-registry shape over
  an inheritance tree.

### 2. Scaffolding and boilerplate
- Initial scaffolding of repetitive layers (SQLAlchemy ORM model
  definitions, Pydantic schema mirrors, React page skeletons) was
  AI-drafted then hand-revised.
- Test doubles — fake repositories, in-memory fixtures — were partly
  AI-drafted from the production interfaces.

### 3. Code review & review-at-keystroke
- Every non-trivial change was read back against the layer boundaries
  in ADR-002 before committing.
- Error handling, naming, comment hygiene, and Clean-Architecture
  layer leaks were flagged by the assistant during review passes.

### 4. Documentation
- ADR-001 … ADR-006, the C4 diagrams, the ER model, this file, the
  high-scale design memo, and the acceptance-criteria matrix were
  co-authored with the assistant. Structure, arguments and trade-off
  framing are AI-assisted but each document was reviewed by a human
  before commit.

## Where AI did **not** help

- **No untested code was shipped.** The assistant never wrote a
  production module that didn't have a matching test file written in
  the same session.
- **No financial formula was accepted without manual verification.**
  The Decimal math (`PV = FV / (1+r)^t`), the FX conversion direction,
  the rounding policy and the Decimal-safe JSON path were
  human-checked against worked examples on paper.
- **No secrets or credentials were ever shared with the model.** The
  repo contains only placeholder values. The operator-level API key
  (`dev-local-key`) is a development default that must be rotated in
  any deployed environment.
- **No license-incompatible code was pasted.** All external snippets
  (if any) were stdlib-equivalent or self-written adaptations.

## Prompting style

- "Plan, then implement." Most non-trivial features started with a
  short planning exchange that listed the contracts, the test
  strategy, and the edge cases before any code.
- "Test-first." Unit tests for domain and application code were
  typically drafted before the matching implementation, and failing
  tests drove the shape of the code.
- "One layer at a time." We worked bottom-up — domain first, then
  application, then infrastructure, then interfaces — which matches
  Clean Architecture's dependency arrow and kept the model on task.

## Impact summary

| Dimension            | AI role                                              |
| -------------------- | ---------------------------------------------------- |
| Architecture choices | Pressure-tested. Final decisions: human.             |
| Code authored        | Draft assistant. Review & integration: human.        |
| Tests authored       | Draft assistant. Assertions tuned by human.          |
| Documentation        | Co-authored. Structure from human outline.           |
| Reviews              | Continuous (layer boundaries, naming, hygiene).      |

## Reproducibility note

The assistant's drafts are not deterministic — rerunning the same
session would produce variations. The *repository* is deterministic:
`docker compose up --build` yields the same runtime every time, and
`pytest` yields the same green suite on any machine with a supported
Python.

## Closing note

We consider AI-assisted development part of modern software practice,
and we treat AI output the way we treat the output of a strong but
junior engineer: valuable, fast, needs review. Every merge in this
repository was a *human* decision.
