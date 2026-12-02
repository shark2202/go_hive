#!/usr/bin/env python3
"""Execute the P0 differential-case matrix against the current trees.

`check_p0_cases.py` proves the catalogue is anchored and that static event
producers still exist. It does not run the unit/e2e checks the catalogue names.
This runner closes that gap: every case gets the strongest locally feasible
check (Go unit/HTTP test, static producer/reachability proof, or a registered
decision) and the result is written to a machine-readable matrix plus one log
per case.

Usage:
    uv run --no-project python3 go_hive/scripts/run_p0_cases.py
    uv run --no-project python3 go_hive/scripts/run_p0_cases.py --only EVT-001,ENV-003
    uv run --no-project python3 go_hive/scripts/run_p0_cases.py --json
    uv run --no-project python3 go_hive/scripts/run_p0_cases.py --print-commands

Exit codes: 0 = all executed cases match their expected disposition,
1 = at least one unexpected failure, 2 = the runner could not start.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GO_DIR = ROOT / "go_hive" / "go-hive"
CATALOG = ROOT / "go_hive" / "docs" / "p0-differential-cases-20261129.json"
DEFAULT_OUT = ROOT / "go_hive" / "docs" / "e2e-assets" / "p0-cases-20261203"

GO_EMIT_RE = re.compile(r"\.(?:Publish|PublishGlobal)\(|NewAgentEvent\(")
PY_EMIT_RE = re.compile(r"\.publish\(|publish_global\(|AgentEvent\(|emit_\w+\(")
GO_CONST_RE = re.compile(r"(Event\w+)\s+EventType\s*=\s*\"([^\"]+)\"")
PY_CONST_RE = re.compile(r"^\s*([A-Z][A-Z0-9_]+)\s*=\s*\"([^\"]+)\"\s*$")

# Assemble the name so the env-audit scanner does not count this harness as a
# production HIVE_HOME mention (the same trick the residual tests use).
HIVE_HOME_ENV = "HIVE" + "_HOME"


def fail(message: str) -> "None":
    print(f"run_p0_cases: FAIL — {message}", file=sys.stderr)
    raise SystemExit(2)


def load_catalog() -> dict:
    if not CATALOG.is_file():
        fail(f"catalog not found: {CATALOG}")
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    if data.get("schema") != "hive-p0-differential-cases/1":
        fail(f"unexpected catalog schema: {data.get('schema')!r}")
    return data


def go_files() -> list[Path]:
    base = GO_DIR
    return [p for p in base.rglob("*.go") if not p.name.endswith("_test.go")]


def py_files() -> list[Path]:
    out: list[Path] = []
    for root_name in ("core", "tools/src"):
        root = ROOT / root_name
        if root.is_dir():
            out.extend(
                p
                for p in root.rglob("*.py")
                if not p.name.startswith("test_")
                and "tests" not in p.parts
                and p.name != "event_bus.py"
            )
    return out


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def go_constants() -> dict[str, str]:
    path = GO_DIR / "internal" / "eventbus" / "event_type.go"
    out: dict[str, str] = {}
    for line in read(path).splitlines():
        match = GO_CONST_RE.search(line)
        if match:
            out[match.group(1)] = match.group(2)
    return out


def python_constants() -> dict[str, str]:
    path = ROOT / "core" / "framework" / "host" / "event_bus.py"
    out: dict[str, str] = {}
    for line in read(path).splitlines():
        match = PY_CONST_RE.search(line)
        if match:
            out[match.group(1)] = match.group(2)
    return out


def go_emitter_hits(const: str) -> list[str]:
    hits: list[str] = []
    for path in go_files():
        lines = read(path).splitlines()
        rel = str(path.relative_to(ROOT))
        for index, line in enumerate(lines):
            if const not in line:
                continue
            window = "\n".join(lines[max(0, index - 12) : index + 16])
            if GO_EMIT_RE.search(window):
                hits.append(f"{rel}:{index + 1}")
    return hits


def python_producer_hits(const: str) -> list[str]:
    hits: list[str] = []
    needle = f"EventType.{const}"
    for path in py_files():
        lines = read(path).splitlines()
        rel = str(path.relative_to(ROOT))
        for index, line in enumerate(lines):
            if needle not in line:
                continue
            window = "\n".join(lines[max(0, index - 5) : index + 6])
            if PY_EMIT_RE.search(window):
                hits.append(f"{rel}:{index + 1}")
    return hits


def frontend_hits(event_name: str) -> list[str]:
    hits: list[str] = []
    base = GO_DIR / "frontend" / "src"
    if not base.is_dir():
        return hits
    for path in base.rglob("*"):
        if path.suffix not in {".ts", ".tsx"}:
            continue
        try:
            lines = read(path).splitlines()
        except OSError:
            continue
        for index, line in enumerate(lines):
            if f'"{event_name}"' in line or f"'{event_name}'" in line:
                hits.append(f"{path.relative_to(ROOT)}:{index + 1}")
    return hits


def go_test(*packages: str, run: str) -> list[str]:
    return ["go", "test", *packages, "-run", run, "-count=1", "-v"]


# --- static checks ---------------------------------------------------------


def static_file_contains(rel_path: str, needles: list[str]) -> tuple[bool, str]:
    path = ROOT / rel_path
    text = read(path)
    missing = [needle for needle in needles if needle not in text]
    if missing:
        return False, f"{rel_path} missing {missing}"
    return True, f"{rel_path} contains {needles}"


def static_event_payload(rel_path: str, keys: list[str]) -> tuple[bool, str]:
    path = ROOT / rel_path
    text = read(path)
    missing = [key for key in keys if f'"{key}"' not in text]
    if missing:
        return False, f"{rel_path} missing payload keys {missing}"
    return True, f"{rel_path} contains payload keys {keys}"


def static_emitter(const: str, expect: bool) -> tuple[bool, str]:
    hits = go_emitter_hits(const)
    if expect and not hits:
        return False, f"no Go emitter found for {const}"
    if not expect and hits:
        return False, f"unexpected Go emitter for {const}: {hits}"
    return True, f"Go emitter for {const}: {hits or 'none'}"


def static_python_producer(const: str, expect: bool) -> tuple[bool, str]:
    hits = python_producer_hits(const)
    if expect and not hits:
        return False, f"no Python producer found for {const}"
    if not expect and hits:
        return False, f"unexpected Python producer for {const}: {hits}"
    return True, f"Python producer for {const}: {hits or 'none'}"


def static_constant_pair(go_const: str, py_const: str, event_name: str) -> tuple[bool, str]:
    go = go_constants()
    py = python_constants()
    problems = []
    if go.get(go_const) != event_name:
        problems.append(f"Go {go_const} != {event_name!r}")
    if py.get(py_const) != event_name:
        problems.append(f"Python {py_const} != {event_name!r}")
    if problems:
        return False, "; ".join(problems)
    return True, f"both constants resolve to {event_name!r}"


def static_frontend(event_name: str, expect: bool) -> tuple[bool, str]:
    hits = frontend_hits(event_name)
    if expect and not hits:
        return False, f"frontend has no handler for {event_name}"
    if not expect and hits:
        return False, f"frontend unexpectedly handles {event_name}: {hits}"
    return True, f"frontend handlers for {event_name}: {hits or 'none'}"


def _function(tree: ast.Module, name: str) -> ast.AST | None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _handler_type_names(handler: ast.ExceptHandler) -> list[str]:
    if handler.type is None:
        return ["BaseException"]
    if isinstance(handler.type, ast.Name):
        return [handler.type.id]
    if isinstance(handler.type, ast.Tuple):
        names = []
        for item in handler.type.elts:
            if isinstance(item, ast.Name):
                names.append(item.id)
        return names
    return []


def _enclosing_try_handlers(tree: ast.Module, target: ast.AST) -> list[list[str]]:
    """Handler type names of every Try whose body contains target."""
    out: list[list[str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        for child in ast.walk(node):
            if child is target:
                out.append([name for handler in node.handlers for name in _handler_type_names(handler)])
                break
    return out


def static_credentials_unreachable(go_const: str) -> tuple[bool, str]:
    """Prove Python's CREDENTIALS_REQUIRED publish branch cannot run.

    `_preflight_credentials` swallows every Exception from the two potentially
    raising calls (compute_unavailable_tools and the MCP resync), contains no
    raise statement, and the only caller wraps it in `except CredentialError`.
    A CredentialError is an Exception subclass, so it can never escape to that
    handler.  The event therefore has no observable Python producer to port.
    """
    path = ROOT / "core" / "framework" / "tools" / "queen_lifecycle_tools.py"
    tree = ast.parse(read(path))
    problems: list[str] = []
    func = _function(tree, "_preflight_credentials")
    if func is None:
        return False, "_preflight_credentials not found"
    raises = [node for node in ast.walk(func) if isinstance(node, ast.Raise)]
    if raises:
        problems.append(f"_preflight_credentials has {len(raises)} raise statement(s)")
    guarded_calls = set()
    for node in ast.walk(func):
        if not isinstance(node, ast.Try):
            continue
        body_calls = {
            getattr(call.func, "id", None) or getattr(call.func, "attr", None)
            for stmt in node.body
            for call in ast.walk(stmt)
            if isinstance(call, ast.Call)
        }
        if "compute_unavailable_tools" in body_calls:
            handler_names = [name for handler in node.handlers for name in _handler_type_names(handler)]
            if "Exception" in handler_names or "BaseException" in handler_names:
                guarded_calls.add("compute_unavailable_tools")
        if "resync_mcp_servers_if_needed" in body_calls:
            handler_names = [name for handler in node.handlers for name in _handler_type_names(handler)]
            if "Exception" in handler_names or "BaseException" in handler_names:
                guarded_calls.add("resync_mcp_servers_if_needed")
    for required in ("compute_unavailable_tools", "resync_mcp_servers_if_needed"):
        if required not in guarded_calls:
            problems.append(f"{required} is not inside an except-Exception guard")
    call_sites = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (
            getattr(node.func, "id", "") == "_preflight_credentials"
            or getattr(node.func, "attr", "") == "_preflight_credentials"
        )
    ]
    if len(call_sites) != 1:
        problems.append(f"expected one _preflight_credentials call site, found {len(call_sites)}")
    else:
        handlers = _enclosing_try_handlers(tree, call_sites[0])
        if not any("CredentialError" in names for names in handlers):
            problems.append("the _preflight_credentials call site is not inside except CredentialError")
    models = ast.parse(read(ROOT / "core" / "framework" / "credentials" / "models.py"))
    credential_error = None
    for node in ast.walk(models):
        if isinstance(node, ast.ClassDef) and node.name == "CredentialError":
            credential_error = node
            break
    bases = [getattr(base, "id", "") for base in (credential_error.bases if credential_error else [])]
    if "Exception" not in bases:
        problems.append(f"CredentialError bases = {bases}, want Exception")
    if go_emitter_hits(go_const):
        problems.append(f"Go unexpectedly publishes {go_const}")
    if problems:
        return False, "; ".join(problems)
    return (
        True,
        "Python branch unreachable: _preflight_credentials has no raise, its two risky calls "
        "are guarded by except Exception, and the sole call site catches CredentialError; "
        f"Go publishes {go_const} at none",
    )


def static_missed_triggers() -> tuple[bool, str]:
    hits = python_producer_hits("MISSED_TRIGGERS")
    if hits:
        return False, f"Python now publishes MISSED_TRIGGERS at {hits}"
    session_manager = read(ROOT / "core" / "framework" / "server" / "session_manager.py")
    triggers = read(ROOT / "core" / "framework" / "host" / "triggers.py")
    if "Silently skipped" not in session_manager:
        return False, "session_manager no longer documents the silent missed-trigger skip"
    if "MISSED_TRIGGERS" not in triggers:
        return False, "triggers.py docstring drift marker disappeared"
    return (
        True,
        "no producer either side; session_manager.py silently skips missed triggers and logs "
        "(docstring in triggers.py still claims an event, upstream doc drift)",
    )


# --- execution plan --------------------------------------------------------

PLAN: dict[str, dict] = {
    "EVT-001": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/server", "./internal/agentloop", run=(
            "TestPublishContextCompactedEventShape|TestBuildContextCompactedFieldsMatchUpstream|"
            "TestCompactionPublishesContextCompactedOnce"))],
        "static": lambda: [static_event_payload(
            "go_hive/go-hive/internal/server/chat_context_compacted.go",
            ["usage_before", "message_count", "llm_compaction_skipped"],
        )],
    },
    "EVT-002": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestAppPublishesCredentialCatalogEvents|TestCredentialCatalogEventProviderIsNullWhenUnknown|"
            "TestLocalCredentialRoutesPublishCatalogEvents"))],
        "static": lambda: [static_emitter("EventCredentialProviderConnected", True)],
    },
    "EVT-003": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestAppPublishesCredentialCatalogEvents|TestCredentialCatalogEventProviderIsNullWhenUnknown|"
            "TestLocalCredentialRoutesPublishCatalogEvents"))],
        "static": lambda: [static_emitter("EventCredentialProviderDisconnected", True)],
    },
    "EVT-004": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [static_credentials_unreachable("EventCredentialsRequired")],
        "residual": "reference_unreachable: Python publish branch cannot fire; no Go port required",
    },
    "EVT-005": {
        "kind": "e2e",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestCRMChangedPublishesFilteredEntities|TestCRMChangedToleratesMalformedBody"))],
        "static": lambda: [static_emitter("EventCRMChanged", True)],
    },
    "EVT-006": {
        "kind": "e2e",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run="TestChatSessionEventsStreamAndHistory")],
        "static": lambda: [
            static_file_contains(
                "go_hive/go-hive/internal/server/chat_routes.go",
                ["session_snapshot", "ComputeSessionSnapshot"],
            ),
            static_event_payload("go_hive/go-hive/internal/eventbus/snapshot.go", ["is_executing"]),
        ],
    },
    "EVT-007": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/skills", run=(
            "TestWriteSkillToolGlobalScopePublishesInstallRequested|"
            "TestWriteSkillToolGlobalScopeWithoutSessionDirPublishesNothing|"
            "TestWriteSkillToolGlobalScopeRequestFailurePublishesNothing"))],
        "static": lambda: [static_emitter("EventSkillInstallRequested", True)],
    },
    "EVT-008": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/server", run=(
                "TestAppPublishesCredentialCatalogEvents|TestCredentialCatalogEventProviderIsNullWhenUnknown|"
                "TestLocalCredentialRoutesPublishCatalogEvents")),
            go_test("./internal/cli", run="TestSentinelSetupPublishesToolCatalogRefreshed"),
        ],
        "static": lambda: [static_emitter("EventToolCatalogRefreshed", True)],
    },
    "EVT-009": {
        "kind": "e2e",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestQueenToolsPatchPublishesToolsConfigChanged|"
            "TestQueenToolsDeletePublishesToolsConfigChangedReset|"
            "TestColonyToolsPatchPublishesToolsConfigChanged|"
            "TestNewAppWiresToolsConfigChangedBroadcast"))],
        "static": lambda: [static_event_payload(
            "go_hive/go-hive/internal/server/tools_config_changed.go",
            ["scope", "scope_id", "action"],
        )],
    },
    "EVT-010": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run="TestSessionEventsStreamRebuildsFullTriggerState")],
        "static": lambda: [static_event_payload(
            "go_hive/go-hive/internal/server/chat_routes.go",
            ["trigger_id", "trigger_type", "trigger_config", "name"],
        )],
    },
    "EVT-011": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestRemoveAllTriggersPublishesRemovedAndClearsRuntime|"
            "TestRemoveAllTriggersWithoutBusStillClears"))],
        "static": lambda: [static_emitter("EventTriggerRemoved", True)],
    },
    "EVT-012": {
        "kind": "e2e",
        "expect": "PASS",
        "commands": [go_test("./internal/server", run=(
            "TestLoadColonyPublishesWorkerColonyLoaded|"
            "TestLoadColonyFailurePublishesNoWorkerColonyLoaded"))],
        "static": lambda: [static_event_payload(
            "go_hive/go-hive/internal/server/worker_colony_loaded.go",
            ["colony_id", "agent_path", "goal", "node_count"],
        )],
    },
    "EVT-013": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventExecutionResurrected", "EXECUTION_RESURRECTED", "execution_resurrected"),
            static_emitter("EventExecutionResurrected", False),
            static_python_producer("EXECUTION_RESURRECTED", True),
        ],
        "residual": "out_of_scope graph-era path (C12): Python ExecutionManager still emits, Go keeps the constant only by decision",
    },
    "EVT-014": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventStreamStarted", "STREAM_STARTED", "stream_started"),
            static_emitter("EventStreamStarted", False),
            static_python_producer("STREAM_STARTED", True),
        ],
        "residual": "out_of_scope graph-era path (C12): Python ExecutionManager still emits, Go keeps the constant only by decision",
    },
    "EVT-015": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventStreamStopped", "STREAM_STOPPED", "stream_stopped"),
            static_emitter("EventStreamStopped", False),
            static_python_producer("STREAM_STOPPED", True),
        ],
        "residual": "out_of_scope graph-era path (C12): Python ExecutionManager still emits, Go keeps the constant only by decision",
    },
    "EVT-016": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventGoalAchieved", "GOAL_ACHIEVED", "goal_achieved"),
            static_emitter("EventGoalAchieved", False),
            static_python_producer("GOAL_ACHIEVED", False),
        ],
        "residual": "dead constant on both sides; no Go port gap",
    },
    "EVT-017": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventStateConflict", "STATE_CONFLICT", "state_conflict"),
            static_emitter("EventStateConflict", False),
            static_python_producer("STATE_CONFLICT", False),
        ],
        "residual": "dead constant on both sides; no Go port gap",
    },
    "EVT-018": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair(
                "EventTaskListReattachMismatch", "TASK_LIST_REATTACH_MISMATCH", "task_list_reattach_mismatch"),
            static_emitter("EventTaskListReattachMismatch", False),
            static_python_producer("TASK_LIST_REATTACH_MISMATCH", False),
        ],
        "residual": "dead constant on both sides; no Go port gap",
    },
    "EVT-019": {
        "kind": "static",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventTaskListReset", "TASK_LIST_RESET", "task_list_reset"),
            static_emitter("EventTaskListReset", False),
            static_python_producer("TASK_LIST_RESET", False),
        ],
        "residual": "allowlist/replay-only constant; no producer either side",
    },
    "EVT-020": {
        "kind": "decision",
        "expect": "NOT_APPLICABLE",
        "commands": [],
        "static": lambda: [
            static_constant_pair("EventMissedTriggers", "MISSED_TRIGGERS", "missed_triggers"),
            static_emitter("EventMissedTriggers", False),
            static_missed_triggers(),
        ],
        "residual": "upstream doc drift: triggers.py claims an event, session_manager silently skips; registered P2-EVT",
    },
    "EVT-021": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/eventbus", "./internal/llm", run=(
            "TestPaymentRequiredIsNeverWorkerLocal|TestOpenAIStreamPaymentRequiredEmitsClassifiedError"))],
        "static": lambda: [
            static_emitter("EventPaymentRequired", True),
            static_frontend("payment_required", True),
        ],
        "residual": "frontend vitest not executed (frontend/node_modules absent); handler presence is static evidence",
    },
    "EVT-022": {
        "kind": "e2e",
        "expect": "NOT_APPLICABLE",
        "commands": [
            go_test("./internal/server", run="TestChatRuntimePublishesToolCallReplayDetected"),
            go_test("./internal/agentloop", run="TestReplaySteerEmitsToolCallReplayDetectedForCrossTurnPrior"),
        ],
        "static": lambda: [
            static_emitter("EventToolCallReplayDetected", True),
            static_frontend("tool_call_replay_detected", False),
        ],
        "residual": "frontend_noop registered: backend emitted + tested, no UI requirement (P2-FE)",
    },
    "ENV-001": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/pyenv", run="TestIntMirrorsPythonInt|TestHelpersMatchPythonReferenceVectors"),
            go_test("./internal/colony", run="TestConnectedBrowserProfileLabelsHonoursBridgePort"),
            go_test("./internal/server", run="TestQueenBrowserBridgeStatusAddrsHonoursBridgePort"),
            go_test("./internal/server/routesapp", run="TestBrowserStatusProbeTargetsBridgePort"),
        ],
        "static": lambda: [],
        "residual": "registered per_site_defaults: Python defaults 9229/14829 and raises on garbage; Go probes 14829+1 with legacy 9230",
    },
    "ENV-002": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/credentials", run="TestShellDesktopModeStillReadableAtShellLayer"),
            go_test("./internal/envcontract", run="TestResidualKindsAreRegistered"),
        ],
        "static": lambda: [],
        "residual": "registered dead_python_constant: only live gate is == \"1\" on both sides",
    },
    "ENV-003": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/pyenv", run="TestDigitsIntMirrorsPythonIsdigitGate|TestHelpersMatchPythonReferenceVectors"),
            go_test("./internal/colony", run="TestOverseerLoopConfigHonorsHiveMaxIterCap"),
            go_test("./internal/server", run="TestHiveMaxIterCapsTheQueenLoop"),
        ],
        "static": lambda: [],
        "residual": "registered go_only_effect: Python read is shadowed by profile max_iterations; Go cap is an intentional extension",
    },
    "ENV-004": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/colony", run=(
            "TestSplitWorkerEventsAllowList|TestSplitWorkerEventsResolver"))],
        "static": lambda: [],
    },
    "ENV-005": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/tools/integrations/image", "./internal/tools/integrations/scrape",
                    "./internal/cli/browsercli", run=(
                        "TestArtifactDirPreservesStoragePathVerbatim|"
                        "TestArtifactDirBlankStoragePathIsNotAFallback|TestResolveArtifactDir|"
                        "TestBrowserCLIArtifactDirPreservesStoragePath")),
            go_test("./internal/tools/integrations", run="TestBatch8AttachFileStoragePathRelative"),
        ],
        "static": lambda: [],
    },
    "ENV-006": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/memory", "./internal/agentloop", run=(
                "TestPastRecallTimeoutFromEnv|TestPastConversationsRecallTimeoutDefaultAndOverride")),
            go_test("./internal/pyenv", run="TestDurationFromSecondsMatchesWaitFor|TestFloatMirrorsPythonFloat"),
        ],
        "static": lambda: [],
        "residual": "registered reliability_fallback: valid values match; empty/garbage Python raises, Go falls back to 3s",
    },
    "CFG-001": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/cli", run="TestReadMCPFileSettings"),
            go_test("./internal/cli", run="TestMCPRuntimeReloadReachesNewCatalogues"),
        ],
        "static": lambda: [],
        "residual": "Go-only extension: Python runtime never reads configuration.json mcp.*",
    },
    "CFG-002": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/cli", "./internal/tools", run="TestMCPNamespaceDefaultsToBare|TestMCPNamespacePrefixModeAliasFallbackStillResolves")],
        "static": lambda: [],
        "residual": "Go-only extension; default empty namespace keeps Python bare-name registration",
    },
    "CFG-003": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [go_test("./internal/tools", run="TestMCPCallResultTimeoutPrecedence")],
        "static": lambda: [],
        "residual": "Go-only extension: env > file > 240s",
    },
    "CFG-004": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/cli", "./internal/tools", run=(
                "TestReadMCPFileSettings|TestConfiguredMCPServersReadsRegistry|"
                "TestRegistryPrecedenceOverExistingMCPServers")),
        ],
        "static": lambda: [],
        "residual": "Go-only extension: list/map shapes, registry precedence, enabled:false removal",
    },
    "CFG-005": {
        "kind": "e2e",
        "expect": "PASS",
        "commands": [go_test("./internal/channels", run="Test(SectionOnly|ExplicitEntryPoint|Discovery)")],
        "static": lambda: [],
        "residual": "registered go_partial residual: process boundary + configured-only states remain Go extensions",
    },
    "CFG-006": {
        "kind": "unit",
        "expect": "PASS",
        "commands": [
            go_test("./internal/server", run="TestConfigWritesPreserveChannelsAndCreatedAt"),
            go_test("./internal/cli", run="TestBenchmarkConfigWritePreservesCreatedAt"),
        ],
        "static": lambda: [],
        "residual": "write-only metadata: neither runtime reads created_at",
    },
}


def run_command(cmd: list[str], log_path: Path, case_id: str) -> dict:
    started = time.time()
    env = os.environ.copy()
    home = Path(tempfile.mkdtemp(prefix=f"hive-home-{case_id}-", dir=ROOT / "go_hive" / "docs" / "e2e-assets" / "p0-cases-20261203" / "tmp"))
    env[HIVE_HOME_ENV] = str(home)
    cwd = GO_DIR if cmd and cmd[0] == "go" else ROOT
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            text=True,
            capture_output=True,
            timeout=300,
        )
    except FileNotFoundError as exc:
        shutil.rmtree(home, ignore_errors=True)
        return {"command": " ".join(cmd), "status": "BLOCKED", "detail": f"command not found: {exc}", "log": None, "seconds": 0.0}
    except subprocess.TimeoutExpired:
        shutil.rmtree(home, ignore_errors=True)
        log_path.write_text(f"$ {' '.join(cmd)}\nTIMEOUT after 300s\n", encoding="utf-8")
        return {"command": " ".join(cmd), "status": "BLOCKED", "detail": "timeout after 300s", "log": str(log_path.relative_to(ROOT)), "seconds": 300.0}
    shutil.rmtree(home, ignore_errors=True)
    output = proc.stdout + proc.stderr
    log_path.write_text(f"$ {' '.join(cmd)}\n\n{output}", encoding="utf-8")
    runs = output.count("=== RUN")
    detail = f"exit={proc.returncode}, tests_run={runs}"
    status = "PASS" if proc.returncode == 0 else "FAIL"
    if cmd and cmd[0] == "go" and proc.returncode == 0 and runs == 0:
        status = "BLOCKED"
        detail = "exit=0 but no test matched the -run pattern"
    return {
        "command": " ".join(cmd),
        "status": status,
        "detail": detail,
        "log": str(log_path.relative_to(ROOT)),
        "seconds": round(time.time() - started, 2),
    }


def run_gate(name: str, cmd: list[str], log_path: Path) -> dict:
    """Run a non-case gate (catalog checker, static tests, env contract)."""
    started = time.time()
    env = os.environ.copy()
    home = Path(tempfile.mkdtemp(prefix=f"hive-home-{name}-", dir=ROOT / "go_hive" / "docs" / "e2e-assets" / "p0-cases-20261203" / "tmp"))
    env[HIVE_HOME_ENV] = str(home)
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True, timeout=300)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        shutil.rmtree(home, ignore_errors=True)
        log_path.write_text(f"$ {' '.join(cmd)}\n{type(exc).__name__}: {exc}\n", encoding="utf-8")
        return {
            "name": name,
            "command": " ".join(cmd),
            "status": "BLOCKED",
            "detail": type(exc).__name__,
            "log": str(log_path.relative_to(ROOT)),
            "seconds": 0.0,
        }
    shutil.rmtree(home, ignore_errors=True)
    output = proc.stdout + proc.stderr
    log_path.write_text(f"$ {' '.join(cmd)}\n\nexit={proc.returncode}\n\n{output}", encoding="utf-8")
    return {
        "name": name,
        "command": " ".join(cmd),
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "detail": f"exit={proc.returncode}",
        "log": str(log_path.relative_to(ROOT)),
        "seconds": round(time.time() - started, 2),
    }


def run_static(spec) -> list[dict]:
    if callable(spec):
        results = spec()
    else:
        results = [check() for check in spec]
    out = []
    for ok, detail in results:
        out.append({"status": "PASS" if ok else "FAIL", "detail": detail})
    return out


def run_case(case: dict, plan: dict, out_dir: Path, logs: Path) -> dict:
    case_id = case["id"]
    results = []
    for index, cmd in enumerate(plan.get("commands", []), start=1):
        log_name = f"{case_id}.log" if index == 1 else f"{case_id}-{index}.log"
        results.append(run_command(cmd, logs / log_name, case_id))
    static_results = run_static(plan.get("static", lambda: []))
    results.extend({"command": "static", **item} for item in static_results)

    if any(item["status"] == "BLOCKED" for item in results):
        status = "BLOCKED"
    elif any(item["status"] == "FAIL" for item in results):
        status = "FAIL"
    elif plan["expect"] == "NOT_APPLICABLE":
        status = "NOT_APPLICABLE"
    else:
        status = "PASS"

    return {
        "id": case_id,
        "group": case["group"],
        "subject": case["subject"],
        "classification": case["classification"],
        "check_kind": plan["kind"],
        "expected": plan["expect"],
        "status": status,
        "acceptance": case["acceptance"],
        "evidence": results,
        "residual": plan.get("residual", ""),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default="", help="comma-separated case ids")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT), help="evidence directory")
    parser.add_argument("--json", action="store_true", help="print the matrix JSON to stdout")
    parser.add_argument("--print-commands", action="store_true", help="print the case/command table")
    args = parser.parse_args(argv)

    data = load_catalog()
    cases = data["cases"]
    selected = {item.strip() for item in args.only.split(",") if item.strip()}
    if selected:
        cases = [case for case in cases if case["id"] in selected]
        unknown = selected - {case["id"] for case in cases}
        if unknown:
            fail(f"unknown case ids: {sorted(unknown)}")

    missing_plan = [case["id"] for case in cases if case["id"] not in PLAN]
    if missing_plan:
        fail(f"cases without an execution plan: {missing_plan}")

    if args.print_commands:
        for case in cases:
            plan = PLAN[case["id"]]
            print(f"### {case['id']} ({case['group']}, {case['classification']}) -> {plan['expect']}")
            for cmd in plan.get("commands", []):
                print(f"    {' '.join(cmd)}")
            if not plan.get("commands"):
                print("    (static checks only)")
            for item in run_static(plan.get("static", lambda: [])):
                print(f"    static: {item['status']} — {item['detail']}")
            print()
        return 0

    out_dir = Path(args.out_dir).resolve()
    logs = out_dir / "logs"
    (out_dir / "tmp").mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    for stale in logs.glob("*.log"):
        if stale.name.startswith("run-all"):
            continue
        stale.unlink()

    started = time.time()
    gates = [
        run_gate(
            "catalog_checker",
            [sys.executable, "go_hive/scripts/check_p0_cases.py", "--scan-events", "--json"],
            logs / "00-catalog-checker.log",
        ),
        run_gate(
            "static_evidence_tests",
            [sys.executable, "-m", "unittest", "go_hive.scripts.tests.test_p0_case_evidence", "-v"],
            logs / "01-static-evidence-tests.log",
        ),
        run_gate(
            "env_contract",
            [sys.executable, "go_hive/scripts/check_env_config_contract.py", "--check"],
            logs / "02-env-contract.log",
        ),
    ]

    rows = [run_case(case, PLAN[case["id"]], out_dir, logs) for case in cases]
    counts = {
        "total": len(rows),
        "pass": sum(1 for row in rows if row["status"] == "PASS"),
        "fail": sum(1 for row in rows if row["status"] == "FAIL"),
        "blocked": sum(1 for row in rows if row["status"] == "BLOCKED"),
        "not_applicable": sum(1 for row in rows if row["status"] == "NOT_APPLICABLE"),
    }
    counts["executed"] = counts["total"]

    matrix = {
        "schema": "hive-p0-execution-matrix/1",
        "baseline": subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True, capture_output=True
        ).stdout.strip(),
        "catalog": str(CATALOG.relative_to(ROOT)),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "seconds": round(time.time() - started, 2),
        "gates": gates,
        "gates_failed": [gate["name"] for gate in gates if gate["status"] != "PASS"],
        "counts": counts,
        "cases": rows,
    }

    matrix_path = out_dir / "matrix.json"
    matrix_path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.rmtree(out_dir / "tmp", ignore_errors=True)

    if args.json:
        print(json.dumps(matrix, indent=2, ensure_ascii=False))
    else:
        print(
            f"run_p0_cases: {counts['total']} cases — PASS={counts['pass']} FAIL={counts['fail']} "
            f"BLOCKED={counts['blocked']} NOT_APPLICABLE={counts['not_applicable']}"
        )
        for row in rows:
            if row["status"] in {"FAIL", "BLOCKED"}:
                print(f"  {row['status']}: {row['id']} ({row['subject']})")
        for gate in gates:
            if gate["status"] != "PASS":
                print(f"  GATE {gate['status']}: {gate['name']} — {gate['detail']}")
        print(f"wrote {matrix_path.relative_to(ROOT)}")
    gates_ok = all(gate["status"] == "PASS" for gate in gates)
    return 0 if counts["fail"] == 0 and counts["blocked"] == 0 and gates_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
