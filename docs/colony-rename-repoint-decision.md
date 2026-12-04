# A43 — Colony rename follows the Python directory-only contract

- **Status:** superseded (2026-12-03) — the former Go-only self-reference repoint was removed.
- **Decision date:** 2026-12-03
- **Lane:** `lane/colony-rename`
- **Register:** `docs/alignment-differences.md` §7 A43 (historical row)
- **Evidence:** `docs/e2e-assets/colony-rename-parity-20261203/` (historical probe)
- **HTTP surface:** `POST /api/colonies/{colony_id}/rename` — Python and Go return
  the same status and JSON body:
  `200 {"renamed": true, "old_name": ..., "new_name": ...}`.

## Current decision

Go now matches Python's current behavior: rename moves only
`colonies/<old>` → `colonies/<new>` and, when present,
`agents/<old>` → `agents/<new>`. It rolls the colony directory back if the
agent-directory move fails. It **does not** open or rewrite
`metadata.json`, colony queen session `meta.json`, run records, worker
`meta.json`/`state.json`, or source DM sessions.

This is a parity decision, not a Go consistency repair. Python's directory-name
identity model leaves those values stale; Go now exposes the same after-state.

## Reference semantics

`core/framework/server/routes_colonies.py::handle_rename_colony` performs:

1. `colonies/<old>` → `colonies/<new>`;
2. `agents/<old>` → `agents/<new>` when the agent directory exists;
3. rollback of (1) if (2) fails.

It never opens a metadata/session/worker/run document.

## Go semantics

`go_hive/go-hive/internal/server/routescolonies/colony_lifecycle.go` stops live
sessions under the old paths, renames the two directories, and returns the same
HTTP payload. The removed `colony_rename_repoint.go` implemented the former
A43 behavior.

## Regression

The upstream-parity regression is:

```bash
cd go_hive/go-hive
go test ./internal/server/routescolonies \
  -run '^TestRenameLeavesSelfReferencesLikePython$' -count=1 -v
```

It seeds metadata, a colony queen session, and a worker document, performs a
real rename, and asserts that their self-references still name the old colony.

## Historical record

The former A43 decision kept a Go-only repoint because Go's cold-resume and
worker-discovery readers consume `agent_path` and `colony_id`. That decision was
superseded by the latest-only parity rule: when upstream and Go disagree, the
upstream production path wins. The old probe in
`docs/e2e-assets/colony-rename-parity-20261203/` documents the removed behavior
and is kept only for traceability; it is not a current acceptance test.
