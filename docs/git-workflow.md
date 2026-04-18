# Git Workflow — Trunk-Based Development with short-lived branches

## Strategy

We use **Trunk-Based Development** (TBD):

- Everyone commits, through PRs, to a single long-lived branch: **`main`**.
- Feature and bugfix work happens on **short-lived** branches
  (`feat/*`, `fix/*`, `chore/*`, `docs/*`) that live **hours to a
  couple of days**, never longer than a sprint.
- `main` is always **deployable** — CI green, migrations safe.
- Releases are cut as **tags** on `main` (`v1.0.0`, `v1.1.0`…) using
  **Semantic Versioning**.

This keeps merge conflicts small, review batches small, and rollbacks
obvious. It does require fast CI and strong test coverage — both of
which we have (101+ tests, ~30s full backend suite).

```
main ───●───●────●────●────●──────●────●───▶  (tags: v1.0.0, v1.1.0, …)
         \   \    \    \        /         /
          \   \    \    \      /         /
      feat/pricing  fix/fx-ttl   feat/statement-grid   (short-lived)
```

## Branch naming

| Prefix    | Purpose                              | Example                     |
| --------- | ------------------------------------ | --------------------------- |
| `feat/`   | New functionality                    | `feat/strategy-duplicata`   |
| `fix/`    | Bug fix                              | `fix/fx-staleness-gate`     |
| `chore/`  | Refactors, deps, CI                  | `chore/bump-pydantic-v2`    |
| `docs/`   | Docs-only changes                    | `docs/adr-007-outbox`       |
| `hotfix/` | Emergency fixes on a release tag     | `hotfix/v1.0.1-auth-drop`   |

## Commit messages — Conventional Commits

```
<type>(<scope>): <subject>

<body — why, not what>

<footer — BREAKING CHANGE: …, Closes #123>
```

- **type**: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`.
- **scope** *(optional)*: module affected — `pricing`, `fx`, `api`,
  `ai`, `frontend`, `db`, `ci`.
- **subject**: imperative, lowercase, no trailing period.

Examples:

```
feat(pricing): register CHEQUE_PRE_DATADO strategy

Adds a new strategy for 45–180 day post-dated cheques, spread = 1.2%.
Registers it at startup inside the composition root. Zero-branch
change in use-cases.

Closes #42
```

```
fix(fx): reject quotes older than SRM_EXCHANGE_RATE_MAX_AGE_MINUTES

convert_strict now consults max_age_minutes and raises
StaleExchangeRateError instead of silently using last known rate.
```

## Protected `main`

Branch protection rules on `main` (GitHub):

- Require PR review from at least **1 reviewer** (or 2 for
  cross-module changes).
- Require **CI** green before merge (lint, typecheck, tests, build).
- Dismiss stale approvals on new commits.
- Disallow force-push.
- Disallow direct commits (no bypass for admins in normal flow).
- **Linear history** — "Squash and merge" is the default strategy so
  `main` reads as a clean series of feature commits.

## Pre-commit / pre-push hooks

Local hooks (via `pre-commit` for Python, `husky` for the frontend):

- `ruff` lint + format (Python)
- `black` (Python)
- `mypy` (Python, strict on `domain/` and `application/`)
- `pytest -q backend/tests/unit` (fast suite, ~3s)
- `eslint` (frontend)
- `tsc --noEmit` (frontend)
- `vitest run` (frontend)
- `commitlint` — enforces Conventional Commits at commit time.

Hooks can be skipped *locally* with `--no-verify` in emergencies, but
CI re-runs everything so nothing ships broken.

## CI pipeline

GitHub Actions workflow (`.github/workflows/ci.yml`):

1. **`lint`** — ruff + black + mypy + eslint + tsc.
2. **`test-backend`** — `pytest --cov=app` against in-memory SQLite
   and a Postgres service container.
3. **`test-frontend`** — `npm run test` (Vitest) + `npm run build`.
4. **`docker-build`** — smoke-build every Dockerfile so a PR can't
   land with a broken image.

Jobs run in parallel where possible. Target is **<10 min** from push
to green.

## Release flow

1. Merge feature PRs into `main` throughout the sprint.
2. When ready, run `./scripts/release.sh minor` (or `patch` / `major`)
   which:
   - Runs the full test matrix.
   - Writes a changelog entry from Conventional Commit messages.
   - Creates a **signed, annotated tag** `vX.Y.Z` on `main`.
   - Pushes the tag, which triggers a release-build pipeline
     producing immutable images tagged `srm-credit-engine:vX.Y.Z`.
3. Hotfixes branch from the last release tag, get merged back into
   `main`, and are tagged as `vX.Y.Z+1`.

## Why not…

- **Git Flow** — too many long-lived branches (`develop`, `release/*`,
  `hotfix/*`). The overhead isn't worth it for a small team with fast
  CI.
- **GitHub Flow with long-lived feature branches** — tempting, but
  branches that live weeks create painful rebases. The short-lived
  constraint in TBD is the point.
- **Monorepo trains / stacked PRs** — we don't have the volume yet.
  If the project grows to >10 engineers we'd reconsider.

## References

- Paul Hammant — [Trunk-Based Development](https://trunkbaseddevelopment.com/)
- Forsgren, Humble, Kim — *Accelerate*, ch. 4 (the CI/TBD link)
- [Conventional Commits 1.0](https://www.conventionalcommits.org/)
