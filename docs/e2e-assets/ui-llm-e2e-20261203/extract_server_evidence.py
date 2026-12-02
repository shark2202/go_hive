#!/usr/bin/env python3
"""Extract model/tool/worker evidence from a Hive HIVE_HOME after a UI run.

Reads only the isolated run home; writes server-events.json next to this file.
No credentials are read: configuration.json is not opened, and events contain
only model ids, token counts, tool names, and worker results.

Usage:
  HIVE_HOME=<run home> uv run --no-project python extract_server_evidence.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

OUT = Path(__file__).resolve().parent
HOME = Path(os.environ["HIVE_HOME"])

DM_SESSION = "session_20261203_004957_1327865f"
COLONY = "ui_llm_e2e"
COLONY_SESSION = "session_20261203_005330_17bf79c2"
WORKER_ID = "worker_1"

KEEP = {
    "llm_turn_complete",
    "client_output_delta",
    "client_input_received",
    "client_input_committed",
    "tool_call_started",
    "tool_call_completed",
    "execution_started",
    "execution_completed",
    "subagent_report",
    "task_created",
    "task_updated",
    "session_title_updated",
    "colony_fork_marker",
}


def read_events(path: Path) -> list[dict]:
    events = []
    if not path.is_file():
        return events
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") not in KEEP:
            continue
        data = event.get("data") or {}
        kept = {
            key: data[key]
            for key in (
                "model",
                "input_tokens",
                "output_tokens",
                "stop_reason",
                "content",
                "tool_name",
                "worker_id",
                "task",
                "status",
                "duration_seconds",
                "phase",
                "title",
                "colony_id",
            )
            if key in data
        }
        events.append(
            {
                "type": event.get("type"),
                "seq": event.get("seq"),
                "timestamp": event.get("timestamp"),
                "node_id": event.get("node_id"),
                "stream_id": event.get("stream_id"),
                "data": kept,
            }
        )
    return events


def main() -> int:
    dm_dir = HOME / "queens/queen_growth/sessions" / DM_SESSION
    colony_dir = (
        HOME / "colonies" / COLONY / "queens/queen_growth/sessions" / COLONY_SESSION
    )
    worker_dir = HOME / "colonies" / COLONY / "workers" / WORKER_ID

    payload = {
        "hive_home": str(HOME),
        "dm_session": {"id": DM_SESSION, "events": read_events(dm_dir / "events.jsonl")},
        "colony_session": {
            "id": COLONY_SESSION,
            "colony_id": COLONY,
            "events": read_events(colony_dir / "events.jsonl"),
            "tasks": json.loads((colony_dir / "tasks.json").read_text(encoding="utf-8"))
            if (colony_dir / "tasks.json").is_file()
            else None,
        },
        "worker": {
            "id": WORKER_ID,
            "state": json.loads((worker_dir / "state.json").read_text(encoding="utf-8"))
            if (worker_dir / "state.json").is_file()
            else None,
            "result": json.loads((worker_dir / "result.json").read_text(encoding="utf-8"))
            if (worker_dir / "result.json").is_file()
            else None,
            "report_event": json.loads(
                (worker_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()[0]
            )
            if (worker_dir / "events.jsonl").is_file()
            and (worker_dir / "events.jsonl").stat().st_size
            else None,
        },
    }
    OUT.joinpath("server-events.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        "dm events", len(payload["dm_session"]["events"]),
        "colony events", len(payload["colony_session"]["events"]),
        "worker status", (payload["worker"]["result"] or {}).get("status"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
