#!/usr/bin/env python3
"""Summarize the before/after UI-residual evidence.

Before counts come from the prior real-LLM E2E directory
(ui-llm-e2e-20261203), after counts from the raw Orca console/network
captures in this directory. Run from the repository root:

    uv run --no-project python go_hive/docs/e2e-assets/ui-residual-20261203/collect_counts.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "ui-llm-e2e-20261203"


def load_entries(name: str) -> list[dict]:
    data = json.loads((HERE / name).read_text())
    return data["result"]["entries"]


def summarize_console(entries: list[dict]) -> dict:
    return {
        "entries": len(entries),
        "levels": dict(Counter(e.get("level") for e in entries)),
        "errors": sum(e.get("level") == "error" for e in entries),
        "warnings": sum(e.get("level") == "warning" for e in entries),
        "queen_dm_logs": sum("[queen-dm" in str(e.get("text", "")) for e in entries),
    }


def summarize_network(entries: list[dict]) -> dict:
    tasks = [e for e in entries if e.get("url", "").endswith("/tasks")]
    task_404 = [e for e in tasks if e.get("status") == 404]
    timestamps = [e.get("timestamp") for e in tasks if isinstance(e.get("timestamp"), int)]
    gaps_ms = [b - a for a, b in zip(timestamps, timestamps[1:])]
    by_session: Counter[str] = Counter()
    for e in task_404:
        session_id = e.get("url", "").rsplit("/", 2)[-2]
        by_session[session_id] += 1
    return {
        "entries": len(entries),
        "status_counts": {str(k): v for k, v in Counter(e.get("status") for e in entries).items()},
        "errors_404": sum(e.get("status") == 404 for e in entries),
        "task_requests": len(tasks),
        "task_404": len(task_404),
        "task_404_by_session": dict(by_session),
        "task_request_count": len(timestamps),
        "task_request_gaps": {
            "min_ms": min(gaps_ms) if gaps_ms else None,
            "max_ms": max(gaps_ms) if gaps_ms else None,
            "under_3100ms": sum(g < 3100 for g in gaps_ms),
        },
    }


def main() -> None:
    prior_console = summarize_console(
        json.loads((PRIOR / "console.json").read_text())["result"]["entries"]
    )
    prior_network = summarize_network(
        json.loads((PRIOR / "network.json").read_text())["result"]["entries"]
    )

    after = {}
    for label, console_name, network_name in [
        ("idle_1440", "console-1440-idle.json", "network-1440-idle.json"),
        (
            "action_plan_open_1440",
            "console-1440-action-plan.json",
            "network-1440-action-plan.json",
        ),
        ("narrow_390", "console-390.json", "network-390.json"),
    ]:
        after[label] = {
            "console": summarize_console(load_entries(console_name)),
            "network": summarize_network(load_entries(network_name)),
        }

    out = {
        "prior_run": {
            "source": str(PRIOR),
            "console": prior_console,
            "network": prior_network,
        },
        "after": after,
        "delta": {
            "console_entries": after["idle_1440"]["console"]["entries"]
            - prior_console["entries"],
            "network_404": after["idle_1440"]["network"]["errors_404"]
            - prior_network["errors_404"],
            "task_requests": after["idle_1440"]["network"]["task_requests"]
            - prior_network["task_requests"],
            "note": (
                "After counts are for one fresh page load plus 10s idle. The "
                "remaining task requests are one-shot empty-state probes (page "
                "load auto-open check, then Action Plan mount), not a poll: see "
                "task_request_gaps_ms >= 60000 for action_plan_open_1440."
            ),
        },
    }
    (HERE / "counts.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
