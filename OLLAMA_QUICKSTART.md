# Ollama / Mistral Quickstart

This project standardizes local LLM inference on **Mistral via Ollama**. OpenAI
and Anthropic remain available as optional LangChain providers, but the local
Docker profile downloads and exercises only `mistral`.

## Prerequisites

- Docker Desktop running.
- Docker Compose available as `docker-compose` or as the newer
  `docker compose` plugin.
- About 5 GB of free disk for `mistral:latest`.
- Patience on CPU-only hardware: the real eval is intentionally faithful to
  local inference and can take several minutes.

## Start Ollama And Download Mistral

From the repository root:

```bash
docker-compose --profile ollama up -d ollama ollama-init
```

If your Docker installation uses the plugin form, this equivalent command also
works:

```bash
docker compose --profile ollama up -d ollama ollama-init
```

Verify the model is available:

```bash
docker-compose --profile ollama exec -T ollama ollama list
```

Expected model:

```text
mistral:latest
```

If `llama2:latest` appears, it is a stale local cache from an earlier volume,
not a model configured by the current compose file. Remove it with:

```bash
docker-compose --profile ollama exec -T ollama ollama rm llama2
```

## Run The Real Mistral Eval

The most reproducible path is to execute the eval inside the backend container,
which is already connected to the Docker network where `ollama` is reachable:

```bash
docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"
```

Recent local result:

```text
AI Eval Report: mistral via Ollama
cases=4 passed=4 p50_ms=143359.11 p95_ms=296232.85
- duplicata_brl_short_term: confidence=high lines=6 latency_ms=296232.85
- cheque_brl_medium_term: confidence=high lines=6 latency_ms=143359.11
- contrato_usd_brl_cross_currency: confidence=high lines=6 latency_ms=131558.85
- unknown_type_defensive_default: confidence=high lines=6 latency_ms=130188.2
PASSED
```

The latency is expected on CPU-only hardware. The production-facing design
keeps AI behind a Flask sidecar and retains deterministic fallback behavior so
pricing and settlement flows never depend on model availability.

The latest run completed in approximately 702 seconds and emitted a
non-blocking LangChain deprecation warning for the community Ollama adapter.

## Run The Offline Eval

This path does not call Ollama. It validates the deterministic fallback
contract and is suitable for CI:

```bash
docker-compose --profile ollama exec -T backend sh -c "cd /app && pytest tests/evals -m 'evals and not ollama' --no-cov -s -vv"
```

## Smoke Test The Sidecar

Confirm the AI sidecar can build the configured explainer:

```bash
docker-compose --profile ollama exec -T ai python -c "from app.ai_service.risk_chain import build_explainer; print(type(build_explainer()).__name__)"
```

When the `ollama` profile is active and Mistral is reachable, the expected
class is:

```text
OllamaRiskExplainer
```

## Notes For Reviewers

- `mistral` is the only local model configured by `docker-compose.yml`.
- `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are optional provider-specific
  extension points, not required for the local eval.
- The eval asserts narrative shape, required business terms, confidence
  values, PII guardrails and latency reporting.
- The adapter uses bounded retry/backoff around the LLM call and prepends a
  deterministic contract header to keep mandatory financial facts present even
  when model prose varies.
