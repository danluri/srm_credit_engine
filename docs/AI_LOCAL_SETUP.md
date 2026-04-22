# Local AI Setup With Ollama And Mistral

This guide documents the local AI runtime used by SRM Credit Engine. The
repository supports multiple LangChain providers, but the Docker-based local
path is standardized on **Mistral via Ollama**.

## Runtime Modes

| Mode | Provider | Requires Network/API Key | Intended Use |
| ---- | -------- | ------------------------ | ------------ |
| `mock` | `HeuristicRiskExplainer` | No | Default CI/dev fallback |
| `ollama` | `OllamaRiskExplainer` with `mistral` | No external API key | Local model evaluation |
| `openai` | `LangChainRiskExplainer` | `OPENAI_API_KEY` | Optional cloud provider |
| `anthropic` | `LangChainRiskExplainer` | `ANTHROPIC_API_KEY` | Optional cloud provider |

The financial API does not depend on AI availability. If a provider is
misconfigured or a runtime call fails after retry/backoff, the system falls back
to the deterministic heuristic explainer.

## Start Ollama

From the repository root:

```bash
docker-compose --profile ollama up -d ollama ollama-init
```

Equivalent command for environments where Compose is exposed as a Docker
plugin:

```bash
docker compose --profile ollama up -d ollama ollama-init
```

The `ollama-init` service downloads the configured local model:

```text
mistral:latest
```

Verify the cache:

```bash
docker-compose --profile ollama exec -T ollama ollama list
```

If an older `llama2:latest` model appears, it is a stale local volume cache
from previous experiments, not a model configured by the current compose file.
It can be removed safely:

```bash
docker-compose --profile ollama exec -T ollama ollama rm llama2
```

## Environment Variables

Inside Docker Compose, the AI sidecar uses the service DNS name
`http://ollama:11434`.

```env
SRM_AI_MODE=ollama
SRM_AI_MODEL=mistral
SRM_OLLAMA_BASE_URL=http://ollama:11434
SRM_OLLAMA_TIMEOUT_SECS=240
```

When running Ollama directly on the host, use:

```env
SRM_OLLAMA_BASE_URL=http://localhost:11434
```

## Run The Real Mistral Eval

Run this command from the repository root:

```bash
docker-compose --profile ollama exec -T backend sh -c "cd /app && SRM_RUN_OLLAMA_EVALS=1 SRM_AI_MODEL=mistral SRM_OLLAMA_BASE_URL=http://ollama:11434 SRM_OLLAMA_TIMEOUT_SECS=240 pytest tests/evals -m 'evals and ollama' --no-cov -s -vv"
```

Latest recorded local result:

```text
AI Eval Report: mistral via Ollama
cases=4 passed=4 p50_ms=143359.11 p95_ms=296232.85
- duplicata_brl_short_term: confidence=high lines=6 latency_ms=296232.85
- cheque_brl_medium_term: confidence=high lines=6 latency_ms=143359.11
- contrato_usd_brl_cross_currency: confidence=high lines=6 latency_ms=131558.85
- unknown_type_defensive_default: confidence=high lines=6 latency_ms=130188.2
PASSED
```

These timings indicate CPU-bound local inference. That is acceptable for an
opt-in review/eval path, but it should not be treated as a production latency
target. Production-grade usage would require GPU acceleration, a smaller model,
async processing or a cloud provider.

The latest run completed in approximately 702 seconds and emitted a
non-blocking LangChain deprecation warning for the community Ollama adapter.

## Run The Offline Eval

The offline eval is deterministic and suitable for CI:

```bash
docker-compose --profile ollama exec -T backend sh -c "cd /app && pytest tests/evals -m 'evals and not ollama' --no-cov -s -vv"
```

## Test The HTTP Integration

With the full stack running:

```bash
curl -X POST http://localhost:8000/api/v1/ai/risk-explanation \
  -H "Content-Type: application/json" \
  -d '{
    "receivable_type_code": "DUPLICATA_MERCANTIL",
    "face_value_amount": 10000.0,
    "face_value_currency": "BRL",
    "settlement_currency": "BRL",
    "effective_monthly_rate": 0.015,
    "term_in_days": 30
  }'
```

The AI proxy endpoint is intentionally public/demo-friendly; protected
financial write and report endpoints still require `X-API-Key`.

## Reliability Controls

- LangChain imports are lazy, keeping regular tests offline.
- External LLM calls use bounded retry/backoff through `tenacity`.
- LLM output is normalized with a deterministic contract header containing the
  instrument code, risk tier, term, effective monthly rate and FX exposure.
- If the provider fails after retries, the app falls back to
  `HeuristicRiskExplainer`.

## Related Files

- `backend/app/ai_service/risk_chain.py`
- `backend/app/ai_service/flask_app.py`
- `backend/tests/evals/`
- `docker-compose.yml`
- `OLLAMA_QUICKSTART.md`
