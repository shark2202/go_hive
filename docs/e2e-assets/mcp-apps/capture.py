#!/usr/bin/env python3
"""Capture the fixture server's frames into golden.json.

Sends the exact request sequence a spec-compliant host sends and records
every response, so go_hive's client behaviour can be compared against a
frozen transcript (run ``capture.py --check`` to diff).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIME = "text/html;profile=mcp-app"

REQUESTS = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25",
        "capabilities": {"extensions": {"io.modelcontextprotocol/ui": {"mimeTypes": [MIME]}}},
        "clientInfo": {"name": "hive-go", "version": "0.1.0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://weather/dashboard"}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_weather", "arguments": {"location": "SF"}}},
    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "refresh_weather", "arguments": {}}},
]


def capture() -> list[dict]:
    proc = subprocess.run(
        [sys.executable, str(HERE / "server.py")],
        input="".join(json.dumps(r) + "\n" for r in REQUESTS),
        capture_output=True, text=True, check=True,
    )
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def normalize(frames: list[dict]) -> list[dict]:
    # The fixture stamps a monotonically increasing call counter; pin it.
    out = []
    for frame in frames:
        clone = json.loads(json.dumps(frame))
        result = clone.get("result") or {}
        meta = result.get("_meta") if isinstance(result, dict) else None
        if isinstance(meta, dict) and "call" in meta:
            meta["call"] = "<n>"
        out.append(clone)
    return out


def main() -> int:
    golden = HERE / "golden.json"
    frames = normalize(capture())
    if "--check" in sys.argv:
        frozen = json.loads(golden.read_text())
        if frozen != frames:
            print("golden.json drift:\n" + json.dumps(frames, indent=1)[:2000])
            return 1
        print(f"golden.json matches ({len(frames)} frames)")
        return 0
    golden.write_text(json.dumps(frames, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {golden} ({len(frames)} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
