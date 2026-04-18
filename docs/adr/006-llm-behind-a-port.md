# ADR-006 — LangChain behind a port, with a deterministic fallback

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

The case asks for an **AI layer** — ideally via LangChain — that can
generate a plain-language risk narrative for a receivable operation
("this portfolio skews toward CHEQUE_PRE_DATADO with a 12% gross
spread; recommend reducing exposure above the 180-day tenor"). The
rest of the product is rigorously deterministic: Decimal math,
idempotent HTTP, ACID writes.

Plugging a stochastic third-party LLM dependency directly into that
product creates three risks:

1. **Correctness risk.** Tests become flaky if they call the real LLM
   and non-trivial to write if they can't.
2. **Operational risk.** The LLM provider is an external dependency
   with its own outages, cost dynamics and API churn.
3. **Lock-in risk.** Today we might use OpenAI, tomorrow Anthropic,
   next quarter a local model for regulatory reasons.

## Decision

We define a Python `Protocol` at the application boundary:

```python
class RiskExplainer(Protocol):
    def explain(self, payload: RiskInput) -> RiskExplanation: ...
```

Three concrete implementations live behind that port:

1. **`HeuristicRiskExplainer`** — deterministic, rule-based. Uses the
   same strategy-type metadata the pricing engine has (tiered risk
   per receivable type, spread threshold heuristics) to produce a
   readable narrative. **No network, no randomness, no dependencies
   beyond the stdlib.** This is what runs in tests and what the
   sidecar falls back to when LLM keys aren't configured.
2. **`LangChainRiskExplainer`** — real adapter. Lazy-imports
   `langchain_core`, `langchain_openai`, `langchain_anthropic`. The
   prompt is versioned in-code; the response is parsed back into a
   `RiskExplanation` DTO.
3. **Composition root** (`build_explainer()`) reads `SRM_AI_MODE`
   (`mock` | `openai` | `anthropic`) and picks. When the requested
   mode lacks credentials, we **gracefully degrade** to the heuristic
   and log a warning rather than raising.

The adapter lives in the `ai_service` Flask sidecar so a transient
LangChain import failure or LLM timeout can't bring down the FastAPI
transactional core (see ADR-001).

## Why not…

- **Mock the LLM in tests only, call it live in prod.** The AI layer
  becomes untestable in CI and the failure mode is silent: the prod
  endpoint just starts throwing 500s when OpenAI has a bad hour.
- **Hardcode OpenAI via the SDK directly.** We'd burn the
  swap-provider path. LangChain's chain/prompt abstractions pay for
  themselves when the provider changes.
- **Background job + cached narrative per transaction.** Fine for
  heavy workloads but overkill at current scale, and explainer output
  needs to feel "live" in the operator console.

## Consequences

- **Tests run fully offline.** `HeuristicRiskExplainer` covers the
  contract surface; the Flask endpoint test injects a fake through
  the `create_app(explainer=...)` factory.
- **Multi-provider out of the box.** Flip `SRM_AI_MODE`, set the
  right key, redeploy the sidecar. No code change.
- **Degradation is a feature.** If the LLM is down or unreachable,
  customers still see a narrative — it's just less fluent. A
  structured-log `ai.fallback_used` event is the trigger for ops to
  investigate.
- **Observability.** Latency, token usage, and fallback counts live
  in the sidecar's logs and are scraped by Prometheus via
  `/metrics`.

## References

- [LangChain docs](https://python.langchain.com/)
- [Anthropic's responsible-AI guidelines](https://www.anthropic.com/responsible-scaling-policy)
- Parnas, *On the Criteria to be Used in Decomposing Systems into Modules* (1972)
