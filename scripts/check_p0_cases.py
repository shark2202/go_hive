#!/usr/bin/env python3
"""Validate the P0 differential case catalog.

The catalog has two jobs:

  * keep every case anchored to real source lines, so a refactor cannot leave
    a stale claim behind;
  * optionally re-scan the Go and Python trees for event producers, so a case
    marked "port_required" or "already_emitted" is checked against the current
    source instead of the (possibly older) coverage registry.

Usage:
    uv run --no-project python3 go_hive/scripts/check_p0_cases.py
    uv run --no-project python3 go_hive/scripts/check_p0_cases.py --scan-events
    uv run --no-project python3 go_hive/scripts/check_p0_cases.py --scan-events --strict
    uv run --no-project python3 go_hive/scripts/check_p0_cases.py --json

Exit codes: 0 = ok, 1 = malformed case / broken anchor / drift (strict), 2 = cannot run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[2]
CASES = ROOT / "go_hive" / "docs" / "p0-differential-cases-20261129.json"

ALLOWED_GROUPS = {"events", "env", "config"}
ALLOWED_CLASSIFICATIONS = {
    "already_emitted",
    "port_required",
    "out_of_scope",
    "no_gap",
    "frontend_gap",
    "parse_differs",
    "go_only_extension",
    "go_partial",
}
ALLOWED_CHECKS = {"static", "unit", "e2e", "decision"}

ANCHOR_RE = re.compile(r"([A-Za-z0-9_./-]+\.(?:py|go|ts|tsx|json|sh|md|yaml|yml))(?::(\d+))?")
GO_CONST_RE = re.compile(r"(Event\w+)\s+EventType\s*=\s*\"([^\"]+)\"")
EMIT_RE = re.compile(r"\.(?:Publish|PublishGlobal)\(|NewAgentEvent\(")
PY_EMIT_RE = re.compile(r"\.publish\(|publish_global\(|AgentEvent\(|emit_\w+\(")


def fail(message: str) -> None:
    print(f"check_p0_cases: FAIL — {message}", file=sys.stderr)
    raise SystemExit(1)


def load_cases() -> dict:
    if not CASES.is_file():
        fail(f"manifest not found: {CASES}")
    try:
        data = json.loads(CASES.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"manifest is not valid JSON: {exc}")
    if data.get("schema") != "hive-p0-differential-cases/1":
        fail(f"unexpected schema: {data.get('schema')!r}")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        fail("manifest has no cases")
    return data


def check_required(case: dict) -> None:
    required = [
        "id",
        "group",
        "subject",
        "classification",
        "python",
        "go",
        "check",
        "acceptance",
    ]
    for key in required:
        if key not in case or case[key] in (None, "", {}):
            fail(f"{case.get('id', '<no id>')}: missing required field {key!r}")
    if case["group"] not in ALLOWED_GROUPS:
        fail(f"{case['id']}: unknown group {case['group']!r}")
    if case["classification"] not in ALLOWED_CLASSIFICATIONS:
        fail(f"{case['id']}: unknown classification {case['classification']!r}")
    check = case["check"]
    if not isinstance(check, dict) or check.get("kind") not in ALLOWED_CHECKS:
        fail(f"{case['id']}: check.kind must be one of {sorted(ALLOWED_CHECKS)}")
    for key in ("command", "assert"):
        if not check.get(key):
            fail(f"{case['id']}: check.{key} is empty")
    for side in ("python", "go"):
        if not isinstance(case[side], dict) or not case[side].get("anchor"):
            fail(f"{case['id']}: {side}.anchor is empty")
    if case["group"] == "events":
        for key in ("event", "python_constant", "go_constant"):
            if not case.get(key):
                fail(f"{case['id']}: event case missing {key!r}")


def iter_anchors(case: dict):
    for side in ("python", "go"):
        anchor = case[side].get("anchor", "")
        for match in ANCHOR_RE.finditer(anchor):
            raw_path, raw_line = match.group(1), match.group(2)
            yield side, raw_path, int(raw_line) if raw_line else None


def check_anchor(case_id: str, side: str, raw_path: str, line: int | None) -> list[str]:
    path = (ROOT / raw_path).resolve()
    problems: list[str] = []
    if not path.exists():
        problems.append(f"{case_id}: {side} anchor path missing: {raw_path}")
        return problems
    if line is None:
        return problems
    if path.is_dir():
        return problems
    try:
        total = sum(1 for _ in path.open(encoding="utf-8", errors="ignore"))
    except OSError as exc:
        problems.append(f"{case_id}: cannot read {raw_path}: {exc}")
        return problems
    if line < 1 or line > total:
        problems.append(f"{case_id}: {side} anchor line {raw_path}:{line} outside 1..{total}")
    return problems


def go_emitters() -> dict[str, list[str]]:
    """event name -> Go files that both reference the constant and publish."""
    event_type = ROOT / "go_hive" / "go-hive" / "internal" / "eventbus" / "event_type.go"
    if not event_type.is_file():
        fail(f"event_type.go not found: {event_type}")
    constants: dict[str, str] = {}
    for line in event_type.read_text(encoding="utf-8").splitlines():
        match = GO_CONST_RE.search(line)
        if match:
            constants[match.group(2)] = match.group(1)
    files = [
        p
        for p in (ROOT / "go_hive" / "go-hive").rglob("*.go")
        if not p.name.endswith("_test.go")
    ]
    out: dict[str, list[str]] = {name: [] for name in constants}
    for path in files:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        rel = str(path.relative_to(ROOT))
        for index, line in enumerate(lines):
            for name, const in constants.items():
                if const not in line:
                    continue
                # A constant is often assigned to a local and published a few
                # lines later, or sits inside a PublishGlobal(&AgentEvent{...})
                # call. Look both ways instead of only forward.
                window = "\n".join(lines[max(0, index - 12) : index + 16])
                if EMIT_RE.search(window):
                    out[name].append(f"{rel}:{index + 1}")
    return out


def python_producers() -> dict[str, list[str]]:
    """event name -> Python production references (heuristic, informational)."""
    files: list[Path] = []
    for root_name in ("core", "tools/src"):
        root = ROOT / root_name
        if root.is_dir():
            files.extend(p for p in root.rglob("*.py") if not p.name.startswith("test_"))
    out: dict[str, list[str]] = {}
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "event_bus.py" in str(path):
            continue
        lines = text.splitlines()
        rel = str(path.relative_to(ROOT))
        for index, line in enumerate(lines):
            if "EventType." not in line:
                continue
            window = "\n".join(lines[index : index + 4])
            if not PY_EMIT_RE.search(window):
                continue
            for const in re.findall(r"EventType\.([A-Z0-9_]+)", line):
                out.setdefault(const, []).append(f"{rel}:{index + 1}")
    return out


def scan_events(cases: list[dict]) -> tuple[list[str], list[str]]:
    go = go_emitters()
    py = python_producers()
    errors: list[str] = []
    warnings: list[str] = []
    for case in cases:
        if case["group"] != "events":
            continue
        name = case["event"]
        const = case["go_constant"]
        emitted = go.get(name, [])
        classification = case["classification"]
        if classification in {"already_emitted", "frontend_gap"} and not emitted:
            errors.append(f"{case['id']}: marked {classification} but no Go emitter found for {const}")
        if classification == "port_required" and emitted:
            warnings.append(
                f"{case['id']}: marked port_required but Go emitter exists at {emitted[0]}"
            )
        py_hits = py.get(case["python_constant"], [])
        if classification == "no_gap" and py_hits and not emitted:
            warnings.append(
                f"{case['id']}: marked no_gap but Python references {case['python_constant']} at {py_hits[0]}"
            )
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-events", action="store_true", help="re-scan current source")
    parser.add_argument("--strict", action="store_true", help="treat scan drift as failure")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable summary")
    args = parser.parse_args()

    data = load_cases()
    cases = data["cases"]
    seen: set[str] = set()
    problems: list[str] = []
    for case in cases:
        case_id = case.get("id", "<no id>")
        if case_id in seen:
            fail(f"duplicate case id: {case_id}")
        seen.add(case_id)
        check_required(case)
        for side, raw_path, line in iter_anchors(case):
            problems.extend(check_anchor(case_id, side, raw_path, line))
    if problems:
        for problem in problems:
            print(f"check_p0_cases: {problem}", file=sys.stderr)
        raise SystemExit(1)

    summary = {
        "cases": len(cases),
        "by_group": {g: sum(1 for c in cases if c["group"] == g) for g in sorted(ALLOWED_GROUPS)},
        "by_classification": {},
        "anchors": "ok",
    }
    for case in cases:
        key = case["classification"]
        summary["by_classification"][key] = summary["by_classification"].get(key, 0) + 1

    errors: list[str] = []
    warnings: list[str] = []
    if args.scan_events:
        errors, warnings = scan_events(cases)
        summary["event_scan"] = {"errors": len(errors), "warnings": len(warnings)}

    if args.json:
        print(json.dumps({"summary": summary, "errors": errors, "warnings": warnings}, indent=2))
    else:
        groups = ", ".join(f"{k}={v}" for k, v in summary["by_group"].items())
        classes = ", ".join(f"{k}={v}" for k, v in sorted(summary["by_classification"].items()))
        print(f"check_p0_cases: OK — {len(cases)} cases ({groups}); {classes}")
        for warning in warnings:
            print(f"check_p0_cases: WARN — {warning}")
        for error in errors:
            print(f"check_p0_cases: ERROR — {error}")

    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
