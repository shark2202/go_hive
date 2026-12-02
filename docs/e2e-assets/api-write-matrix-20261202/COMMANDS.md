# API write/state matrix — commands and classification notes

- Lane: `lane/api-write-matrix` (merged into `main` at `31f05a0cf`)
- Worktree: `/Users/mac/hive` (the original `/Users/mac/hive/.wt/lane-api-write-matrix` was removed after merge)
- Baseline: `9995b12ce` (`main` at dispatch)
- Date: 2026-12-02
- Result: **46/46 write probes PASS, 0 registered gaps, 0 unregistered
  failures.** Existing read matrix re-run: **122/122 PASS, flow PASS, 2
  registered read gaps** (the pre-existing `csv_sql` gaps).

## Build

Fresh Go binary with the dashboard embedded. The dashboard is staged
read-only from the main checkout; no frontend files are edited in this lane.

```bash
cd go_hive/go-hive
FRONTEND_DIR=/Users/mac/hive/core/frontend \
FRONTEND_DIST=/Users/mac/hive/core/frontend/dist \
SKIP_FRONTEND_BUILD=1 OUT=dist/hive-embed \
  bash ../scripts/embed_ui.sh
./dist/hive-embed --version   # hive 1.0.27-go.1
```

For the Python side's SPA fallback the same built dashboard was copied
read-only to `core/frontend/dist` for the parity run (the directory is a
gitignored build artifact). It was removed after the run; the write matrix
itself does not require it.

## Run

```bash
uv run python go_hive/scripts/api_write_matrix.py --no-build
```

The script starts both servers on free local ports with throwaway
`HIVE_HOME` directories, performs 23 mutating requests across 13 write path
shapes (16 unique method+route combinations) and adds 23 follow-up
reads/state checks. It writes:

- `REPORT.md` — human-readable matrix, checks, state and disk evidence
- `matrix.json` — machine-readable result set
- `WRITE-MATRIX-STDOUT.txt` — exact run stdout

## Classification point: trigger create `trigger_id`

The first harness run stopped with:

```text
[write-matrix] error: trigger_id: both sides must return a non-empty 'trigger_id'
```

This was investigated as a possible response-schema difference, not treated
as a test pass or silently retried:

- Python `core/framework/server/routes_sessions.py:1371-1378` returns
  `trigger_id`, `name`, `trigger_type`, `trigger_config` for
  `POST /api/sessions/{session_id}/triggers`.
- Go `go_hive/go-hive/internal/server/routes_session_triggers.go:205-210`
  returns the same four keys with the same `user-<slug>` id.
- The trigger-create probe on that same run passed its `trigger_id 非空`
  semantic check and both responses were HTTP 200. The observed payloads
  both carried `trigger_id: "user-write-matrix-timer"`.

Root cause was in the harness: `remember()` read stale `py`/`go` variables
left over from the preceding probe instead of the trigger-create return
tuple. The fix binds the step result (`py, go = self.step(...)`); no product
code or response shape changed, so no gap was registered. Later runs execute
the trigger create/update/deactivate/activate chain and all 46 probes pass.

## Existing read checks (not weakened)

`api_parity.py` was not modified. Its full read matrix plus chat flow was
re-run against the same fresh Go binary and a temporary Python frontend dist:

```bash
uv run python go_hive/scripts/api_parity.py --skip-restart \
  --report /tmp/api_parity_read_check.md
```

Result:

```text
[parity] endpoints: 122/122 PASS
[parity] read gaps: 2 registered (not counted as PASS)
[parity] read gaps: 1 previously registered now match
[parity] flow: PASS
```

The two registered read gaps are the pre-existing queen/colony `csv_sql`
tool-surface gaps; neither is counted as PASS. Exact stdout is in
`READ-PARITY-STDOUT.txt`.

## Boundaries

- No real `~/.hive` home, credentials, `.env`, network write, auth route,
  MCP process installation, skill upload, file upload or cloud/CRM write was
  touched.
- Timer triggers use a 90-minute interval and are stopped with the temporary
  session; no LLM turn is started by the trigger.
- `DELETE /api/sessions/{id}` stops the live session; both sides keep the
  cold session directory and expose it through `GET /api/sessions/{id}`,
  which the matrix verifies as `live=false, cold=true`.
- There is no DELETE route for individual triggers on either side; the matrix
  verifies deactivate/activate and idempotent state instead of inventing one.
