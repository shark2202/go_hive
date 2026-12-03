# A43 — Colony rename disk state: Go repoints self-references, Python leaves them stale

- **Status:** accepted Go-only difference (current-version scope)
- **Decision date:** 2026-12-03
- **Lane:** `lane/colony-rename`
- **Register:** `docs/alignment-differences.md` §7 A43
- **Evidence:** `docs/e2e-assets/colony-rename-parity-20261203/`
- **HTTP surface:** `POST /api/colonies/{colony_id}/rename` — Python and Go return the same status and JSON body (`200 {"renamed": true, "old_name": ..., "new_name": ...}`).

## Decision

**Keep the Go behavior. Do not regress the repoint and do not copy Python's stale
references into Go.** This is an accepted, registered difference: Go treats the
renamed colony's persisted self-references as part of the rename's consistency
contract; Python only moves the two directories. Python's old-name metadata is
an incidental artifact of its directory-derived identity model, not a contract.

Scope is the current version only. No old-version migration, fixture or
compatibility path is changed by this decision.

## Reference semantics (current Python source)

`core/framework/server/routes_colonies.py::handle_rename_colony` (1300–1404)
performs exactly three disk mutations:

1. `colonies/<old>` → `colonies/<new>`;
2. `agents/<old>` → `agents/<new>`;
3. rollback of (1) if (2) fails.

It never opens `metadata.json` or any session/worker/run document. After a
Python rename the probe observes:

| Document | Field | Python value after rename |
| --- | --- | --- |
| `colonies/<new>/metadata.json` | `name` | `old_colony` (stale) |
| `colonies/<new>/metadata.json` | `colony_id` | `old_colony` (stale) |
| colony queen session `meta.json` | `agent_path` | `<home>/colonies/old_colony` (stale) |
| run record | `colony_id` | `old_colony` (stale) |
| worker `meta.json` / `state.json` | `colony_id` | `old_colony` (stale) |
| source DM session `meta.json` | `agent_path` / `spawned_colony_id` | old path / `old_colony` (stale) |

Why these old values are not an intentional contract:

- `core/framework/host/colony_metadata.py::list_colony_ids` (85–95) discovers
  colonies by directory name, not by `metadata.json` identity fields. The
  module docstring calls the document "immutable provenance: the queen that
  created it, the forked session id, creation/update timestamps, and the list
  of workers" — it does not define `name`/`colony_id` as identity.
- `core/framework/agents/discovery.py` (218–239) derives the display name from
  `path.name` and reads only `queen_name`, `created_at`, `icon` and `deleted`
  from metadata. `name` / `colony_id` are write-only provenance.
- No Python test asserts old-name preservation after rename; the only rename
  tests cover soft-deleted-name reuse and live-name conflicts.
- Python's own history view does read `meta.json`'s `agent_path`
  (`core/framework/server/session_manager.py::_summarize_session_dir`, 2081–2173;
  `agent_path` at 2112). After rename it returns the dead old path — the latent
  chat-history bug the Go repair addresses. The probe records this exact
  observable value.

## Go semantics (current source)

`go_hive/go-hive/internal/server/routescolonies/colony_lifecycle.go`
(70–151) preflights every document before the move and applies the rewritten
documents after it:

- `colony_rename_repoint.go` (249–301) rewrites `metadata.json`'s `name` and
  `colony_id` to the new id, preserving every other field (including `id`,
  timestamps, `worker_profiles`, nested custom fields);
- colony queen session metas get `agent_path` repointed (88–134);
- run records get `colony_id` (138–160);
- worker `meta.json` and `state.json` get `colony_id` (167–199);
- the source DM session gets `agent_path` and `spawned_colony_id` (205–247).

Why Go must keep this behavior:

- `go_hive/go-hive/internal/session/cold.go:85` restores a cold session from
  `meta.json`'s `agent_path`; a stale path resolves the wrong tree.
- `go_hive/go-hive/internal/colony/resume_workers.go:100` refuses to resume a
  worker whose `meta.json` `colony_id` does not match the running colony.
- `go_hive/go-hive/internal/server/routes_session_history.go:54` and
  `routes_session_detail.go:66` surface `agent_path` to the client; stale
  values are an observable dead path.
- Updating `metadata.json` identity is the same invariant: after a successful
  rename every persisted self-reference names the new directory. `id` is
  deliberately preserved as an immutable identifier.

## Accepted difference surface

The probe reproduces exactly eight differences, all identity references:

| # | Path | Python after | Go after |
| --- | --- | --- | --- |
| 1 | `metadata.colony_id` | `old_colony` | `renamed_colony` |
| 2 | `metadata.name` | `old_colony` | `renamed_colony` |
| 3 | `run.colony_id` | `old_colony` | `renamed_colony` |
| 4 | `session.agent_path` | `<home>/colonies/old_colony` | `<home>/colonies/renamed_colony` |
| 5 | `source.agent_path` | `<home>/colonies/old_colony` | `<home>/colonies/renamed_colony` |
| 6 | `source.spawned_colony_id` | `old_colony` | `renamed_colony` |
| 7 | `worker_meta.colony_id` | `old_colony` | `renamed_colony` |
| 8 | `worker_state.colony_id` | `old_colony` | `renamed_colony` |

Everything else is equal: `metadata.id` remains `immutable-id`, timestamps,
`worker_profiles`, nested `custom_field`, worker task/profile fields, run status
and session title are unchanged. Python's after-state is value-for-value equal
to its before-state; Go's after-state is the before-state with exactly the
eight fields above repointed.

## Verification

Focused Go regression:

```bash
cd go_hive/go-hive
go test ./internal/server/routescolonies \
  -run '^TestRenamePersistsNewIdentityAndRepointsReferences$' -count=1 -v
```

Cross-language temp-home probe:

```bash
uv run --offline python \
  go_hive/docs/e2e-assets/colony-rename-parity-20261203/probe_colony_rename.py
```

The probe creates a disposable `HOME`, seeds metadata + colony queen session +
worker meta/state + run + source DM session, performs one real rename through
each handler, normalizes the temp-home prefix, compares the two after-states and
writes `summary.json`. It also reads Python's post-rename
`SessionManager.list_colony_sessions(new)` and records the stale old
`agent_path` (the observable failure mode).

## Review conditions

Re-open this decision if any of the following happens:

- upstream adds a rename disk-state test or documents `metadata.json`
  `name`/`colony_id` as an identity source;
- upstream starts reading those metadata fields as identity rather than
  directory name;
- Go stops consuming session `agent_path` or worker `colony_id` for
  resume/discovery.

## Residual

Python's stale references are **not fixed here** — this lane is scoped to the
Go port's current-version behavior, and Python's directory-identity model is
out of scope. A Python server that renames a colony will still expose the old
`agent_path` in its history view and will still leave worker/run ids stale.
That is the upstream artifact this decision declines to copy, not a Go
regression.
