#!/usr/bin/env python3
"""Build a route-level coverage ledger for the read-parity matrix.

Consumes the machine-readable output of ``api_parity.py --matrix-json`` and the
Python route contract, then classifies every contract route:

  * ``probed_pass`` — at least one PASS probe reached the route;
  * ``probed_with_registered_gap`` — a PASS probe exists, but another probe on
    the same path shape is a measured gap (reported separately, never PASS);
  * ``registered_gap`` — only measured-gap probes reached the shape;
  * ``verified_equal_not_counted`` — a previously registered gap measured equal
    (kept out of PASS by policy);
  * ``unprobed_non_get`` — not a read route; the side-effect-free read matrix
    deliberately does not call it (writes are covered by api_write_matrix.py);
  * ``unprobed_read`` — a GET shape with no probe; this is an error.

The ledger is evidence, not a gate: it does not change api_parity.py results.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


def normalized_route(route: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", (route or "").split("?", 1)[0])


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_ledger(matrix: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    pass_routes: dict[str, list[str]] = defaultdict(list)
    fail_routes: dict[str, list[str]] = defaultdict(list)
    for result in matrix.get("results", []):
        route = normalized_route(str(result.get("route") or result.get("path") or ""))
        target = pass_routes if result.get("verdict") == "PASS" else fail_routes
        target[route].append(str(result.get("name") or ""))

    gaps: dict[str, dict[str, Any]] = {}
    for gap in matrix.get("read_gaps", []):
        gaps[normalized_route(str(gap.get("route") or gap.get("path") or ""))] = gap
    closed: dict[str, dict[str, Any]] = {}
    for gap in matrix.get("closed_read_gaps", []):
        closed[normalized_route(str(gap.get("route") or gap.get("path") or ""))] = gap

    rows: list[dict[str, Any]] = []
    for route in contract.get("python", {}).get("routes", []):
        method = str(route.get("method") or "")
        shape = normalized_route(str(route.get("path_shape") or route.get("path") or ""))
        probes = sorted(set(pass_routes.get(shape, [])))
        failed = sorted(set(fail_routes.get(shape, [])))
        gap = gaps.get(shape)
        equal = closed.get(shape)
        if method != "GET":
            status = "unprobed_non_get"
            reason = (
                "non-GET route: the read matrix is side-effect-free and does not mutate state; "
                "write/state coverage is owned by api_write_matrix.py"
            )
        elif gap is not None and probes:
            status = "probed_with_registered_gap"
            reason = f"measured read gap: {gap.get('observed', '')}"
        elif gap is not None:
            status = "registered_gap"
            reason = f"measured read gap: {gap.get('observed', '')}"
        elif equal is not None:
            status = "verified_equal_not_counted"
            reason = "previously registered gap measured equal this run; not counted as PASS by policy"
        elif probes:
            status = "probed_pass"
            reason = ""
        else:
            status = "unprobed_read"
            reason = "GET route has no probe; add one or register a precise unsupported reason"
        rows.append(
            {
                "method": method,
                "path_shape": shape,
                "handler": route.get("handler", ""),
                "source": route.get("source", ""),
                "status": status,
                "pass_probes": probes,
                "failed_probes": failed,
                "gap": gap,
                "closed_gap": equal,
                "reason": reason,
            }
        )

    by_status = Counter(row["status"] for row in rows)
    by_method = Counter(row["method"] for row in rows)
    get_rows = [row for row in rows if row["method"] == "GET"]
    return {
        "generated_from": {
            "matrix_generated_at": matrix.get("generated_at"),
            "matrix_commit": matrix.get("commit"),
            "matrix_branch": matrix.get("branch"),
        },
        "totals": {
            "contract_routes": len(rows),
            "by_method": dict(sorted(by_method.items())),
            "by_status": dict(sorted(by_status.items())),
            "get_routes": len(get_rows),
            "get_routes_probed": sum(1 for row in get_rows if row["status"] != "unprobed_read"),
            "get_routes_unprobed": sum(1 for row in get_rows if row["status"] == "unprobed_read"),
            "probes_passed": matrix.get("totals", {}).get("passed"),
            "probes_failed": matrix.get("totals", {}).get("failed"),
        },
        "routes": rows,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", required=True, help="api_parity.py --matrix-json output")
    parser.add_argument(
        "--contract",
        default=str(REPO_ROOT / "go_hive" / "contracts" / "api-routes.json"),
        help="Python route contract",
    )
    parser.add_argument("--out", required=True, help="Coverage ledger output path")
    args = parser.parse_args(argv)

    matrix = load_json(Path(args.matrix).expanduser())
    contract = load_json(Path(args.contract).expanduser())
    ledger = build_ledger(matrix, contract)
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    totals = ledger["totals"]
    print(
        f"coverage: {totals['contract_routes']} contract routes; "
        f"GET probed {totals['get_routes_probed']}/{totals['get_routes']}; "
        f"statuses={totals['by_status']}"
    )
    return 0 if totals["get_routes_unprobed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
