# API read-parity expansion — commands and provenance

Date: 2026-12-03
Repository: `/Users/mac/hive`
Lane worktree used for the run: `/Users/mac/hive/.wt/lane-api-read-full` (branch `lane/api-read-full`, merged at `7ded3ee29`; worktree removed)
Baseline: `5d5be0388`
Implementation commit: `91130cb8b` (`feat(parity): expand read matrix with 54 safe GET probes`)

The report and matrix below were generated inside the lane worktree, then
canonicalized to `/Users/mac/hive` so that every committed path points at the
main checkout. The branch/commit fields still name the lane branch and the
implementation commit that produced them.

## Environment

- Python hive `1.0.15`, started with `uv run --offline hive serve`.
- Go hive `1.0.27-go.1`, built by `go_hive/scripts/embed_ui.sh` (`-tags embed_ui`).
- LLM key read from `~/.hive-go/env` (`BROADTOKEN_API_KEY`); never printed.
- Ports `18798` (Python) and `18799` (Go), inside the reserved `18790–18799` range.
- Each side used a fresh throwaway `HIVE_HOME` under `TMPDIR`; no probe writes to
  the caller's real home, no credentials or user state are read.
- `HIVE_RESOURCE_INTERVAL_S=0.5` on both sides (existing harness behavior for the
  health-resources sample).

## Build

```bash
cd /Users/mac/hive
FRONTEND_DIR=/Users/mac/hive/core/frontend go_hive/scripts/embed_ui.sh
# Go serves a disk dist when one exists; mirror the same build into it so the
# SPA-fallback probe compares identical index bytes (embedded dist is identical).
rsync -a --delete core/frontend/dist/ go_hive/go-hive/frontend/dist/
```

`go_hive/go-hive/internal/server/uiembed/dist` is produced by `embed_ui.sh`; it
was built locally (not copied) for this run.

## Run

```bash
cd /Users/mac/hive
uv run --no-project python3 go_hive/scripts/api_parity.py \
  --port-python 18798 --port-go 18799 \
  --report go_hive/docs/e2e-assets/api-read-full-20261203/REPORT.md \
  --matrix-json go_hive/docs/e2e-assets/api-read-full-20261203/matrix.json
```

The run includes the existing chat-flow and restart scenarios. A full run takes
about one minute (flow 30 s, restart 16 s, extended reads 1 s).

## Route ledger

```bash
uv run --no-project python3 go_hive/scripts/gen_api_read_coverage.py \
  --matrix go_hive/docs/e2e-assets/api-read-full-20261203/matrix.json \
  --out go_hive/docs/e2e-assets/api-read-full-20261203/route-coverage.json
```

`route-coverage.json` classifies every one of the 222 contract routes:

| status | count | meaning |
|---|---|---|
| `probed_pass` | 88 GET | reached by at least one PASS probe |
| `probed_with_registered_gap` | 2 GET | PASS probe exists, but another measured probe on the same shape is a registered gap (never counted as PASS) |
| `verified_equal_not_counted` | 1 GET | previously registered gap measured equal; kept out of PASS by policy |
| `unprobed_non_get` | 131 | POST/PUT/PATCH/DELETE routes; the read matrix is side-effect free and deliberately does not call them (`api_write_matrix.py` owns write/state coverage) |
| `unprobed_read` | 0 | — |

GET coverage: 91/91 contract path shapes have a real probe.

## Result

- Endpoint probes: **176/176 PASS, 0 FAIL** (baseline 122/122; +54 new read rows).
- Chat flow: **PASS** (5/5 checks).
- Registered read gaps: **2** (both the csv_sql description/member difference):
  - `GET /api/queen/{queen}/tools` — same 28 tool names/order; only
    `hive_tools/csv_sql` description differs (Python advertises DuckDB execution,
    Go marks the tool as not ported in this build).
  - `GET /api/sessions/{session}/colony/tools` — Python 53 / Go 52 tools; only
    `csv_sql` is missing for the same DuckDB reason.
- Previously registered, now equal (not counted as PASS): **1**
  (`GET /api/health/resources`, sampled contract shape diff 0).
- Unsupported routes on a fresh home: **0**.

## New probe categories (54 rows)

- 10 absent-session reads: snapshot/stats/events-history (empty page)/
  live_tools/triggers/workers/skill-installs/colony-skills/colony-tools.
- 8 absent-queen reads: overview/profile/llm/persona/soul/skills/tools and a
  missing-queen skill body.
- 3 browser query branches (`status`/`contexts`/`tabs` with `session_id`).
- 3 runtime-log cursor branches (`after=-1`, empty `boot`, and a per-side
  continuation using each side's own boot id + last seq).
- 3 session-history input branches (`limit=1`, `offset=1`, invalid `limit`).
- 3 events-history cursor/param branches (`before_offset=1`,
  invalid `before_index`, `before_offset=0&before_index=0`).
- 2 skill-scope branches (unknown `queen_id`, empty `queen_id`).
- 4 memory path-boundary branches (empty path, parent path, nested parent
  reference, and file/history variants).
- 2 colony data-row branches (`limit=0` no-tracker 404, invalid `limit` 400).
- 1 colony change cursor (`since=-1` initial cursor).
- 3 worker paging branches (`limit=0`, invalid `limit`, invalid `offset`).
- 2 second-skill detail/body probes (second shared skill, derived per run).
- 10 additional HEAD probes on existing read routes.

All probes are GET/HEAD only, send no request body, create no files, and use
fixed inputs or ids derived from the freshly seeded home. Existing assertions,
the write matrix, and the two registered csv_sql gaps are unchanged.
