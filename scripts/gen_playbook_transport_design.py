#!/usr/bin/env python3
"""Generate the Playbook stdio transport ontology + process-ontology design.

The DATA object is the single source of truth. Outputs:
  - go_hive/docs/playbook-transport-stdio-design.json   (agent-facing go-hive-ontology/1 slice)
  - go_hive/docs/playbook-transport-stdio-design.html   (human-facing visual page)

The JSON is projected onto the repository's project ontology schema
(go_hive/architecture/ontology.json, schema "go-hive-ontology/1") so agents can
consume it alongside the project-wide ontology. The HTML renders the richer
model with the same facts.

This is a design artifact. It models the existing Python `.play.py` stdio bridge
as-built and freezes the ontology that Node and HTTP transports must reuse. It
does not claim any new transport is implemented.

Run:
  uv run --no-project python go_hive/scripts/gen_playbook_transport_design.py
  uv run --no-project python go_hive/scripts/gen_playbook_transport_design.py --check
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "playbook-transport-stdio-design.html"
OUT_JSON = REPO / "go_hive" / "docs" / "playbook-transport-stdio-design.json"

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


def _code(value):
    return f"<code>{ESC(value)}</code>"


def _pill(value, kind="muted"):
    return f'<span class="pill {kind}">{ESC(value)}</span>'


def _pre(value):
    return f"<pre>{ESC(value)}</pre>"


# ---------------------------------------------------------------------------
# DATA — the single source of truth
# ---------------------------------------------------------------------------

DATA = {
    "schema_version": 1,
    "feature": "playbook-transport-stdio",
    "status": "design",
    "canonical": "json",
    "generated_by": "go_hive/scripts/gen_playbook_transport_design.py",
    "baseline": "dev branch; Python .play.py stdio bridge as-built",
    "updated": "2026-12-06",
    "decision": (
        "Freeze the stdio transport as a layered, transport-neutral ontology. "
        "The Host owns one one-shot Runner process per run; the Runner hosts one "
        "Run; only dispatch_one and query_rows cross the process boundary. "
        "Python and Node bootstraps share the same message catalog, invariants "
        "and state machines; HTTP replaces only L1/L2 and keeps L3/L4 intact. "
        "This page models the existing Python implementation as-built and does "
        "not claim any new transport is implemented."
    ),
    "goal_beyond_request": (
        "Give agents a machine-readable ontology (entities, relations, "
        "invariants, state machines, processes, messages, sequences) and give "
        "humans a visual requirements→design→acceptance chain, so the Node "
        "bridge and the future HTTP transport are implemented against one frozen "
        "contract instead of ad-hoc copies."
    ),
    "feasibility": {
        "verdict": "可行；现有 Python 桥已经是这套本体的 as-built 实现。",
        "why": (
            "The Go side already drives a transport-neutral RunPlaybook; the "
            "Python bootstrap already implements the eight primitives locally and "
            "crosses the process boundary with exactly two callables. What is "
            "missing is a frozen, machine-readable model that Node and HTTP can "
            "reuse. This page supplies that model and pins the as-built evidence "
            "to code anchors."
        ),
        "current_limits": [
            "The stdio protocol has no explicit protocol version field; a second language would silently guess compatibility.",
            "The bridge message type conflates Response.result and Event.result; the discriminator is type-vs-id, not a schema.",
            "Python tracker_query is synchronous; Node has no synchronous JSON-RPC, so the JS contract must be async.",
            "The two in-flight-run registries (colony playbookRunRegistry vs playbook runningEntries) are not unified; a transport must not add a third.",
            "There is no per-request cancellation; only run-level context cancellation exists.",
        ],
        "reusable_parts": [
            "bridgeMessage / bridgeEvent / pythonWireError shapes in internal/playbook/python.go:239-265.",
            "Registration-first RPC in python_bootstrap.py:311-347 (the historical P0 fix).",
            "Silence guard DefaultStallTimeout = 600s + 300s in python.go:72,915-984.",
            "Process-group termination in python_process_unix.go / python_process_windows.go.",
            "Fast-grace window in grace.go:33 and the background finisher in playbook_tools.go:544-556.",
            "Payload builders in playbook_verbatim.go and playbook_runs persistence in colony_db.go:19-138.",
        ],
    },
    "problem": {
        "statement": (
            "The stdio bridge exists but is described only in prose and code. "
            "Adding Node or HTTP without a frozen model invites three divergent "
            "protocols: different error shapes, different terminal semantics, "
            "different timeout rules, and different id-correlation bugs. The "
            "model must be explicit before a second implementation exists."
        ),
        "user_value": [
            "Agents can read one JSON file and implement a conforming runner without reverse-engineering Python.",
            "Humans can review the same model as a visual page with tables and diagrams.",
            "Node and HTTP reuse the same invariants, message catalog and state machines.",
            "Every requirement traces to a design decision and an acceptance criterion.",
            "As-built evidence stays anchored to file:line, so drift is detectable.",
        ],
        "why_not_now": (
            "This is a design artifact, not an implementation. The Python bridge "
            "is the only as-built transport; Node and HTTP remain unconfirmed. "
            "A complete-looking model is not evidence that a second transport "
            "runs."
        ),
    },
    "non_goals": [
        "Do not design the HTTP topology here; the second direction is unconfirmed.",
        "Do not add new language primitives; the eight primitives come from upstream PlaybookRun.",
        "Do not change tool payloads or playbook_runs schema.",
        "Do not claim upstream parity for a JS/TS contract; upstream has no JS playbook contract.",
        "Do not introduce per-request cancellation in v1.",
    ],
    "assumptions": [
        "The Queen is a trusted author; exec/subprocess is not a security sandbox.",
        "The tracker is the only source of truth; resume is re-query, not checkpoint.",
        "One tool call owns one one-shot Runner process.",
        "The Host is the only component that can answer query_rows/dispatch_one.",
        "Node 22.6+ is available when .play.ts is requested; otherwise the run is unsupported.",
    ],
    "layers": [
        {"id": "L0", "name": "OS", "owns": "exec, stdin/stdout pipes, process group, SIGTERM/SIGKILL, temp dir", "must_not": "interpret JSON"},
        {"id": "L1", "name": "Framing", "owns": "UTF-8 line-delimited JSON, LF, max 32 MiB per line", "must_not": "hold business state"},
        {"id": "L2", "name": "Protocol", "owns": "message catalog, id correlation, direction, terminality", "must_not": "implement converge"},
        {"id": "L3", "name": "Session", "owns": "runner lifecycle, load/run, timeouts, cancellation, silence guard", "must_not": "implement worker semantics"},
        {"id": "L4", "name": "Business Runtime", "owns": "PlaybookRun: converge/worker/lane/deadletter/log/phase", "must_not": "read/write pipes directly"},
        {"id": "L5", "name": "Host Adapter", "owns": "RunPlaybook, dispatchOne, queryRowsForBinding, tool payload", "must_not": "become transport-aware"},
    ],
    "entities": [
        {"id": "E01", "name": "Host", "layer": "L5", "definition": "Go-side executor: RunPlaybook / playbookRuntime.", "identity": "process + run_id", "attributes": ["binding", "runID"], "relations": ["owns 1 Runner"], "lifetime": "one run"},
        {"id": "E02", "name": "Runner", "layer": "L3", "definition": "External interpreter process (Python or Node bootstrap).", "identity": "pid", "attributes": ["interpreter", "version", "language"], "relations": ["hosts 1 Run"], "lifetime": "process"},
        {"id": "E03", "name": "Bridge", "layer": "L1-L2", "definition": "stdin/stdout pipes plus the line protocol.", "identity": "(stdin, stdout)", "attributes": ["maxLineBytes"], "relations": ["connects Host and Runner"], "lifetime": "process"},
        {"id": "E04", "name": "Frame", "layer": "L1", "definition": "One UTF-8 JSON object on one line.", "identity": "line ordinal", "attributes": ["bytes", "raw"], "relations": ["contains 1 Message"], "lifetime": "transient"},
        {"id": "E05", "name": "Message", "layer": "L2", "definition": "Parsed Frame: a Request, Response or Event.", "identity": "type or id", "attributes": ["type", "id", "method", "params", "result", "error"], "relations": ["is Request, Response or Event"], "lifetime": "transient"},
        {"id": "E06", "name": "Request", "layer": "L2", "definition": "Runner-to-Host call.", "identity": "id (int64, monotonic per run)", "attributes": ["method", "params"], "relations": ["exactly 1 Response"], "lifetime": "unanswered"},
        {"id": "E07", "name": "Response", "layer": "L2", "definition": "Host-to-Runner answer.", "identity": "id", "attributes": ["result or error"], "relations": ["answers 1 Request"], "lifetime": "transient"},
        {"id": "E08", "name": "Event", "layer": "L2", "definition": "Runner-to-Host control or terminal event.", "identity": "type", "attributes": ["type", "meta", "result", "error"], "relations": ["may be terminal"], "lifetime": "transient"},
        {"id": "E09", "name": "Error", "layer": "L2-L5", "definition": "Typed failure carried in an Event or tool payload.", "identity": "kind", "attributes": ["kind", "message", "concise", "traceback"], "relations": ["embedded in Event"], "lifetime": "transient"},
        {"id": "E10", "name": "Timeout", "layer": "L3", "definition": "Named budget guarding a phase.", "identity": "name", "attributes": ["load", "worker", "stall", "grace", "kill"], "relations": ["guards Run"], "lifetime": "run"},
        {"id": "E11", "name": "Cancellation", "layer": "L3", "definition": "Context cancellation or stop action.", "identity": "ctx", "attributes": ["reason"], "relations": ["terminates Runner"], "lifetime": "run"},
        {"id": "E12", "name": "Run", "layer": "L4", "definition": "One playbook execution.", "identity": "run_id", "attributes": ["status", "dispatched", "deadletter"], "relations": ["1 Script", "1 Meta", "0..N Lane", "0..N Dispatch", "1 DeadLetter", "1 Log", "0..1 Phase"], "lifetime": "until terminal"},
        {"id": "E13", "name": "Script", "layer": "L4", "definition": "Playbook source text.", "identity": "(source_path, run_id)", "attributes": ["text", "language"], "relations": ["defines Meta and run()"], "lifetime": "run"},
        {"id": "E14", "name": "Meta", "layer": "L4", "definition": "Script metadata.", "identity": "name", "attributes": ["name", "description", "concurrency"], "relations": ["constrains Run"], "lifetime": "run"},
        {"id": "E15", "name": "Dispatch", "layer": "L4", "definition": "One worker dispatch.", "identity": "(run_id, seq)", "attributes": ["task", "opts"], "relations": ["produces 1 Worker", "1 Report"], "lifetime": "attempt"},
        {"id": "E16", "name": "Worker", "layer": "L4", "definition": "Colony worker spawned for a dispatch.", "identity": "worker_id", "attributes": ["status", "report"], "relations": ["belongs to 1 Dispatch"], "lifetime": "worker"},
        {"id": "E17", "name": "Report", "layer": "L4", "definition": "Terminal worker report.", "identity": "worker_id", "attributes": ["status", "data", "error"], "relations": ["answers 1 Dispatch"], "lifetime": "transient"},
        {"id": "E18", "name": "Lane", "layer": "L4", "definition": "Concurrency and start-rate group.", "identity": "(run_id, name)", "attributes": ["concurrency", "rate_per_min"], "relations": ["gates Dispatch"], "lifetime": "run"},
        {"id": "E19", "name": "DeadLetter", "layer": "L4", "definition": "Unresolved rows after convergence.", "identity": "run_id", "attributes": ["items"], "relations": ["collects remaining rows"], "lifetime": "run"},
        {"id": "E20", "name": "Log", "layer": "L4", "definition": "Ordered log lines.", "identity": "(run_id, index)", "attributes": ["text"], "relations": ["belongs to Run"], "lifetime": "run"},
        {"id": "E21", "name": "Phase", "layer": "L4", "definition": "Current phase label.", "identity": "run_id", "attributes": ["title"], "relations": ["belongs to Run"], "lifetime": "run"},
        {"id": "E22", "name": "Tracker", "layer": "L4", "definition": "SQLite fact source.", "identity": "binding", "attributes": ["tracker.db"], "relations": ["answers query_rows"], "lifetime": "colony"},
        {"id": "E23", "name": "PlaybookRunRow", "layer": "L5", "definition": "Persisted run record in colony.db.", "identity": "run_id", "attributes": ["status", "result_json", "logs_json"], "relations": ["persists Run"], "lifetime": "permanent"},
    ],
    "relations": [
        {"from": "Host", "to": "Runner", "cardinality": "1:1", "note": "one-shot process per tool call"},
        {"from": "Runner", "to": "Run", "cardinality": "1:1", "note": "bootstrap loads one script and runs one run()"},
        {"from": "Run", "to": "Script", "cardinality": "1:1", "note": ""},
        {"from": "Run", "to": "Meta", "cardinality": "1:1", "note": ""},
        {"from": "Run", "to": "Lane", "cardinality": "1:0..N", "note": ""},
        {"from": "Run", "to": "Dispatch", "cardinality": "1:0..N", "note": ""},
        {"from": "Dispatch", "to": "Worker", "cardinality": "1:1", "note": "size-1 batch; WorkerSeq disambiguates peers"},
        {"from": "Dispatch", "to": "Report", "cardinality": "1:1", "note": ""},
        {"from": "Run", "to": "DeadLetter", "cardinality": "1:1", "note": ""},
        {"from": "Run", "to": "Log", "cardinality": "1:1", "note": ""},
        {"from": "Run", "to": "Phase", "cardinality": "1:0..1", "note": ""},
        {"from": "Request", "to": "Response", "cardinality": "1:1", "note": "by id; duplicate is a protocol error"},
        {"from": "Frame", "to": "Message", "cardinality": "1:1", "note": ""},
        {"from": "Lane", "to": "Dispatch", "cardinality": "1:0..N", "note": "gated"},
        {"from": "Tracker", "to": "Request", "cardinality": "1:0..N", "note": "query_rows only"},
        {"from": "Run", "to": "PlaybookRunRow", "cardinality": "1:1", "note": "recorded exactly once"},
    ],
    "types": [
        {"name": "Id", "definition": "int64", "constraint": "positive; monotonic per run; starts at 1"},
        {"name": "Method", "definition": "enum", "constraint": "query_rows | dispatch_one"},
        {"name": "EventType", "definition": "enum", "constraint": "loaded | load_error | result | run_error | fatal | protocol_error"},
        {"name": "RunStatus", "definition": "enum", "constraint": "completed | failed | started | stopped | unsupported"},
        {"name": "WorkerStatus", "definition": "enum", "constraint": "success | partial | failed | timeout | stopped"},
        {"name": "Language", "definition": "enum (proposed)", "constraint": "python | node"},
        {"name": "Protocol", "definition": "string (proposed)", "constraint": "hive-playbook/1"},
        {"name": "WireError", "definition": "object", "constraint": "kind, message, concise, traceback"},
        {"name": "RunEnvelope", "definition": "object", "constraint": "meta, result, logs, deadletter, dispatched"},
    ],
    "invariants": [
        {"id": "I1", "statement": "stdout carries only protocol; script print()/console.log() goes to stderr.", "basis": "bootstrap redirect", "violation": "non-JSON line -> protocol_error", "traces": ["A1"]},
        {"id": "I2", "statement": "Register the pending slot before writing the request.", "basis": "python_bootstrap.py:311-347", "violation": "reply dropped -> permanent wait (historical P0)", "traces": ["A2"]},
        {"id": "I3", "statement": "Every Request has exactly one Response.", "basis": "protocol definition", "violation": "duplicate/missing -> protocol_error or stall", "traces": ["A3"]},
        {"id": "I4", "statement": "loaded precedes run.", "basis": "bootstrap main()", "violation": "out of order -> fatal", "traces": ["A4"]},
        {"id": "I5", "statement": "Every Run has exactly one terminal event.", "basis": "Execute event loop", "violation": "no terminal -> silence guard", "traces": ["A5"]},
        {"id": "I6", "statement": "No messages after a terminal event.", "basis": "Execute returns", "violation": "late message ignored or error", "traces": ["A5"]},
        {"id": "I7", "statement": "Only dispatch_one and query_rows cross the process boundary.", "basis": "handleRequest default", "violation": "unknown method -> error", "traces": ["A6"]},
        {"id": "I8", "statement": "The child runs in its own process group; SIGTERM then SIGKILL.", "basis": "python_process_unix.go", "violation": "orphan process", "traces": ["A7"]},
        {"id": "I9", "statement": "The child gets a minimal environment; no HIVE_* or secrets.", "basis": "pythonChildEnv", "violation": "credential leak", "traces": ["A8"]},
        {"id": "I10", "statement": "Load is synchronous and bounded at 120s.", "basis": "pythonLoadTimeout", "violation": "module-level infinite loop parks the caller", "traces": ["A9"]},
        {"id": "I11", "statement": "run has no total cap but a silence guard (default 900s).", "basis": "DefaultStallTimeout", "violation": "bridge deadlock parks the caller", "traces": ["A10"]},
        {"id": "I12", "statement": "Worker retries cover lifecycle failures only.", "basis": "Worker()", "violation": "duplicate side effects", "traces": ["A11"]},
        {"id": "I13", "statement": "A permanent failure is dead-lettered exactly once.", "basis": "Converge() end", "violation": "duplicate dead letters", "traces": ["A12"]},
        {"id": "I14", "statement": "A run is recorded exactly once in playbook_runs.", "basis": "recordPlaybookRun", "violation": "duplicate or missing row", "traces": ["A13"]},
        {"id": "I15", "statement": "The colony cap is raised to max(original, concurrency) and restored.", "basis": "runPythonPlaybook", "violation": "concurrency leak", "traces": ["A14"]},
        {"id": "I16", "statement": "One protocol line is at most 32 MiB; stderr tail is at most 64 KiB.", "basis": "handleLine / pythonTailBuffer", "violation": "memory blow-up", "traces": ["A15"]},
        {"id": "I17", "statement": "A missing interpreter yields unsupported with zero dispatches.", "basis": "ResolvePythonInterpreter", "violation": "fake success", "traces": ["A16"]},
        {"id": "I18", "statement": "Saved-name resolution is deterministic: .play.json then .play.py then .play.js then .play.ts.", "basis": "resolvePlaybookScript", "violation": "silently changes the entry", "traces": ["A17"]},
    ],
    "state_machines": [
        {
            "id": "S1",
            "name": "Runner",
            "initial": "Created",
            "terminal": ["Completed", "Failed", "Fatal", "ProtocolError", "Cancelled", "Stalled", "Exited", "LoadFailed"],
            "transitions": [
                {"from": "Created", "to": "Spawned", "event": "exec.Start"},
                {"from": "Spawned", "to": "Loading", "event": "init sent"},
                {"from": "Loading", "to": "Loaded", "event": "loaded"},
                {"from": "Loading", "to": "LoadFailed", "event": "load_error"},
                {"from": "Loaded", "to": "Running", "event": "run sent"},
                {"from": "Running", "to": "Completed", "event": "result"},
                {"from": "Running", "to": "Failed", "event": "run_error"},
                {"from": "Running", "to": "Fatal", "event": "fatal"},
                {"from": "Running", "to": "ProtocolError", "event": "protocol_error"},
                {"from": "Running", "to": "Cancelled", "event": "ctx cancel / stop"},
                {"from": "Running", "to": "Stalled", "event": "silence budget"},
                {"from": "Running", "to": "Exited", "event": "child exit"},
                {"from": "Completed", "to": "Closed", "event": "Close"},
                {"from": "Failed", "to": "Closed", "event": "Close"},
                {"from": "LoadFailed", "to": "Closed", "event": "Close"},
            ],
        },
        {
            "id": "S2",
            "name": "Request",
            "initial": "Registered",
            "terminal": ["Answered", "Failed", "TimedOut", "Dropped"],
            "transitions": [
                {"from": "Registered", "to": "Sent", "event": "write"},
                {"from": "Sent", "to": "Answered", "event": "host result"},
                {"from": "Sent", "to": "Failed", "event": "host error"},
                {"from": "Sent", "to": "TimedOut", "event": "parent silence"},
                {"from": "Registered", "to": "Dropped", "event": "cancel before send"},
            ],
        },
        {
            "id": "S3",
            "name": "WorkerDispatch",
            "initial": "Pending",
            "terminal": ["Done", "Failed", "DeadLettered"],
            "transitions": [
                {"from": "Pending", "to": "Spawned", "event": "lane gate + rate gate"},
                {"from": "Spawned", "to": "Running", "event": "worker running"},
                {"from": "Running", "to": "Done", "event": "success/partial"},
                {"from": "Running", "to": "Failed", "event": "failed/timeout/stopped/no report"},
                {"from": "Failed", "to": "Spawned", "event": "attempt < attempts (retry)"},
                {"from": "Failed", "to": "DeadLettered", "event": "converge end still pending"},
            ],
        },
        {
            "id": "S4",
            "name": "RunOutcome",
            "initial": "Running",
            "terminal": ["Completed", "Failed", "Stopped", "Unsupported", "Cancelled", "Stalled"],
            "transitions": [
                {"from": "Running", "to": "Completed", "event": "normal return"},
                {"from": "Running", "to": "Failed", "event": "load/run/concurrency error"},
                {"from": "Running", "to": "Stopped", "event": "stop action"},
                {"from": "Running", "to": "Unsupported", "event": "no interpreter"},
                {"from": "Running", "to": "Cancelled", "event": "ctx cancel"},
                {"from": "Running", "to": "Stalled", "event": "silence guard"},
            ],
        },
    ],
    "processes": [
        {"id": "P1", "name": "SpawnRunner", "trigger": "RunPlaybook", "input": "interpreter, script, run_id", "output": "Runner", "pre": "binding valid", "post": "process group, temp dir, minimal env", "concurrency": "1", "traces": ["A7", "A8", "A16"]},
        {"id": "P2", "name": "Init", "trigger": "P1", "input": "script, run_id, timeouts, cap", "output": "init frame", "pre": "—", "post": "write succeeds or BridgeError", "concurrency": "1", "traces": ["A3"]},
        {"id": "P3", "name": "Load", "trigger": "P2", "input": "script", "output": "loaded / load_error", "pre": "reader thread started", "post": "meta/run validated", "concurrency": "1", "traces": ["A4", "A9"]},
        {"id": "P4", "name": "SendRun", "trigger": "P3 loaded", "input": "args, cap", "output": "run frame", "pre": "meta valid", "post": "write succeeds or timeout", "concurrency": "1", "traces": ["A5"]},
        {"id": "P5", "name": "DispatchOne", "trigger": "worker()", "input": "task, opts", "output": "report", "pre": "lane gate", "post": "size-1 batch, WorkerSeq", "concurrency": "N", "traces": ["A11"]},
        {"id": "P6", "name": "QueryRows", "trigger": "tracker_query()", "input": "sql", "output": "rows", "pre": "—", "post": "<=100k rows; error -> []", "concurrency": "1 sync / async", "traces": ["A6"]},
        {"id": "P7", "name": "ConvergeRound", "trigger": "converge()", "input": "pending, dispatch", "output": "results", "pre": "—", "post": "chunk parallelism, round log", "concurrency": "N", "traces": ["A12"]},
        {"id": "P8", "name": "WorkerAttempt", "trigger": "P5", "input": "task", "output": "result", "pre": "—", "post": "dispatched++", "concurrency": "N", "traces": ["A11"]},
        {"id": "P9", "name": "Backoff", "trigger": "retry", "input": "backoff, attempt", "output": "sleep", "pre": "—", "post": "exp/linear <=30s", "concurrency": "N", "traces": ["A11"]},
        {"id": "P10", "name": "LaneAcquire", "trigger": "P5", "input": "lane", "output": "slot", "pre": "lane declared", "post": "concurrency + rate gate", "concurrency": "N", "traces": ["A12"]},
        {"id": "P11", "name": "DeadLetter", "trigger": "converge end", "input": "remaining", "output": "deadletter", "pre": "—", "post": "once per row", "concurrency": "1", "traces": ["A12"]},
        {"id": "P12", "name": "Finish", "trigger": "terminal", "input": "out/err", "output": "payload", "pre": "—", "post": "record, restore cap, notify", "concurrency": "1", "traces": ["A13", "A14"]},
        {"id": "P13", "name": "Cancel", "trigger": "ctx/stop", "input": "run_id", "output": "terminated", "pre": "—", "post": "SIGTERM then SIGKILL", "concurrency": "1", "traces": ["A7"]},
        {"id": "P14", "name": "StallGuard", "trigger": "no activity", "input": "budget", "output": "error", "pre": "—", "post": "kill group, diagnostic", "concurrency": "1", "traces": ["A10"]},
        {"id": "P15", "name": "Close", "trigger": "Finish", "input": "—", "output": "—", "pre": "—", "post": "remove temp dir; idempotent", "concurrency": "1", "traces": ["A7"]},
        {"id": "P16", "name": "RecordRun", "trigger": "Finish", "input": "out/err", "output": "row", "pre": "—", "post": "exactly once", "concurrency": "1", "traces": ["A13"]},
        {"id": "P17", "name": "NotifyComplete", "trigger": "background finish", "input": "notice", "output": "bus event", "pre": "—", "post": "verbatim [PLAYBOOK_COMPLETE]", "concurrency": "1", "traces": ["A14"]},
    ],
    "messages": [
        {"type": "init", "direction": "Host→Runner", "when": "start", "payload": "script, run_id, default_timeout, concurrency_cap, protocol?, language?", "terminal": False, "correlation": "—"},
        {"type": "run", "direction": "Host→Runner", "when": "after loaded", "payload": "args, concurrency_cap", "terminal": False, "correlation": "—"},
        {"type": "loaded", "direction": "Runner→Host", "when": "load ok", "payload": "meta, python_version", "terminal": False, "correlation": "—"},
        {"type": "load_error", "direction": "Runner→Host", "when": "load fail", "payload": "error{kind,message,concise,traceback}", "terminal": True, "correlation": "—"},
        {"type": "query_rows", "direction": "Runner→Host", "when": "tracker_query", "payload": "sql", "terminal": False, "correlation": "id"},
        {"type": "dispatch_one", "direction": "Runner→Host", "when": "worker", "payload": "task, data, profile, timeout, schema, goal", "terminal": False, "correlation": "id"},
        {"type": "result", "direction": "Host→Runner", "when": "answer", "payload": "result", "terminal": False, "correlation": "id"},
        {"type": "error", "direction": "Host→Runner", "when": "answer failure", "payload": "error", "terminal": False, "correlation": "id"},
        {"type": "result", "direction": "Runner→Host", "when": "run ok", "payload": "{meta,result,logs,deadletter,dispatched}", "terminal": True, "correlation": "—"},
        {"type": "run_error", "direction": "Runner→Host", "when": "run raise", "payload": "error + logs/dispatched/deadletter", "terminal": True, "correlation": "—"},
        {"type": "fatal", "direction": "Runner→Host", "when": "version/protocol", "payload": "error", "terminal": True, "correlation": "—"},
        {"type": "protocol_error", "direction": "Runner→Host", "when": "malformed", "payload": "error / line", "terminal": True, "correlation": "—"},
    ],
    "sequences": [
        {"id": "Q1", "name": "快乐路径", "steps": ["Host -> Runner: init{script,run_id,timeout}", "Runner: compile + exec + validate meta/run", "Runner -> Host: loaded{meta}", "Host -> Runner: run{args,cap}", "Runner -> Host: query_rows{sql} (id=1)", "Host -> Runner: result{rows} (id=1)", "Runner -> Host: dispatch_one{task} (id=2..N)", "Host -> Runner: result{report}", "Runner -> Host: result{envelope}", "Host: Close()"]},
        {"id": "Q2", "name": "加载失败", "steps": ["Host -> Runner: init", "Runner: compile/exec raises", "Runner -> Host: load_error{error}", "Host: Close(); zero dispatches", "Tool: status=failed, error=playbook did not start — ..."]},
        {"id": "Q3", "name": "运行失败", "steps": ["Host -> Runner: run", "Runner: run() raises", "Runner -> Host: run_error{error,logs,dispatched,deadletter}", "Host: Close()", "Tool: status=failed, error=playbook failed — ..."]},
        {"id": "Q4", "name": "重试+退避", "steps": ["worker attempt 1 -> dispatch_one -> report failed/timeout", "backoff exp(1)=2s", "worker attempt 2 -> dispatch_one -> report success", "each attempt increments dispatched"]},
        {"id": "Q5", "name": "取消/停止", "steps": ["Host: ctx cancel or action=stop", "Host -> Runner: SIGTERM(process group)", "Host: 2s later SIGKILL if alive", "Host: Wait() reaps child", "Record: playbook_runs(status=error, error=stopped by stop_playbook)", "Tool: status=stopped"]},
        {"id": "Q6", "name": "静默停摆", "steps": ["Host: no line for 900s", "Host -> Runner: SIGTERM(process group)", "Host: 2s later SIGKILL", "Host: BridgeError(no bridge activity for 900s; served=N; in-flight=[id:method]; stderr tail)"]},
        {"id": "Q7", "name": "协议错误", "steps": ["Runner -> Host: non-JSON / oversized / no type and no id", "Host: protocol_error", "Tool: status=failed; never silently skipped"]},
        {"id": "Q8", "name": "后台完成（fast-grace）", "steps": ["RunPlaybook starts Execute goroutine", "Wait 1.5s (HIVE_PLAYBOOK_FAST_GRACE)", "in-window: return real payload", "out-of-window: return started + run_id", "background finisher: record, restore cap, publish [PLAYBOOK_COMPLETE], Close"]},
    ],
    "concurrency": [
        {"dimension": "请求并发", "semantics": "multiple dispatch_one in flight", "implementation": "Host goroutine per request; Node Promise.allSettled"},
        {"dimension": "关联", "semantics": "correlate by id; no global ordering", "implementation": "_pending map + id"},
        {"dimension": "query_rows", "semantics": "Python sync; Node async", "implementation": "block script thread / await"},
        {"dimension": "converge", "semantics": "chunk concurrency within a round", "implementation": "chunk semaphore"},
        {"dimension": "lane", "semantics": "concurrency + start rate", "implementation": "Semaphore + _RateGate"},
        {"dimension": "event channel", "semantics": "bounded (8)", "implementation": "p.events"},
        {"dimension": "stderr", "semantics": "bounded (64 KiB tail)", "implementation": "pythonTailBuffer"},
        {"dimension": "single line", "semantics": "bounded (32 MiB)", "implementation": "handleLine"},
        {"dimension": "backpressure", "semantics": "bounded pipe write; event channel blocks reader", "implementation": "sendWithin / emitEvent"},
    ],
    "timeouts": [
        {"name": "loadTimeout", "default": "120s", "source": "pythonLoadTimeout", "role": "module-level infinite loop guard"},
        {"name": "defaultTimeout", "default": "600s", "source": "pythonDefaultTimeout", "role": "per-worker default"},
        {"name": "stallTimeout", "default": "900s", "source": "DefaultStallTimeout()", "role": "bridge silence guard (600+300)"},
        {"name": "fastGrace", "default": "1.5s", "source": "HIVE_PLAYBOOK_FAST_GRACE", "role": "fast-result window"},
        {"name": "killGrace", "default": "2s", "source": "pythonKillGrace", "role": "SIGTERM to SIGKILL"},
        {"name": "writeTimeout", "default": "same as stall", "source": "sendWithin", "role": "pipe write must not park caller"},
    ],
    "errors": [
        {"class": "PlaybookScriptError (load)", "stage": "load", "payload": "failed + playbook did not start — ...", "terminal": True},
        {"class": "PlaybookScriptError (run)", "stage": "run", "payload": "failed + playbook failed — ...", "terminal": True},
        {"class": "PythonUnavailableError", "stage": "spawn", "payload": "unsupported + dispatched=0", "terminal": True},
        {"class": "PythonBridgeError (protocol)", "stage": "any", "payload": "failed + cannot parse interpreter output", "terminal": True},
        {"class": "PythonBridgeError (stall)", "stage": "run", "payload": "failed + no bridge activity for Ns", "terminal": True},
        {"class": "PythonBridgeError (exit)", "stage": "any", "payload": "failed + exited before producing a result (exit code N)", "terminal": True},
        {"class": "context.Canceled", "stage": "any", "payload": "stopped (stop) or failed (external cancel)", "terminal": True},
    ],
    "business_process": [
        {"name": "converge", "pseudocode": "chunk = chunk ?? concurrency_cap\nwarn if chunk > cap or lane_total > cap\nfor round in 1..max_rounds:\n    rows = pending()\n    if rows empty: break\n    results = parallel(dispatch(row, i), limit=chunk)\n    log(round N: X dispatched, Y ok, Z failed)\n    if circuit_breaker and failed/len(rows) > breaker: break\nremaining = pending()\ndeadletter.add({row, reason: unresolved after N round(s)}) for each remaining\nreturn {rounds, converged, remaining, dead_lettered}"},
        {"name": "worker", "pseudocode": "attempts = max(1, retries + 1)\nfor attempt in 1..attempts:\n    report = dispatch_one(task, ...)\n    dispatched++\n    if report.status == success: return done\n    last_error = report.error || worker status= + status\n    if attempt < attempts: backoff(backoff, attempt)\nreturn {status: failed, error: last_error, attempts}"},
        {"name": "lane", "pseudocode": "semaphore[name] = Semaphore(max(1, concurrency))\nrate_gate[name] = RateGate(60 / rate_per_min) if rate_per_min > 0\n\ndispatch_guarded(task, lane):\n  if gate = rate_gate[lane]: await gate.acquire()\n  if sem = semaphore[lane]: async with sem: await rpc(dispatch_one, ...)\n  else: warn lane not declared; await rpc(...)"},
        {"name": "deadletter", "pseudocode": "remaining = pending()\nfor row in remaining:\n    deadletter.add({row, reason: unresolved after N round(s)})"},
        {"name": "resume", "pseudocode": "run_playbook(playbook_name=x)\n  -> resolve playbooks/x.play.py (or .play.js/.ts)\n  -> load + run\n  -> pending() returns only undone rows\n  -> done rows are skipped by construction"},
        {"name": "cap", "pseudocode": "original = colony.max_concurrent_workers\nraised = max(original, meta.concurrency)\ncolony.max_concurrent_workers = raised\nrun...\nfinally: colony.max_concurrent_workers = original"},
        {"name": "fast_grace", "pseudocode": "RunPlaybook\n  start Execute goroutine\n  wait 1.5s (HIVE_PLAYBOOK_FAST_GRACE)\n  in-window -> return real payload\n  out-of-window -> return started + run_id\n  background finisher -> record, restore cap, [PLAYBOOK_COMPLETE], Close"},
    ],
    "cross_layer": [
        {"business": "worker()", "transport": "dispatch_one", "anchor": "python_bootstrap.py:491 / python.go:820"},
        {"business": "tracker_query()", "transport": "query_rows", "anchor": "python_bootstrap.py:406 / python.go:805"},
        {"business": "converge/retry/lane/deadletter/log/phase", "transport": "in-process", "anchor": "python_bootstrap.py:505-561"},
    ],
    "protocol_version": {
        "name": "hive-playbook/1",
        "status": "proposed",
        "init_fields": ["protocol", "language"],
        "default_when_absent": "hive-playbook/1",
        "unknown_version": "fatal + ProtocolVersionError (fail closed)",
        "evolution": [
            "Additive optional fields are backward compatible.",
            "A new message type requires a version bump; old runners return protocol_error.",
            "Changing existing field semantics requires a major bump.",
            "Removing a field requires a major bump.",
        ],
        "http_mapping": [
            "init/run -> POST /v1/runs + event stream",
            "loaded/result/run_error -> SSE/NDJSON events",
            "query_rows/dispatch_one -> POST /v1/callbacks/*",
            "L4 and I1-I15 unchanged; HTTP adds heartbeat/cancel/lost_lease.",
        ],
    },
    "requirements": [
        {"id": "R1", "priority": "P0", "statement": "Model the stdio bridge as layers L0-L5 with explicit ownership.", "acceptance": "Every layer has an owner and a must-not rule; a reviewer can point to the layer for any behavior.", "traces": ["D1", "A1"]},
        {"id": "R2", "priority": "P0", "statement": "Freeze the entity catalog and relations (transport + business).", "acceptance": "Every entity has identity, attributes, relations and lifetime; every relation references declared entities.", "traces": ["D2", "A2"]},
        {"id": "R3", "priority": "P0", "statement": "Freeze the type system and wire shapes.", "acceptance": "Id/Method/EventType/RunStatus/WorkerStatus/WireError are defined; Node and Python must emit the same shapes.", "traces": ["D3", "A3"]},
        {"id": "R4", "priority": "P0", "statement": "Freeze invariants I1-I18 with as-built evidence.", "acceptance": "Each invariant has a basis anchor and a violation consequence; each traces to an acceptance test.", "traces": ["D4", "A4"]},
        {"id": "R5", "priority": "P0", "statement": "Freeze four state machines (Runner, Request, WorkerDispatch, RunOutcome).", "acceptance": "Initial/terminal states and every transition are listed; no undefined transition is reachable.", "traces": ["D5", "A5"]},
        {"id": "R6", "priority": "P0", "statement": "Freeze the process catalog P1-P17.", "acceptance": "Every process has trigger/input/output/pre/post/concurrency and traces to acceptance.", "traces": ["D6", "A6"]},
        {"id": "R7", "priority": "P0", "statement": "Freeze the message catalog and direction/terminality.", "acceptance": "Every message has direction, when, payload, terminal flag and correlation; unknown method fails closed.", "traces": ["D7", "A7"]},
        {"id": "R8", "priority": "P0", "statement": "Freeze eight sequence scenarios.", "acceptance": "Happy path, load failure, run failure, retry, cancel, stall, protocol error and background completion are all specified.", "traces": ["D8", "A8"]},
        {"id": "R9", "priority": "P1", "statement": "Freeze concurrency, timeouts, errors and business processes.", "acceptance": "No behavior is left to prose; each rule has a default and a source.", "traces": ["D9", "A9"]},
        {"id": "R10", "priority": "P0", "statement": "Keep the Python bridge behavior byte-identical.", "acceptance": "Existing Python/colony playbook tests pass unchanged; no payload field changes.", "traces": ["D10", "A10"]},
        {"id": "R11", "priority": "P1", "statement": "Add an explicit protocol version (additive).", "acceptance": "init carries protocol/language; absent means v1; unknown fails closed; Python ignores unknown fields.", "traces": ["D11", "A11"]},
        {"id": "R12", "priority": "P0", "statement": "Make the model machine-readable for agents and visual for humans.", "acceptance": "One generator emits JSON and HTML; --check detects drift; JSON is canonical.", "traces": ["D12", "A12"]},
    ],
    "design": {
        "D1": {"title": "分层与所有权", "text": "L0 OS / L1 Framing / L2 Protocol / L3 Session / L4 Business / L5 Host Adapter. Each layer has exactly one owner and a must-not rule; Node/HTTP replace L0-L2 only."},
        "D2": {"title": "实体与关系", "text": "Transport entities (Host/Runner/Bridge/Frame/Message/Request/Response/Event/Error/Timeout/Cancellation) plus business entities (Run/Script/Meta/Dispatch/Worker/Report/Lane/DeadLetter/Log/Phase/Tracker/PlaybookRunRow)."},
        "D3": {"title": "类型系统", "text": "Id, Method, EventType, RunStatus, WorkerStatus, Language, Protocol, WireError, RunEnvelope. Reuse bridgeMessage/bridgeEvent/pythonWireError shapes."},
        "D4": {"title": "不变量", "text": "I1-I18: stdout purity, registration-first, exactly-one response/terminal, loaded-before-run, two verbs, process group, minimal env, bounded load/stall/line/stderr, retry/deadletter/record/cap rules."},
        "D5": {"title": "状态机", "text": "Runner, Request, WorkerDispatch, RunOutcome. Terminal states are explicit; no event after terminal."},
        "D6": {"title": "过程目录", "text": "P1-P17: SpawnRunner, Init, Load, SendRun, DispatchOne, QueryRows, ConvergeRound, WorkerAttempt, Backoff, LaneAcquire, DeadLetter, Finish, Cancel, StallGuard, Close, RecordRun, NotifyComplete."},
        "D7": {"title": "消息目录", "text": "init/run (Host→Runner), loaded/load_error/result/run_error/fatal/protocol_error (Runner→Host), query_rows/dispatch_one (Runner→Host), result/error (Host→Runner)."},
        "D8": {"title": "时序", "text": "Q1-Q8: happy, load failure, run failure, retry, cancel, stall, protocol error, background completion."},
        "D9": {"title": "并发/超时/错误/业务过程", "text": "id correlation; 120s load, 600s worker, 900s stall, 1.5s grace, 2s kill; typed errors; converge/worker/lane/deadletter/resume/cap/fast-grace."},
        "D10": {"title": "Python 行为不变", "text": "The model describes as-built Python; no payload/schema change. All existing playbook tests remain green."},
        "D11": {"title": "协议版本", "text": "Add protocol=hive-playbook/1 and language to init; absent means v1; unknown fails closed; Python ignores unknown fields."},
        "D12": {"title": "双输出", "text": "Generator DATA is the single source of truth; emits JSON (agents) and HTML (humans); --check detects drift."},
    },
    "acceptance": [
        {"id": "A1", "test": "Layer ownership review", "pass": "Every behavior maps to one layer; no layer implements another's concern."},
        {"id": "A2", "test": "Entity/relation validation", "pass": "Every relation references a declared entity; identity/attributes/lifetime present."},
        {"id": "A3", "test": "Wire shape conformance", "pass": "Python and Node emit the same JSON field names and types."},
        {"id": "A4", "test": "Invariant evidence audit", "pass": "Each invariant has a code anchor and a corresponding test."},
        {"id": "A5", "test": "State machine walk", "pass": "Every transition is reachable; no transition after terminal."},
        {"id": "A6", "test": "Process catalog review", "pass": "Every process has pre/post/concurrency and a trace."},
        {"id": "A7", "test": "Message catalog review", "pass": "Directions, terminal flags and correlation are complete."},
        {"id": "A8", "test": "Sequence review", "pass": "Q1-Q8 match the as-built tests and the tool payload table."},
        {"id": "A9", "test": "Concurrency/timeout review", "pass": "Defaults and sources match python.go/grace.go/playbook_tools.go."},
        {"id": "A10", "test": "Regression", "pass": "go test ./internal/playbook ./internal/colony is green; no payload change."},
        {"id": "A11", "test": "Version negotiation", "pass": "Absent protocol treated as v1; unknown version -> fatal; Python ignores unknown fields."},
        {"id": "A12", "test": "Drift check", "pass": "gen_playbook_transport_design.py --check exits 0; JSON and HTML match the generator."},
        {"id": "A13", "test": "Record once", "pass": "playbook_runs has exactly one row per run; stopped runs record stopped by stop_playbook."},
        {"id": "A14", "test": "Cap raise/restore", "pass": "Cap is max(original, concurrency) during the run and original after."},
        {"id": "A15", "test": "Bounds", "pass": "Oversized line and stderr are truncated; no unbounded buffer."},
        {"id": "A16", "test": "Missing interpreter", "pass": "status=unsupported, dispatched=0, explicit reason."},
        {"id": "A17", "test": "Saved-name determinism", "pass": "Resolution order is .play.json, .play.py, .play.js, .play.ts."},
    ],
    "tasks": [
        {"id": "T1", "depends_on": [], "writes": ["scripts/gen_playbook_transport_design.py", "docs/playbook-transport-stdio-design.json", "docs/playbook-transport-stdio-design.html"], "done": "Generator emits JSON+HTML; --check passes; model validates."},
        {"id": "T2", "depends_on": ["T1"], "writes": ["docs/playbook-transport-stdio-design.md"], "done": "Narrative companion links to the canonical JSON/HTML; no divergent facts."},
        {"id": "T3", "depends_on": ["T1"], "writes": ["internal/playbook/python.go"], "done": "Protocol/language fields are additive; Python ignores unknown fields; tests green."},
        {"id": "T4", "depends_on": ["T3"], "writes": ["internal/playbook/python_bootstrap.py"], "done": "Version negotiation and unknown-version fatal are implemented."},
        {"id": "T5", "depends_on": ["T1"], "writes": ["internal/playbook/bridge.go"], "done": "ScriptPlaybook/runtimeSpec/handleRequest extracted; Python behavior unchanged."},
        {"id": "T6", "depends_on": ["T5"], "writes": ["internal/playbook/node.go", "internal/playbook/node_bootstrap.js"], "done": "Node implements the same catalog and state machines."},
        {"id": "T7", "depends_on": ["T5"], "writes": ["internal/colony/playbook_tools.go"], "done": "scriptLanguage and resolvePlaybookScript support .play.js/.play.ts."},
        {"id": "T8", "depends_on": ["T6", "T7"], "writes": [], "done": "Cross-language conformance suite passes."},
        {"id": "T9", "depends_on": ["T6"], "writes": ["contracts/env-vars.json"], "done": "HIVE_NODE registered as go_only with rationale."},
        {"id": "T10", "depends_on": ["T8", "T9"], "writes": [], "done": "Full CI, CGO=0 six-platform build, and real E2E pass."},
    ],
    "risks": [
        {"risk": "Three transports diverge in error/terminal semantics", "impact": "queens see different payloads; tests lie", "mitigation": "freeze this catalog; conformance suite; JSON is canonical."},
        {"risk": "Node tracker_query is async while Python is sync", "impact": "scripts written for one language fail on the other", "mitigation": "document the difference; type it as Promise; do not fake sync."},
        {"risk": "TypeScript type stripping is not a full transpiler", "impact": "enum/namespace/decorator scripts fail", "mitigation": "version gate; explicit error; precompile fallback."},
        {"risk": "A second in-flight-run registry is added", "impact": "stop_worker and stop_playbook disagree", "mitigation": "reuse the colony registry; do not add a third."},
        {"risk": "The protocol version is skipped", "impact": "silent incompatibility", "mitigation": "additive protocol field; unknown fails closed."},
        {"risk": "Design doc drifts from code", "impact": "agents implement stale contracts", "mitigation": "--check drift gate; anchors to file:line."},
    ],
    "open_questions": [
        "Should the protocol field be mandatory in v1 or optional-with-default? Proposed: optional-with-default.",
        "Should module-level tracker_query be allowed? Proposed: only synchronous primitives (lane/log) at module scope.",
        "Should Node expose tracker_query_async as a distinct name? Proposed: keep tracker_query with Promise typing.",
        "Should per-request cancellation exist? Proposed: no in v1; run-level only.",
        "Should PythonBridgeError be renamed BridgeError when the interface is extracted? Proposed: yes, with aliases.",
        "Should language be persisted in playbook_runs? Proposed: diagnostics only; do not change the schema.",
    ],
    "source_refs": [
        {"label": "bridge protocol", "path": "go_hive/go-hive/internal/playbook/python.go:239-265", "use": "bridgeMessage, bridgeEvent, pythonWireError"},
        {"label": "start/handshake", "path": "go_hive/go-hive/internal/playbook/python.go:299-466", "use": "exec, init, loaded/load_error/fatal/protocol_error"},
        {"label": "execute/terminal", "path": "go_hive/go-hive/internal/playbook/python.go:471-557", "use": "run/result/run_error, silence guard, cancellation"},
        {"label": "request handler", "path": "go_hive/go-hive/internal/playbook/python.go:801-855", "use": "query_rows/dispatch_one"},
        {"label": "silence guard", "path": "go_hive/go-hive/internal/playbook/python.go:915-984", "use": "served/in-flight, touchActivity, stallRemaining"},
        {"label": "child env", "path": "go_hive/go-hive/internal/playbook/python.go:1040-1058", "use": "minimal environment"},
        {"label": "process group", "path": "go_hive/go-hive/internal/playbook/python_process_unix.go", "use": "Setpgid, SIGTERM, SIGKILL"},
        {"label": "bootstrap protocol", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:20-39", "use": "wire protocol"},
        {"label": "registration-first", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:311-347", "use": "pending before send"},
        {"label": "PlaybookRun", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:355-614", "use": "converge/worker/lane/deadletter"},
        {"label": "bootstrap main", "path": "go_hive/go-hive/internal/playbook/python_bootstrap.py:638-757", "use": "init/run/loaded/result"},
        {"label": "tool entry", "path": "go_hive/go-hive/internal/colony/playbook_tools.go:193-354", "use": "RunPlaybook"},
        {"label": "python path", "path": "go_hive/go-hive/internal/colony/playbook_tools.go:378-557", "use": "load/persist/cap/grace/background"},
        {"label": "dispatch/query", "path": "go_hive/go-hive/internal/colony/playbook_tools.go:799-867", "use": "dispatchOne, queryRowsForBinding"},
        {"label": "payloads", "path": "go_hive/go-hive/internal/colony/playbook_verbatim.go", "use": "upstream-verbatim payloads"},
        {"label": "persistence", "path": "go_hive/go-hive/internal/colony/colony_db.go:19-138", "use": "playbook_runs"},
        {"label": "fast grace", "path": "go_hive/go-hive/internal/playbook/grace.go:33", "use": "FastGraceSeconds"},
        {"label": "runtime options", "path": "go_hive/docs/playbook-runtime-options.md", "use": "Node external bridge is the recommended multi-language path"},
    ],
}


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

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
.grid{display:grid;gap:12px} .g2{grid-template-columns:repeat(2,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .g4{grid-template-columns:repeat(4,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:1000px){.g4,.g3{grid-template-columns:repeat(2,minmax(0,1fr))}} @media(max-width:560px){.g4,.g3,.g2{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0} .card .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700} .card .v{font-size:19px;font-weight:800;margin-top:5px} .card .d{color:var(--muted);font-size:12px;margin-top:5px}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed} th,td{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word} th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1} tr:hover td{background:#121a25} tr:last-child td{border-bottom:0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}
pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2;max-width:100%}
.pill{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal;margin:1px 2px 1px 0} .pill.ok{color:var(--ok);border-color:#1d3b26;background:#0f1a13} .pill.warn{color:var(--warn);border-color:#3d3013;background:#1a150a} .pill.bad{color:var(--bad);border-color:#3d1a1a;background:#1a0f0f} .pill.info{color:var(--accent2);border-color:#17324d;background:#0d1622}
.callout{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4} .callout.info{border-color:var(--accent2);background:#0d1622;color:#cfe3ff} .callout.bad{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7}
.toc{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px} .toc a{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)} .toc a:hover{color:var(--text);text-decoration:none}
ul,ol{margin:7px 0 7px 20px;padding:0} li{margin:4px 0;color:#c6d2df} footer{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}
figure.diagram{background:var(--code);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;margin:16px 0;max-width:100%}
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}pre{white-space:pre-wrap;overflow-wrap:anywhere}}
"""


def render_html(data):
    layers = data["layers"]
    entities = data["entities"]
    relations = data["relations"]
    types = data["types"]
    invariants = data["invariants"]
    machines = data["state_machines"]
    processes = data["processes"]
    messages = data["messages"]
    sequences = data["sequences"]
    concurrency = data["concurrency"]
    timeouts = data["timeouts"]
    errors = data["errors"]
    business = data["business_process"]
    cross = data["cross_layer"]
    pv = data["protocol_version"]
    requirements = data["requirements"]
    design = data["design"]
    acceptance = data["acceptance"]
    tasks = data["tasks"]
    risks = data["risks"]

    meta = (
        f"<span>状态：<b>{ESC(data['status'])}</b></span>"
        f"<span>实体：<b>{len(entities)}</b></span>"
        f"<span>不变量：<b>{len(invariants)}</b></span>"
        f"<span>过程：<b>{len(processes)}</b></span>"
        f"<span>消息：<b>{len(messages)}</b></span>"
        f"<span>时序：<b>{len(sequences)}</b></span>"
        f"<span>需求：<b>{len(requirements)}</b></span>"
        f"<span>验收：<b>{len(acceptance)}</b></span>"
    )

    toc = "".join(
        f'<a href="#{ESC(a)}">{ESC(t)}</a>'
        for a, t in [
            ("summary", "00 结论"),
            ("layers", "01 分层"),
            ("ontology", "02 实体/关系/类型"),
            ("invariants", "03 不变量"),
            ("states", "04 状态机"),
            ("processes", "05 过程目录"),
            ("messages", "06 消息目录"),
            ("sequences", "07 时序"),
            ("runtime", "08 并发/超时/错误"),
            ("business", "09 业务过程"),
            ("crosslayer", "10 跨层映射"),
            ("protocol", "11 协议版本"),
            ("chain", "12 需求-设计-验收"),
            ("tasks", "13 实施任务"),
            ("risks", "14 风险与来源"),
        ]
    )

    layer_cards = "".join(
        f'<div class="card"><div class="k">{ESC(l["id"])} · {ESC(l["name"])}</div>'
        f'<div class="v">{ESC(l["owns"])}</div>'
        f'<div class="d">must-not: {ESC(l["must_not"])}</div></div>'
        for l in layers
    )

    entity_rows = [
        [f'<code>{ESC(e["id"])}</code>', ESC(e["name"]), ESC(e["layer"]), ESC(e["definition"]),
         ESC(e["identity"]), ESC(", ".join(e["attributes"])), ESC(", ".join(e["relations"])), ESC(e["lifetime"])]
        for e in entities
    ]
    relation_rows = [
        [ESC(r["from"]), ESC(r["to"]), f'<code>{ESC(r["cardinality"])}</code>', ESC(r["note"])]
        for r in relations
    ]
    type_rows = [
        [f'<code>{ESC(t["name"])}</code>', ESC(t["definition"]), ESC(t["constraint"])]
        for t in types
    ]
    invariant_rows = [
        [f'<code>{ESC(i["id"])}</code>', ESC(i["statement"]), ESC(i["basis"]), ESC(i["violation"]), ESC(", ".join(i["traces"]))]
        for i in invariants
    ]

    machine_blocks = []
    for m in machines:
        lines = [f'initial: {m["initial"]}', f'terminal: {", ".join(m["terminal"])}', ""]
        for t in m["transitions"]:
            lines.append(f'{t["from"]} --{t["event"]}--> {t["to"]}')
        machine_blocks.append(
            f'<h3>{ESC(m["id"])} · {ESC(m["name"])}</h3><pre>{ESC(chr(10).join(lines))}</pre>'
        )
    machine_html = "".join(machine_blocks)

    process_rows = [
        [f'<code>{ESC(p["id"])}</code>', ESC(p["name"]), ESC(p["trigger"]), ESC(p["input"]),
         ESC(p["output"]), ESC(p["pre"]), ESC(p["post"]), ESC(p["concurrency"]), ESC(", ".join(p["traces"]))]
        for p in processes
    ]
    message_rows = [
        [f'<code>{ESC(m["type"])}</code>', ESC(m["direction"]), ESC(m["when"]), ESC(m["payload"]),
         _pill("terminal" if m["terminal"] else "non-terminal", "bad" if m["terminal"] else "ok"),
         ESC(m["correlation"])]
        for m in messages
    ]
    sequence_blocks = "".join(
        f'<h3>{ESC(s["id"])} · {ESC(s["name"])}</h3><pre>{ESC(chr(10).join(s["steps"]))}</pre>'
        for s in sequences
    )
    concurrency_rows = [
        [ESC(c["dimension"]), ESC(c["semantics"]), ESC(c["implementation"])] for c in concurrency
    ]
    timeout_rows = [
        [f'<code>{ESC(t["name"])}</code>', ESC(t["default"]), ESC(t["source"]), ESC(t["role"])]
        for t in timeouts
    ]
    error_rows = [
        [f'<code>{ESC(e["class"])}</code>', ESC(e["stage"]), ESC(e["payload"]),
         _pill("terminal" if e["terminal"] else "non-terminal", "bad" if e["terminal"] else "ok")]
        for e in errors
    ]
    business_blocks = "".join(
        f'<h3>{ESC(b["name"])}</h3><pre>{ESC(b["pseudocode"])}</pre>' for b in business
    )
    cross_rows = [
        [f'<code>{ESC(c["business"])}</code>', f'<code>{ESC(c["transport"])}</code>', ESC(c["anchor"])]
        for c in cross
    ]
    pv_lis = _lis(pv["evolution"])
    pv_http = _lis(pv["http_mapping"])

    req_rows = [
        [f'<code>{ESC(r["id"])}</code>', ESC(r["priority"]), ESC(r["statement"]), ESC(r["acceptance"]),
         ESC(", ".join(r["traces"]))]
        for r in requirements
    ]
    design_cards = "".join(
        f'<div class="card"><div class="k">{ESC(k)}</div><h3>{ESC(v["title"])}</h3><p>{ESC(v["text"])}</p></div>'
        for k, v in design.items()
    )
    acc_rows = [
        [f'<code>{ESC(a["id"])}</code>', ESC(a["test"]), ESC(a["pass"])] for a in acceptance
    ]
    task_rows = [
        [f'<code>{ESC(t["id"])}</code>', ESC(", ".join(t["depends_on"]) or "—"),
         f'<code>{ESC(", ".join(t["writes"]) or "—")}</code>', ESC(t["done"])]
        for t in tasks
    ]
    risk_rows = [
        [ESC(r["risk"]), ESC(r["impact"]), ESC(r["mitigation"])] for r in risks
    ]
    source_items = "".join(
        f'<li><code>{ESC(s["path"])}</code> — {ESC(s["use"])}</li>' for s in data["source_refs"]
    )

    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">')
    parts.append("<title>playbook-transport-stdio · 本体论 + 过程本体论</title>")
    parts.append("<style>")
    parts.append(CSS)
    parts.append("</style></head><body><div class=\"wrap\">")
    parts.append(
        '<header><div class="eyebrow">GO_HIVE · PLAYBOOK · STDIO TRANSPORT · ONTOLOGY</div>'
        '<h1>Playbook stdio 传输 <span>本体论 + 过程本体论</span></h1>'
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
        '<section id="layers"><h2><span class="num">01</span>分层模型</h2>'
        '<p class="sub">L0–L5 每层只有一个 owner；Node/HTTP 只替换 L0–L2，L3/L4 不变。</p>'
        f'<div class="grid g3">{layer_cards}</div></section>'
    )

    parts.append(
        '<section id="ontology"><h2><span class="num">02</span>静态结构建模（本体论）</h2>'
        '<h3>实体目录</h3>'
        + _table(["ID", "实体", "层", "定义", "身份", "属性", "关系", "生命周期"], entity_rows)
        + '<h3>关系模型</h3>'
        + _table(["From", "To", "基数", "说明"], relation_rows)
        + '<h3>类型系统</h3>'
        + _table(["类型", "定义", "约束"], type_rows)
        + '</section>'
    )

    parts.append(
        '<section id="invariants"><h2><span class="num">03</span>不变量（I1–I18）</h2>'
        '<p class="sub">违反即协议错误，不得静默继续；每条都有代码锚点与验收测试。</p>'
        + _table(["ID", "不变量", "依据", "违反后果", "验收"], invariant_rows)
        + '</section>'
    )

    parts.append(
        '<section id="states"><h2><span class="num">04</span>状态机</h2>'
        + machine_html
        + '</section>'
    )

    parts.append(
        '<section id="processes"><h2><span class="num">05</span>动态行为建模（过程本体论）</h2>'
        '<h3>过程目录（P1–P17）</h3>'
        + _table(["ID", "过程", "触发", "输入", "输出", "前置", "后置", "并发", "验收"], process_rows)
        + '</section>'
    )

    parts.append(
        '<section id="messages"><h2><span class="num">06</span>消息目录</h2>'
        + _table(["类型", "方向", "时机", "载荷", "终态", "关联"], message_rows)
        + '<div class="callout info"><b>注意：</b><code>result</code> 同时用于 Host 应答与 Runner 终态；线协议靠 <code>type</code>/<code>id</code> 二选一判定。静态类型里建议区分为 <code>Response.result</code> 与 <code>Event.result</code>。</div>'
        + '</section>'
    )

    parts.append(
        '<section id="sequences"><h2><span class="num">07</span>时序模型（Q1–Q8）</h2>'
        + sequence_blocks
        + '</section>'
    )

    parts.append(
        '<section id="runtime"><h2><span class="num">08</span>并发、超时与错误</h2>'
        '<h3>并发模型</h3>'
        + _table(["维度", "语义", "实现"], concurrency_rows)
        + '<h3>超时预算</h3>'
        + _table(["预算", "默认", "来源", "作用"], timeout_rows)
        + '<h3>错误本体</h3>'
        + _table(["错误类", "阶段", "工具层映射", "终态"], error_rows)
        + '</section>'
    )

    parts.append(
        '<section id="business"><h2><span class="num">09</span>业务过程模型</h2>'
        + business_blocks
        + '</section>'
    )

    parts.append(
        '<section id="crosslayer"><h2><span class="num">10</span>跨层映射</h2>'
        + _table(["业务原语", "传输消息", "代码锚点"], cross_rows)
        + '</section>'
    )

    parts.append(
        '<section id="protocol"><h2><span class="num">11</span>协议版本与演进（proposed）</h2>'
        f'<div class="callout info"><b>协议：</b><code>{ESC(pv["name"])}</code> '
        f'{_pill(pv["status"], "warn")} · init 新增 {_code(", ".join(pv["init_fields"]))} · '
        f'缺省视为 <code>{ESC(pv["default_when_absent"])}</code> · 未知版本 {ESC(pv["unknown_version"])}</div>'
        f'<h3>演进规则</h3><ul>{pv_lis}</ul>'
        f'<h3>HTTP 同构（第二个方向，未确认）</h3><ul>{pv_http}</ul>'
        '</section>'
    )

    parts.append(
        '<section id="chain"><h2><span class="num">12</span>需求 → 设计 → 验收</h2>'
        '<h3>需求链</h3>'
        + _table(["ID", "优先级", "需求", "验收", "链路"], req_rows)
        + '<h3>设计链</h3><div class="grid g2">'
        + design_cards
        + '</div><h3>验收链</h3>'
        + _table(["ID", "测试", "通过条件"], acc_rows)
        + '</section>'
    )

    parts.append(
        '<section id="tasks"><h2><span class="num">13</span>实施任务</h2>'
        + _table(["ID", "依赖", "写入范围", "完成检查"], task_rows)
        + '</section>'
    )

    parts.append(
        '<section id="risks"><h2><span class="num">14</span>风险、待拍板与来源</h2>'
        + _table(["风险", "影响", "缓解"], risk_rows)
        + f'<h3>待拍板</h3><ul>{_lis(data["open_questions"])}</ul>'
        + f'<h3>来源</h3><ul>{source_items}</ul>'
        + '</section>'
    )

    parts.append(
        '<footer>playbook-transport-stdio design · 本体论 + 过程本体论 · '
        '由 <code>go_hive/scripts/gen_playbook_transport_design.py</code> 生成；'
        '<code>--check</code> 防漂移 · JSON 是 <code>go-hive-ontology/1</code> 领域切片'
        '（parent: <code>go_hive/architecture/ontology.json</code>），HTML 是人类可视化</footer>'
        '</div></body></html>'
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate(data):
    entity_names = {e["name"] for e in data["entities"]}
    for rel in data["relations"]:
        if rel["from"] not in entity_names:
            raise ValueError(f"relation from unknown entity {rel['from']}")
        if rel["to"] not in entity_names:
            raise ValueError(f"relation to unknown entity {rel['to']}")

    machine_names = {m["name"] for m in data["state_machines"]}
    for m in data["state_machines"]:
        states = {m["initial"], *m["terminal"]}
        for t in m["transitions"]:
            states.add(t["from"])
            states.add(t["to"])
        for t in m["transitions"]:
            if t["from"] not in states or t["to"] not in states:
                raise ValueError(f"{m['id']} transition references an undeclared state")
    if len(machine_names) != 4:
        raise ValueError("expected four state machines")

    req_ids = {r["id"] for r in data["requirements"]}
    design_ids = set(data["design"])
    acc_ids = {a["id"] for a in data["acceptance"]}
    task_ids = {t["id"] for t in data["tasks"]}
    process_ids = {p["id"] for p in data["processes"]}

    for req in data["requirements"]:
        for trace in req["traces"]:
            if trace not in design_ids | acc_ids:
                raise ValueError(f"{req['id']} references unknown {trace}")
    referenced = {trace for req in data["requirements"] for trace in req["traces"]}
    for design_id in design_ids:
        if design_id not in referenced:
            raise ValueError(f"{design_id} is not referenced by a requirement")
    for task in data["tasks"]:
        for dep in task["depends_on"]:
            if dep not in task_ids:
                raise ValueError(f"{task['id']} depends on unknown {dep}")
    for invariant in data["invariants"]:
        for trace in invariant["traces"]:
            if trace not in acc_ids:
                raise ValueError(f"{invariant['id']} references unknown acceptance {trace}")
    for process in data["processes"]:
        for trace in process["traces"]:
            if trace not in acc_ids:
                raise ValueError(f"{process['id']} references unknown acceptance {trace}")

    if req_ids != {f"R{i}" for i in range(1, len(req_ids) + 1)}:
        raise ValueError("requirements are not contiguous")
    if acc_ids != {f"A{i}" for i in range(1, len(acc_ids) + 1)}:
        raise ValueError("acceptance ids are not contiguous")
    if task_ids != {f"T{i}" for i in range(1, len(task_ids) + 1)}:
        raise ValueError("task ids are not contiguous")
    if process_ids != {f"P{i}" for i in range(1, len(process_ids) + 1)}:
        raise ValueError("process ids are not contiguous")

    directions = {"Host→Runner", "Runner→Host"}
    for msg in data["messages"]:
        if msg["direction"] not in directions:
            raise ValueError(f"message {msg['type']} has unknown direction {msg['direction']}")


# ---------------------------------------------------------------------------
# Project-ontology projection (go-hive-ontology/1 domain slice)
# ---------------------------------------------------------------------------

KIND = {
    "Host": "aggregate",
    "Runner": "aggregate",
    "Bridge": "entity",
    "Frame": "value",
    "Message": "event",
    "Request": "entity",
    "Response": "value",
    "Event": "event",
    "Error": "value",
    "Timeout": "value",
    "Cancellation": "value",
    "Run": "aggregate",
    "Script": "value",
    "Meta": "value",
    "Dispatch": "entity",
    "Worker": "entity",
    "Report": "value",
    "Lane": "value",
    "DeadLetter": "entity",
    "Log": "entity",
    "Phase": "value",
    "Tracker": "aggregate",
    "PlaybookRunRow": "entity",
}

# Class IDs that already exist in the parent ontology (architecture/ontology.json)
# carry a ref so agents can join the slice with the project graph instead of
# treating them as new concepts.
ONTOLOGY_REF = {
    "Run": "PlaybookRun",
    "Tracker": "TrackerDB",
    "PlaybookRunRow": "PlaybookRunRecord",
}

ENTITY_ANCHORS = {
    "Host": ["internal/colony/playbook_tools.go:193"],
    "Runner": ["internal/playbook/python.go:299"],
    "Bridge": ["internal/playbook/python.go:239-265"],
    "Frame": ["internal/playbook/python.go:751-792"],
    "Message": ["internal/playbook/python.go:239-265"],
    "Request": ["internal/playbook/python.go:801-855"],
    "Response": ["internal/playbook/python.go:697-707"],
    "Event": ["internal/playbook/python.go:794-799"],
    "Error": ["internal/playbook/python.go:96-143"],
    "Timeout": ["internal/playbook/python.go:43-72"],
    "Cancellation": ["internal/playbook/python.go:624-657"],
    "Run": ["internal/playbook/runner.go:167-207"],
    "Script": ["internal/playbook/runner.go:593-597"],
    "Meta": ["internal/playbook/runner.go:599-619"],
    "Dispatch": ["internal/colony/playbook_tools.go:799-833"],
    "Worker": ["internal/colony/worker.go:60-90"],
    "Report": ["internal/colony/worker.go:541-597"],
    "Lane": ["internal/playbook/runner.go:253-305"],
    "DeadLetter": ["internal/playbook/runner.go:37-56"],
    "Log": ["internal/playbook/runner.go:228-241"],
    "Phase": ["internal/playbook/runner.go:235-251"],
    "Tracker": ["internal/colony/playbook_tools.go:839-867"],
    "PlaybookRunRow": ["internal/colony/colony_db.go:19-138"],
}

PROCESS_ACTORS = {
    "SpawnRunner": ["Host", "Runner"],
    "Init": ["Host", "Runner"],
    "Load": ["Runner"],
    "SendRun": ["Host", "Runner"],
    "DispatchOne": ["Runner", "Host", "Worker"],
    "QueryRows": ["Runner", "Tracker"],
    "ConvergeRound": ["Runner"],
    "WorkerAttempt": ["Runner", "Worker"],
    "Backoff": ["Runner"],
    "LaneAcquire": ["Runner", "Lane"],
    "DeadLetter": ["Runner", "DeadLetter"],
    "Finish": ["Host", "Runner"],
    "Cancel": ["Host", "Runner"],
    "StallGuard": ["Host", "Runner"],
    "Close": ["Host", "Runner"],
    "RecordRun": ["Host", "PlaybookRunRow"],
    "NotifyComplete": ["Host", "Event"],
}

PROCESS_CONTROL = {
    "SpawnRunner": ["SEQ"],
    "Init": ["SEQ"],
    "Load": ["SEQ", "TIMEOUT"],
    "SendRun": ["SEQ"],
    "DispatchOne": ["PAR", "TIMEOUT"],
    "QueryRows": ["SEQ"],
    "ConvergeRound": ["PAR"],
    "WorkerAttempt": ["RETRY", "BACKOFF"],
    "Backoff": ["BACKOFF"],
    "LaneAcquire": ["RATE_LIMIT"],
    "DeadLetter": ["SEQ"],
    "Finish": ["SEQ"],
    "Cancel": ["CANCEL"],
    "StallGuard": ["TIMEOUT", "CANCEL"],
    "Close": ["SEQ"],
    "RecordRun": ["SEQ"],
    "NotifyComplete": ["SEQ"],
}

PROCESS_ANCHORS = {
    "SpawnRunner": ["internal/playbook/python.go:299"],
    "Init": ["internal/playbook/python.go:408-420"],
    "Load": ["internal/playbook/python_bootstrap.py:579-597"],
    "SendRun": ["internal/playbook/python.go:492-501"],
    "DispatchOne": ["internal/colony/playbook_tools.go:799-833"],
    "QueryRows": ["internal/colony/playbook_tools.go:839-867"],
    "ConvergeRound": ["internal/playbook/python_bootstrap.py:505-547"],
    "WorkerAttempt": ["internal/playbook/python_bootstrap.py:414-463"],
    "Backoff": ["internal/playbook/python_bootstrap.py:496-503"],
    "LaneAcquire": ["internal/playbook/python_bootstrap.py:465-494"],
    "DeadLetter": ["internal/playbook/python_bootstrap.py:539-547"],
    "Finish": ["internal/colony/playbook_tools.go:500-539"],
    "Cancel": ["internal/playbook/python.go:624-657"],
    "StallGuard": ["internal/playbook/python.go:915-952"],
    "Close": ["internal/playbook/python.go:561-575"],
    "RecordRun": ["internal/colony/playbook_tools.go:969-1000"],
    "NotifyComplete": ["internal/colony/playbook_notify.go:32-51"],
}

EVENT_TRANSITIONS = {
    ("init", "Host→Runner"): "Created→Spawned",
    ("run", "Host→Runner"): "Loaded→Running",
    ("loaded", "Runner→Host"): "Loading→Loaded",
    ("load_error", "Runner→Host"): "Loading→LoadFailed",
    ("query_rows", "Runner→Host"): "Running→Running",
    ("dispatch_one", "Runner→Host"): "Running→Running",
    ("result", "Host→Runner"): "Running→Running",
    ("error", "Host→Runner"): "Running→Running",
    ("result", "Runner→Host"): "Running→Completed",
    ("run_error", "Runner→Host"): "Running→Failed",
    ("fatal", "Runner→Host"): "Running→Fatal",
    ("protocol_error", "Runner→Host"): "Running→ProtocolError",
}


def to_ontology(data):
    """Project the rich model onto the repository's go-hive-ontology/1 schema.

    The rich model is the HTML source; this function produces the agent-facing
    slice. Both are generated from the same DATA, so they cannot drift
    independently.
    """
    classes = []
    for e in data["entities"]:
        classes.append(
            {
                "id": e["name"].replace(" ", ""),
                "name": e["name"],
                "kind": KIND.get(e["name"], "entity"),
                "context": "playbook-transport",
                "ontology_ref": ONTOLOGY_REF.get(e["name"], ""),
                "definition": e["definition"],
                "identity": e["identity"],
                "attributes": e["attributes"],
                "persistence": "—",
                "anchors": ENTITY_ANCHORS.get(e["name"], []),
            }
        )

    relations = []
    for index, r in enumerate(data["relations"], start=1):
        relations.append(
            {
                "id": f"rel{index:02d}",
                "from": r["from"],
                "to": r["to"],
                "cardinality": r["cardinality"],
                "semantics": r["note"],
                "invariant": "",
            }
        )

    invariants = []
    for inv in data["invariants"]:
        invariants.append(
            {
                "id": inv["id"],
                "statement": inv["statement"],
                "scope": inv["traces"],
                "enforcement": inv["basis"],
            }
        )

    states = []
    for m in data["state_machines"]:
        states.append(
            {
                "entity": m["name"],
                "states": [m["initial"], *m["terminal"]],
                "transitions": [
                    f'{t["from"]}→{t["to"]}: {t["event"]}' for t in m["transitions"]
                ],
                "notes": "",
            }
        )

    persistence = [
        {"concept": "Run", "path": "colonies/<c>/colony.db", "format": "SQLite", "authority": "权威", "producer": "colony", "consumer": "tool"},
        {"concept": "Script", "path": "colonies/<c>/playbooks/<name>.play.py|.js|.ts", "format": "text", "authority": "权威", "producer": "run_playbook", "consumer": "runner"},
        {"concept": "Tracker", "path": "colonies/<c>/tracker/tracker.db", "format": "SQLite", "authority": "权威", "producer": "colony", "consumer": "query_rows"},
        {"concept": "PlaybookRunRow", "path": "colony.db::playbook_runs", "format": "SQLite", "authority": "权威", "producer": "recordPlaybookRun", "consumer": "status/list"},
        {"concept": "Log", "path": "playbook_runs.logs_json", "format": "JSON", "authority": "派生", "producer": "runner", "consumer": "tool"},
        {"concept": "Result", "path": "playbook_runs.result_json", "format": "JSON", "authority": "派生", "producer": "runner", "consumer": "tool"},
        {"concept": "DeadLetter", "path": "playbook_runs.result_json", "format": "JSON", "authority": "派生", "producer": "runner", "consumer": "tool"},
        {"concept": "Worker", "path": "colonies/<c>/workers/<w>/", "format": "directory", "authority": "权威", "producer": "ColonyRuntime", "consumer": "queen"},
    ]

    processes = []
    for p in data["processes"]:
        processes.append(
            {
                "id": p["id"],
                "name": p["name"],
                "trigger": p["trigger"],
                "actors": PROCESS_ACTORS.get(p["name"], ["Host", "Runner"]),
                "control": PROCESS_CONTROL.get(p["name"], ["SEQ"]),
                "activities": [p["input"], p["output"]],
                "events": p["traces"],
                "artifacts": [],
                "terminal": [],
                "gates": [],
                "anchors": PROCESS_ANCHORS.get(p["name"], []),
            }
        )

    events = []
    for m in data["messages"]:
        producer, consumer = m["direction"].split("→")
        events.append(
            {
                "type": m["type"],
                "producer": producer,
                "consumers": [consumer],
                "transition": EVENT_TRANSITIONS.get((m["type"], m["direction"]), m["when"]),
            }
        )

    control_patterns = []
    for index, c in enumerate(data["concurrency"], start=1):
        control_patterns.append(
            {
                "id": f"C{index:02d}",
                "name": c["dimension"],
                "semantics": c["semantics"],
                "implementation": c["implementation"],
            }
        )

    diagrams = [
        {
            "id": s["id"].lower(),
            "title": s["name"],
            "kind": "sequence",
            "code": "\n".join(s["steps"]),
        }
        for s in data["sequences"]
    ]

    gaps = [
        {"area": q, "impact": "", "status": "open", "note": q}
        for q in data["open_questions"]
    ]
    gaps.extend(
        [
            {"area": "Node .play.js", "impact": "not implemented", "status": "design", "note": "see playbook-node-design.md"},
            {"area": "TypeScript .play.ts", "impact": "not implemented; Node >= 22.6 type stripping", "status": "design", "note": "no new dependency"},
            {"area": "HTTP transport", "impact": "unconfirmed; not in scope", "status": "unconfirmed", "note": "second direction"},
            {"area": "Windows process group", "impact": "child processes may outlive the runner", "status": "known", "note": "Process.Kill only"},
        ]
    )

    return {
        "schema": "go-hive-ontology/1",
        "meta": {
            "title": "Playbook stdio 传输领域本体（go-hive-ontology/1 切片）",
            "version": data["updated"],
            "parent_ontology": "go_hive/architecture/ontology.json",
            "slice": "playbook-transport",
            "scope": [
                "Host ↔ Runner stdio bridge",
                "Python .play.py as-built",
                "Node/HTTP reuse contract (design only)",
            ],
            "sources": [s["path"] for s in data["source_refs"]],
            "legend": {
                "aggregate": "聚合根：一致性边界与生命周期所有者",
                "entity": "实体：有独立身份，随聚合根存活",
                "value": "值对象：无独立身份，按值比较",
                "event": "事件：已发生事实，不可变",
                "policy": "策略：约束/判定规则",
                "process": "过程：见 processes[]",
            },
            "canonical": "json",
            "status": data["status"],
            "generated_by": data["generated_by"],
            "alignment": "Classes with a non-empty ontology_ref join the parent ontology; new IDs are transport-specific.",
            "specializations": ["go_hive/docs/playbook-node-design.json"],
            "decision": data["decision"],
            "goal_beyond_request": data["goal_beyond_request"],
        },
        "layers": [
            {"id": l["id"], "name": l["name"], "responsibility": l["owns"], "must_not": l["must_not"]}
            for l in data["layers"]
        ],
        "contexts": [
            {
                "id": "playbook-transport",
                "name": "Playbook stdio 传输",
                "question": "一次 playbook 运行如何跨进程执行、回调和收敛",
                "classes": [e["name"] for e in data["entities"]],
                "packages": ["internal/playbook", "internal/colony"],
            }
        ],
        "classes": classes,
        "relations": relations,
        "invariants": invariants,
        "states": states,
        "persistence": persistence,
        "processes": processes,
        "events": events,
        "gates": [],
        "control_patterns": control_patterns,
        "diagrams": diagrams,
        "gaps": gaps,
        "chain": {
            "requirements": data["requirements"],
            "design": data["design"],
            "acceptance": data["acceptance"],
            "tasks": data["tasks"],
            "risks": data["risks"],
            "open_questions": data["open_questions"],
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    validate(DATA)
    ontology = to_ontology(DATA)
    json_text = json.dumps(ontology, ensure_ascii=False, indent=2) + "\n"
    html_text = render_html(DATA)

    if args.check:
        drift = []
        for path, expected in ((OUT_JSON, json_text), (OUT_HTML, html_text)):
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path))
        if drift:
            print("playbook-transport-stdio-design: DRIFT: " + ", ".join(drift))
            return 1
        print(
            "playbook-transport-stdio-design: OK "
            f"({len(DATA['requirements'])} requirements, {len(DATA['design'])} design, "
            f"{len(DATA['processes'])} processes, {len(DATA['acceptance'])} acceptance)"
        )
        return 0

    OUT_JSON.write_text(json_text, encoding="utf-8")
    OUT_HTML.write_text(html_text, encoding="utf-8")
    print(f"playbook-transport-stdio-design: wrote {OUT_JSON} and {OUT_HTML}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
