#!/usr/bin/env python3
"""Generate and check the tracked aden_tools MCP surface inventory.

The artifact ``go_hive/docs/integration-surface.json`` lists every function
registered through ``@mcp.tool`` under ``tools/src/aden_tools`` with a stable
``<repo-relative-path>:<decorator-line>`` anchor. It is the machine-checked
source for the integration tool count used by ``integration-coverage.json`` and
the package-parity docs.

Usage:
  uv run --no-project python3 go_hive/scripts/gen_integration_surface.py
  uv run --no-project python3 go_hive/scripts/gen_integration_surface.py --check
  uv run --no-project python3 go_hive/scripts/gen_integration_surface.py --summary

``--check`` exits non-zero on stale bytes, a missing anchor, a decorator that
cannot be resolved to a function definition, or a duplicate effective name.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from integration_surface_lib import (  # noqa: E402
    ARTIFACT_REL,
    REPO_ROOT,
    artifact_problems,
    build_artifact,
    check_payload,
    dumps,
    summary_line,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the tracked artifact")
    parser.add_argument("--summary", action="store_true", help="print the computed summary as JSON and exit")
    args = parser.parse_args()

    if args.summary:
        payload = build_artifact()
        summary = {"counts": payload["counts"], "checks": payload["checks"], "digest": payload["digest"]}
        print(json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True))
        return 0 if not check_payload(payload) else 1

    if args.check:
        payload, problems = artifact_problems(REPO_ROOT)
        if problems:
            print("integration-surface: DRIFT")
            for problem in problems:
                print(f"  - {problem}")
            print(f"  measured: {summary_line(payload)}")
            print("Run: uv run --no-project python3 go_hive/scripts/gen_integration_surface.py")
            return 1
        print(f"integration-surface: OK {summary_line(payload)}")
        return 0

    payload = build_artifact()
    problems = check_payload(payload)
    if problems:
        print("integration-surface: REFUSED")
        for problem in problems:
            print(f"  - {problem}")
        print(f"  measured: {summary_line(payload)}")
        return 1

    output = REPO_ROOT / ARTIFACT_REL
    output.write_text(dumps(payload), encoding="utf-8")
    print(f"integration-surface: wrote {ARTIFACT_REL.as_posix()} {summary_line(payload)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
