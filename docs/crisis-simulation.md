# Crisis simulation — `git revert` + `git cherry-pick`

A short, reproducible demo of how this repo's trunk-based workflow handles
two everyday crises:

1. **A bad commit reaches `main`.** We need to roll back production fast
   without losing the unrelated commits that landed on top of it.
2. **A time-critical feature on a side branch has to ship before the side
   branch itself is ready for merge.** We transplant a single commit.

Both operations are demonstrated on the real history of this repository —
all SHAs in this document are clickable from `git show`.

---

## Cast of SHAs

| SHA       | Tag     | Meaning                                                              |
| --------- | ------- | -------------------------------------------------------------------- |
| `b524edb` | v1.0.0  | Last known-good commit before the incident                           |
| `03916e4` |         | **Bad commit** — DUPLICATA spread 1.5% → 15% (10× error)             |
| `2feeb61` |         | Benign follow-up — fixes README test count                           |
| `be8642c` |         | Benign follow-up — darkens page background                           |
| `b43ecd8` | v1.0.1  | Revert of `03916e4` (hotfix)                                         |
| `b40ecb9` |         | Feature commit on `feat/nota-promissoria-product`                    |
| `82873f1` | v1.1.0  | Same feature cherry-picked onto `main`                               |

---

## Scenario 1 — `git revert` for an incident

### Incident

`2026-04-18 17:42 BRT` — Operator reports that every newly-priced
`DUPLICATA_MERCANTIL` is showing an implausibly large discount. Grafana
confirms: the effective monthly rate is ~16.5% instead of the expected
~3%. Twelve transactions have already settled at the wrong price.

### Root cause

Commit `03916e4 feat(pricing): align DUPLICATA spread with Q2 rate sheet`
changed one line:

```diff
 class DuplicataMercantilStrategy(PricingStrategy):
     type_code = "DUPLICATA_MERCANTIL"

     def _spread(self, ctx: PricingContext) -> Decimal:
-        return Decimal("0.015")
+        return Decimal("0.15")
```

A copy-paste error turned 1.5% into 15%. Unit tests for this strategy
only asserted `spread > 0`, so CI stayed green.

### Constraint

Two unrelated commits already sit on top of the bad one:
- `2feeb61` — README test-count cleanup
- `be8642c` — CSS background tweak

A plain `git reset --hard 03916e4^` would also throw those away. We want
a **surgical undo that preserves history and the follow-up commits**.

### Rollback — command sequence

```bash
# 1. Identify the bad commit precisely.
git log --oneline main

# 2. Revert — this creates a NEW commit that undoes 03916e4, leaving
#    2feeb61 and be8642c intact.
git revert --no-edit 03916e4

# 3. Verify the working tree contains the good rate again.
grep '_spread' backend/app/domain/services/pricing.py
#   → return Decimal("0.015")  ✅

# 4. Tag the hotfix so the release channel can pin it.
git tag -a v1.0.1 -m "Hotfix: revert bad DUPLICATA spread (INC-2026-04-18-001)"

# 5. Push.
git push origin main --follow-tags
```

Result on `main` after step 2:

```
b43ecd8  Revert "feat(pricing): align DUPLICATA spread with Q2 rate sheet"
be8642c  style(frontend): darker page background for better contrast
2feeb61  docs: correct test-count claim in README
03916e4  feat(pricing): align DUPLICATA spread with Q2 rate sheet   ← still here, intentionally
b524edb  chore(backend): add .env.example for local setup
```

### Why `revert`, not `reset --hard`

| Property                            | `git revert`          | `git reset --hard`                |
| ----------------------------------- | --------------------- | --------------------------------- |
| Preserves follow-up commits         | ✅                    | ❌ (drops them)                    |
| Safe on a shared/protected branch   | ✅                    | ❌ (rewrites history)              |
| Auditable in incident review        | ✅ (explicit commit)   | ❌ (commit vanishes)               |
| Requires force push                 | ❌                    | ✅                                 |
| Tested by CI before merge           | ✅                    | ❌                                 |

`reset --hard` is the right tool for a **local, private, unpushed**
branch. For anything on `main`, revert is the default.

### Timeline (demo figures)

| Clock (BRT) | Event                                                          |
| ----------- | -------------------------------------------------------------- |
| 17:04       | Bad commit `03916e4` merged to `main`, CI green                |
| 17:09       | Deploy pipeline rolls `03916e4` to production                  |
| 17:42       | Alert fires on `pricing_discount_pct{p99}` > 0.10              |
| 17:44       | Oncall runbook followed → suspects `03916e4`                   |
| 17:50       | `git revert --no-edit 03916e4` pushed                          |
| 17:56       | CI green, deploy pipeline rolls `b43ecd8`                      |
| 17:58       | Metric returns to baseline                                     |
| 18:05       | v1.0.1 tagged, incident INC-2026-04-18-001 declared resolved   |

**Mean time to revert: 38 minutes from alert.**

### Post-mortem actions (tracked separately)

- Add property test: `_spread(ctx)` for every registered strategy must be
  in `[0.005, 0.05]` — catches the copy-paste order-of-magnitude class.
- Add a warning job to CI that fails if any `PricingStrategy._spread`
  literal changes by more than 50% across a diff.
- Backfill script re-prices the 12 affected transactions at the correct
  rate and issues a corrective ledger entry.

---

## Scenario 2 — `git cherry-pick` for a surgical feature drop

### Situation

Product asks: *"The Nota Promissória product has to go live today — we
have a signed customer. Everything else on the `feat/nota-promissoria-product`
branch can wait for the next sprint."*

The branch contains multiple WIP commits (docs, tests, API schemas),
but only one commit is production-safe: the pricing strategy itself.

### Workflow

```bash
# 1. Feature branch already has the commit.
git log --oneline feat/nota-promissoria-product
#   b40ecb9  feat(pricing): add Nota Promissória product strategy
#   b524edb  chore(backend): add .env.example for local setup
#   ...

# 2. Switch to main and transplant just that commit.
git checkout main
git cherry-pick b40ecb9

# 3. Verify.
grep 'NOTA_PROMISSORIA' backend/app/domain/services/pricing.py
#   → type_code = "NOTA_PROMISSORIA"   ✅

# 4. Tag the minor release.
git tag -a v1.1.0 -m "v1.1.0 — Nota Promissória product support"

# 5. Push.
git push origin main --follow-tags
```

Result on `main`:

```
82873f1  feat(pricing): add Nota Promissória product strategy   ← cherry-pick
b43ecd8  Revert "feat(pricing): align DUPLICATA spread with Q2 rate sheet"
be8642c  style(frontend): darker page background for better contrast
2feeb61  docs: correct test-count claim in README
03916e4  feat(pricing): align DUPLICATA spread with Q2 rate sheet
b524edb  chore(backend): add .env.example for local setup
```

The original commit `b40ecb9` stays on the feature branch untouched —
when that branch eventually merges, the cherry-pick on `main` will be
recognized by `git merge` as a duplicate (same `patch-id`) and skipped,
so history converges cleanly.

### Conflict handling (not triggered here, but important)

If `cherry-pick` hits a conflict:

```bash
# 1. Edit conflicted files, then:
git add <resolved-files>
git cherry-pick --continue

# Or, if the commit no longer makes sense on the target branch:
git cherry-pick --abort
```

Cherry-pick always creates a **new** commit (different SHA). Do not try
to preserve the original SHA — that's what merges are for.

### When NOT to cherry-pick

- Don't cherry-pick long chains of commits — use a merge (or rebase &
  merge). Cherry-picking more than 3–4 commits is a smell.
- Don't cherry-pick across divergent infrastructure changes (e.g.
  migrations) — you'll half-apply state.
- Don't cherry-pick to "skip CI on the feature branch" — CI runs on the
  cherry-pick target anyway, and now you have two histories to reconcile.

---

## Decision tree

```
Something landed on main that shouldn't have.
├─ Was it already deployed / observed by users?
│   ├─ Yes → git revert (preserves audit trail, no force-push)
│   └─ No  → still git revert on a protected branch;
│           only `reset --hard` on a local, unpushed branch
└─ Do I need only a subset of commits from a side branch?
    ├─ 1 commit        → git cherry-pick
    ├─ 2–3 commits     → git cherry-pick A..B  (range, inclusive of B)
    └─ Whole branch    → git merge / PR
```

---

## Reproducing this demo locally

Every step above is real history in this repo. To replay:

```bash
# Show the bad commit's diff
git show 03916e4 -- backend/app/domain/services/pricing.py

# Show the revert
git show b43ecd8

# Show the cherry-picked feature
git show 82873f1

# Compare the feature on its origin branch vs. on main
# (the patch-id should match — the SHA will not)
git show b40ecb9 | git patch-id --stable
git show 82873f1 | git patch-id --stable
```
