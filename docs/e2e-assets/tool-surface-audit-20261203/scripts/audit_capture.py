#!/usr/bin/env python3
"""Capture the model-visible session tool catalogue from one runtime.

Method (same harness as the tool-contract / tool-output lanes):
  * a scripted fake OpenAI-compatible gateway records every request body;
  * a disposable HIVE_HOME points the runtime at that gateway;
  * POST /api/queen/queen_growth/session, then POST /api/sessions/<id>/chat;
  * the scripted model asks search_tools("inventory"), then loads *every*
    searchable name in one select: call, then stops.

The first request shows the eager surface; the request after the select call
shows the fully loaded session surface with real schemas for deferred tools.
No real model is called and no repository/state is touched outside the
disposable home.

Usage:
  python3 audit_capture.py --side python \
      --binary /Users/mac/hive/.venv/bin/hive \
      --pythonpath <repo>/core:<repo>/tools/src \
      --out raw --scratch /path/to/scratch/python
  python3 audit_capture.py --side go --binary <repo>/go_hive/go-hive/dist/hive \
      --out raw --scratch /path/to/scratch/go
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

GATEWAY = Path(__file__).with_name("audit_gateway.py")


class CaptureError(RuntimeError):
    pass


RETRYABLE = (ConnectionResetError, ConnectionAbortedError, TimeoutError, urllib.error.URLError)


def http(method: str, url: str, body: dict | None = None, timeout: float = 120.0, attempts: int = 3) -> tuple[int, str]:
    data = json.dumps(body).encode() if body is not None else None
    last: BaseException | None = None
    for attempt in range(attempts):
        request = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")
        except RETRYABLE as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    raise CaptureError(f"{method} {url} failed after {attempts} attempts: {last}")


def free_port(start: int = 19100, end: int = 19200) -> int:
    for port in range(start, end):
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            continue
        finally:
            sock.close()
        return port
    raise SystemExit(f"no free port in {start}-{end - 1}")


def prepare_home(home: Path, api_base: str) -> None:
    if home.exists():
        shutil.rmtree(home)
    (home / "secrets").mkdir(parents=True)
    key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    (home / "secrets" / "credential_key").write_text(key, encoding="utf-8")
    (home / "configuration.json").write_text(
        json.dumps(
            {
                "llm": {
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "api_base": api_base,
                    "api_key": "audit-fake",
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def wait_health(port: int, proc: subprocess.Popen, timeout: float = 180.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise CaptureError(f"server exited early rc={proc.returncode}")
        try:
            code, _ = http("GET", f"http://127.0.0.1:{port}/api/health", timeout=2, attempts=1)
            if code in (200, 204):
                return
        except (CaptureError, OSError):
            pass
        time.sleep(0.5)
    raise CaptureError(f"health never came up on {port}")


def read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def wait_rows(path: Path, count: int, proc: subprocess.Popen, timeout: float = 600.0) -> list[dict]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise CaptureError(f"server exited early rc={proc.returncode}")
        rows = read_rows(path)
        if len(rows) >= count:
            return rows
        time.sleep(0.5)
    raise CaptureError(f"only {len(read_rows(path))} gateway request(s), want {count}")


def stop(proc: subprocess.Popen | None, handle=None) -> None:
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    if handle is not None:
        handle.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", required=True, choices=["python", "go"])
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--pythonpath", default="")
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    args.scratch.mkdir(parents=True, exist_ok=True)
    gateway_log = args.scratch / f"{args.side}-gateway.jsonl"
    gateway_log.unlink(missing_ok=True)
    server_log_path = args.scratch / f"{args.side}-serve.log"

    gateway_port = free_port()
    script = [
        {"tool": "search_tools", "arguments": {"query": "inventory"}},
        {"tool": "search_tools", "arguments": {"query": {"$inventory": "select"}}},
        {"text": "done"},
    ]
    script_path = args.scratch / f"{args.side}-script.json"
    script_path.write_text(json.dumps(script), encoding="utf-8")

    home = args.scratch / "home"
    prepare_home(home, f"http://127.0.0.1:{gateway_port}/v1")
    gateway = subprocess.Popen(
        [sys.executable, str(GATEWAY), "--port", str(gateway_port), "--log", str(gateway_log), "--script", str(script_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    server = None
    server_handle = None
    port = 0
    try:
        env = dict(os.environ)
        env["HIVE_HOME"] = str(home)
        env["HIVE_CREDENTIAL_KEY"] = (home / "secrets/credential_key").read_text(encoding="utf-8").strip()
        env["OPENAI_API_KEY"] = "audit-fake"
        env["HIVE_MICROCOMPACT_KEEP_RECENT"] = "1000"
        env.pop("HIVE_TOOL_SURFACE", None)
        if args.pythonpath:
            env["PYTHONPATH"] = args.pythonpath
        port = free_port(gateway_port + 1)
        server_handle = open(server_log_path, "w", encoding="utf-8")
        server = subprocess.Popen(
            [str(args.binary), "serve", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(args.scratch),
            env=env,
            stdout=server_handle,
            stderr=subprocess.STDOUT,
        )
        wait_health(port, server)
        base = f"http://127.0.0.1:{port}"

        catalogue_code, catalogue_text = http("GET", f"{base}/api/queen/queen_growth/tools", timeout=60)
        if catalogue_code != 200:
            raise CaptureError(f"catalogue endpoint {catalogue_code}: {catalogue_text[:400]}")
        catalogue = json.loads(catalogue_text)

        code, text = http("POST", f"{base}/api/queen/queen_growth/session", {}, timeout=120)
        if code != 200:
            raise CaptureError(f"session create {code}: {text[:600]}")
        session_id = json.loads(text).get("session_id") or ""
        if not session_id:
            raise CaptureError(f"session create returned no id: {text[:600]}")
        code, text = http(
            "POST",
            f"{base}/api/sessions/{session_id}/chat",
            {"message": "tool surface audit: inventory then load all searchable tools"},
            timeout=900,
            attempts=1,
        )
        if code != 200:
            raise CaptureError(f"chat {code}: {text[:800]}")
        rows = wait_rows(gateway_log, 3, server, timeout=600)

        inventory = None
        for row in rows:
            if row["index"] < 1:
                continue
            for result in row.get("tool_results") or []:
                content = result.get("content")
                if isinstance(content, dict) and isinstance(content.get("searchable"), list):
                    inventory = content
                    break
            if inventory is not None:
                break
        if inventory is None:
            raise CaptureError("search_tools inventory result not found in gateway history")

        initial = rows[0]
        loaded = None
        for row in rows:
            names = [((t.get("function") or {}).get("name")) for t in row.get("tools") or []]
            if len(names) > len(inventory["searchable"]):
                loaded = row
        if loaded is None:
            loaded = rows[-1]

        payload = {
            "side": args.side,
            "label": args.label,
            "binary": str(args.binary),
            "binary_sha256_16": hashlib.sha256(args.binary.read_bytes()).hexdigest()[:16],
            "session_id": session_id,
            "server_port": port,
            "gateway_port": gateway_port,
            "initial_tools": initial.get("tools") or [],
            "loaded_tools": loaded.get("tools") or [],
            "initial_searchable_reminder": initial.get("searchable_reminder") or [],
            "loaded_searchable_reminder": loaded.get("searchable_reminder") or [],
            "inventory": inventory,
            "loaded_request_index": loaded["index"],
            "request_counts": [{"index": row["index"], "tool_count": row["tool_count"]} for row in rows],
            "catalogue": catalogue,
            "created_home": str(home),
        }
        out_path = args.out / f"{args.side}-session.json"
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(
            f"wrote {out_path}: initial {len(payload['initial_tools'])}, loaded {len(payload['loaded_tools'])}, "
            f"searchable {len(inventory['searchable'])}, disabled {len(inventory.get('disabled') or [])}, "
            f"unavailable {len(inventory.get('unavailable') or [])}"
        )
        return 0
    finally:
        stop(server, server_handle)
        stop(gateway, None)


if __name__ == "__main__":
    raise SystemExit(main())
