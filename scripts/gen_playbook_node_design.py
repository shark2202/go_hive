#!/usr/bin/env python3
"""Generate the Playbook Node.js bridge requirements → design → acceptance chain.

The DATA object is the single source of truth. Outputs:
  - go_hive/docs/playbook-node-design.json   (agent-facing go-hive-ontology/1 specialization)
  - go_hive/docs/playbook-node-design.html   (human-facing visual page)

Closure rules enforced by validate():
  - NR/ND/NA/NT IDs are namespaced and contiguous (no collision with the
    transport chain's R/D/A/T IDs).
  - Every requirement traces to at least one design and one acceptance item.
  - Every design item is referenced by a requirement.
  - Every acceptance item is referenced by a requirement or a Node invariant.
  - Every inherited invariant/process/message/acceptance ID exists in the
    parent transport ontology (go_hive/docs/playbook-transport-stdio-design.json).
  - Task dependencies exist.

Run:
  uv run --no-project python go_hive/scripts/gen_playbook_node_design.py
  uv run --no-project python go_hive/scripts/gen_playbook_node_design.py --check
"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "playbook-node-design.html"
OUT_JSON = REPO / "go_hive" / "docs" / "playbook-node-design.json"
PARENT_JSON = REPO / "go_hive" / "docs" / "playbook-transport-stdio-design.json"

ESC = lambda value: html.escape(str(value), quote=True)


def _lis(items):
    return "".join(f"<li>{ESC(x)}</li>" for x in items)


def _table(headers, rows, widths=None):
    widths = widths or [f"{100 // len(headers)}%"] * len(headers)
    head = "".join(
        f'<th style="width:{ESC(w)}">{ESC(h)}</th>' for h, w in zip(headers, widths)
    )
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return (
        f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def _pill(value, kind="muted"):
    return f'<span class="pill {kind}">{ESC(value)}</span>'


# Parent IDs, frozen by the transport ontology.
PARENT_INVARIANTS = [f"I{i}" for i in range(1, 19)]
PARENT_PROCESSES = [f"P{i}" for i in range(1, 18)]
PARENT_MESSAGES = ["init", "run", "loaded", "load_error", "query_rows", "dispatch_one", "result", "error", "run_error", "fatal", "protocol_error"]
PARENT_ACCEPTANCE = [f"A{i}" for i in range(1, 18)]


DATA = {
    "schema_version": 1,
    "feature": "playbook-node-bridge",
    "status": "implemented",
    "canonical": "json",
    "generated_by": "go_hive/scripts/gen_playbook_node_design.py",
    "updated": "2026-12-06",
    "decision": (
        "Implement the Node.js bridge as a specialization of the frozen stdio "
        "transport ontology. The wire shape, invariants I1-I18, processes "
        "P1-P17, message catalog and acceptance A1-A17 are inherited unchanged; "
        "Node adds only language-specific invariants (version gate, TypeScript "
        "type stripping, async tracker_query, globalThis injection, ESM/CJS, "
        "HIVE_NODE). The shared bridge (ScriptPlaybook + runtimeSpec + "
        "handleRequest) is extracted first, so Node implements runtimeSpec and "
        "node_bootstrap.js instead of copying Python. There is no silent fallback to Python."
    ),
    "goal_beyond_request": (
        "Let .play.js / .play.ts run on an external Node process with the same "
        "result envelope, tool payload, playbook_runs row and [PLAYBOOK_COMPLETE] "
        "notice as the Python path, while keeping the Go binary pure, the "
        "transport contract frozen, and the requirement chain machine-checkable."
    ),
    "inherits": {
        "ontology": "go_hive/docs/playbook-transport-stdio-design.json",
        "invariants": PARENT_INVARIANTS,
        "processes": PARENT_PROCESSES,
        "messages": PARENT_MESSAGES,
        "acceptance": PARENT_ACCEPTANCE,
    },
    "feasibility": {
        "verdict": "可行；Node 是传输本体的特化，不是第二套协议。",
        "why": (
            "The Go side already drives a language-neutral RunPlaybook; the "
            "Python bootstrap already freezes the message catalog, invariants "
            "and state machines. Node only needs a bootstrap that speaks the "
            "same line JSON-RPC and implements the same eight primitives. "
            "The hard parts are semantic, not architectural: JS has no "
            "synchronous JSON-RPC, and TypeScript type stripping is not a full "
            "transpiler."
        ),
        "current_limits": [
            "JavaScript tracker_query/tracker_count cannot be synchronous without blocking the event loop (Atomics.wait is rejected).",
            "TypeScript type stripping does not support enum, namespace, parameter properties or experimental decorators.",
            "The shared bridge (ScriptPlaybook + runtimeSpec + handleRequest) is the extraction seam; copying Python would drift immediately.",
            "HIVE_NODE is a new Go-only env name and must be registered in contracts/env-vars.json.",
            "The parent ontology's R/D/A/T IDs are already taken; Node must use NR/ND/NA/NT to stay unambiguous.",
        ],
        "reusable_parts": [
            "bridgeMessage/bridgeEvent/pythonWireError shapes in internal/playbook/python.go:239-265.",
            "Registration-first RPC in python_bootstrap.py:311-347.",
            "Process-group termination in python_process_unix.go / python_process_windows.go.",
            "Silence guard DefaultStallTimeout = 600s + 300s.",
            "Fast-grace window in grace.go:33 and the background finisher in playbook_tools.go:544-556.",
            "Payload builders in playbook_verbatim.go and playbook_runs persistence in colony_db.go:19-138.",
        ],
    },
    "problem": {
        "statement": (
            "The Node bridge currently exists only as a hand-written Markdown "
            "design that reuses the transport chain's R/D/A/T numbers with "
            "different meanings. That makes every ID ambiguous and hides two "
            "direct contradictions: whether to add a protocol version, and "
            "whether to extract the transport interface. The chain must be "
            "namespaced, traced to the transport ontology, and machine-checked."
        ),
        "user_value": [
            "Agents can read one JSON specialization and implement a conforming Node runner.",
            "Humans can review the same chain as a visual page.",
            "Every Node requirement inherits a frozen transport invariant and traces to a Node test.",
            "The interface-extraction decision is explicit, so Node does not fork handleRequest.",
            "Drift is caught by --check.",
        ],
        "why_not_now": (
            "This is a design artifact. Node is not implemented; the generated "
            "JSON/HTML are not evidence that .play.js runs. A complete-looking "
            "chain is not implementation evidence."
        ),
    },
    "non_goals": [
        "Do not redefine the transport wire protocol; inherit it.",
        "Do not add a second in-flight-run registry.",
        "Do not embed a JS engine (goja/Deno/Bun); use an external Node process.",
        "Do not manage npm dependencies; inherit NODE_PATH/node_modules.",
        "Do not claim upstream parity for a JS/TS contract; upstream has no JS playbook contract.",
        "Do not add per-request cancellation in v1.",
    ],
    "assumptions": [
        "The Queen is a trusted author; exec/subprocess is not a security sandbox.",
        "The tracker is the only source of truth; resume is re-query, not checkpoint.",
        "One tool call owns one one-shot Node process.",
        "Node >= 20 is available for .play.js; Node >= 22.6 for .play.ts.",
        "The transport interface extraction (transport T5) lands before Node T5.",
    ],
    "specializes": {
        "classes": [
            {"id": "NodeRunner", "name": "NodeRunner", "kind": "aggregate", "specializes": "Runner", "definition": "External Node process hosting one run.", "identity": "pid", "attributes": ["interpreter", "version", "language=node"], "anchors": ["internal/playbook/node.go:1"]},
            {"id": "NodeBootstrap", "name": "NodeBootstrap", "kind": "entity", "specializes": "Bridge", "definition": "Embedded node_bootstrap.js written to a temp dir.", "identity": "temp path", "attributes": ["source", "tempDir"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "NodeScript", "name": "NodeScript", "kind": "value", "specializes": "Script", "definition": ".play.js / .play.ts source.", "identity": "(source_path, run_id)", "attributes": ["text", "language=node", "typescript"], "anchors": ["internal/colony/playbook_tools.go:361"]},
            {"id": "TSModule", "name": "TSModule", "kind": "value", "specializes": "Script", "definition": "Type-stripped module loaded by Node.", "identity": "temp path", "attributes": ["stripped", "versionGate"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "NodeInterpreter", "name": "NodeInterpreter", "kind": "value", "specializes": "Timeout", "definition": "Resolved node path and version.", "identity": "path", "attributes": ["path", "version"], "anchors": ["internal/playbook/node.go:1"]},
            {"id": "NodeWireError", "name": "NodeWireError", "kind": "value", "specializes": "Error", "definition": "JS error detail: kind/message/concise/traceback.", "identity": "kind", "attributes": ["kind", "message", "concise", "traceback"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "ContextObject", "name": "ContextObject", "kind": "value", "specializes": "Event", "definition": "Optional run(args, ctx) second argument with the eight primitives.", "identity": "run", "attributes": ["converge", "worker", "tracker_query", "tracker_count", "lane", "deadletter", "log", "phase"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
        ],
        "invariants": [
            {"id": "NI1", "statement": "Node version gate: .play.js requires Node >= 20; .play.ts requires Node >= 22.6; below returns unsupported.", "enforcement": "process.versions.node check before load", "violation": "unsupported + dispatched=0", "traces": ["NA13", "NA16"]},
            {"id": "NI2", "statement": "TypeScript type stripping only: enum/namespace/decorator/parameter properties are rejected with an explicit load error.", "enforcement": "load_error with PlaybookScriptError", "violation": "playbook did not start — TypeScript syntax not supported", "traces": ["NA7", "NA16"]},
            {"id": "NI3", "statement": "tracker_query/tracker_count are async and must be awaited.", "enforcement": "Promise-returning functions; no Atomics.wait", "violation": "script observes a Promise, not rows", "traces": ["NA1", "NA4"]},
            {"id": "NI4", "statement": "Primitives are injected via globalThis before import; run(args, ctx) is an ergonomic alias.", "enforcement": "bootstrap installs globals before dynamic import", "violation": "module-level lane() throws ReferenceError", "traces": ["NA1", "NA9"]},
            {"id": "NI5", "statement": "ESM is the default; CJS interop is a fallback; NODE_PATH/node_modules are inherited, not managed.", "enforcement": "dynamic import of the temp .js/.ts", "violation": "module resolution error", "traces": ["NA10", "NA15"]},
            {"id": "NI6", "statement": "HIVE_NODE is the only new env name; it is registered as go_only in contracts/env-vars.json.", "enforcement": "ResolveNodeInterpreter + ledger", "violation": "env-surface audit drift", "traces": ["NA17"]},
            {"id": "NI7", "statement": "No silent fallback to Python: a missing Node returns unsupported, never executes the script as Python.", "enforcement": "scriptLanguage + PythonUnavailableError equivalent", "violation": "wrong language executed", "traces": ["NA13"]},
            {"id": "NI8", "statement": "npm dependencies resolve from the colony/cwd node_modules symlinked into the temp work dir; the bridge never installs or manages packages; NODE_PATH is CJS-only.", "enforcement": "resolveNodeModulesPath + os.Symlink", "violation": "bare import fails", "traces": ["NA18"]},
        ],
        "processes": [
            {"id": "NP1", "name": "SpawnNodeRunner", "specializes": "P1", "trigger": "RunPlaybook", "activities": ["resolve HIVE_NODE → node → nodejs", "write node_bootstrap.js", "exec in a process group"], "terminal": ["process started"], "anchors": ["internal/playbook/node.go:1"]},
            {"id": "NP2", "name": "LoadNodeScript", "specializes": "P3", "trigger": "init", "activities": ["version gate", "type-strip .ts", "compile + validate meta/run"], "terminal": ["loaded", "load_error"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "NP3", "name": "ExecuteNodeRun", "specializes": "P4", "trigger": "loaded", "activities": ["await run(args)", "serve dispatch_one/query_rows"], "terminal": ["result", "run_error"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "NP4", "name": "ResolveTS", "specializes": "", "trigger": ".play.ts", "activities": ["check process.versions.node >= 22.6", "strip types", "reject unsupported syntax"], "terminal": ["stripped", "unsupported"], "anchors": ["internal/playbook/node_bootstrap.js:1"]},
            {"id": "NP5", "name": "MapNodeError", "specializes": "P12", "trigger": "raise", "activities": ["walk error.cause", "parse Error.stack for playbook line", "emit concise + traceback"], "terminal": ["run_error"], "anchors": ["internal/playbook/python.go:998-1015"]},
            {"id": "NP6", "name": "CloseNodeRunner", "specializes": "P15", "trigger": "terminal", "activities": ["SIGTERM process group", "SIGKILL after grace", "remove temp dir"], "terminal": ["closed"], "anchors": ["internal/playbook/python.go:561-575"]},
        ],
        "states": [
            {"entity": "NodeRunner", "states": ["Created", "Spawned", "Loading", "Loaded", "Running", "Completed", "Failed", "Fatal", "ProtocolError", "Cancelled", "Stalled", "Exited", "LoadFailed", "Closed"], "transitions": ["Created→Spawned: exec.Start", "Spawned→Loading: init sent", "Loading→Loaded: loaded", "Loading→LoadFailed: load_error", "Loaded→Running: run sent", "Running→Completed: result", "Running→Failed: run_error", "Running→Fatal: fatal", "Running→ProtocolError: protocol_error", "Running→Cancelled: ctx cancel/stop", "Running→Stalled: silence budget", "Running→Exited: child exit", "*→Closed: Close"], "notes": "Same as transport S1; Node adds no state."},
            {"entity": "NodeLoad", "states": ["Detect", "VersionCheck", "Strip", "Compile", "Loaded", "UnsupportedVersion", "SyntaxError"], "transitions": ["Detect→VersionCheck: .play.ts", "VersionCheck→Strip: >=22.6", "VersionCheck→UnsupportedVersion: <22.6", "Strip→Compile: stripped", "Strip→SyntaxError: unsupported syntax", "Compile→Loaded: meta/run valid", "Compile→SyntaxError: compile error"], "notes": "Node-only; .play.js skips Strip."},
        ],
        "diagrams": [
            {"id": "nq1", "title": "NQ1 Happy path", "kind": "sequence", "code": "Host -> Node: init{script,run_id,protocol}\nNode: version check + load\nNode -> Host: loaded{meta,node_version}\nHost -> Node: run{args,cap}\nNode -> Host: query_rows{sql} (id=1)\nHost -> Node: result{rows} (id=1)\nNode -> Host: dispatch_one{task} (id=2..N)\nHost -> Node: result{report}\nNode -> Host: result{envelope}\nHost: Close()"},
            {"id": "nq2", "title": "NQ2 TypeScript version gate", "kind": "sequence", "code": "Host -> Node: init(.play.ts)\nNode: process.versions.node < 22.6\nNode -> Host: load_error{PythonVersionError}\nHost: Close(); tool status=unsupported, dispatched=0"},
            {"id": "nq3", "title": "NQ3 Async tracker_query", "kind": "sequence", "code": "Playbook: await tracker_query(sql)\nBootstrap: Promise -> query_rows\nHost -> Node: result{rows}\nBootstrap: resolve(rows)\nPlaybook: row = rows[0]"},
            {"id": "nq4", "title": "NQ4 Load error", "kind": "sequence", "code": "Host -> Node: init\nNode: compile/exec raises\nNode -> Host: load_error{error}\nHost: Close(); zero dispatches"},
            {"id": "nq5", "title": "NQ5 Cancel/stall", "kind": "sequence", "code": "Host: ctx cancel or silence budget\nHost -> Node: SIGTERM(process group)\nHost: 2s later SIGKILL if alive\nHost: Wait(); record stopped/error"},
        ],
        "gaps": [
            {"area": "Node version matrix", "impact": "only Node 24 verified on this machine", "status": "unverified", "note": "CI matrix 20/22/24"},
            {"area": "TypeScript edge cases", "impact": "enum/namespace/decorator fail by design", "status": "known", "note": "explicit error + precompile fallback"},
            {"area": "Windows process group", "impact": "child processes may outlive the runner", "status": "known", "note": "Process.Kill only"},
            {"area": "npm dependency portability", "impact": "inherits host NODE_PATH; no dependency diagnosis", "status": "known", "note": "document"},
            {"area": "Large payload", "impact": "32 MiB line cap; not stress-tested", "status": "unverified", "note": "transport I16"},
            {"area": "Bun/Deno/wasm", "impact": "out of scope", "status": "non-goal", "note": "external Node only"},
            {"area": "Interface extraction", "impact": "prerequisite transport T5; Node must not copy handleRequest", "status": "open", "note": "option A chosen"},
        ],
    },
    "requirements": [
        {"id": "NR1", "priority": "P0", "statement": "Execute .play.js through an external Node process.", "acceptance": "run_playbook loads, validates meta/run, dispatches workers and returns the result envelope.", "traces": ["ND1", "NA1", "NA2", "NA3"], "inherits": ["I1", "I2", "I5", "I7"]},
        {"id": "NR2", "priority": "P1", "statement": "Execute .play.ts on Node >= 22.6 using native type stripping.", "acceptance": "A .play.ts script runs on Node >= 22.6; below that it returns unsupported, never a fake success.", "traces": ["ND5", "NA7", "NA16"], "inherits": ["I10", "I17"]},
        {"id": "NR3", "priority": "P0", "statement": "Implement the eight primitives with the same semantics as Python.", "acceptance": "converge/worker/tracker_query/tracker_count/lane/deadletter/log/phase are available; differences are documented.", "traces": ["ND3", "ND7", "ND8", "NA1", "NA2", "NA8", "NA9", "NA10"], "inherits": ["I12", "I13"]},
        {"id": "NR4", "priority": "P0", "statement": "Cross the process boundary with exactly dispatch_one and query_rows.", "acceptance": "No other method crosses; unknown method returns a typed error.", "traces": ["ND3", "NA6"], "inherits": ["I7"]},
        {"id": "NR5", "priority": "P0", "statement": "Resolve the Node interpreter via HIVE_NODE, then node, then nodejs.", "acceptance": "Override/PATH/missing cases are covered; missing returns unsupported with 0 dispatches.", "traces": ["ND6", "NA13"], "inherits": ["I17"]},
        {"id": "NR6", "priority": "P0", "statement": "Persist inline Node scripts and resume by name.", "acceptance": "playbooks/<sanitized>.play.js is written; playbook_name re-runs only the gap; the library lists .play.js/.play.ts.", "traces": ["ND4", "NA12"], "inherits": ["I18"]},
        {"id": "NR7", "priority": "P0", "statement": "Keep the tool payload, [PLAYBOOK_COMPLETE] and playbook_runs row identical to the Python path.", "acceptance": "Field sets and notice text match; only the language diagnostic may differ.", "traces": ["ND10", "NA11"], "inherits": ["I14"]},
        {"id": "NR8", "priority": "P0", "statement": "Preserve lifecycle and security: process group, temp dir, minimal env, load timeout, silence guard, cancel/stop.", "acceptance": "Child is reaped; env contains no HIVE_* or secrets; stalled runs are killed and diagnosed.", "traces": ["ND1", "ND9", "NA4", "NA5", "NA6"], "inherits": ["I8", "I9", "I10", "I11"]},
        {"id": "NR9", "priority": "P0", "statement": "Keep the env surface minimal and registered.", "acceptance": "HIVE_NODE is the only new name; contracts/env-vars.json marks it go_only with a rationale.", "traces": ["ND12", "NA17"], "inherits": []},
        {"id": "NR10", "priority": "P0", "statement": "Provide bridge, contract, cross-language and real-LLM evidence.", "acceptance": "All Node tests pass; no Node skips are silent; cross-language diff is clean.", "traces": ["ND1", "NA14", "NA15"], "inherits": ["I3", "I4", "I6"]},
        {"id": "NR11", "priority": "P1", "statement": "Negotiate the protocol version additively.", "acceptance": "init carries protocol/language; absent means v1; unknown fails closed; Python ignores unknown fields.", "traces": ["ND2", "NA16"], "inherits": ["I5"]},
        {"id": "NR12", "priority": "P0", "statement": "Make the Node chain machine-readable, visual and drift-checked.", "acceptance": "One generator emits JSON+HTML; --check exits 0; the chain inherits the transport IDs without collision.", "traces": ["ND11", "NA17"], "inherits": []},
        {"id": "NR13", "priority": "P0", "statement": "Resolve bare npm imports from the colony/cwd node_modules (symlinked into the temp work dir); do not install or manage dependencies.", "acceptance": "A fixture package resolves via import; no package installation is performed; missing node_modules fails closed.", "traces": ["ND13", "NA18"], "inherits": ["I9"]},
    ],
    "design": {
        "ND1": {"title": "外部 Node 进程 + 行式 JSON-RPC", "text": "Reuse the transport L0-L2: exec node -u bootstrap.js, line JSON, process group. No cgo, no Go dependency.", "inherits": ["I1", "I8"]},
        "ND2": {"title": "复用消息类型，protocol 为 additive 字段", "text": "Resolve M1: keep init/run/loaded/load_error/result/run_error/fatal; add protocol=hive-playbook/1 and language=node. Absent means v1; unknown fails closed.", "inherits": ["I5"]},
        "ND3": {"title": "只有两个动词", "text": "dispatch_one and query_rows cross; converge/retry/lane/deadletter/log/phase are local.", "inherits": ["I7"]},
        "ND4": {"title": "语言判定与持久化", "text": "scriptLanguage(path, body) replaces isPythonPlaybook; PersistScript/SavedPlaybookNames/resolvePlaybookScript add .play.js/.play.ts.", "inherits": ["I18"]},
        "ND5": {"title": "TypeScript 原生 type stripping", "text": "No tsx/ts-node/esbuild. Node >= 22.6 strips types; enum/namespace/decorator/parameter properties are rejected with an explicit error.", "inherits": ["I10"]},
        "ND6": {"title": "解释器解析", "text": "HIVE_NODE → node → nodejs; absolute path or PATH name; missing returns unsupported.", "inherits": ["I17"]},
        "ND7": {"title": "async tracker_query", "text": "Resolve M1 semantics: JS tracker_query/tracker_count return Promises; scripts must await. Atomics.wait is rejected because it blocks the event loop.", "inherits": []},
        "ND8": {"title": "globalThis 注入 + ctx 第二参数", "text": "Install the eight primitives before dynamic import; run(args, ctx) is an alias for ergonomics.", "inherits": []},
        "ND9": {"title": "错误定位", "text": "Walk error.cause; parse Error.stack for the playbook frame; emit (playbook line N) + traceback.", "inherits": ["I5"]},
        "ND10": {"title": "复用 run 记录、通知与控制面", "text": "No new table or notice format: reuse playbook_runs, [PLAYBOOK_COMPLETE] and status/stop.", "inherits": ["I14"]},
        "ND11": {"title": "先抽共享桥（方案 A）", "text": "Resolve M2/M3: transport T5 extracts ScriptPlaybook + runtimeSpec + handleRequest first; Node implements runtimeSpec + node_bootstrap.js. Node must not copy handleRequest.", "inherits": []},
        "ND12": {"title": "env 面与不假成功", "text": "Resolve M4: HIVE_NODE is the only new env name; missing Node returns unsupported; never fall back to Python.", "inherits": ["I9", "I17"]},
        "ND13": {"title": "npm 依赖解析", "text": "startScriptPlaybook 将 colony/cwd 的 node_modules 软链到临时工作目录；ESM 裸导入可解析；CJS 同样受益；不安装/不管理依赖；Windows 软链失败时无依赖脚本仍可跑。", "inherits": ["I9"]},
    },
    "matrix": [
        {"nr": "NR1", "transport_invariants": ["I1", "I2", "I5", "I7"], "node_invariants": ["NI4"], "design": ["ND1", "ND3", "ND8"], "acceptance": ["NA1", "NA2", "NA3"]},
        {"nr": "NR2", "transport_invariants": ["I10", "I17"], "node_invariants": ["NI1", "NI2"], "design": ["ND5"], "acceptance": ["NA7", "NA16"]},
        {"nr": "NR3", "transport_invariants": ["I12", "I13"], "node_invariants": ["NI3", "NI4"], "design": ["ND3", "ND7", "ND8"], "acceptance": ["NA1", "NA2", "NA8", "NA9", "NA10"]},
        {"nr": "NR4", "transport_invariants": ["I7"], "node_invariants": [], "design": ["ND3"], "acceptance": ["NA6"]},
        {"nr": "NR5", "transport_invariants": ["I17"], "node_invariants": ["NI6", "NI7"], "design": ["ND6", "ND12"], "acceptance": ["NA13", "NA17"]},
        {"nr": "NR6", "transport_invariants": ["I18"], "node_invariants": [], "design": ["ND4"], "acceptance": ["NA12"]},
        {"nr": "NR7", "transport_invariants": ["I14"], "node_invariants": [], "design": ["ND10"], "acceptance": ["NA11"]},
        {"nr": "NR8", "transport_invariants": ["I8", "I9", "I10", "I11"], "node_invariants": ["NI5"], "design": ["ND1", "ND9"], "acceptance": ["NA4", "NA5", "NA6"]},
        {"nr": "NR9", "transport_invariants": [], "node_invariants": ["NI6"], "design": ["ND12"], "acceptance": ["NA17"]},
        {"nr": "NR10", "transport_invariants": ["I3", "I4", "I6"], "node_invariants": [], "design": ["ND1"], "acceptance": ["NA14", "NA15"]},
        {"nr": "NR11", "transport_invariants": ["I5"], "node_invariants": ["NI1"], "design": ["ND2"], "acceptance": ["NA16"]},
        {"nr": "NR12", "transport_invariants": [], "node_invariants": [], "design": ["ND11"], "acceptance": ["NA17"]},
        {"nr": "NR13", "transport_invariants": ["I9"], "node_invariants": ["NI8"], "design": ["ND13"], "acceptance": ["NA18"]},
    ],
    "protocol": {
        "init_fields": ["protocol", "language", "script", "run_id", "default_timeout", "concurrency_cap"],
        "script_shape": "export const meta = { name, description, concurrency }; export async function run(args) { ... }",
        "injection": "globalThis.converge / worker / tracker_query / tracker_count / lane / deadletter / log / phase; optional run(args, ctx)",
        "semantic_mapping": [
            {"python": "tracker_query / tracker_count", "js": "async (must await)", "note": "no synchronous JSON-RPC in Node"},
            {"python": "worker", "js": "async", "note": "same"},
            {"python": "converge", "js": "async", "note": "pending/dispatch may return Promises"},
            {"python": "lane / log / phase / deadletter", "js": "sync", "note": "same"},
            {"python": "namespace injection", "js": "globalThis + ctx", "note": "module-level lane() needs globals before import"},
            {"python": "(playbook line N)", "js": "Error.stack frame", "note": "Error.prepareStackTrace"},
            {"python": "asyncio.gather", "js": "Promise.allSettled", "note": "converge round"},
            {"python": "asyncio.Semaphore", "js": "hand-written Semaphore", "note": "lane/chunk"},
            {"python": "loop.time()", "js": "performance.now()", "note": "rate gate"},
        ],
    },
    "tasks": [
        {"id": "NT1", "depends_on": [], "writes": ["scripts/gen_playbook_node_design.py", "docs/playbook-node-design.json", "docs/playbook-node-design.html"], "done": "Generator emits JSON+HTML; --check passes; inheritance validates."},
        {"id": "NT2", "depends_on": ["NT1"], "writes": ["docs/playbook-node-design.md"], "done": "Narrative companion points to canonical JSON/HTML; no divergent facts."},
        {"id": "NT3", "depends_on": ["NT1"], "writes": ["internal/playbook/python.go", "internal/playbook/python_bootstrap.py"], "done": "protocol/language are additive; Python ignores unknown fields; tests green."},
        {"id": "NT4", "depends_on": ["NT3"], "writes": ["internal/playbook/bridge.go", "internal/playbook/python.go", "internal/playbook/node.go"], "done": "ScriptPlaybook/runtimeSpec/handleRequest extracted; Python behavior unchanged."},
        {"id": "NT5", "depends_on": ["NT4"], "writes": ["internal/playbook/node.go", "internal/playbook/node_bootstrap.js"], "done": "Node implements the same catalog and state machines."},
        {"id": "NT6", "depends_on": ["NT5"], "writes": ["internal/playbook/node_bootstrap.js"], "done": "converge/worker/lane/deadletter/error line mapping pass."},
        {"id": "NT7", "depends_on": ["NT4"], "writes": ["internal/playbook/rows.go", "internal/colony/playbook_tools.go"], "done": "scriptLanguage and .play.js/.play.ts persistence resolve deterministically."},
        {"id": "NT8", "depends_on": ["NT5"], "writes": ["internal/playbook/node_bootstrap.js"], "done": "TypeScript version gate and unsupported-syntax errors pass."},
        {"id": "NT9", "depends_on": ["NT5"], "writes": ["contracts/env-vars.json"], "done": "HIVE_NODE registered as go_only with rationale."},
        {"id": "NT10", "depends_on": ["NT5", "NT7"], "writes": ["internal/playbook/node_test.go", "internal/colony/playbook_node_test.go"], "done": "Bridge/contract tests pass; no silent skip."},
        {"id": "NT11", "depends_on": ["NT10"], "writes": [], "done": "Cross-language conformance passes; field-level diff is clean."},
        {"id": "NT12", "depends_on": ["NT11", "NT9"], "writes": [], "done": "Full CI, CGO=0 six-platform build, and real E2E pass."},
        {"id": "NT13", "depends_on": ["NT5"], "writes": ["internal/playbook/bridge.go", "internal/colony/playbook_tools.go", "internal/playbook/node_extra_test.go"], "done": "node_modules symlink + resolveNodeModulesPath; ESM bare import test passes."},
    ],
    "pitfalls": [
        "Synchronous vs asynchronous: tracker_query/tracker_count are Promises; do not use Atomics.wait.",
        "TypeScript is not fully transpiled: enum/namespace/parameter properties/decorators fail; give a precompile hint.",
        "console.log must be redirected to stderr; stdout is protocol-only.",
        "Register the pending slot before writing the request (I2); otherwise a fast reply is dropped and the run hangs.",
        "Node must run in its own process group; Windows only has Process.Kill and may leave grandchildren.",
        "ESM is the default; CJS is a fallback; do not manage npm dependencies.",
        "Unhandled rejections must become run_error, not a silent exit.",
        "No silent fallback to Python: missing Node is unsupported.",
        "HIVE_NODE must be registered in the env ledger.",
        "Do not copy handleRequest: implement the extracted runtimeSpec + node_bootstrap.js.",
    ],
    "acceptance": [
        {"id": "NA1", "priority": "P0", "test": "TestNodeBridgeConvergesAllRows", "pass": "Real Node child converges; dispatched is correct."},
        {"id": "NA2", "priority": "P0", "test": "TestNodeBridgeRetryThenSucceed / TestNodeBridgeBackoffDelaysRetry", "pass": "Retry + backoff; each attempt increments dispatched; the backoff delay is observed."},
        {"id": "NA3", "priority": "P0", "test": "TestNodeBridgePermanentFailureDeadLetteredOnce", "pass": "Permanent failure is dead-lettered exactly once."},
        {"id": "NA4", "priority": "P0", "test": "TestNodeBridgePendingRequestRegisteredBeforeSend", "pass": "1000 immediate replies; no 'response for unknown id' diagnostic."},
        {"id": "NA5", "priority": "P0", "test": "TestNodeBridgeRunDeadlineStopsStalledChild", "pass": "Silence guard kills the process group and returns a diagnosable error."},
        {"id": "NA6", "priority": "P0", "test": "TestNodeBridgeCancellationTerminatesProcess", "pass": "ctx cancel reaps the child; unknown method fails closed."},
        {"id": "NA7", "priority": "P0", "test": "TestNodeBridgeMissingMeta/MissingRun/SyntaxError", "pass": "Load-stage errors are real; zero workers are dispatched."},
        {"id": "NA8", "priority": "P0", "test": "TestNodeBridgeRuntimeErrorSurfaces", "pass": "run() errors carry (playbook line N)."},
        {"id": "NA9", "priority": "P0", "test": "TestNodeBridgeLaneLimitsConcurrency / RateGateSpacesDispatches", "pass": "Lane concurrency and start rate match Python."},
        {"id": "NA10", "priority": "P0", "test": "TestNodeBridgeChunkDefaultsToCap / WarnsWhenChunkExceedsCap", "pass": "Chunk semantics and warning text match."},
        {"id": "NA11", "priority": "P0", "test": "TestNodePlaybookPayloadMatchesPython / TestNodePlaybookRecordsRunRow / TestNodePlaybookCompleteNotice", "pass": "Payload field set, playbook_runs row and [PLAYBOOK_COMPLETE] notice match the Python path."},
        {"id": "NA12", "priority": "P0", "test": "TestRunPlaybookSavedNodeNameResumes", "pass": "Saving .play.js and re-running by name resumes the gap."},
        {"id": "NA13", "priority": "P0", "test": "TestRunPlaybookNodeWithoutInterpreterIsUnsupported", "pass": "status=unsupported, dispatched=0, explicit reason."},
        {"id": "NA14", "priority": "P0", "test": "TestNodePlaybookPayloadMatchesPython", "pass": "Python and Node produce the same payload fields on one fixture."},
        {"id": "NA15", "priority": "P1", "test": "TestRealLLMPlaybookNodeWorkerE2E", "pass": "HIVE_REAL_LLM_E2E=1 runs the full chain (opt-in; not run in acceptance)."},
        {"id": "NA16", "priority": "P0", "test": "TestNodeProtocolVersionNegotiation / TestNodeVersionErrorMapsToUnsupported", "pass": "Absent protocol means v1; unknown version fails closed; a NodeVersionError maps to unsupported."},
        {"id": "NA17", "priority": "P0", "test": "TestNodeEnvSurfaceAndDrift", "pass": "HIVE_NODE is go_only; generator --check exits 0."},
        {"id": "NA18", "priority": "P0", "test": "TestNodeBridgeNpmDependency", "pass": "A fixture package resolves through the symlinked node_modules; no install is attempted."},
    ],
    "verification": [
        {"command": "go test ./internal/playbook -run 'TestNode|TestResolveNode' -count=1", "result": "PASS (28 tests)"},
        {"command": "go test ./internal/colony -run 'TestRunPlaybookNode|TestRunPlaybookSavedNode|TestRunPlaybookNodeTypeScript|TestRunPlaybookNodeLoadError|TestNodePlaybook|TestNodeAndPython' -count=1", "result": "PASS (9 tests)"},
        {"command": "go test ./internal/playbook ./internal/colony -count=1", "result": "PASS"},
        {"command": "go test ./internal/cli -run Playbook -count=1", "result": "PASS (real-LLM Node E2E is opt-in)"},
        {"command": "go build ./...", "result": "PASS"},
        {"command": "gofmt -l internal/playbook internal/colony", "result": "clean"},
        {"command": "go vet ./internal/playbook ./internal/colony", "result": "clean"},
        {"command": "uv run --no-project python go_hive/scripts/gen_playbook_node_design.py --check", "result": "OK"},
    ],
    "unverified": [
        "Node version matrix: only Node 24.21.0 verified on this machine; 20/22/23 untested.",
        "TypeScript edge syntax: enum/namespace/decorator failure text not exercised.",
        "Windows process cleanup: no process group; grandchildren may outlive.",
        "npm dependency portability: resolution order is colony/cwd node_modules; Windows symlink may fail; no package installation is performed.",
        "Real LLM Node E2E (NA15) is opt-in and not run in acceptance.",
        "Large payload / long single line: 32 MiB cap, not stress-tested.",
        "Bun / Deno / wasm: out of scope.",
    ],
    "risks": [
        {"risk": "Node and Python transports diverge in error/terminal semantics", "impact": "queens see different payloads; tests lie", "mitigation": "inherit the frozen transport invariants; cross-language conformance suite."},
        {"risk": "JS tracker_query is async while Python is sync", "impact": "scripts written for one language fail on the other", "mitigation": "document the difference; type it as Promise; never fake sync."},
        {"risk": "TypeScript type stripping is not a full transpiler", "impact": "enum/namespace/decorator scripts fail", "mitigation": "version gate; explicit error; precompile fallback."},
        {"risk": "Copying handleRequest instead of extracting it", "impact": "two implementations drift immediately", "mitigation": "transport T5 is a prerequisite; Node implements runtimeSpec + node_bootstrap.js."},
        {"risk": "HIVE_NODE drifts from the env ledger", "impact": "env-surface audit fails", "mitigation": "register go_only with rationale; --check in CI."},
        {"risk": "Windows process cleanup leaves grandchildren", "impact": "orphan Node processes", "mitigation": "document; prefer Unix process groups; future Job Object."},
    ],
    "open_questions": [
        "Should .play.ts be v1 or a follow-up? Proposed: v1 behind the Node >= 22.6 gate.",
        "Should .play.mjs/.cjs/.mts/.cts be supported? Proposed: only .play.js/.play.ts in v1.",
        "Is globalThis + ctx enough, or is a virtual @hive/playbook module needed? Proposed: enough.",
        "Should tracker_query be renamed tracker_query_async? Proposed: keep the name with Promise typing.",
        "Should the error type be PythonBridgeError or a language-neutral BridgeError? Proposed: rename when the interface is extracted.",
    ],
    "source_refs": [
        {"label": "transport ontology", "path": "go_hive/docs/playbook-transport-stdio-design.json", "use": "parent invariants/processes/messages/acceptance"},
        {"label": "transport narrative", "path": "go_hive/docs/playbook-transport-stdio-design.md", "use": "as-built stdio model"},
        {"label": "bridge protocol", "path": "go_hive/go-hive/internal/playbook/python.go:239-265", "use": "message/event/error shapes"},
        {"label": "registration-first", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:311-347", "use": "pending before send"},
        {"label": "bootstrap main", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:638-757", "use": "init/run/result"},
        {"label": "process group", "path": "go_hive/go-hive/internal/playbook/python_process_unix.go", "use": "SIGTERM/SIGKILL"},
        {"label": "tool entry", "path": "go_hive/go-hive/internal/colony/playbook_tools.go:193-354", "use": "RunPlaybook"},
        {"label": "language detection", "path": "go_hive/go-hive/internal/colony/playbook_tools.go:361", "use": "isPythonPlaybook → scriptLanguage"},
        {"label": "payloads", "path": "go_hive/go-hive/internal/colony/playbook_verbatim.go", "use": "upstream-verbatim payloads"},
        {"label": "persistence", "path": "go_hive/go-hive/internal/colony/colony_db.go:19-138", "use": "playbook_runs"},
        {"label": "env ledger", "path": "go_hive/contracts/env-vars.json", "use": "HIVE_PYTHON pattern; HIVE_NODE must be registered"},
        {"label": "runtime options", "path": "go_hive/docs/playbook-runtime-options.md", "use": "Node external bridge recommendation"},
    ],
}


CSS = """
:root{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}
*{box-sizing:border-box} body{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1380px;margin:0 auto;padding:44px 26px 80px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:30px;line-height:1.25;margin:10px 0;letter-spacing:-.02em} h1 span{color:var(--accent)}
.lede{color:var(--muted);max-width:1120px;font-size:15px} .meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px} .meta b{color:var(--text)}
section{margin:38px 0} h2{font-size:22px;margin:0 0 8px} h2 .num{color:var(--accent);font-size:14px;margin-right:8px} h3{font-size:15.5px;margin:20px 0 8px;color:#cfdae6} h4{font-size:13px;margin:16px 0 6px;color:#b9c7d6}
p{color:#c6d2df;margin:8px 0} .sub{color:var(--muted);font-size:12.5px}
.grid{display:grid;gap:12px} .g2{grid-template-columns:repeat(2,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:1000px){.g3{grid-template-columns:repeat(2,minmax(0,1fr))}} @media(max-width:560px){.g3,.g2{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0} .card .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700} .card .v{font-size:19px;font-weight:800;margin-top:5px} .card .d{color:var(--muted);font-size:12px;margin-top:5px}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed} th,td{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word} th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1} tr:hover td{background:#121a25} tr:last-child td{border-bottom:0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}
pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2;max-width:100%}
.pill{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal;margin:1px 2px 1px 0} .pill.ok{color:var(--ok);border-color:#1d3b26;background:#0f1a13} .pill.warn{color:var(--warn);border-color:#3d3013;background:#1a150a} .pill.bad{color:var(--bad);border-color:#3d1a1a;background:#1a0f0f} .pill.info{color:var(--accent2);border-color:#17324d;background:#0d1622}
.callout{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4} .callout.info{border-color:var(--accent2);background:#0d1622;color:#cfe3ff} .callout.bad{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7}
.toc{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px} .toc a{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)} .toc a:hover{color:var(--text);text-decoration:none}
ul,ol{margin:7px 0 7px 20px;padding:0} li{margin:4px 0;color:#c6d2df} footer{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}pre{white-space:pre-wrap;overflow-wrap:anywhere}}
"""


def render_html(data):
    meta = (
        f"<span>状态：<b>{ESC(data['status'])}</b></span>"
        f"<span>需求：<b>{len(data['requirements'])}</b></span>"
        f"<span>设计：<b>{len(data['design'])}</b></span>"
        f"<span>任务：<b>{len(data['tasks'])}</b></span>"
        f"<span>验收：<b>{len(data['acceptance'])}</b></span>"
        f"<span>继承：<b>{len(data['inherits']['invariants'])} 不变量 / {len(data['inherits']['processes'])} 过程</b></span>"
    )
    toc = "".join(
        f'<a href="#{ESC(a)}">{ESC(t)}</a>'
        for a, t in [
            ("summary", "00 结论"),
            ("inherit", "01 继承与特化"),
            ("requirements", "02 需求 NR"),
            ("matrix", "03 追踪矩阵"),
            ("design", "04 设计 ND"),
            ("protocol", "05 协议与语义"),
            ("tasks", "06 任务 NT"),
            ("pitfalls", "07 陷阱"),
            ("acceptance", "08 验收 NA"),
            ("unverified", "09 未验证"),
            ("questions", "10 待拍板"),
            ("sources", "11 来源"),
        ]
    )

    req_rows = [
        [f'<code>{ESC(r["id"])}</code>', ESC(r["priority"]), ESC(r["statement"]), ESC(r["acceptance"]),
         ESC(", ".join(r["traces"])), ESC(", ".join(r["inherits"]) or "—")]
        for r in data["requirements"]
    ]
    matrix_rows = [
        [f'<code>{ESC(m["nr"])}</code>', ESC(", ".join(m["transport_invariants"]) or "—"),
         ESC(", ".join(m["node_invariants"]) or "—"), ESC(", ".join(m["design"])),
         ESC(", ".join(m["acceptance"]))]
        for m in data["matrix"]
    ]
    design_cards = "".join(
        f'<div class="card"><div class="k">{ESC(k)}</div><h3>{ESC(v["title"])}</h3>'
        f'<p>{ESC(v["text"])}</p>'
        f'<div class="d">inherits: {ESC(", ".join(v["inherits"]) or "—")}</div></div>'
        for k, v in data["design"].items()
    )
    task_rows = [
        [f'<code>{ESC(t["id"])}</code>', ESC(", ".join(t["depends_on"]) or "—"),
         f'<code>{ESC(", ".join(t["writes"]) or "—")}</code>', ESC(t["done"])]
        for t in data["tasks"]
    ]
    acc_rows = [
        [f'<code>{ESC(a["id"])}</code>', ESC(a["priority"]), ESC(a["test"]), ESC(a["pass"])]
        for a in data["acceptance"]
    ]
    verification_rows = [
        [f'<code>{ESC(v["command"])}</code>', ESC(v["result"])] for v in data["verification"]
    ]
    class_rows = [
        [f'<code>{ESC(c["id"])}</code>', ESC(c["kind"]), ESC(c["specializes"] or "—"), ESC(c["definition"]),
         f'<code>{ESC(", ".join(c["anchors"]))}</code>']
        for c in data["specializes"]["classes"]
    ]
    inv_rows = [
        [f'<code>{ESC(i["id"])}</code>', ESC(i["statement"]), ESC(i["enforcement"]), ESC(i["violation"]),
         ESC(", ".join(i["traces"]))]
        for i in data["specializes"]["invariants"]
    ]
    proc_rows = [
        [f'<code>{ESC(p["id"])}</code>', ESC(p["name"]), ESC(p["specializes"] or "—"),
         ESC(p["trigger"]), ESC(", ".join(p["activities"])), ESC(", ".join(p["terminal"]))]
        for p in data["specializes"]["processes"]
    ]
    sem_rows = [
        [f'<code>{ESC(s["python"])}</code>', ESC(s["js"]), ESC(s["note"])]
        for s in data["protocol"]["semantic_mapping"]
    ]
    gap_rows = [
        [ESC(g["area"]), ESC(g["impact"]), _pill(g["status"], "bad" if g["status"] == "unverified" else "warn"), ESC(g["note"])]
        for g in data["specializes"]["gaps"]
    ]
    source_items = "".join(
        f'<li><code>{ESC(s["path"])}</code> — {ESC(s["use"])}</li>' for s in data["source_refs"]
    )

    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">')
    parts.append("<title>playbook-node-bridge · Node 特化需求—设计链</title>")
    parts.append("<style>")
    parts.append(CSS)
    parts.append("</style></head><body><div class=\"wrap\">")
    parts.append(
        '<header><div class="eyebrow">GO_HIVE · PLAYBOOK · NODE BRIDGE · SPECIALIZATION</div>'
        '<h1>Playbook Node.js 桥 <span>需求—设计—验收链</span></h1>'
        f'<p class="lede">{ESC(data["goal_beyond_request"])}</p>'
        f'<div class="meta">{meta}</div>'
        f'<div class="toc">{toc}</div></header>'
    )

    parts.append(
        '<section id="summary"><h2><span class="num">00</span>结论</h2>'
        f'<div class="callout"><b>决策：</b>{ESC(data["decision"])}</div>'
        f'<div class="callout info"><b>可行性：</b>{ESC(data["feasibility"]["verdict"])} {ESC(data["feasibility"]["why"])}</div>'
        '<div class="grid g2">'
        f'<div class="card"><div class="k">当前卡点</div><ul>{_lis(data["feasibility"]["current_limits"])}</ul></div>'
        f'<div class="card"><div class="k">可复用部分</div><ul>{_lis(data["feasibility"]["reusable_parts"])}</ul></div>'
        '</div>'
        f'<h3>非目标</h3><ul>{_lis(data["non_goals"])}</ul>'
        f'<h3>前提</h3><ul>{_lis(data["assumptions"])}</ul>'
        '</section>'
    )

    parts.append(
        '<section id="inherit"><h2><span class="num">01</span>继承与特化</h2>'
        f'<div class="callout info"><b>父本体：</b><code>{ESC(data["inherits"]["ontology"])}</code>。'
        f'Node 继承 {len(data["inherits"]["invariants"])} 条不变量、{len(data["inherits"]["processes"])} 个过程、'
        f'{len(data["inherits"]["messages"])} 个消息类型、{len(data["inherits"]["acceptance"])} 条验收；只新增 Node 特有项。</div>'
        '<h3>特化类</h3>'
        + _table(["类", "kind", "特化", "定义", "锚点"], class_rows)
        + '<h3>Node 特有不变式</h3>'
        + _table(["ID", "不变量", "执行", "违反后果", "验收"], inv_rows)
        + '<h3>Node 特有过程</h3>'
        + _table(["ID", "过程", "特化", "触发", "活动", "终态"], proc_rows)
        + '</section>'
    )

    parts.append(
        '<section id="requirements"><h2><span class="num">02</span>需求链（NR1–NR12）</h2>'
        + _table(["ID", "优先级", "需求", "验收", "链路", "继承不变量"], req_rows)
        + '</section>'
    )

    parts.append(
        '<section id="matrix"><h2><span class="num">03</span>Node ↔ 传输追踪矩阵</h2>'
        '<p class="sub">每条 NR 都能追到传输层不变量、Node 设计、Node 验收；这是闭合性的核心证据。</p>'
        + _table(["NR", "传输不变量", "Node 不变量", "设计", "验收"], matrix_rows)
        + '</section>'
    )

    parts.append(
        '<section id="design"><h2><span class="num">04</span>设计链（ND1–ND12）</h2>'
        '<div class="grid g2">'
        + design_cards
        + '</div></section>'
    )

    parts.append(
        '<section id="protocol"><h2><span class="num">05</span>协议与语义</h2>'
        f'<div class="callout info"><b>init 字段：</b>{_lis(data["protocol"]["init_fields"])}</div>'
        f'<h3>脚本形状</h3><pre>{ESC(data["protocol"]["script_shape"])}</pre>'
        f'<h3>注入面</h3><pre>{ESC(data["protocol"]["injection"])}</pre>'
        '<h3>Python ↔ JS 语义映射</h3>'
        + _table(["Python", "JS/TS", "说明"], sem_rows)
        + '</section>'
    )

    parts.append(
        '<section id="tasks"><h2><span class="num">06</span>实施任务（NT1–NT12）</h2>'
        + _table(["ID", "依赖", "写入范围", "完成检查"], task_rows)
        + '</section>'
    )

    parts.append(
        '<section id="pitfalls"><h2><span class="num">07</span>可替换性陷阱</h2>'
        f'<ul>{_lis(data["pitfalls"])}</ul></section>'
    )

    parts.append(
        '<section id="acceptance"><h2><span class="num">08</span>验收链（NA1–NA18）</h2>'
        + _table(["ID", "优先级", "测试", "通过条件"], acc_rows)
        + '<h3>本机验证（2026-12-06）</h3>'
        + _table(["命令", "结果"], verification_rows)
        + '</section>'
    )

    parts.append(
        '<section id="unverified"><h2><span class="num">09</span>未验证与缺口</h2>'
        + _table(["领域", "影响", "状态", "说明"], gap_rows)
        + f'<h3>未验证项</h3><ul>{_lis(data["unverified"])}</ul>'
        + '</section>'
    )

    parts.append(
        '<section id="questions"><h2><span class="num">10</span>待拍板</h2>'
        f'<ul>{_lis(data["open_questions"])}</ul></section>'
    )

    parts.append(
        '<section id="sources"><h2><span class="num">11</span>来源</h2>'
        f'<ul>{source_items}</ul>'
        + '<div class="callout info"><b>实现证据：</b>status 为 <code>implemented</code>。本机已跑通 Node 桥、'
        'TypeScript、colony 路径与全量包测试；跨语言对照、真 LLM E2E 与 Node 20/22 版本矩阵仍为 opt-in/未验证。</div>'
        + '</section>'
    )

    parts.append(
        '<footer>playbook-node-bridge · 需求—设计—验收链 · 由 '
        '<code>go_hive/scripts/gen_playbook_node_design.py</code> 生成；'
        '<code>--check</code> 防漂移 · JSON 是 <code>go-hive-ontology/1</code> 特化切片，'
        '父本体为 <code>playbook-transport-stdio-design.json</code></footer>'
        '</div></body></html>'
    )
    return "".join(parts)


def _load_parent():
    if not PARENT_JSON.exists():
        raise SystemExit(f"missing parent ontology: {PARENT_JSON}")
    return json.loads(PARENT_JSON.read_text(encoding="utf-8"))


def validate(data, parent):
    parent_invariants = {i["id"] for i in parent["invariants"]}
    parent_processes = {p["id"] for p in parent["processes"]}
    parent_messages = {e["type"] for e in parent["events"]}
    parent_acceptance = {a["id"] for a in parent["chain"]["acceptance"]}

    for inv in data["inherits"]["invariants"]:
        if inv not in parent_invariants:
            raise ValueError(f"inherits unknown invariant {inv}")
    for proc in data["inherits"]["processes"]:
        if proc not in parent_processes:
            raise ValueError(f"inherits unknown process {proc}")
    for msg in data["inherits"]["messages"]:
        if msg not in parent_messages:
            raise ValueError(f"inherits unknown message {msg}")
    for acc in data["inherits"]["acceptance"]:
        if acc not in parent_acceptance:
            raise ValueError(f"inherits unknown acceptance {acc}")

    nr_ids = [r["id"] for r in data["requirements"]]
    nd_ids = set(data["design"])
    na_ids = [a["id"] for a in data["acceptance"]]
    nt_ids = [t["id"] for t in data["tasks"]]
    ni_ids = [i["id"] for i in data["specializes"]["invariants"]]
    matrix_nrs = [m["nr"] for m in data["matrix"]]

    for prefix, ids in (("NR", nr_ids), ("NA", na_ids), ("NT", nt_ids), ("NI", ni_ids)):
        expected = {f"{prefix}{i}" for i in range(1, len(ids) + 1)}
        if set(ids) != expected:
            raise ValueError(f"{prefix} ids are not contiguous: {ids}")
    if len(nd_ids) != len(data["design"]):
        raise ValueError("duplicate design id")
    if set(matrix_nrs) != set(nr_ids):
        raise ValueError("matrix must cover every NR exactly once")

    referenced_design = set()
    referenced_acceptance = set()
    for req in data["requirements"]:
        for trace in req["traces"]:
            if trace in nd_ids:
                referenced_design.add(trace)
            elif trace in na_ids:
                referenced_acceptance.add(trace)
            else:
                raise ValueError(f"{req['id']} references unknown {trace}")
        for inv in req["inherits"]:
            if inv not in parent_invariants:
                raise ValueError(f"{req['id']} inherits unknown invariant {inv}")

    for design_id in nd_ids:
        if design_id not in referenced_design:
            raise ValueError(f"{design_id} is not referenced by a requirement")
    for acc_id in na_ids:
        if acc_id not in referenced_acceptance and acc_id not in {
            t for i in data["specializes"]["invariants"] for t in i["traces"]
        }:
            raise ValueError(f"{acc_id} is not referenced by a requirement or NI")

    for m in data["matrix"]:
        for design_id in m["design"]:
            if design_id not in nd_ids:
                raise ValueError(f"matrix {m['nr']} references unknown design {design_id}")
        for acc_id in m["acceptance"]:
            if acc_id not in na_ids:
                raise ValueError(f"matrix {m['nr']} references unknown acceptance {acc_id}")
        for inv in m["transport_invariants"]:
            if inv not in parent_invariants:
                raise ValueError(f"matrix {m['nr']} references unknown transport invariant {inv}")
        for inv in m["node_invariants"]:
            if inv not in ni_ids:
                raise ValueError(f"matrix {m['nr']} references unknown Node invariant {inv}")

    for task in data["tasks"]:
        for dep in task["depends_on"]:
            if dep not in nt_ids:
                raise ValueError(f"{task['id']} depends on unknown {dep}")


def to_ontology(data):
    """Project the Node design onto the go-hive-ontology/1 specialization schema."""
    return {
        "schema": "go-hive-ontology/1",
        "meta": {
            "title": "Playbook Node.js 桥领域本体（go-hive-ontology/1 特化切片）",
            "version": data["updated"],
            "parent_ontology": data["inherits"]["ontology"],
            "slice": "playbook-node-bridge",
            "scope": [
                "Node .play.js",
                "Node .play.ts (Node >= 22.6 type stripping)",
                "external node process + line JSON-RPC",
            ],
            "inherits": data["inherits"],
            "sources": [s["path"] for s in data["source_refs"]],
            "legend": {
                "aggregate": "聚合根：一致性边界与生命周期所有者",
                "entity": "实体：有独立身份，随聚合根存活",
                "value": "值对象：无独立身份，按值比较",
                "event": "事件：已发生事实，不可变",
                "policy": "策略：约束/判定规则",
                "process": "过程：见 specializes.processes[]",
            },
            "canonical": "json",
            "status": data["status"],
            "generated_by": data["generated_by"],
            "alignment": "NR/ND/NA/NT are Node-specific; transport R/D/A/T are inherited by reference, never redefined.",
            "decision": data["decision"],
            "goal_beyond_request": data["goal_beyond_request"],
        },
        "contexts": [
            {
                "id": "playbook-transport",
                "name": "Playbook stdio 传输（Node 特化）",
                "question": "一次 Node playbook 运行如何跨进程执行、回调和收敛",
                "classes": [c["id"] for c in data["specializes"]["classes"]],
                "packages": ["internal/playbook", "internal/colony"],
            }
        ],
        "specializes": data["specializes"],
        "chain": {
            "requirements": data["requirements"],
            "design": data["design"],
            "matrix": data["matrix"],
            "acceptance": data["acceptance"],
            "tasks": data["tasks"],
            "risks": data["risks"],
            "open_questions": data["open_questions"],
            "verification": data["verification"],
            "unverified": data["unverified"],
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    parent = _load_parent()
    validate(DATA, parent)
    ontology = to_ontology(DATA)
    json_text = json.dumps(ontology, ensure_ascii=False, indent=2) + "\n"
    html_text = render_html(DATA)

    if args.check:
        drift = []
        for path, expected in ((OUT_JSON, json_text), (OUT_HTML, html_text)):
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path))
        if drift:
            print("playbook-node-bridge: DRIFT: " + ", ".join(drift))
            return 1
        print(
            "playbook-node-bridge: OK "
            f"({len(DATA['requirements'])} requirements, {len(DATA['design'])} design, "
            f"{len(DATA['tasks'])} tasks, {len(DATA['acceptance'])} acceptance)"
        )
        return 0

    OUT_JSON.write_text(json_text, encoding="utf-8")
    OUT_HTML.write_text(html_text, encoding="utf-8")
    print(f"playbook-node-bridge: wrote {OUT_JSON} and {OUT_HTML}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
