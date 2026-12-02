#!/usr/bin/env python3
"""Generate the upstream -> Go behaviour coverage registry.

The registry freezes machine-extracted, upstream-observable behaviours that the
regular shape gates (routes / tool descriptions / schemas / config / env) do
not see:

  1. synthetic tool dispatch branches in the Python agent loop,
  2. the EventType surface in both directions (Python <-> Go <-> frontend),
  3. queen phase-gated tool lists and the task_create pivot fields,
  4. Python test volume per directory against Go tests / ``// Parity:`` refs.

Every row carries an upstream anchor, a Go anchor (or empty), a status, an
owner and notes.  ``known_gaps`` records gaps found by human review with a
status (open / in_fix / fixed) and a link to the lane / commit / test.

Every tool in the Python queen phase lists must also appear in
``PHASE_GATE_DISPOSITIONS`` with a reviewed category (ported / go_extension /
not_applicable), source anchors that must resolve, and a proving test.  A new
phase-list tool without a disposition, a stale disposition, or a broken
anchor/test fails generation, so ``--check`` (wired into CI as
``coverage-registry-check``) turns red instead of silently adding a
``port_ungated`` row.

Usage:
    python3 go_hive/scripts/gen_coverage_registry.py           # write JSON + Markdown
    python3 go_hive/scripts/gen_coverage_registry.py --check   # exit 1 on drift
    python3 go_hive/scripts/gen_coverage_registry.py --self-test  # emitter-detector checks

The output is deterministic: sorted rows, no wall-clock timestamps, and all
paths are repository-relative.  ``--check`` recomputes the registry and
compares it (and the Markdown rendering) with the checked-in copies.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path
from typing import Any, Iterable

GENERATOR_VERSION = 3
ROOT = Path(__file__).resolve().parents[2]
GO = ROOT / "go_hive" / "go-hive"
GO_INTERNAL = GO / "internal"
GO_E2E = GO / "e2e"
FRONTEND_SRC = GO / "frontend" / "src"
JSON_PATH = ROOT / "go_hive" / "docs" / "coverage-registry.json"
MD_PATH = ROOT / "go_hive" / "docs" / "coverage-registry.md"

EXCLUDED_DIR_PARTS = {
    "__pycache__",
    ".pytest_cache",
    ".git",
    "node_modules",
    "dist",
    "test-results",
    "testdata",
    "vendor",
}

PY_SYNTHETIC = ROOT / "core" / "framework" / "agent_loop" / "internals" / "synthetic_tools.py"
PY_AGENT_LOOP = ROOT / "core" / "framework" / "agent_loop" / "agent_loop.py"
PY_EVENT_BUS = ROOT / "core" / "framework" / "host" / "event_bus.py"
PY_QUEEN_NODES = ROOT / "core" / "framework" / "agents" / "queen" / "nodes" / "__init__.py"
PY_QUEEN_ORCH = ROOT / "core" / "framework" / "server" / "queen_orchestrator.py"

GO_EVENT_TYPE = GO_INTERNAL / "eventbus" / "event_type.go"
GO_SYNTHETIC = GO_INTERNAL / "agentloop" / "synthetic_tools.go"
GO_QUEEN_PROMPT = GO_INTERNAL / "queen" / "prompt_sections.go"
GO_QUEEN_STATIC = GO_INTERNAL / "queen" / "static_prompt.go"
GO_CHAT_ROUTES = GO_INTERNAL / "server" / "chat_routes.go"

PY_EXECUTION_MANAGER = ROOT / "core" / "framework" / "host" / "execution_manager.py"
PY_QUEEN_LIFECYCLE_TOOLS = ROOT / "core" / "framework" / "tools" / "queen_lifecycle_tools.py"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


_TEXT_CACHE: dict[str, str] = {}
_LINES_CACHE: dict[str, list[str]] = {}


def read_text(path: Path) -> str:
    key = str(path)
    if key in _TEXT_CACHE:
        return _TEXT_CACHE[key]
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8", errors="ignore")
    _TEXT_CACHE[key] = text
    return text


def lines_for(path: Path) -> list[str]:
    key = str(path)
    if key not in _LINES_CACHE:
        _LINES_CACHE[key] = read_text(path).splitlines()
    return _LINES_CACHE[key]


def iter_files(base: Path, pattern: str) -> Iterable[Path]:
    if not base.exists():
        return
    for path in sorted(base.rglob(pattern)):
        if any(part in EXCLUDED_DIR_PARTS for part in path.relative_to(base).parts):
            continue
        if path.is_file():
            yield path


def count_lines(text: str) -> list[str]:
    return text.splitlines()


def find_line(path: Path, needle: str, start: int = 1) -> int:
    """Return the 1-based line number of the first occurrence of *needle*."""
    text = read_text(path)
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        if number >= start and needle in line:
            return number
    raise SystemExit(f"anchor not found: {needle!r} in {rel(path)}")


def find_line_optional(path: Path, needle: str) -> int:
    try:
        return find_line(path, needle)
    except SystemExit:
        return 0


def anchor(path: Path, line: int, kind: str = "") -> str:
    suffix = f" ({kind})" if kind else ""
    return f"{rel(path)}:{line}{suffix}"


def sha256_manifest(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: rel(item)):
        digest.update(rel(path).encode("utf-8"))
        digest.update(b"\0")
        digest.update(read_text(path).encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def md_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


# ---------------------------------------------------------------------------
# Dimension A: synthetic tool dispatch
# ---------------------------------------------------------------------------


def parse_python_synthetic_tools() -> dict[str, Any]:
    """Extract builders, the phase registry, and agent_loop dispatch branches."""
    text = read_text(PY_SYNTHETIC)
    lines = count_lines(text)

    # Builder functions and the tool name they construct.
    builder_fns: dict[str, dict[str, Any]] = {}
    fn_starts = [
        (index, match.group(1))
        for index, line in enumerate(lines)
        if (match := re.match(r"^def (build_[a-z0-9_]+_tool)\(", line))
    ]
    for position, (index, fn_name) in enumerate(fn_starts):
        end = fn_starts[position + 1][0] if position + 1 < len(fn_starts) else len(lines)
        body = "\n".join(lines[index:end])
        name_match = re.search(r'\bname\s*=\s*"([^"]+)"', body)
        tool_name = name_match.group(1) if name_match else fn_name
        builder_fns[tool_name] = {"function": fn_name, "line": index + 1}

    # SYNTHETIC_PHASE_TOOL_BUILDERS keys.
    phase_builders: dict[str, dict[str, Any]] = {}
    for index, line in enumerate(lines):
        if "SYNTHETIC_PHASE_TOOL_BUILDERS" in line and "=" in line:
            for inner in range(index + 1, len(lines)):
                if lines[inner].strip() == "}":
                    break
                match = re.match(r'\s*"([^"]+)"\s*:\s*([A-Za-z0-9_]+)', lines[inner])
                if match:
                    phase_builders[match.group(1)] = {
                        "builder": match.group(2),
                        "line": inner + 1,
                    }
            break

    # agent_loop.py tc.tool_name == "<name>" dispatch branches.
    loop_lines = count_lines(read_text(PY_AGENT_LOOP))
    branches: dict[str, dict[str, Any]] = {}
    for index, line in enumerate(loop_lines):
        match = re.search(r'tc\.tool_name\s*==\s*"([^"]+)"', line)
        if not match:
            continue
        name = match.group(1)
        entry = branches.setdefault(name, {"line": index + 1, "guards": []})
        if "new_colony" in line and "task_create" in line:
            entry["guards"].append("new_colony=true")

    return {
        "builders": builder_fns,
        "phase_builders": phase_builders,
        "branches": branches,
        "manifest": sha256_manifest([PY_SYNTHETIC, PY_AGENT_LOOP]),
    }


def parse_go_tool_constants(go_files: list[Path]) -> dict[str, str]:
    constants: dict[str, str] = {}
    pattern = re.compile(
        r"^\s*(?:const\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*"
        r'(?:[A-Za-z_][A-Za-z0-9_.\[\]]*\s*)?=\s*"([^"]+)"'
    )
    for path in go_files:
        for line in lines_for(path):
            match = pattern.match(line)
            if match and not line.lstrip().startswith("//"):
                constants.setdefault(match.group(1), match.group(2))
    return constants


# Files whose Name comparisons are history/log/surface classification, not dispatch.
# tool_surface_flat.go renders the CLI tool catalogue and contains `case
# "suggest_colony":` prose branches that explicitly say the tool is not ported;
# treating those as dispatch would hide the real gap.
NON_DISPATCH_FILES = {"conversation.go", "runtime_log.go", "tool_surface_flat.go"}
REGISTRY_FILES = {
    "synthetic_tools.go",
    "dynamic_tools.go",
    "routes_session_live_tools.go",
    "phase_tool_surface.go",
    "tool_surface_flat.go",
}
PROMPT_FILES = {"prompt_sections.go", "static_prompt.go"}


def scan_go_name(
    name: str,
    go_files: list[Path],
    constants: dict[str, str],
) -> list[dict[str, Any]]:
    """Collect same-name Go evidence, classified by kind."""
    evidence: list[dict[str, Any]] = []
    literal = re.escape(name)
    for path in go_files:
        in_non_dispatch_file = path.name in NON_DISPATCH_FILES
        for index, line in enumerate(lines_for(path)):
            if (
                name not in line
                and "Name:" not in line
                and ".Name" not in line
                and "ToolName" not in line
                and not line.lstrip().startswith("case ")
            ):
                continue
            if line.lstrip().startswith("//"):
                continue
            number = index + 1
            kind = ""

            # Name / ToolName == "literal"
            if not in_non_dispatch_file and re.search(
                rf'\b(?:[A-Za-z_][A-Za-z0-9_]*\.)?(?:ToolName|Name)\s*(?:==|!=)\s*"{literal}"',
                line,
            ):
                kind = "dispatch"
            # Name / ToolName == Constant where the constant resolves to name.
            elif not in_non_dispatch_file:
                match = re.search(
                    r"\b(?:[A-Za-z_][A-Za-z0-9_]*\.)?(?:ToolName|Name)\s*(?:==|!=)\s*([A-Za-z_][A-Za-z0-9_]*)",
                    line,
                )
                if match and constants.get(match.group(1)) == name:
                    kind = "dispatch"
            # case "<literal>":
            if not kind and not in_non_dispatch_file and re.match(rf'^\s*case\s+"{literal}"\s*:', line):
                kind = "dispatch"
            # case Constant where the constant resolves to name (e.g.
            # `case SuggestColonyToolName:` in colony_dispatch.go).
            if not kind and not in_non_dispatch_file:
                match = re.match(r'^\s*case\s+([A-Za-z_][A-Za-z0-9_]*)\s*:', line)
                if match and constants.get(match.group(1)) == name:
                    kind = "dispatch"
            # Tool definition literal or a named constant that resolves to it.
            if not kind and re.search(rf'\bName:\s*"{literal}"', line):
                kind = "builder" if path.name == "synthetic_tools.go" else "tool_def"
            if not kind:
                match = re.search(r"\bName:\s*([A-Za-z_][A-Za-z0-9_]*)", line)
                if match and constants.get(match.group(1)) == name:
                    kind = "builder" if path.name == "synthetic_tools.go" else "tool_def"
            # Registry map key (phase builders, dynamic refresh, live tools).
            if not kind and path.name in REGISTRY_FILES and re.match(rf'^\s*"{literal}"\s*:', line):
                kind = "registration"
            # Named constant for the tool.
            if not kind and re.match(
                rf"\s*(?:const\s+)?[A-Za-z_][A-Za-z0-9_]*\s*"
                rf'(?:[A-Za-z_][A-Za-z0-9_.\[\]]*\s*)?=\s*"{literal}"',
                line,
            ):
                kind = "builder"
            # Prompt prose mention.
            if not kind and path.name in PROMPT_FILES and f'"{name}"' in line:
                kind = "prompt"

            if kind:
                evidence.append(
                    {
                        "kind": kind,
                        "path": rel(path),
                        "line": number,
                        "text": line.strip()[:160],
                    }
                )
    return evidence


def build_synthetic_rows(py: dict[str, Any], go_files: list[Path], constants: dict[str, str]) -> list[dict[str, Any]]:
    names = sorted(set(py["builders"]) | set(py["phase_builders"]) | set(py["branches"]))
    rows: list[dict[str, Any]] = []
    for name in names:
        builder = py["builders"].get(name)
        phase = py["phase_builders"].get(name)
        branch = py["branches"].get(name)

        anchors: list[str] = []
        sources: list[str] = []
        if branch:
            anchors.append(anchor(PY_AGENT_LOOP, branch["line"], "dispatch branch"))
            sources.append("agent_loop dispatch")
        if builder:
            anchors.append(anchor(PY_SYNTHETIC, builder["line"], f"{builder['function']}"))
            sources.append("synthetic builder")
        if phase:
            anchors.append(anchor(PY_SYNTHETIC, phase["line"], "SYNTHETIC_PHASE_TOOL_BUILDERS"))
            sources.append("phase builder registry")

        evidence = scan_go_name(name, go_files, constants)
        kinds = {item["kind"] for item in evidence}
        if "dispatch" in kinds or "tool_def" in kinds:
            status = "dispatch_port"
        elif "builder" in kinds:
            status = "builder_only"
        else:
            status = "missing"

        priority = {"dispatch": 0, "tool_def": 1, "builder": 2, "registration": 3, "prompt": 4}
        ordered = sorted(
            evidence,
            key=lambda item: (priority.get(item["kind"], 9), item["path"], item["line"]),
        )
        go_anchors = "; ".join(anchor(ROOT / item["path"], item["line"], item["kind"]) for item in ordered[:4])

        notes = []
        if phase:
            notes.append("phase-gated synthetic (builders map only)")
        if branch and branch["guards"]:
            notes.append("branch guard: " + ", ".join(sorted(set(branch["guards"]))))
        if "prompt" in kinds and not ({"dispatch", "tool_def", "builder", "registration"} & kinds):
            notes.append("Go has prompt prose only")
        if not evidence:
            notes.append("no same-name Go reference found")
        if status == "builder_only":
            notes.append("builder/definition only; no same-name dispatch/intercept in Go")
        if status == "missing" and evidence:
            notes.append("name registered in Go but no callable tool definition")
        if name == "task_create":
            notes.append("new_colony pivot absent at HEAD; see gap:task_create_new_colony_pivot")

        rows.append(
            {
                "id": f"synthetic:{name}",
                "tool": name,
                "upstream_anchor": "; ".join(anchors),
                "go_anchor": go_anchors,
                "status": status,
                "owner": "agentloop",
                "notes": "; ".join(notes),
                "sources": sources,
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Dimension B: events, both directions
# ---------------------------------------------------------------------------


def parse_python_events() -> list[dict[str, Any]]:
    text = read_text(PY_EVENT_BUS)
    lines = count_lines(text)
    start = None
    for index, line in enumerate(lines):
        if line.startswith("class EventType(StrEnum):"):
            start = index + 1
            break
    if start is None:
        raise SystemExit("EventType class not found in event_bus.py")
    events = []
    for index in range(start, len(lines)):
        line = lines[index]
        if line and not line.startswith((" ", "\t")):
            break
        match = re.match(r'^\s{4}([A-Z][A-Z0-9_]*)\s*=\s*"([^"]+)"', line)
        if match:
            events.append(
                {
                    "constant": match.group(1),
                    "value": match.group(2),
                    "path": PY_EVENT_BUS,
                    "line": index + 1,
                }
            )
    return events


def parse_go_events() -> tuple[list[dict[str, Any]], dict[str, str]]:
    events = []
    constants: dict[str, str] = {}
    pattern = re.compile(r'^\s*(?:const\s+)?(Event[A-Za-z0-9_]+)\s+EventType\s*=\s*"([^"]+)"')
    for index, line in enumerate(lines_for(GO_EVENT_TYPE)):
        match = pattern.match(line)
        if match:
            events.append(
                {
                    "constant": match.group(1),
                    "value": match.group(2),
                    "line": index + 1,
                }
            )
            constants[match.group(1)] = match.group(2)
    return events, constants


def parse_go_default_sse_types() -> set[str]:
    """Event names in the default session SSE feed (routes_events.py mirror).

    ``handleSessionEventsStream`` falls back to this curated set when a client
    passes no ``?types=`` filter, and filters live events through the same
    map, so a name absent here never reaches a default chat subscriber.
    """
    lines = lines_for(GO_CHAT_ROUTES)
    start = None
    for index, line in enumerate(lines):
        if line.startswith("var defaultSessionEventTypes = map[string]struct{}{"):
            start = index
            break
    if start is None:
        raise SystemExit("defaultSessionEventTypes map not found in chat_routes.go")
    names: set[str] = set()
    for line in lines[start + 1 :]:
        if line.startswith("}"):
            break
        match = re.match(r'\s*"([a-z0-9_]+)":\s*\{\}', line)
        if match:
            names.add(match.group(1))
    if len(names) < 40:
        raise SystemExit(
            f"defaultSessionEventTypes parse found only {len(names)} entries; parser is stale"
        )
    return names


def go_function_spans(lines: list[str]) -> list[tuple[int, int, str, str]]:
    starts = [index for index, line in enumerate(lines) if line.startswith("func ")]
    spans = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        header = lines[start]
        match = re.match(r"func\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)", header)
        name = match.group(1) if match else ""
        spans.append((start, end, name, "\n".join(lines[start:end])))
    return spans


def find_function(span_list: list[tuple[int, int, str, str]], line_index: int) -> tuple[str, str]:
    chosen = ("", "")
    for start, end, name, body in span_list:
        if start <= line_index < end:
            chosen = (name, body)
        elif start > line_index:
            break
    return chosen


# Publish call shapes that put an event on a bus.  Matching the callee name
# keeps package/receiver qualifiers (``eventbus.PublishGlobal``, ``bus.Publish``)
# and chained receivers (``GetGlobalEventBus().Publish``) working, while
# unrelated helpers such as ``integrations.PublishAttachFileResult`` do not
# count as event emitters.
PUBLISH_CALL = re.compile(r"\bPublish(?:Global)?\(")


def is_emitter_function(func_name: str, body: str) -> bool:
    """Whether a Go function is a producer for event-bus events.

    An emitter is a dedicated ``Emit*`` helper or a function whose body calls
    ``Publish`` / ``PublishGlobal``, bare or package/receiver-qualified.
    """
    if func_name.startswith("Emit"):
        return True
    return PUBLISH_CALL.search(body) is not None


def build_event_emitter_index(
    go_files: list[Path],
) -> tuple[dict[str, list[tuple[str, int]]], dict[str, list[tuple[str, int]]]]:
    """Map Go event constant -> emitter sites, plus every non-declaration usage."""
    index: dict[str, list[tuple[str, int]]] = defaultdict(list)
    usages: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for path in go_files:
        if path.name in {"event_type.go", "event_type_lookup.go"}:
            continue
        lines = lines_for(path)
        spans = go_function_spans(lines)
        for number, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            for ident in re.findall(r"\bEvent[A-Za-z0-9_]+\b", line):
                if stripped == ident or stripped == ident + ",":
                    continue
                usages[ident].append((rel(path), number))
                func_name, body = find_function(spans, number - 1)
                if is_emitter_function(func_name, body):
                    index[ident].append((rel(path), number))
    return index, usages


# ---------------------------------------------------------------------------
# Emitter-gap classification
# ---------------------------------------------------------------------------

# Allowed machine-readable categories for an event that has a Go constant but
# no detected Go bus emitter.  ``true_gap`` is the default: an event is only
# excused when a reviewed entry below says why the absence is not a product
# defect.
EVENT_GAP_CATEGORIES = (
    "synthetic_sse",
    "graph_era",
    "no_producer",
    "reference_unreachable",
    "true_gap",
)

# Human-reviewed classification of every emitter-missing event.  Each entry
# must cite a real source anchor; the generator fails if an anchor disappears,
# if an event gains an emitter (stale classification), or if a duplicate entry
# is added.  Events without an entry are reported as ``true_gap`` so new
# detection can never be silently excused.
EVENT_EMITTER_GAP_CLASSIFICATIONS: tuple[dict[str, Any], ...] = (
    {
        "event": "session_snapshot",
        "category": "synthetic_sse",
        "rationale": "fresh subscribers receive a synthesized first frame queued directly, not a bus Publish",
        "anchors": (
            (
                GO_CHAT_ROUTES,
                "snapshotEvent := eventbus.NewAgentEvent(eventbus.EventSessionSnapshot, chatStreamID)",
                "direct SSE frame",
            ),
        ),
    },
    {
        "event": "trigger_available",
        "category": "synthetic_sse",
        "rationale": "authoritative trigger replay builds ephemeral frames and never publishes them to the bus",
        "anchors": (
            (
                GO_CHAT_ROUTES,
                "eventType := eventbus.EventTriggerAvailable",
                "ephemeral trigger frame",
            ),
        ),
    },
    {
        "event": "execution_resurrected",
        "category": "graph_era",
        "rationale": "sole producer is the Python graph execution host, which Go does not port",
        "anchors": (
            (PY_EXECUTION_MANAGER, "type=EventType.EXECUTION_RESURRECTED", "graph-host publish"),
        ),
    },
    {
        "event": "stream_started",
        "category": "graph_era",
        "rationale": "sole producer is the Python graph execution host, which Go does not port",
        "anchors": (
            (PY_EXECUTION_MANAGER, "type=EventType.STREAM_STARTED", "graph-host publish"),
        ),
    },
    {
        "event": "stream_stopped",
        "category": "graph_era",
        "rationale": "sole producer is the Python graph execution host, which Go does not port",
        "anchors": (
            (PY_EXECUTION_MANAGER, "type=EventType.STREAM_STOPPED", "graph-host publish"),
        ),
    },
    {
        "event": "goal_achieved",
        "category": "no_producer",
        "rationale": "upstream defines the constant but has no production Publish site; not a Go defect",
        "anchors": (
            (PY_EVENT_BUS, 'GOAL_ACHIEVED = "goal_achieved"', "constant only; no Publish site"),
        ),
    },
    {
        "event": "state_conflict",
        "category": "no_producer",
        "rationale": "upstream defines the constant but has no production Publish site; not a Go defect",
        "anchors": (
            (PY_EVENT_BUS, 'STATE_CONFLICT = "state_conflict"', "constant only; no Publish site"),
        ),
    },
    {
        "event": "missed_triggers",
        "category": "no_producer",
        "rationale": "only the EventType constant exists upstream; the resolve route does not publish this event",
        "anchors": (
            (PY_EVENT_BUS, 'MISSED_TRIGGERS = "missed_triggers"', "constant only; no Publish site"),
        ),
    },
    {
        "event": "task_list_reset",
        "category": "no_producer",
        "rationale": "upstream only lists the event in the replay allowlist; no production Publish site",
        "anchors": (
            (PY_EVENT_BUS, 'TASK_LIST_RESET = "task_list_reset"', "constant only; no Publish site"),
        ),
    },
    {
        "event": "task_list_reattach_mismatch",
        "category": "no_producer",
        "rationale": "only the EventType constant exists upstream; no production Publish site",
        "anchors": (
            (
                PY_EVENT_BUS,
                'TASK_LIST_REATTACH_MISMATCH = "task_list_reattach_mismatch"',
                "constant only; no Publish site",
            ),
        ),
    },
    {
        "event": "credentials_required",
        "category": "reference_unreachable",
        "rationale": (
            "the only publish sits behind an outer except CredentialError, but the helper catches "
            "every exception and never re-raises, so the reference path is unreachable"
        ),
        "anchors": (
            (PY_QUEEN_LIFECYCLE_TOOLS, "except CredentialError as e:", "outer catch"),
            (
                PY_QUEEN_LIFECYCLE_TOOLS,
                "compute_unavailable_tools raised, proceeding without credential-based tool filtering",
                "catch-all swallows the error",
            ),
        ),
    },
)

# Allowed machine-readable categories for an event that has a Go constant but
# no frontend reference.  ``true_gap`` is the default: an absence is only
# excused when a reviewed entry below says why it is not a product defect.
EVENT_FRONTEND_GAP_CATEGORIES = (
    "frontend_noop",
    "out_of_scope",
    "true_gap",
)

# Human-reviewed classification of every event with a Go constant and no
# frontend reference.  ``frontend_noop`` is only valid when the default
# session SSE feed never delivers the event: a delivered event without a
# consumer silently drops a live signal, so that stays a product gap.
# ``out_of_scope`` additionally requires that Go has no emitter.  The
# generator fails on a duplicate, on a stale entry (the event gained a
# frontend reference or an emitter), and when an evidence anchor disappears.
EVENT_FRONTEND_GAP_CLASSIFICATIONS: tuple[dict[str, Any], ...] = (
    {
        "event": "tool_call_replay_detected",
        "category": "frontend_noop",
        "rationale": (
            "the reference frontend has no consumer and the event is not in the default session "
            "SSE feed, so no chat surface receives it; the loop's product behaviour (warn, then "
            "still execute) travels in the tool result carried by the existing tool_call_completed "
            "path, so a dedicated toast/pill would be an invention"
        ),
        "anchors": (
            (
                GO_INTERNAL / "agentloop" / "replay.go",
                "const replaySteerPrefix",
                "steer prefix on the tool result",
            ),
            (
                ROOT / "core" / "frontend" / "src" / "lib" / "chat-helpers.ts",
                'case "tool_call_completed":',
                "reference consumer path for the tool result",
            ),
            (
                GO_CHAT_ROUTES,
                "var defaultSessionEventTypes = map[string]struct{}{",
                "default session SSE feed (excludes it)",
            ),
        ),
    },
    {
        "event": "execution_resurrected",
        "category": "out_of_scope",
        "rationale": (
            "graph-era event: its only producer is the Python graph execution host, Go has no "
            "graph host and no emitter, and it is not in the default session SSE feed"
        ),
        "anchors": (
            (PY_EXECUTION_MANAGER, "type=EventType.EXECUTION_RESURRECTED", "graph-host publish"),
            (
                GO_CHAT_ROUTES,
                "var defaultSessionEventTypes = map[string]struct{}{",
                "default session SSE feed (excludes it)",
            ),
        ),
    },
)

_EVENT_GAP_INDEX: dict[str, dict[str, Any]] | None = None


def _build_event_gap_index(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for entry in entries:
        name = entry["event"]
        if name in index:
            raise SystemExit(f"coverage-registry: duplicate emitter-gap classification for {name!r}")
        category = entry["category"]
        if category not in EVENT_GAP_CATEGORIES:
            raise SystemExit(f"coverage-registry: unknown emitter-gap category {category!r} for {name!r}")
        anchors = [anchor(path, find_line(path, needle), label) for path, needle, label in entry["anchors"]]
        if not anchors:
            raise SystemExit(f"coverage-registry: emitter-gap classification for {name!r} has no evidence anchor")
        index[name] = {
            "category": category,
            "evidence": "; ".join(anchors),
            "rationale": entry["rationale"],
        }
    return index


def event_gap_classification_index(
    entries: Iterable[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return event -> reviewed classification, resolving every evidence anchor.

    ``entries`` exists for self-tests; production callers use the module table.
    """
    if entries is not None:
        return _build_event_gap_index(entries)
    global _EVENT_GAP_INDEX
    if _EVENT_GAP_INDEX is None:
        _EVENT_GAP_INDEX = _build_event_gap_index(EVENT_EMITTER_GAP_CLASSIFICATIONS)
    return _EVENT_GAP_INDEX


def event_emitter_gap(
    name: str,
    *,
    go_const: bool,
    go_emitter: bool,
    fallback_evidence: str = "",
) -> dict[str, Any]:
    """Classify a missing emitter without hiding an unclassified gap."""
    if not (go_const and not go_emitter):
        return {"category": None, "evidence": "", "rationale": "", "product_gap": False}
    reviewed = event_gap_classification_index().get(name)
    if reviewed is not None:
        return {
            "category": reviewed["category"],
            "evidence": reviewed["evidence"],
            "rationale": reviewed["rationale"],
            "product_gap": reviewed["category"] == "true_gap",
        }
    return {
        "category": "true_gap",
        "evidence": fallback_evidence or "(no reviewed classification; detected gap)",
        "rationale": "unclassified emitter gap; counted as a product gap",
        "product_gap": True,
    }


def is_product_emitter_gap(row: dict[str, Any]) -> bool:
    """Only an unclassified/true gap counts as a product emitter gap."""
    return bool(
        row.get("go_const")
        and not row.get("go_emitter")
        and (row.get("emitter_gap_category") or "true_gap") == "true_gap"
    )


def emitter_gap_gate(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Return product emitter gaps; an empty list means the gate passes."""
    failures: list[str] = []
    for row in rows:
        if not is_product_emitter_gap(row):
            continue
        name = row.get("name", row.get("id", "?"))
        evidence = row.get("emitter_gap_evidence") or "no evidence anchor"
        failures.append(f"{name}: true_gap ({evidence})")
    return failures


def emitter_gap_summary(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Count detected emitter absences by category and product-gap status."""
    categories = {category: 0 for category in EVENT_GAP_CATEGORIES}
    detected = 0
    product_events: list[str] = []
    for row in rows:
        if not (row.get("go_const") and not row.get("go_emitter")):
            continue
        detected += 1
        category = row.get("emitter_gap_category") or "true_gap"
        categories[category] = categories.get(category, 0) + 1
        if category == "true_gap":
            product_events.append(row.get("name", row.get("id", "?")))
    return {
        "emitter_missing": detected,
        "emitter_missing_classified": detected - len(product_events),
        "emitter_missing_product": len(product_events),
        "emitter_missing_product_events": sorted(product_events),
        "emitter_gap_categories": categories,
    }


_FRONTEND_GAP_INDEX: dict[str, dict[str, Any]] | None = None


def _build_frontend_gap_index(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for entry in entries:
        name = entry["event"]
        if name in index:
            raise SystemExit(f"coverage-registry: duplicate frontend-gap classification for {name!r}")
        category = entry["category"]
        if category not in EVENT_FRONTEND_GAP_CATEGORIES:
            raise SystemExit(f"coverage-registry: unknown frontend-gap category {category!r} for {name!r}")
        anchors = [anchor(path, find_line(path, needle), label) for path, needle, label in entry["anchors"]]
        if not anchors:
            raise SystemExit(f"coverage-registry: frontend-gap classification for {name!r} has no evidence anchor")
        index[name] = {
            "category": category,
            "evidence": "; ".join(anchors),
            "rationale": entry["rationale"],
        }
    return index


def frontend_gap_classification_index(
    entries: Iterable[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return event -> reviewed frontend-gap classification with resolved anchors."""
    if entries is not None:
        return _build_frontend_gap_index(entries)
    global _FRONTEND_GAP_INDEX
    if _FRONTEND_GAP_INDEX is None:
        _FRONTEND_GAP_INDEX = _build_frontend_gap_index(EVENT_FRONTEND_GAP_CLASSIFICATIONS)
    return _FRONTEND_GAP_INDEX


def event_frontend_gap(
    name: str,
    *,
    go_const: bool,
    frontend_handler: bool,
    fallback_evidence: str = "",
) -> dict[str, Any]:
    """Classify a missing frontend consumer without hiding an unreviewed gap."""
    if not (go_const and not frontend_handler):
        return {"category": None, "evidence": "", "rationale": "", "product_gap": False}
    reviewed = frontend_gap_classification_index().get(name)
    if reviewed is not None:
        return {
            "category": reviewed["category"],
            "evidence": reviewed["evidence"],
            "rationale": reviewed["rationale"],
            "product_gap": reviewed["category"] == "true_gap",
        }
    return {
        "category": "true_gap",
        "evidence": fallback_evidence or "(no reviewed classification; detected gap)",
        "rationale": "unclassified frontend gap; counted as a product gap",
        "product_gap": True,
    }


def is_product_frontend_gap(row: dict[str, Any]) -> bool:
    """Only an unclassified/true gap counts as a product frontend gap."""
    return bool(
        row.get("go_const")
        and not row.get("frontend_handler")
        and (row.get("frontend_gap_category") or "true_gap") == "true_gap"
    )


def frontend_gap_gate(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Return product frontend gaps; an empty list means the gate passes."""
    failures: list[str] = []
    for row in rows:
        if not is_product_frontend_gap(row):
            continue
        name = row.get("name", row.get("id", "?"))
        evidence = row.get("frontend_gap_evidence") or "no evidence anchor"
        failures.append(f"{name}: true_gap ({evidence})")
    return failures


def frontend_gap_summary(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Count detected frontend absences by category and product-gap status."""
    categories = {category: 0 for category in EVENT_FRONTEND_GAP_CATEGORIES}
    detected = 0
    product_events: list[str] = []
    for row in rows:
        if not (row.get("go_const") and not row.get("frontend_handler")):
            continue
        detected += 1
        category = row.get("frontend_gap_category") or "true_gap"
        categories[category] = categories.get(category, 0) + 1
        if category == "true_gap":
            product_events.append(row.get("name", row.get("id", "?")))
    return {
        "frontend_missing": detected,
        "frontend_missing_classified": detected - len(product_events),
        "frontend_missing_product": len(product_events),
        "frontend_missing_product_events": sorted(product_events),
        "frontend_gap_categories": categories,
    }


def validate_frontend_gap_classifications(
    index: dict[str, dict[str, Any]],
    event_rows: Iterable[dict[str, Any]],
    default_sse_types: set[str],
) -> list[str]:
    """Reject stale, duplicate-shaped, evidence-free, or deliverable no-ops."""
    errors: list[str] = []
    rows_by_name = {row["name"]: row for row in event_rows}
    for name, entry in index.items():
        row = rows_by_name.get(name)
        if row is None:
            errors.append(f"{name}: classified but no event row exists")
            continue
        if not row["go_const"]:
            errors.append(f"{name}: classified but Go const is missing")
        elif row["frontend_handler"]:
            errors.append(f"{name}: stale classification; a frontend reference is now detected")
        if entry["category"] == "frontend_noop" and name in default_sse_types:
            errors.append(
                f"{name}: frontend_noop but the event is in the default session SSE feed"
            )
        if entry["category"] == "out_of_scope" and row["go_emitter"]:
            errors.append(f"{name}: out_of_scope but a Go emitter is now detected")
        if not entry["evidence"]:
            errors.append(f"{name}: classification has no evidence anchor")
    for row in event_rows:
        if row["go_const"] and not row["frontend_handler"]:
            category = row.get("frontend_gap_category") or "true_gap"
            if category not in EVENT_FRONTEND_GAP_CATEGORIES:
                errors.append(f"{row['name']}: unknown frontend-gap category {category!r}")
            if not row.get("frontend_gap_evidence"):
                errors.append(f"{row['name']}: missing frontend-gap evidence anchor")
    return errors


def validate_event_gap_classifications(
    index: dict[str, dict[str, Any]],
    event_rows: Iterable[dict[str, Any]],
) -> list[str]:
    """Reject stale, duplicate-shaped, or evidence-free classifications."""
    errors: list[str] = []
    rows_by_name = {row["name"]: row for row in event_rows}
    for name, entry in index.items():
        row = rows_by_name.get(name)
        if row is None:
            errors.append(f"{name}: classified but no event row exists")
            continue
        if not row["go_const"]:
            errors.append(f"{name}: classified but Go const is missing")
        elif row["go_emitter"]:
            errors.append(f"{name}: stale classification; a Go emitter is now detected")
        if not entry["evidence"]:
            errors.append(f"{name}: classification has no evidence anchor")
    for row in event_rows:
        if row["go_const"] and not row["go_emitter"]:
            category = row.get("emitter_gap_category") or "true_gap"
            if category not in EVENT_GAP_CATEGORIES:
                errors.append(f"{row['name']}: unknown category {category!r}")
            if not row.get("emitter_gap_evidence"):
                errors.append(f"{row['name']}: missing evidence anchor")
    return errors


def self_test() -> int:
    """Guard the emitter detector and the emitter-gap classification."""
    cases = [
        ("EmitToolCallStarted", "b.Publish(event)", True),
        ("publishCredentialCatalogEvent", "eventbus.PublishGlobal(&eventbus.AgentEvent{})", True),
        ("handleCRMChanged", "eventbus.PublishGlobal(event)", True),
        ("finish", "bus.Publish(event)", True),
        ("flush", "GetGlobalEventBus().Publish(event)", True),
        ("executeTool", "integrations.PublishAttachFileResult(content, refs, root)", False),
        ("emitDeclared", "", False),
        ("packageVar", "var catalog = []eventbus.EventType{eventbus.EventToolCatalogRefreshed}", False),
    ]
    failures = [
        f"{func_name}: expected emitter={expected}, body={body!r}"
        for func_name, body, expected in cases
        if is_emitter_function(func_name, body) is not expected
    ]

    # End-to-end guard on the production sites that exposed the PublishGlobal
    # blind spot: a matcher change that drops them must fail loudly.
    emitter_index, _ = build_event_emitter_index(
        [path for path in iter_files(GO, "*.go") if not path.name.endswith("_test.go")]
    )
    expected_constants = (
        "EventCredentialProviderConnected",
        "EventCredentialProviderDisconnected",
        "EventToolCatalogRefreshed",
    )
    for constant in expected_constants:
        if not emitter_index.get(constant):
            failures.append(f"no Go emitter found for {constant}")

    # Classification guard: every current emitter absence must be reviewed,
    # and there must be no product emitter gap hiding in the tree.
    py_events = parse_python_events()
    go_events, _ = parse_go_events()
    default_sse_types = parse_go_default_sse_types()
    frontend_index = build_frontend_event_index(
        {item["value"] for item in py_events} | {item["value"] for item in go_events}
    )
    event_rows, event_summary = build_event_rows(
        py_events, go_events, emitter_index, {}, frontend_index, default_sse_types
    )
    failures.extend(validate_event_gap_classifications(event_gap_classification_index(), event_rows))
    failures.extend(
        validate_frontend_gap_classifications(
            frontend_gap_classification_index(), event_rows, default_sse_types
        )
    )

    expected_missing = {
        "credentials_required",
        "execution_resurrected",
        "goal_achieved",
        "missed_triggers",
        "session_snapshot",
        "state_conflict",
        "stream_started",
        "stream_stopped",
        "task_list_reattach_mismatch",
        "task_list_reset",
        "trigger_available",
    }
    missing_names = {
        row["name"] for row in event_rows if row["go_const"] and not row["go_emitter"]
    }
    if missing_names != expected_missing:
        failures.append(
            "emitter-missing event set changed: "
            f"expected {sorted(expected_missing)}, got {sorted(missing_names)}"
        )
    product_gaps = emitter_gap_gate(event_rows)
    if product_gaps:
        failures.append("product emitter gap(s) remain: " + "; ".join(product_gaps))

    # The gate must fail for an unclassified/true gap and must not count a
    # reviewed non-gap as a product emitter gap.
    true_gap_row = {
        "name": "synthetic_true_gap_probe",
        "go_const": True,
        "go_emitter": False,
        "emitter_gap_category": "true_gap",
        "emitter_gap_evidence": "self-test probe",
    }
    if not emitter_gap_gate([true_gap_row]):
        failures.append("true-gap case did not fail the product emitter-gap gate")
    classified_row = {
        **true_gap_row,
        "name": "session_snapshot",
        "emitter_gap_category": "synthetic_sse",
    }
    if emitter_gap_gate([classified_row]):
        failures.append("classified non-gap was counted as a product emitter gap")
    if emitter_gap_summary([classified_row])["emitter_missing_product"] != 0:
        failures.append("classified non-gap was counted in the product emitter-gap total")
    if emitter_gap_summary([true_gap_row])["emitter_missing_product"] != 1:
        failures.append("true-gap case was not counted in the product emitter-gap total")

    # Same guard for frontend consumers: every detected absence is reviewed,
    # no product frontend gap hides in the tree, and a no-op is only accepted
    # for an event the default SSE feed never delivers.
    expected_frontend_missing = {"execution_resurrected", "tool_call_replay_detected"}
    frontend_missing_names = {
        row["name"] for row in event_rows if row["go_const"] and not row["frontend_handler"]
    }
    if frontend_missing_names != expected_frontend_missing:
        failures.append(
            "frontend-missing event set changed: "
            f"expected {sorted(expected_frontend_missing)}, got {sorted(frontend_missing_names)}"
        )
    frontend_product_gaps = frontend_gap_gate(event_rows)
    if frontend_product_gaps:
        failures.append("product frontend gap(s) remain: " + "; ".join(frontend_product_gaps))

    frontend_true_gap = {
        "name": "synthetic_frontend_true_gap_probe",
        "go_const": True,
        "go_emitter": True,
        "frontend_handler": False,
        "frontend_gap_category": "true_gap",
        "frontend_gap_evidence": "self-test probe",
    }
    if not frontend_gap_gate([frontend_true_gap]):
        failures.append("true-gap case did not fail the product frontend-gap gate")
    frontend_noop_row = {
        **frontend_true_gap,
        "name": "tool_call_replay_detected",
        "frontend_gap_category": "frontend_noop",
    }
    if frontend_gap_gate([frontend_noop_row]):
        failures.append("classified frontend no-op was counted as a product frontend gap")
    if frontend_gap_summary([frontend_noop_row])["frontend_missing_product"] != 0:
        failures.append("frontend no-op was counted in the product frontend-gap total")
    if frontend_gap_summary([frontend_true_gap])["frontend_missing_product"] != 1:
        failures.append("frontend true-gap case was not counted in the product total")

    delivered_noop = {**frontend_noop_row, "name": "session_snapshot"}
    probe_index = {
        "session_snapshot": {
            "category": "frontend_noop",
            "evidence": "probe",
            "rationale": "probe",
        }
    }
    if not validate_frontend_gap_classifications(probe_index, [delivered_noop], default_sse_types):
        failures.append("frontend_noop for an event in the default SSE feed was not rejected")
    stale_probe = {**frontend_noop_row, "frontend_handler": True}
    stale_index = {
        "tool_call_replay_detected": {
            "category": "frontend_noop",
            "evidence": "probe",
            "rationale": "probe",
        }
    }
    if not validate_frontend_gap_classifications(stale_index, [stale_probe], default_sse_types):
        failures.append("stale frontend classification was not rejected")

    if failures:
        print("coverage-registry: self-test FAILED", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    print(
        "coverage-registry: self-test OK "
        f"({len(cases)} matcher cases, {len(expected_constants)} production emitters, "
        f"{event_summary['emitter_missing']} classified emitter gaps, "
        f"{event_summary['emitter_missing_product']} product emitter gaps, "
        f"{event_summary['frontend_missing_classified']} classified frontend gaps, "
        f"{event_summary['frontend_missing_product']} product frontend gaps)"
    )
    return 0


def build_frontend_event_index(values: set[str]) -> dict[str, list[tuple[str, int]]]:
    index: dict[str, list[tuple[str, int]]] = defaultdict(list)
    quoted = re.compile(r'["\'`]([a-z][a-z0-9_]{2,})["\'`]')
    for path in iter_files(FRONTEND_SRC, "*.ts"):
        if ".test." in path.name or ".spec." in path.name:
            continue
        for number, line in enumerate(lines_for(path), start=1):
            for match in quoted.finditer(line):
                value = match.group(1)
                if value in values:
                    index[value].append((rel(path), number))
    for path in iter_files(FRONTEND_SRC, "*.tsx"):
        if ".test." in path.name or ".spec." in path.name:
            continue
        for number, line in enumerate(lines_for(path), start=1):
            for match in quoted.finditer(line):
                value = match.group(1)
                if value in values:
                    index[value].append((rel(path), number))
    return index


def build_event_rows(
    py_events: list[dict[str, Any]],
    go_events: list[dict[str, Any]],
    emitter_index: dict[str, list[tuple[str, int]]],
    usage_index: dict[str, list[tuple[str, int]]],
    frontend_index: dict[str, list[tuple[str, int]]],
    default_sse_types: set[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if default_sse_types is None:
        default_sse_types = parse_go_default_sse_types()
    go_by_value = {item["value"]: item for item in go_events}
    py_values = {item["value"] for item in py_events}
    rows: list[dict[str, Any]] = []

    for event in sorted(py_events, key=lambda item: item["value"]):
        value = event["value"]
        go = go_by_value.get(value)
        emit_sites = emitter_index.get(go["constant"], []) if go else []
        usages = usage_index.get(go["constant"], []) if go else []
        front_sites = frontend_index.get(value, [])
        has_const = go is not None
        has_emitter = bool(emit_sites)
        has_frontend = bool(front_sites)

        if not has_const:
            status = "missing"
        elif has_emitter and has_frontend:
            status = "ported"
        elif has_emitter or has_frontend:
            status = "partial"
        else:
            status = "go_const_only"

        go_anchor_parts = []
        if go:
            go_anchor_parts.append(anchor(GO_EVENT_TYPE, go["line"], "const"))
        if emit_sites:
            path, line = sorted(emit_sites)[0]
            go_anchor_parts.append(anchor(ROOT / path, line, "emitter"))
        if front_sites:
            path, line = sorted(front_sites)[0]
            go_anchor_parts.append(anchor(ROOT / path, line, "frontend"))

        missing = []
        if not has_const:
            missing.append("Go const")
        if not has_emitter:
            missing.append("Go emitter")
        if not has_frontend:
            missing.append("frontend handler")
        notes = "missing: " + ", ".join(missing) if missing else "all three layers present"
        if emit_sites:
            notes += f"; emitter sites={len(emit_sites)}"
        elif usages:
            notes += f"; {len(usages)} non-Publish reference(s) — may be a direct queue, not an Emit*/Publish emitter"
        if front_sites:
            notes += f"; frontend refs={len(front_sites)}"

        gap = event_emitter_gap(
            value,
            go_const=has_const,
            go_emitter=has_emitter,
            fallback_evidence=anchor(event["path"], event["line"], event["constant"]),
        )
        frontend_gap = event_frontend_gap(
            value,
            go_const=has_const,
            frontend_handler=has_frontend,
            fallback_evidence=anchor(event["path"], event["line"], event["constant"]),
        )

        rows.append(
            {
                "id": f"event:{value}",
                "name": value,
                "upstream_anchor": anchor(event["path"], event["line"], event["constant"]),
                "go_anchor": "; ".join(go_anchor_parts),
                "status": status,
                "owner": "eventbus" if has_const else "agentloop+frontend",
                "notes": notes,
                "go_const": has_const,
                "go_emitter": has_emitter,
                "frontend_handler": has_frontend,
                "sse_default_feed": value in default_sse_types,
                "emitter_gap_category": gap["category"],
                "emitter_gap_evidence": gap["evidence"],
                "emitter_gap_rationale": gap["rationale"],
                "emitter_gap_product": gap["product_gap"],
                "frontend_gap_category": frontend_gap["category"],
                "frontend_gap_evidence": frontend_gap["evidence"],
                "frontend_gap_rationale": frontend_gap["rationale"],
                "frontend_gap_product": frontend_gap["product_gap"],
            }
        )

    go_only = [item for item in go_events if item["value"] not in py_values]
    for event in sorted(go_only, key=lambda item: item["value"]):
        value = event["value"]
        emit_sites = emitter_index.get(event["constant"], [])
        front_sites = frontend_index.get(value, [])
        gap = event_emitter_gap(
            value,
            go_const=True,
            go_emitter=bool(emit_sites),
            fallback_evidence=anchor(GO_EVENT_TYPE, event["line"], "const"),
        )
        frontend_gap = event_frontend_gap(
            value,
            go_const=True,
            frontend_handler=bool(front_sites),
            fallback_evidence=anchor(GO_EVENT_TYPE, event["line"], "const"),
        )
        rows.append(
            {
                "id": f"event:go_only:{value}",
                "name": value,
                "upstream_anchor": "(no Python EventType constant)",
                "go_anchor": anchor(GO_EVENT_TYPE, event["line"], "const"),
                "status": "go_only",
                "owner": "eventbus",
                "notes": (
                    f"frontend_handler={'yes' if front_sites else 'no'}; go_emitter={'yes' if emit_sites else 'no'}"
                ),
                "go_const": True,
                "go_emitter": bool(emit_sites),
                "frontend_handler": bool(front_sites),
                "sse_default_feed": value in default_sse_types,
                "emitter_gap_category": gap["category"],
                "emitter_gap_evidence": gap["evidence"],
                "emitter_gap_rationale": gap["rationale"],
                "emitter_gap_product": gap["product_gap"],
                "frontend_gap_category": frontend_gap["category"],
                "frontend_gap_evidence": frontend_gap["evidence"],
                "frontend_gap_rationale": frontend_gap["rationale"],
                "frontend_gap_product": frontend_gap["product_gap"],
            }
        )

    summary = {
        "python": len(py_events),
        "go": len(go_events),
        "ported": sum(1 for row in rows if row["status"] == "ported"),
        "partial": sum(1 for row in rows if row["status"] == "partial"),
        "go_const_only": sum(1 for row in rows if row["status"] == "go_const_only"),
        "missing_go_const": sum(1 for row in rows if row["status"] == "missing"),
        "go_only": len(go_only),
        **emitter_gap_summary(rows),
        **frontend_gap_summary(rows),
    }
    return rows, summary


# ---------------------------------------------------------------------------
# Dimension C: phase-gated behaviours
# ---------------------------------------------------------------------------

PHASE_GATE_CATEGORIES = ("ported", "go_extension", "not_applicable", "product_decision")
# Statuses that mean "detected, but not reviewed". A new Python phase-list name
# produces one of these; generation fails until it gets a reviewed disposition.
PHASE_GATE_UNREVIEWED = ("port_ungated", "builder_only", "prompt_only", "missing")

_GO_PHASE_SURFACE = GO_INTERNAL / "server" / "phase_tool_surface.go"
_GO_QUEEN_LIFECYCLE = GO_INTERNAL / "server" / "queen_lifecycle_tools.go"
_GO_CHAT_TIERS = GO_INTERNAL / "server" / "chat_tool_tiers.go"
_GO_TOOLCATALOG = GO_INTERNAL / "cli" / "toolcatalog" / "surface.go"
_GO_PLAYBOOK = GO_INTERNAL / "colony" / "playbook_tools.go"
_GO_TRACKER = GO_INTERNAL / "tracker" / "tools.go"
_GO_QUEEN_MAIL = GO_INTERNAL / "cli" / "session_tools_queen_mail.go"


def crm_in_this_build() -> bool:
    """Mirror ``framework.config.CRM_IN_THIS_BUILD``.

    Upstream resolves the flag with ``importlib.util.find_spec("framework.crm")``;
    checking for the module path avoids importing the framework package (and its
    runtime dependencies) just to freeze the registry.
    """
    crm = ROOT / "core" / "framework" / "crm"
    return crm.is_dir() or (ROOT / "core" / "framework" / "crm.py").is_file()


# Reviewed disposition of every tool in the two queen phase lists. Go does not
# keep a literal ``_QUEEN_*_TOOLS`` pair; it models the phases as an eager
# surface (the frozen 24-name first request), a colony-bound surface that makes
# every non-MCP def eager, and two explicit gates:
#
#   * ``filterToolsForPhase``      — suggest_colony is independent-only
#   * ``colonyBoundQueenTool`` /   — worker lifecycle names stay out of the
#     ``toolsForTurn``               independent eager surface
#
# Everything else in the deferred layer is loadable in the independent phase by
# design (``docs/tool-flat-surface.md`` §3: the wider Go lazy layer). Those rows
# are registered as ``go_extension`` rather than pretending they have an
# upstream-equivalent phase list. Each entry must resolve its source anchors and
# its proving test; generation fails on an unreviewed phase tool, a stale entry,
# or a broken anchor/test.
PHASE_GATE_DISPOSITIONS: tuple[dict[str, Any], ...] = (
    {
        "tool": "suggest_colony",
        "category": "ported",
        "phases": ["independent"],
        "rationale": (
            "Go carries the independent-only synthetic in filterToolsForPhase: the colony-phase "
            "surface drops it and an independent turn re-adds the builder."
        ),
        "anchors": (
            (_GO_PHASE_SURFACE, "if def.Name == agentloop.SuggestColonyToolName && colonyPhase {", "independent-only gate"),
            (_GO_PHASE_SURFACE, "if !colonyPhase {", "independent re-add"),
        ),
        "tests": ("go:TestToolsForTurnAdvertisesSuggestColonyOnlyInIndependentPhase",),
    },
    {
        "tool": "search_tools",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"search_tools",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "write_skill",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"write_skill",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "task_create",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"task_create",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "task_update",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"task_update",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "task_list",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"task_list",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "task_get",
        "category": "ported",
        "phases": ["colony", "independent"],
        "rationale": "Both phases list it and Go keeps it in the frozen always-on order; the colony-bound surface is eager as well.",
        "anchors": (
            (_GO_TOOLCATALOG, '"task_get",', "always-on order"),
            (_GO_CHAT_TIERS, "if !lazy || bound {", "colony phase eager"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "run_worker",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go keeps it out of the independent eager "
            "surface (toolsForTurn), then the wider lazy layer leaves it loadable through search_tools "
            "and the colony binding makes it eager — a documented Go extension, tested both ways."
        ),
        "anchors": (
            (_GO_PHASE_SURFACE, "if def.Name == colony.RunWorkerToolName || colonyBoundQueenTool(def.Name) {", "colony-bound eager filter"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesRunWorkerWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "get_worker_status",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go keeps the worker-lifecycle def out of the "
            "independent eager surface (colonyBoundQueenTool), while the wider lazy layer leaves it "
            "loadable through search_tools; the colony binding makes it eager."
        ),
        "anchors": (
            (
                _GO_QUEEN_LIFECYCLE,
                "case QueenGetWorkerStatusToolName, QueenInjectMessageToolName, QueenStopWorkerToolName,",
                "colony-bound eager gate",
            ),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "inject_message",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go keeps the worker-lifecycle def out of the "
            "independent eager surface (colonyBoundQueenTool), while the wider lazy layer leaves it "
            "loadable through search_tools; the colony binding makes it eager."
        ),
        "anchors": (
            (
                _GO_QUEEN_LIFECYCLE,
                "case QueenGetWorkerStatusToolName, QueenInjectMessageToolName, QueenStopWorkerToolName,",
                "colony-bound eager gate",
            ),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "stop_worker",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go keeps the worker-lifecycle def out of the "
            "independent eager surface (colonyBoundQueenTool), while the wider lazy layer leaves it "
            "loadable through search_tools; the colony binding makes it eager."
        ),
        "anchors": (
            (
                _GO_QUEEN_LIFECYCLE,
                "case QueenGetWorkerStatusToolName, QueenInjectMessageToolName, QueenStopWorkerToolName,",
                "colony-bound eager gate",
            ),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "run_playbook",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go advertises the colony/playbook names only "
            "on the colony-bound eager surface but keeps them loadable through search_tools (documented "
            "wider lazy layer). The run path still returns the actionable no-colony error."
        ),
        "anchors": (
            (_GO_PLAYBOOK, "Name:        RunPlaybookToolName,", "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestSearchableManifestFilterKeepsDeferredToolsLoadable",
        ),
    },
    {
        "tool": "get_playbook_status",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go advertises the colony/playbook names only "
            "on the colony-bound eager surface but keeps them loadable through search_tools (documented "
            "wider lazy layer)."
        ),
        "anchors": (
            (_GO_PLAYBOOK, "Name: GetPlaybookStatusToolName,", "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "stop_playbook",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go advertises the colony/playbook names only "
            "on the colony-bound eager surface but keeps them loadable through search_tools (documented "
            "wider lazy layer)."
        ),
        "anchors": (
            (_GO_PLAYBOOK, "Name: StopPlaybookToolName,", "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "list_playbook_runs",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go advertises the colony/playbook names only "
            "on the colony-bound eager surface but keeps them loadable through search_tools (documented "
            "wider lazy layer)."
        ),
        "anchors": (
            (_GO_PLAYBOOK, "Name: ListPlaybookRunsToolName,", "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "set_trigger",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go deliberately keeps trigger control visible "
            "without a colony (the tool is a session-scoped scheduler, not a worker action); the eager "
            "surface is still phase-shaped and the colony binding changes nothing for this name."
        ),
        "anchors": (
            (_GO_QUEEN_LIFECYCLE, 'QueenSetTriggerToolName = "set_trigger"', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "remove_trigger",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go deliberately keeps trigger control visible "
            "without a colony (the tool is a session-scoped scheduler, not a worker action); the eager "
            "surface is still phase-shaped and the colony binding changes nothing for this name."
        ),
        "anchors": (
            (_GO_QUEEN_LIFECYCLE, 'QueenRemoveTriggerToolName = "remove_trigger"', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "list_triggers",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase. Go deliberately keeps trigger control visible "
            "without a colony (the tool is a session-scoped scheduler, not a worker action); the eager "
            "surface is still phase-shaped and the colony binding changes nothing for this name."
        ),
        "anchors": (
            (_GO_QUEEN_LIFECYCLE, 'QueenListTriggersToolName = "list_triggers"', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestChatRuntimeHidesColonyLifecycleToolsWithoutColony",
            "go:TestLazyChatFirstRequestAdvertisesPythonEagerOrder",
        ),
    },
    {
        "tool": "tracker_sql",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go's flat directory layer keeps the tracker "
            "tools loadable in any phase (the colony binding does not remove them). Execution still "
            "returns the tracker's no-colony error when no colony is bound."
        ),
        "anchors": (
            (_GO_TRACKER, 'Name:        "tracker_sql",', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestSearchableManifestFilterKeepsDeferredToolsLoadable",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "tracker_register_writable",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go's flat directory layer keeps the tracker "
            "tools loadable in any phase (the colony binding does not remove them). Execution still "
            "returns the tracker's no-colony error when no colony is bound."
        ),
        "anchors": (
            (_GO_TRACKER, 'Name:        "tracker_register_writable",', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestSearchableManifestFilterKeepsDeferredToolsLoadable",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "tracker_upsert",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go's flat directory layer keeps the tracker "
            "tools loadable in any phase (the colony binding does not remove them). Execution still "
            "returns the tracker's no-colony error when no colony is bound."
        ),
        "anchors": (
            (_GO_TRACKER, 'Name:        "tracker_upsert",', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestSearchableManifestFilterKeepsDeferredToolsLoadable",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "tracker_query",
        "category": "go_extension",
        "phases": ["colony"],
        "rationale": (
            "Python omits it from the independent phase; Go's flat directory layer keeps the tracker "
            "tools loadable in any phase (the colony binding does not remove them). Execution still "
            "returns the tracker's no-colony error when no colony is bound."
        ),
        "anchors": (
            (_GO_TRACKER, 'Name:        "tracker_query",', "tool definition"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestSearchableManifestFilterKeepsDeferredToolsLoadable",
            "go:TestChatToolTierColonyBindingRestoresEagerSurface",
        ),
    },
    {
        "tool": "list_queens",
        "category": "go_extension",
        "phases": ["colony", "independent"],
        "rationale": (
            "Both upstream phases list it and Go registers it on the queen's session catalogue only "
            "(never a worker surface). The one presentation difference is the Go lazy first-request "
            "projection: outside the frozen always-on 24 it reaches the model through search_tools "
            "until loaded, then becomes eager like every other loaded lifecycle tool."
        ),
        "anchors": (
            (_GO_QUEEN_MAIL, "enableQueenMail registers list_queens/message_queen on this session's", "session catalogue registration"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestQueenMailToolsAreTheQueensAlone",
            "py:core/framework/server/tests/test_queen_mail.py::test_the_tools_are_the_queens_alone_in_every_phase",
        ),
    },
    {
        "tool": "message_queen",
        "category": "go_extension",
        "phases": ["colony", "independent"],
        "rationale": (
            "Both upstream phases list it and Go registers it on the queen's session catalogue only "
            "(never a worker surface). The one presentation difference is the Go lazy first-request "
            "projection: outside the frozen always-on 24 it reaches the model through search_tools "
            "until loaded, then becomes eager like every other loaded lifecycle tool."
        ),
        "anchors": (
            (_GO_QUEEN_MAIL, "enableQueenMail registers list_queens/message_queen on this session's", "session catalogue registration"),
            (_GO_CHAT_TIERS, "The Go deferred layer is wider on purpose — everything the", "wider lazy layer"),
        ),
        "tests": (
            "go:TestQueenMailToolsAreTheQueensAlone",
            "py:core/framework/server/tests/test_queen_mail.py::test_the_tools_are_the_queens_alone_in_every_phase",
        ),
    },
    {
        "tool": "crm_summary",
        "category": "not_applicable",
        "condition": "CRM_IN_THIS_BUILD",
        "phases": ["colony", "independent"],
        "rationale": (
            "Python appends crm_summary to both phase lists only when framework.crm is importable. "
            "This tree does not ship it, so the append never executes and the reference queen cannot "
            "call the tool; Go has no CRM build either. The disposition goes stale (generation fails) "
            "if core/framework/crm appears."
        ),
        "anchors": (
            (PY_QUEEN_NODES, "if CRM_IN_THIS_BUILD:", "conditional phase append"),
            (
                ROOT / "core" / "framework" / "config.py",
                'CRM_IN_THIS_BUILD: bool = importlib.util.find_spec("framework.crm") is not None',
                "build flag",
            ),
            (ROOT / "go_hive" / "hive_docs" / "11-server-api-frontend.md", "crm_summary", "Go CRM-off build"),
        ),
        "tests": (
            "py:core/tests/test_queen_prompt_crm_gate.py::test_this_build_has_no_crm",
            "py:core/tests/test_queen_prompt_crm_gate.py::test_queen_prompts_skip_the_crm_without_it",
        ),
    },
)

_PHASE_GATE_INDEX: dict[str, dict[str, Any]] | None = None


def _find_go_test(name: str) -> Path:
    needle = f"func {name}("
    for path in iter_files(GO, "*_test.go"):
        if needle in read_text(path):
            return path
    raise SystemExit(f"coverage-registry: phase-gate test {name!r} not found in {rel(GO)}")


def _resolve_phase_gate_test(spec: str) -> str:
    """Resolve ``go:TestName`` or ``py:path::test_name`` to an evidence anchor."""
    if spec.startswith("go:"):
        name = spec[len("go:") :].strip()
        path = _find_go_test(name)
        return anchor(path, find_line(path, f"func {name}("), "test")
    if spec.startswith("py:"):
        rel_path, _, name = spec[len("py:") :].partition("::")
        if not rel_path or not name:
            raise SystemExit(f"coverage-registry: malformed phase-gate test spec {spec!r}")
        path = ROOT / rel_path
        line = find_line(path, f"def {name}(")
        return anchor(path, line, "test")
    raise SystemExit(f"coverage-registry: phase-gate test spec {spec!r} must start with go: or py:")


def _build_phase_gate_index(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for entry in entries:
        tool = entry["tool"]
        if tool in index:
            raise SystemExit(f"coverage-registry: duplicate phase-gate disposition for {tool!r}")
        category = entry["category"]
        if category not in PHASE_GATE_CATEGORIES:
            raise SystemExit(f"coverage-registry: unknown phase-gate category {category!r} for {tool!r}")
        phases = list(entry.get("phases") or [])
        if not phases:
            raise SystemExit(f"coverage-registry: phase-gate disposition for {tool!r} has no phases")
        condition = str(entry.get("condition") or "")
        if condition not in {"", "CRM_IN_THIS_BUILD"}:
            raise SystemExit(f"coverage-registry: unknown phase-gate condition {condition!r} for {tool!r}")
        if category == "not_applicable" and not condition:
            raise SystemExit(f"coverage-registry: not_applicable disposition for {tool!r} needs a condition")
        if condition == "CRM_IN_THIS_BUILD" and crm_in_this_build():
            raise SystemExit(
                "coverage-registry: stale phase-gate disposition for crm_summary: this build ships "
                "core/framework/crm, so its both-phase append is live and needs a Go gate review"
            )
        anchors = [
            anchor(path, find_line(path, needle), label)
            for path, needle, label in entry.get("anchors", ())
        ]
        if not anchors:
            raise SystemExit(f"coverage-registry: phase-gate disposition for {tool!r} has no evidence anchor")
        tests = [_resolve_phase_gate_test(spec) for spec in entry.get("tests", ())]
        if not tests:
            raise SystemExit(f"coverage-registry: phase-gate disposition for {tool!r} has no proving test")
        index[tool] = {
            "category": category,
            "phases": phases,
            "condition": condition,
            "evidence": "; ".join(anchors),
            "tests": "; ".join(tests),
            "rationale": entry["rationale"],
        }
    return index


def phase_gate_disposition_index(
    entries: Iterable[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return tool -> reviewed disposition, resolving anchors and tests."""
    if entries is not None:
        return _build_phase_gate_index(entries)
    global _PHASE_GATE_INDEX
    if _PHASE_GATE_INDEX is None:
        _PHASE_GATE_INDEX = _build_phase_gate_index(PHASE_GATE_DISPOSITIONS)
    return _PHASE_GATE_INDEX


def phase_gate_gate(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Rows that still need a closed disposition; an unregistered tool fails CI."""
    return [
        row["id"]
        for row in rows
        if row.get("status") in PHASE_GATE_UNREVIEWED or row.get("status") == "product_decision"
    ]


def parse_phase_tool_lists() -> tuple[dict[str, list[int]], list[tuple[str, int]]]:
    """Return name -> [line numbers], plus conditional appends as (phase, line)."""
    lines = count_lines(read_text(PY_QUEEN_NODES))
    names: dict[str, list[int]] = OrderedDict()
    current_phase: str | None = None
    for index, line in enumerate(lines):
        if line.startswith("_QUEEN_INDEPENDENT_TOOLS"):
            current_phase = "independent"
            continue
        if line.startswith("_QUEEN_COLONY_TOOLS"):
            current_phase = "colony"
            continue
        if current_phase and line.startswith("]"):
            current_phase = None
            continue
        if current_phase:
            match = re.match(r'\s*"([a-z0-9_]+)"\s*,', line)
            if match:
                names.setdefault(match.group(1), []).append(index + 1)

    appends: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = re.search(r'_QUEEN_(INDEPENDENT|COLONY)_TOOLS\.append\("([^"]+)"\)', line)
        if match:
            phase = "independent" if match.group(1) == "INDEPENDENT" else "colony"
            names.setdefault(match.group(2), []).append(index + 1)
            appends.append((phase, index + 1))
    return names, appends


def build_phase_rows(
    phase_names: dict[str, list[int]],
    go_files: list[Path],
    constants: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    text_lines = count_lines(read_text(PY_QUEEN_NODES))
    dispositions = phase_gate_disposition_index()
    stale = sorted(set(dispositions) - set(phase_names))
    if stale:
        raise SystemExit(
            "coverage-registry: phase-gate disposition(s) with no matching Python phase tool: "
            + ", ".join(stale)
        )
    for name, line_numbers in sorted(phase_names.items()):
        # Phase membership is decided by the list section each hit falls in.
        phases: list[str] = []
        conditional = False
        for line_no in line_numbers:
            # Find the nearest preceding list declaration.
            preceding = text_lines[: line_no - 1]
            last_independent = max(
                (i for i, value in enumerate(preceding) if value.startswith("_QUEEN_INDEPENDENT_TOOLS")),
                default=-1,
            )
            last_colony = max(
                (i for i, value in enumerate(preceding) if value.startswith("_QUEEN_COLONY_TOOLS")),
                default=-1,
            )
            # Conditional appends are outside either block; they belong to both.
            if ".append(" in text_lines[line_no - 1]:
                conditional = True
                phases.extend(["independent", "colony"])
                continue
            if last_independent > last_colony:
                phases.append("independent")
            elif last_colony > last_independent:
                phases.append("colony")
            else:
                phases.extend(["independent", "colony"])
        phases = sorted(set(phases))

        disposition = dispositions.get(name)
        if disposition is None:
            raise SystemExit(
                f"coverage-registry: phase tool {name!r} has no reviewed disposition; add one to "
                "PHASE_GATE_DISPOSITIONS (ported / go_extension / not_applicable) with source "
                "anchors and a resolving test"
            )
        if sorted(disposition["phases"]) != phases:
            raise SystemExit(
                f"coverage-registry: phase-gate disposition for {name!r} says phases "
                f"{disposition['phases']}, but the Python lists say {phases}"
            )
        if disposition["condition"] == "CRM_IN_THIS_BUILD" and not conditional:
            raise SystemExit(
                f"coverage-registry: phase-gate disposition for {name!r} conditions on "
                "CRM_IN_THIS_BUILD, but the Python phase lists append it unconditionally"
            )

        evidence = scan_go_name(name, go_files, constants)
        priority = {"dispatch": 0, "tool_def": 1, "builder": 2, "registration": 3, "prompt": 4}
        ordered = sorted(
            evidence,
            key=lambda item: (priority.get(item["kind"], 9), item["path"], item["line"]),
        )
        tool_anchor = "; ".join(anchor(ROOT / item["path"], item["line"], item["kind"]) for item in ordered[:4])
        notes = f"Python phases: {', '.join(phases) or 'conditional'}; {disposition['rationale']}"
        rows.append(
            {
                "id": f"phase_tool:{name}",
                "name": name,
                "phases": phases,
                "upstream_anchor": "; ".join(anchor(PY_QUEEN_NODES, line, "phase list") for line in line_numbers),
                "go_anchor": disposition["evidence"],
                "tool_anchor": tool_anchor,
                "status": disposition["category"],
                "disposition": disposition["category"],
                "condition": disposition["condition"],
                "tests": disposition["tests"],
                "owner": "queen",
                "notes": notes,
            }
        )

    # Pivot fields.
    pivot_rows: list[dict[str, Any]] = []
    py_pivot = find_line(PY_QUEEN_NODES, "the field is `new_session` in DM, `new_colony`")
    new_session_line = find_line(PY_QUEEN_ORCH, 'field_name="new_session"')
    new_colony_line = find_line(PY_QUEEN_ORCH, 'field_name="new_colony"')
    prod_new_session = find_line_optional(
        GO_INTERNAL / "cli" / "session_tools_task_pivot.go", 'FieldName:          "new_session"'
    )
    prod_new_colony = find_line_optional(GO_INTERNAL / "cli" / "session_tools_task_pivot.go", "tasks.NewColonyPivotField")
    test_new_colony = find_line_optional(GO_INTERNAL / "tasks" / "tools_test.go", 'FieldName:        "new_colony"')

    pivot_rows.append(
        {
            "id": "phase_pivot:new_session",
            "name": "new_session",
            "phases": ["independent"],
            "upstream_anchor": (
                f"{anchor(PY_QUEEN_NODES, py_pivot, 'prompt')}; "
                f"{anchor(PY_QUEEN_ORCH, new_session_line, 'PivotHandler')}"
            ),
            "go_anchor": (
                anchor(GO_INTERNAL / "cli" / "session_tools_task_pivot.go", prod_new_session, "PivotHandler")
                if prod_new_session
                else ""
            ),
            "status": "ported" if prod_new_session else "missing",
            "owner": "tasks",
            "notes": "DM pivot wired in the CLI session catalogue",
        }
    )
    pivot_rows.append(
        {
            "id": "phase_pivot:new_colony",
            "name": "new_colony",
            "phases": ["colony"],
            "upstream_anchor": (
                f"{anchor(PY_QUEEN_NODES, py_pivot, 'prompt')}; "
                f"{anchor(PY_QUEEN_ORCH, new_colony_line, 'PivotHandler')}"
            ),
            "go_anchor": (
                anchor(GO_INTERNAL / "cli" / "session_tools_task_pivot.go", prod_new_colony, "PivotHandler")
                if prod_new_colony
                else (anchor(GO_INTERNAL / "tasks" / "tools_test.go", test_new_colony, "test only") if test_new_colony else "")
            ),
            "status": "ported" if prod_new_colony else "missing",
            "owner": "tasks",
            "notes": (
                "Colony-phase pivot wired in the CLI session catalogue (tasks.NewColonyPivotField); "
                "the lean-handoff accept landed in colony_pivot_lean.go "
                "(gap:colony_pivot_lean_handoff is fixed)"
            ),
        }
    )

    # Phase prompt entry points.
    prompt_rows: list[dict[str, Any]] = []
    for phase, py_needle, go_needle, go_path in (
        ("independent", '_queen_role_independent = """', "func IndependentPhasePrompt()", GO_QUEEN_STATIC),
        ("colony", '_queen_role_colony = """', "func ColonyPhasePrompt()", GO_QUEEN_STATIC),
    ):
        py_line = find_line(PY_QUEEN_NODES, py_needle)
        go_line = find_line(go_path, go_needle)
        prompt_rows.append(
            {
                "id": f"phase_prompt:{phase}",
                "name": phase,
                "phases": [phase],
                "upstream_anchor": anchor(PY_QUEEN_NODES, py_line, "role prompt"),
                "go_anchor": anchor(go_path, go_line, "PhasePrompt"),
                "status": "ported",
                "owner": "queen",
                "notes": "Go PhasePrompt entry point exists; prompt text parity is covered by golden tests",
            }
        )

    summary = {
        "phase_tools": len(rows),
        "ported": sum(1 for row in rows if row["status"] == "ported"),
        "go_extension": sum(1 for row in rows if row["status"] == "go_extension"),
        "not_applicable": sum(1 for row in rows if row["status"] == "not_applicable"),
        "product_decision": sum(1 for row in rows if row["status"] == "product_decision"),
        "unregistered": sum(1 for row in rows if row["status"] in PHASE_GATE_UNREVIEWED),
        "port_ungated": sum(1 for row in rows if row["status"] == "port_ungated"),
        "builder_only": sum(1 for row in rows if row["status"] == "builder_only"),
        "prompt_only": sum(1 for row in rows if row["status"] == "prompt_only"),
        "missing": sum(1 for row in rows if row["status"] == "missing"),
        "pivot_ported": sum(1 for row in pivot_rows if row["status"] == "ported"),
        "pivot_missing": sum(1 for row in pivot_rows if row["status"] == "missing"),
        "explicit_phase_lists_in_go": False,
        "gate_model": "eager-tier+colony-binding",
    }
    return rows, pivot_rows + prompt_rows, summary


# ---------------------------------------------------------------------------
# Dimension D: test mapping (counts only)
# ---------------------------------------------------------------------------


TEST_DIR_MAP: dict[str, list[str]] = {
    "core/tests": ["internal"],
    "core/tests/e2e": ["e2e"],
    "core/tests/live": ["e2e"],
    "core/framework/agent_loop/tests": ["internal/agentloop"],
    "core/framework/server/tests": ["internal/server"],
    "core/framework/tasks/tests": ["internal/tasks"],
    "core/framework/agents/queen/tests": ["internal/queen"],
    "core/framework/credentials/tests": ["internal/credentials"],
    "core/framework/credentials/aden/tests": ["internal/credentials"],
    "core/framework/global_db/tests": ["internal/globaldb"],
    "core/framework/runtime/tests": ["internal/runtimehealth"],
    "core/framework/testing": [],
    "tools/tests": ["internal/tools"],
    "tools/tests/credentials": ["internal/credentials"],
    "tools/tests/integrations": ["internal/tools/integrations"],
    "tools/tests/tools": ["internal/tools"],
}


def normalize_parity_ref(raw: str) -> str:
    raw = raw.strip().rstrip(".,;)")
    if raw.startswith("core/"):
        return raw
    if raw.startswith(("tests/", "framework/")):
        return "core/" + raw
    if raw.startswith("agents/"):
        return "core/framework/" + raw
    if raw.startswith("tools/"):
        return raw
    return raw


def module_prefix(directory_rel: str) -> str:
    """Module a test directory covers.

    ``core/framework/agent_loop/tests`` covers ``core/framework/agent_loop/``;
    a bare top-level suite such as ``core/tests`` stays as-is.  This lets a
    ``// Parity: framework/agent_loop/agent_loop.py`` ref count toward the
    agent_loop test row instead of requiring a ref to the test file itself.
    """
    parts = directory_rel.split("/")
    if parts[-1] == "tests" and len(parts) >= 3:
        return "/".join(parts[:-1]) + "/"
    return directory_rel + "/"


def count_python_tests(path: Path) -> int:
    return len(re.findall(r"^\s*(?:async\s+)?def test_", read_text(path), re.M))


def count_go_tests(package_rel: str) -> tuple[int, str]:
    base = GO / package_rel
    if not base.exists():
        return 0, ""
    if package_rel in {"internal", "e2e"}:
        files = list(iter_files(base, "*_test.go"))
    else:
        files = sorted(
            path
            for path in base.glob("*_test.go")
            if path.is_file() and not any(part in EXCLUDED_DIR_PARTS for part in path.parts)
        )
    total = sum(len(re.findall(r"^func Test", read_text(path), re.M)) for path in files)
    first = rel(files[0]) if files else ""
    return total, first


def build_test_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    directories: dict[Path, int] = OrderedDict()
    for base in (ROOT / "core", ROOT / "tools"):
        for path in iter_files(base, "test_*.py"):
            directories.setdefault(path.parent, 0)
            directories[path.parent] += count_python_tests(path)

    parity_refs: dict[str, list[tuple[str, int]]] = defaultdict(list)
    prefixes = {module_prefix(rel(directory)): directory for directory in directories}
    for path in iter_files(GO, "*.go"):
        for number, line in enumerate(lines_for(path), start=1):
            if "// Parity:" not in line:
                continue
            tail = line.split("// Parity:", 1)[1]
            for match in re.finditer(
                r"(?:(?:core/)?(?:framework|tests|tools|agents)/[A-Za-z0-9_./-]+\.py)",
                tail,
            ):
                normalized = normalize_parity_ref(match.group(0))
                for prefix in prefixes:
                    if normalized.startswith(prefix):
                        parity_refs[prefix].append((rel(path), number))

    rows: list[dict[str, Any]] = []
    for directory, python_tests in sorted(directories.items(), key=lambda item: rel(item[0])):
        if python_tests == 0:
            # test_case.py / test_storage.py in core/framework/testing are the
            # test harness itself, not test cases.
            continue
        directory_rel = rel(directory)
        packages = TEST_DIR_MAP.get(directory_rel)
        if packages is None:
            # Heuristic fallback for a new upstream test directory.
            if directory_rel.startswith("core/framework/"):
                guessed = directory_rel.split("/")[2].replace("_", "")
                packages = [f"internal/{guessed}"]
            elif directory_rel.startswith("tools/"):
                packages = ["internal/tools"]
            else:
                packages = []

        go_tests = 0
        go_anchor = ""
        for package in packages:
            count, first = count_go_tests(package)
            go_tests += count
            if first and not go_anchor:
                go_anchor = f"{rel(GO / package)}/ (first: {first})"
        refs = parity_refs.get(module_prefix(directory_rel), [])
        ref_count = len(refs)

        if ref_count > 0:
            status = "mapped"
        elif go_tests > 0:
            status = "go_tests_no_parity_ref"
        else:
            status = "missing"

        notes = []
        if "+" in directory_rel:
            notes.append("unexpected '+' in path")
        if len(packages) > 1:
            notes.append("multi-package mapping")
        if directory_rel == "core/tests":
            notes.append("cross-cutting aggregate; overlaps package rows")
        if not packages:
            notes.append("no Go package mapped (Python-side test harness)")
        if ref_count == 0 and go_tests > 0:
            notes.append("Go tests exist but none cite this Python directory")

        rows.append(
            {
                "id": f"tests:{directory_rel}",
                "path": directory_rel,
                "upstream_anchor": f"{directory_rel}/ ({python_tests} def test_)",
                "go_anchor": go_anchor,
                "status": status,
                "owner": "qa",
                "notes": "; ".join(notes),
                "python_tests": python_tests,
                "go_tests": go_tests,
                "parity_refs": ref_count,
                "go_packages": packages,
            }
        )

    all_go_tests = sum(len(re.findall(r"^func Test", read_text(path), re.M)) for path in iter_files(GO, "*_test.go"))
    all_parity_refs = sum(1 for path in iter_files(GO, "*.go") for line in lines_for(path) if "// Parity:" in line)
    summary = {
        "python_tests": sum(row["python_tests"] for row in rows),
        "directories": len(rows),
        "go_tests": all_go_tests,
        "parity_refs": all_parity_refs,
        "mapped": sum(1 for row in rows if row["status"] == "mapped"),
        "go_tests_no_parity_ref": sum(1 for row in rows if row["status"] == "go_tests_no_parity_ref"),
        "missing": sum(1 for row in rows if row["status"] == "missing"),
    }
    return rows, summary


# ---------------------------------------------------------------------------
# Known gaps (human-reviewed, status is manual)
# ---------------------------------------------------------------------------


def build_known_gaps() -> list[dict[str, Any]]:
    def optional(path: Path, needle: str) -> str:
        line = find_line_optional(path, needle)
        return anchor(path, line) if line else rel(path)

    return [
        {
            "id": "gap:suggest_colony_dispatch",
            "title": "suggest_colony has no Go dispatch/intercept",
            "upstream_anchor": optional(PY_AGENT_LOOP, 'tc.tool_name == "suggest_colony"'),
            "go_anchor": optional(GO_SYNTHETIC, '"suggest_colony": BuildSuggestColonyTool'),
            "status": "fixed",
            "owner": "agentloop",
            "lane": "colony-suggestion-dispatch",
            "commit": "f23550cb (merge 72e7ce0c)",
            "tests": "internal/agentloop/colony_dispatch_test.go; internal/server/chat_colony_dispatch_test.go",
            "notes": (
                "Dispatch intercept, park reason, event payload and phase tool surface landed. "
                "The DM accept path still does not compact the source into a colony queen seed "
                "(separate open gap)."
            ),
        },
        {
            "id": "gap:task_create_new_colony_pivot",
            "title": "task_create(new_colony=true) pivot has no production Go handler",
            "upstream_anchor": optional(PY_QUEEN_ORCH, 'field_name="new_colony"'),
            "go_anchor": optional(
                GO_INTERNAL / "cli" / "session_tools_task_pivot.go", 'FieldName:          "new_session"'
            ),
            "status": "fixed",
            "owner": "tasks",
            "lane": "colony-suggestion-dispatch",
            "commit": "f23550cb (merge 72e7ce0c)",
            "tests": "internal/cli/colony_pivot_accept_test.go; internal/agentloop/colony_dispatch_test.go",
            "notes": (
                "The colony phase now exposes new_colony and the agentloop intercept/pending-pivot/"
                "event path landed. The lean-handoff accept endpoint landed in colony_pivot_lean.go "
                "(gap:colony_pivot_lean_handoff is fixed)."
            ),
        },
        {
            "id": "gap:colony_pivot_lean_handoff",
            "title": "colony pivot accept (lean-handoff sibling colony) implemented",
            "upstream_anchor": optional(ROOT / "core" / "framework" / "server" / "routes_sessions.py", "def _create_sibling_colony_from_colony"),
            "go_anchor": optional(GO_INTERNAL / "cli" / "colonyfork" / "pivot_lean.go", "func (l *colonyLifecycle) createSiblingColonyFromColony"),
            "status": "fixed",
            "owner": "server",
            "lane": "",
            "commit": "96e64c62",
            "tests": "internal/cli/colony_pivot_accept_test.go::TestCreateColonyFromSourceSpawnsLeanHandoffSibling",
            "notes": (
                "Accepting a colony-phase pivot creates a sibling colony from goal/handoff/tasks: "
                "fresh queen session seeded with the handoff brief only, plan seeded before the "
                "session opens, no transcript copy, no compaction, source colony stays live and "
                "unlocked. The HTTP test asserts 201, handoff-only transcript, seeded plan, "
                "COLONY_CREATED skipped/colony and pivot cleared."
            ),
        },
        {
            "id": "gap:dm_fork_seed_compaction",
            "title": "DM fork into a colony copies and compacts the source session",
            "upstream_anchor": optional(ROOT / "core" / "framework" / "server" / "routes_execution.py", "compaction_status.mark_in_progress"),
            "go_anchor": optional(GO_INTERNAL / "cli" / "colonyfork" / "fork_seed.go", "func prepareColonyForkSeed"),
            "status": "fixed",
            "owner": "server",
            "lane": "",
            "commit": "2f73bbfd",
            "tests": "internal/cli/colony_fork_seed_test.go::TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta; internal/cli/colony_fork_seed_test.go::TestCreateColonyFromSourceAwaitsCompactionBeforeInitialPrompt",
            "notes": (
                "The DM fork copytree-merges the queen session into a fresh colony session dir, "
                "rewrites meta.json, schedules a bounded background compaction into the colony's "
                "seed conversation and awaits the marker before opening the session; every stage "
                "is fail-soft to the raw copied transcript. Memories are not copied on either "
                "side (queen-scope memories stay shared)."
            ),
        },
        {
            "id": "gap:dm_fork_worker_surface",
            "title": "DM fork worker.json inherits the live queen surface",
            "upstream_anchor": optional(ROOT / "core" / "framework" / "agents" / "queen" / "worker_definition.py", "def build_meta"),
            "go_anchor": optional(GO_INTERNAL / "cli" / "colonyfork" / "worker_definition.go", "func writeColonyFromSession"),
            "status": "fixed",
            "owner": "server",
            "lane": "",
            "commit": "de827224",
            "tests": (
                "internal/cli/colony_fork_worker_surface_test.go::TestCreateColonyFromSourceDMForkWritesLiveQueenSurface; "
                "internal/cli/colony_fork_worker_surface_test.go::TestCreateColonyFromSourceDMFWritesForkMetadata; "
                "internal/cli/colony_fork_worker_surface_test.go::TestCreateColonyFromSourceDMFPersistsSourceProvenance; "
                "internal/cli/colony_fork_worker_surface_test.go::TestCreateColonyFromSourceDMForkRequiresLiveQueen; "
                "internal/cli/colony_fork_seed_test.go::TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta; "
                "internal/cli/colony_fork_seed_test.go::TestCreateColonyFromSourceAwaitsCompactionBeforeInitialPrompt"
            ),
            "notes": (
                "fork_session_into_colony now refuses a source without a queen executor or registered "
                "queen node with a 503 before the colony directory is created. writeColonyFromSession "
                "snapshots the live queen surface into worker.json: tool snapshot, rendered skills "
                "catalog filtered for her phase, protocols prompt, allowlisted skill dirs, loop config, "
                "queen phase/id, tracker binding in input_data, and the handoff goal. The fork also "
                "persists source provenance (agent_path/agent_name, spawn lock, colony binding on the "
                "source record) and metadata.json source_session_id/worker spawned_at."
            ),
        },
        {
            "id": "gap:worker_skills_scope",
            "title": "colony worker skill catalog missed framework/user scopes",
            "upstream_anchor": optional(ROOT / "core" / "framework" / "skills" / "manager.py", "_apply_overrides"),
            "go_anchor": optional(
                GO_INTERNAL / "colony" / "skills_surface.go", "func (r *ColonyRuntime) workerSkillSurface"
            ),
            "status": "fixed",
            "owner": "skills",
            "lane": "skills-worker-scope",
            "commit": "f18d9e23 (merge 22170ab2)",
            "tests": "TestWorkerCatalogCoversFrameworkUserAndColonyVisibility",
            "notes": (
                "Worker surface now discovers framework/preset/user plus queen and colony "
                "scopes, with colony overriding same-name lower scopes."
            ),
        },
        {
            "id": "gap:queen_preset_defaults",
            "title": "queen profile default_preset_skills not wired into worker catalog",
            "upstream_anchor": optional(
                ROOT / "core" / "framework" / "agents" / "queen" / "queen_profiles.py",
                "def default_skills_for",
            ),
            "go_anchor": optional(GO_INTERNAL / "queen" / "profiles.go", "func PresetSkillsFromProfile"),
            "status": "fixed",
            "owner": "skills",
            "lane": "skills-worker-scope",
            "commit": "f18d9e23 (merge 22170ab2)",
            "tests": (
                "TestWorkerCatalogAppliesQueenProfileDefaultPresetSkills; TestPresetSkillsFromProfileReadsCustomList"
            ),
            "notes": "Role-default preset skills are applied when building the worker catalog.",
        },
        {
            "id": "gap:compaction_long_reflection",
            "title": "compaction did not publish context_compacted / run long reflection",
            "upstream_anchor": optional(
                ROOT / "core" / "framework" / "agents" / "queen" / "reflection_agent.py",
                "event_types=[EventType.CONTEXT_COMPACTED]",
            ),
            "go_anchor": optional(
                GO_INTERNAL / "server" / "chat_context_compacted.go",
                "func (r *ChatRuntime) wireContextCompactedReflection",
            ),
            "status": "fixed",
            "owner": "memory",
            "lane": "memory-compaction-reflect",
            "commit": "61acecb9 (merge 76c0835b)",
            "tests": (
                "TestContextCompactedTriggersLongReflectionOnce; "
                "TestCompactionPublishesContextCompactedOnce; "
                "TestBuildContextCompactedFieldsMatchUpstream"
            ),
            "notes": (
                "The loop now computes the upstream payload and the session bus subscription "
                "runs one long reflection; proactive microcompaction emits nothing."
            ),
        },
        {
            "id": "gap:credentials_aden_client",
            "title": "Aden credential HTTP client is ported",
            "upstream_anchor": optional(ROOT / "core" / "framework" / "credentials" / "aden" / "client.py", "class AdenCredentialClient"),
            "go_anchor": optional(GO_INTERNAL / "credentials" / "aden_client.go", "func NewAdenCredentialClient"),
            "status": "fixed",
            "owner": "credentials",
            "lane": "",
            "commit": "4f054249 (merge af771897)",
            "tests": (
                "internal/credentials/aden_client_test.go::TestAdenListIntegrations; "
                "internal/credentials/aden_client_test.go::TestAdenGetCredential; "
                "internal/credentials/aden_client_test.go::TestAdenRequestRefresh; "
                "internal/credentials/aden_client_test.go::TestAdenValidateToken; "
                "internal/credentials/aden_client_test.go::TestAdenHealthCheck; "
                "internal/credentials/aden_client_test.go::TestAdenAuthenticationError; "
                "internal/credentials/aden_client_test.go::TestAdenRateLimitError; "
                "internal/credentials/aden_client_test.go::TestAdenRefreshError; "
                "internal/credentials/aden_client_test.go::TestAdenRetriesOnConnectionFailure"
            ),
            "notes": (
                "AdenCredentialClient ports the Aden platform endpoints over Bearer auth: list "
                "integrations, get credential (auto-refresh), request refresh and validate token, "
                "plus health/close. It keeps upstream's config/env resolution, retry/backoff on "
                "connection and 5xx failures, and typed auth/not-found/refresh/rate-limit errors. "
                "Production call sites are unchanged: agent_validation.go still records the Aden "
                "token pre-sync as a no-op, so this gap covers the client port only."
            ),
        },
        {
            "id": "gap:memory_cloud_sync_schedule_push",
            "title": "memory cloud-sync schedule_push is a no-op in the reference baseline",
            "upstream_anchor": optional(
                ROOT / "core" / "framework" / "server" / "routes_memories.py",
                'schedule_push("memory", rel)',
            ),
            "go_anchor": optional(GO_INTERNAL / "server" / "routes_memories_extra.go", "type MemoryRouteDeps struct"),
            "status": "fixed",
            "owner": "memory",
            "lane": "",
            "commit": "",
            "tests": "",
            "notes": (
                "Reference baseline 6703b434 contains only core/framework/cloud_sync_hooks.py: "
                "core/framework/cloud_sync.py is absent (git cat-file -e exits 128) and no reachable "
                "commit ever added it. schedule_push imports framework.cloud_sync inside its try block, "
                "so the missing module raises ModuleNotFoundError and is swallowed by `except Exception`, "
                "returning before _safe_push is ever scheduled. The hook is therefore an observable no-op "
                "in the frozen baseline, and Go's nil MemoryRouteDeps.SchedulePush in internal/server/app.go "
                "is behaviorally equivalent. No cloud-sync scheduler/uploader was implemented; the hook "
                "could only do work if a deployed Python package supplied framework.cloud_sync outside "
                "this repo."
            ),
        },
        {
            "id": "gap:env_ledger_anchor",
            "title": "HIVE_COMPACTION_DEBUG ledger anchor went stale after loop split",
            "upstream_anchor": optional(
                ROOT / "core" / "framework" / "agent_loop" / "internals" / "compaction.py",
                'os.environ.get("HIVE_COMPACTION_DEBUG")',
            ),
            "go_anchor": optional(
                ROOT / "go_hive" / "contracts" / "config-support-ledger.json",
                '"HIVE_COMPACTION_DEBUG"',
            ),
            "status": "fixed",
            "owner": "governance",
            "lane": "wave83-fix",
            "commit": "abd646b7 (merge bb1bf6b1)",
            "tests": "TestCompactionDebugLogRunsOnTheLiveCompactionPath",
            "notes": (
                "The hand-maintained config-support-ledger anchor now points at "
                "writeCompactionReport(agentCtx, ratioBefore, ratioAfter, preInventory)."
            ),
        },
    ]


# ---------------------------------------------------------------------------
# Registry assembly
# ---------------------------------------------------------------------------


def generate() -> dict[str, Any]:
    go_tool_files = [path for path in iter_files(GO_INTERNAL, "*.go") if not path.name.endswith("_test.go")]
    go_constants = parse_go_tool_constants(go_tool_files)

    synthetic_py = parse_python_synthetic_tools()
    synthetic_rows = build_synthetic_rows(synthetic_py, go_tool_files, go_constants)

    py_events = parse_python_events()
    go_events, _ = parse_go_events()
    emitter_index, usage_index = build_event_emitter_index(
        [path for path in iter_files(GO, "*.go") if not path.name.endswith("_test.go")]
    )
    frontend_index = build_frontend_event_index(
        {item["value"] for item in py_events} | {item["value"] for item in go_events}
    )
    default_sse_types = parse_go_default_sse_types()
    event_rows, event_summary = build_event_rows(
        py_events, go_events, emitter_index, usage_index, frontend_index, default_sse_types
    )
    classification_errors = validate_event_gap_classifications(
        event_gap_classification_index(), event_rows
    )
    classification_errors += validate_frontend_gap_classifications(
        frontend_gap_classification_index(), event_rows, default_sse_types
    )
    if classification_errors:
        raise SystemExit(
            "coverage-registry: invalid event classification:\n  - "
            + "\n  - ".join(classification_errors)
        )

    phase_names, _ = parse_phase_tool_lists()
    phase_rows, phase_extra_rows, phase_summary = build_phase_rows(phase_names, go_tool_files, go_constants)
    blocked = phase_gate_gate(phase_rows)
    if blocked:
        raise SystemExit(
            "coverage-registry: phase tool(s) without a closed disposition (add one to "
            "PHASE_GATE_DISPOSITIONS): " + ", ".join(blocked)
        )

    test_rows, test_summary = build_test_rows()
    gaps = build_known_gaps()

    synthetic_summary = {
        "total": len(synthetic_rows),
        "dispatch_port": sum(1 for row in synthetic_rows if row["status"] == "dispatch_port"),
        "builder_only": sum(1 for row in synthetic_rows if row["status"] == "builder_only"),
        "missing": sum(1 for row in synthetic_rows if row["status"] == "missing"),
    }

    all_rows = synthetic_rows + event_rows + phase_rows + phase_extra_rows + test_rows
    gap_summary = {
        "total": len(gaps),
        "fixed": sum(1 for gap in gaps if gap["status"] == "fixed"),
        "in_fix": sum(1 for gap in gaps if gap["status"] == "in_fix"),
        "open": sum(1 for gap in gaps if gap["status"] == "open"),
    }

    test_manifest = sorted(rel(path) for path in iter_files(ROOT / "core", "test_*.py")) + sorted(
        rel(path) for path in iter_files(ROOT / "tools", "test_*.py")
    )
    test_manifest += sorted(rel(path) for path in iter_files(GO, "*_test.go"))

    return {
        "schema_version": GENERATOR_VERSION,
        "metadata": {
            "generator": "scripts/gen_coverage_registry.py",
            "upstream": ["core/", "tools/"],
            "go_root": rel(GO),
            "frontend_root": rel(FRONTEND_SRC),
            "event_gap_categories": list(EVENT_GAP_CATEGORIES),
            "manifests": {
                "synthetic": sha256_manifest([PY_SYNTHETIC, PY_AGENT_LOOP, GO_SYNTHETIC]),
                "events": sha256_manifest([PY_EVENT_BUS, GO_EVENT_TYPE]),
                "phase": sha256_manifest([PY_QUEEN_NODES, PY_QUEEN_ORCH, GO_QUEEN_PROMPT, GO_QUEEN_STATIC]),
                "tests": sha256_manifest([ROOT / path for path in test_manifest]),
            },
            "note": "No wall-clock timestamp is emitted; reruns are byte-identical for identical inputs.",
        },
        "summary": {
            "synthetic_dispatch": synthetic_summary,
            "events": event_summary,
            "phase_gates": phase_summary,
            "test_mapping": test_summary,
            "known_gaps": gap_summary,
            "rows_total": len(all_rows),
        },
        "synthetic_dispatch": synthetic_rows,
        "events": event_rows,
        "phase_gates": phase_rows + phase_extra_rows,
        "test_mapping": test_rows,
        "known_gaps": gaps,
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_markdown(data: dict[str, Any]) -> str:
    summary = data["summary"]
    out: list[str] = []
    out.append("# Upstream → Go behaviour coverage registry")
    out.append("")
    out.append(
        "Generated by `scripts/gen_coverage_registry.py`. Do not edit by hand; "
        "regenerate and commit both this file and `go_hive/docs/coverage-registry.json`."
    )
    out.append("")
    out.append("## Summary")
    out.append("")
    syn = summary["synthetic_dispatch"]
    out.append(
        f"- Synthetic/tool dispatch: **{syn['total']}** rows — "
        f"{syn['dispatch_port']} dispatch_port, {syn['builder_only']} builder_only, "
        f"{syn['missing']} missing."
    )
    ev = summary["events"]
    category_counts = ", ".join(
        f"{category} {ev['emitter_gap_categories'].get(category, 0)}"
        for category in EVENT_GAP_CATEGORIES
    )
    out.append(
        f"- Events: **{ev['python']}** Python / **{ev['go']}** Go — "
        f"{ev['ported']} ported, {ev['partial']} partial, {ev['go_const_only']} const_only, "
        f"{ev['missing_go_const']} missing Go const, {ev['go_only']} Go-only; "
        f"no Go bus emitter detected on {ev['emitter_missing']} ({category_counts}); "
        f"**{ev['emitter_missing_product']} product emitter gap(s)**, "
        f"{ev['emitter_missing_classified']} classified non-gap(s); "
        f"frontend handler missing on {ev['frontend_missing']} "
        f"(**{ev['frontend_missing_product']} product frontend gap(s)**, "
        f"{ev['frontend_missing_classified']} classified non-gap(s))."
    )
    ph = summary["phase_gates"]
    out.append(
        f"- Phase gates: **{ph['phase_tools']}** phase tools — "
        f"{ph['ported']} ported, {ph['go_extension']} go_extension, "
        f"{ph['not_applicable']} not_applicable, {ph['product_decision']} product_decision, "
        f"{ph['unregistered']} unregistered ({ph['port_ungated']} port_ungated / "
        f"{ph['missing']} missing); pivot rows {ph['pivot_ported']} ported / "
        f"{ph['pivot_missing']} missing. Go has no literal `_QUEEN_*_TOOLS` pair; every "
        "phase tool carries a reviewed disposition (`ported` / `go_extension` / "
        "`not_applicable`) with source anchors and a resolving test, and generation "
        "fails when a new Python phase-list tool has none."
    )
    tm = summary["test_mapping"]
    out.append(
        f"- Tests: **{tm['python_tests']}** Python `def test_` in {tm['directories']} dirs "
        f"vs **{tm['go_tests']}** Go `func Test`; {tm['mapped']} dirs mapped, "
        f"{tm['go_tests_no_parity_ref']} with Go tests but no `// Parity:` ref, "
        f"{tm['missing']} missing."
    )
    kg = summary["known_gaps"]
    out.append(f"- Known gaps: **{kg['total']}** — {kg['fixed']} fixed, {kg['in_fix']} in_fix, {kg['open']} open.")
    out.append("")

    def table(title: str, headers: list[str], rows: list[list[str]]) -> None:
        out.append(f"## {title}")
        out.append("")
        out.append("| " + " | ".join(headers) + " |")
        out.append("|" + "|".join("---" for _ in headers) + "|")
        for row in rows:
            out.append("| " + " | ".join(md_cell(cell) for cell in row) + " |")
        out.append("")

    table(
        "Synthetic / tool dispatch",
        ["ID", "Upstream anchor", "Go anchor", "Status", "Owner", "Notes"],
        [
            [
                row["id"],
                row["upstream_anchor"],
                row["go_anchor"] or "—",
                row["status"],
                row["owner"],
                row["notes"],
            ]
            for row in data["synthetic_dispatch"]
        ],
    )

    table(
        "Events (Python ↔ Go ↔ frontend)",
        [
            "ID",
            "Upstream anchor",
            "Go anchor",
            "Status",
            "Const",
            "Emitter",
            "Frontend",
            "SSE default",
            "Emitter gap",
        ],
        [
            [
                row["id"],
                row["upstream_anchor"],
                row["go_anchor"] or "—",
                row["status"],
                "yes" if row["go_const"] else "no",
                "yes" if row["go_emitter"] else "no",
                "yes" if row["frontend_handler"] else "no",
                "yes" if row["sse_default_feed"] else "no",
                row["emitter_gap_category"] or "—",
            ]
            for row in data["events"]
        ],
    )

    gap_rows = [
        [
            row["name"],
            row["emitter_gap_category"],
            "yes" if row["emitter_gap_product"] else "no",
            row["emitter_gap_evidence"],
            row["emitter_gap_rationale"],
        ]
        for row in data["events"]
        if row["emitter_gap_category"]
    ]
    table(
        "Emitter gap classification (Go const without a detected bus emitter)",
        ["Event", "Category", "Product gap", "Evidence anchor", "Rationale"],
        gap_rows,
    )

    frontend_gap_rows = [
        [
            row["name"],
            row["frontend_gap_category"],
            "yes" if row["frontend_gap_product"] else "no",
            "yes" if row["sse_default_feed"] else "no",
            row["frontend_gap_evidence"],
            row["frontend_gap_rationale"],
        ]
        for row in data["events"]
        if row["frontend_gap_category"]
    ]
    table(
        "Frontend gap classification (Go const without a frontend reference)",
        ["Event", "Category", "Product gap", "Default SSE feed", "Evidence anchor", "Rationale"],
        frontend_gap_rows,
    )

    table(
        "Phase-gated behaviours",
        ["ID", "Phases", "Upstream anchor", "Go anchor", "Status", "Tests", "Notes"],
        [
            [
                row["id"],
                ", ".join(row.get("phases", [])),
                row["upstream_anchor"],
                row["go_anchor"] or "—",
                row["status"],
                row.get("tests") or "—",
                row["notes"],
            ]
            for row in data["phase_gates"]
        ],
    )

    table(
        "Test mapping (counts only)",
        ["Directory", "Python tests", "Go tests", "Parity refs", "Status", "Go package / notes"],
        [
            [
                row["path"],
                str(row["python_tests"]),
                str(row["go_tests"]),
                str(row["parity_refs"]),
                row["status"],
                "; ".join(row["go_packages"]) + (f" — {row['notes']}" if row["notes"] else ""),
            ]
            for row in data["test_mapping"]
        ],
    )

    table(
        "Known gaps",
        ["ID", "Status", "Lane", "Commit", "Tests", "Notes"],
        [
            [
                row["id"],
                row["status"],
                row["lane"] or "—",
                row["commit"] or "—",
                row["tests"] or "—",
                row["notes"],
            ]
            for row in data["known_gaps"]
        ],
    )

    out.append("## How to use")
    out.append("")
    out.append("```bash")
    out.append("python3 go_hive/scripts/gen_coverage_registry.py          # regenerate")
    out.append("python3 go_hive/scripts/gen_coverage_registry.py --check  # CI gate (exit 1 on drift)")
    out.append("```")
    out.append("")
    out.append(
        "A `missing` row means no same-name Go evidence was found; it is a review "
        "prompt, not proof that every path is unimplemented. A `partial` event row "
        "means at least one of const / emitter / frontend handler is absent. Every "
        "event with a Go constant but no detected Go bus emitter carries an "
        "`emitter_gap_category`; only `true_gap` counts as a product emitter gap, "
        "and an unclassified emitter gap defaults to `true_gap`. The same rule "
        "applies to `frontend_gap_category`: `frontend_noop` is only accepted for "
        "an event the default session SSE feed never delivers, `out_of_scope` "
        "requires that Go has no emitter, and anything else counts as a product "
        "frontend gap. Phase rows are different: every Python phase-list tool must "
        "carry a reviewed `disposition` (`ported` / `go_extension` / "
        "`not_applicable`) with resolving source anchors and a proving test; an "
        "unreviewed tool fails generation instead of being recorded as "
        "`port_ungated`."
    )
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Check mode
# ---------------------------------------------------------------------------


def registry_diff(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if old.get("schema_version") != new.get("schema_version"):
        issues.append(f"schema_version: {old.get('schema_version')} -> {new.get('schema_version')}")
    if old.get("metadata") != new.get("metadata"):
        issues.append("metadata (input manifests) changed")
    if old.get("summary") != new.get("summary"):
        issues.append("summary counts changed")

    for section in (
        "synthetic_dispatch",
        "events",
        "phase_gates",
        "test_mapping",
        "known_gaps",
    ):
        old_rows = {row["id"]: row for row in old.get(section, [])}
        new_rows = {row["id"]: row for row in new.get(section, [])}
        added = sorted(set(new_rows) - set(old_rows))
        removed = sorted(set(old_rows) - set(new_rows))
        changed = sorted(row_id for row_id in set(old_rows) & set(new_rows) if old_rows[row_id] != new_rows[row_id])
        if added:
            issues.append(f"{section}: added {', '.join(added[:10])}")
        if removed:
            issues.append(f"{section}: removed {', '.join(removed[:10])}")
        if changed:
            issues.append(f"{section}: changed {', '.join(changed[:10])}")
    return issues


def check() -> int:
    if not JSON_PATH.exists():
        print(f"coverage-registry: missing {rel(JSON_PATH)}; run the generator", file=sys.stderr)
        return 1
    try:
        old = json.loads(read_text(JSON_PATH))
    except json.JSONDecodeError as exc:
        print(f"coverage-registry: invalid JSON in {rel(JSON_PATH)}: {exc}", file=sys.stderr)
        return 1

    new = generate()
    issues = registry_diff(old, new)

    expected_md = render_markdown(new)
    if not MD_PATH.exists():
        issues.append(f"missing {rel(MD_PATH)}")
    elif read_text(MD_PATH) != expected_md:
        issues.append(f"{rel(MD_PATH)} is stale (regenerate it)")

    if issues:
        print("coverage-registry: DRIFT detected", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        print(
            "Run `python3 go_hive/scripts/gen_coverage_registry.py` and commit both "
            "go_hive/docs/coverage-registry.json and go_hive/docs/coverage-registry.md.",
            file=sys.stderr,
        )
        return 1

    print(
        "coverage-registry: OK "
        f"({new['summary']['rows_total']} rows, {new['summary']['known_gaps']['total']} known gaps)"
    )
    return 0


def write() -> int:
    data = generate()
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(render_json(data), encoding="utf-8")
    MD_PATH.write_text(render_markdown(data), encoding="utf-8")
    print(f"coverage-registry: wrote {rel(JSON_PATH)} and {rel(MD_PATH)} ({data['summary']['rows_total']} rows)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="recompute and compare with the checked-in registry; exit 1 on drift",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run the emitter-detector regression checks and exit",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return check() if args.check else write()


if __name__ == "__main__":
    raise SystemExit(main())
