# Commands — tool surface audit 2026-12-03

All commands were run from the worktree:

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
```

Paths below are canonical for this repository. Scratch homes are disposable and
are not part of the evidence; they contain only a generated fake credential key
and a fake LLM key. No real credential or user data is used.

## 0. Build the Go target

```sh
cd go_hive/go-hive
CGO_ENABLED=0 GOPROXY=off make build
./dist/hive --version
# hive 1.0.27-go.1
```

Binary sha256 used in the report:

```sh
shasum -a 256 dist/hive
# d21d0e435a9ed810c652fc83e5ffb731c61024d34967250de0b9cd181cbc6dd2
```

## 1. Live capture — Python 1.0.15

The interpreter is the repo venv; `PYTHONPATH` forces the worktree `core/` and
`tools/src/` (the editable install otherwise resolves to the main checkout).

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
rm -rf /Users/mac/.hermes/profiles/omh-tui/cache/scratch/tool-surface-audit-py

python3 go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/audit_capture.py \
  --side python \
  --label "core 1.0.15" \
  --binary /Users/mac/hive/.venv/bin/hive \
  --pythonpath /Users/mac/hive/.wt/lane-tool-surface-audit/core:/Users/mac/hive/.wt/lane-tool-surface-audit/tools/src \
  --out go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw \
  --scratch /Users/mac/.hermes/profiles/omh-tui/cache/scratch/tool-surface-audit-py
```

Observed:

```
wrote .../raw/python-session.json: initial 24, loaded 26, searchable 2, disabled 13, unavailable 10
```

The script allocates free ports dynamically (gateway first, server next), creates
a temp `HIVE_HOME`, writes `configuration.json` with the fake gateway base and a
generated `secrets/credential_key`, starts `hive serve`, POSTs
`/api/queen/queen_growth/session`, then POSTs one chat. The scripted model asks
`search_tools("inventory")`, then `search_tools("select:<inventory.searchable>")`,
then returns text. The gateway records each request's `tools[]` and tool results.

## 2. Live capture — Go 1.0.27-go.1

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
rm -rf /Users/mac/.hermes/profiles/omh-tui/cache/scratch/tool-surface-audit-go

python3 go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/audit_capture.py \
  --side go \
  --label "go_hive current" \
  --binary /Users/mac/hive/.wt/lane-tool-surface-audit/go_hive/go-hive/dist/hive \
  --out go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw \
  --scratch /Users/mac/.hermes/profiles/omh-tui/cache/scratch/tool-surface-audit-go
```

Observed:

```
wrote .../raw/go-session.json: initial 24, loaded 131, searchable 107, disabled 0, unavailable 0
```

## 3. Supplementary dumps

### 3.1 Python lifecycle + reflection Tool objects

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
PYTHONPATH=$PWD/core:$PWD/tools/src \
  /Users/mac/hive/.venv/bin/python \
  go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/py_registry_probe.py \
  --out go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw/python-registry.json
# lifecycle 16, reflection 4
```

### 3.2 Go full registry (flat + grouped + lifecycle)

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
cp go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/go_audit_dump_test.go.txt \
   go_hive/go-hive/internal/cli/audit_dump_test.go

cd go_hive/go-hive
AUDIT_DUMP_PATH=/Users/mac/hive/.wt/lane-tool-surface-audit/go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw/go-registry.json \
  go test ./internal/cli -run TestAuditDumpToolCatalogue -count=1 -v
# registry 211, model 29, eager 24, lazy 96

rm -f internal/cli/audit_dump_test.go
```

### 3.3 Go reflection definitions

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
cp go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/go_reflection_dump_test.go.txt \
   go_hive/go-hive/internal/memory/audit_reflection_dump_test.go

cd go_hive/go-hive
AUDIT_DUMP_PATH=/Users/mac/hive/.wt/lane-tool-surface-audit/go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw/go-reflection.json \
  go test ./internal/memory -run TestAuditDumpReflectionTools -count=1 -v
# 4 reflection tools

rm -f internal/memory/audit_reflection_dump_test.go
```

## 4. Build the matrix

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit
python3 go_hive/docs/e2e-assets/tool-surface-audit-20261203/scripts/compare_surfaces.py \
  --raw go_hive/docs/e2e-assets/tool-surface-audit-20261203/raw \
  --out go_hive/docs/e2e-assets/tool-surface-audit-20261203/matrix.json
```

Observed summary:

```json
{"python": 68, "go": 222, "shared": 53, "shared_raw": 46,
 "shared_normalized": 53, "descriptions": 53, "session_callable": 26,
 "session_raw": 26, "session_normalized": 26, "go_extension": 165,
 "upstream": 11, "outside_session": 4, "true_missing": 0,
 "raw_residuals": ["edit_file", "list_playbook_runs", "read_file",
                   "run_playbook", "run_worker", "terminal_job_start",
                   "terminal_pty_open"]}
```

## 5. Existing checks (transcripts under `raw/checks/`)

```sh
cd /Users/mac/hive/.wt/lane-tool-surface-audit/go_hive/go-hive

make tool-contract-check
make tool-contract-report
make tool-surface-check
make browser-tool-check
make tool-output-check

go test ./internal/cli -run 'TestFlatSurface|TestQueenLifecycleRuntimeSchemasMatchFrozenContract|TestTaskCreatePivotDefinitionMatchesPythonContract' -count=1 -v
go test ./internal/memory -run TestReflectionToolDefinitionsMatchUpstreamContract -count=1 -v
go test ./internal/cli ./internal/memory ./internal/server ./internal/tools ./internal/tools/integrations ./internal/agentloop -count=1

cd /Users/mac/hive/.wt/lane-tool-surface-audit
PYTHONPATH=$PWD/core:$PWD/tools/src \
  /Users/mac/hive/.venv/bin/python \
  go_hive/docs/e2e-assets/tool-p0-classification/py_standalone_tools_probe.py --check
```

All exit 0. `make browser-tool-check` uses `uv run` and may create a local
`.venv`; it is ignored by git and was removed after the audit.

## 6. Copying gateway evidence

The capture gateways wrote `python-gateway.jsonl` / `go-gateway.jsonl` under the
scratch roots. They were copied verbatim to `raw/`; they contain request tool
lists, message metadata (role/tool-call names/content lengths) and the
`search_tools` results, not user prompts or credentials.
