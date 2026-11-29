#!/usr/bin/env python3
"""Scan the ``tools/src/aden_tools`` FastMCP source surface.

This module is the single source of truth for the integration MCP tool count.
It parses Python source with :mod:`ast` (stdlib only), finds every function
decorated with ``@mcp.tool`` (with or without a call, and including a
``name=``/positional override), and records a stable ``<path>:<line>`` anchor
for each definition.

The generated artifact lives at ``go_hive/docs/integration-surface.json``.

Design rules:
  - No imports from the tool package itself; the scan is static and does not
    need ``fastmcp`` or any provider SDK installed.
  - No wall-clock timestamp and stable sort order, so ``--check`` is a byte
    comparison rather than a heuristic diff.
  - A decorator occurrence with no resolvable function definition, a duplicate
    effective tool name, or a stale anchor is a hard error.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = Path("tools/src/aden_tools")
ARTIFACT_REL = Path("go_hive/docs/integration-surface.json")
GENERATOR_REL = "go_hive/scripts/gen_integration_surface.py"
SENTINEL_NAME = "__aden_verified_manifest"


def _is_mcp_tool_decorator(node: ast.AST) -> bool:
    """True for ``@mcp.tool`` and ``@mcp.tool(...)``."""
    if isinstance(node, ast.Call):
        node = node.func
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "tool"
        and isinstance(node.value, ast.Name)
        and node.value.id == "mcp"
    )


def _literal_str(node: ast.AST) -> str | None:
    try:
        value = ast.literal_eval(node)
    except (ValueError, SyntaxError):
        return None
    return value if isinstance(value, str) else None


def _effective_name(dec: ast.AST, function_name: str) -> tuple[str, list[str]]:
    """Return (registered name, unresolved argument descriptions)."""
    if not isinstance(dec, ast.Call):
        return function_name, []
    unresolved: list[str] = []
    name = function_name
    positional = [_literal_str(arg) for arg in dec.args]
    strings = [value for value in positional if value]
    if strings:
        name = strings[0]
    for keyword in dec.keywords:
        if keyword.arg == "name":
            value = _literal_str(keyword.value)
            if value:
                name = value
            else:
                unresolved.append("name=")
        elif keyword.arg is None:
            unresolved.append("**kwargs")
    for index, value in enumerate(positional):
        if value is None:
            unresolved.append(f"args[{index}]")
    return name, unresolved


def _module_for(rel_to_source: Path) -> str:
    parts = rel_to_source.parts
    if parts[0] == "tools":
        return parts[1] if len(parts) >= 3 else "tools"
    return parts[0].removesuffix(".py") if len(parts) == 1 else parts[0]


def _line_starts_with_decorator(line: str) -> bool:
    stripped = line.lstrip()
    if not stripped.startswith("@mcp.tool"):
        return False
    rest = stripped[len("@mcp.tool") :]
    return rest == "" or rest[0] in " \t(#"


def collect(repo: Path = REPO_ROOT) -> dict:
    """Collect the full MCP surface, with anchors and integrity checks."""
    source_root = repo / SOURCE_ROOT
    if not source_root.is_dir():
        raise FileNotFoundError(f"source root not found: {source_root}")

    rows: list[dict] = []
    problems: list[str] = []
    decorator_lines: set[tuple[str, int]] = set()
    raw_decorator_lines: set[tuple[str, int]] = set()

    files = sorted(source_root.rglob("*.py"))
    for path in files:
        rel = path.relative_to(repo).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            problems.append(f"decode error: {rel}: {exc}")
            continue
        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if _line_starts_with_decorator(line):
                raw_decorator_lines.add((rel, lineno))
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            problems.append(f"parse error: {rel}:{exc.lineno}: {exc.msg}")
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not _is_mcp_tool_decorator(dec):
                    continue
                if not isinstance(dec, ast.Call):
                    anchor_line = getattr(dec, "lineno", node.lineno)
                else:
                    anchor_line = dec.lineno
                name, unresolved = _effective_name(dec, node.name)
                if unresolved:
                    problems.append(
                        f"unresolved decorator argument(s) at {rel}:{anchor_line}: "
                        + ", ".join(unresolved)
                    )
                row = {
                    "name": name,
                    "anchor": f"{rel}:{anchor_line}",
                    "module": _module_for(path.relative_to(source_root)),
                    "kind": "sentinel" if name == SENTINEL_NAME else "tool",
                }
                if name != node.name:
                    row["source_function"] = node.name
                rows.append(row)
                decorator_lines.add((rel, anchor_line))

    missing_anchors = sorted(f"{rel}:{line}" for rel, line in raw_decorator_lines - decorator_lines)
    orphan_ast = sorted(f"{rel}:{line}" for rel, line in decorator_lines - raw_decorator_lines)
    for anchor in orphan_ast:
        problems.append(f"decorator anchor has no matching @mcp.tool source line: {anchor}")

    # Validate every recorded anchor against the real file and line.
    invalid_anchors: list[str] = []
    for row in rows:
        rel, _, line_text = row["anchor"].rpartition(":")
        line_no = int(line_text)
        path = repo / rel
        try:
            anchor_line = path.read_text(encoding="utf-8").splitlines()[line_no - 1]
        except (OSError, IndexError):
            invalid_anchors.append(row["anchor"])
            continue
        if not _line_starts_with_decorator(anchor_line):
            invalid_anchors.append(row["anchor"])
    missing_anchors.extend(invalid_anchors)
    missing_anchors = sorted(set(missing_anchors))

    names = [row["name"] for row in rows]
    duplicate_names = sorted({name for name in names if names.count(name) > 1})
    rows.sort(key=lambda row: (row["name"], row["anchor"]))

    tool_dirs = sum(1 for entry in (source_root / "tools").iterdir() if entry.is_dir())
    counts = {
        "mcp_tool_definitions": len(rows),
        "provider_tools": sum(1 for row in rows if row["kind"] == "tool"),
        "sentinels": sum(1 for row in rows if row["kind"] == "sentinel"),
        "modules": len({row["module"] for row in rows}),
        "tool_dirs": tool_dirs,
        "source_files": len(files),
    }
    checks = {
        "decorator_occurrences": len(raw_decorator_lines),
        "ast_decorated_functions": len(rows),
        "anchors_ok": len(rows) - len(invalid_anchors),
        "missing_anchors": missing_anchors,
        "duplicate_names": duplicate_names,
        "anchor_format": "<repo-relative-path>:<decorator-line>",
    }
    digest_source = "".join(f"{row['name']}\t{row['anchor']}\n" for row in rows)
    digest = hashlib.sha256(digest_source.encode("utf-8")).hexdigest()

    return {
        "counts": counts,
        "checks": checks,
        "digest": digest,
        "problems": problems,
        "tools": rows,
    }


def build_artifact(repo: Path = REPO_ROOT) -> dict:
    """Build the deterministic JSON payload written to the tracked artifact."""
    data = collect(repo)
    return {
        "schema_version": 1,
        "generator": GENERATOR_REL,
        "source": {
            "root": SOURCE_ROOT.as_posix(),
            "glob": "**/*.py",
            "definition": "def/async def decorated with @mcp.tool; effective name from a positional or name= override",
        },
        "counts": data["counts"],
        "checks": data["checks"],
        "digest": data["digest"],
        "tools": data["tools"],
    }


def dumps(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def check_payload(payload: dict) -> list[str]:
    """Return integrity problems that are independent of the on-disk artifact."""
    problems: list[str] = []
    counts = payload["counts"]
    checks = payload["checks"]
    if counts["mcp_tool_definitions"] <= 0:
        problems.append("mcp_tool_definitions must be positive")
    if checks["decorator_occurrences"] != counts["mcp_tool_definitions"]:
        problems.append(
            "decorator occurrence count "
            f"{checks['decorator_occurrences']} != definitions {counts['mcp_tool_definitions']}"
        )
    if checks["ast_decorated_functions"] != counts["mcp_tool_definitions"]:
        problems.append("ast_decorated_functions does not match mcp_tool_definitions")
    if checks["missing_anchors"]:
        problems.append(f"missing anchors: {', '.join(checks['missing_anchors'])}")
    if checks["duplicate_names"]:
        problems.append(f"duplicate tool names: {', '.join(checks['duplicate_names'])}")
    if checks["anchors_ok"] != counts["mcp_tool_definitions"]:
        problems.append(
            f"anchors_ok {checks['anchors_ok']} != definitions {counts['mcp_tool_definitions']}"
        )
    return problems


def artifact_problems(repo: Path = REPO_ROOT) -> tuple[dict, list[str]]:
    """Compare the tracked artifact with a fresh scan."""
    payload = build_artifact(repo)
    problems = check_payload(payload)
    path = repo / ARTIFACT_REL
    if not path.exists():
        problems.append(f"artifact missing: {ARTIFACT_REL.as_posix()}")
    else:
        expected = dumps(payload)
        if path.read_text(encoding="utf-8") != expected:
            problems.append(f"artifact stale: {ARTIFACT_REL.as_posix()}")
    return payload, problems


def summary_line(payload: dict) -> str:
    counts = payload["counts"]
    checks = payload["checks"]
    return (
        f"tools={counts['mcp_tool_definitions']} "
        f"provider_tools={counts['provider_tools']} sentinels={counts['sentinels']} "
        f"anchors_ok={checks['anchors_ok']}/{counts['mcp_tool_definitions']} "
        f"missing_anchors={len(checks['missing_anchors'])} "
        f"duplicate_names={len(checks['duplicate_names'])} digest={payload['digest'][:12]}"
    )
