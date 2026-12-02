# API read-matrix 91/91 coverage — evidence

> **Update（2026-12-02）**：本页是 122/3 的 lane 快照；随后 `lane/health-sampled` 修复 health/resources 采样态，当前为 **122/122 PASS、2 条登记缺口**（queen/colony `csv_sql`），以 `go_hive/API_PARITY_REPORT.md` 为准。

- Lane: `lane/api-coverage-91` (product baseline `f6429aca0`)
- Date: 2026-12-02
- Scope: `go_hive/scripts/api_parity.py` + this evidence package. No product
  code changed.
- Result: **122/122 endpoint PASS**, flow **PASS** (5/5), restart scenario
  PASS, **3 registered read gaps**, **0 unsupported reads**, contract GET
  coverage **91/91 path shapes**.
- Coverage semantics: a shape counts as covered when a real probe reached both
  sides. A registered gap is measured but is **not** counted as PASS; PASS is
  the 122/122 endpoint matrix.

## Old → new

| Metric | Baseline | This lane |
|---|---|---|
| Endpoint probes | 119 | 122 |
| PASS | 119/119 | 122/122 |
| Contract GET path shapes covered | 84/91 | **91/91** |
| Registered read gaps | 1 | 3 |
| Previously registered gaps now equal | 5 | 0 |
| Fresh-home unsupported | 0 | 0 |

The 7 missing shapes were:

1. `/api/browser/status` — moved from closed-gap evidence into the PASS matrix
   with field-level checks (`bridge`, `connected`, `connections`,
   `extension_version`, `last_pong_age_ms`, `health`; `uptime_ms` only
   type-checked because it is a process clock).
2. `/api/sessions/{session}/colony/skills` — PASS matrix; asserts count,
   name-set, and order (the per-home `base_dir`/`location` paths are not a
   parity signal).
3. `/api/sessions/{session}/workers/{worker_id}/reap-timeline` — PASS matrix;
   missing worker is 404 + matching error envelope on both sides.
4. `<spa>` — the `/api/org-chart` fallback probe now maps to the SPA
   catch-all shape and asserts 200 + HTML + byte-identical `index.html`.
5. `/api/queen/{queen}/tools` — registered gap: catalog members/order and all
   stable sets match; the only value difference is the `csv_sql` description
   (Python advertises DuckDB SQL, Go marks it unavailable in this build).
6. `/api/health/resources` — registered gap: after both sides record a
   sample, Go returns null `system` fields and an empty `context`, while
   Python returns psutil `system`/`context` values and flattened history
   fields (11 shape differences). Confirmed outside the harness with a
   standalone `hive-embed serve` (`available=true`, `system` all null,
   `context={}`), so this is not a harness artifact.
7. `/api/sessions/{session}/colony/tools` — registered gap: Python 53 tools /
   Go 52; the only missing member is `csv_sql` (same DuckDB root cause as
   the queen tool description).

## Build

`go:embed` cannot reference `core/frontend/dist`, so the dashboard is staged
read-only from the primary checkout and the Go binary is rebuilt with
`embed_ui`. Python serves the same staged dist, which makes the SPA fallback
probe representative.

```bash
cd /Users/mac/hive/.wt/lane-api-coverage-91
mkdir -p core/frontend
cp -R /Users/mac/hive/core/frontend/dist core/frontend/dist
rm -rf go_hive/go-hive/internal/server/uiembed/dist
mkdir -p go_hive/go-hive/internal/server/uiembed/dist
cp -R core/frontend/dist/. go_hive/go-hive/internal/server/uiembed/dist/
diff -r core/frontend/dist go_hive/go-hive/internal/server/uiembed/dist

cd go_hive/go-hive
CGO_ENABLED=0 go build -trimpath -tags embed_ui -o dist/hive-embed ./cmd/hive
./dist/hive-embed --version   # hive 1.0.27-go.1
```

## Run

```bash
cd /Users/mac/hive/.wt/lane-api-coverage-91
uv run --no-project python3 go_hive/scripts/api_parity.py --no-build --sse-seconds 15
```

The harness starts both servers against throwaway `HIVE_HOME` directories,
runs the real chat turn and SSE comparison, then the restart/stale-session
scenario. It exits 0 on this run. A 15 s SSE window is used (the harness's
documented option): one 10 s run missed Python's `session_title_updated` title
event under load and reported it as a Go-only extra, while the identical
product code passed at 15 s and in an earlier 10 s run. This is an observation
window flake, not a registered API gap.

Determinism controls added to the harness:

- `HIVE_RESOURCE_INTERVAL_S=0.5` is set for both server processes so
  `/api/health/resources` reaches its sampled contract quickly; the gap probe
  still polls until both sides report `available=true` (30 s bound) before
  comparing.
- SPA fallback requires a built dashboard on both sides
  (`core/frontend/dist` for Python, staged `uiembed/dist` for Go); without it
  the probe correctly reports a status diff instead of a false PASS.

## Registered read gaps (measured, not PASS)

| Endpoint | Status | Observed | Root cause |
|---|---|---|---|
| `GET /api/queen/{queen}/tools` | 200/200 | 28/28 tools; description diff `hive_tools/csv_sql` | `csv_sql` execution is not ported (DuckDB); Go description says so, Python advertises it |
| `GET /api/health/resources` | 200/200 | 11 sampled-state shape diffs: 4 fields only Python (`context.*`), 7 type mismatches (`system.*`, `history[0].*`) | Go's macOS system-memory sample is null and `context` is always `{}`; Python returns psutil values |
| `GET /api/sessions/{session}/colony/tools` | 200/200 | Python 53 / Go 52; only Python `csv_sql` | Same `csv_sql`/DuckDB gap, projected through the queen runtime catalog |

No route was forced to PASS to hide a difference, and no synthetic fixture was
invented for the three gaps.

## Provenance

- Product code under test: `f6429aca0` (unchanged; the lane edits only the
  parity harness and this evidence package).
- Harness code that produced `REPORT.md`: the tree committed in
  `3a6e54d8e`. The report's embedded `分支 / 提交` line reads `ab12d36d3`
  because the harness snapshots HEAD before the final evidence commit; the
  harness bytes at run time match `3a6e54d8e`, and product code is unchanged.
- Generated report: `go_hive/API_PARITY_REPORT.md`, copied to `REPORT.md`
  beside this file.
- Endpoint matrix: 122/122 PASS; flow 5/5; registered gaps 3; unsupported 0;
  contract GET coverage 91/91.
