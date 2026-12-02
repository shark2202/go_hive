#!/usr/bin/env python3
"""SC-06 real API-level dual run: session meta / tasks / colony sidecars.

Unlike ``storage_sc04_06_run.sh`` (which drives the production writer/reader
functions in-process), this harness starts the two real servers -- Python
``hive serve`` and the Go ``hive serve`` binary -- sequentially against one
temporary ``HIVE_HOME`` and drives the same storage operations through the
HTTP API:

  1. Python server: create a DM session, title it, scaffold a colony, patch
     its tools.json, create a colony session, create a timer trigger, and seed
     a task list through the Python TaskStore (there is no task-create HTTP
     route on either side).
  2. Stop Python. Start Go on the same home. Go boot migrations run; the
     harness snapshots the post-boot state, reads every sidecar through the Go
     HTTP API, then writes: title rewrite, tools rewrite, a timer trigger, a
     second colony scaffold, and ``tasks/clear-completed``.
  3. Stop Go. Start Python again on the same home. Python boot migrations run;
     the harness reads the Go-written sidecars through the Python HTTP API,
     then unarchives the task and finalises the title.

Evidence is written under ``go_hive/docs/e2e-assets/storage-sc06-api/``:

  py-write.json / go-boot.json / go-write.json / py-boot.json / py-final.json
      sidecar inventories (JSON values + sha256 + SQLite schema/rows)
  api-*.json
      every HTTP response the harness consumed
  diff.json
      field-level diffs, API checks, transitions, SQLite diffs, verdict
  summary.json
      roll-up for the storage sweep
  commands.md
      every command and its exit status

The run is deliberately isolated from the GA tool migration (which rewrites
``tools.json`` from role defaults) by setting ``HIVE_APP_VERSION=99.0.0`` for
both servers; the repository's own tests use the same injection to pin a
sidecar version.  That migration is a separate startup behaviour, not an
SC-06 read/write semantic.

Stdlib only.  Never touches the real HIVE_HOME: the home is always a fresh
directory under ``--work``.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
GO_MODULE = REPO_ROOT / "go_hive" / "go-hive"
DEFAULT_OUT = REPO_ROOT / "go_hive" / "docs" / "e2e-assets" / "storage-sc06-api"

PY_DM_SESSION = "session_sc06_dm"
PY_COLONY = "sc06_colony"
GO_COLONY = "sc06_go_colony"
PY_TRIGGER = "python probe"
GO_TRIGGER = "go probe"
PY_TITLE = "SC06 Python title"
GO_TITLE = "SC06 Go rewritten"
FINAL_TITLE = "SC06 Python final"
ISOLATION_VERSION = "99.0.0"

SIDECAR_GLOBS = [
    "queens/*/sessions/*/meta.json",
    "queens/*/sessions/*/tasks.json",
    "queens/*/tools.json",
    "colonies/*/metadata.json",
    "colonies/*/worker.json",
    "colonies/*/tools.json",
    "colonies/*/triggers.json",
    "colonies/*/queens/*/sessions/*/meta.json",
    "colonies/*/queens/*/sessions/*/tasks.json",
]
SQLITE_GLOBS = [
    "colonies/*/tracker/tracker.db",
    "colonies/.migrations/tracker/tracker.db",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(message: str) -> None:
    print(f"[sc06-api] {message}", flush=True)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


@dataclass
class HttpResponse:
    method: str
    path: str
    status: int
    payload: Any = None
    error: str = ""
    body_text: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "status": self.status,
            "payload": self.payload,
            "error": self.error,
        }


def http_request(method: str, url: str, body: Any = None, timeout: float = 60.0) -> HttpResponse:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    path = url.split("://", 1)[-1].split("/", 1)[-1]
    path = "/" + path if not path.startswith("/") else path
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:  # a 4xx/5xx is data, not a transport error
        raw = exc.read()
        status = exc.code
    except Exception as exc:  # noqa: BLE001 - transport failure is reported as data
        return HttpResponse(method, path, 0, error=str(exc))
    text = raw.decode("utf-8", errors="replace")
    try:
        payload: Any = json.loads(text) if text else None
    except json.JSONDecodeError:
        payload = None
    return HttpResponse(method, path, status, payload, "" if payload is not None else "non-JSON body", text)


# ---------------------------------------------------------------------------
# server lifecycle
# ---------------------------------------------------------------------------


@dataclass
class Server:
    key: str
    port: int
    home: Path
    log_path: Path
    argv: list[str]
    cwd: Path
    env: dict[str, str]
    process: subprocess.Popen | None = None
    log_handle: Any = None
    started_at: float = 0.0
    boot_seconds: float = 0.0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def spawn(server: Server) -> None:
    server.log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(server.log_path, "w", encoding="utf-8")  # noqa: SIM115 - owned by child
    server.process = subprocess.Popen(
        server.argv,
        cwd=str(server.cwd),
        env=server.env,
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    server.log_handle = handle
    server.started_at = time.time()


def stop(server: Server) -> None:
    proc = server.process
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    if server.log_handle is not None:
        try:
            server.log_handle.close()
        except OSError:
            pass
        server.log_handle = None
    server.process = None


def wait_health(server: Server, timeout: float = 180.0) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        if server.process is not None and server.process.poll() is not None:
            tail = ""
            if server.log_path.exists():
                tail = "\n".join(server.log_path.read_text(errors="replace").splitlines()[-20:])
            raise RuntimeError(f"{server.key} exited before /api/health\n{tail}")
        result = http_request("GET", f"{server.base_url}/api/health", timeout=5)
        if result.status == 200 and isinstance(result.payload, dict):
            server.boot_seconds = round(time.time() - server.started_at, 2)
            return
        last = result.error or f"HTTP {result.status}"
        time.sleep(0.25)
    raise RuntimeError(f"{server.key} did not become healthy within {timeout:.0f}s (last: {last})")


# ---------------------------------------------------------------------------
# sidecar snapshots
# ---------------------------------------------------------------------------


def relpath(path: Path, home: Path) -> str:
    return path.relative_to(home).as_posix()


def sidecar_files(home: Path) -> list[Path]:
    seen: set[Path] = set()
    for pattern in SIDECAR_GLOBS:
        for path in sorted(home.glob(pattern)):
            if path.is_file():
                seen.add(path)
    return sorted(seen)


def sqlite_files(home: Path) -> list[Path]:
    seen: set[Path] = set()
    for pattern in SQLITE_GLOBS:
        for path in sorted(home.glob(pattern)):
            if path.is_file():
                seen.add(path)
    return sorted(seen)


def dump_sqlite(path: Path) -> dict[str, Any]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    tables = []
    try:
        rows = connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        for name, sql in rows:
            columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{name}")')]
            data = [list(row) for row in connection.execute(f'SELECT * FROM "{name}" ORDER BY rowid')]
            tables.append({"name": name, "sql": sql, "columns": columns, "rows": data})
    finally:
        connection.close()
    return {"tables": tables, "sha256": sha256_bytes(path.read_bytes())}


def snapshot(home: Path, label: str) -> dict[str, Any]:
    files: dict[str, Any] = {}
    for path in sidecar_files(home):
        raw = path.read_bytes()
        entry: dict[str, Any] = {
            "sha256": sha256_bytes(raw),
            "size": len(raw),
        }
        try:
            entry["json"] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            entry["json_error"] = str(exc)
        files[relpath(path, home)] = entry
    sqlite = {}
    for path in sqlite_files(home):
        try:
            sqlite[relpath(path, home)] = dump_sqlite(path)
        except sqlite3.DatabaseError as exc:
            sqlite[relpath(path, home)] = {"error": str(exc), "sha256": sha256_bytes(path.read_bytes())}
    return {
        "label": label,
        "captured_at": now_iso(),
        "home": str(home),
        "files": files,
        "sqlite": sqlite,
        "presence": sorted(files),
        "sqlite_presence": sorted(sqlite),
    }


# ---------------------------------------------------------------------------
# semantic diff
# ---------------------------------------------------------------------------


TIMESTAMP_KEYS = {
    "updated_at",
    "created_at",
    "last_active_at",
    "saved_at",
    "registered_at",
    "changed_at",
}


def parse_instant(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text).timestamp()
        except ValueError:
            return None
    return None


def diff_values(left: Any, right: Any, path: str, out: list[dict[str, Any]]) -> None:
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(set(left) | set(right)):
            child = f"{path}.{key}" if path else key
            if key not in left:
                out.append({"path": child, "kind": "only_go", "go": right[key]})
            elif key not in right:
                out.append({"path": child, "kind": "only_py", "py": left[key]})
            else:
                diff_values(left[key], right[key], child, out)
        return
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            out.append({"path": path, "kind": "length_mismatch", "py": len(left), "go": len(right)})
            return
        for index, (lvalue, rvalue) in enumerate(zip(left, right)):
            diff_values(lvalue, rvalue, f"{path}[{index}]", out)
        return
    if isinstance(left, bool) or isinstance(right, bool):
        if left != right:
            out.append({"path": path, "kind": "value_mismatch", "py": left, "go": right})
        return
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        if abs(float(left) - float(right)) > 1e-6:
            out.append({"path": path, "kind": "value_mismatch", "py": left, "go": right})
        return
    key = path.rsplit(".", 1)[-1]
    if key in TIMESTAMP_KEYS and isinstance(left, str) and isinstance(right, str):
        # Writer-stamped timestamps are declared differences in their text
        # rendering; compare the instant they name, with a small tolerance
        # for the two writes happening on either side of a second boundary.
        linstant, rinstant = parse_instant(left), parse_instant(right)
        if linstant is not None and rinstant is not None:
            if abs(linstant - rinstant) <= 2.0:
                return
            out.append({"path": path, "kind": "timestamp_mismatch", "py": left, "go": right})
            return
    if left != right:
        out.append({"path": path, "kind": "value_mismatch", "py": left, "go": right})


def diff_snapshots(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    left_files = left["files"]
    right_files = right["files"]
    only_left = sorted(set(left_files) - set(right_files))
    only_right = sorted(set(right_files) - set(left_files))
    field_diffs: list[dict[str, Any]] = []
    for rel in sorted(set(left_files) & set(right_files)):
        lentry, rentry = left_files[rel], right_files[rel]
        if lentry.get("json") is None or rentry.get("json") is None:
            if lentry["sha256"] != rentry["sha256"]:
                field_diffs.append({"path": rel, "kind": "byte_mismatch"})
            continue
        diff_values(lentry["json"], rentry["json"], rel, field_diffs)
    sqlite_diffs: list[dict[str, Any]] = []
    left_sqlite, right_sqlite = left["sqlite"], right["sqlite"]
    for rel in sorted(set(left_sqlite) & set(right_sqlite)):
        lentry, rentry = left_sqlite[rel], right_sqlite[rel]
        if lentry.get("error") or rentry.get("error"):
            if lentry.get("sha256") != rentry.get("sha256"):
                sqlite_diffs.append({"path": rel, "kind": "sqlite_error_mismatch"})
            continue
        if [t["sql"] for t in lentry["tables"]] != [t["sql"] for t in rentry["tables"]]:
            sqlite_diffs.append({"path": rel, "kind": "sqlite_schema_mismatch"})
        for ltable, rtable in zip(lentry["tables"], rentry["tables"]):
            if ltable["name"] != rtable["name"]:
                sqlite_diffs.append({"path": f"{rel}#{ltable['name']}", "kind": "sqlite_table_order"})
                continue
            if len(ltable["rows"]) != len(rtable["rows"]):
                sqlite_diffs.append(
                    {
                        "path": f"{rel}#{ltable['name']}",
                        "kind": "sqlite_row_count",
                        "py": len(ltable["rows"]),
                        "go": len(rtable["rows"]),
                    }
                )
                continue
            for index, (lrow, rrow) in enumerate(zip(ltable["rows"], rtable["rows"])):
                diff_values(dict(enumerate(lrow)), dict(enumerate(rrow)), f"{rel}#{ltable['name']}[{index}]", sqlite_diffs)
    only_left_sqlite = sorted(set(left_sqlite) - set(right_sqlite))
    only_right_sqlite = sorted(set(right_sqlite) - set(left_sqlite))
    return {
        "only_left": only_left,
        "only_right": only_right,
        "field_diffs": field_diffs,
        "sqlite_only_left": only_left_sqlite,
        "sqlite_only_right": only_right_sqlite,
        "sqlite_diffs": sqlite_diffs,
    }


# ---------------------------------------------------------------------------
# API probes
# ---------------------------------------------------------------------------


@dataclass
class ApiLog:
    responses: list[HttpResponse] = field(default_factory=list)

    def call(self, method: str, base_url: str, path: str, body: Any = None) -> HttpResponse:
        response = http_request(method, f"{base_url}{path}", body)
        self.responses.append(response)
        return response

    def dump(self) -> list[dict[str, Any]]:
        return [response.as_dict() for response in self.responses]


def get_history_session(payload: Any, session_id: str) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    for entry in payload.get("sessions") or []:
        if isinstance(entry, dict) and entry.get("session_id") == session_id:
            return entry
    return None


def get_live_session(payload: Any, session_id: str) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    for entry in payload.get("sessions") or []:
        if isinstance(entry, dict) and entry.get("session_id") == session_id:
            return entry
    return None


def task_map(payload: Any) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    if isinstance(payload, dict):
        for record in payload.get("tasks") or []:
            if isinstance(record, dict) and isinstance(record.get("id"), int):
                result[record["id"]] = record
    return result


def trigger_map(payload: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if isinstance(payload, dict):
        for record in payload.get("triggers") or []:
            if isinstance(record, dict):
                trigger_id = record.get("trigger_id") or record.get("id")
                if isinstance(trigger_id, str):
                    result[trigger_id] = record
    return result


def find_trigger_by_name(payload: Any, name: str) -> dict[str, Any] | None:
    for record in trigger_map(payload).values():
        if record.get("name") == name or record.get("description") == name:
            return record
    return None


# ---------------------------------------------------------------------------
# main harness
# ---------------------------------------------------------------------------


class Harness:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.work = Path(args.work).expanduser().resolve() if args.work else Path(
            tempfile.mkdtemp(prefix="storage-sc06-api.", dir=os.environ.get("TMPDIR") or None)
        )
        self.out = Path(args.out).expanduser().resolve() if args.out else DEFAULT_OUT
        self.home = self.work / "home"
        self.logs = self.work / "logs"
        self.out.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(parents=True, exist_ok=True)
        self.checks: list[dict[str, Any]] = []
        self.commands: list[dict[str, Any]] = []
        self.snapshots: dict[str, dict[str, Any]] = {}
        self.api_log: dict[str, ApiLog] = {}
        self.py_sid = ""
        self.py_colony_sid = ""
        self.py_read_sid = ""
        self.go_sid = ""
        self.go_read_sid = ""
        self.go_binary = Path(args.go_binary).expanduser() if args.go_binary else self.work / "hive-go"

    # -- setup -------------------------------------------------------------

    def prepare_home(self) -> str:
        self.home.mkdir(parents=True, exist_ok=True)
        secrets_dir = self.home / "secrets"
        secrets_dir.mkdir(parents=True, exist_ok=True)
        key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
        (secrets_dir / "credential_key").write_text(key, encoding="utf-8")
        os.chmod(secrets_dir / "credential_key", 0o600)
        config = {
            "llm": {
                "provider": "openai",
                "model": "gpt-4o-mini",
                "api_base": "http://127.0.0.1:9",
                "api_key_env_var": "OPENAI_API_KEY",
            }
        }
        (self.home / "configuration.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        return key

    def server_env(self, key: str) -> dict[str, str]:
        env = {
            name: value
            for name, value in os.environ.items()
            if name
            not in {
                "HIVE_HOME",
                "HIVE_CREDENTIAL_KEY",
                "HIVE_RUNTIME_PORT",
                "HIVE_DESKTOP_TOKEN",
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
            }
        }
        env.update(
            {
                "HIVE_HOME": str(self.home),
                "HIVE_CREDENTIAL_KEY": key,
                "OPENAI_API_KEY": "sk-sc06-dummy",
                "HIVE_LLM_BASE_URL": "http://127.0.0.1:9",
                "HIVE_APP_VERSION": ISOLATION_VERSION,
                "PYTHONUNBUFFERED": "1",
            }
        )
        return env

    def build_go(self) -> None:
        if self.go_binary.is_file() and not self.args.rebuild:
            return
        self.go_binary.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "go",
            "build",
            "-o",
            str(self.go_binary),
            "./cmd/hive",
        ]
        log("building the Go hive binary")
        result = subprocess.run(
            command,
            cwd=str(GO_MODULE),
            capture_output=True,
            text=True,
            env={**os.environ, "CGO_ENABLED": "0", "GOFLAGS": "-mod=mod", "GOPROXY": "off", "GOSUMDB": "off"},
            timeout=900,
        )
        self.commands.append({"command": " ".join(command), "cwd": str(GO_MODULE), "exit": result.returncode})
        if result.returncode != 0:
            raise RuntimeError(f"go build failed:\n{result.stdout}\n{result.stderr}")

    def python_argv(self, port: int) -> list[str]:
        if self.args.hive_bin:
            return [self.args.hive_bin, "serve", "--host", "127.0.0.1", "--port", str(port)]
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError("uv is not on PATH; pass --hive-bin")
        return [uv, "run", "--offline", "hive", "serve", "--host", "127.0.0.1", "--port", str(port)]

    def start_python(self, name: str, key: str, port: int) -> Server:
        server = Server(
            key=name,
            port=port,
            home=self.home,
            log_path=self.logs / f"{name}.log",
            argv=self.python_argv(port),
            cwd=REPO_ROOT,
            env=self.server_env(key),
        )
        log(f"starting {name} on port {port}")
        spawn(server)
        wait_health(server)
        log(f"{name} healthy in {server.boot_seconds}s")
        return server

    def start_go(self, name: str, key: str, port: int) -> Server:
        server = Server(
            key=name,
            port=port,
            home=self.home,
            log_path=self.logs / f"{name}.log",
            argv=[str(self.go_binary), "serve", "--host", "127.0.0.1", "--port", str(port)],
            cwd=GO_MODULE,
            env=self.server_env(key),
        )
        log(f"starting {name} on port {port}")
        spawn(server)
        wait_health(server)
        log(f"{name} healthy in {server.boot_seconds}s")
        return server

    # -- helpers -----------------------------------------------------------

    def call(self, label: str, server: Server, method: str, path: str, body: Any = None) -> HttpResponse:
        logpath = self.api_log.setdefault(label, ApiLog())
        response = logpath.call(method, server.base_url, path, body)
        log(f"{label}: {method} {path} -> {response.status}")
        return response

    def snapshot(self, label: str) -> dict[str, Any]:
        snap = snapshot(self.home, label)
        self.snapshots[label] = snap
        write_json(self.out / f"{label}.json", snap)
        log(f"snapshot {label}: {len(snap['files'])} sidecars, {len(snap['sqlite'])} sqlite db(s)")
        return snap

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append({"check": name, "ok": bool(ok), "detail": detail})
        log(f"check {name}: {'PASS' if ok else 'FAIL'}{(' — ' + detail) if detail and not ok else ''}")

    def seed_tasks(self, session_id: str) -> None:
        script = self.work / "seed_tasks.py"
        script.write_text(
            """
import asyncio, os
from pathlib import Path
from framework.tasks.store import TaskStore
from framework.tasks.models import TaskStatus

async def main():
    store = TaskStore(hive_root=Path(os.environ["HIVE_HOME"]))
    sid = os.environ["SC06_SESSION"]
    await store.ensure_task_list(sid, creator_agent_id="queen_growth")
    first = await store.create_task(sid, subject="draft plan", description="write the plan", active_form="drafting plan", metadata={"phase": "draft"})
    second = await store.create_task(sid, subject="review plan", owner="queen_growth")
    third = await store.create_task(sid, subject="ship plan")
    await store.update_task(sid, second.id, status=TaskStatus.COMPLETED)
    print({"ids": [first.id, second.id, third.id]})

asyncio.run(main())
""",
            encoding="utf-8",
        )
        env = {**self.server_env(os.environ.get("HIVE_CREDENTIAL_KEY", "")), "SC06_SESSION": session_id}
        env["PYTHONPATH"] = str(REPO_ROOT / "core")
        if self.args.python_bin:
            command = [self.args.python_bin, str(script)]
        else:
            command = [shutil.which("uv") or "uv", "run", "--offline", "python", str(script)]
        result = subprocess.run(command, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120)
        self.commands.append({"command": " ".join(command), "cwd": str(REPO_ROOT), "exit": result.returncode, "output": result.stdout.strip()})
        if result.returncode != 0:
            raise RuntimeError(f"task seed failed:\n{result.stdout}\n{result.stderr}")

    # -- phases ------------------------------------------------------------

    def phase_python_write(self, key: str, port: int) -> None:
        server = self.start_python("python-write", key, port)
        try:
            response = self.call("py_write", server, "POST", "/api/sessions", {
                "session_id": PY_DM_SESSION,
                "queen_name": "queen_growth",
                "initial_phase": "independent",
            })
            self.check("python create DM session", response.status == 201, f"status={response.status}")
            if isinstance(response.payload, dict):
                self.py_sid = response.payload.get("session_id") or PY_DM_SESSION

            response = self.call("py_write", server, "PATCH", f"/api/sessions/{self.py_sid}/title", {"title": PY_TITLE})
            self.check("python write DM title", response.status == 200, f"status={response.status}")

            response = self.call("py_write", server, "POST", f"/api/colonies/{PY_COLONY}/scaffold", {"queen_name": "queen_growth"})
            self.check("python scaffold colony", response.status == 200, f"status={response.status}")

            response = self.call("py_write", server, "PATCH", f"/api/colony/{PY_COLONY}/tools", {"enabled_mcp_tools": ["pdf_read"]})
            self.check("python write colony tools", response.status == 200, f"status={response.status}")

            response = self.call("py_write", server, "POST", "/api/sessions", {
                "colony_id": PY_COLONY,
                "initial_phase": "colony",
            })
            self.check("python create colony session", response.status == 201, f"status={response.status}")
            if isinstance(response.payload, dict):
                self.py_colony_sid = response.payload.get("session_id") or ""

            if self.py_colony_sid:
                response = self.call("py_write", server, "POST", f"/api/sessions/{self.py_colony_sid}/triggers", {
                    "name": PY_TRIGGER,
                    "task": "python cycle task",
                    "trigger_config": {"interval_minutes": 60},
                })
                self.check("python create trigger", response.status == 200, f"status={response.status}")

            self.seed_tasks(self.py_sid)

            # Read back through the same side's HTTP API for a self-check.
            self.call("py_write", server, "GET", "/api/sessions/history")
            self.call("py_write", server, "GET", f"/api/sessions/{self.py_sid}/tasks")
            self.call("py_write", server, "GET", f"/api/colony/{PY_COLONY}/tools")
            if self.py_colony_sid:
                self.call("py_write", server, "GET", f"/api/sessions/{self.py_colony_sid}/triggers")

            self.snapshot("py-write")
        finally:
            stop(server)

    def phase_go(self, key: str, port: int) -> None:
        server = self.start_go("go", key, port)
        try:
            boot = self.snapshot("go-boot")
            self.check(
                "go boot preserved the Python-written DM meta",
                f"queens/queen_growth/sessions/{self.py_sid}/meta.json" in boot["files"],
            )
            self.check(
                "go boot preserved the Python-written colony session meta",
                f"colonies/{PY_COLONY}/queens/queen_growth/sessions/{self.py_colony_sid}/meta.json" in boot["files"],
                "the Python-created colony session dir",
            )

            history = self.call("go", server, "GET", "/api/sessions/history")
            entry = get_history_session(history.payload, self.py_sid)
            self.check("go reads Python DM title", bool(entry and entry.get("title") == PY_TITLE), f"entry={entry}")

            tasks = self.call("go", server, "GET", f"/api/sessions/{self.py_sid}/tasks")
            records = task_map(tasks.payload)
            self.check("go reads Python tasks", len(records) == 3, f"got {len(records)}")
            self.check("go reads Python completed task", records.get(2, {}).get("status") == "completed", f"task2={records.get(2)}")

            tools = self.call("go", server, "GET", f"/api/colony/{PY_COLONY}/tools")
            self.check(
                "go reads Python colony tools",
                isinstance(tools.payload, dict) and tools.payload.get("enabled_mcp_tools") == ["pdf_read"],
                f"payload={tools.payload}",
            )

            colony_sessions = self.call("go", server, "GET", f"/api/colonies/{PY_COLONY}/sessions")
            listed = [
                item.get("session_id")
                for item in (colony_sessions.payload or {}).get("sessions", [])
                if isinstance(item, dict)
            ]
            self.check("go lists Python colony session", self.py_colony_sid in listed, f"listed={listed}")

            # Go write phase
            response = self.call("go", server, "PATCH", f"/api/sessions/{self.py_sid}/title", {"title": GO_TITLE})
            self.check("go rewrites DM title", response.status == 200, f"status={response.status}")

            response = self.call("go", server, "PATCH", f"/api/colony/{PY_COLONY}/tools", {"enabled_mcp_tools": ["pdf_read", "excel_read"]})
            self.check("go rewrites colony tools", response.status == 200, f"status={response.status}")

            response = self.call("go", server, "POST", f"/api/sessions/{self.py_sid}/tasks/clear-completed", {})
            archived = (response.payload or {}).get("archived") if isinstance(response.payload, dict) else None
            self.check("go archives completed task", response.status == 200 and archived == [2], f"status={response.status} archived={archived}")

            response = self.call("go", server, "POST", "/api/sessions", {
                "session_id": "session_sc06_go",
                "colony_id": PY_COLONY,
                "initial_phase": "colony",
            })
            self.check("go creates colony session", response.status == 201, f"status={response.status}")
            if isinstance(response.payload, dict):
                self.go_sid = response.payload.get("session_id") or ""
            if self.go_sid:
                # The colony's own session list must show it, and the queen DM
                # history must not: a colony session lives in the colony tree.
                colony_sessions = self.call("go", server, "GET", f"/api/colonies/{PY_COLONY}/sessions")
                listed = [
                    item.get("session_id")
                    for item in (colony_sessions.payload or {}).get("sessions", [])
                    if isinstance(item, dict)
                ]
                self.check("go lists its own colony session", self.go_sid in listed, f"listed={listed}")
                history = self.call("go", server, "GET", "/api/sessions/history")
                dm_ids = [
                    item.get("session_id")
                    for item in (history.payload or {}).get("sessions", [])
                    if isinstance(item, dict)
                ]
                self.check("go colony session is not in the DM history", self.go_sid not in dm_ids, f"dm_ids={dm_ids}")
                response = self.call("go", server, "POST", f"/api/sessions/{self.go_sid}/triggers", {
                    "name": GO_TRIGGER,
                    "task": "go cycle task",
                    "trigger_config": {"interval_minutes": 60},
                })
                self.check("go creates trigger", response.status == 200, f"status={response.status}")
                self.call("go", server, "GET", f"/api/sessions/{self.go_sid}/triggers")

            response = self.call("go", server, "POST", f"/api/colonies/{GO_COLONY}/scaffold", {"queen_name": "queen_growth"})
            self.check("go scaffolds a colony", response.status == 200, f"status={response.status}")

            response = self.call("go", server, "PATCH", f"/api/colony/{GO_COLONY}/tools", {"enabled_mcp_tools": ["pdf_read"]})
            self.check("go writes go-colony tools", response.status == 200, f"status={response.status}")

            self.snapshot("go-write")
        finally:
            stop(server)

    def phase_python_read(self, key: str, port: int) -> None:
        server = self.start_python("python-read", key, port)
        try:
            boot = self.snapshot("py-boot")
            self.check(
                "python boot preserved the Go-written DM meta",
                f"queens/queen_growth/sessions/{self.py_sid}/meta.json" in boot["files"],
            )

            history = self.call("python_read", server, "GET", "/api/sessions/history")
            entry = get_history_session(history.payload, self.py_sid)
            self.check("python reads Go DM title", bool(entry and entry.get("title") == GO_TITLE), f"entry={entry}")

            tasks = self.call("python_read", server, "GET", f"/api/sessions/{self.py_sid}/tasks")
            records = task_map(tasks.payload)
            self.check("python reads Go-archived task", records.get(2, {}).get("status") == "archived", f"task2={records.get(2)}")

            tools = self.call("python_read", server, "GET", f"/api/colony/{PY_COLONY}/tools")
            self.check(
                "python reads Go colony tools",
                isinstance(tools.payload, dict)
                and isinstance(tools.payload.get("enabled_mcp_tools"), list)
                and sorted(tools.payload.get("enabled_mcp_tools") or []) == ["excel_read", "pdf_read"],
                f"payload={tools.payload}",
            )

            # Open a real Python colony session to hydrate triggers from the
            # Go-written triggers.json, then read them through the API.
            response = self.call("python_read", server, "POST", "/api/sessions", {
                "colony_id": PY_COLONY,
                "initial_phase": "colony",
            })
            self.check("python opens colony session over Go state", response.status == 201, f"status={response.status}")
            if isinstance(response.payload, dict):
                self.py_read_sid = response.payload.get("session_id") or ""
            if self.py_read_sid:
                colony_sessions = self.call("python_read", server, "GET", f"/api/colonies/{PY_COLONY}/sessions")
                listed = [
                    item.get("session_id")
                    for item in (colony_sessions.payload or {}).get("sessions", [])
                    if isinstance(item, dict)
                ]
                self.check(
                    "python lists the Go-created colony session",
                    bool(self.go_sid) and self.go_sid in listed,
                    f"listed={listed}",
                )
                self.check(
                    "python lists its own colony session",
                    bool(self.py_colony_sid) and self.py_colony_sid in listed,
                    f"listed={listed}",
                )
                triggers = self.call("python_read", server, "GET", f"/api/sessions/{self.py_read_sid}/triggers")
                self.check(
                    "python reads Go trigger",
                    find_trigger_by_name(triggers.payload, GO_TRIGGER) is not None,
                    f"payload={triggers.payload}",
                )
                self.check(
                    "python reads Python trigger after Go rewrite",
                    find_trigger_by_name(triggers.payload, PY_TRIGGER) is not None,
                    f"payload={triggers.payload}",
                )

            # Python write-back: unarchive the Go-archived task and finalise the
            # title, then read both through the API.
            response = self.call("python_read", server, "POST", f"/api/sessions/{self.py_sid}/tasks/unarchive", {"task_ids": [2]})
            self.check("python unarchives the Go-archived task", response.status == 200, f"status={response.status}")

            response = self.call("python_read", server, "PATCH", f"/api/sessions/{self.py_sid}/title", {"title": FINAL_TITLE})
            self.check("python finalises DM title", response.status == 200, f"status={response.status}")

            final_history = self.call("python_read", server, "GET", "/api/sessions/history")
            final_entry = get_history_session(final_history.payload, self.py_sid)
            self.check("python reads its final title", bool(final_entry and final_entry.get("title") == FINAL_TITLE), f"entry={final_entry}")

            self.snapshot("py-final")
        finally:
            stop(server)

    # -- compare -----------------------------------------------------------

    def _boot_comparison(self, before: dict[str, Any], after: dict[str, Any], allowed_sqlite: set[str]) -> dict[str, Any]:
        diff = diff_snapshots(before, after)
        unexplained = {
            "only_left": diff["only_left"],
            "only_right": diff["only_right"],
            "field_diffs": diff["field_diffs"],
            "sqlite_only_left": diff["sqlite_only_left"],
            "sqlite_only_right": sorted(set(diff["sqlite_only_right"]) - allowed_sqlite),
            "sqlite_diffs": diff["sqlite_diffs"],
        }
        return {
            "diff": diff,
            "startup_sqlite_created": sorted(set(diff["sqlite_only_right"]) & allowed_sqlite),
            "unexplained": unexplained,
            "ok": not any(unexplained.values()),
        }

    def _transition_comparison(
        self,
        before: dict[str, Any],
        after: dict[str, Any],
        expected_created: set[str],
        expected_changed: set[str],
        sqlite_before: dict[str, Any] | None = None,
        sqlite_after: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        before_files, after_files = before["files"], after["files"]
        problems: list[str] = []
        observed_created: list[str] = []
        observed_changed: list[str] = []
        observed_unchanged: list[str] = []
        for rel in sorted(set(before_files) | set(after_files)):
            left, right = before_files.get(rel), after_files.get(rel)
            if left is None and right is not None:
                observed_created.append(rel)
            elif left is not None and right is None:
                problems.append(f"removed sidecar: {rel}")
            elif left is not None and right is not None:
                if left["sha256"] == right["sha256"]:
                    observed_unchanged.append(rel)
                else:
                    observed_changed.append(rel)
        for rel in expected_created:
            if rel not in observed_created:
                problems.append(f"expected created but missing: {rel}")
        for rel in expected_changed:
            if rel not in observed_changed:
                problems.append(f"expected changed but identical: {rel}")
        unexpected_created = sorted(set(observed_created) - expected_created)
        unexpected_changed = sorted(set(observed_changed) - expected_changed)
        problems.extend(f"unexpected created: {rel}" for rel in unexpected_created)
        problems.extend(f"unexpected changed: {rel}" for rel in unexpected_changed)

        sqlite_diff = diff_snapshots(sqlite_before or before, sqlite_after or after)
        if sqlite_diff["sqlite_only_left"] or sqlite_diff["sqlite_only_right"]:
            problems.append("sqlite presence changed across the write step")
        if sqlite_diff["sqlite_diffs"]:
            problems.append(f"{len(sqlite_diff['sqlite_diffs'])} sqlite diffs across the write step")
        return {
            "created": observed_created,
            "changed": observed_changed,
            "unchanged": observed_unchanged,
            "expected_created": sorted(expected_created),
            "expected_changed": sorted(expected_changed),
            "sqlite_created": sqlite_diff["sqlite_only_right"],
            "problems": problems,
            "ok": not problems,
        }

    def compare(self) -> dict[str, Any]:
        py_write = self.snapshots["py-write"]
        go_boot = self.snapshots["go-boot"]
        go_write = self.snapshots["go-write"]
        py_boot = self.snapshots["py-boot"]
        py_final = self.snapshots["py-final"]

        dm_meta = f"queens/queen_growth/sessions/{self.py_sid}/meta.json"
        dm_tasks = f"queens/queen_growth/sessions/{self.py_sid}/tasks.json"
        py_colony_meta = f"colonies/{PY_COLONY}/queens/queen_growth/sessions/{self.py_colony_sid}/meta.json"
        go_colony_meta = f"colonies/{PY_COLONY}/queens/queen_growth/sessions/{self.go_sid}/meta.json"
        py_read_meta = f"colonies/{PY_COLONY}/queens/queen_growth/sessions/{self.py_read_sid}/meta.json"

        boots = {
            "python_write_to_go_boot": self._boot_comparison(
                py_write,
                go_boot,
                {"colonies/.migrations/tracker/tracker.db", f"colonies/{PY_COLONY}/tracker/tracker.db"},
            ),
            "go_write_to_python_boot": self._boot_comparison(
                go_write,
                py_boot,
                {f"colonies/{GO_COLONY}/tracker/tracker.db"},
            ),
        }
        transitions = {
            "python_write_to_go_write": self._transition_comparison(
                py_write,
                go_write,
                expected_created={
                    f"colonies/{GO_COLONY}/metadata.json",
                    f"colonies/{GO_COLONY}/worker.json",
                    f"colonies/{GO_COLONY}/tools.json",
                    go_colony_meta,
                },
                expected_changed={dm_meta, dm_tasks, f"colonies/{PY_COLONY}/tools.json", f"colonies/{PY_COLONY}/triggers.json"},
                sqlite_before=go_boot,
                sqlite_after=go_write,
            ),
            "go_write_to_python_final": self._transition_comparison(
                go_write,
                py_final,
                expected_created={py_read_meta},
                expected_changed={dm_meta, dm_tasks},
                sqlite_before=py_boot,
                sqlite_after=py_final,
            ),
        }

        failures: list[str] = []
        for name, result in boots.items():
            if not result["ok"]:
                failures.append(f"{name}: unexplained boot diff: {result['unexplained']}")
        for name, result in transitions.items():
            if not result["ok"]:
                failures.append(f"{name}: {result['problems']}")

        failed_checks = [item for item in self.checks if not item["ok"]]
        if failed_checks:
            failures.append(f"{len(failed_checks)} API checks failed")

        # The boot-side SQLite creation is a server-lifecycle difference, not a
        # data difference: the other server creates the same DB on its own
        # boot, and every DB present in both snapshots has 0 semantic diffs.
        # Record the exact paths as declared rather than silently dropping them.
        declared = {
            "startup_sqlite_created": {
                name: result["startup_sqlite_created"] for name, result in boots.items()
            },
            "writer_timestamps": (
                "updated_at uses Python isoformat (+00:00) vs Go RFC3339Nano (Z); "
                "the comparator compares the instant (<=2s), not the text."
            ),
            "ga_tool_migration": (
                f"excluded by HIVE_APP_VERSION={ISOLATION_VERSION} on both servers "
                "(the repository tests use the same injection); the migration itself "
                "is not an SC-06 sidecar read/write semantic."
            ),
        }

        report = {
            "label": "sc06-api",
            "home": str(self.home),
            "sessions": {
                "python_dm": self.py_sid,
                "python_colony": self.py_colony_sid,
                "python_read": self.py_read_sid,
                "go_colony": self.go_sid,
            },
            "boots": boots,
            "transitions": transitions,
            "declared": declared,
            "checks": self.checks,
            "failed_checks": failed_checks,
            "failures": failures,
            "verdict": "PASS" if not failures else "FAIL",
        }
        write_json(self.out / "diff.json", report)
        return report

    # -- run ---------------------------------------------------------------

    def run(self) -> int:
        key = self.prepare_home()
        self.build_go()
        py_port = self.args.port_python or free_port()
        go_port = self.args.port_go or free_port()
        while go_port == py_port:
            go_port = free_port()

        self.phase_python_write(key, py_port)
        self.phase_go(key, go_port)
        self.phase_python_read(key, py_port)

        api_dump = {label: log.dump() for label, log in self.api_log.items()}
        write_json(self.out / "api.json", api_dump)
        report = self.compare()

        summary = {
            "suite": "sc06-api",
            "verdict": report["verdict"],
            "failures": report["failures"],
            "checks_passed": sum(1 for item in self.checks if item["ok"]),
            "checks_run": len(self.checks),
            "sessions": report["sessions"],
            "boots": {
                name: {
                    "ok": result["ok"],
                    "startup_sqlite_created": result["startup_sqlite_created"],
                    "only_left": result["unexplained"]["only_left"],
                    "only_right": result["unexplained"]["only_right"],
                    "field_diff_count": len(result["unexplained"]["field_diffs"]),
                    "sqlite_diff_count": len(result["unexplained"]["sqlite_diffs"]),
                }
                for name, result in report["boots"].items()
            },
            "transitions": {
                name: {
                    "ok": result["ok"],
                    "created": result["created"],
                    "changed": result["changed"],
                    "problems": result["problems"],
                }
                for name, result in report["transitions"].items()
            },
        }
        write_json(self.out / "summary.json", summary)
        self.write_commands()
        log(json.dumps(summary, indent=2))
        return 0 if report["verdict"] == "PASS" else 1

    def write_commands(self) -> None:
        lines = ["# SC-06 real API-level dual run", ""]
        lines.append(f"- home: `{self.home}`")
        lines.append(f"- evidence: `{self.out}`")
        lines.append(f"- started: {now_iso()}")
        lines.append("")
        lines.append("## commands")
        lines.append("")
        for entry in self.commands:
            lines.append(f"```bash\n{entry['command']}\n```")
            lines.append(f"exit: {entry['exit']}")
            if entry.get("output"):
                lines.append(f"```\n{entry['output']}\n```")
            lines.append("")
        lines.append("## server logs")
        lines.append("")
        for logfile in sorted(self.logs.glob("*.log")):
            lines.append(f"### {logfile.name}")
            lines.append("")
            lines.append("```")
            lines.append(logfile.read_text(errors="replace"))
            lines.append("```")
            lines.append("")
        (self.out / "commands.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="", help="scratch directory (default: mktemp under TMPDIR)")
    parser.add_argument("--out", default="", help=f"evidence directory (default: {DEFAULT_OUT})")
    parser.add_argument("--python-bin", default="", help="python executable for the TaskStore seed probe (default: uv run --offline python)")
    parser.add_argument("--hive-bin", default="", help="Python hive CLI for the server (default: uv run --offline hive)")
    parser.add_argument("--go-binary", default="", help="Go hive binary (default: build into <work>/hive-go)")
    parser.add_argument("--rebuild", action="store_true", help="rebuild the Go binary even when it exists")
    parser.add_argument("--port-python", type=int, default=0, help="fixed Python port (default: free port)")
    parser.add_argument("--port-go", type=int, default=0, help="fixed Go port (default: free port)")
    parser.add_argument("--keep", action="store_true", help="keep the temporary home and logs")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    harness = Harness(args)
    try:
        return harness.run()
    finally:
        if not args.keep:
            # The evidence files are already copied into --out; the home holds
            # secrets and is always removed.
            shutil.rmtree(harness.home, ignore_errors=True)
            shutil.rmtree(harness.logs, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
