# Current-latest HIVE_HOME migration acceptance — 2026-12-03

**Verdict: PASS** — current Go build starts on the frozen current-format Python home copy,
all 41 read-only API checks pass, and the before/after semantic inventory has **0 removed**,
**0 semantic changes** and **0 unexpected blockers**.

- Worktree: `/Users/mac/hive`
- Branch: `main` (lane `lane/current-migration`, merged at `2f670d5cc`)
- Baseline: `5c692ba1016b90137811b4d07fc40d1bb0ddd94c`
- Scope: **current latest only**. Older Python layouts and previous Go release binaries are
  out of scope, per the task. Go/Python log wording and byte-level formatting differences are
  allowed; the gate is semantic no-loss plus usable read-only APIs.
- Source home: `/Users/mac/.hive` (read-only source, never modified).
- Fixture: frozen copy at `<scratch>/current-migration-20261203/hive-home`.

## 1. Build and serve

| Item | Result |
|---|---|
| Build command | `CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go build -trimpath ./cmd/hive` |
| Build exit | 0 (2.78 s; warm module/build cache) |
| Binary | `<scratch>/hive-current`, 62,189,346 bytes |
| SHA-256 | `42b8701dc90f73c465214306e55c2e5bf9ab5358c99ca5702e18f763cd9a1bf1` |
| `hive --version` | `hive 1.0.27-go.1` |
| Go | `go1.26.11 darwin/arm64`, `CGO_ENABLED=0` |
| Serve | `HIVE_HOME=<fixture> ./hive-current serve --host 127.0.0.1 --port 18932 --verbose` |
| Health | `200` in 1 s; `{"status":"ok","sessions":0}` |
| Shutdown | SIGTERM, exit in 2 s; port 18932 free |
| Lock | `maintenance/server.lock` present while serving, absent after exit |
| Global 8787 | untouched |

The previous interrupted child's Go server was checked before starting: PID 16826,
port 18920, cwd and `HIVE_HOME` pointing at this fixture. It was outside the allowed
18930–18939 range, so it was stopped with SIGTERM; port 18920 was verified free.
Its run had already been shown to change only `logs/hive-server.log` (see
`compare-stale.json` and `inventory-copy-after-stale.json.gz`).

## 2. Home semantics

| Fact | Value |
|---|---|
| Files / directories | 8,423 / 4,429 at copy time (2,310,461 bytes) |
| Copy fidelity | source-before vs copy-before: **0 added / 0 removed / 0 modified** |
| Queens | 13 directory profiles; 13 `profile.yaml` |
| Queen session dirs | 0 |
| Colonies | only `colonies/.migrations`; 0 visible user colonies |
| Colony marker | `colonies/.migrations/colony_sessions_v1` present |
| Tracker DB | `colonies/.migrations/tracker/tracker.db`, schema user_version 3, tables `_tracker_changes`(0), `_tracker_meta`(1), `_tracker_registry`(0) |
| `_misc` session dirs | 2,155 (reminder state only; not queen sessions) |
| Credentials metadata | version 2.0, 0 credentials, 0 unreadable; `secrets/credential_key` present |
| `configuration.json` | absent; config endpoints served defaults |
| Migration markers | `.migrated-v2` present; `.migrated-v3` absent; `colony_sessions_v1` present |

`.migrated-v3` is correctly absent: Python's `needs_migration()` (and the Go port) only
migrates when v2-exclusive artifacts exist (`agents/queens` or
`colonies/*/data/tracker.db`). This home has neither, so it is already in the current
layout; a fresh current-layout install gets no v3 marker by design.

## 3. Read-only API smoke — 41/41 PASS

All checks below returned HTTP 200. `api-probes.json` records status, byte length,
body SHA-256 and non-secret shapes/counts; response bodies are not persisted.

| Surface | Checks | Result | Observed |
|---|---:|---|---|
| Health / startup | 3 | 3/3 | health `ok`, 0 sessions; startup `ready=true`, stage `Server ready`; resources 200 |
| Queens | 9 | 9/9 | 13 profiles, IDs exactly match the 13 home dirs; profile/persona/soul/llm/skills/tools/overview 200; overview session count 0; removed 0 |
| Colonies | 5 | 5/5 | `discover {}` (0 visible colonies, matching home); tools-index 0; `.migrations` sessions 0, active-session null, data tables endpoint 200 |
| Sessions | 2 | 2/2 | live 0, history 0 (home has 0 queen session dirs) |
| Config | 10 | 10/10 | llm, models, profile, features, memory, sentinel, rate-limits, provider-library, external-skills, llm-sections all 200 JSON |
| Credentials | 3 | 3/3 | list 0 (matches metadata index), unreadable 0; specs 115; oauth-status 200 |
| Skills | 2 | 2/2 | 195 skills, 13 queens, scopes match home queens |
| Other read-only | 7 | 7/7 | models overview (11 providers), mcp servers (5), memories, retired memories, prompts, channels, janitor report |
| **Total** | **41** | **41/41** | **0 failures** |

No credential values, tokens, or response bodies are in the committed artifacts.

## 4. Before/after semantic inventory

`inventory.py` records path, kind, mode, size, mtime and SHA-256 (never file contents).
`semantic_compare.py` ignores logs, accepts parsed-JSON equality as format-only, and
compares SQLite logically (schema, user_version, row counts, row hashes).

Pristine Python copy → after current-build run:

| Metric | Value |
|---|---:|
| Files before / after | 8,423 / 8,425 |
| Directories before / after | 4,429 / 4,429 |
| Added | 2 |
| Removed | 0 |
| Modified | 1 |
| Modified, ignored log | 1 (`logs/hive-server.log` append only) |
| Format-only / DB-logical-equal | 0 / 0 |
| **Semantic changes** | **0** |
| **Verdict** | **PASS** |

Added files:
- `colonies/.migrations/tracker/tracker.db-wal` — 0 bytes
- `colonies/.migrations/tracker/tracker.db-shm` — 32,768 bytes

`tracker.db` itself is byte-identical before and after
(`905ac831a3846d1ac610e3e60406f021f8712bc3d083ad5ea13491ad4b4583ae`, 28,672 bytes),
logically unchanged (schema 3; same three tables and row counts). No original file was
removed or modified outside the ignored server log. A second serve start left the two
sidecars byte-identical (mtime-only diff), confirming they are stable SQLite WAL/SHM
runtime artifacts, not migration rewrites.

## 5. Observations (non-blocking)

1. **`.migrations` appears as a colony in skill scopes.** `/api/skills` and
   `/api/skills/scopes` report 1 colony (`.migrations`), while `/api/discover` correctly
   returns `{}`. Python's `routes_skills.py` enumerates every directory without a dot
   filter, so this is reference behavior, not a migration regression. No data is lost.
2. **SQLite sidecars remain after shutdown.** Empty `tracker.db-wal` and a 32 KiB
   `tracker.db-shm` remain beside an unchanged `tracker.db`. No API/config/tool impact;
   a subsequent start left them byte-identical.
3. **Frozen-fixture drift.** After the copy, live processes added 8 runtime files to
   `/Users/mac/.hive` (`_misc/session_20261203_093451_*` and three
   `cache/worker-tool-results/65755-*` reports). No pre-existing file changed or was
   removed. The acceptance therefore uses the frozen copy whose fidelity to the source at
   copy time is proven in `compare-source-copy-before.json`.
4. **Skill-name warnings.** Two `/Users/mac/.agents/skills` warnings
   (`industry-quick-scan`, `nuwa-skill`) are external skill-directory configuration
   warnings; they were also present in the interrupted child's log. They do not affect
   the home or the 195-skill catalog.
5. **Build flavor.** The acceptance binary is the plain API build (no `embed_ui` tag);
   dashboard UI rendering is outside this API/migration scope.

**Blockers: none.** No implementation change was needed.

## 6. Evidence map

| Artifact | Contents |
|---|---|
| `build.json`, `build-info.txt` | build command, version, SHA-256, Go module info |
| `preflight.txt` | prior PID/port/log check, fixture facts, run facts |
| `inventory-source-before.json.gz` | source `/Users/mac/.hive` at copy time |
| `inventory-copy-before.json.gz` | pristine fixture before any Go run |
| `inventory-copy-after-stale.json.gz` | fixture after interrupted child's serve |
| `inventory-before-run2.json.gz` | fixture immediately before the acceptance run |
| `inventory-after-run.json.gz` | fixture after the acceptance run |
| `compare-source-copy-before.json` | 0/0/0 copy fidelity |
| `compare-stale.json` | interrupted child: log-only delta |
| `compare-pristine.json` | pristine → after: 2 additions, log-only modification, 0 semantic changes |
| `compare-run.json` | incremental acceptance run: log-only modification, sidecars mtime-only |
| `api-probes.json` | 41 checks, statuses, body SHA-256, counts; no bodies |
| `health-current.json` | acceptance health response |
| `serve-current.log` | 42 access lines, all 200; startup/shutdown log |
| `inventory.py`, `compare_inventory.py`, `probe_api.py`, `semantic_compare.py` | reproducible runner |

Reproduction commands are in `COMMANDS.md`.
