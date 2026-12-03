# Latest-only compatibility cleanup — 2026-12-03

**Scope:** current-latest Hive/Python home only. Old-version compatibility is not a
requirement. Worktree `/Users/mac/hive/.wt/lane-latest-only`, baseline
`11a1315b01553cbbea4bd564d2e32201cb054ba2`. Implementation commit
`974a38894def489972694a0b2766be47e8c2d940`; this evidence commit is separate.

## Removed

| Item | Before | After |
|---|---|---|
| v1 → v2 migration implementation | `internal/storage/migrate_v2.go` (190 lines: `NeedsMigrationV2`, `RunMigrationV2`, 3 sub-migrations, marker write) | **deleted** |
| startup v2 step | `storageMigrationSteps.migrateV2` + `storage.RunMigrationV2(...)` call | **deleted**; startup chain is v3 → colony_sessions → tracker backfill |
| blanket default-queen session fallback | `internal/cli/loader.go::chatSessionDir` returned `queens/default/sessions/<id>` when the queen-scoped target was absent | **deleted**; `chatSessionDir` returns `home.QueenSessionDir(queenName, sessionID)` |
| caller/test/script references | storagecompat `needs_v2`/`post_needs_v2` fields, `TestStorageStartupMigrationsV1Home`, v1 harness runs, retired exports probe | updated/removed |

The five generic filesystem helpers from `migrate_v2.go` that the retained v3/colony
migrations use (`fileExists`, `readDirNames`, `copyFileWithMode`, `copyTree`,
`movePath`) moved verbatim to `internal/storage/migrate_helpers.go` (81 lines).

## Kept (verified unchanged)

- `internal/storage/migrate_v3.go` — v2 home → v3 layout, marker `.migrated-v3`.
- `internal/storage/migrate_colony_sessions.go` — colony fork sessions, marker
  `colonies/.migrations/colony_sessions_v1`.
- Tracker backfill after both migrations.
- Current default-queen session identity (`chatSessionQueenScope`, default-queen
  create, `FindQueenSessionDir` for new sessions).

## Reference counts

Commands and raw output are in `rg-before-v2.txt`, `rg-after-v2.txt`,
`fallback-before.txt`, `fallback-after.txt`.

| Measure | Before | After |
|---|---:|---:|
| `NeedsMigrationV2` / `RunMigrationV2` / `migrateV2` in Go **production** code | 16 | **0** |
| same pattern across Go + scripts (includes tests, baselines, Python reference) | 47 | **9** (all Python-reference/comments) |
| `queens/default` / `QueenSessionDir("default")` production lines in `internal/` | 8 | 7 |
| production fallback code inside `chatSessionDir` | 3 lines | **0** |

The 9 remaining matches are: `g2_home_fixture.py` comments (3), Python reference
harness `storage_compat_probes.py` (5), and one fixture comment (1). No Go file
calls the removed symbols.

Remaining after-cleanup `queens/default` lines are enumerated in
`fallback-after.txt`; none is the removed `chatSessionDir` fallback. Two are
meta-verified, resume-only legacy lookups (`loader_session_resume.go:139`,
`adapters_channels.go:311`); the rest are current default-queen paths or comments.

## Fixture evidence

`fixture-migration.txt` records three generated homes run through the production
equivalent `storagecompat migrate` command:

| Fixture | Before markers | After markers | Files | Second run |
|---|---|---|---|---|
| `v2` (54 files) | `.migrated-v2` | `.migrated-v2`, `.migrated-v3`, `colonies/.migrations/colony_sessions_v1` | 54 → 57 | inventory unchanged |
| `v2-rich` (92 files) | `.migrated-v2` | `.migrated-v2`, `.migrated-v3`, `colonies/.migrations/colony_sessions_v1` | 92 → 95 | inventory unchanged |
| `v1` negative (13 files) | none | none | 13 → 13 | n/a |

`v2` and `v2-rich` JSON also show `needs_v3=true`, `needs_colony_sessions=true`
before and `false` after, and 3 tracker DBs ensured. `v1` stays completely
untouched: `needs_v3=false`, `needs_colony_sessions=false`, 0 trackers.

`current-home-markers.txt` is a read-only check: both operator homes have
`.migrated-v2` and the colony migration marker.

## Tests

- `targeted-tests.txt` — 6 `TestStorageStartupMigrations*` tests PASS; 5
  `TestCreateChatSession*` layout/resume tests PASS.
- `full-package-tests.txt` — `go test ./internal/storage ./internal/cli
  ./internal/server ./internal/quality ./e2e/cmd/storagecompat -count=1` all
  `ok`.
- `module-inventory-check.txt` — C12 ledger passes after reclassifying
  `core/framework/storage/migrate_v2.py` from `ported` to `out_of_scope/dead`
  with a resolvable residual: 273 registered, 241 ported / 21 partial / 11
  out_of_scope / 0 unported.
- `consistency-matrix-check.txt` — regenerated consistency matrix and evidence
  report; both checks pass.
- `bash -n` on the three edited shell scripts passes.

## Residual

1. **C12 anchor retained:** `internal/tasks/colony_tools.go` remains as the
   comment-only C12 anchor. Deleting it would require reclassifying the
   `core/framework/tasks/tools/colony_tools.py` ledger entry and changing C12
   counts without a clean replacement Go anchor; per scope it is left and
   registered here.
2. **Guarded legacy resume lookups remain:** `loader_session_resume.go:139` and
   `adapters_channels.go:311` still consult `queens/default` for a session whose
   `meta.json` queen matches, so a resume never adopts another queen's history.
   These are not the removed `chatSessionDir` blanket fallback; they are
   meta-verified resume-only paths. The `resumableSessionDir` legacy branch was
   deliberately left because the task names `loader.go:937-949` only.
3. **Historical generated docs are stale:** `go_hive/docs/function-parity-matrix.json`
   still lists deleted `migrate_v2.go` functions, and
   `go_hive/docs/storage-compat.html` / `go_hive/docs/consistency-audit.json` /
   `go_hive/hive_docs/*` still describe the v1/v2 chain as history. They were not
   regenerated: `gen_function_parity.py` produces a 1,902-line unrelated diff
   against this baseline. Treated as historical evidence, not current support
   claims.
4. **Python reference retains migrate_v2:** `go_hive/scripts/storage_compat_probes.py`
   still calls the Python `framework.storage.migrate_v2` for the Python half of
   the old dual-run harness. The Go half no longer does. No Go production caller
   references it.
5. **gosec baseline:** the four `migrate_v2.go` keys were moved to
   `migrate_helpers.go` (G104 1, G301 1, G304 2) and the G306 key removed;
   `issue_count` 771 → 766, `unique_findings` 442 → 441. `gosec` is not
   installed in this environment, so the per-rule counts are inferred from the
   moved code and must be re-run where the tool exists.
6. **Not run:** full `make ci`; Windows/Linux hosts; frontend (irrelevant per
   scope); `go_hive/scripts/storage_compat_run.sh` full Python/Go double run
   (script syntax checked only). No dependency changes.
7. **v1 homes are intentionally not migrated.** `TestStorageStartupMigrationsLeavesV1HomeUntouched`
   and the `v1` fixture record that no `.migrated-v2`/`.migrated-v3` marker or
   colony copy is produced.
