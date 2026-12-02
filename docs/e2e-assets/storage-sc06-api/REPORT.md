# SC-06 real API-level dual run — evidence

- Date: 2026-12-02 (CST)
- Lane: `lane/storage-sc06`, worktree `/Users/mac/hive/.wt/lane-storage-sc06`, baseline `9a672ac7b`
- Harness: `go_hive/scripts/storage_sc06_api_run.sh` → `storage_sc06_api_cycle.py`
- Run: two real `hive serve` processes (Python via `uv run --offline hive`, Go from `./cmd/hive`) against one temporary `HIVE_HOME`, never the real home.
- Go binaries: after fix `sha256 77747498411c5b9205a033eb1cc7e0f4b27cd5f0e49ed5e81bc2bda1dba06dc2`; before fix `ec4d8bd20a9ad6afc1979e4687373dc59d86cfef802a73228d6a83fe946740e9`.

## Result

| Run | API checks | Field/presence/SQLite | Verdict |
|---|---:|---|---|
| Before fix (`before-fix/`) | 31/34 | colony session meta written to `queens/<q>/sessions/<sid>`; transition expects `colonies/<c>/queens/<q>/sessions/<sid>` | **FAIL** |
| After fix (this directory) | **34/34** | boot comparisons: 0 field diffs, 0 presence diffs; write transitions created/changed exactly as expected; common SQLite DBs 0 diffs | **PASS** |

Before-fix failed checks (exact):

1. `go lists its own colony session` — Go's `GET /api/colonies/sc06_colony/sessions` did not list the session it had just created.
2. `go colony session is not in the DM history` — `GET /api/sessions/history` listed `session_sc06_go`, a colony-bound session.
3. `python lists the Go-created colony session` — Python's colony session list also missed it because the directory was in the queen DM tree.

Before-fix transition problem:

```
expected created but missing: colonies/sc06_colony/queens/queen_growth/sessions/session_sc06_go/meta.json
unexpected created: queens/queen_growth/sessions/session_sc06_go/meta.json
```

## Fix

- `go_hive/go-hive/internal/cli/loader.go`: a plain colony-bound create (`POST /api/sessions` with `colony_id`, no fork prebuild) now calls `ensureColonyForCreate` before the first `meta.json` write and uses `home.ColonyQueenSessionDir(colony, queen, session)`. Fork/pivot paths keep the directory their seed writer chose (`prebuilt != nil` / `ResumedDir` unchanged).
- Regression test: `go_hive/go-hive/internal/cli/loader_session_colony_bootstrap_test.go::TestCreateChatSessionColonySessionLivesInColonyTree`. It was observed RED before the fix (`colony session meta missing at .../colonies/night_shift/.../meta.json`) and GREEN after; it also asserts the colony list contains the session and the DM history does not.

## Matrix

1. Python serve: create DM session, write title, scaffold `sc06_colony`, patch colony tools to `["pdf_read"]`, create a colony-bound session, create a timer trigger, seed 3 tasks through `TaskStore` (no HTTP task-create route exists on either side), one task completed.
2. Go serve on the same home: boot migrations; read DM history/tasks/tools/colony sessions/triggers; rewrite title, colony tools to `["pdf_read","excel_read"]`, create `go probe` trigger, archive the completed task via `tasks/clear-completed`, scaffold `sc06_go_colony`.
3. Python serve again: boot migrations; read title/tasks/tools/triggers/colony sessions; unarchive task 2; write final title.

## Declared, non-failing differences

- Writer timestamp text: Python `+00:00` (microseconds) vs Go `Z` (RFC3339Nano); compared as instants (≤2s), not text.
- Startup SQLite creation timing: Go boot creates tracker DBs for colonies Python already wrote; Python boot creates one for the Go-scaffolded colony. Common DBs have 0 schema/row diffs; exact paths are in `diff.json#declared.startup_sqlite_created`.
- GA tool migration is excluded with `HIVE_APP_VERSION=99.0.0` on both servers (same injection used by repository tests), so role-default grants are not mixed into SC-06 sidecar semantics. A supplemental check (`ga-migration-parity.json`) resets the sidecar to `["pdf_read"]/0.0.0`, runs Python's migration, and confirms the final 13-tool list equals the Go boot log's granted list plus `pdf_read`.

## Reproduce

```bash
bash go_hive/scripts/storage_sc06_api_run.sh --work <scratch>
# or through the optional sweep:
make -C go_hive/go-hive storage-sweep STORAGE_SUITE=sc06-api WORK=<scratch>
```

## Files

- `summary.json` — machine verdict (34/34).
- `diff.json` — boot diffs, write transitions, declared differences, check list.
- `api.json` — every HTTP request/response the harness consumed.
- `{py-write,go-boot,go-write,py-boot,py-final}.json` — sidecar inventory with JSON values, sha256, SQLite schema/rows.
- `commands.md` — commands and server logs.
- `before-fix/` — the same harness against the pre-fix Go binary; exact failures above.
- `before-fix/go-test-red.txt` — the new regression test's observed RED output before the loader fix.
