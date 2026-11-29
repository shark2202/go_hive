# Python-only and live-uncaptured tool availability (lane-tools-p0)

Status: **complete for the 13 Python-only names + the 7 names the freeze
report's live registry did not capture.** One production correction; no new
model tool was added.

- Scope: `contracts/tool-definitions.json` (`python_only=13`) plus the seven
  names in `statistics.live_recheck.live_missing`. The union is 14 distinct
  names because `ask_user` appears only in the second list.
- Reference: Python `hive` 1.0.15 in `/Users/mac/hive`. The lifecycle sources
  still match the sha256 values frozen by round 9
  (`docs/e2e-assets/schema-residuals/python-runtime-tools.json`).
- Target: `lane/tools-p0`, base `5b9ecd9a5`, default flat chat surface.
- Machine-readable copy: `docs/tool-p0-classification.json`.

## Verdicts

| # | Tool | Verdict | Python anchor | Go anchor | Evidence |
|---|---|---|---|---|---|
| 1 | `ask_user` | **ported** (synthetic, request-build) | `core/framework/agent_loop/internals/synthetic_tools.py:144`, `agent_loop.py:1588` | `internal/agentloop/synthetic_tools.go:105,223`, `internal/server/chat_runtime_colony.go:140` | `TestChatRuntimeAskUserParksForInput`, `TestAskUserTurnEndsAtTheToolBatchWithoutAnotherModelCall` |
| 2 | `collect_result` | **ported** (synthetic background registry) | `synthetic_tools.py:203`, `agent_loop.py:1586` | `internal/agentloop/synthetic_tools.go:278`, `background_tools.go:120,291` | `TestCollectResultReturnsTheRealResultExactlyOnce`, `TestBackgroundToolsAdvertiseCollectResultThroughTheTurn` |
| 3 | `credentials` | **ported** (flat standalone + chat intercept) | `core/framework/agent_loop/internals/credential_tool.py:132`, `agent_loop.py:1592` | `internal/tools/credentials_tool.go:35,368`, `internal/server/chat_runtime.go:1332`, `chat_credentials_tool.go:28` | `TestChatCredentialsToolInterceptsBeforeCatalogue`, `TestChatCredentialsCollectParksSecureForm` |
| 4 | `csv_sql` | **out_of_scope** (upstream catalog row, default-disabled) | `tools/src/aden_tools/tools/csv_tool/csv_tool.py:245`; `tool-definitions.json` `layer_detail.mcp_catalog.enabled=false` | `internal/cli/toolcatalog/library.go:202`, `internal/tools/integrations/spreadsheet_aliases.go:17` | `TestSpreadsheetSQLNamesStayUnsupported` |
| 5 | `get_playbook_status` | **ported** (lifecycle registry) | `core/framework/tools/playbook_tools.py:670,685` | `internal/colony/playbook_tools.go:125,140`, `internal/cli/session_tools.go:234,524` | `TestQueenLifecycleRuntimeSchemasMatchFrozenContract`, `TestFlatSurfaceExecutionRoutes` |
| 6 | `get_worker_status` | **ported** (lifecycle, colony-phase gated) | `queen_lifecycle_tools.py:3509,3538` | `internal/server/queen_lifecycle_tools.go:34,198`, `internal/cli/session_tools_queen_lifecycle.go:51` | `TestColonyPhaseDescriptionsMatchPythonContract`, `TestQueenLifecycleRuntimeSchemasMatchFrozenContract` |
| 7 | `inject_message` | **ported** (lifecycle, colony-phase gated) | `queen_lifecycle_tools.py:3596,3613` | `internal/server/queen_lifecycle_tools.go:36,226` | same as #6 |
| 8 | `list_playbook_runs` | **ported** (lifecycle registry) | `playbook_tools.py:739,756` | `internal/colony/playbook_tools.go:127,172`, `internal/cli/session_tools.go:234,524` | `TestQueenLifecycleRuntimeSchemasMatchFrozenContract`, `TestFlatSurfaceExecutionRoutes` |
| 9 | `run_worker` | **ported** (lifecycle, colony-phase gated) | `queen_lifecycle_tools.py:1870,2073` | `internal/colony/queen_tools.go:26,84`, `internal/cli/session_tools.go:247,545` | `TestColonyPhaseDescriptionsMatchPythonContract`, `TestQueenLifecycleRuntimeSchemasMatchFrozenContract` |
| 10 | `search_tools` | **ported** (flat standalone + loop tier) | `core/framework/tools/tool_tiers.py:393`, `agents/queen/nodes/__init__.py:66` | `internal/tools/tiers.go:414,427`, `internal/agentloop/search_tools.go:11`, `internal/cli/tool_surface_flat.go:163` | `TestSearchToolsSchemaMatchesQueenRegistration`, `TestWorkerTierSearchToolsLoadsDeferredTool` |
| 11 | `sentinel_setup` | **ported** (flat standalone + catalogue executor) | `core/framework/agent_loop/internals/sentinel_tool.py:94`, `agent_loop.py:1597` | `internal/sentinel/sentinel_tool.go:44,73`, `internal/cli/sentinel_setup_tool.go:30`, `tool_surface_flat.go:177` | `TestSentinelSetupToolDefMatchesFrozenSurface`, `TestSentinelSetupExecutesThroughFlatSurface` |
| 12 | `stop_playbook` | **ported** (lifecycle registry) | `playbook_tools.py:709,724` | `internal/colony/playbook_tools.go:126,156`, `internal/cli/session_tools.go:234,524` | `TestQueenLifecycleRuntimeSchemasMatchFrozenContract`, `TestFlatSurfaceExecutionRoutes` |
| 13 | `stop_worker` | **ported** (lifecycle, colony-phase gated) | `queen_lifecycle_tools.py:1309,1353` | `internal/server/queen_lifecycle_tools.go:42,162` | `TestColonyPhaseDescriptionsMatchPythonContract`, `TestQueenLifecycleRuntimeSchemasMatchFrozenContract` |
| 14 | `suggest_colony` | **ported** (synthetic, loop colony dispatch) | `synthetic_tools.py:250`, `agent_loop.py:5076`, `nodes/__init__.py:49` | `internal/agentloop/colony_dispatch.go:33,101`, `internal/server/phase_tool_surface.go:159`, `internal/cli/tool_surface_flat.go:204` | `TestSuggestColonySuccessParksWithPayload`, `TestSuggestColonyParksAndEmitsDMVariant`, `TestToolsForTurnAdvertisesSuggestColonyOnlyInIndependentPhase` |

Counts: **13 ported / 1 out_of_scope / 0 action-group equivalents / 0 true gaps /
0 external-unverified.**

## Why the freeze report says "missing 7"

`TestToolContractFreeze` section C measures the **live registry union**, not the
model-visible request. Six of the seven misses are standalone flat-surface
definitions (their schemas live in `internal/cli/tool_surface_flat.json` and
their executors are the loop / chat runtime / catalogue); one is an
upstream-disabled catalog row. A registry miss is not a model-visible gap.

The production surfaces agree:

- The six standalone definitions are byte-identical to the Python 1.0.15
  request layer. Reproduce:
  `python3 go_hive/docs/e2e-assets/tool-p0-classification/py_standalone_tools_probe.py --check`
  → `OK: 6 Python standalone tools match the Go flat surface`.
- The seven lifecycle definitions are pinned by
  `TestQueenLifecycleRuntimeSchemasMatchFrozenContract` (12 runtime schemas) and
  `TestColonyPhaseDescriptionsMatchPythonContract`.
- `csv_sql` is absent from the model-visible flat surface and from the
  executable registry; the Tool Library keeps the upstream row with an explicit
  `NOT AVAILABLE` description. This is an intentional support boundary, not a
  missing tool: even Python keeps the row disabled.

## Production correction in this lane

`suggest_colony` was already implemented (agent-loop intercept, park payload,
phase gate, tests), but a direct catalogue call still returned
`{"error":"not_implemented"}` and the standalones table still said "not ported".
That contradicted the production dispatch. The fallback now returns the same
`loop_owned_tool` envelope shape as `collect_result` and points at the loop's
independent-phase dispatch; `TestFlatSurfaceExecutionRoutes` pins it. No tool
definition, schema, or model-visible name changed.

## Exceptions (exact)

| Name | Exception | Why it is not a gap |
|---|---|---|
| `csv_sql` | DuckDB/cgo is not a dependency of this build; no executor is registered. | Upstream's default surface keeps `csv_sql` disabled; it was never in the Python default `tools[]`. The Tool Library row is retained with the unavailable notice. |
| Six standalone names | Not in the live registry union. | They are synthetic / flat-surface tools in both runtimes; the model receives them from the flat projection and the loop/catalogue executes them. Registering them would add names to the queen phase state that upstream does not carry. |

## Commands and observed results

```sh
# authoritative freeze report
go test ./internal/cli -run TestToolContractFreeze -v
# C. unified metric: session reference 48/59 (4 outside session surface),
#    description 48/48, schema raw 40/48, normalized 48/48
# A. missing in Go (7): [ask_user collect_result credentials csv_sql
#    search_tools sentinel_setup suggest_colony]

# classification guard + flat-surface routing
go test ./internal/cli -run \
  'TestPythonOnlyAndLiveUncapturedToolAvailability|TestFlatSurfaceExecutionRoutes' -v
# PASS

# focused package set
go test ./internal/cli ./internal/agentloop ./internal/server \
  ./internal/tools ./internal/tools/integrations ./internal/sentinel -count=1
# ok (all six packages)

# contract self-checks
python3 go_hive/scripts/freeze_tool_contract.py check
# OK: 59 reference tools, 103 go-only tools, manifest/proto/doc consistent

# Python 1.0.15 standalone-definition probe
python3 go_hive/docs/e2e-assets/tool-p0-classification/py_standalone_tools_probe.py --check
# OK: 6 Python standalone tools match the Go flat surface
```

## Limits

- This is a code/surface classification, not a live end-to-end run of every
  tool against external services. `sentinel_setup` and `credentials` external
  network paths remain covered by their unit/route tests, not by a live Slack /
  Telegram / OAuth account.
- The Go-only grouped surface (`HIVE_TOOL_SURFACE=grouped`) is a port extension,
  not a Python parity surface; the default flat surface is the reference face
  classified here.
