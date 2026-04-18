# Changelog

All notable changes to the SRM Credit Engine are documented in this
file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

Entries are generated from Conventional Commit messages on release;
hand-edit the Unreleased block when drafting release notes.

## [Unreleased]

## [1.0.0] — 2026-04-17

Initial production-grade reference implementation of the SRM Credit
Engine.

### Added

- Clean Architecture backend in Python 3.12 / FastAPI 0.115+ with the
  canonical domain / application / infrastructure / interfaces split.
- Strategy Pattern pricing engine with three registered receivable
  types (`DUPLICATA_MERCANTIL`, `CHEQUE_PRE_DATADO`, `CONTRATO_MUTUO`).
- Multi-currency `Money` value object and direction-aware
  `ExchangeRate` with staleness gating.
- ACID settlement with optimistic-locking `version` column on
  `transactions`; stale-writes surface as HTTP 409.
- Analytical settlement-statement endpoint fed by a raw-SQL reader
  (`RawSqlSettlementReader`) with server-side pagination and filters.
- Flask + LangChain AI sidecar for risk narratives, with a
  deterministic `HeuristicRiskExplainer` fallback.
- React 18 + Vite + TanStack Query operator console with
  `OperatorPanel`, `StatementPage` and `AiRiskPage` routes.
- Structured JSON logs with request-ID correlation (`structlog` +
  `contextvars`) and Prometheus `/metrics` exposition.
- Alembic migrations, `docs/sql/init.sql` seed, Docker Compose stack.
- Six ADRs (stack, Clean Architecture, Strategy, raw SQL reader,
  optimistic locking, LLM-behind-a-port).
- C4 Level 1 & 2 diagrams, ER model, high-scale (1M tx/min) design
  memo, git-workflow spec, acceptance-criteria matrix, AI usage
  disclosure.
- GitHub Actions CI pipeline (lint + tests + Docker build) and
  release workflow publishing to GHCR on tag push.
- Pre-commit hook configuration (ruff, mypy, conventional-pre-commit,
  frontend typecheck + eslint, pytest on push).

[Unreleased]: https://github.com/srm-asset/srm-credit-engine/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/srm-asset/srm-credit-engine/releases/tag/v1.0.0
