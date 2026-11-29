#!/usr/bin/env python3
"""Generate the AgentLoader / colony JSON lifecycle reference page.

The DATA object is the source of truth. Outputs:
  - go_hive/docs/agent-loader-design.html
  - go_hive/docs/agent-loader-design.json

Usage:
  python3 go_hive/scripts/gen_agent_loader_design.py
  python3 go_hive/scripts/gen_agent_loader_design.py --check
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "agent-loader-design.html"
OUT_JSON = REPO / "go_hive" / "docs" / "agent-loader-design.json"
ESC = lambda value: html.escape(str(value), quote=True)


DATA = {
    "schema_version": 1,
    "doc": "agent-loader",
    "title": "AgentLoader 与 Colony JSON 生命周期",
    "status": "source-audited",
    "baseline": {
        "hive": "1.0.15 @ 6703b434",
        "go_hive": "1.0.27-go.1",
        "audited_on": "2026-11-25",
        "scope": "AgentLoader.load, colony root JSON producers, cleanup paths",
    },
    "summary": (
        "AgentLoader.load is a single-agent loader/runner facade: it turns one "
        "flat worker definition into a one-node GraphSpec + Goal, wires the "
        "runtime pipeline, and returns a runner. It does not generate colony "
        "worker JSON, and it is not the current hive serve colony scheduler. "
        "Colony root JSON is produced by minimal-colony bootstrap, colony fork, "
        "profile/trigger/tools sidecars, imports and manual edits; it is not "
        "garbage-collected automatically. Only explicit purge, CLI delete or "
        "profile delete removes it. Soft delete parks the name and leaves data."
    ),
    "metrics": [
        {"value": "1", "label": "node in the built GraphSpec", "note": "one flat worker -> one event_loop node"},
        {"value": "5", "label": "sidecar stems excluded", "note": "agent, flowchart, triggers, configuration, metadata"},
        {"value": "4", "label": "default pipeline stages", "note": "LLM, credentials, MCP, skills"},
        {"value": "0", "label": "AgentLoader.load call sites in serve", "note": "1.0.15 source audit; SDK/tests only"},
        {"value": "0", "label": "automatic cleanup of worker.json", "note": "janitor does not touch colony root definitions"},
    ],
    "purpose": {
        "one_line": "Turn a worker definition directory into a runnable single-agent runner, not a colony scheduler.",
        "what": [
            "Read the first discoverable worker definition.",
            "Build a one-node GraphSpec and a Goal from the flat config.",
            "Resolve storage, model, credentials, tools.py, MCP refs and skills.",
            "Expose run() for a one-shot worker, or start()/trigger() for a long-lived queen.",
        ],
        "not": [
            "It does not dispatch workers; ColonyRuntime does that.",
            "It does not own queen sessions; SessionManager does that.",
            "It does not write worker.json/metadata.json; colony creation does that.",
            "It does not prune colony data; retention/janitor and explicit delete do that.",
        ],
    },
    "chain": [
        {
            "n": "01",
            "title": "Caller supplies a colony directory",
            "body": "AgentLoader.load(agent_path) is the public facade. It is exported from core/hive/__init__.py and is used by SDK callers and tests; the current hive serve create_session path does not call it.",
            "source": "core/hive/__init__.py:50,127; core/framework/loader/agent_loader.py:1290",
        },
        {
            "n": "02",
            "title": "First JSON is selected",
            "body": "The loader sorts *.json files under the directory, excludes agent/flowchart/triggers/configuration/metadata, and takes the first one. It is not a worker*.json prefix filter. If no JSON exists, it raises 'No worker config found'.",
            "source": "core/framework/loader/agent_loader.py:1320-1340",
        },
        {
            "n": "03",
            "title": "Flat config becomes GraphSpec + Goal",
            "body": "name, system_prompt, tools, goal, loop_config and identity_prompt are read. The graph has one NodeSpec with node_type=event_loop, no edges, entry_node=worker name, and max_tokens from loop_config.max_tokens (default 4096).",
            "source": "core/framework/loader/agent_loader.py:1342-1390",
        },
        {
            "n": "04",
            "title": "Runner is constructed",
            "body": "The AgentLoader constructor sets model/storage, runs structural and credential preflight validation, discovers tools.py, and attaches MCP subprocess environment. Default storage is ~/.hive/agents/<agent_dir>/<worker_name>.",
            "source": "core/framework/loader/agent_loader.py:1150-1290,1390-1415",
        },
        {
            "n": "05",
            "title": "Pipeline and AgentHost are built lazily",
            "body": "_setup() builds LlmProviderStage, CredentialResolverStage, McpRegistryStage and SkillRegistryStage, merges user/agent pipeline stages, creates AgentHost, and registers the default manual entry point.",
            "source": "core/framework/loader/agent_loader.py:1460-1575",
        },
        {
            "n": "06",
            "title": "run() or start()/trigger() executes",
            "body": "run() validates, starts AgentHost and waits for the default entry point, returning ExecutionResult. start()/trigger() keep the runtime alive for long-lived callers. AgentHost is the graph host; event_loop nodes use the agent loop.",
            "source": "core/framework/loader/agent_loader.py:1724-1845; core/framework/host/agent_host.py",
        },
    ],
    "serve_chain": [
        "POST /api/sessions (existing colony) -> SessionManager.create_session",
        "-> _create_session_for_existing_colony",
        "-> _load_worker_core: binds colony, worker_path, triggers; no AgentLoader.load",
        "-> _start_queen: queen session and AgentLoop",
        "run_worker -> ColonyRuntime._build_worker -> Worker + AgentLoop",
    ],
    "parity": [
        {
            "axis": "Candidate files",
            "hive": "Any *.json except five sidecar stems; first sorted file.",
            "go_hive": "JSON plus .yaml/.yml; same sidecar exclusions; YAML is Go-only.",
            "verdict": "not identical (A31)",
        },
        {
            "axis": "Tools shape",
            "hive": "takes the value directly; expected list of tool names.",
            "go_hive": "accepts a list or {policy, allowed} object.",
            "verdict": "Go is broader (A31)",
        },
        {
            "axis": "node_type",
            "hive": "hardcoded event_loop.",
            "go_hive": "uses agent_type or node_type when present.",
            "verdict": "Go-only override",
        },
        {
            "axis": "max_tokens / conversation_mode",
            "hive": "top-level fields are ignored; graph max_tokens comes from loop_config.",
            "go_hive": "top-level max_tokens and conversation_mode are consumed.",
            "verdict": "Go-only extension",
        },
        {
            "axis": "Description decoding",
            "hive": "non-string values survive the initial get().",
            "go_hive": "a non-string description fails the whole JSON decode.",
            "verdict": "stricter failure",
        },
        {
            "axis": "Production ownership",
            "hive": "AgentLoader is a public single-agent runner; serve uses SessionManager + ColonyRuntime.",
            "go_hive": "loader/AgentLoader is an SDK/port surface; production colony path is chat queen + ColonyRuntime.",
            "verdict": "do not infer serve behavior from load()",
        },
    ],
    "json_files": [
        {
            "file": "worker.json",
            "producer": "Minimal-colony bootstrap, colony fork, worker profile API, import, manual edit.",
            "role": "The worker definition AgentLoader reads: name, prompt, tools, goal, loop_config.",
            "cleanup": "Purged with the colony; default API delete only flags metadata.deleted. Janitor does not touch it.",
        },
        {
            "file": "metadata.json",
            "producer": "Minimal bootstrap, fork, rename/delete/phase updates.",
            "role": "Provenance: queen_name, queen_session_id, created_at, worker_profiles, deleted, scaffolded, source_session_id.",
            "cleanup": "Purged with the colony; soft delete leaves it with deleted=true; name reuse parks the whole directory as <id>.deleted.N.",
        },
        {
            "file": "triggers.json",
            "producer": "Trigger tools and persisted trigger updates.",
            "role": "timer/webhook definitions; runtime state is restored from this file.",
            "cleanup": "Removed with the colony or when the trigger is removed; not a worker definition.",
        },
        {
            "file": "tools.json",
            "producer": "Colony tools config editor and legacy metadata migration.",
            "role": "Colony tool/MCP sidecar, separate from worker.json.",
            "cleanup": "Removed with the colony.",
        },
        {
            "file": "profiles/<name>/worker.json",
            "producer": "Worker profile API.",
            "role": "Non-default worker profile; the root worker.json remains the default profile.",
            "cleanup": "Profile delete removes that profile's worker.json; colony purge removes all.",
        },
        {
            "file": "tasks.json",
            "producer": "Task tools (worker or colony scope).",
            "role": "Task list, not a worker definition; AgentLoader's exclusions do not include it.",
            "cleanup": "Worker janitor keeps it as a UI tombstone; colony purge removes it.",
        },
    ],
    "path_scheme": {
        "root": "$HIVE_HOME (default ~/.hive; desktop passes a platform userData dir; this repo uses .hive_go when HIVE_HOME points there)",
        "tree": [
            "HIVE_HOME/",
            "  colonies/<colony_id>/",
            "    metadata.json                 # discovery marker + provenance + soft-delete flags",
            "    worker.json                   # default worker definition",
            "    tools.json                    # optional MCP allowlist sidecar",
            "    triggers.json                 # list of persisted trigger definitions",
            "    skills_overrides.json         # optional colony skill overrides",
            "    profiles/<profile>/worker.json # named worker profiles",
            "    seed_conversation/            # queen transcript snapshot inherited by workers",
            "    queens/<queen>/sessions/<session_id>/  # queen-as-overseer session state",
            "    workers/<session_id>/          # worker run state (state.json, result.json, meta.json)",
            "    runs/<worker>.json             # batch/run correlation state",
            "    tracker/tracker.db (+ -wal, -shm)",
            "    skills/                        # colony-scoped skills",
            "  queens/<queen>/sessions/<session_id>/  # DM sessions",
            "  agents/<agent_dir>/<worker_name>/       # AgentLoader default storage",
        ],
        "notes": [
            "There is no URI scheme or manifest: paths are derived from HIVE_HOME + colony_id; AgentLoader accepts an arbitrary agent_path.",
            "colony_id is the directory identity and may be vacated to <id>.deleted.N after a soft delete; a rename changes the path, not just metadata.",
            "metadata.json is the discovery marker; worker.json is the loader definition; tools/triggers/profiles are sidecars and must not be treated as worker definitions.",
            "The layout is documented in framework/config.py colony_dir() and worker_profiles.py, but is not machine-validated as a path schema.",
        ],
    },
    "data_scheme": [
        {
            "file": "worker.json",
            "shape": "object",
            "required": "name, description, tools, goal (minimal bootstrap)",
            "optional": "version, system_prompt, identity_prompt, memory_prompt, input_data, searchable_tools, skills_catalog_prompt, protocols_prompt, skill_dirs, queen_phase, queen_id, loop_config, spawned_from, spawned_at, concurrency_hint, queen_name",
            "version": "version='1.0.0' at fork, but no schema version enforcement",
            "validated": "No JSON Schema. AgentLoader fills defaults for missing fields; fork writer is the de facto serializer.",
        },
        {
            "file": "metadata.json",
            "shape": "object",
            "required": "name, created_at (discovery minimum)",
            "optional": "colony_id, queen_name, queen_session_id, source_session_id, updated_at, workers, worker_profiles, deleted, scaffolded, max_concurrent_workers, crm_setup",
            "version": "No schema_version; absent in current colonies",
            "validated": "Shallow dict, missing fields treated as defaults; created_at is numeric epoch seconds, updated_at is ISO-8601.",
        },
        {
            "file": "tools.json",
            "shape": "object",
            "required": "enabled_mcp_tools (null means allow all)",
            "optional": "updated_at, saved_on_version",
            "version": "Sidecar version stamp saved_on_version; no schema_version",
            "validated": "Documented schema in colony_tools_config.py; null = default-allow, [] = deny all, list = allowlist.",
        },
        {
            "file": "triggers.json",
            "shape": "array",
            "required": "id, name, trigger_type, trigger_config, task, enabled",
            "optional": "last_fired_at, next_due_at, active",
            "version": "No schema_version; invalid JSON or non-list is treated as empty",
            "validated": "List of trigger dicts; trigger tools own add/remove/enable updates.",
        },
        {
            "file": "tasks.json",
            "shape": "object",
            "required": "meta, highwatermark, tasks",
            "optional": "meta.role, meta.creator_agent_id, meta.goal, meta.created_at, meta.schema_version",
            "version": "meta.schema_version=1 in observed task stores",
            "validated": "Task store shape, not an AgentLoader input; worker janitor keeps it as a tombstone.",
        },
        {
            "file": "profiles/<name>/worker.json",
            "shape": "object",
            "required": "same worker shape as the default profile",
            "optional": "profile-specific task/prompt/tool_filter/concurrency_hint/browser_profile via metadata.worker_profiles",
            "version": "No separate schema version",
            "validated": "Profile name regex ^[a-z0-9][a-z0-9_-]{0,63}$; profile metadata is shallow-merged into metadata.json.",
        },
    ],
    "cleanup": [
        {
            "action": "DELETE /api/colonies/{id}",
            "effect": "Soft delete: metadata.json.deleted=true; directory, worker.json and all data remain; /discover hides it.",
            "permanent": "no",
            "source": "routes_colonies.py:1436-1518",
        },
        {
            "action": "DELETE /api/colonies/{id}?purge=true",
            "effect": "Stops bound live sessions, removes colonies/<id> and agents/<id> recursively.",
            "permanent": "yes",
            "source": "routes_colonies.py:1436-1518",
        },
        {
            "action": "hive colony delete <name>",
            "effect": "CLI rmtree of colonies/<id>; --purge-storage additionally removes agents/<id>.",
            "permanent": "yes",
            "source": "core/framework/loader/cli.py:726-760",
        },
        {
            "action": "Reuse a soft-deleted colony name",
            "effect": "vacate_soft_deleted_colony renames colonies/<id> and agents/<id> to <id>.deleted.N; no deletion.",
            "permanent": "no",
            "source": "core/framework/host/colony_metadata.py:103-143",
        },
        {
            "action": "hive janitor run --execute / POST /api/maintenance/janitor/run",
            "effect": "Manual retention: logs, worker transcripts, cold queen hygiene. Keeps meta.json/tasks.json/result.json in worker dirs; does not delete colony root worker.json.",
            "permanent": "partial",
            "source": "maintenance/retention.py:1-15,561; maintenance/__init__.py",
        },
        {
            "action": "Delete a worker profile",
            "effect": "Removes that profile's worker.json; default root worker.json is not a profile.",
            "permanent": "yes (profile only)",
            "source": "worker_profiles.py; routes_colonies.py profile delete",
        },
    ],
    "rules": [
        "Do not claim AgentLoader.load is the hive serve colony path; source-audit 1.0.15 shows no production call site there.",
        "Do not claim upstream scans only worker*.json; it scans any *.json except five sidecar stems.",
        "Treat YAML/object tools/node_type/top-level token-mode as A31 Go extensions, not Hive parity.",
        "Never assume worker.json is auto-cleaned. Soft delete leaves it; only purge/CLI delete removes it.",
        "Janitor is manual and scoped: worker transcripts and logs, not colony root definitions.",
    ],
    "verification": [
        "python3 go_hive/scripts/gen_agent_loader_design.py --check",
        "python3 -c 'import json; d=json.load(open(\"go_hive/docs/agent-loader-design.json\")); print(d[\"status\"])'",
        "Open the generated HTML at 1440 and 390 px; page-level scrollWidth must not exceed innerWidth.",
        "Re-run the source searches before changing this page: AgentLoader.load call sites, worker.json writers, colony delete handlers.",
    ],
    "sources": [
        {"label": "AgentLoader.load", "path": "core/framework/loader/agent_loader.py:1290-1415"},
        {"label": "GraphSpec / Goal build", "path": "core/framework/loader/agent_loader.py:1342-1390"},
        {"label": "Pipeline / AgentHost setup", "path": "core/framework/loader/agent_loader.py:1460-1575"},
        {"label": "AgentHost", "path": "core/framework/host/agent_host.py"},
        {"label": "Minimal colony bootstrap", "path": "core/framework/server/session_manager.py:342-390"},
        {"label": "Colony fork writes worker.json", "path": "core/framework/server/routes_execution.py:1814-1913"},
        {"label": "Worker definition serializer", "path": "core/framework/agents/queen/worker_definition.py:307-350"},
        {"label": "Scaffold route", "path": "core/framework/server/routes_colonies.py:1521-1556"},
        {"label": "Delete route", "path": "core/framework/server/routes_colonies.py:1436-1518"},
        {"label": "Soft-deleted vacate", "path": "core/framework/host/colony_metadata.py:103-143"},
        {"label": "Retention policy", "path": "core/framework/maintenance/retention.py:1-15,561"},
        {"label": "A31 registration", "path": "go_hive/docs/alignment-differences.md:89"},
    ],
}


def render_html(data: dict) -> str:
    def lis(items):
        return "".join(f"<li>{ESC(item)}</li>" for item in items)

    def code(value):
        return f"<code>{ESC(value)}</code>"

    metrics = "".join(
        f'<div class="metric"><div class="v">{ESC(m["value"])}</div>'
        f'<div class="l">{ESC(m["label"])}</div><div class="n">{ESC(m["note"])}</div></div>'
        for m in data["metrics"]
    )
    chain = "".join(
        f'<div class="step"><div class="stepn">{ESC(step["n"])}</div><div>'
        f'<h3>{ESC(step["title"])}</h3><p>{ESC(step["body"])}</p>'
        f'<p class="sub">{code(step["source"])}</p></div></div>'
        for step in data["chain"]
    )
    serve_chain = "".join(f"<li>{code(line)}</li>" for line in data["serve_chain"])
    parity_rows = "".join(
        f"<tr><td>{ESC(row['axis'])}</td><td>{ESC(row['hive'])}</td>"
        f"<td>{ESC(row['go_hive'])}</td><td><span class=\"pill warn\">{ESC(row['verdict'])}</span></td></tr>"
        for row in data["parity"]
    )
    json_rows = "".join(
        f"<tr><td>{code(row['file'])}</td><td>{ESC(row['producer'])}</td>"
        f"<td>{ESC(row['role'])}</td><td>{ESC(row['cleanup'])}</td></tr>"
        for row in data["json_files"]
    )
    data_rows = "".join(
        f"<tr><td>{code(row['file'])}<br><span class=\"sub\">{ESC(row['shape'])}</span></td>"
        f"<td><b>required:</b> {ESC(row['required'])}<br><b>optional:</b> {ESC(row['optional'])}</td>"
        f"<td>{ESC(row['version'])}</td><td>{ESC(row['validated'])}</td></tr>"
        for row in data["data_scheme"]
    )
    path_tree = "\n".join(data["path_scheme"]["tree"])
    path_notes = "".join(f"<li>{ESC(note)}</li>" for note in data["path_scheme"]["notes"])
    cleanup_rows = "".join(
        f"<tr><td>{code(row['action'])}</td><td>{ESC(row['effect'])}</td>"
        f"<td><span class=\"pill {'ok' if row['permanent'] == 'no' else 'warn' if row['permanent'] == 'partial' else 'bad'}\">{ESC(row['permanent'])}</span></td>"
        f"<td>{code(row['source'])}</td></tr>"
        for row in data["cleanup"]
    )
    rules = lis(data["rules"])
    verification = "".join(f"<li>{code(item)}</li>" for item in data["verification"])
    sources = "".join(
        f"<li><b>{ESC(s['label'])}</b> — {code(s['path'])}</li>" for s in data["sources"]
    )
    purpose_what = lis(data["purpose"]["what"])
    purpose_not = lis(data["purpose"]["not"])

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AgentLoader 与 Colony JSON 生命周期 · go_hive 资料</title>
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}}
a{{color:var(--accent2);text-decoration:none}}a:hover{{text-decoration:underline}}
.wrap{{max-width:1180px;margin:0 auto;padding:44px 26px 80px}}
header{{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}}
.eyebrow{{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}}
h1{{font-size:30px;line-height:1.25;margin:10px 0;letter-spacing:-.02em}}h1 span{{color:var(--accent)}}
.lede{{color:var(--muted);max-width:980px;font-size:15px}}.meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px}}.meta b{{color:var(--text)}}
section{{margin:40px 0}}h2{{font-size:22px;margin:0 0 10px}}h2 .num{{color:var(--accent);font-size:14px;margin-right:8px}}h3{{font-size:15.5px;margin:0 0 6px;color:#cfdae6}}
p{{color:#c6d2df;margin:8px 0}}.sub{{color:var(--muted);font-size:12.5px}}
.grid{{display:grid;gap:12px}}.g2{{grid-template-columns:repeat(2,minmax(0,1fr))}}.g3{{grid-template-columns:repeat(3,minmax(0,1fr))}}.grid>*{{min-width:0}}
@media(max-width:900px){{.g3,.g2{{grid-template-columns:1fr}}}}@media(max-width:560px){{.wrap{{padding:30px 16px 60px}}h1{{font-size:24px}}}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:16px;min-width:0}}.card .k{{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}}
.metrics{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:18px 0}}@media(max-width:900px){{.metrics{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}@media(max-width:480px){{.metrics{{grid-template-columns:1fr}}}}
.metric{{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:12px}}.metric .v{{font-size:24px;font-weight:800;color:var(--accent)}}.metric .l{{font-size:12px;color:var(--text);margin-top:2px}}.metric .n{{font-size:11px;color:var(--muted);margin-top:4px}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}}
table{{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}}th,td{{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word}}th{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1}}tr:hover td{{background:#121a25}}tr:last-child td{{border-bottom:0}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}}
pre{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2}}
.pill{{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal;margin:1px 2px 1px 0}}.pill.ok{{color:var(--ok);border-color:#1d3b26;background:#0f1a13}}.pill.warn{{color:var(--warn);border-color:#3d3013;background:#1a150a}}.pill.bad{{color:var(--bad);border-color:#3d1d1d;background:#1a0f0f}}
.callout{{border-left:3px solid var(--accent);background:#161207;padding:12px 15px;border-radius:0 9px 9px 0;margin:15px 0;color:#e8d9b4}}.callout.info{{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}}.callout.bad{{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7}}
ul,ol{{margin:7px 0 7px 20px;padding:0}}li{{margin:4px 0;color:#c6d2df}}
.step{{display:grid;grid-template-columns:48px minmax(0,1fr);gap:12px;padding:13px 0;border-bottom:1px solid var(--line)}}.step:last-child{{border-bottom:0}}.stepn{{color:var(--accent);font-weight:800;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}}
.flow{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.7 ui-monospace,SFMono-Regular,Menlo,monospace;color:#cfe0f2}}
footer{{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}}@media(max-width:560px){{table{{font-size:12px}}th,td{{padding:7px 6px}}}}
</style></head><body><div class="wrap">
<header><div class="eyebrow">GO_HIVE · SOURCE-AUDITED REFERENCE · AGENT LOADER</div>
<h1>AgentLoader 与 <span>Colony JSON 生命周期</span></h1>
<p class="lede">{ESC(data['summary'])}</p>
<div class="meta"><span>状态：<b>{ESC(data['status'])}</b></span><span>Hive：<b>{ESC(data['baseline']['hive'])}</b></span><span>go_hive：<b>{ESC(data['baseline']['go_hive'])}</b></span><span>审计：<b>{ESC(data['baseline']['audited_on'])}</b></span></div></header>

<div class="callout info"><b>一句话：</b>AgentLoader 是“单 worker 定义 → 单节点 GraphSpec → AgentHost/AgentLoop”的加载与运行门面；它不生成 colony JSON，也不是 serve 的 Colony 调度器。</div>
<div class="metrics">{metrics}</div>

<section id="purpose"><h2><span class="num">01</span>目的与边界</h2>
<p><b>{ESC(data['purpose']['one_line'])}</b></p>
<div class="grid g2"><div class="card"><div class="k">它做什么</div><ul>{purpose_what}</ul></div>
<div class="card"><div class="k">它不做什么</div><ul>{purpose_not}</ul></div></div>
<div class="callout bad"><b>最容易误读：</b>AgentLoader.load 返回 runner，不等于当前 hive serve 的 colony 生产路径；不要用 load() 推断 run_worker 或 queen 的所有权。</div></section>

<section id="chain"><h2><span class="num">02</span>AgentLoader.load 的完整链条</h2>
<div>{chain}</div>
<h3>当前 serve 的 Colony 实际链路</h3>
<pre class="flow">{ESC(chr(10).join(data['serve_chain']))}</pre>
<p class="sub">依据：SessionManager._load_worker_core 只绑定 colony / worker_path / triggers；run_worker 走 ColonyRuntime._build_worker → AgentLoop。AgentLoader.load 的公开入口保留为 SDK/单 agent runner。</p></section>

<section id="parity"><h2><span class="num">03</span>与上游 Hive 的输入面对照</h2>
<p class="sub">上游不是“只扫 worker*.json”：它扫任意 *.json，排除五个 sidecar stem。以下差异中 YAML/对象形 tools/node_type/顶层 token-mode 属于已登记的 A31 Go 扩展。</p>
<div class="tablewrap"><table><thead><tr><th style="width:17%">维度</th><th style="width:31%">Hive AgentLoader.load</th><th style="width:31%">go_hive</th><th style="width:21%">判定</th></tr></thead><tbody>{parity_rows}</tbody></table></div></section>

<section id="json"><h2><span class="num">04</span>Colony 根目录 JSON 从哪里来</h2>
<p>最小初始化只写缺失的 metadata.json 和 worker.json；colony fork 用 queen 的实时工具/prompt/skills/loop config 重写 worker.json。目录里的 tasks.json 等 sidecar 不是 worker 定义，但 AgentLoader 的候选集合不一定排除它们。</p>
<div class="tablewrap"><table><thead><tr><th style="width:16%">文件</th><th style="width:28%">生产者</th><th style="width:28%">作用</th><th style="width:28%">清理</th></tr></thead><tbody>{json_rows}</tbody></table></div></section>

<section id="scheme"><h2><span class="num">05</span>File path scheme 与 data scheme</h2>
<h3>File path scheme</h3>
<p><b>根：</b>{code(data['path_scheme']['root'])}</p>
<pre>{ESC(path_tree)}</pre>
<ul>{path_notes}</ul>
<div class="callout bad"><b>没有 URI scheme：</b>这些不是 <code>file://</code>、不是注册表键、也没有路径清单。路径由 <code>HIVE_HOME</code> + <code>colony_id</code> 推导；<code>AgentLoader.load</code> 接受任意目录。改名会移动目录，软删除会把目录挪到 <code>&lt;id&gt;.deleted.N</code>，所以路径不是稳定 ID。</div>
<h3>Data scheme</h3>
<p>没有统一的 <b>JSON Schema</b> 或 <code>schema_version</code>。每个文件是“代码写入/读取的约定 JSON”，由生产者、消费者和迁移代码共同定义；<code>worker.json</code> 的 <code>version: "1.0.0"</code> 是 worker 定义版本，不是被强制的 schema 版本。</p>
<div class="tablewrap"><table><thead><tr><th style="width:18%">文件 / 形状</th><th style="width:39%">字段</th><th style="width:18%">版本</th><th style="width:25%">校验方式</th></tr></thead><tbody>{data_rows}</tbody></table></div>
<div class="callout info"><b>实际观察到的类型不一致：</b><code>metadata.created_at</code> 是数值 epoch 秒，<code>metadata.updated_at</code> 是 ISO-8601 字符串；<code>worker.json</code> 最小初始化与 fork 版本的字段集不同。消费者必须容忍缺失/两种时间表示，不能把当前样本当成严格 schema。</div>
</section>

<section id="cleanup"><h2><span class="num">06</span>什么时候清理</h2>
<div class="tablewrap"><table><thead><tr><th style="width:22%">动作</th><th style="width:48%">效果</th><th style="width:10%">永久</th><th style="width:20%">来源</th></tr></thead><tbody>{cleanup_rows}</tbody></table></div>
<div class="callout"><b>关键结论：</b>默认 DELETE 是软删除；worker.json 继续留在磁盘。只有明确 purge / CLI delete 才删除目录。janitor 是手动 retention，不会清理 colony 根的 worker 定义。</div></section>

<section id="rules"><h2><span class="num">07</span>复用规则与决策</h2>
<ul>{rules}</ul>
<div class="callout info"><b>严格对齐时的选择：</b>要完全复刻上游输入面，应删除 YAML 发现、对象形 tools、node_type 覆盖和顶层 token/mode 读取；若保留，必须继续以 A31 名义登记，不得宣称逐字一致。</div></section>

<section id="verify"><h2><span class="num">08</span>复核命令</h2>
<ul>{verification}</ul>
<h3>来源锚点</h3><ul>{sources}</ul></section>

<footer>agent-loader design · 由 <code>go_hive/scripts/gen_agent_loader_design.py</code> 生成；<code>--check</code> 防漂移 · source-audited，不冒充未重跑的实现状态</footer>
</div></body></html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    json_text = json.dumps(DATA, ensure_ascii=False, indent=2) + "\n"
    html_text = render_html(DATA)
    if args.check:
        drift = []
        for path, expected in ((OUT_JSON, json_text), (OUT_HTML, html_text)):
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path))
        if drift:
            print("agent-loader-design: DRIFT: " + ", ".join(drift))
            return 1
        print("agent-loader-design: OK")
        return 0
    OUT_JSON.write_text(json_text, encoding="utf-8")
    OUT_HTML.write_text(html_text, encoding="utf-8")
    print(f"agent-loader-design: wrote {OUT_HTML} and {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
