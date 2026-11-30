#!/usr/bin/env python3
"""Generate and check the bounded integration contract parity matrix.

Artifacts:
  go_hive/docs/integration-contract-parity.json
  go_hive/docs/integration-contract-parity.md

The matrix covers the 865 provider tools in
``go_hive/docs/integration-surface.json`` (sentinel excluded) and compares the
published contract fields of each Python ``@mcp.tool`` function with the Go
catalog action of the same name. ``runtime_behavior`` stays ``not_computed``.

The Go side is dumped with ``go test -overlay``: a temporary test file is
mapped into ``internal/tools/integrations`` and calls every zero-argument
registry constructor. Nothing is written into the checkout.

Usage:
  uv run --no-project python3 go_hive/scripts/gen_integration_contract_parity.py
  uv run --no-project python3 go_hive/scripts/gen_integration_contract_parity.py --check
  uv run --no-project python3 go_hive/scripts/gen_integration_contract_parity.py --summary

``--check`` exits non-zero on stale artifacts or any invariant failure,
including an unclassified row, a count mismatch, a missing/duplicate provider,
a broken Python anchor, conflicting Go action metadata, or a non-zero
``go_missing`` count.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from integration_contract_parity_lib import (  # noqa: E402
    ARTIFACT_REL,
    REPORT_REL,
    REPO_ROOT,
    ContractError,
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

    try:
        if args.summary:
            payload = build_artifact()
            print(
                json.dumps(
                    {
                        "counts": payload["counts"],
                        "checks": payload["checks"],
                        "digest": payload["digest"],
                    },
                    ensure_ascii=False,
                    indent=1,
                    sort_keys=True,
                )
            )
            return 0 if not check_payload(payload) else 1

        if args.check:
            payload, problems = artifact_problems(REPO_ROOT)
            if problems:
                print("integration-contract-parity: DRIFT")
                for problem in problems:
                    print(f"  - {problem}")
                print(f"  measured: {summary_line(payload)}")
                print("Run: uv run --no-project python3 go_hive/scripts/gen_integration_contract_parity.py")
                return 1
            print(f"integration-contract-parity: OK {summary_line(payload)}")
            return 0

        payload = build_artifact()
        problems = check_payload(payload)
        if problems:
            print("integration-contract-parity: REFUSED")
            for problem in problems:
                print(f"  - {problem}")
            print(f"  measured: {summary_line(payload)}")
            return 1

        (REPO_ROOT / ARTIFACT_REL).write_text(dumps(payload), encoding="utf-8")
        (REPO_ROOT / REPORT_REL).write_text(render_report(payload), encoding="utf-8")
        print(
            "integration-contract-parity: wrote "
            f"{ARTIFACT_REL.as_posix()} and {REPORT_REL.as_posix()} {summary_line(payload)}"
        )
        return 0
    except ContractError as exc:
        print(f"integration-contract-parity: FAILED\n  - {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
