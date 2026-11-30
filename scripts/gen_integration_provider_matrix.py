#!/usr/bin/env python3
"""Generate and check the static provider-to-Go presence matrix.

Artifacts:
  go_hive/docs/integration-provider-matrix.json
  go_hive/docs/integration-provider-matrix.md

The matrix covers the 865 provider tools enumerated in
``go_hive/docs/integration-surface.json`` (the manifest sentinel is excluded)
and records, per tool, either a production Go anchor or an explicit
``go_missing`` / ``out_of_scope`` status with a reason. It is a static
name-presence inventory, not a behavior-parity claim.

Usage:
  uv run --no-project python3 go_hive/scripts/gen_integration_provider_matrix.py
  uv run --no-project python3 go_hive/scripts/gen_integration_provider_matrix.py --check
  uv run --no-project python3 go_hive/scripts/gen_integration_provider_matrix.py --summary

``--check`` exits non-zero on stale artifacts, a count mismatch, a missing or
duplicate provider, or an anchor that no longer resolves to the exact name.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from integration_provider_matrix_lib import (  # noqa: E402
    ARTIFACT_REL,
    REPORT_REL,
    REPO_ROOT,
    artifact_problems,
    build_artifact,
    check_payload,
    dumps,
    render_report,
    summary_line,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the tracked artifacts")
    parser.add_argument("--summary", action="store_true", help="print counts/checks as JSON and exit")
    args = parser.parse_args()

    if args.summary:
        payload = build_artifact()
        print(
            json.dumps(
                {"counts": payload["counts"], "checks": payload["checks"], "digest": payload["digest"]},
                ensure_ascii=False,
                indent=1,
                sort_keys=True,
            )
        )
        return 0 if not check_payload(payload) else 1

    if args.check:
        payload, problems = artifact_problems(REPO_ROOT)
        if problems:
            print("integration-provider-matrix: DRIFT")
            for problem in problems:
                print(f"  - {problem}")
            print(f"  measured: {summary_line(payload)}")
            print("Run: uv run --no-project python3 go_hive/scripts/gen_integration_provider_matrix.py")
            return 1
        print(f"integration-provider-matrix: OK {summary_line(payload)}")
        return 0

    payload = build_artifact()
    problems = check_payload(payload)
    if problems:
        print("integration-provider-matrix: REFUSED")
        for problem in problems:
            print(f"  - {problem}")
        print(f"  measured: {summary_line(payload)}")
        return 1

    (REPO_ROOT / ARTIFACT_REL).write_text(dumps(payload), encoding="utf-8")
    (REPO_ROOT / REPORT_REL).write_text(render_report(payload), encoding="utf-8")
    print(
        "integration-provider-matrix: wrote "
        f"{ARTIFACT_REL.as_posix()} and {REPORT_REL.as_posix()} {summary_line(payload)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
