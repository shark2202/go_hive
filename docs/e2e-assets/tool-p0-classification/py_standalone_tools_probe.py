#!/usr/bin/env python3
"""Capture the six Python 1.0.15 standalone tool definitions (lane-tools-p0).

These are the non-lifecycle Python-only / live-uncaptured names:

    ask_user, collect_result, suggest_colony, credentials,
    sentinel_setup, search_tools

They are synthetic / CLI-style tools built by the Python agent loop rather than
registered MCP tools, so the freeze contract captured them from the request
layer. This probe rebuilds them from the current Python checkout, projects them
through the real request formatter, and compares the result with the Go default
flat-surface manifest (``internal/cli/tool_surface_flat.json``). With
``--check`` a mismatch exits non-zero; without it the capture is written next to
this script.

Run (repo venv, no network):

    /Users/mac/hive/.venv/bin/python \
      go_hive/docs/e2e-assets/tool-p0-classification/py_standalone_tools_probe.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_REPO = HERE.parents[3]  # go_hive/docs/e2e-assets/tool-p0-classification -> repo root
GO_MANIFEST = pathlib.Path("go_hive/go-hive/internal/cli/tool_surface_flat.json")

TOOL_NAMES = [
    "ask_user",
    "collect_result",
    "credentials",
    "search_tools",
    "sentinel_setup",
    "suggest_colony",
]


def normalize(value):
    """Strip pydantic titles and compare 25.0 with 25 (freeze §14.1)."""
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items() if key != "title"}
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def build_python_tools(repo: pathlib.Path) -> dict[str, dict]:
    # The probe only needs the request formatter; keep LiteLLM from fetching
    # its remote cost map (the check must work offline).
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    sys.path.insert(0, str(repo / "core"))
    from framework.agent_loop.internals.credential_tool import build_credentials_tool
    from framework.agent_loop.internals.sentinel_tool import build_sentinel_setup_tool
    from framework.agent_loop.internals.synthetic_tools import (
        build_ask_user_tool,
        build_collect_result_tool,
        build_suggest_colony_tool,
    )
    from framework.llm.litellm import LiteLLMProvider
    from framework.tools.tool_tiers import build_search_tools

    class _UnusedProvider:
        pass

    builders = {
        "ask_user": build_ask_user_tool,
        "collect_result": build_collect_result_tool,
        "credentials": build_credentials_tool,
        "search_tools": lambda: build_search_tools(_UnusedProvider())[0],
        "sentinel_setup": build_sentinel_setup_tool,
        "suggest_colony": build_suggest_colony_tool,
    }
    out: dict[str, dict] = {}
    for name in TOOL_NAMES:
        tool = builders[name]()
        projected = LiteLLMProvider._tool_to_openai_format(None, tool)
        out[name] = {
            "description": projected["function"]["description"],
            "parameters": projected["function"]["parameters"],
            "source": f"python:{tool.name}:request_layer",
        }
    return out


def compare(python_tools: dict[str, dict], manifest: dict) -> dict:
    go_tools = {tool["name"]: tool for tool in manifest["tools"]}
    result = {}
    for name in TOOL_NAMES:
        go_tool = go_tools.get(name)
        py_tool = python_tools[name]
        result[name] = {
            "in_go_flat_surface": go_tool is not None,
            "description_equal": bool(go_tool)
            and py_tool["description"] == go_tool["description"],
            "schema_equal": bool(go_tool)
            and normalize(py_tool["parameters"]) == normalize(go_tool["input_schema"]),
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=pathlib.Path, default=DEFAULT_REPO)
    parser.add_argument("--out", type=pathlib.Path, default=HERE)
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write the capture; exit 1 unless every definition matches the Go manifest",
    )
    args = parser.parse_args()
    repo = args.repo.resolve()
    manifest = json.loads((repo / GO_MANIFEST).read_text(encoding="utf-8"))
    python_tools = build_python_tools(repo)
    comparison = compare(python_tools, manifest)

    failures = [
        name
        for name, row in comparison.items()
        if not (row["in_go_flat_surface"] and row["description_equal"] and row["schema_equal"])
    ]
    if failures:
        for name in failures:
            print(f"MISMATCH: {name}: {comparison[name]}", file=sys.stderr)
        return 1
    print(f"OK: {len(TOOL_NAMES)} Python standalone tools match the Go flat surface")

    if args.check:
        return 0
    payload = {
        "captured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": str(repo),
        "python_version": _python_version(repo),
        "go_manifest": str(GO_MANIFEST),
        "comparison": comparison,
        "tools": python_tools,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "python-standalone-tools.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {target}")
    return 0


def _python_version(repo: pathlib.Path) -> str | None:
    try:
        import re

        text = (repo / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
        return match.group(1) if match else None
    except OSError:
        return None


if __name__ == "__main__":
    sys.exit(main())
