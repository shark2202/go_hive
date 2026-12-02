# P0 differential cases — execution report

- Worktree: `/Users/mac/hive/.wt/lane-p0-cases` · branch `lane/p0-cases` · starting baseline `66f5251f1` · evidence at implementation commit `1fd69f653`
- Catalogue: `go_hive/docs/p0-differential-cases-20261129.json` (34 cases: events 22 · env 6 · config 6)
- Runner: `go_hive/scripts/run_p0_cases.py` · machine matrix: `matrix.json` · commands: `COMMANDS.md`
- Run: 2026-12-03T02:22:58+0800 · 38.7 s · throwaway `HIVE_HOME` per case

## 1. Verdict

| Metric | Count |
| --- | --- |
| Cases in catalogue | 34 |
| Executed (runner reached a verdict) | 34 / 34 |
| PASS | 24 |
| FAIL | 0 |
| BLOCKED | 0 |
| NOT_APPLICABLE (static/decision, no runtime surface) | 10 |
| Go test/subtest runs (`=== RUN`) | 212 |
| Static assertions executed | 41 |
| Gates | 3 / 3 PASS |

`PASS` means the executed check met the case acceptance or a machine-verified registered disposition. `NOT_APPLICABLE` means the case has no product runtime surface on the Go side (graph-era path, dead constant, reference-unreachable branch, or registered frontend no-op); the runner still re-derived that disposition from source.

## 2. Coverage by group

| Group | PASS | NOT_APPLICABLE | FAIL | BLOCKED |
| --- | --- | --- | --- | --- |
| events | 12 | 10 | 0 | 0 |
| env | 6 | 0 | 0 | 0 |
| config | 6 | 0 | 0 | 0 |

Check kinds used: unit 19 · e2e 6 · static 8 · decision 1. No case required a real provider, credential, or destructive action, so `BLOCKED = 0`.

## 3. What changed

### 3.1 Catalogue corrections (all evidence-backed)

| Case | Before | After | Evidence |
| --- | --- | --- | --- |
| EVT-007 `skill_install_requested` | `port_required` | `already_emitted` | `internal/skills/agent_tools.go:362` publishes after `AddRequest`; `TestWriteSkillToolGlobalScopePublishesInstallRequested` + two negative tests pass |
| EVT-009 `tools_config_changed` | `port_required` | `already_emitted` | `internal/server/tools_config_changed.go:27` publishes on the global bus; four PATCH/DELETE/wiring tests pass |
| EVT-012 `worker_colony_loaded` | `port_required` | `already_emitted` | `internal/server/worker_colony_loaded.go:26` publishes after a successful bind; success/failure tests pass |
| EVT-004 `credentials_required` | `port_required` | `no_gap` | Python publish branch is unreachable: `_preflight_credentials` has no `raise`, guards both risky calls with `except Exception`, and the sole call site catches `CredentialError`; Go has no emitter by design |

The static checker went from 3 warnings (stale `port_required` rows) to 0 errors / 0 warnings; every `check.command` now names an executable test or the runner.

### 3.2 Tests and harness added

- `go_hive/scripts/run_p0_cases.py`: executable 34-case matrix with per-case logs, three gates, static producer/reachability proofs, and `--only` / `--json` / `--print-commands` modes.
- `go_hive/scripts/tests/test_p0_case_evidence.py`: 8 tests that re-derive emitter presence, dead constants, graph-era Python-only paths, EVT-004 unreachability, frontend dispositions, and runner coverage.
- `internal/cli.TestSentinelSetupPublishesToolCatalogRefreshed`: pins the second `tool_catalog_refreshed` trigger value (`sentinel_setup`) that EVT-008 requires; the credential save/delete triggers were already covered.
- `go_hive/contracts/env-vars.json`: regenerated (one `mentions` count). This removes the pre-existing `check_env_config_contract.py --check` staleness; no product code changed.

### 3.3 Env dispositions (all six executed)

| Case | Status | Executed evidence | Residual |
| --- | --- | --- | --- |
| ENV-001 `HIVE_BRIDGE_PORT` | PASS | `pyenv.Int` + 3 site tests (`colony`, `server`, `routesapp`) | registered `per_site_defaults`: Python 9229/14829 and raises on garbage; Go probes 14829+1 with legacy 9230 |
| ENV-002 `HIVE_DESKTOP_MODE` | PASS | credentials gate test + `envcontract` registration test | registered `dead_python_constant`: only live gate is `== "1"` on both sides |
| ENV-003 `HIVE_MAX_ITER` | PASS | `pyenv.DigitsInt` vectors + queen cap tests | registered `go_only_effect`: Python read is shadowed by profile `max_iterations`; Go cap is intentional |
| ENV-004 `HIVE_SPLIT_WORKER_EVENTS` | PASS | allow-list + resolver tests | aligned (no trim) |
| ENV-005 `HIVE_STORAGE_PATH` | PASS | image/scrape/browsercli/attach-file tests | aligned (verbatim value) |
| ENV-006 `HIVE_PAST_RECALL_TIMEOUT` | PASS | memory + agentloop + wait-for duration tests | registered `reliability_fallback`: empty/garbage Python raises, Go falls back to 3s |

`check_env_config_contract.py --check` passes and re-verifies all six residual `kind`s against source.

### 3.4 Config dispositions (all six executed)

- CFG-001..004: Go-only MCP keys; defaults/gate, namespace, timeout precedence, server shapes/precedence/removal all exercised by `internal/cli` + `internal/tools` tests.
- CFG-005: automatic entry-point discovery exercised by the full `internal/channels` discovery suite; process-boundary and configured-only states remain registered Go extensions.
- CFG-006: `TestConfigWritesPreserveChannelsAndCreatedAt` (server writer) and `TestBenchmarkConfigWritePreservesCreatedAt` (CLI writer) pass; `created_at` remains write-only.

## 4. New gaps, blockers, residuals

- **New product gaps: 0.** No product behavior was changed; the only code additions are tests/harness.
- **Catalogue false gaps closed: 4** (EVT-004, EVT-007, EVT-009, EVT-012).
- **Frontend execution gap (residual, not product):** `frontend/node_modules` is absent, so EVT-021/EVT-022 frontend checks are static (handler presence/absence). Both backend paths are executed and pass.
- **Real provider/credential e2e (not required):** no case acceptance criterion needs a live LLM/provider or credential; the runs are hermetic. This remains a scope boundary for future UI-level probes, not a FAIL.
- **Registered differences unchanged:** four env `parse_differs` and the CFG-005 `go_partial` residual remain registered with reasons/tests; see `contracts/env-vars.json`, `contracts/config-support-ledger.json`, `docs/env-parse-differential-20261202.md`.
- **EVT-020 upstream doc drift:** `triggers.py` claims `MISSED_TRIGGERS` is emitted; `session_manager.py` silently skips missed triggers and no producer exists on either side. Recorded as `NOT_APPLICABLE`; registered under P2-EVT.

## 5. Reproduction and raw evidence

```bash
cd /Users/mac/hive/.wt/lane-p0-cases
uv run --no-project python3 go_hive/scripts/check_p0_cases.py --scan-events --json
uv run --no-project python3 go_hive/scripts/run_p0_cases.py
```

- `COMMANDS.md` — every per-case command and gate command.
- `matrix.json` — status, classification, acceptance, per-command evidence, log path, residual.
- `logs/00-catalog-checker-baseline.log` — pre-correction baseline at `66f5251f1` (3 warnings).
- `logs/00-catalog-checker.log`, `logs/01-static-evidence-tests.log`, `logs/02-env-contract.log` — post-correction gates.
- `logs/<CASE>.log` — raw `go test -v` / static-check output per case.
- `run-all.stdout.log` — stdout of the full run.

## Appendix — per-case matrix

| Case | Subject | Classification | Kind | Status | Evidence (log) |
| --- | --- | --- | --- | --- | --- |
| EVT-001 | context_compaction_started | already_emitted | unit | PASS | exit=0, tests_run=9<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-001.log` |
| EVT-002 | credential_provider_connected | already_emitted | unit | PASS | exit=0, tests_run=3<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-002.log` |
| EVT-003 | credential_provider_disconnected | already_emitted | unit | PASS | exit=0, tests_run=3<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-003.log` |
| EVT-004 | credentials_required | no_gap | static | NOT_APPLICABLE | static: Python branch unreachable: _preflight_credentials has no raise, its two risky calls are guarded by except Exception, and the sole call site catches CredentialError; Go publishes EventCredentialsRequired at none |
| EVT-005 | crm_changed | already_emitted | e2e | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-005.log` |
| EVT-006 | session_snapshot | already_emitted | e2e | PASS | exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-006.log` |
| EVT-007 | skill_install_requested | already_emitted | unit | PASS | exit=0, tests_run=3<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-007.log` |
| EVT-008 | tool_catalog_refreshed | already_emitted | unit | PASS | exit=0, tests_run=3; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-008.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-008-2.log` |
| EVT-009 | tools_config_changed | already_emitted | e2e | PASS | exit=0, tests_run=4<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-009.log` |
| EVT-010 | trigger_available | already_emitted | unit | PASS | exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-010.log` |
| EVT-011 | trigger_removed | already_emitted | unit | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-011.log` |
| EVT-012 | worker_colony_loaded | already_emitted | e2e | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-012.log` |
| EVT-013 | execution_resurrected | out_of_scope | static | NOT_APPLICABLE | static: both constants resolve to 'execution_resurrected'; Go emitter for EventExecutionResurrected: none; Python producer for EXECUTION_RESURRECTED: ['core/framework/host/execution_manager.py:774'] |
| EVT-014 | stream_started | out_of_scope | static | NOT_APPLICABLE | static: both constants resolve to 'stream_started'; Go emitter for EventStreamStarted: none; Python producer for STREAM_STARTED: ['core/framework/host/execution_manager.py:302'] |
| EVT-015 | stream_stopped | out_of_scope | static | NOT_APPLICABLE | static: both constants resolve to 'stream_stopped'; Go emitter for EventStreamStopped: none; Python producer for STREAM_STOPPED: ['core/framework/host/execution_manager.py:447'] |
| EVT-016 | goal_achieved | no_gap | static | NOT_APPLICABLE | static: both constants resolve to 'goal_achieved'; Go emitter for EventGoalAchieved: none; Python producer for GOAL_ACHIEVED: none |
| EVT-017 | state_conflict | no_gap | static | NOT_APPLICABLE | static: both constants resolve to 'state_conflict'; Go emitter for EventStateConflict: none; Python producer for STATE_CONFLICT: none |
| EVT-018 | task_list_reattach_mismatch | no_gap | static | NOT_APPLICABLE | static: both constants resolve to 'task_list_reattach_mismatch'; Go emitter for EventTaskListReattachMismatch: none; Python producer for TASK_LIST_REATTACH_MISMATCH: none |
| EVT-019 | task_list_reset | no_gap | static | NOT_APPLICABLE | static: both constants resolve to 'task_list_reset'; Go emitter for EventTaskListReset: none; Python producer for TASK_LIST_RESET: none |
| EVT-020 | missed_triggers | no_gap | decision | NOT_APPLICABLE | static: both constants resolve to 'missed_triggers'; Go emitter for EventMissedTriggers: none; no producer either side; session_manager.py silently skips missed triggers and logs (docstring in triggers.py still claims an event, upstream doc drift) |
| EVT-021 | payment_required | no_gap | unit | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-021.log` |
| EVT-022 | tool_call_replay_detected | frontend_gap | e2e | NOT_APPLICABLE | exit=0, tests_run=1; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-022.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/EVT-022-2.log` |
| ENV-001 | HIVE_BRIDGE_PORT | parse_differs | unit | PASS | exit=0, tests_run=25; exit=0, tests_run=1; exit=0, tests_run=11; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-001.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-001-2.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-001-3.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-001-4.log` |
| ENV-002 | HIVE_DESKTOP_MODE | parse_differs | unit | PASS | exit=0, tests_run=1; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-002.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-002-2.log` |
| ENV-003 | HIVE_MAX_ITER | parse_differs | unit | PASS | exit=0, tests_run=19; exit=0, tests_run=1; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-003.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-003-2.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-003-3.log` |
| ENV-004 | HIVE_SPLIT_WORKER_EVENTS | parse_differs | unit | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-004.log` |
| ENV-005 | HIVE_STORAGE_PATH | parse_differs | unit | PASS | exit=0, tests_run=27; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-005.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-005-2.log` |
| ENV-006 | HIVE_PAST_RECALL_TIMEOUT | parse_differs | unit | PASS | exit=0, tests_run=31; exit=0, tests_run=26<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-006.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/ENV-006-2.log` |
| CFG-001 | mcp.enabled | go_only_extension | unit | PASS | exit=0, tests_run=1; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-001.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-001-2.log` |
| CFG-002 | mcp.namespace | go_only_extension | unit | PASS | exit=0, tests_run=2<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-002.log` |
| CFG-003 | mcp.timeout_seconds | go_only_extension | unit | PASS | exit=0, tests_run=8<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-003.log` |
| CFG-004 | mcp.servers | go_only_extension | unit | PASS | exit=0, tests_run=3<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-004.log` |
| CFG-005 | channels.<name>.enabled | go_partial | e2e | PASS | exit=0, tests_run=9<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-005.log` |
| CFG-006 | created_at | no_gap | unit | PASS | exit=0, tests_run=1; exit=0, tests_run=1<br>`go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-006.log`, `go_hive/docs/e2e-assets/p0-cases-20261203/logs/CFG-006-2.log` |

