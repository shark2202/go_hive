#!/usr/bin/env python3
"""Generate and check the bounded integration runtime-parity report.

Seven provider actions are dual-run against one loopback fixture server per side:
the Python reference tool and the Go implementation. The report records
observable method/path/query/body/headers plus result/error/status per case.

Artifacts:
  go_hive/docs/reports/integration-runtime-parity-20261130.json
  go_hive/docs/reports/integration-runtime-parity-20261130.md

Usage:
  uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py
  uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py --check
  uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py --summary

``--check`` rebuilds the Go probe, reruns all seven cases and exits non-zero on
drift, a stale artifact, an unclassified/duplicate case, a blocked case, or a
case that has no runtime evidence. No real credential or external network is
used.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from integration_runtime_parity_lib import (  # noqa: E402
    REPORT_JSON_REL,
    REPORT_MD_REL,
    REPO_ROOT,
    ParityError,
    artifact_problems,
    build_artifact,
    check_payload,
    dumps,
    render_report,
    summary_line,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="rerun and compare with the tracked artifacts")
    parser.add_argument("--summary", action="store_true", help="print counts as JSON and exit")
    args = parser.parse_args()

    try:
        if args.summary:
            payload = build_artifact()
            problems = check_payload(payload)
            print(
                json.dumps(
                    {
                        "counts": payload["counts"],
                        "checks": payload["checks"],
                        "outside_slice": payload["outside_slice"],
                    },
                    ensure_ascii=False,
                    indent=1,
                    sort_keys=True,
                )
            )
            return 0 if not problems else 1

        if args.check:
            payload, problems = artifact_problems(REPO_ROOT)
            if problems:
                print("integration-runtime-parity: DRIFT")
                for problem in problems:
                    print(f"  - {problem}")
                print(f"  measured: {summary_line(payload)}")
                print(
                    "Run: uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py"
                )
                return 1
            print(f"integration-runtime-parity: OK {summary_line(payload)}")
            return 0

        payload = build_artifact()
        problems = check_payload(payload)
        if problems:
            print("integration-runtime-parity: REFUSED")
            for problem in problems:
                print(f"  - {problem}")
            print(f"  measured: {summary_line(payload)}")
            return 1

        (REPO_ROOT / REPORT_JSON_REL).parent.mkdir(parents=True, exist_ok=True)
        (REPO_ROOT / REPORT_JSON_REL).write_text(dumps(payload), encoding="utf-8")
        (REPO_ROOT / REPORT_MD_REL).write_text(render_report(payload), encoding="utf-8")
        print(
            "integration-runtime-parity: wrote "
            f"{REPORT_JSON_REL.as_posix()} and {REPORT_MD_REL.as_posix()} {summary_line(payload)}"
        )
        return 0
    except ParityError as exc:
        print(f"integration-runtime-parity: FAILED\n  - {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
