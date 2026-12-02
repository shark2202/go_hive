# SSE frame golden — 2026-12-02

This directory is the dated, reproducible evidence artifact for the Python-vs-Go
session SSE frame golden lane. It captures one deterministic session flow from
both implementations and records, at frame level:

- event name (`event:` field) and frame order per stream (`live`, `replay`,
  `history`, `stop` tail);
- canonical JSON shape: envelope fields, data-key presence, JSON types, and
  enum/value equality after volatile leaves are masked;
- the registered lifecycle extensions that are allowed to differ, with their
  registry classification and reason;
- any unregistered extra frame or missing frame;
- keepalive/comment behaviour during a deliberate idle window.

Start with [`REPORT.md`](REPORT.md). The machine-readable evidence is:

| File | Purpose |
|---|---|
| `captures/capture-reference.json` | Python frames, comments, offsets, history |
| `captures/capture-target.json` | Go frames, comments, offsets, history |
| `golden/{reference,target}/{live,replay,history,stop}.json` | canonical frame golden |
| `golden/diff.json` | authoritative frame/order/assertion diff after registered transforms |
| `classification.json` | registered vs unregistered vs missing frame classification |
| `heartbeat.json` | keepalive text, cadence, idle-window frame silence |
| `manifest.json` | versions, commit, capture hashes, commands, verdicts |
| `probe.log` | dual-server probe transcript |
| `captures/diff.json`, `captures/summary.txt` | probe's raw payload matrix (pre-canonicalisation; the Go-only envelope appears as extra there) |

## Reproduction

From the repository root:

```bash
uv run --offline python go_hive/scripts/sse_golden_20261202.py --refresh
uv run --offline python go_hive/scripts/sse_golden_20261202.py --check
```

`--refresh` builds the API-only Go binary (`CGO_ENABLED=0 go build -trimpath
-o dist/hive-sse-parity ./cmd/hive`), starts both servers on free `127.0.0.1`
ports with throwaway `HIVE_HOME` directories, drives the fixed stub-LLM
scenario, and rewrites this directory. `--check` re-canonicalises the committed
captures offline and fails on golden drift, an unregistered frame, a missing
frame, a payload mismatch, or a keepalive regression. The probe is not part of
`make ci`; it never reaches the network beyond localhost.

The dashboard embed is not staged for this lane: the probe exercises API/SSE
routes only. `internal/server/uiembed/dist` is absent in this worktree and the
Go binary is built without the `embed_ui` tag; that does not change any byte on
the captured routes.
