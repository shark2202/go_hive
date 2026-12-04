# Colony rename disk-state probe — current version

> **Superseded 2026-12-03:** A43 was removed. `POST /api/colonies/{id}/rename`
> now follows Python's directory-only semantics and leaves self-references
> stale; see `internal/server/routescolonies/colony_rename_parity_test.go`.
> The A43 observations below are historical.

- **Date:** 2026-12-03
- **Worktree:** `/Users/mac/hive/.wt/lane-colony-rename`
- **Branch:** `lane/colony-rename`
- **Baseline:** `5c692ba10`
- **Implementation/test commit:** `c3977c0ea`
- **Scope:** current Python reference vs current Go port; `POST /api/colonies/{colony_id}/rename`
- **Verdict:** **PASS — accepted difference A43** (Go-only consistency repair, registered)

The HTTP response is already identical on both sides. The measured divergence is
the disk state left behind by the rename. Python moves the two directories and
leaves every persisted self-reference pointing at the old colony. Go moves the
directories and repoints the self-references. The decision is to keep Go's
behavior, register it as A43, and lock it with a focused regression test; see
`docs/colony-rename-repoint-decision.md`.

This probe follows the full API matrix's recorded observation in
`docs/e2e-assets/api-write-full-20261203/REPORT.md` ("Recorded state
observation", `metadata.json` after rename). That matrix measured the same
divergence while counting the HTTP shape as PASS; this probe isolates the disk
contract and turns it into an explicit decision plus test.

## Probe setup

A disposable `HOME` was seeded with one colony, `old_colony`, containing:

- `colonies/old_colony/metadata.json` — `colony_id` + `name` = `old_colony`,
  immutable `id` = `immutable-id`, timestamps, `worker_profiles` and a nested
  `custom_field`;
- `colonies/old_colony/queens/queen_x/sessions/session_queen/meta.json` —
  `agent_path` = old colony dir;
- `colonies/old_colony/workers/worker_1/meta.json` and `state.json` —
  `colony_id` = `old_colony`;
- `colonies/old_colony/runs/run_1.json` — `colony_id` = `old_colony`;
- `queens/queen_x/sessions/session_source/meta.json` — source DM session with
  `agent_path` = old colony dir and `spawned_colony_id` = `old_colony`.

Each side then performed one real rename to `renamed_colony` through its route
handler. Paths are normalized to `<home>` in the comparison; the raw probe
output is in `summary.json`.

## Exact metadata.json before/after

Both sides start from the same metadata document:

```json
{
  "colony_id": "old_colony",
  "created_at": "2026-01-02T03:04:05+00:00",
  "custom_field": {
    "keep": true,
    "nested": [1, 2, 3]
  },
  "id": "immutable-id",
  "name": "old_colony",
  "queen_name": "queen_x",
  "queen_session_id": "session_queen",
  "source_session_id": "session_source",
  "updated_at": "2026-01-02T03:04:06+00:00",
  "worker_profiles": [
    {
      "integrations": {},
      "name": "default",
      "skill_name": "",
      "task": ""
    }
  ]
}
```

Python after rename — unchanged from before (`name` and `colony_id` still old):

```json
{
  "colony_id": "old_colony",
  "created_at": "2026-01-02T03:04:05+00:00",
  "custom_field": {"keep": true, "nested": [1, 2, 3]},
  "id": "immutable-id",
  "name": "old_colony",
  "queen_name": "queen_x",
  "queen_session_id": "session_queen",
  "source_session_id": "session_source",
  "updated_at": "2026-01-02T03:04:06+00:00",
  "worker_profiles": [{"integrations": {}, "name": "default", "skill_name": "", "task": ""}]
}
```

Go after rename — only `colony_id` and `name` change; `id` and every other
field are preserved:

```json
{
  "colony_id": "renamed_colony",
  "created_at": "2026-01-02T03:04:05+00:00",
  "custom_field": {"keep": true, "nested": [1, 2, 3]},
  "id": "immutable-id",
  "name": "renamed_colony",
  "queen_name": "queen_x",
  "queen_session_id": "session_queen",
  "source_session_id": "session_source",
  "updated_at": "2026-01-02T03:04:06+00:00",
  "worker_profiles": [{"integrations": {}, "name": "default", "skill_name": "", "task": ""}]
}
```

## Exact reference differences (all 8)

`summary.json` asserts exactly this surface; any additional difference fails the
probe. Python's after-state is equal to its before-state; Go's after-state is
the same fixture with only these fields repointed.

| # | Document path | Python after | Go after |
| --- | --- | --- | --- |
| 1 | `metadata.colony_id` | `old_colony` | `renamed_colony` |
| 2 | `metadata.name` | `old_colony` | `renamed_colony` |
| 3 | `run.colony_id` | `old_colony` | `renamed_colony` |
| 4 | `session.agent_path` | `<home>/colonies/old_colony` | `<home>/colonies/renamed_colony` |
| 5 | `source.agent_path` | `<home>/colonies/old_colony` | `<home>/colonies/renamed_colony` |
| 6 | `source.spawned_colony_id` | `old_colony` | `renamed_colony` |
| 7 | `worker_meta.colony_id` | `old_colony` | `renamed_colony` |
| 8 | `worker_state.colony_id` | `old_colony` | `renamed_colony` |

Non-identity fields are equal across sides: `metadata.id` = `immutable-id`,
timestamps, `worker_profiles`, nested `custom_field`, worker `task`/`profile`,
run `status`, session `title`.

## Why Python's old values are not a contract

- `core/framework/host/colony_metadata.py::list_colony_ids` (85–95) enumerates
  directories; it never reads `metadata.json` identity fields. The module
  docstring defines the document as "immutable provenance: the queen that
  created it, the forked session id, creation/update timestamps, and the list
  of workers" — `name`/`colony_id` are not identity.
- `core/framework/agents/discovery.py` (218–239) derives the display name from
  `path.name` and reads only `queen_name`, `created_at`, `icon`, `deleted` from
  metadata. `name`/`colony_id` are write-only provenance.
- No Python test asserts old-name preservation after rename. The Python rename
  test surface covers soft-deleted-name reuse and live-name conflicts only.
- Python does read `meta.json` `agent_path` when building history
  (`core/framework/server/session_manager.py::_summarize_session_dir`, 2081–2173;
  read at 2112). The probe's `python.after_api_list_colony_sessions[0].agent_path`
  is `<home>/colonies/old_colony` — an observable dead path after rename. That
  is the latent bug the Go repair addresses, not a Python contract.

## Why Go's repoint is required

- `go_hive/go-hive/internal/session/cold.go:85` restores cold sessions from
  `meta.json` `agent_path`.
- `go_hive/go-hive/internal/colony/resume_workers.go:100` refuses a worker whose
  `meta.json` `colony_id` does not match the running colony.
- `go_hive/go-hive/internal/server/routes_session_history.go:54` and
  `routes_session_detail.go:66` surface `agent_path` to clients.
- `go_hive/go-hive/internal/server/routescolonies/colony_rename_repoint.go`
  (249–301) treats metadata `name`/`colony_id` as the same persisted identity
  invariant; `id` remains immutable.

## Source anchors

| Side | Anchor | Lines | Role |
| --- | --- | --- | --- |
| Python | `core/framework/server/routes_colonies.py::handle_rename_colony` | 1300–1404 | Renames only the two directories; no metadata/session writes |
| Python | `core/framework/host/colony_metadata.py::list_colony_ids` | 85–95 | Colony identity comes from directory names |
| Python | `core/framework/agents/discovery.py` | 218–239 | Display name from `path.name`; ignores metadata `name`/`colony_id` |
| Python | `core/framework/server/session_manager.py::_summarize_session_dir` | 2081–2173 | History reads/returns `agent_path`; stale after rename |
| Python | `core/framework/server/routes_sessions.py::handle_list_colony_sessions` | 2333–2365 | API surface for colony session history |
| Go | `go_hive/go-hive/internal/server/routescolonies/colony_lifecycle.go::handleRenameColony` | 70–151 | Preflight/apply around the directory move |
| Go | `go_hive/go-hive/internal/server/routescolonies/colony_rename_repoint.go::preflightColonyRenameRepoints` | 252–302 | Captures metadata/session/run/worker/source rewrites before the move |
| Go | `go_hive/go-hive/internal/server/routescolonies/colony_rename_repoint.go` | 88–247 | Session/run/worker/source repoints |
| Go | `go_hive/go-hive/internal/server/routescolonies/colony_rename_repoint.go::applyColonyRenameRepoints` | 306–315 | Atomic post-move persistence |
| Go | `go_hive/go-hive/internal/session/cold.go` | 85 | Consumes `agent_path` on cold restore |
| Go | `go_hive/go-hive/internal/colony/resume_workers.go` | 100 | Rejects worker `colony_id` mismatch |
| Test | `go_hive/go-hive/internal/server/routescolonies/colony_rename_identity_contract_test.go::TestRenamePersistsNewIdentityAndRepointsReferences` | 33–189 | Focused temp-home regression for this contract |

## Commands run

```bash
cd /Users/mac/hive/.wt/lane-colony-rename/go_hive/go-hive
go test ./internal/server/routescolonies -count=1

go test ./internal/server/routescolonies \
  -run '^TestRenamePersistsNewIdentityAndRepointsReferences$' -count=1 -v

cd /Users/mac/hive/.wt/lane-colony-rename
uv run --offline pytest -q core/framework/server/tests/test_colony_rename_soft_deleted.py

uv run --offline python \
  go_hive/docs/e2e-assets/colony-rename-parity-20261203/probe_colony_rename.py
```

Probe output (abridged):

```json
{
  "verdict": "PASS",
  "difference_count": 8,
  "python_history_agent_path": "<home>/colonies/old_colony",
  "summary": ".../summary.json"
}
```

## Decision and residual

- **Decision:** accepted difference A43. Keep Go's repoint; do not copy Python's
  stale state into Go. Full rationale and review conditions:
  `docs/colony-rename-repoint-decision.md`, registered in
  `docs/alignment-differences.md` §7 A43.
- **Residual:** Python's own rename remains stale (old `agent_path`, old
  worker/run `colony_id`). This lane does not change the Python reference or any
  old-version migration; the residual is the upstream artifact this decision
  declines to copy.
- **Worktree:** clean at the evidence commit; probe used disposable homes only.
