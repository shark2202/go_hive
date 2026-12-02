# API read-matrix expansion — evidence

> **Superseded（2026-12-02）**：本页是 `lane/api-read-expand` 的历史快照（119/119、2 条登记缺口、契约 GET 84/91）。后续更严格探针为 **122/122 PASS、契约 GET 91/91、2 条登记缺口**（queen/colony `csv_sql`；health/resources 采样态已由 `lane/health-sampled` 修复），见 `api-parity-91-coverage-20261202/REPORT.md` 与当前 `go_hive/API_PARITY_REPORT.md`。

- Lane: `lane/api-read-expand` (baseline `0e4ada6d3`)
- Date: 2026-12-02
- Result: **119/119 PASS**, flow **PASS**, 2 registered read gaps, 4 previously
  registered gaps measured equal, **0 unsupported reads**.
- Contract GET coverage: **84/91** path shapes (remaining shapes are the 5
  registered/closed gap probes plus the SPA catch-all).

## Build

Go binary (fresh, `-tags embed_ui`; the Python checkout needs a built
`core/frontend/dist` so both sides serve the same SPA fallback for unregistered
`/api/*` paths):

```bash
cd go_hive/go-hive
CGO_ENABLED=0 go build -trimpath -tags embed_ui -o dist/hive-embed ./cmd/hive
./dist/hive-embed --version   # hive 1.0.27-go.1
```

## Run

```bash
uv run python go_hive/scripts/api_parity.py --skip-restart
```

Both servers are started by the harness against throwaway `HIVE_HOME`
directories; the run includes the real chat-turn flow and SSE comparison.

## Old → new

| Metric | Before | After |
|---|---|---|
| Endpoint probes | 90 | 119 |
| PASS | 90/90 | 119/119 |
| Contract GET shapes covered | 80/91 | 84/91 |
| Registered read gaps | 2 | 2 (unchanged) |
| Previously registered gaps now equal | 4 | 4 |
| Fresh-home unsupported | 2 | 0 (converted to real SSE probes) |

## Added probes (29)

- Runtime log reads: `/api/runtime-logs` plus boot-mismatch and invalid-cursor
  branches.
- Event history pagination/cursor: `limit=5`, `limit=0`, `limit=99999`,
  `limit=notanint`, `before_offset=0`, `before_offset=0&before_index=1`.
- Memory path boundaries: `GET /api/memories/history?path=…` (missing and
  nested-missing) and `GET /api/memories/file?path=…` (traversal 400,
  nested-missing 404).
- Colony data changes: incremental `since=1` and invalid `since` 400.
- Session worker list pagination: `limit=1`, `offset=999`.
- Skill scopes queen filter: `?queen_id=<queen>`.
- Claude Code transcript 404 for a missing conversation.
- SSE handshakes: `/api/events/global`, `/api/browser/status/stream`.
- HTTP HEAD sampling for 11 core read routes.

## Remaining read gaps (registered, not PASS)

| Endpoint | Observed | Reason |
|---|---|---|
| `GET /api/queen/{queen}/tools` | shape diff 39 | Go MCP tool catalog is wider and wraps `input_schema` params with `anyOf`/`default`; needs a tool-mirror change, not a route fix |
| `GET /api/sessions/{session}/colony/tools` | Python 53 / Go 0 | Go session tool registry has 163 tools (credential-gated integrations); Python queen runtime loads 53 local tools; catalog/credential gating port |

No new actual gaps were discovered: all 29 new probes measured equal on both
sides. The two static SPA-fallback probes (`/api/models`, `/api/org-chart`)
initially diffed 404 vs 200 only because the Python checkout had no built
frontend while the Go binary embedded one; staging `core/frontend/dist` (both
sides then return the SPA shell) makes the comparison representative and both
pass without changing the assertion.
