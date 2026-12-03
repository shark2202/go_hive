# Graph-era Go dead helper removal (2026-12-03)

Lane: `lane/graph-deadcode` (worktree `/Users/mac/hive/.wt/lane-graph-deadcode`)
Baseline: `4e409ad5f`
Implementation commit: `5c17c8b37` (`refactor(deadcode): remove graph-era Go dead helpers`)

## Result

- Deadcode gate: **427 -> 417 findings** (10 retired, 0 new).
- `go build ./...`: PASS.
- Targeted `go test`: `internal/storage`, `internal/schemas`, `internal/agentloop`,
  `internal/tasks`, `internal/quality`: PASS.
- No live behavior or public `hive` SDK surface changed. All removed symbols had
  only definition/self references or `_test.go` callers.

## Removed

Baseline-listed graph-era helpers (10):

| Symbol | File |
|---|---|
| `CheckpointStore.LoadCheckpoint` | `internal/storage/checkpoint_store.go` |
| `CheckpointStore.DeleteCheckpoint` | `internal/storage/checkpoint_store.go` |
| `CheckpointStore.PruneCheckpoints` | `internal/storage/checkpoint_store.go` |
| `CheckpointStore.CheckpointExists` | `internal/storage/checkpoint_store.go` |
| `CheckpointStore.updateIndexRemove` | `internal/storage/checkpoint_store.go` |
| `parsePythonDatetime` | `internal/storage/checkpoint_store.go` |
| `SessionStateFromLegacyRun` | `internal/schemas/session_state.go` |
| `DeprecatedClientFacingWarning` | `internal/agentloop/types.go` |
| `WarnIfDeprecatedClientFacing` | `internal/agentloop/types.go` |
| `compactionLogDir` | `internal/agentloop/compaction_debug.go` |

Test-only tasks plumbing:

- Deleted `internal/tasks/scoping.go` helpers (`SessionTaskListID`,
  `ColonyTaskListID`, `ParsedTaskListID`, `ParseTaskListID`, `TaskContext`,
  `ResolveTaskListID`) and their self-tests `scoping_test.go`.
- Deleted `RegisterTaskTools` from `internal/tasks/register.go` and moved the
  same wiring into `registerTaskToolsForTest` in `tools_test.go`; the
  integration/tools tests still exercise the live `BuildSessionTools` path.

`internal/tasks/scoping.go` and `internal/tasks/register.go` now contain only
package/parity comments and remain C12 module-inventory anchors. The C12 ledger
and `scripts/gen_module_inventory.py` residual entries were updated to describe
the deleted helpers; C12 status counts are unchanged (241 ported / 21 partial /
11 out_of_scope).

## Retained on purpose

- `storage.NewCheckpointStore`, `SaveCheckpoint`, `LoadIndex`, `ListCheckpoints`:
  `e2e/cmd/storagecompat/main.go` builds and saves a checkpoint, and storage
  tests cover save/list/corrupt-index rebuilding. See `retained.txt`.
- `internal/tasks/colony_tools.go`: comment-only C12 anchor, not in the
  candidate scope.
- Public `hive` SDK exports, graph-era Python reference, v3/colony migrations,
  MCP/browser compatibility: untouched.

## Residual

- `scripts/check_c12_residuals.py` still fails on **pre-existing** baseline drift
  from the latest-only `migrate_v2` reclassification (`out_of_scope` 11 vs 10,
  `dead` 7 vs the older report marker 6). The `scoping.py` and `register.py`
  rows pass. See `residual.txt`.
- `ListCheckpoints` remains test-only. It was not a named candidate and is not
  in the deadcode baseline; removing it would only delete its own tests.
- Full `go test ./...` / `make ci` were not run in this lane; parent runs CI.

## Evidence index

- `before-deadcode.txt` — baseline gate output (427).
- `after-deadcode.txt` — post-ratchet gate output (417).
- `retired-symbols.txt` — exact baseline keys removed.
- `callsites-before.txt` — `git grep` at `4e409ad5f`; no non-test production caller.
- `callsites-after.txt` — post-change grep; only documentation comments remain.
- `retained.txt` — live/test consumers that keep the remaining checkpoint API.
- `tests.txt` — build, targeted tests, parity, wiring, module inventory,
  consistency and deadcode outputs.
- `residual.txt` — C12 residual checker output and pre-existing drift note.
