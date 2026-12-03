# Current-build rich-home migration acceptance — 2026-12-03

**Verdict: PASS.** The current Go build starts on a rich fixture home, upgrades it to
the current layout, exposes the expected read-only API surface, and loses no logical
session, queen, colony, worker, task, prompt, memory, config or credential data.

- Worktree: `/Users/mac/hive`
- Canonical repo: `/Users/mac/hive`
- Branch: `main` (lane `lane/current-rich-migration`, merged at `2771d978d`)
- Baseline: `818b65d15` (`818b65d1514509e30f7596cf29469862f45fcb0f`)
- Scope: current latest only. Older Python layouts and old Go binaries were not run;
  old-version compatibility is out of scope. Go/Python log wording and JSON/SQLite
  byte layout are treated as format-only. The gate is semantic no-loss plus usable
  current read-only APIs, config and credentials.
- Product code changed: **none**. This commit is evidence only.
- Source homes `/Users/mac/.hive` and `/Users/mac/.hive-go` were never modified
  (`preflight.txt` records no files newer than the run start).

## 1. Fixture

The run starts from the repository's `v2-rich` G2 fixture
(`go_hive/scripts/g2_home_fixture.py --version v2-rich`, the same generator used by
`g2-recheck-20261202`). `prepare_home.py` enriches it into the rich home the task asks
for; the fixture is disposable and built at `<scratch>/current-rich-migration-20261203/home`.

| Surface | Value |
|---|---|
| Queens | **13** profiles; 2 fixture queens + 11 profiles copied read-only from `/Users/mac/.hive/queens`; `queen_ops` renamed to live name `queen_operations` |
| Sessions | **8** logical sessions: 3 root queen history, 3 alpha colony-queen sessions, 1 beta colony-queen session, 1 scout worker session |
| Colonies | **2** visible (`alpha`, `beta`) plus `colonies/.migrations` |
| Workers | **1** historical worker (`scout`), with meta, tasks, conversation and workspace; alpha 2 worker profiles, beta 1 |
| Tasks | **3** task documents / 6 rows (growth session 2, operations session 2, scout worker 2) |
| Memories | **6** markdown files across global/queen/colony/worker scopes |
| Prompts | **2** custom prompts (`custom_prompts.json`) |
| Credentials | **2** synthetic Fernet credentials (`demo_api_key`, `demo_oauth`) with the fixed fixture key; no real tokens |
| Config | `configuration.json`, senders, MCP installed registry, trusted repos, root skills |
| Tracker | alpha `leads` 3 / `invoices` 2 / `activity` 2 (user_version 2); beta `contacts` 2 (user_version 0); alpha `colony.db` playbook runs 2 |

The fixture is deliberately v2-format so the current build's startup migration is part
of the run; no old binary or Python implementation was executed. `prepare_home.py`
also gives beta a `worker.json`/worker profile (otherwise `/api/discover` correctly
skips a worker-less directory) and adds a scout worker meta/tasks/conversation so the
worker surface is non-empty.

## 2. Build and serve

| Item | Result |
|---|---|
| Build | `CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go build -trimpath ./cmd/hive` |
| Binary | `<scratch>/hive-current`, 62,189,346 bytes |
| SHA-256 | `e3e5c2ab57ec2e90ff98a884127ae6bfaa39b2abec40c9f948cd554413657b08` |
| Version | `hive 1.0.27-go.1` |
| Go | `go1.26.11 darwin/arm64`, CGO disabled |
| Serve | `HIVE_HOME=<fixture> ./hive-current serve --host 127.0.0.1 --port 18944 --verbose` |
| Health | `200` in 2 s; `{"status":"ok","sessions":0}` |
| Lock | `maintenance/server.lock` present while serving, directory empty after SIGTERM |
| Shutdown | SIGTERM, exit in 2 s, port 18944 free |
| Global 8787 | Untouched (PID 18237 before and after) |

## 3. Read-only API — 76/76 PASS

All requests are GET; no POST/PATCH/DELETE was issued. `api-probes.json` records status,
byte length, body SHA-256 and non-secret shapes/counts. Response bodies are not stored,
and credential endpoints are reduced to ids/key names. Every check returned HTTP 200.

| Surface | Checks | Result | Observed |
|---|---:|---|---|
| Health/startup | 2 | 2/2 | health `ok`, 0 live sessions; startup `ready` |
| Queens | 35 | 35/35 | 13 profile checks + 13 overview checks + 2 roster checks + 7 persona/soul/llm/skills/tools; IDs exactly match the 13 home profiles; removed 0 |
| Colonies | 9 | 9/9 | discover `alpha,beta`; alpha sessions 3, beta sessions 1; worker profiles alpha 2 / beta 1; active session; data tables, change feed, leads rows |
| Sessions | 4 | 4/4 | history 3 root queen sessions; live 0; cold detail readable; growth tasks 2 |
| Tasks | 2 | 2/2 | operations tasks 2; scout worker tasks 2 |
| Config | 10 | 10/10 | llm, models, profile, features, memory, sentinel, rate-limits, provider-library, external-skills, llm-sections |
| Credentials | 4 | 4/4 | 2 metadata-only credentials, 0 unreadable, 0 secret fields; `demo_api_key` key names; 115 specs; oauth status |
| Skills/memories/prompts | 5 | 5/5 | 199 skills, 13 queen scopes, 3 colony scopes; 6 memories; retired memories; 2 prompts |
| Other read-only | 5 | 5/5 | 5 built-in MCP servers, models overview, channels, health resources, janitor report |
| **Total** | **76** | **76/76** | **0 failures; all 200** |

Credential readability was independently checked by decrypting both `.enc` files with
the fixture Fernet key and comparing SHA-256 of the plaintext before and after:
`credential-decrypt-proof.json` shows `equal: true`. No credential value is recorded.

## 4. Before/after logical comparison

`logical_compare.py` extracts layout-independent entities (queen, session, colony,
worker, seed conversation, memory, skill, prompt/config, credential metadata and
ciphertext) and compares semantic digests. JSON is parsed before comparison; SQLite is
compared logically (schema/user_version/rows). Logs and runtime caches are excluded.

| Entity | Before | After | Missing | Added | Changed |
|---|---:|---:|---:|---:|---:|
| Queens | 13 | 13 | 0 | 0 | 0 |
| Sessions | 8 | 8 | 0 | 0 | 0 |
| Colonies | 2 | 2 | 0 | 0 | 0 |
| Workers | 1 | 1 | 0 | 0 | 0 |
| Seed conversations | 2 | 2 | 0 | 0 | 0 |
| Memories | 6 | 6 | 0 | 0 | 0 |
| Skills | 3 | 3 | 0 | 0 | 0 |
| Root config/prompts/senders/MCP | 5 | 5 | 0 | 0 | 0 |
| Credential metadata + ciphertext | 2 | 2 | 0 | 0 | 0 |
| **Semantic changes** | | | **0** | **0** | **0** |

**7 expected layout moves** (all session content identical at the new path):
`aaa11111` and `bbb22222` to `queens/queen_growth/sessions/`; `ccc33333` and
`hhh88888` to `colonies/alpha/queens/queen_growth/sessions/` (their `meta.json`
binds `agent_path` to alpha); `ddd44444` to `queens/queen_operations/sessions/`;
`eee55555` to `colonies/alpha/workers/scout/sessions/`; `ggg77777` to
`colonies/beta/queens/queen_operations/sessions/`.

**Tracker upgrade** (expected current-format step):
alpha user_version `2 -> 3`, beta `0 -> 3`. Both gain the `_tracker_*` change
tables/triggers. Preserved exactly: alpha user tables (`leads` 3, `invoices` 2,
`activity` 2) and beta `contacts` 2, the existing `_tracker_registry`, custom
`_tracker_meta` keys (`crm_link`, `crm_watermark`, `custom_key`), and the existing
change rows (3 alpha / 0 beta). Only `schema_version` moves `2 -> 3` with a fresh
`updated_at`, matching the documented tracker migration.

**Worker binding normalization** (expected, matches Python
`framework/host/tracker_db.py::_patch_worker_configs`): `colonies/alpha/worker.json`
and `colonies/beta/worker.json` replace legacy `input_data` keys
(`colony_data_dir`, `db_path`) with a resolved `binding` object
(`dir`/`name`/`tracker_db`). Every non-`input_data` field is unchanged. The scout
worker config has no legacy input and is unchanged.

Raw file accounting: 119 files/82 dirs before, 149 files/115 dirs after. The **30 net
new files** are one-time markers/runtime material: `.migrated-v3`,
`colonies/.migrations/colony_sessions_v1`, `colonies/.migrations/tracker/tracker.db`,
`logs/hive-server.log`, `mcp_registry/config.json`, and 25 bundled-skill cache files.
No logical entity was removed; the remaining path adds/removes are the 7 moves above.
`worker.json` is the only same-path content change (binding normalization).

## 5. Second start on the now-current home

A second serve on the migrated home (port 18945) re-ran all 76 API checks (76/76) and
the logical comparison: **0 added, 0 removed, 1 modified file** — only
`logs/hive-server.log` (append). File count stayed 149, dirs 115, 0 layout moves. This
confirms the first run's changes are one-time migration work, not ongoing rewrites.

## 6. Targeted tests

`targeted-tests.log`: `go test` passed for `internal/storage`, `internal/tracker`,
`internal/session`, `internal/tasks`, `internal/agents`, `internal/hivehome`, and the
targeted `internal/server/...` packages (storage startup, tasks, prompts, colony
workers, session history, credentials, memories, discovery). No full `make ci` was run;
the main session owns that.

## 7. Observations / residual (non-blocking)

1. `GET /api/sessions/{id}/tasks` sweeps stale `in_progress` tasks to `abandoned`
   (same as Python `framework/server/routes_tasks.py`). The fixture intentionally uses
   `pending`/`completed` so the read-only probe does not trigger that write.
2. `GET /api/sessions/{id}/workers` requires a live session. Cold worker evidence is
   covered by `/api/sessions/scout/tasks`, colony `worker_profiles`, and the logical
   inventory rather than starting a write session.
3. `/api/skills` reports 3 colony scopes (alpha, beta, `.migrations`) while
   `/api/discover` reports the 2 visible colonies; the `.migrations` exposure matches
   the previously accepted behavior.
4. `/api/mcp/servers` lists the 5 built-in tool servers; the fixture
   `mcp_registry/installed.json` (`github`, `notion`) is preserved unchanged.
5. Synthetic fixture data and synthetic Fernet credentials only; macOS arm64 only;
   Windows/Linux real hosts and long-tail real user homes remain unverified.

## 8. Artifacts

| File | Contents |
|---|---|
| `summary.json` | machine summary of counts, verdicts, blockers |
| `COMMANDS.md` | exact commands and observed output |
| `api-probes.json` / `api-probes-run2.json` | 76 checks each, no bodies/secrets |
| `inventory-before/after.json`, `inventory-run2-*` | path/size/mtime/SHA-256 inventory |
| `compare.json` / `compare-run2.json` | logical diff details, tracker and worker upgrades |
| `credential-decrypt-proof.json` | plaintext SHA-256 equality, no values |
| `serve-current.log`, `serve-run2.log`, `targeted-tests.log`, `preflight.txt` | raw logs |
| `prepare_home.py`, `inventory.py`, `logical_compare.py`, `probe_api.py`, `run_acceptance.sh` | reproducible harness |
