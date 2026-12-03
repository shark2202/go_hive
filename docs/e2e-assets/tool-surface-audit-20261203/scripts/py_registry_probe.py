#!/usr/bin/env python3
"""Dump the Python Tool-object contracts that the session request does not carry.

The live request/tier capture covers everything the model can call in a default
queen_growth DM: eager tools, the searchable tier, disabled/unavailable names.
Two reference groups are not in that surface:

  * lifecycle Tool objects (Tool Library rows render name+description only,
    but the registered Tool is the contract Go mirrors);
  * reflection side-agent tools (never part of the queen session).

No server and no model are involved: a recording registry and a mock session
capture the definitions. `task_create` is omitted because the live request
already captured its pivot overlay.

Usage:
    PYTHONPATH=<repo>/core:<repo>/tools/src python3 py_registry_probe.py --out out.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


class RecordingRegistry:
    def __init__(self) -> None:
        self.tools = {}

    def register(self, name, tool, handler):
        self.tools[name] = tool


class MockSession:
    colony_runtime = None
    event_bus = None


def dump_lifecycle() -> dict:
    from framework.tools.queen_lifecycle_tools import register_queen_lifecycle_tools

    registry = RecordingRegistry()
    register_queen_lifecycle_tools(registry, session=MockSession(), session_id="audit")
    return {
        name: {
            "description": tool.description or "",
            "parameters": tool.parameters,
        }
        for name, tool in sorted(registry.tools.items())
    }


def dump_reflection() -> dict:
    from framework.agents.queen.reflection_agent import _REFLECTION_TOOLS

    return {
        tool.name: {
            "description": tool.description or "",
            "parameters": tool.parameters,
        }
        for tool in sorted(_REFLECTION_TOOLS, key=lambda item: item.name)
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    payload = {
        "lifecycle": dump_lifecycle(),
        "reflection": dump_reflection(),
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out}: lifecycle {len(payload['lifecycle'])}, reflection {len(payload['reflection'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
