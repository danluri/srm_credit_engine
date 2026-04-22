# AI Usage Disclosure — SRM Credit Engine

This document fulfils the mandatory **AI Usage** deliverable requested in
the case brief. It describes, honestly and in detail, how AI tools
were used while designing and building this repository.

## Tools used

- **Claude Code** (Anthropic, Opus-class model) — the primary AI coding
  assistant. Used via the official Claude Code CLI.
- **Codex / ChatGPT coding assistant** — used in a later review and
  hardening pass after the initial implementation. This pass focused on
  fixing defects, aligning docs with the actual code, improving local AI
  configuration, and adding eval coverage.
- **LangChain** — present *inside the product itself* (`ai_service/`),
  not used to generate code.

No other code-generation AI tools (Copilot, Cursor, Codeium, Cody,
etc.) were used in the original authoring of this repository.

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

### 5. Later upgrade/refactor pass
- A later AI-assisted review found that the FastAPI AI proxy fallback had
  undefined names and unreachable exception handling. The proxy was refactored
  to build a proper `RiskInput`, return a typed fallback response, and keep
  the Flask/LangChain sidecar as the primary integration point.
- API-key protection was re-enabled for financial write/report endpoints and
  the Swagger `Authorize` workflow was documented so reviewers can test with
  the local `dev-local-key` value without disabling security.
- Local Ollama support was standardized on **Mistral** as the single default
  local model. Earlier support for multiple cloud providers remains: OpenAI
  and Anthropic adapters are still present as optional LangChain providers.
- AI evals were added for narrative contract, domain terms, PII guardrails,
  fallback behavior and latency reporting. The default eval path is offline;
  the Mistral/Ollama eval is opt-in because local model performance depends on
  hardware and whether the model is downloaded.
- The real Mistral/Ollama eval was executed after the refactor. It passed 4/4
  narrative cases through `mistral:latest`, with CPU-bound latency observed at
  roughly 130-296 seconds per case. This result is documented in the README so
  reviewers can reproduce the same opt-in path without mistaking it for the
  default fast test suite.
- The AI adapter was further hardened with bounded retry/backoff around the
  LangChain invocation. A deterministic contract header is prepended to LLM
  output so mandatory business facts (instrument code, risk tier, term,
  effective monthly rate and FX exposure) are never lost to model variance.
- Documentation was realigned with the actual repository paths and routes:
  `backend/app/domain/services/pricing.py`,
  `backend/app/interfaces/di/container.py`, `/api/v1/catalog/*`, and the
  current test/eval counts.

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
- **No historical AI usage was removed during the upgrade.** The original
  Claude-assisted implementation history remains above; the Codex-assisted
  work is explicitly called out as a later hardening/refactor pass.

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
| Later hardening      | Codex-assisted review; final changes human-approved. |
| AI evals             | Codex-assisted scaffolding; criteria reviewed by human. |

## Reproducibility note

The assistant's drafts are not deterministic — rerunning the same
session would produce variations. The *repository* is deterministic:
`docker-compose --profile ollama up -d --build` yields the same local stack
shape every time, `pytest` yields the same green suite on any machine with a
supported Python, and `make eval-ai` runs deterministic offline evals. The
optional Ollama path is:

```bash
docker-compose --profile ollama up -d ollama ollama-init
docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"
```

That path depends on a local Mistral model and the machine's inference
performance; on CPU-only hardware it is expected to be slow.

## Closing note

We consider AI-assisted development part of modern software practice,
and we treat AI output the way we treat the output of a strong but
junior engineer: valuable, fast, needs review. Every merge in this
repository was a *human* decision.
