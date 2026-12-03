# Tool surface audit — current latest live session catalogue

> Worktree `.wt/lane-tool-surface-audit` · branch `lane/tool-surface-audit` ·
> baseline `818b65d15` (2026-12-03) · audit date 2026-12-03.
>
> Scope: the **live model-visible session catalogue** of the current Python
> reference and the current Go port, not the frozen-manifest raw counts.
> Language, serialization and logging differences are allowed; what is
> required is painless model-visible **name / description / schema /
> availability**. No real model was called. No product code was changed: the
> audit found no proven product gap to fix.

## 1. Conclusion

The current live session surfaces agree on everything the model can call.

| Metric (live, default `queen_growth` DM) | Python 1.0.15 | Go 1.0.27-go.1 | Result |
| --- | ---: | ---: | --- |
| First request `tools[]` | 24 | 24 | **24/24 names and order identical** |
| Searchable `<searchable_tools>` announcement | 2 | 2 | **same 2 names** (`chart_render`, `web_scrape`) |
| Callable after loading every searchable name | 26 | 131 | Python 26/26 present in Go |
| Python callable tools: description verbatim | — | — | **26/26** |
| Python callable tools: schema raw | — | — | **26/26** |
| Python callable tools: schema normalized | — | — | **26/26** |
| All shared session names (eager + searchable + disabled + lifecycle catalogue) | 53 | 53 | description **53/53**, schema raw **46/53**, normalized **53/53** |
| True missing Python tools | — | — | **0** |

- No Python tool is absent from the Go implementation on the audited surface.
- No shared tool has a semantic description or schema difference.
- Seven shared names differ only in JSON-Schema representation (4 ×
  reference-layer `session_cwd`, 3 × materialized empty `required: []`); all
  normalize equal under the repo's documented rules.
- Go beyond the Python default surface is additive: **165 Go-only names**
  (78 flat lazy aliases + 87 grouped registry modules). None replaces or
  breaks a Python tool.

## 2. Method and provenance

Both runtimes were launched with the same disposable `HIVE_HOME` and the same
scripted fake OpenAI-compatible gateway. The script asked
`search_tools("inventory")`, then `search_tools("select:<every searchable
name>")`, then stopped. The gateway recorded every request's `tools[]`
verbatim. That yields two layers:

1. **first request** — the eager surface the model sees immediately;
2. **request after `select:`** — the fully loaded session surface, with real
   schemas for deferred tools.

The Python Tool Library endpoint (`GET /api/queen/queen_growth/tools`) supplied
the `mcp_catalog` / lifecycle / synthetic catalogue rows and the inventory
dispositions (`loaded` / `searchable` / `disabled` / `unavailable`). Lifecycle
schemas that the Tool Library renders without a schema were dumped from the
registered Python `Tool` objects; the four reflection side-agent tools were
dumped from `_REFLECTION_TOOLS`. Go's full registry (including grouped modules
that the default flat surface does not expose) was dumped from
`sessionToolCatalogue.Defs()` plus `QueenLifecycleToolDefs()`; Go's reflection
definitions came from `memory.ReflectionTools`.

Provenance:

| Side | Version | Source | Identity |
| --- | --- | --- | --- |
| Python | 1.0.15 | worktree `core/` + `tools/src/` via `PYTHONPATH` | core/tools commit `3e23c11b9`; interpreter 3.11.16 |
| Go | 1.0.27-go.1 | `go_hive/go-hive/dist/hive`, `CGO_ENABLED=0 GOPROXY=off` | sha256 `d21d0e435a9ed810…`; Go 1.26.11 |

No credentials, tokens or user data are present in the evidence. The temp
homes contain only a generated fake `credential_key` and a fake LLM API key;
neither is copied here. All paths in this directory are canonical within the
repository except the explicitly disposable scratch homes named in
`COMMANDS.md`.

## 3. Live surface counts

### 3.1 Python (68 names total)

| Surface | Count | Meaning |
| --- | ---: | --- |
| Eager request | 24 | full schema in the first `tools[]` |
| Searchable (loadable) | 2 | `chart_render`, `web_scrape`; announced by name |
| Allowlist-disabled | 13 | excluded for this queen profile; visible only via inventory |
| Configured but unavailable | 10 | 9 email-sender names + `search_timeline`; server/gate not registered |
| Tool Library lifecycle-only | 15 | catalogue rows; not in the tier pool, not callable in this DM |
| Reflection side-agent | 4 | never in the session catalogue |
| **Total** | **68** | union of the layers above |

Callable session surface = 24 eager + 2 searchable = **26**.

### 3.2 Go (222 implementations; 218 session/catalogue + 4 reflection)

| Surface | Count | Meaning |
| --- | ---: | --- |
| Flat live after loading all | 131 | 24 eager + 107 lazy, with real schemas |
| Grouped registry-only | 87 | integration modules; not model-visible in default flat mode |
| Reflection side-agent | 4 | `memory.ReflectionTools`; outside the session catalogue |
| **Total** | **222** | |

Go session/catalogue total = **218** = 131 flat live + 87 grouped. First
request = **24**. `search_tools` inventory reports **107 searchable** (the
first-turn reminder deliberately announces only the Python-equivalent 2,
matching Python's reminder).

## 4. Parity detail

### 4.1 First request — 24/24 raw identical

The first request names and order are identical to Python:

```
search_tools write_skill task_create task_update task_list task_get
suggest_colony pdf_read attach_file get_current_time image_generate
get_account_info terminal_exec terminal_job_logs terminal_job_manage
terminal_rg terminal_glob terminal_output_get search_messages browser_setup
collect_result ask_user credentials sentinel_setup
```

Every one of the 24 has an identical description and an identical raw
`input_schema` (including `task_create`'s DM pivot overlay). No normalization
was needed for this layer.

### 4.2 Loaded surface — 26/26 Python names raw identical

After `search_tools(select:chart_render,web_scrape)`, Python advertises 26
tools and Go advertises 131. All 26 Python names are present in Go, with:

- description verbatim: **26/26**
- raw schema: **26/26**
- normalized schema: **26/26**

Go's extra 105 loaded names are additive (see §6).

### 4.3 All shared names — 53/53 normalized, 46/53 raw

| Shared layer | Names | Description raw | Schema raw | Schema normalized |
| --- | ---: | ---: | ---: | ---: |
| Eager | 24 | 24 | 24 | 24 |
| Searchable | 2 | 2 | 2 | 2 |
| Allowlist-disabled (Go lazy alias) | 12 | 12 | 8 | 12 |
| Lifecycle catalogue-only | 15 | 15 | 12 | 15 |
| **Total** | **53** | **53** | **46** | **53** |

`csv_sql` is the 13th disabled Python name and has no Go executor; it is
upstream-disabled and out of scope (registered separately, see §5).

### 4.4 Reflection side-agent — 4/4 raw identical

`list_memory_files`, `read_memory_file`, `write_memory_file`,
`delete_memory_file`: Go `memory.ReflectionTools` matches the Python
`_REFLECTION_TOOLS` description and schema byte for byte. These are outside
the session surface on both sides, so they are not part of the 53 shared
session names.

## 5. Python-only dispositions (15 names, no true gap)

| Names | Count | Disposition | Why it is not a gap |
| --- | ---: | --- | --- |
| `adjust_sender`, `list_senders`, `list_suppressed`, `pick_sender`, `send_campaign`, `send_from_sender`, `sender_history`, `setup_email_sender`, `suppress_recipient` | 9 | **upstream unavailable** | The email-sender MCP server is not registered in the disposable home; Python reports them under `unavailable`. Go's sender suite is feature-gated off by default (`RegisterSenderTools` → `EmailSendersEnabled`), so the default model surface is equally sender-free. |
| `csv_sql` | 1 | **upstream disabled / out of scope** | Python's Tool Library marks it disabled; the default request does not carry it. Go keeps the Tool Library row with a `NOT AVAILABLE` note and deliberately registers no DuckDB executor. |
| `search_timeline` | 1 | **feature-gated off** | `HIVE_MEMORY_TIMELINE` is unset; Python does not register it. Go implements the tool behind the same gate. |
| `delete_memory_file`, `list_memory_files`, `read_memory_file`, `write_memory_file` | 4 | **outside session** | Reflection side-agent tools. Go implements them in `internal/memory` with raw-identical definitions; they are never advertised in the queen session catalogue. |

`true_missing = 0`.

### 5.1 Every Python name is accounted for

| Layer | Names |
| --- | --- |
| Eager (24) | `search_tools`, `write_skill`, `task_create`, `task_update`, `task_list`, `task_get`, `suggest_colony`, `pdf_read`, `attach_file`, `get_current_time`, `image_generate`, `get_account_info`, `terminal_exec`, `terminal_job_logs`, `terminal_job_manage`, `terminal_rg`, `terminal_glob`, `terminal_output_get`, `search_messages`, `browser_setup`, `collect_result`, `ask_user`, `credentials`, `sentinel_setup` |
| Searchable (2) | `chart_render`, `web_scrape` |
| Disabled (13) | `csv_append`, `csv_info`, `csv_read`, `csv_sql`, `csv_write`, `edit_file`, `read_file`, `search_files`, `terminal_job_start`, `terminal_pty_close`, `terminal_pty_open`, `terminal_pty_run`, `write_file` — 12 exist in Go as lazy aliases; `csv_sql` is out of scope |
| Unavailable (10) | `adjust_sender`, `list_senders`, `list_suppressed`, `pick_sender`, `send_campaign`, `send_from_sender`, `sender_history`, `setup_email_sender`, `suppress_recipient`, `search_timeline` |
| Lifecycle catalogue-only (15) | `get_playbook_status`, `get_worker_status`, `inject_message`, `list_browser_profiles`, `list_playbook_runs`, `list_triggers`, `list_worker_questions`, `remove_trigger`, `reply_to_worker`, `run_playbook`, `run_worker`, `set_trigger`, `stop_playbook`, `stop_worker`, `update_worker_profile` |
| Reflection side-agent (4) | `delete_memory_file`, `list_memory_files`, `read_memory_file`, `write_memory_file` |

The union is the 68 names in `matrix.json`; `write_skill` is the one eager +
lifecycle overlap and is counted once.

## 6. Go-only dispositions (165 names)

| Kind | Count | Meaning |
| --- | ---: | --- |
| Grouped registry module | 87 | `airtable`, `slack`, `stripe`, …; internal registry/grouped mode only, not model-visible in default flat mode |
| Browser flat alias | 21 | `browser_*`; lazy loadable, not in the Python `queen_growth` surface or reminder |
| Similarweb flat alias | 29 | `similarweb_v5_*`; lazy loadable per-action aliases |
| Flat catalogue extension | 28 | `ast_analyze`, `credential_status`, `dns_security_scan`, `excel_*` (6), `get_worker_health_summary`, `http_*` (4), `list_skills`, `lsp`, `port_scan`, `risk_score`, `search_wikipedia`, `skill_view`, `ssl_tls_scan`, `subdomain_enumerate`, `tech_stack_detect`, `tracker_*` (4), `web_search` |
| **Total** | **165** | |

These are additive Go capability, not replacements. The first-turn reminder
still announces only `chart_render`/`web_scrape`, so the eager prompt is not
inflated by them; a model that asks `search_tools("inventory")` can see and
load them. Nothing Python can call is missing.

## 7. Representation-only residuals vs semantic differences

Seven shared names differ in raw JSON-Schema representation but normalize
equal. There are **no semantic residuals** (`semantic_residuals = []`).

| Tool | Raw difference | Normalized |
| --- | --- | --- |
| `edit_file`, `read_file`, `terminal_job_start`, `terminal_pty_open` | Python Tool Library reference includes the framework-injected `session_cwd` property; Go's request layer strips it | equal |
| `list_playbook_runs`, `run_playbook`, `run_worker` | Go materializes `required: []`; Python's registered `Tool` omits the key | equal |

Normalization rule (documented in `docs/tool-contract-diff.md` §14.1/§18.6):
strip pydantic `title`, strip the 7 `CONTEXT_PARAMS`, treat empty `required`
as absent, compare integral numbers numerically (`25.0 ≡ 25`). No description
normalization is claimed; all 53 shared descriptions are byte-identical.

## 8. Re-run checks

All commands and raw output are in `raw/checks/`.

| Check | Command | Result |
| --- | --- | --- |
| Contract artifact self-consistency | `make tool-contract-check` | `OK: 59 reference tools, 103 go-only tools…` (exit 0) |
| Frozen contract report | `make tool-contract-report` | PASS (report-only; uses the stale 1.0.14 manifest, see §9) |
| Flat surface artifact | `make tool-surface-check` | up to date (`24/16/1`, unique 39) |
| Browser tool definitions | `make browser-tool-check` | up to date (22 active) |
| Tool output golden | `make tool-output-check` | OK (69 scenarios) |
| Python standalone probe | `py_standalone_tools_probe.py --check` | OK: 6/6 match the Go flat surface |
| Flat/lifecycle Go tests | `go test ./internal/cli -run 'TestFlatSurface\|TestQueenLifecycle…\|TestTaskCreatePivot…'` | PASS |
| Reflection contract | `go test ./internal/memory -run TestReflectionToolDefinitionsMatchUpstreamContract` | PASS (4 definitions) |
| Relevant packages | `go test ./internal/cli ./internal/memory ./internal/server ./internal/tools ./internal/tools/integrations ./internal/agentloop` | PASS (6/6) |

No gate was weakened. The report-only `TestToolContractFreeze` remains
report-only; it is not promoted to a gate because its reference manifest is
not the live surface.

## 9. Why the old frozen numbers differ (registered, not a gap)

`contracts/tool-definitions.json` is frozen at Python **1.0.14** and records
layer unions (Tool Library `mcp_catalog`, lifecycle/synthetic rows, reflection),
not the live request. The current live Python is **1.0.15** and the current Go
binary is **1.0.27-go.1**. Consequently:

- The frozen report prints `48/59 present`, `description 48/48`,
  `schema raw 40/48`, `schema normalized 48/48` against the old manifest.
  That is a manifest/layer comparison, not the live session metric.
- The live audit measures **53 shared names, 53/53 descriptions, 46/53 raw,
  53/53 normalized**, with **0 true gaps**. The live callable subset is
  **26/26 raw**.
- `TestFlatSurfaceDefaultMatchesPythonContract` logs a catalogue projection of
  35 first-request names; the live server request is 24 because the chat
  manifest filter applies the Python per-queen allowlist. The live capture is
  authoritative for the model-visible surface. This is a test-layer
  observation, not a model-visible defect, and no test was changed.
- Go's `search_tools` inventory reports 107 searchable while the first-turn
  reminder announces 2. The extra 105 are the additive Go aliases above;
  Python's inventory reports 2 searchable + 13 disabled + 10 unavailable. The
  difference is permissive, not a missing capability.

## 10. Evidence index

| File | Contents |
| --- | --- |
| `matrix.json` | every Python/Go name, surface, classification, raw/normalized status, counts, true gaps |
| `raw/python-session.json` | Python first request, loaded request, inventory, catalogue endpoint |
| `raw/go-session.json` | Go first request, loaded request, inventory, catalogue endpoint |
| `raw/python-registry.json` | Python lifecycle 16 + reflection 4 Tool objects |
| `raw/go-registry.json` | Go 211 registry definitions + flat/eager/lazy name lists |
| `raw/go-reflection.json` | Go reflection 4 definitions |
| `raw/python-gateway.jsonl`, `raw/go-gateway.jsonl` | raw gateway request/tool evidence |
| `raw/checks/*.txt` | command transcripts for §8 |
| `scripts/audit_capture.py`, `scripts/audit_gateway.py` | live capture harness |
| `scripts/py_registry_probe.py` | Python lifecycle/reflection probe |
| `scripts/go_audit_dump_test.go.txt`, `scripts/go_reflection_dump_test.go.txt` | Go diagnostic dumps (copy/run/delete instructions inside) |
| `scripts/compare_surfaces.py` | matrix generator |
| `COMMANDS.md` | exact reproduction commands |

## 11. Residual risks

- Go's latent 105 extra loadable names are not announced. They are discoverable
  via `search_tools("inventory")` or keyword search, but a model that only reads
  the first-turn reminder sees the same 2 Python names. This is intentional in
  the current implementation; if the product wants full Go capability
  discoverability, that is a new design decision, not a parity gap.
- The frozen contract manifest remains at 1.0.14. Updating it would change a
  reporting artifact and the gate expectations; it is outside this audit's
  "fix only a trivial proven gap" boundary and was left untouched.
- Reflection-side contract parity is checked by
  `TestReflectionToolDefinitionsMatchUpstreamContract`; the audit additionally
  compares against a live 1.0.15 Python dump, but reflection is not a session
  surface.
