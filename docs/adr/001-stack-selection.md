# ADR-001 — Stack selection: Python 3.12 + FastAPI core + Flask AI sidecar

- **Status:** accepted
- **Date:** 2026-04-15
- **Decider:** architecture team

## Context

The SRM Credit Engine has two very different workloads living in the same
product:

1. A **transactional core** that prices receivables, runs currency
   conversion, holds optimistic locks on liquidations and exposes a
   REST API to an operator console.
2. An **AI narrative layer** that explains risk in natural language
   using an LLM chain built on top of LangChain.

The case document explicitly asks for **FastAPI**, **Flask** and
**LangChain** in the same solution — a mix that, on the surface, looks
redundant (Flask + FastAPI are both WSGI/ASGI web frameworks). The real
question is *how* to combine them without turning the repo into a
Frankenstein.

## Decision

We adopt a **dual-runtime monolith with a clear seam**:

- **FastAPI 0.110+** is the single entry point for the transactional
  product. It hosts Clean Architecture with domain / application /
  infrastructure / interfaces layers, handles auth, DI, Pydantic
  schemas, error mapping and OpenAPI. It *never* imports LangChain.

- **Flask 3 + LangChain** is a sidecar Python process (`ai_service`) that
  exposes a single `/risk-explanation` endpoint. FastAPI proxies
  client calls to it through `/api/v1/ai/*`. The sidecar returns an
  `HeuristicRiskExplainer` fallback when LLM keys are missing, so the
  product never hard-fails on AI downtime.

- Both services share the same Python 3.12 interpreter version, the
  same `pyproject.toml` dependency set, and the same linters
  (`ruff`, `mypy`, `black`). They live in the same Docker Compose so a
  new engineer only runs `docker compose up`.

## Why not…

- **A single Flask monolith.** Flask is fine for a sidecar but the
  transactional API benefits heavily from FastAPI's native Pydantic v2
  validation, async request lifecycle, auto-generated OpenAPI, and
  first-class dependency injection. Rebuilding those on Flask would be
  months of bespoke code.

- **A single FastAPI monolith that directly calls LangChain in-process.**
  LangChain's import surface is huge (pulls in `openai`, `tiktoken`,
  several vector stores) and its stability story is weaker than
  FastAPI's. Mounting it inside the transactional runtime would
  double cold-start time and couple a pricing endpoint's liveness to
  the LLM stack. Keeping it at arm's length behind an HTTP port
  isolates blast radius and lets us swap providers (OpenAI ↔ Anthropic
  ↔ local heuristic) without a backend redeploy.

- **Go, Java, TypeScript on the backend.** The case explicitly requires
  Python; even so, Python is the pragmatic choice because the AI
  ecosystem we need (LangChain, the OpenAI and Anthropic SDKs) is
  Python-native.

## Consequences

- We ship two containers instead of one. The CI matrix is slightly
  wider, but we get clean logical separation.
- We pay one cross-container HTTP hop for AI calls. In practice that's
  <5ms inside Docker Compose and irrelevant compared to LLM latency.
- The sidecar boundary doubles as a natural **extraction point** if we
  ever need to deploy AI to its own autoscaling group (say GPU pods)
  without touching the transactional API.
- We avoid the classic "one giant framework for everything" trap that
  makes later refactors painful.

## References

- [Fowler, *Architecting a Monolith that's Ready for Microservices*](https://martinfowler.com/articles/break-monolith-into-microservices.html)
- [LangChain docs on production deploys](https://python.langchain.com/docs/guides/deployments/)
