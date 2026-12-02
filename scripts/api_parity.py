#!/usr/bin/env python3
"""Go hive vs Python hive — API and chat-flow parity harness.

Starts both servers against throwaway HIVE_HOME directories, probes the same
core endpoints on each, creates a session, sends one chat turn, subscribes to
the session SSE stream for ten seconds, and compares:

  * HTTP status codes
  * JSON key sets and value types, recursively (values are never compared, so
    ids, ports and timestamps are ignored by construction)
  * a small set of endpoint-specific semantic fields
  * an extended, side-effect-free read matrix: static configuration/catalog
    endpoints, the seeded session's read surface, empty-state colony reads,
    fixed 4xx envelopes for missing objects, two SSE stream handshakes, and
    HEAD support on core routes.  Read routes that still differ are measured
    and reported as registered gaps; routes that need a parameter or desktop
    state a fresh home cannot provide are listed as unsupported instead of
    being given a fabricated fixture.  Contract GET coverage counts a shape
    when a real probe reached both sides, so a registered gap still counts as
    measured while never counting as PASS.
  * the assistant turn persisted under ``conversations/parts/``
  * the SSE event-type sequence published while the turn runs
  * the frontend's stale-session recovery loop after a restart, once with a
    blank create and once with ``queen_resume_from`` — a side that heals the
    old id stops the loop, which is what separates a real recovery gap from a
    mere speed difference

It writes ``go_hive/API_PARITY_REPORT.md`` and exits 0 when every probe passes,
1 otherwise.  Standard library only (urllib), no third-party imports.

Build note: when the Go binary is built with ``-tags embed_ui`` (the shipped
single binary), the Python checkout must also have a built dashboard
(``core/frontend/dist`` or the wheel's ``framework/server/frontend``).  Both
sides then answer an unregistered ``/api/*`` path with the SPA shell (200);
without the Python dist the same probe compares a UI-enabled Go against a
UI-less Python and reports a status diff that is an environment asymmetry, not
an API difference.

The restart scenario really creates sessions (that is the behaviour under
test), and on the Python side every creation starts a queen turn, so a run
costs LLM calls; ``--stale-post-cap`` bounds them and ``--skip-restart`` skips
the scenario entirely.  A full run takes roughly two to six minutes.

Usage:
    uv run python go_hive/scripts/api_parity.py
    uv run python go_hive/scripts/api_parity.py --skip-flow
    uv run python go_hive/scripts/api_parity.py --keep --sse-seconds 15
    uv run python go_hive/scripts/api_parity.py --stale-post-cap 10
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GO_DIR = REPO_ROOT / "go_hive" / "go-hive"
DEFAULT_GO_BINARY = DEFAULT_GO_DIR / "dist" / "hive-embed"
DEFAULT_REPORT = REPO_ROOT / "go_hive" / "API_PARITY_REPORT.md"
DEFAULT_ENV_FILE = Path.home() / ".hive-go" / "env"
DEFAULT_EXTENSION_REGISTRY = REPO_ROOT / "go_hive" / "contracts" / "event-taxonomy" / "extensions.json"

# The registry module lives beside this script.  Importing it explicitly keeps
# the harness stdlib-only while still sharing the validator with
# check_compat_contracts.py C14 and the script tests.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_taxonomy_extensions import (  # noqa: E402 - path setup must come first
    ExtensionRegistry,
    RegistryError,
    load_registry,
)

LLM_PROVIDER = "openai"
LLM_MODEL = "deepseek-flash-1017"
LLM_API_BASE = "https://token.tokenbroad.com/v1"
LLM_KEY_ENV = "BROADTOKEN_API_KEY"

# Values that legitimately differ between two independent processes.  They are
# listed for documentation only: the comparison works on key names and types,
# so these values never enter the diff.
DYNAMIC_VALUE_KEYS = {
    "session_id",
    "colony_id",
    "spawned_colony_id",
    "id",
    "name",
    "loaded_at",
    "uptime_seconds",
    "seq",
    "timestamp",
    "last_event_at",
    "last_queen_event_at",
    "last_health_check_at",
    "snapshot_seq",
    "last_event_seq",
    "event_seq",
    "port",
    "pid",
    "path",
    "agent_path",
}

CHAT_PROMPT = "Reply with exactly: PARITY_OK"

MAX_HEALTH_WAIT_S = 180.0
CHAT_REPLY_TIMEOUT_S = 180.0


# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def load_env_file(path: Path) -> dict[str, str]:
    """Read KEY=VALUE / export KEY=VALUE lines from a shell-style env file."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key:
            values[key] = value
    return values


def log_tail(path: Path, lines: int = 25) -> str:
    if not path.is_file():
        return f"<no log at {path}>"
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return f"<cannot read log: {exc}>"
    return "\n".join(content[-lines:])


@dataclass
class HttpResult:
    status: int
    payload: object
    raw: str
    error: str = ""

    @property
    def json_ok(self) -> bool:
        return self.error == "" and self.payload is not None


def http_request(
    method: str,
    url: str,
    body: object | None = None,
    timeout: float = 60.0,
) -> HttpResult:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return HttpResult(status=0, payload=None, raw="", error=str(exc))

    try:
        payload = json.loads(raw) if raw.strip() else None
    except json.JSONDecodeError:
        return HttpResult(status=status, payload=None, raw=raw, error="non-JSON body")
    return HttpResult(status=status, payload=payload, raw=raw)


def typename(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def shape_of(value: object, prefix: str = "") -> dict[str, str]:
    """Map ``dotted.path -> type``.  Arrays contribute their element shape."""
    shape: dict[str, str] = {}
    if isinstance(value, dict):
        for key in sorted(value):
            child = f"{prefix}.{key}" if prefix else key
            shape[child] = typename(value[key])
            if isinstance(value[key], (dict, list)):
                shape.update(shape_of(value[key], child))
    elif isinstance(value, list):
        # Union the first few elements so heterogeneous lists (queens, specs)
        # still yield a stable comparison surface.
        for item in value[:3]:
            if isinstance(item, (dict, list)):
                shape.update(shape_of(item, f"{prefix}[]"))
            else:
                shape[f"{prefix}[]"] = typename(item)
                break
    return shape


@dataclass
class ShapeDiff:
    missing_in_go: list[str] = field(default_factory=list)
    extra_in_go: list[str] = field(default_factory=list)
    type_mismatch: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.missing_in_go or self.extra_in_go or self.type_mismatch)

    @property
    def count(self) -> int:
        return len(self.missing_in_go) + len(self.extra_in_go) + len(self.type_mismatch)


def array_at(payload: object, dotted: str) -> list | None:
    """Resolve a dotted path whose segments may end in ``[]``.

    ``specs[].tools`` means: value["specs"][0]["tools"].  Returns the list at
    that path, or None when the path cannot be resolved.
    """
    current: object = payload
    for raw in dotted.split("."):
        is_array = raw.endswith("[]")
        name = raw[:-2] if is_array else raw
        if isinstance(current, dict):
            current = current.get(name)
        else:
            return None
        if is_array:
            if not isinstance(current, list):
                return None
            if not current:
                return []
            current = current[0]
    return current if isinstance(current, list) else None


def array_container(path: str) -> str:
    """Array path behind a shape key.

    ``events[].data`` -> ``events``; ``specs[].tools[]`` -> ``specs[].tools``.
    Empty string when the key does not describe an array element.
    """
    index = path.rfind("[]")
    return path[:index] if index >= 0 else ""


def compare_shapes(py: object, go: object, ignore_prefixes: set[str] | None = None) -> ShapeDiff:
    ignored = ignore_prefixes or set()
    py_shape = shape_of(py)
    go_shape = shape_of(go)
    if ignored:
        py_shape = {k: v for k, v in py_shape.items() if not any(k.startswith(p) for p in ignored)}
        go_shape = {k: v for k, v in go_shape.items() if not any(k.startswith(p) for p in ignored)}
    diff = ShapeDiff()
    for key in sorted(set(py_shape) - set(go_shape)):
        # An empty array carries no element shape; that is missing data, not a
        # contract difference (e.g. Go returns events: [] after a turn).
        container = array_container(key)
        if container and array_at(go, container) == []:
            continue
        diff.missing_in_go.append(f"{key} ({py_shape[key]})")
    for key in sorted(set(go_shape) - set(py_shape)):
        container = array_container(key)
        if container and array_at(py, container) == []:
            continue
        diff.extra_in_go.append(f"{key} ({go_shape[key]})")
    for key in sorted(set(py_shape) & set(go_shape)):
        if py_shape[key] != go_shape[key]:
            diff.type_mismatch.append(f"{key}: python={py_shape[key]} go={go_shape[key]}")
    return diff


def format_key_list(keys: list[str], limit: int = 12) -> str:
    shown = ", ".join(f"`{k}`" for k in keys[:limit])
    if len(keys) > limit:
        shown += f" … 共 {len(keys)} 个"
    return shown


def values_at(payload: object, dotted: str) -> object:
    current = payload
    for part in dotted.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


# ---------------------------------------------------------------------------
# SSE collection
# ---------------------------------------------------------------------------


@dataclass
class SseFrame:
    event: str | None
    payload_type: str | None
    seq: int | None


class SseCollector:
    """Consume an SSE endpoint in a thread until stopped."""

    def __init__(self, url: str, seconds: float) -> None:
        self.url = url
        self.seconds = seconds
        self.frames: list[SseFrame] = []
        self.error = ""
        self.started_at = 0.0
        self.ended_at = 0.0
        self._stop = threading.Event()
        self._response = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> "SseCollector":
        self.started_at = time.time()
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        response = self._response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        self._thread.join(timeout=5)
        self.ended_at = time.time()

    def _run(self) -> None:
        request = urllib.request.Request(self.url, headers={"Accept": "text/event-stream"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                self._response = response
                event_name: str | None = None
                data_lines: list[str] = []
                while not self._stop.is_set():
                    raw = response.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").rstrip("\n").rstrip("\r")
                    if line == "":
                        if data_lines:
                            self._record(event_name, "\n".join(data_lines))
                        event_name, data_lines = None, []
                        continue
                    if line.startswith(":"):
                        continue
                    if line.startswith("event:"):
                        event_name = line[len("event:") :].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line[len("data:") :].lstrip())
        except Exception as exc:  # noqa: BLE001 - report, do not abort the run
            if not self._stop.is_set():
                self.error = str(exc)

    def _record(self, event_name: str | None, data: str) -> None:
        payload_type = None
        seq = None
        try:
            decoded = json.loads(data)
            if isinstance(decoded, dict):
                payload_type = decoded.get("type")
                raw_seq = decoded.get("seq")
                seq = raw_seq if isinstance(raw_seq, int) else None
        except json.JSONDecodeError:
            pass
        self.frames.append(SseFrame(event=event_name, payload_type=payload_type, seq=seq))

    @property
    def payload_types(self) -> list[str]:
        return [f.payload_type for f in self.frames if f.payload_type]

    @property
    def event_names(self) -> list[str]:
        return [f.event for f in self.frames if f.event]


# ---------------------------------------------------------------------------
# process management
# ---------------------------------------------------------------------------


@dataclass
class Side:
    key: str  # "python" | "go"
    label: str
    port: int
    home: Path
    log_path: Path
    version: str = ""
    start_seconds: float = 0.0
    started_at: float = 0.0
    restart_seconds: float = 0.0
    process: subprocess.Popen | None = None
    log_handle: Any = None
    argv: list[str] = field(default_factory=list)
    cwd: Path | None = None
    env: dict[str, str] = field(default_factory=dict)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


class ParityError(RuntimeError):
    pass


def build_go_binary(go_dir: Path, binary: Path) -> None:
    if binary.is_file():
        return
    binary.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["go", "build", "-o", str(binary), "./cmd/hive"],
        cwd=str(go_dir),
        capture_output=True,
        text=True,
        timeout=900,
    )
    if proc.returncode != 0:
        raise ParityError(f"go build failed:\n{proc.stdout}\n{proc.stderr}")


def make_home(root: Path, name: str, llm_env_var: str) -> tuple[Path, str]:
    home = root / name
    (home / "secrets").mkdir(parents=True, exist_ok=True)
    # Fernet key: 32 random bytes, urlsafe-base64 encoded (what
    # framework.credentials.key_storage.generate_and_save_credential_key writes).
    credential_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    (home / "secrets" / "credential_key").write_text(credential_key, encoding="utf-8")
    os.chmod(home / "secrets" / "credential_key", 0o600)
    config = {
        "llm": {
            "provider": LLM_PROVIDER,
            "model": LLM_MODEL,
            "api_base": LLM_API_BASE,
            "api_key_env_var": llm_env_var,
        }
    }
    (home / "configuration.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    return home, credential_key


def spawn(side: Side) -> None:
    side.log_path.parent.mkdir(parents=True, exist_ok=True)
    log_handle = open(side.log_path, "w", encoding="utf-8")  # noqa: SIM115 - owned by the child
    side.process = subprocess.Popen(
        side.argv,
        cwd=str(side.cwd),
        env=side.env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    side.log_handle = log_handle


def restart_side(side: Side, timeout: float = MAX_HEALTH_WAIT_S) -> None:
    """Stop the server and start it again on the same port and HIVE_HOME."""
    terminate(side)
    initial_start_seconds = side.start_seconds
    side.log_path = side.log_path.with_name(f"{side.log_path.stem}-restart.log")
    side.started_at = time.time()
    spawn(side)
    wait_health(side, timeout)
    side.restart_seconds = round(time.time() - side.started_at, 2)
    # wait_health rewrites start_seconds; keep the cold-boot number for the header.
    side.start_seconds = initial_start_seconds


def wait_health(side: Side, timeout: float = MAX_HEALTH_WAIT_S) -> dict:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        if side.process is not None and side.process.poll() is not None:
            raise ParityError(
                f"{side.label} exited with code {side.process.returncode} before /api/health.\n"
                f"log tail:\n{log_tail(side.log_path)}"
            )
        result = http_request("GET", f"{side.base_url}/api/health", timeout=5)
        if result.status == 200 and isinstance(result.payload, dict):
            side.start_seconds = round(time.time() - side.started_at, 2)
            return result.payload
        last_error = result.error or f"HTTP {result.status}"
        time.sleep(0.25)
    raise ParityError(
        f"{side.label} did not become healthy within {timeout:.0f}s (last: {last_error}).\n"
        f"log tail:\n{log_tail(side.log_path)}"
    )


def terminate(side: Side) -> None:
    proc = side.process
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    if side.log_handle is not None:
        try:
            side.log_handle.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# endpoint evaluation
# ---------------------------------------------------------------------------


@dataclass
class SemanticCheck:
    label: str
    ok: bool
    detail: str = ""
    severity: int = 70


@dataclass
class EndpointResult:
    name: str
    method: str
    path: str
    py_status: int
    go_status: int
    status_note: str = ""
    shape_diff: ShapeDiff = field(default_factory=ShapeDiff)
    semantic: list[SemanticCheck] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    py_preview: str = ""
    go_preview: str = ""
    requires_json: bool = True
    body_error: str = ""
    route: str = ""

    @property
    def ok(self) -> bool:
        # Parity is equality, not success: two 404s are a match.
        if self.py_status != self.go_status:
            return False
        if self.body_error:
            return False
        if self.shape_diff:
            return False
        return all(check.ok for check in self.semantic)

    @property
    def diff_count(self) -> int:
        status_diff = 0 if self.py_status == self.go_status else 1
        body_diff = 1 if self.body_error else 0
        return status_diff + body_diff + self.shape_diff.count + sum(1 for c in self.semantic if not c.ok)


def summarize_payload(payload: object, limit: int = 220) -> str:
    if payload is None:
        return "<non-JSON or empty>"
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= limit else text[:limit] + "…"


def evaluate(
    name: str,
    method: str,
    path: str,
    py: HttpResult,
    go: HttpResult,
    semantic: list[SemanticCheck] | None = None,
    requires_json: bool = True,
    notes: list[str] | None = None,
    ignore_prefixes: set[str] | None = None,
    route: str = "",
) -> EndpointResult:
    result = EndpointResult(
        name=name,
        method=method,
        path=path,
        py_status=py.status,
        go_status=go.status,
        semantic=semantic or [],
        notes=notes or [],
        py_preview=summarize_payload(py.payload),
        go_preview=summarize_payload(go.payload),
        requires_json=requires_json,
        route=route or path,
    )
    if requires_json and py.json_ok and go.json_ok:
        result.shape_diff = compare_shapes(py.payload, go.payload, ignore_prefixes)
    elif requires_json:
        problems = []
        if not py.json_ok:
            result.notes.append(f"python body: {py.error or 'unparsable'} — {py.raw[:120]!r}")
            problems.append(f"python={py.error or 'unparsable'}")
        if not go.json_ok:
            result.notes.append(f"go body: {go.error or 'unparsable'} — {go.raw[:120]!r}")
            problems.append(f"go={go.error or 'unparsable'}")
        result.body_error = "; ".join(problems)
    return result


def _ids(items: object, key: str) -> list[str]:
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get(key), str):
            out.append(item[key])
    return out


def _len(payload: object, dotted: str) -> int | None:
    value = values_at(payload, dotted)
    return len(value) if isinstance(value, list) else None


# ---------------------------------------------------------------------------
# extended read matrix (P3-BEHAV)
# ---------------------------------------------------------------------------

READ_FAILURE_SESSION_ID = "session_20990101_000000_deadbeef"


@dataclass
class ReadProbe:
    """One side-effect-free read route in the extended matrix.

    ``path`` is formatted per side (``{session}``, ``{queen}``, ``{skill}``,
    ``{colony}``); ``route`` is the canonical path shape used for distinct
    route coverage.  ``checks`` receives both decoded payloads and returns
    endpoint-specific semantic assertions; status and full shape comparison are
    added by the runner.
    """

    name: str
    path: str
    expect_status: int = 200
    checks: Callable[[object, object], list[SemanticCheck]] | None = None
    requires_json: bool = True
    notes: list[str] = field(default_factory=list)
    method: str = "GET"
    route: str = ""
    # Shape prefixes excluded from the recursive comparison for this probe
    # only (e.g. an events[] page whose contents move between two live
    # event streams; the pagination envelope is still compared in full).
    ignore_prefixes: set[str] = field(default_factory=set)


def _same_field(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = values_at(py, dotted), values_at(go, dotted)
    return SemanticCheck(label, pv == gv, f"python={pv!r} go={gv!r}")


def _same_nullability(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    """For live values: both null or both present; shape comparison checks type."""
    pv, gv = values_at(py, dotted), values_at(go, dotted)
    return SemanticCheck(label, (pv is None) == (gv is None), f"python={pv!r} go={gv!r}")


def _same_count(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = _len(py, dotted), _len(go, dotted)
    return SemanticCheck(label, pv is not None and pv == gv, f"python={pv} go={gv}")


def _empty_list(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = _len(py, dotted), _len(go, dotted)
    return SemanticCheck(label, pv == 0 and gv == 0, f"python={pv} go={gv}")


def _nonempty_list(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = _len(py, dotted), _len(go, dotted)
    return SemanticCheck(label, isinstance(pv, int) and pv > 0 and pv == gv, f"python={pv} go={gv}")


def _same_names(label: str, py: object, go: object, dotted: str, key: str = "name") -> SemanticCheck:
    pn = _ids(values_at(py, dotted), key)
    gn = _ids(values_at(go, dotted), key)
    missing = sorted(set(pn) - set(gn))
    extra = sorted(set(gn) - set(pn))
    detail = f"python={len(pn)} go={len(gn)}"
    if missing or extra:
        detail += f"；python 独有 {missing[:6]}；go 独有 {extra[:6]}"
    return SemanticCheck(label, set(pn) == set(gn), detail)


def _same_payload(label: str, py: object, go: object) -> SemanticCheck:
    return SemanticCheck(
        label,
        py == go,
        f"python={summarize_payload(py, 120)} go={summarize_payload(go, 120)}",
    )


def _same_error(py: object, go: object, label: str = "error 相同") -> SemanticCheck:
    pv, gv = values_at(py, "error"), values_at(go, "error")
    ok = isinstance(pv, str) and pv == gv
    return SemanticCheck(label, ok, f"python={pv!r} go={gv!r}")


def _keys_equal(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = values_at(py, dotted), values_at(go, dotted)
    pk = sorted(pv) if isinstance(pv, dict) else None
    gk = sorted(gv) if isinstance(gv, dict) else None
    return SemanticCheck(label, pk is not None and pk == gk, f"python={pk} go={gk}")


def _is_number(label: str, py: object, go: object, dotted: str) -> SemanticCheck:
    pv, gv = values_at(py, dotted), values_at(go, dotted)
    ok = (
        isinstance(pv, (int, float))
        and not isinstance(pv, bool)
        and isinstance(gv, (int, float))
        and not isinstance(gv, bool)
    )
    return SemanticCheck(label, ok, f"python={type(pv).__name__} go={type(gv).__name__}")


def _field_checks(*fields: str) -> Callable[[object, object], list[SemanticCheck]]:
    return lambda py, go: [_same_field(field, py, go, field) for field in fields]


def _count_checks(*paths: str) -> Callable[[object, object], list[SemanticCheck]]:
    return lambda py, go: [_same_count(f"{path} 数量相同", py, go, path) for path in paths]


def _empty_checks(*paths: str) -> Callable[[object, object], list[SemanticCheck]]:
    return lambda py, go: [_empty_list(f"{path} 为空", py, go, path) for path in paths]


def _error_checks() -> Callable[[object, object], list[SemanticCheck]]:
    return lambda py, go: [_same_error(py, go)]


def _browser_status_checks(py: object, go: object) -> list[SemanticCheck]:
    """Stable bridge fields; ``uptime_ms`` is a per-process clock."""
    return [
        _same_field("bridge 相同", py, go, "bridge"),
        _same_field("connected 相同", py, go, "connected"),
        _same_count("connections 数量相同", py, go, "connections"),
        _same_nullability("extension_version 同时存在或同时为 null", py, go, "extension_version"),
        _same_nullability("last_pong_age_ms 同时存在或同时为 null", py, go, "last_pong_age_ms"),
        _same_field("health 相同", py, go, "health"),
        _is_number("uptime_ms 两边都是数字", py, go, "uptime_ms"),
    ]


def _colony_skills_checks(py: object, go: object) -> list[SemanticCheck]:
    """Catalog membership, not the per-home ``base_dir``/``location`` paths."""
    p_names = _ids(values_at(py, "skills"), "name")
    g_names = _ids(values_at(go, "skills"), "name")
    missing = sorted(set(p_names) - set(g_names))
    extra = sorted(set(g_names) - set(p_names))
    detail = f"python={len(p_names)} go={len(g_names)}"
    if missing or extra:
        detail += f"；python 独有 {missing[:6]}；go 独有 {extra[:6]}"
    return [
        _same_count("skills 数量相同", py, go, "skills"),
        SemanticCheck("skills 名称集合相同", set(p_names) == set(g_names), detail),
        SemanticCheck("skills 排序相同", p_names == g_names, f"python={p_names[:6]} go={g_names[:6]}"),
    ]


def _tool_catalog(payload: object) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Flatten ``mcp_servers[].tools[]`` into server/tool -> description."""
    descriptions: dict[str, str] = {}
    servers: dict[str, list[str]] = {}
    raw = values_at(payload, "mcp_servers")
    if isinstance(raw, list):
        for server in raw:
            if not isinstance(server, dict):
                continue
            server_name = str(server.get("name") or "")
            tools_raw = server.get("tools")
            tools = tools_raw if isinstance(tools_raw, list) else []
            names: list[str] = []
            for tool in tools:
                if not isinstance(tool, dict):
                    continue
                tool_name = str(tool.get("name") or "")
                if not tool_name:
                    continue
                names.append(tool_name)
                descriptions[f"{server_name}/{tool_name}"] = str(tool.get("description") or "")
            servers[server_name] = names
    return descriptions, servers


def _tool_names(payload: object, key: str) -> list[str]:
    return _ids(values_at(payload, key), "name")


def _tool_descriptions(payload: object, key: str = "tools") -> dict[str, str]:
    items = values_at(payload, key)
    out: dict[str, str] = {}
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                out[item["name"]] = str(item.get("description") or "")
    return out


def _startup_status_checks(py: object, go: object) -> list[SemanticCheck]:
    p_history = _len(py, "history")
    g_history = _len(go, "history")
    p_items = values_at(py, "history")
    g_items = values_at(go, "history")
    p_stages = [item.get("stage") for item in (p_items if isinstance(p_items, list) else []) if isinstance(item, dict)]
    g_stages = [item.get("stage") for item in (g_items if isinstance(g_items, list) else []) if isinstance(item, dict)]
    return [
        SemanticCheck(
            "ready 两边都为 true",
            values_at(py, "ready") is True and values_at(go, "ready") is True,
            f"python={values_at(py, 'ready')!r} go={values_at(go, 'ready')!r}",
        ),
        _same_field("stage 相同", py, go, "stage"),
        SemanticCheck(
            "history 非空",
            isinstance(p_history, int) and p_history > 0 and isinstance(g_history, int) and g_history > 0,
            f"python={p_history} go={g_history}",
        ),
        SemanticCheck(
            "history 到达 Queen ready",
            "Queen ready" in p_stages and "Queen ready" in g_stages,
            f"python={p_stages[-1:]!r} go={g_stages[-1:]!r}",
        ),
    ]


def _llm_sections_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _same_field("llm.provider 相同", py, go, "llm.provider"),
        _same_field("llm.model 相同", py, go, "llm.model"),
        _same_field("judge 槽位相同", py, go, "judge"),
        _same_field("vision_fallback 槽位相同", py, go, "vision_fallback"),
        _same_field("worker_llm 槽位相同", py, go, "worker_llm"),
    ]


def _features_checks(py: object, go: object) -> list[SemanticCheck]:
    p_raw, g_raw = values_at(py, "features"), values_at(go, "features")
    pv = p_raw if isinstance(p_raw, dict) else {}
    gv = g_raw if isinstance(g_raw, dict) else {}
    ok = isinstance(p_raw, dict) and isinstance(g_raw, dict) and set(pv) == set(gv)
    all_bool = (
        ok
        and all(isinstance(value, bool) for value in pv.values())
        and all(isinstance(value, bool) for value in gv.values())
    )
    return [
        SemanticCheck("feature 名称集合相同", ok, f"python={sorted(pv)} go={sorted(gv)}"),
        SemanticCheck("feature 值都是布尔", all_bool, f"python={sorted(pv.values()) if ok else None} go={sorted(gv.values()) if ok else None}"),
    ]


def _config_models_checks(py: object, go: object) -> list[SemanticCheck]:
    p_raw, g_raw = values_at(py, "models"), values_at(go, "models")
    pm = p_raw if isinstance(p_raw, dict) else {}
    gm = g_raw if isinstance(g_raw, dict) else {}
    ok = isinstance(p_raw, dict) and isinstance(g_raw, dict) and set(pm) == set(gm)
    checks = [
        SemanticCheck(
            "provider 集合相同",
            ok,
            f"python={sorted(pm)} go={sorted(gm)}",
        )
    ]
    if not ok:
        return checks
    for provider in sorted(pm):
        p_items = pm[provider] if isinstance(pm[provider], list) else []
        g_items = gm[provider] if isinstance(gm[provider], list) else []
        pids = [item.get("id") for item in p_items if isinstance(item, dict)]
        gids = [item.get("id") for item in g_items if isinstance(item, dict)]
        checks.append(
            SemanticCheck(
                f"{provider} 模型 id 集合相同",
                set(pids) == set(gids),
                f"python={len(pids)} go={len(gids)}",
            )
        )
    return checks


def _config_memory_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _same_field("recall_mode 相同", py, go, "memory.recall_mode"),
        _same_field("recall_modes 相同", py, go, "memory.recall_modes"),
        _same_field("reflection_model 相同", py, go, "memory.reflection_model"),
        _same_field("reflection_models 相同", py, go, "memory.reflection_models"),
    ]


def _rate_limits_checks(py: object, go: object) -> list[SemanticCheck]:
    p_raw, g_raw = values_at(py, "limits"), values_at(go, "limits")
    pl = p_raw if isinstance(p_raw, list) else []
    gl = g_raw if isinstance(g_raw, list) else []
    p_keys = {(item.get("platform"), item.get("action_type")) for item in pl if isinstance(item, dict)}
    g_keys = {(item.get("platform"), item.get("action_type")) for item in gl if isinstance(item, dict)}
    numeric = all(
        isinstance(item.get(field), (int, float)) and not isinstance(item.get(field), bool)
        for item in [*pl, *gl]
        if isinstance(item, dict)
        for field in ("daily", "hourly")
    )
    return [
        _same_count("limit 数量相同", py, go, "limits"),
        SemanticCheck(
            "(platform, action_type) 集合相同",
            p_keys == g_keys,
            f"python={len(p_keys)} go={len(g_keys)}",
        ),
        SemanticCheck("daily/hourly 都是数字", numeric),
    ]


def _oauth_status_checks(py: object, go: object) -> list[SemanticCheck]:
    pv, gv = values_at(py, "has_aden_key"), values_at(go, "has_aden_key")
    return [
        SemanticCheck("has_aden_key 相同", pv is gv, f"python={pv!r} go={gv!r}"),
        _keys_equal("accounts_by_provider 键相同", py, go, "accounts_by_provider"),
        _is_number("fetched_at 是数字", py, go, "fetched_at"),
    ]


def _skill_scopes_checks(profile_ids: set[str]) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        pq = _ids(values_at(py, "queens"), "id")
        gq = _ids(values_at(go, "queens"), "id")
        return [
            SemanticCheck("queen 作用域集合相同", set(pq) == set(gq), f"python={len(pq)} go={len(gq)}"),
            SemanticCheck(
                "queen 作用域是 profiles 的子集",
                set(pq).issubset(profile_ids) and set(gq).issubset(profile_ids),
                f"profiles={len(profile_ids)} python={len(pq)} go={len(gq)}",
            ),
            _empty_list("colonies 为空", py, go, "colonies"),
        ]

    return checks


def _skill_detail_checks(skill: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        p_body, g_body = values_at(py, "body"), values_at(go, "body")
        return [
            SemanticCheck(
                "name 回显正确",
                values_at(py, "name") == skill and values_at(go, "name") == skill,
                f"python={values_at(py, 'name')!r} go={values_at(go, 'name')!r}",
            ),
            SemanticCheck(
                "body 非空且长度相同",
                isinstance(p_body, str) and isinstance(g_body, str) and bool(p_body) and len(p_body) == len(g_body),
                f"python={len(p_body) if isinstance(p_body, str) else None} go={len(g_body) if isinstance(g_body, str) else None}",
            ),
        ]

    return checks


def _queen_overview_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            SemanticCheck(
                "queen_id 回显正确",
                values_at(py, "queen_id") == queen and values_at(go, "queen_id") == queen,
                f"python={values_at(py, 'queen_id')!r} go={values_at(go, 'queen_id')!r}",
            ),
            _same_field("sessions.count 相同", py, go, "sessions.count"),
            _same_field("memory.count 相同", py, go, "memory.count"),
        ]

    return checks


def _queen_profile_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        p_name, g_name = values_at(py, "name"), values_at(go, "name")
        return [
            SemanticCheck(
                "id 回显正确",
                values_at(py, "id") == queen and values_at(go, "id") == queen,
                f"python={values_at(py, 'id')!r} go={values_at(go, 'id')!r}",
            ),
            SemanticCheck(
                "name 相同且非空",
                isinstance(p_name, str) and bool(p_name) and p_name == g_name,
                f"python={p_name!r} go={g_name!r}",
            ),
            _same_field("title 相同", py, go, "title"),
        ]

    return checks


def _queen_llm_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        p_model, g_model = values_at(py, "default_model"), values_at(go, "default_model")
        return [
            SemanticCheck(
                "queen_id 回显正确",
                values_at(py, "queen_id") == queen and values_at(go, "queen_id") == queen,
                f"python={values_at(py, 'queen_id')!r} go={values_at(go, 'queen_id')!r}",
            ),
            SemanticCheck(
                "default_model 相同且非空",
                isinstance(p_model, str) and bool(p_model) and p_model == g_model,
                f"python={p_model!r} go={g_model!r}",
            ),
            _same_field("section 相同", py, go, "section"),
        ]

    return checks


def _queen_persona_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _same_field("persona.name 相同", py, go, "persona.name"),
        _same_field("core_traits 相同", py, go, "persona.core_traits"),
        _same_count("behavior_triggers 数量相同", py, go, "persona.behavior_triggers"),
    ]


def _queen_soul_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            SemanticCheck(
                "queen_id 回显正确",
                values_at(py, "queen_id") == queen and values_at(go, "queen_id") == queen,
                f"python={values_at(py, 'queen_id')!r} go={values_at(go, 'queen_id')!r}",
            ),
            _same_field("enabled 相同", py, go, "enabled"),
        ]

    return checks


def _queen_skills_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            SemanticCheck(
                "queen_id 回显正确",
                values_at(py, "queen_id") == queen and values_at(go, "queen_id") == queen,
                f"python={values_at(py, 'queen_id')!r} go={values_at(go, 'queen_id')!r}",
            ),
            _nonempty_list("skills 非空", py, go, "skills"),
            _same_names("skill 名称集合相同", py, go, "skills"),
        ]

    return checks


def _queen_skill_body_checks(skill: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        p_body, g_body = values_at(py, "body"), values_at(go, "body")
        return [
            SemanticCheck(
                "body 非空且长度相同",
                isinstance(p_body, str) and isinstance(g_body, str) and bool(p_body) and len(p_body) == len(g_body),
                f"python={len(p_body) if isinstance(p_body, str) else None} go={len(g_body) if isinstance(g_body, str) else None}",
            ),
            SemanticCheck(
                "base_dir 指向该 skill",
                str(values_at(py, "base_dir", )).endswith(skill) and str(values_at(go, "base_dir")).endswith(skill),
                f"python={values_at(py, 'base_dir')!r} go={values_at(go, 'base_dir')!r}",
            ),
        ]

    return checks


def _history_checks(py_sid: str, go_sid: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        pids = _ids(values_at(py, "sessions"), "session_id")
        gids = _ids(values_at(go, "sessions"), "session_id")
        return [
            _same_count("sessions 数量相同", py, go, "sessions"),
            SemanticCheck(
                "刚建的会话出现在两侧列表",
                py_sid in pids and go_sid in gids,
                f"python={py_sid in pids} go={go_sid in gids}",
            ),
        ]

    return checks


def _live_tools_checks(py_sid: str, go_sid: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            _nonempty_list("actual_tools 非空", py, go, "actual_tools"),
            _same_names("工具名称集合相同", py, go, "actual_tools"),
            _same_field("phase 相同", py, go, "phase"),
            SemanticCheck(
                "session_id 各自回显",
                values_at(py, "session_id") == py_sid and values_at(go, "session_id") == go_sid,
                f"python={values_at(py, 'session_id')!r} go={values_at(go, 'session_id')!r}",
            ),
        ]

    return checks


def _active_session_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        SemanticCheck(
            "active session 为 null",
            values_at(py, "session") is None and values_at(go, "session") is None,
            f"python={values_at(py, 'session')!r} go={values_at(go, 'session')!r}",
        )
    ]


def _janitor_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        SemanticCheck(
            "report 为 null",
            values_at(py, "report") is None and values_at(go, "report") is None,
            f"python={values_at(py, 'report')!r} go={values_at(go, 'report')!r}",
        )
    ]


def _browser_tabs_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _same_field("available 相同", py, go, "available"),
        _same_field("reason 相同", py, go, "reason"),
        _empty_list("tabs 为空", py, go, "tabs"),
    ]


def _browser_contexts_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _empty_list("contexts 为空", py, go, "contexts"),
        _same_field("count 相同", py, go, "count"),
    ]


def _tasks_missing_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _same_error(py, go),
        _empty_list("tasks 为空", py, go, "tasks"),
    ]


def _runtime_logs_checks(py: object, go: object) -> list[SemanticCheck]:
    """``/api/runtime-logs`` envelope: boot id string + entries array."""
    p_boot, g_boot = values_at(py, "boot"), values_at(go, "boot")
    p_entries, g_entries = values_at(py, "entries"), values_at(go, "entries")
    return [
        SemanticCheck(
            "boot 是非空字符串",
            isinstance(p_boot, str) and bool(p_boot) and isinstance(g_boot, str) and bool(g_boot),
            f"python={typename(p_boot)} go={typename(g_boot)}",
        ),
        SemanticCheck(
            "entries 都是数组",
            isinstance(p_entries, list) and isinstance(g_entries, list),
            f"python={_len(py, 'entries')} go={_len(go, 'entries')}",
        ),
    ]


def _events_history_checks(limit: int, cursor: bool = False) -> Callable[[object, object], list[SemanticCheck]]:
    """Pagination envelope for ``/api/sessions/{id}/events/history``.

    Tail pages only assert the envelope: event counts and byte offsets move
    with each side's own event stream, so comparing their values would report
    a timing artifact instead of a contract difference.  Cursor pages read the
    same ``before_offset=0`` boundary on both sides, so there the empty-page
    semantics are asserted exactly.
    """

    def checks(py: object, go: object) -> list[SemanticCheck]:
        p_events, g_events = values_at(py, "events"), values_at(go, "events")
        p_returned, g_returned = values_at(py, "returned"), values_at(go, "returned")
        p_total, g_total = values_at(py, "total"), values_at(go, "total")
        out = [
            _same_field(f"limit 为 {limit}", py, go, "limit"),
            SemanticCheck(
                "events 都是数组",
                isinstance(p_events, list) and isinstance(g_events, list),
                f"python={typename(p_events)} go={typename(g_events)}",
            ),
            SemanticCheck(
                "returned 都是数字",
                isinstance(p_returned, int) and isinstance(g_returned, int),
                f"python={p_returned!r} go={g_returned!r}",
            ),
            SemanticCheck(
                "start_offset / start_index 都是数字",
                isinstance(values_at(py, "start_offset"), int)
                and isinstance(values_at(go, "start_offset"), int)
                and isinstance(values_at(py, "start_index"), int)
                and isinstance(values_at(go, "start_index"), int),
            ),
            _same_field("has_more_older 相同", py, go, "has_more_older"),
            _same_field("truncated 相同", py, go, "truncated"),
        ]
        if cursor:
            out.extend(
                [
                    _same_field("游标页 total 为 -1", py, go, "total"),
                    _same_field("游标页 returned 为 0", py, go, "returned"),
                    _empty_list("游标页 events 为空", py, go, "events"),
                ]
            )
        else:
            out.extend(
                [
                    SemanticCheck(
                        "0 <= returned <= limit",
                        isinstance(p_returned, int)
                        and isinstance(g_returned, int)
                        and 0 <= p_returned <= limit
                        and 0 <= g_returned <= limit,
                        f"python={p_returned} go={g_returned}",
                    ),
                    SemanticCheck(
                        "total 都是数字",
                        isinstance(p_total, int) and isinstance(g_total, int),
                        f"python={p_total!r} go={g_total!r}",
                    ),
                ]
            )
        return out

    return checks


def _memory_history_checks(path: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            SemanticCheck(
                "path 回显正确",
                values_at(py, "path") == path and values_at(go, "path") == path,
                f"python={values_at(py, 'path')!r} go={values_at(go, 'path')!r}",
            ),
            _empty_list("changes 为空", py, go, "changes"),
        ]

    return checks


def _skill_scopes_queen_checks(queen: str) -> Callable[[object, object], list[SemanticCheck]]:
    def checks(py: object, go: object) -> list[SemanticCheck]:
        pq = _ids(values_at(py, "queens"), "id")
        gq = _ids(values_at(go, "queens"), "id")
        return [
            SemanticCheck(
                "queens 含请求的 queen",
                queen in pq and queen in gq,
                f"python={pq} go={gq}",
            ),
            _empty_list("colonies 为空", py, go, "colonies"),
        ]

    return checks


def _workers_page_checks(py: object, go: object) -> list[SemanticCheck]:
    return [_empty_list("workers 为空", py, go, "workers")]


def _missing_events_history_checks(
    py_sid: str, go_sid: str, limit: int
) -> Callable[[object, object], list[SemanticCheck]]:
    """An absent session's ``events/history`` must be a well-formed empty page."""

    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            _same_field(f"limit 为 {limit}", py, go, "limit"),
            _empty_list("events 为空", py, go, "events"),
            SemanticCheck(
                "total 为 0",
                values_at(py, "total") == 0 and values_at(go, "total") == 0,
                f"python={values_at(py, 'total')!r} go={values_at(go, 'total')!r}",
            ),
            SemanticCheck(
                "returned 为 0",
                values_at(py, "returned") == 0 and values_at(go, "returned") == 0,
                f"python={values_at(py, 'returned')!r} go={values_at(go, 'returned')!r}",
            ),
            SemanticCheck(
                "start_offset 为 0",
                values_at(py, "start_offset") == 0 and values_at(go, "start_offset") == 0,
                f"python={values_at(py, 'start_offset')!r} go={values_at(go, 'start_offset')!r}",
            ),
            SemanticCheck(
                "has_more_older 为 false",
                values_at(py, "has_more_older") is False and values_at(go, "has_more_older") is False,
                f"python={values_at(py, 'has_more_older')!r} go={values_at(go, 'has_more_older')!r}",
            ),
            SemanticCheck(
                "session_id 各自回显",
                values_at(py, "session_id") == py_sid and values_at(go, "session_id") == go_sid,
                f"python={values_at(py, 'session_id')!r} go={values_at(go, 'session_id')!r}",
            ),
        ]

    return checks


def _events_cursor_empty_checks(limit: int) -> Callable[[object, object], list[SemanticCheck]]:
    """Cursor pages before the first line: empty page, total=-1, start_index=1."""

    def checks(py: object, go: object) -> list[SemanticCheck]:
        return [
            _same_field(f"limit 为 {limit}", py, go, "limit"),
            _same_field("游标页 total 为 -1", py, go, "total"),
            _same_field("游标页 returned 为 0", py, go, "returned"),
            _empty_list("游标页 events 为空", py, go, "events"),
            _same_field("start_index 为 1", py, go, "start_index"),
            _same_field("start_offset 为 0", py, go, "start_offset"),
            _same_field("has_more_older 为 false", py, go, "has_more_older"),
        ]

    return checks


def _runtime_logs_full_buffer_checks(py: object, go: object) -> list[SemanticCheck]:
    """A boot-mismatched cursor falls back to the whole buffer (seq starts at 1)."""
    p_entries = values_at(py, "entries")
    g_entries = values_at(go, "entries")
    p_first = p_entries[0].get("seq") if isinstance(p_entries, list) and p_entries and isinstance(p_entries[0], dict) else None
    g_first = g_entries[0].get("seq") if isinstance(g_entries, list) and g_entries and isinstance(g_entries[0], dict) else None
    p_boot, g_boot = values_at(py, "boot"), values_at(go, "boot")
    return [
        SemanticCheck(
            "两侧 boot 都是非空字符串",
            isinstance(p_boot, str) and bool(p_boot) and isinstance(g_boot, str) and bool(g_boot),
            f"python={p_boot!r} go={g_boot!r}",
        ),
        SemanticCheck(
            "两侧都有日志条目",
            isinstance(p_entries, list) and bool(p_entries) and isinstance(g_entries, list) and bool(g_entries),
            f"python={_len(py, 'entries')} go={_len(go, 'entries')}",
        ),
        SemanticCheck(
            "首个条目 seq 为 1",
            p_first == 1 and g_first == 1,
            f"python={p_first!r} go={g_first!r}",
        ),
    ]


def _browser_status_session_checks(py: object, go: object) -> list[SemanticCheck]:
    """Browser status with a session filter: bridge fields plus active_tab."""
    return _browser_status_checks(py, go) + [
        SemanticCheck(
            "active_tab 都为 null",
            values_at(py, "active_tab") is None and values_at(go, "active_tab") is None,
            f"python={values_at(py, 'active_tab')!r} go={values_at(go, 'active_tab')!r}",
        )
    ]



def _colony_changes_checks(py: object, go: object) -> list[SemanticCheck]:
    return [
        _empty_list("covered 为空", py, go, "covered"),
        _keys_equal("tables 为空", py, go, "tables"),
        _same_field("truncated 相同", py, go, "truncated"),
    ]


# ---------------------------------------------------------------------------
# parts on disk
# ---------------------------------------------------------------------------


def find_parts(home: Path, session_id: str) -> list[dict]:
    candidates = sorted(home.glob(f"**/sessions/{session_id}/conversations/parts/*.json"))
    if not candidates:
        candidates = sorted(home.glob(f"**/{session_id}/**/conversations/parts/*.json"))
    parts = []
    for path in candidates:
        try:
            decoded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(decoded, dict):
            decoded["_file"] = path.name
            parts.append(decoded)
    parts.sort(key=lambda p: (p.get("seq") if isinstance(p.get("seq"), int) else 0, p["_file"]))
    return parts


def wait_for_reply(
    home: Path,
    session_id: str,
    token: str,
    deadline: float,
) -> list[dict]:
    """Poll the parts directory until an assistant part carries ``token``.

    Python writes a kickoff greeting part right after the session is created,
    so "an assistant part appeared" is not enough to identify the answer to
    this turn; the token pins it to the reply.
    """
    needle = token.lower()
    while time.time() < deadline:
        parts = find_parts(home, session_id)
        for part in parts:
            if part.get("role") != "assistant":
                continue
            if needle in str(part.get("content", "")).lower():
                return parts
        time.sleep(0.4)
    return find_parts(home, session_id)


def pick_reply(parts: list[dict], token: str) -> str:
    needle = token.lower()
    for part in reversed(parts):
        if part.get("role") == "assistant" and needle in str(part.get("content", "")).lower():
            return str(part.get("content", ""))
    assistant = [p for p in parts if p.get("role") == "assistant"]
    return str(assistant[-1].get("content", "")) if assistant else ""


# ---------------------------------------------------------------------------
# main harness
# ---------------------------------------------------------------------------


class Harness:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.root = Path(args.workdir).expanduser() if args.workdir else Path(
            os.environ.get("TMPDIR", "/tmp")
        ) / f"hive-parity-{os.getpid()}"
        self.results: list[EndpointResult] = []
        self.flow: dict[str, Any] = {}
        self.findings: list[tuple[int, str, str]] = []
        self.notes: list[str] = []
        self.crashes: list[dict[str, Any]] = []
        self.phases: list[dict[str, Any]] = []
        self.evidence: dict[str, Any] = {}
        self.extensions: ExtensionRegistry | None = None
        self.py: Side | None = None
        self.go: Side | None = None
        self.env_file = Path(args.env_file).expanduser()
        # Measured read routes that do NOT reach parity on this checkout, and
        # read routes that a fresh seeded home cannot exercise at all.  Both are
        # reported separately; neither is silently dropped or counted as PASS.
        self.read_gaps: list[dict[str, Any]] = []
        self.unsupported_reads: list[dict[str, Any]] = []
        # Routes in the gap probe that measured equal on this run. They stay in
        # the probe list (so a regression re-registers them) but are reported as
        # verified-equal instead of as gaps.
        self.closed_read_gaps: list[dict[str, Any]] = []

    # -- setup -------------------------------------------------------------

    def prepare(self) -> None:
        if not (REPO_ROOT / "core" / "framework" / "cli.py").is_file():
            raise ParityError(f"cannot find the Python hive checkout under {REPO_ROOT}")
        go_dir = Path(self.args.go_dir).expanduser()
        if not (go_dir / "cmd" / "hive").is_dir():
            raise ParityError(f"cannot find the Go hive checkout under {go_dir}")
        binary = Path(self.args.go_binary).expanduser()
        if not self.args.no_build:
            build_go_binary(go_dir, binary)
        if not binary.is_file():
            raise ParityError(f"Go binary missing: {binary} (run without --no-build)")

        try:
            self.extensions = load_registry(Path(self.args.extensions).expanduser(), repo_root=REPO_ROOT)
        except RegistryError as exc:
            raise ParityError(f"event taxonomy extension registry is invalid:\n{exc}") from exc

        file_env = load_env_file(self.env_file)
        if LLM_KEY_ENV not in os.environ and LLM_KEY_ENV in file_env:
            os.environ[LLM_KEY_ENV] = file_env[LLM_KEY_ENV]
        if not os.environ.get(LLM_KEY_ENV):
            raise ParityError(
                f"{LLM_KEY_ENV} is not set and not present in {self.env_file}. "
                "The chat-flow half of this harness needs a real key; use --skip-flow for endpoints only."
            )

        self.root.mkdir(parents=True, exist_ok=True)
        py_home, py_key = make_home(self.root, "python-home", LLM_KEY_ENV)
        go_home, go_key = make_home(self.root, "go-home", LLM_KEY_ENV)

        py_port = self.args.port_python or free_port()
        go_port = self.args.port_go or free_port()
        while go_port == py_port:
            go_port = free_port()

        self.py = Side("python", "Python hive", py_port, py_home, self.root / "logs" / "python.log")
        self.go = Side("go", "Go hive", go_port, go_home, self.root / "logs" / "go.log")

        base_env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "HIVE_HOME",
                "HIVE_CREDENTIAL_KEY",
                "HIVE_RUNTIME_PORT",
                "HIVE_DESKTOP_TOKEN",
            }
        }
        base_env["PYTHONUNBUFFERED"] = "1"

        py_env = dict(base_env)
        py_env["HIVE_HOME"] = str(py_home)
        py_env["HIVE_CREDENTIAL_KEY"] = py_key

        go_env = dict(base_env)
        go_env["HIVE_HOME"] = str(go_home)
        go_env["HIVE_CREDENTIAL_KEY"] = go_key

        # /api/health/resources moves from its pre-sample shape to the sampled
        # contract on the first tick.  The default 15 s cadence made the read
        # probe compare pre-sample vs sampled depending on startup timing, so
        # both sides use a short fixed cadence and the probe waits for
        # available=true before comparing the sampled shape.
        py_env["HIVE_RESOURCE_INTERVAL_S"] = "0.5"
        go_env["HIVE_RESOURCE_INTERVAL_S"] = "0.5"

        uv = shutil.which("uv")
        if uv is None:
            raise ParityError("uv is not on PATH; the Python side is started with `uv run --offline hive`")

        py_argv = [uv, "run", "--offline", "hive", "serve", "--host", "127.0.0.1", "--port", str(py_port)]
        go_argv = [str(binary), "serve", "--host", "127.0.0.1", "--port", str(go_port)]

        print(f"[parity] python home: {py_home}")
        print(f"[parity] go home:     {go_home}")
        print(f"[parity] ports: python={py_port} go={go_port}")

        self.py.argv, self.py.cwd, self.py.env = py_argv, REPO_ROOT, py_env
        self.go.argv, self.go.cwd, self.go.env = go_argv, go_dir, go_env
        self.py.started_at = time.time()
        spawn(self.py)
        self.go.started_at = time.time()
        spawn(self.go)

        self.wait_both_healthy()

        self.py.version = self.read_version([uv, "run", "--offline", "hive", "--version"], REPO_ROOT, py_env)
        self.go.version = self.read_version([str(binary), "--version"], go_dir, go_env)

    def wait_both_healthy(self, timeout: float = MAX_HEALTH_WAIT_S) -> None:
        """Poll both servers in one loop so each records its own boot latency."""
        sides = [side for side in (self.py, self.go) if side is not None]
        pending = {side.key: side for side in sides}
        deadline = time.time() + timeout
        last_error: dict[str, str] = {}
        while pending and time.time() < deadline:
            for key, side in list(pending.items()):
                if side.process is not None and side.process.poll() is not None:
                    raise ParityError(
                        f"{side.label} exited with code {side.process.returncode} before /api/health.\n"
                        f"log tail:\n{log_tail(side.log_path)}"
                    )
                result = http_request("GET", f"{side.base_url}/api/health", timeout=5)
                if result.status == 200 and isinstance(result.payload, dict):
                    side.start_seconds = round(time.time() - side.started_at, 2)
                    pending.pop(key)
                else:
                    last_error[key] = result.error or f"HTTP {result.status}"
            if pending:
                time.sleep(0.25)
        if pending:
            details = ", ".join(f"{side.label}: {last_error.get(side.key, 'timeout')}" for side in pending.values())
            raise ParityError(f"servers did not become healthy within {timeout:.0f}s ({details})")

    def read_version(self, argv: list[str], cwd: Path, env: dict[str, str]) -> str:
        try:
            proc = subprocess.run(
                argv, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=120
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"<version failed: {exc}>"
        text = (proc.stdout + proc.stderr).strip().splitlines()
        # --version also drags LiteLLM warnings onto stderr; pick the real line.
        for line in text:
            stripped = line.strip()
            if re.match(r"^hive\s+\d+\.\d+", stripped):
                return stripped
        return text[-1] if text else f"<empty, rc={proc.returncode}>"

    # -- probing -----------------------------------------------------------

    def record_crashes(self) -> bool:
        """Record a side that exited mid-run; returns True when one is found.

        Without this, a crashed server surfaces only as a wall of status 0 —
        the interesting evidence (the process exit code and the log tail that
        explains it) is lost when the temp HIVE_HOMEs are cleaned up.
        """
        seen = {crash["side"] for crash in self.crashes}
        found = False
        for side in (self.py, self.go):
            if side is None or side.key in seen:
                continue
            if side.process is None or side.process.poll() is None:
                continue
            self.crashes.append(
                {
                    "side": side.key,
                    "label": side.label,
                    "returncode": side.process.returncode,
                    "log": log_tail(side.log_path, 40),
                }
            )
            found = True
        return found

    def get(self, side: Side, path: str, timeout: float = 60.0) -> HttpResult:
        return http_request("GET", side.base_url + path, timeout=timeout)

    def wait_for_opening_block(self, side: Side, session_id: str, want: int = 5, timeout: float = 30.0) -> None:
        """Wait (bounded) until the session's history carries its opening block.

        A freshly created session writes five opening events (queen identity,
        session-start reminder, loop start, first iteration, context usage).
        The Python queen loop writes them just after the create response, so a
        history read that races it sees a one-event prefix and reports a false
        shape diff against the Go side, which writes the block synchronously.
        Waiting for the settled block removes the race without weakening the
        comparison: a side that never reaches it still diffs below.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            result = self.get(side, f"/api/sessions/{session_id}/events/history")
            total = values_at(result.payload, "total")
            if isinstance(total, int) and total >= want:
                return
            time.sleep(0.25)

    def probe_static(self) -> None:
        assert self.py and self.go
        py, go = self.py, self.go

        # 1. /api/health
        p, g = self.get(py, "/api/health"), self.get(go, "/api/health")
        self.results.append(
            evaluate(
                "健康检查", "GET", "/api/health", p, g,
                [
                    SemanticCheck("status == 'ok'", values_at(p.payload, "status") == "ok" and values_at(g.payload, "status") == "ok",
                                  f"python={values_at(p.payload, 'status')!r} go={values_at(g.payload, 'status')!r}"),
                ],
                # resources.avail_mb / renderers appear only under memory pressure;
                # they are environment readings, not an API contract.
                ignore_prefixes={"resources."},
            )
        )

        # 2. /api/config/llm
        p, g = self.get(py, "/api/config/llm"), self.get(go, "/api/config/llm")
        checks = []
        for field_name in ("provider", "model"):
            pv, gv = values_at(p.payload, field_name), values_at(g.payload, field_name)
            checks.append(SemanticCheck(f"{field_name} 相同", pv == gv, f"python={pv!r} go={gv!r}"))
        checks.append(
            SemanticCheck(
                "has_api_key 两边都为 true",
                values_at(p.payload, "has_api_key") is True and values_at(g.payload, "has_api_key") is True,
                f"python={values_at(p.payload, 'has_api_key')!r} go={values_at(g.payload, 'has_api_key')!r}",
            )
        )
        self.results.append(evaluate("LLM 配置", "GET", "/api/config/llm", p, g, checks))

        # 3. /api/credentials
        p, g = self.get(py, "/api/credentials"), self.get(go, "/api/credentials")
        self.results.append(
            evaluate(
                "凭据列表", "GET", "/api/credentials", p, g,
                [
                    SemanticCheck("credentials 是数组", isinstance(values_at(p.payload, "credentials"), list) and isinstance(values_at(g.payload, "credentials"), list)),
                    SemanticCheck("credential 数量相同", _len(p.payload, "credentials") == _len(g.payload, "credentials"),
                                  f"python={_len(p.payload, 'credentials')} go={_len(g.payload, 'credentials')}"),
                ],
            )
        )

        # 4. /api/credentials/specs
        p, g = self.get(py, "/api/credentials/specs"), self.get(go, "/api/credentials/specs")
        p_ids, g_ids = _ids(values_at(p.payload, "specs"), "credential_id"), _ids(values_at(g.payload, "specs"), "credential_id")
        missing = sorted(set(p_ids) - set(g_ids))
        checks = [
            SemanticCheck(
                "specs 数量相同",
                len(p_ids) == len(g_ids),
                f"python={len(p_ids)} go={len(g_ids)}",
            ),
            SemanticCheck(
                "credential_id 集合相同",
                set(p_ids) == set(g_ids),
                f"python 独有 {len(missing)} 个" + (f"：{', '.join(missing[:8])}" if missing else ""),
            ),
        ]
        self.results.append(
            evaluate("凭据规格目录", "GET", "/api/credentials/specs", p, g, checks)
        )

        # 5. /api/queen/profiles
        p, g = self.get(py, "/api/queen/profiles"), self.get(go, "/api/queen/profiles")
        p_q, g_q = _ids(values_at(p.payload, "queens"), "id"), _ids(values_at(g.payload, "queens"), "id")
        self.results.append(
            evaluate(
                "Queen 档案", "GET", "/api/queen/profiles", p, g,
                [
                    SemanticCheck("queen 数量相同", len(p_q) == len(g_q), f"python={len(p_q)} go={len(g_q)}"),
                    SemanticCheck("queen id 集合相同", set(p_q) == set(g_q),
                                  "python 独有 " + ", ".join(sorted(set(p_q) - set(g_q))[:6]) if set(p_q) != set(g_q) else ""),
                ],
            )
        )

        # 6. /api/models  (no JSON implementation on either side; unknown
        # /api/* paths fall through to the SPA handler when a frontend dist is
        # present — Python serves it from disk, Go from the embedded stage)
        p, g = self.get(py, "/api/models"), self.get(go, "/api/models")
        self.results.append(
            evaluate(
                "模型列表（占位）", "GET", "/api/models", p, g,
                [SemanticCheck("两边对 /api/models 的状态一致", p.status == g.status, f"python={p.status} go={g.status}")],
                requires_json=False,
                notes=["两边都没有 /api/models 的 JSON 实现；未注册路径由 SPA fallback 返回 index.html 200，真实端点名为 /api/models/overview"],
            )
        )

        # 7. /api/models/overview
        p, g = self.get(py, "/api/models/overview"), self.get(go, "/api/models/overview")
        checks = [
            SemanticCheck(
                "llm 槽位 provider/model 相同",
                values_at(p.payload, "slots.llm.provider") == values_at(g.payload, "slots.llm.provider")
                and values_at(p.payload, "slots.llm.model") == values_at(g.payload, "slots.llm.model"),
                f"python={values_at(p.payload, 'slots.llm')!r} go={values_at(g.payload, 'slots.llm')!r}",
            ),
        ]
        self.results.append(evaluate("模型总览", "GET", "/api/models/overview", p, g, checks))

        # 8. /api/org-chart (no JSON implementation on either side; this read
        # exercises the contract's SPA catch-all path shape "<spa>")
        p, g = self.get(py, "/api/org-chart"), self.get(go, "/api/org-chart")
        self.results.append(
            evaluate(
                "组织架构图（SPA fallback）", "GET", "/api/org-chart", p, g,
                [
                    SemanticCheck(
                        "SPA fallback 两侧都返回 200",
                        p.status == 200 and g.status == 200,
                        f"python={p.status} go={g.status}",
                    ),
                    SemanticCheck(
                        "SPA fallback 两侧都是 HTML 文档",
                        "<html" in p.raw.lower() and "<html" in g.raw.lower(),
                        f"python={len(p.raw)}B go={len(g.raw)}B",
                    ),
                    SemanticCheck(
                        "SPA fallback index 内容相同",
                        bool(p.raw) and p.raw == g.raw,
                        f"python={len(p.raw)}B go={len(g.raw)}B",
                    ),
                ],
                requires_json=False,
                route="<spa>",
                notes=["未注册路径由 SPA fallback 返回 index.html 200；两侧 index 逐字节相同"],
            )
        )

        # 9. /api/skills
        p, g = self.get(py, "/api/skills"), self.get(go, "/api/skills")
        p_skills, g_skills = _ids(values_at(p.payload, "skills"), "name"), _ids(values_at(g.payload, "skills"), "name")
        self.results.append(
            evaluate(
                "技能目录", "GET", "/api/skills", p, g,
                [
                    SemanticCheck("skill 数量相同", len(p_skills) == len(g_skills), f"python={len(p_skills)} go={len(g_skills)}"),
                    # Same count is not enough: a missing skill replaced by a
                    # different one must fail here, not hide behind the total.
                    SemanticCheck(
                        "skill 名称集合相同",
                        set(p_skills) == set(g_skills),
                        "python 独有 " + ", ".join(sorted(set(p_skills) - set(g_skills))[:6])
                        + "｜go 独有 " + ", ".join(sorted(set(g_skills) - set(p_skills))[:6]),
                    ),
                ],
            )
        )

        # 10. /api/mcp/servers
        p, g = self.get(py, "/api/mcp/servers"), self.get(go, "/api/mcp/servers")
        p_srv, g_srv = _ids(values_at(p.payload, "servers"), "name"), _ids(values_at(g.payload, "servers"), "name")
        self.results.append(
            evaluate(
                "MCP 服务器", "GET", "/api/mcp/servers", p, g,
                [
                    SemanticCheck("server 名称集合相同", set(p_srv) == set(g_srv),
                                  f"python={len(p_srv)} go={len(g_srv)}"),
                ],
            )
        )

    # -- extended side-effect-free read matrix (P3-BEHAV) ------------------

    def _read_context(self) -> tuple[dict[str, str], dict[str, str]]:
        """Resolve the ids the read matrix templates need, per side.

        Everything is derived from the seeded session/home: the session id and
        queen id come from POST /api/sessions, the skill name is the first name
        present on both /api/skills responses.  Nothing is hardcoded; when a
        needed fixture is absent the affected routes are recorded as
        unsupported instead of being given a fake input.
        """
        assert self.py and self.go
        py_sid = self.flow.get("py_sid")
        go_sid = self.flow.get("go_sid")
        if not (isinstance(py_sid, str) and isinstance(go_sid, str)):
            raise ParityError("extended read probes need a created session on both sides")

        py_profiles = self.get(self.py, "/api/queen/profiles")
        go_profiles = self.get(self.go, "/api/queen/profiles")
        py_ids = set(_ids(values_at(py_profiles.payload, "queens"), "id"))
        go_ids = set(_ids(values_at(go_profiles.payload, "queens"), "id"))
        common_queens = sorted(py_ids & go_ids)
        py_queen = self.flow.get("py_queen")
        go_queen = self.flow.get("go_queen")
        if not (isinstance(py_queen, str) and isinstance(go_queen, str)):
            if not common_queens:
                raise ParityError("extended read probes need a queen profile on both sides")
            py_queen = py_queen or common_queens[0]
            go_queen = go_queen or common_queens[0]
        self._read_profile_ids = py_ids
        self._read_py_sid = py_sid
        self._read_go_sid = go_sid
        self._read_queen = str(py_queen)

        ps = self.get(self.py, "/api/skills")
        gs = self.get(self.go, "/api/skills")
        py_skills = _ids(values_at(ps.payload, "skills"), "name")
        go_skills = _ids(values_at(gs.payload, "skills"), "name")
        common_skills = sorted(set(py_skills) & set(go_skills))
        skill = common_skills[0] if common_skills else ""
        # A second shared skill lets the detail/body probes cover a different
        # file than the first; both names are derived, never hardcoded.
        skill2 = common_skills[1] if len(common_skills) > 1 else ""
        if not skill:
            self.unsupported_reads.append(
                {
                    "name": "技能详情 / Queen 技能正文",
                    "method": "GET",
                    "path": "/api/skills/{name}、/api/queen/{id}/skills/{name}/body",
                    "route": "",
                    "status": "-",
                    "reason": "两侧没有共同的 skill 名称可供选择；不伪造 skill fixture",
                }
            )

        return (
            {"session": py_sid, "queen": str(py_queen), "skill": skill, "skill2": skill2, "colony": str(py_queen)},
            {"session": go_sid, "queen": str(go_queen), "skill": skill, "skill2": skill2, "colony": str(go_queen)},
        )

    def _read_cases(self, skill: str, skill2: str = "") -> list[ReadProbe]:
        """The bounded side-effect-free matrix.

        Every GET here is safe on a fresh seeded home: static config/catalog
        reads, the seeded session's read surface, empty-state colony reads, and
        fixed 4xx envelopes for missing objects.  SSE/HEAD probes are added by
        ``probe_extended_reads``.  Routes that need a write, a real worker, a
        spawned colony, or an LLM turn are deliberately absent.
        """
        cases: list[ReadProbe] = [
            ReadProbe("启动状态", "/api/startup-status", checks=_startup_status_checks),
            ReadProbe("LLM 槽位配置", "/api/config/llm-sections", checks=_llm_sections_checks),
            ReadProbe(
                "外部技能路径",
                "/api/config/external-skills",
                checks=_count_checks("paths", "resolved", "suggestions"),
            ),
            ReadProbe("Provider 库", "/api/config/provider-library", checks=lambda py, go: [_same_payload("library 相同", values_at(py, "library"), values_at(go, "library"))]),
            ReadProbe("功能开关", "/api/config/features", checks=_features_checks),
            ReadProbe(
                "模型目录",
                "/api/config/models",
                checks=_config_models_checks,
                notes=["只比较 provider/model 集合与类型；价格字段 5.0 vs 5 已登记为 NV-02 值差异"],
            ),
            ReadProbe("记忆设置", "/api/config/memory", checks=_config_memory_checks),
            ReadProbe("速率限制", "/api/config/rate-limits", checks=_rate_limits_checks),
            ReadProbe("用户档案", "/api/config/profile", checks=_field_checks("displayName", "about", "density", "theme", "prompt_library_sort")),
            ReadProbe("Sentinel 配置", "/api/config/sentinel", checks=lambda py, go: [_same_payload("sentinel 相同", values_at(py, "sentinel"), values_at(go, "sentinel"))]),
            ReadProbe("OAuth 状态", "/api/credentials/oauth-status", checks=_oauth_status_checks),
            ReadProbe("Sentinel 凭据状态", "/api/sentinel/credentials", checks=lambda py, go: [_same_payload("凭据状态相同", py, go)]),
            ReadProbe("技能作用域", "/api/skills/scopes", checks=_skill_scopes_checks(getattr(self, "_read_profile_ids", set()))),
            ReadProbe("提示词目录", "/api/prompts", checks=_empty_checks("prompts")),
            ReadProbe("记忆目录", "/api/memories", checks=_empty_checks("memories")),
            ReadProbe("已退休记忆", "/api/memories/retired", checks=_empty_checks("retired")),
            ReadProbe("频道目录", "/api/channels", checks=_empty_checks("channels")),
            ReadProbe("Claude Code Queens", "/api/claude-code-queens", checks=_empty_checks("queens")),
            ReadProbe("能力发现", "/api/discover", checks=lambda py, go: [_same_payload("discover 为空对象", py, go)]),
            ReadProbe("Colony 列表", "/api/colonies/tools-index", checks=_empty_checks("colonies")),
            ReadProbe("已移除 Queen", "/api/queen/removed", checks=_empty_checks("queens")),
            ReadProbe("Queen 总览", "/api/queen/{queen}/overview", checks=_queen_overview_checks(getattr(self, "_read_queen", ""))),
            ReadProbe("Queen 档案详情", "/api/queen/{queen}/profile", checks=_queen_profile_checks(getattr(self, "_read_queen", ""))),
            ReadProbe("Queen 模型槽位", "/api/queen/{queen}/llm", checks=_queen_llm_checks(getattr(self, "_read_queen", ""))),
            ReadProbe("Queen 人格", "/api/queen/{queen}/persona", checks=_queen_persona_checks),
            ReadProbe("Queen Soul", "/api/queen/{queen}/soul", checks=_queen_soul_checks(getattr(self, "_read_queen", ""))),
            ReadProbe("Queen 技能目录", "/api/queen/{queen}/skills", checks=_queen_skills_checks(getattr(self, "_read_queen", ""))),
            ReadProbe("浏览器标签", "/api/browser/tabs", checks=_browser_tabs_checks),
            ReadProbe(
                "浏览器上下文",
                "/api/browser/contexts",
                checks=_browser_contexts_checks,
                notes=["已登记空态差异：Python available=true/count=0，Go available=false/reason；本探针只断言列表为空与 count 相同"],
            ),
            ReadProbe("Janitor 报告", "/api/maintenance/janitor/report", checks=_janitor_checks),
            ReadProbe("会话历史", "/api/sessions/history", checks=_history_checks(getattr(self, "_read_py_sid", ""), getattr(self, "_read_go_sid", ""))),
            ReadProbe("会话可调用工具", "/api/sessions/{session}/live_tools", checks=_live_tools_checks(getattr(self, "_read_py_sid", ""), getattr(self, "_read_go_sid", ""))),
            ReadProbe("会话触发器", "/api/sessions/{session}/triggers", checks=_empty_checks("triggers")),
            ReadProbe("会话 Worker 列表", "/api/sessions/{session}/workers", checks=_empty_checks("workers")),
            ReadProbe("待批准技能安装", "/api/sessions/{session}/skill-installs", checks=_empty_checks("requests")),
            ReadProbe("Colony 会话列表", "/api/colonies/{colony}/sessions", checks=_empty_checks("sessions")),
            ReadProbe("Colony 活动会话", "/api/colonies/{colony}/active-session", checks=_active_session_checks),
            ReadProbe("Colony 数据表", "/api/colonies/{colony}/data/tables", checks=_empty_checks("tables")),
            ReadProbe("Colony 数据变更", "/api/colonies/{colony}/data/changes?since=0", checks=lambda py, go: [_empty_list("covered 为空", py, go, "covered"), _keys_equal("tables 为空", py, go, "tables"), _same_field("truncated 相同", py, go, "truncated")]),
            # Read routes whose registered-gap probes measured equal: they move
            # into the PASS matrix with value-level checks instead of staying
            # outside it as "closed" evidence.
            ReadProbe("浏览器桥状态", "/api/browser/status", checks=_browser_status_checks),
            ReadProbe(
                "会话 Colony 技能目录",
                "/api/sessions/{session}/colony/skills",
                checks=_colony_skills_checks,
            ),
            ReadProbe(
                "Worker reap 时间线-不存在",
                "/api/sessions/{session}/workers/probe-missing/reap-timeline",
                expect_status=404,
                checks=_error_checks(),
                route="/api/sessions/{}/workers/{}/reap-timeline",
            ),
            # Read-only coverage added on lane/api-read-expand: runtime log
            # reads, history pagination/cursor branches, path-boundary
            # envelopes, and the remaining fixed-input error envelopes.
            ReadProbe("运行日志", "/api/runtime-logs", checks=_runtime_logs_checks),
            ReadProbe(
                "运行日志-游标重置",
                "/api/runtime-logs?after=0&boot=probe-boot",
                checks=_runtime_logs_checks,
                route="/api/runtime-logs",
                notes=["boot 不匹配时两侧都把 after 重置为 0，再返回本次启动的日志"],
            ),
            ReadProbe(
                "运行日志-非法游标",
                "/api/runtime-logs?after=notanint",
                checks=_runtime_logs_checks,
                route="/api/runtime-logs",
                notes=["非法 after 解析失败时回落为 0"],
            ),
            ReadProbe(
                "事件历史-尾页",
                "/api/sessions/{session}/events/history?limit=5",
                checks=_events_history_checks(5),
                route="/api/sessions/{}/events/history",
                ignore_prefixes={"events[]"},
                notes=["只断言分页 envelope；events[] 条数与字节偏移随各自事件流变化，不比较数值"],
            ),
            ReadProbe(
                "事件历史-limit 零值",
                "/api/sessions/{session}/events/history?limit=0",
                checks=_events_history_checks(500),
                route="/api/sessions/{}/events/history",
                ignore_prefixes={"events[]"},
                notes=["limit=0 按默认值 500 处理"],
            ),
            ReadProbe(
                "事件历史-limit 超上限",
                "/api/sessions/{session}/events/history?limit=99999",
                checks=_events_history_checks(10000),
                route="/api/sessions/{}/events/history",
                ignore_prefixes={"events[]"},
                notes=["limit 上限 10000"],
            ),
            ReadProbe(
                "事件历史-limit 非法",
                "/api/sessions/{session}/events/history?limit=notanint",
                checks=_events_history_checks(500),
                route="/api/sessions/{}/events/history",
                ignore_prefixes={"events[]"},
                notes=["非法 limit 回落到默认值 500"],
            ),
            ReadProbe(
                "事件历史-游标页",
                "/api/sessions/{session}/events/history?limit=5&before_offset=0",
                checks=_events_history_checks(5, cursor=True),
                route="/api/sessions/{}/events/history",
                notes=["before_offset=0 是文件起点，两侧都返回空页且 total=-1"],
            ),
            ReadProbe(
                "事件历史-游标页默认 limit",
                "/api/sessions/{session}/events/history?before_offset=0&before_index=1",
                checks=_events_history_checks(500, cursor=True),
                route="/api/sessions/{}/events/history",
            ),
            ReadProbe(
                "记忆历史-缺失路径",
                "/api/memories/history?path=probe-missing.md",
                checks=_memory_history_checks("probe-missing.md"),
                route="/api/memories/history",
            ),
            ReadProbe(
                "记忆历史-子路径缺失",
                "/api/memories/history?path=sub/probe-missing.md",
                checks=_memory_history_checks("sub/probe-missing.md"),
                route="/api/memories/history",
            ),
            ReadProbe(
                "Colony 数据变更-增量游标",
                "/api/colonies/{colony}/data/changes?since=1",
                checks=_colony_changes_checks,
                route="/api/colonies/{}/data/changes",
            ),
            ReadProbe(
                "Colony 数据变更-非法游标",
                "/api/colonies/{colony}/data/changes?since=notanint",
                expect_status=400,
                checks=_error_checks(),
                route="/api/colonies/{}/data/changes",
            ),
            ReadProbe(
                "会话 Worker 列表-limit",
                "/api/sessions/{session}/workers?limit=1",
                checks=_workers_page_checks,
                route="/api/sessions/{}/workers",
            ),
            ReadProbe(
                "会话 Worker 列表-offset",
                "/api/sessions/{session}/workers?offset=999",
                checks=_workers_page_checks,
                route="/api/sessions/{}/workers",
            ),
            ReadProbe(
                "技能作用域-queen 过滤",
                "/api/skills/scopes?queen_id={queen}",
                checks=_skill_scopes_queen_checks(getattr(self, "_read_queen", "")),
                route="/api/skills/scopes",
            ),
            # Read-only expansion (lane/api-read-full): fixed-input branches on
            # already-probed routes.  Each case is either a 404/empty-state read
            # of an absent object or a query branch whose handler is exercised
            # without writing anything.
            ReadProbe("会话快照-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/snapshot", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/snapshot"),
            ReadProbe("会话统计-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/stats", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/stats"),
            ReadProbe(
                "会话事件历史-不存在",
                f"/api/sessions/{READ_FAILURE_SESSION_ID}/events/history",
                checks=_missing_events_history_checks(READ_FAILURE_SESSION_ID, READ_FAILURE_SESSION_ID, 500),
                route="/api/sessions/{}/events/history",
                notes=["不存在的会话返回空页（total=0），不是 404；两侧一致"],
            ),
            ReadProbe(
                "会话事件历史-不存在-limit",
                f"/api/sessions/{READ_FAILURE_SESSION_ID}/events/history?limit=5",
                checks=_missing_events_history_checks(READ_FAILURE_SESSION_ID, READ_FAILURE_SESSION_ID, 5),
                route="/api/sessions/{}/events/history",
            ),
            ReadProbe("会话可调用工具-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/live_tools", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/live_tools"),
            ReadProbe("会话触发器-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/triggers", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/triggers"),
            ReadProbe("会话 Worker 列表-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/workers", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/workers"),
            ReadProbe("待批准技能安装-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/skill-installs", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/skill-installs"),
            ReadProbe("Colony 技能目录-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/colony/skills", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/colony/skills"),
            ReadProbe("会话 Colony 工具目录-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/colony/tools", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/colony/tools"),
            ReadProbe("Queen 总览-不存在", "/api/queen/probe-missing/overview", expect_status=404, checks=_error_checks(), route="/api/queen/{}/overview"),
            ReadProbe("Queen 档案详情-不存在", "/api/queen/probe-missing/profile", expect_status=404, checks=_error_checks(), route="/api/queen/{}/profile"),
            ReadProbe("Queen 模型槽位-不存在", "/api/queen/probe-missing/llm", expect_status=404, checks=_error_checks(), route="/api/queen/{}/llm"),
            ReadProbe("Queen 人格-不存在", "/api/queen/probe-missing/persona", expect_status=404, checks=_error_checks(), route="/api/queen/{}/persona"),
            ReadProbe("Queen Soul-不存在", "/api/queen/probe-missing/soul", expect_status=404, checks=_error_checks(), route="/api/queen/{}/soul"),
            ReadProbe("Queen 技能目录-不存在", "/api/queen/probe-missing/skills", expect_status=404, checks=_error_checks(), route="/api/queen/{}/skills"),
            ReadProbe("Queen 工具库-不存在", "/api/queen/probe-missing/tools", expect_status=404, checks=_error_checks(), route="/api/queen/{}/tools"),
            ReadProbe(
                "Queen 技能正文-Queen不存在",
                "/api/queen/probe-missing/skills/probe-skill/body",
                expect_status=404,
                checks=_error_checks(),
                route="/api/queen/{}/skills/{}/body",
            ),
            ReadProbe(
                "浏览器桥状态-session 过滤",
                "/api/browser/status?session_id={session}",
                checks=_browser_status_session_checks,
                route="/api/browser/status",
                notes=["带 session_id 时额外返回 active_tab；无连接时两侧都为 null"],
            ),
            ReadProbe(
                "浏览器上下文-session 过滤",
                "/api/browser/contexts?session_id={session}",
                checks=_browser_contexts_checks,
                route="/api/browser/contexts",
            ),
            ReadProbe(
                "浏览器标签-session 过滤",
                "/api/browser/tabs?session_id={session}",
                checks=_browser_tabs_checks,
                route="/api/browser/tabs",
            ),
            ReadProbe(
                "运行日志-after 负值",
                "/api/runtime-logs?after=-1",
                checks=_runtime_logs_full_buffer_checks,
                route="/api/runtime-logs",
                notes=["缺省 boot 与本次启动不一致时 after 重置为 0，两侧都返回完整缓冲区"],
            ),
            ReadProbe(
                "运行日志-boot 空值",
                "/api/runtime-logs?after=0&boot=",
                checks=_runtime_logs_full_buffer_checks,
                route="/api/runtime-logs",
            ),
            ReadProbe(
                "会话历史-limit=1",
                "/api/sessions/history?limit=1",
                checks=_history_checks(getattr(self, "_read_py_sid", ""), getattr(self, "_read_go_sid", "")),
                route="/api/sessions/history",
                notes=["该处理器不接受分页参数；两侧都忽略 limit 并回显同一批会话"],
            ),
            ReadProbe(
                "会话历史-offset=1",
                "/api/sessions/history?offset=1",
                checks=_history_checks(getattr(self, "_read_py_sid", ""), getattr(self, "_read_go_sid", "")),
                route="/api/sessions/history",
                notes=["该处理器不接受分页参数；两侧都忽略 offset"],
            ),
            ReadProbe(
                "会话历史-limit 非法",
                "/api/sessions/history?limit=notanint",
                checks=_history_checks(getattr(self, "_read_py_sid", ""), getattr(self, "_read_go_sid", "")),
                route="/api/sessions/history",
            ),
            ReadProbe(
                "事件历史-before_offset=1",
                "/api/sessions/{session}/events/history?before_offset=1",
                checks=_events_cursor_empty_checks(500),
                route="/api/sessions/{}/events/history",
            ),
            ReadProbe(
                "事件历史-before_index 非法",
                "/api/sessions/{session}/events/history?before_index=notanint",
                checks=_events_history_checks(500),
                route="/api/sessions/{}/events/history",
                ignore_prefixes={"events[]"},
                notes=["非法 before_index 回落到默认游标，分页 envelope 与尾页一致"],
            ),
            ReadProbe(
                "事件历史-游标起点零值",
                "/api/sessions/{session}/events/history?before_offset=0&before_index=0",
                checks=_events_cursor_empty_checks(500),
                route="/api/sessions/{}/events/history",
            ),
            ReadProbe(
                "技能作用域-Queen不存在",
                "/api/skills/scopes?queen_id=probe-missing",
                checks=_skill_scopes_checks(getattr(self, "_read_profile_ids", set())),
                route="/api/skills/scopes",
                notes=["未知 queen 过滤不改变作用域列表；两侧都返回全部 queen 作用域"],
            ),
            ReadProbe(
                "技能作用域-Queen 空值",
                "/api/skills/scopes?queen_id=",
                checks=_skill_scopes_checks(getattr(self, "_read_profile_ids", set())),
                route="/api/skills/scopes",
            ),
            ReadProbe("记忆历史-空路径", "/api/memories/history?path=", expect_status=400, checks=_error_checks(), route="/api/memories/history"),
            ReadProbe("记忆文件-空路径", "/api/memories/file?path=", expect_status=400, checks=_error_checks(), route="/api/memories/file"),
            ReadProbe("记忆历史-父路径", "/api/memories/history?path=..", expect_status=400, checks=_error_checks(), route="/api/memories/history"),
            ReadProbe("记忆文件-子路径父引用", "/api/memories/file?path=sub/../..", expect_status=400, checks=_error_checks(), route="/api/memories/file"),
            ReadProbe(
                "Colony 表行-limit 零值",
                "/api/colonies/{colony}/data/tables/probe_missing/rows?limit=0",
                expect_status=404,
                checks=_error_checks(),
                route="/api/colonies/{}/data/tables/{}/rows",
                notes=["limit=0 被夹到 1；无 tracker.db 时仍是 404"],
            ),
            ReadProbe(
                "Colony 表行-limit 非法",
                "/api/colonies/{colony}/data/tables/probe_missing/rows?limit=abc",
                expect_status=400,
                checks=_error_checks(),
                route="/api/colonies/{}/data/tables/{}/rows",
            ),
            ReadProbe(
                "Colony 数据变更-负游标",
                "/api/colonies/{colony}/data/changes?since=-1",
                checks=_colony_changes_checks,
                route="/api/colonies/{}/data/changes",
                notes=["since=-1 是初始游标语义：空 covered/tables，cursor=0"],
            ),
            ReadProbe(
                "会话 Worker 列表-limit 零值",
                "/api/sessions/{session}/workers?limit=0",
                checks=_workers_page_checks,
                route="/api/sessions/{}/workers",
            ),
            ReadProbe(
                "会话 Worker 列表-limit 非法",
                "/api/sessions/{session}/workers?limit=notanint",
                checks=_workers_page_checks,
                route="/api/sessions/{}/workers",
            ),
            ReadProbe(
                "会话 Worker 列表-offset 非法",
                "/api/sessions/{session}/workers?offset=notanint",
                checks=_workers_page_checks,
                route="/api/sessions/{}/workers",
            ),
            # Fixed failure envelopes: status + error text, no fixture writes.
            ReadProbe("记忆历史-缺路径", "/api/memories/history", expect_status=400, checks=_error_checks()),
            ReadProbe("Colony Worker 档案-不存在", "/api/colonies/{colony}/worker_profiles", expect_status=404, checks=_error_checks(), route="/api/colonies/{}/worker_profiles"),
            ReadProbe("Colony 通知-不存在", "/api/colony/{colony}/notifications", expect_status=404, checks=_error_checks(), route="/api/colony/{}/notifications"),
            ReadProbe("Colony 工具-不存在", "/api/colony/{colony}/tools", expect_status=404, checks=_error_checks(), route="/api/colony/{}/tools"),
            ReadProbe("Queen Mail-未授权", "/api/queen-mail/queens", expect_status=401, checks=_error_checks()),
            ReadProbe("记忆文件-不存在", "/api/memories/file?path=probe-missing.md", expect_status=404, checks=_error_checks(), route="/api/memories/file"),
            ReadProbe("模型端点-不存在", "/api/models/endpoints/probe-missing/models", expect_status=404, checks=_error_checks(), route="/api/models/endpoints/{}/models"),
            ReadProbe("用户头像-不存在", "/api/config/profile/avatar", expect_status=404, checks=_error_checks()),
            ReadProbe("Queen 头像-不存在", "/api/queen/{queen}/avatar", expect_status=404, checks=_error_checks(), route="/api/queen/{}/avatar"),
            ReadProbe("凭据-不存在", "/api/credentials/nope_probe", expect_status=404, checks=_error_checks(), route="/api/credentials/{}"),
            ReadProbe("技能-不存在", "/api/skills/does-not-exist-probe", expect_status=404, checks=_error_checks(), route="/api/skills/{}"),
            ReadProbe("会话-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}", expect_status=404, checks=_error_checks(), route="/api/sessions/{}"),
            ReadProbe("会话任务-不存在", f"/api/sessions/{READ_FAILURE_SESSION_ID}/tasks", expect_status=404, checks=_tasks_missing_checks, route="/api/sessions/{}/tasks"),
            ReadProbe("附件-不存在", "/api/sessions/{session}/attachment/nope.txt", expect_status=404, requires_json=False, route="/api/sessions/{}/attachment/{}", notes=["两侧均为 404 且无 JSON 错误体"]),
            ReadProbe("会话 Worker-不存在", "/api/sessions/{session}/workers/probe-missing", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/workers/{}"),
            ReadProbe("会话 Worker 会话-不存在", "/api/sessions/{session}/workers/probe-missing/conversation", expect_status=404, checks=_error_checks(), route="/api/sessions/{}/workers/{}/conversation"),
            ReadProbe("Queen 技能正文-不存在", "/api/queen/{queen}/skills/nope-skill/body", expect_status=404, checks=_error_checks(), route="/api/queen/{}/skills/{}/body"),
            ReadProbe("Colony 表行-无 tracker", "/api/colonies/{colony}/data/tables/probe_missing/rows", expect_status=404, checks=_error_checks(), route="/api/colonies/{}/data/tables/{}/rows"),
            ReadProbe("导入状态-非法 ID", "/api/colonies/import/status/probe-missing", expect_status=400, checks=_error_checks(), route="/api/colonies/import/status/{}"),
            ReadProbe("全局 CRM 状态", "/api/global/crm/status", expect_status=501, checks=_error_checks()),
            ReadProbe("全局数据表-未登录", "/api/global/data/tables", expect_status=401, checks=_error_checks()),
            ReadProbe("全局数据变更-未登录", "/api/global/data/changes", expect_status=401, checks=_error_checks()),
            ReadProbe("全局数据外键-未登录", "/api/global/data/foreign-keys", expect_status=401, checks=_error_checks()),
            ReadProbe("全局表行-未登录", "/api/global/data/tables/probe_missing/rows", expect_status=401, checks=_error_checks(), route="/api/global/data/tables/{}/rows"),
            ReadProbe("CRM 网格 schema-未登录", "/api/crm/grid/schema", expect_status=401, checks=_error_checks()),
            ReadProbe("CRM 实体-未登录", "/api/crm/grid/account/probe-missing", expect_status=401, checks=_error_checks(), route="/api/crm/grid/{}/{}"),
            ReadProbe("记忆文件-路径穿越", "/api/memories/file?path=../../etc/passwd", expect_status=400, checks=_error_checks(), route="/api/memories/file"),
            ReadProbe("记忆文件-子路径缺失", "/api/memories/file?path=sub/probe-missing.md", expect_status=404, checks=_error_checks(), route="/api/memories/file"),
            ReadProbe(
                "Claude Code 会话-不存在",
                "/api/claude-code-queens/{queen}/conversations/probe-missing",
                expect_status=404,
                checks=_error_checks(),
                route="/api/claude-code-queens/{}/conversations/{}",
            ),
        ]
        if skill:
            cases.extend(
                [
                    ReadProbe("技能详情", f"/api/skills/{skill}", checks=_skill_detail_checks(skill), route="/api/skills/{}"),
                    ReadProbe(
                        "Queen 技能正文",
                        f"/api/queen/{{queen}}/skills/{skill}/body",
                        checks=_queen_skill_body_checks(skill),
                        route="/api/queen/{}/skills/{}/body",
                    ),
                ]
            )
        if skill2:
            cases.extend(
                [
                    ReadProbe("技能详情-第二技能", f"/api/skills/{skill2}", checks=_skill_detail_checks(skill2), route="/api/skills/{}"),
                    ReadProbe(
                        "Queen 技能正文-第二技能",
                        f"/api/queen/{{queen}}/skills/{skill2}/body",
                        checks=_queen_skill_body_checks(skill2),
                        route="/api/queen/{}/skills/{}/body",
                    ),
                ]
            )
        return cases

    def _probe_read(self, case: ReadProbe, py_ctx: dict[str, str], go_ctx: dict[str, str]) -> None:
        assert self.py and self.go
        py_path = case.path.format(**py_ctx)
        go_path = case.path.format(**go_ctx)
        p = self.get(self.py, py_path)
        g = self.get(self.go, go_path)
        checks = [
            SemanticCheck(
                f"状态码为 {case.expect_status}",
                p.status == case.expect_status and g.status == case.expect_status,
                f"python={p.status} go={g.status}",
            )
        ]
        if case.checks is not None:
            checks.extend(case.checks(p.payload, g.payload))
        self.results.append(
            evaluate(
                case.name,
                case.method,
                case.path,
                p,
                g,
                checks,
                requires_json=case.requires_json,
                notes=list(case.notes),
                ignore_prefixes=case.ignore_prefixes or None,
                route=case.route or case.path,
            )
        )

    def _probe_stream_read(self, name: str, path: str, py_ctx: dict[str, str], go_ctx: dict[str, str]) -> None:
        """SSE reads: status and Content-Type only; the body is unbounded."""
        assert self.py and self.go
        ps, pc = self.probe_stream_status(self.py, path.format(**py_ctx))
        gs, gc = self.probe_stream_status(self.go, path.format(**go_ctx))
        checks = [
            SemanticCheck("状态码为 200", ps == 200 and gs == 200, f"python={ps} go={gs}"),
            SemanticCheck(
                "Content-Type 都声明 text/event-stream",
                "text/event-stream" in pc.lower() and "text/event-stream" in gc.lower(),
                f"python={pc!r} go={gc!r}",
            ),
        ]
        self.results.append(
            evaluate(
                name,
                "GET",
                path,
                HttpResult(status=ps, payload={}, raw=""),
                HttpResult(status=gs, payload={}, raw=""),
                checks,
                requires_json=False,
                route=path,
            )
        )

    def _probe_head_read(self, path: str) -> None:
        assert self.py and self.go
        p = http_request("HEAD", self.py.base_url + path, timeout=30)
        g = http_request("HEAD", self.go.base_url + path, timeout=30)
        checks = [
            SemanticCheck("状态码为 200", p.status == 200 and g.status == 200, f"python={p.status} go={g.status}"),
            SemanticCheck("HEAD 响应体为空", p.raw == "" and g.raw == "", f"python={len(p.raw)}B go={len(g.raw)}B"),
        ]
        self.results.append(
            evaluate(
                f"HEAD {path}",
                "HEAD",
                path,
                p,
                g,
                checks,
                requires_json=False,
                route=path,
            )
        )

    def _probe_runtime_logs_cursor(self) -> None:
        """Continue the log from each side's own boot id + last seq.

        ``after`` alone is ignored when ``boot`` is absent (the server resets
        the cursor), so this probe exercises the real continuation path: the
        first entry of the continuation page must be the entry whose seq was
        used as the cursor.  Each side reads its own boot id; the values are
        never compared across sides.
        """
        assert self.py and self.go
        pairs: list[tuple[int, HttpResult]] = []
        for side in (self.py, self.go):
            base = self.get(side, "/api/runtime-logs")
            boot = values_at(base.payload, "boot")
            entries = values_at(base.payload, "entries")
            last = (
                entries[-1].get("seq")
                if isinstance(entries, list) and entries and isinstance(entries[-1], dict)
                else None
            )
            if not isinstance(boot, str) or not isinstance(last, int):
                pairs.append((0, HttpResult(status=0, payload={}, raw="")))
                continue
            page = self.get(
                side,
                f"/api/runtime-logs?after={last - 1}&boot={urllib.parse.quote(boot, safe='')}",
            )
            pairs.append((last, page))
        (py_last, p), (go_last, g) = pairs
        p_entries = values_at(p.payload, "entries")
        g_entries = values_at(g.payload, "entries")
        p_first = p_entries[0].get("seq") if isinstance(p_entries, list) and p_entries and isinstance(p_entries[0], dict) else None
        g_first = g_entries[0].get("seq") if isinstance(g_entries, list) and g_entries and isinstance(g_entries[0], dict) else None
        checks = [
            SemanticCheck("两侧续读都是 200", p.status == 200 and g.status == 200, f"python={p.status} go={g.status}"),
            SemanticCheck(
                "续读至少返回一条",
                isinstance(p_entries, list) and bool(p_entries) and isinstance(g_entries, list) and bool(g_entries),
                f"python={_len(p.payload, 'entries')} go={_len(g.payload, 'entries')}",
            ),
            SemanticCheck(
                "续读首条 seq 与游标衔接",
                isinstance(py_last, int)
                and isinstance(go_last, int)
                and p_first == py_last
                and g_first == go_last,
                f"python={p_first!r}/{py_last!r} go={g_first!r}/{go_last!r}",
            ),
        ]
        self.results.append(
            evaluate(
                "运行日志-游标续读",
                "GET",
                "/api/runtime-logs?after=<last-1>&boot=<boot>",
                p,
                g,
                checks,
                route="/api/runtime-logs",
                notes=["两侧各用自己的 boot id 与最后 seq；不断言日志文本或条目数"],
            )
        )

    def probe_extended_reads(self) -> None:
        """Run the extended read matrix, then measure the registered gaps."""
        assert self.py and self.go
        py_ctx, go_ctx = self._read_context()
        for case in self._read_cases(py_ctx["skill"], py_ctx.get("skill2", "")):
            self._probe_read(case, py_ctx, go_ctx)
        self._probe_stream_read("会话列表事件流", "/api/sessions/live", py_ctx, go_ctx)
        self._probe_stream_read("会话 Worker 事件流", "/api/sessions/{session}/workers/stream", py_ctx, go_ctx)
        # These two handshakes were previously listed as unsupported; a live
        # probe shows both sides answer 200 + text/event-stream on a fresh
        # home, so they are measured like the other SSE routes instead.
        self._probe_stream_read("全局事件流", "/api/events/global", py_ctx, go_ctx)
        self._probe_stream_read("浏览器状态流", "/api/browser/status/stream", py_ctx, go_ctx)
        for path in (
            "/api/health",
            "/api/queen/profiles",
            "/api/sessions",
            "/api/skills",
            "/api/config/llm",
            "/api/models/overview",
            "/api/credentials",
            "/api/mcp/servers",
            "/api/startup-status",
            "/api/queen/{queen}/profile",
            "/api/browser/tabs",
            "/api/credentials/specs",
            "/api/queen/removed",
            "/api/memories",
            "/api/prompts",
            "/api/channels",
            "/api/discover",
            "/api/colonies/tools-index",
            "/api/browser/contexts",
            "/api/maintenance/janitor/report",
            "/api/runtime-logs",
        ):
            self._probe_head_read(path.format(**py_ctx))
        self._probe_runtime_logs_cursor()
        self.probe_read_gaps(py_ctx, go_ctx)
        self.probe_unsupported_reads(py_ctx, go_ctx)

    def _wait_resource_samples(self, timeout: float = 30.0) -> tuple[HttpResult, HttpResult]:
        """Poll ``/api/health/resources`` until both sides recorded a sample."""
        assert self.py and self.go
        deadline = time.time() + timeout
        p = self.get(self.py, "/api/health/resources")
        g = self.get(self.go, "/api/health/resources")
        while time.time() < deadline:
            if (
                isinstance(p.payload, dict)
                and isinstance(g.payload, dict)
                and p.payload.get("available") is True
                and g.payload.get("available") is True
            ):
                return p, g
            time.sleep(1.0)
            p = self.get(self.py, "/api/health/resources")
            g = self.get(self.go, "/api/health/resources")
        return p, g

    def probe_read_gaps(self, py_ctx: dict[str, str], go_ctx: dict[str, str]) -> None:
        """Measure read routes that are real gaps, with the observed evidence.

        These are not PASS results and they are not skipped: each is called on
        both sides and its status/shape/count/catalog/toolset difference is
        recorded.  A case that now measures equal moves to ``closed_read_gaps``
        (still reported, still probed every run) while a difference stays a
        registered gap with the observed evidence.
        """
        assert self.py and self.go
        gap_cases: list[tuple[str, str, str, str, str]] = [
            (
                "Queen 工具库（csv_sql 描述）",
                "/api/queen/{queen}/tools",
                "catalog",
                "Go 的 queen 工具目录成员/顺序与 Python 一致；唯一值差异是 csv_sql 的描述："
                "Python 宣称可用 DuckDB 执行 SQL，Go 标注该工具未在本构建移植"
                "（与 colony/tools 同一根因）",
                "/api/queen/{}/tools",
            ),
            (
                "健康资源采样（采样后契约）",
                "/api/health/resources",
                "resource",
                "两侧在首 tick 后都进入采样态；探针以 HIVE_RESOURCE_INTERVAL_S=0.5 固定节奏并等待 "
                "available=true，再比较采样后契约（psutil system 数值、context 的 sessions/"
                "active_workers/colonies/bridge_connected、扁平化历史字段）",
                "/api/health/resources",
            ),
            (
                "会话 Colony 工具目录（csv_sql）",
                "/api/sessions/{session}/colony/tools",
                "toolset",
                "Go 会话无 colony 运行时，路由改读会话目录的 queen 运行时投影（凭据门控 + "
                "参考 MCP 目录成员裁剪）；参考面 53 条中仅剩 csv_sql 未移植（DuckDB 依赖，"
                "upstream 仅目录展示），本构建实测返回 52 条可执行工具",
                "/api/sessions/{}/colony/tools",
            ),
        ]
        for name, path, kind, reason, route in gap_cases:
            if kind == "resource":
                p, g = self._wait_resource_samples()
            else:
                p = self.get(self.py, path.format(**py_ctx))
                g = self.get(self.go, path.format(**go_ctx))
            observed = ""
            is_gap = True
            if kind == "shape":
                diff = compare_shapes(p.payload, g.payload)
                observed = f"形状差异 {diff.count} 处"
                parts = []
                if diff.missing_in_go:
                    parts.append(f"仅 Python 有 {len(diff.missing_in_go)} 个字段（{', '.join(diff.missing_in_go[:3])}）")
                if diff.extra_in_go:
                    parts.append(f"仅 Go 有 {len(diff.extra_in_go)} 个字段（{', '.join(diff.extra_in_go[:3])}）")
                if diff.type_mismatch:
                    parts.append(f"类型不一致 {len(diff.type_mismatch)} 处")
                if parts:
                    observed += "：" + "；".join(parts)
                is_gap = diff.count > 0
            elif kind == "catalog":
                p_desc, p_servers = _tool_catalog(p.payload)
                g_desc, g_servers = _tool_catalog(g.payload)
                missing = sorted(set(p_desc) - set(g_desc))
                extra = sorted(set(g_desc) - set(p_desc))
                desc_diff = sorted(k for k in set(p_desc) & set(g_desc) if p_desc[k] != g_desc[k])
                structural: list[str] = []
                if p_servers != g_servers:
                    structural.append("mcp_servers 成员/顺序不同")
                for field_name in (
                    "enabled_mcp_tools",
                    "categories",
                    "lifecycle",
                    "synthetic",
                    "connected_providers",
                    "is_role_default",
                    "stale",
                ):
                    if values_at(p.payload, field_name) != values_at(g.payload, field_name):
                        structural.append(f"{field_name} 不同")
                observed = f"工具 {len(p_desc)}/{len(g_desc)} 个"
                if missing:
                    observed += f"；仅 Python {missing[:4]}"
                if extra:
                    observed += f"；仅 Go {extra[:4]}"
                if desc_diff:
                    observed += f"；描述差异 {desc_diff[:4]}"
                if structural:
                    observed += "；" + "、".join(structural[:4])
                is_gap = bool(missing or extra or desc_diff or structural)
            elif kind == "resource":
                p_available = values_at(p.payload, "available")
                g_available = values_at(g.payload, "available")
                if p_available is not True or g_available is not True:
                    observed = (
                        f"30s 内未进入采样态：Python available={p_available!r} / "
                        f"Go available={g_available!r}"
                    )
                    is_gap = True
                else:
                    diff = compare_shapes(p.payload, g.payload)
                    observed = f"采样后形状差异 {diff.count} 处"
                    parts = []
                    if diff.missing_in_go:
                        parts.append(f"仅 Python 有 {len(diff.missing_in_go)} 个字段（{', '.join(diff.missing_in_go[:3])}）")
                    if diff.extra_in_go:
                        parts.append(f"仅 Go 有 {len(diff.extra_in_go)} 个字段（{', '.join(diff.extra_in_go[:3])}）")
                    if diff.type_mismatch:
                        parts.append(f"类型不一致 {len(diff.type_mismatch)} 处")
                    if parts:
                        observed += "：" + "；".join(parts)
                    is_gap = diff.count > 0
            elif kind == "status":
                observed = f"状态码 Python {p.status} / Go {g.status}"
                is_gap = p.status != g.status
            elif kind == "count":
                key = path.rsplit("/", 1)[-1]
                p_items = values_at(p.payload, key)
                g_items = values_at(g.payload, key)
                observed = (
                    f"Python {len(p_items) if isinstance(p_items, list) else 'n/a'} / "
                    f"Go {len(g_items) if isinstance(g_items, list) else 'n/a'} 条"
                )
                is_gap = not (
                    isinstance(p_items, list)
                    and isinstance(g_items, list)
                    and len(p_items) == len(g_items)
                )
            elif kind == "toolset":
                p_names = _tool_names(p.payload, "tools")
                g_names = _tool_names(g.payload, "tools")
                missing = sorted(set(p_names) - set(g_names))
                extra = sorted(set(g_names) - set(p_names))
                p_desc = _tool_descriptions(p.payload)
                g_desc = _tool_descriptions(g.payload)
                desc_diff = sorted(n for n in set(p_desc) & set(g_desc) if p_desc[n] != g_desc[n])
                common_p = [n for n in p_names if n in set(g_names)]
                common_g = [n for n in g_names if n in set(p_names)]
                observed = f"Python {len(p_names)} / Go {len(g_names)} 条"
                if missing:
                    observed += f"；仅 Python {missing[:4]}"
                if extra:
                    observed += f"；仅 Go {extra[:4]}"
                if desc_diff:
                    observed += f"；同名工具描述差异 {desc_diff[:4]}"
                if common_p != common_g:
                    observed += "；同名工具顺序不同"
                is_gap = bool(missing or extra or desc_diff or common_p != common_g)
            record = {
                "name": name,
                "method": "GET",
                "path": path,
                "route": route,
                "py_status": p.status,
                "go_status": g.status,
                "observed": observed,
                "reason": reason,
                "severity": 85,
            }
            if is_gap:
                self.read_gaps.append(record)
            else:
                # Not counted as PASS (it is outside the endpoint matrix), but
                # the same measurement is kept: if it drifts again the route
                # returns to read_gaps with the fresh evidence.
                self.closed_read_gaps.append(record)

    def probe_unsupported_reads(self, py_ctx: dict[str, str], go_ctx: dict[str, str]) -> None:
        """Read routes that a fresh headless home cannot exercise honestly.

        Empty today: the two SSE handshakes that used to live here
        (``/api/events/global`` and ``/api/browser/status/stream``) are now
        measured by ``probe_extended_reads`` — both sides answer 200 with
        ``text/event-stream``, so an unsupported entry would understate real
        coverage.  The mechanism stays for future routes that need a fixture
        this home cannot provide.
        """
        assert self.py and self.go
        cases: list[tuple[str, str, str, str]] = []
        for name, path, route, reason in cases:
            ps, pc = self.probe_stream_status(self.py, path.format(**py_ctx))
            gs, gc = self.probe_stream_status(self.go, path.format(**go_ctx))
            self.unsupported_reads.append(
                {
                    "name": name,
                    "method": "GET",
                    "path": path,
                    "route": route,
                    "status": f"Python {ps} / Go {gs}",
                    "reason": reason,
                }
            )

    def contract_get_shapes(self) -> set[str]:
        """Path shapes of the Python contract's GET routes (``<spa>`` included)."""
        contract = REPO_ROOT / "go_hive" / "contracts" / "api-routes.json"
        try:
            data = json.loads(contract.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return set()
        routes = data.get("python", {}).get("routes", [])
        shapes = set()
        for route in routes:
            if route.get("method") != "GET":
                continue
            shape = str(route.get("path_shape") or "")
            if shape and shape != "{}":
                shapes.add(shape)
        return shapes

    @staticmethod
    def _normalized_route(route: str) -> str:
        return re.sub(r"\{[^}]+\}", "{}", (route or "").split("?", 1)[0])

    def route_coverage_sets(self) -> tuple[set[str], set[str], set[str]]:
        """(PASS matrix routes, registered-gap routes, closed-gap routes)."""
        matrix = {
            self._normalized_route(result.route or result.path)
            for result in self.results
            if result.method in ("GET", "HEAD")
            and result.py_status > 0
            and result.go_status > 0
        }
        gaps = {
            self._normalized_route(str(gap.get("route") or gap.get("path") or ""))
            for gap in self.read_gaps
            if int(gap.get("py_status") or 0) > 0 and int(gap.get("go_status") or 0) > 0
        }
        closed = {
            self._normalized_route(str(gap.get("route") or gap.get("path") or ""))
            for gap in self.closed_read_gaps
            if int(gap.get("py_status") or 0) > 0 and int(gap.get("go_status") or 0) > 0
        }
        return matrix, gaps, closed

    def read_route_coverage(self) -> tuple[int, int, list[str]]:
        """(covered, contract_total, remaining shapes) for measured GETs.

        Covered means "has a real probe on both sides", including a registered
        read gap measured unequal.  Parity is the PASS count, not this metric.
        """
        shapes = self.contract_get_shapes()
        if not shapes:
            return 0, 0, []
        matrix, gaps, closed = self.route_coverage_sets()
        covered = matrix | gaps | closed
        remaining = sorted(shapes - covered)
        return len(covered & shapes), len(shapes), remaining

    def create_sessions(self) -> None:
        assert self.py and self.go
        p = http_request("POST", self.py.base_url + "/api/sessions", body={}, timeout=180)
        g = http_request("POST", self.go.base_url + "/api/sessions", body={}, timeout=180)
        self.flow["create"] = {"py": p, "go": g}
        py_sid = p.payload.get("session_id") if isinstance(p.payload, dict) else None
        go_sid = g.payload.get("session_id") if isinstance(g.payload, dict) else None
        py_queen = p.payload.get("queen_id") if isinstance(p.payload, dict) else None
        go_queen = g.payload.get("queen_id") if isinstance(g.payload, dict) else None
        self.flow["py_sid"] = py_sid
        self.flow["go_sid"] = go_sid
        self.flow["py_queen"] = py_queen
        self.flow["go_queen"] = go_queen

        checks = [
            SemanticCheck("两边都创建成功 (201)", p.status == 201 and g.status == 201, f"python={p.status} go={g.status}"),
            SemanticCheck("响应都带 session_id", isinstance(py_sid, str) and isinstance(go_sid, str),
                          f"python={py_sid!r} go={go_sid!r}"),
        ]
        if isinstance(p.payload, dict) and isinstance(g.payload, dict):
            checks.append(
                SemanticCheck(
                    "queen 身份已绑定 (queen_id 非空)",
                    p.payload.get("queen_id") is not None and g.payload.get("queen_id") is not None,
                    f"python={p.payload.get('queen_id')!r} go={g.payload.get('queen_id')!r}",
                    severity=90,
                )
            )
            checks.append(
                SemanticCheck(
                    "queen_id 相同",
                    p.payload.get("queen_id") == g.payload.get("queen_id"),
                    f"python={p.payload.get('queen_id')!r} go={g.payload.get('queen_id')!r}",
                    severity=85,
                )
            )
            checks.append(
                SemanticCheck(
                    "queen_phase 相同",
                    p.payload.get("queen_phase") == g.payload.get("queen_phase"),
                    f"python={p.payload.get('queen_phase')!r} go={g.payload.get('queen_phase')!r}",
                    severity=80,
                )
            )
        self.results.append(evaluate("创建会话", "POST", "/api/sessions", p, g, checks))
        if not (isinstance(py_sid, str) and isinstance(go_sid, str)):
            raise ParityError("session creation did not return a session_id on both sides")

    def run_flow(self) -> None:
        assert self.py and self.go
        py_sid = str(self.flow["py_sid"])
        go_sid = str(self.flow["go_sid"])

        py_sse = SseCollector(
            f"{self.py.base_url}/api/sessions/{py_sid}/events", self.args.sse_seconds
        ).start()
        go_sse = SseCollector(
            f"{self.go.base_url}/api/sessions/{go_sid}/events", self.args.sse_seconds
        ).start()
        time.sleep(1.0)

        chat_started = time.time()
        py_chat = http_request(
            "POST", f"{self.py.base_url}/api/sessions/{py_sid}/chat", body={"message": CHAT_PROMPT}, timeout=120
        )
        go_chat = http_request(
            "POST", f"{self.go.base_url}/api/sessions/{go_sid}/chat", body={"message": CHAT_PROMPT}, timeout=120
        )

        deadline = chat_started + self.args.reply_timeout
        wait_for_reply(self.py.home, py_sid, "PARITY_OK", deadline)
        wait_for_reply(self.go.home, go_sid, "PARITY_OK", deadline)

        # Let the SSE window finish, then close both streams.
        remaining = self.args.sse_seconds - (time.time() - py_sse.started_at)
        if remaining > 0:
            time.sleep(remaining)
        py_sse.stop()
        go_sse.stop()

        # Re-read once the window closed: the turn may have finished while the
        # stream was still open.
        py_parts = find_parts(self.py.home, py_sid)
        go_parts = find_parts(self.go.home, go_sid)
        py_text = pick_reply(py_parts, "PARITY_OK")
        go_text = pick_reply(go_parts, "PARITY_OK")

        self.flow.update(
            {
                "chat": {"py": py_chat, "go": go_chat},
                "sse": {"py": py_sse, "go": go_sse},
                "parts": {"py": py_parts, "go": go_parts},
                "assistant": {"py": py_text, "go": go_text},
                "timing": {"chat_seconds": round(time.time() - chat_started, 1)},
            }
        )

        assert self.extensions is not None
        sse_diff = self.extensions.classify_sse(py_sse.payload_types, go_sse.payload_types)
        checks = [
            SemanticCheck("chat 都返回 200", py_chat.status == 200 and go_chat.status == 200,
                          f"python={py_chat.status} go={go_chat.status}"),
            SemanticCheck("两边都落盘了 assistant part", bool(py_text.strip()) and bool(go_text.strip()),
                          f"python={bool(py_text.strip())} go={bool(go_text.strip())}"),
            SemanticCheck("assistant 回复包含 PARITY_OK", "PARITY_OK" in py_text.upper() and "PARITY_OK" in go_text.upper(),
                          f"python={py_text[:60]!r} go={go_text[:60]!r}"),
            SemanticCheck(
                "SSE 事件类型集合相同（Go 扩展均已登记）",
                not sse_diff["missing_in_go"]
                and not sse_diff["unregistered_extras"]
                and not sse_diff["expected_not_observed"],
                (
                    f"python={sorted(set(py_sse.payload_types))} go={sorted(set(go_sse.payload_types))}；"
                    f"已登记 Go 扩展={sse_diff['registered_extras']}；"
                    f"未登记={sse_diff['unregistered_extras']}；"
                    f"Go 缺失={sse_diff['missing_in_go']}；"
                    f"登记但未出现={sse_diff['expected_not_observed']}"
                ),
            ),
            SemanticCheck(
                "SSE 帧都带 event: 名称（或都不带）",
                (len(py_sse.event_names) > 0) == (len(go_sse.event_names) > 0),
                f"python event 名称 {len(py_sse.event_names)} 个，go {len(go_sse.event_names)} 个",
            ),
        ]
        self.flow["checks"] = checks
        self.flow["sse_diff"] = sse_diff

    def probe_session_surface(self) -> None:
        assert self.py and self.go
        py, go = self.py, self.go
        py_sid = str(self.flow["py_sid"])
        go_sid = str(self.flow["go_sid"])

        def pair(path_tpl: str) -> tuple[HttpResult, HttpResult, str]:
            pp = path_tpl.format(session=py_sid)
            gp = path_tpl.format(session=go_sid)
            return self.get(py, pp), self.get(go, gp), path_tpl

        # list
        p, g, _ = pair("/api/sessions")
        checks = [
            SemanticCheck(
                "两边列表都包含刚建的会话",
                any(s.get("session_id") == py_sid for s in values_at(p.payload, "sessions") or [] if isinstance(s, dict))
                and any(s.get("session_id") == go_sid for s in values_at(g.payload, "sessions") or [] if isinstance(s, dict)),
                f"python={_len(p.payload, 'sessions')} go={_len(g.payload, 'sessions')}",
            )
        ]
        self.results.append(evaluate("会话列表", "GET", "/api/sessions", p, g, checks))

        # detail
        p, g, _ = pair("/api/sessions/{session}")
        checks = [
            SemanticCheck("session_id 回显正确",
                          values_at(p.payload, "session_id") == py_sid and values_at(g.payload, "session_id") == go_sid,
                          f"python={values_at(p.payload, 'session_id')!r} go={values_at(g.payload, 'session_id')!r}"),
            SemanticCheck("queen_phase 相同",
                          values_at(p.payload, "queen_phase") == values_at(g.payload, "queen_phase"),
                          f"python={values_at(p.payload, 'queen_phase')!r} go={values_at(g.payload, 'queen_phase')!r}"),
            SemanticCheck("queen_id 相同",
                          values_at(p.payload, "queen_id") == values_at(g.payload, "queen_id"),
                          f"python={values_at(p.payload, 'queen_id')!r} go={values_at(g.payload, 'queen_id')!r}"),
        ]
        self.results.append(evaluate("会话详情", "GET", "/api/sessions/{id}", p, g, checks))

        # events — the SSE endpoint itself (the stream content is compared in the flow section)
        py_ev_status, py_ev_meta = self.probe_events_status(py, py_sid)
        go_ev_status, go_ev_meta = self.probe_events_status(go, go_sid)
        self.results.append(
            evaluate(
                "事件流订阅", "GET", "/api/sessions/{id}/events",
                HttpResult(status=py_ev_status, payload={}, raw=""),
                HttpResult(status=go_ev_status, payload={}, raw=""),
                [
                    SemanticCheck(
                        "都返回 200",
                        py_ev_status == 200 and go_ev_status == 200,
                        f"python={py_ev_status} go={go_ev_status}",
                    ),
                    SemanticCheck(
                        "Content-Type 都声明 text/event-stream",
                        "text/event-stream" in py_ev_meta.lower() and "text/event-stream" in go_ev_meta.lower(),
                        f"python={py_ev_meta!r} go={go_ev_meta!r}",
                    ),
                ],
                requires_json=False,
            )
        )

        # events/history — what the UI replays after a page reload. Wait for
        # each side's opening block first: Python's is written asynchronously
        # by the queen loop, so an immediate read can catch a prefix.
        self.wait_for_opening_block(py, py_sid)
        self.wait_for_opening_block(go, go_sid)
        p, g, _ = pair("/api/sessions/{session}/events/history")
        py_total = values_at(p.payload, "total")
        go_total = values_at(g.payload, "total")
        checks = [
            SemanticCheck(
                "历史事件非空（turn 之后）",
                isinstance(py_total, int) and py_total > 0 and isinstance(go_total, int) and go_total > 0,
                f"python total={py_total} go total={go_total}",
                severity=75,
            ),
            SemanticCheck(
                "events 都是数组",
                isinstance(values_at(p.payload, "events"), list) and isinstance(values_at(g.payload, "events"), list),
            ),
        ]
        self.results.append(
            evaluate("事件历史", "GET", "/api/sessions/{id}/events/history", p, g, checks)
        )

        # snapshot
        p, g, _ = pair("/api/sessions/{session}/snapshot")
        checks = [
            SemanticCheck("activity 相同",
                          values_at(p.payload, "activity") == values_at(g.payload, "activity"),
                          f"python={values_at(p.payload, 'activity')!r} go={values_at(g.payload, 'activity')!r}"),
            SemanticCheck("awaiting_input 相同",
                          values_at(p.payload, "awaiting_input") == values_at(g.payload, "awaiting_input"),
                          f"python={values_at(p.payload, 'awaiting_input')!r} go={values_at(g.payload, 'awaiting_input')!r}"),
        ]
        self.results.append(evaluate("会话快照", "GET", "/api/sessions/{id}/snapshot", p, g, checks))

        # stats
        p, g, _ = pair("/api/sessions/{session}/stats")
        assert self.extensions is not None
        filtered_go, stripped_events, unregistered_events = self.extensions.strip_stats_extensions(
            p.payload, g.payload
        )
        if filtered_go is not g.payload:
            g = HttpResult(status=g.status, payload=filtered_go, raw=g.raw)
        checks = [
            SemanticCheck("stats 都非空",
                          isinstance(p.payload, dict) and bool(p.payload) and isinstance(g.payload, dict) and bool(g.payload),
                          f"python keys={sorted(p.payload)[:6] if isinstance(p.payload, dict) else None} go keys={sorted(g.payload)[:6] if isinstance(g.payload, dict) else None}",
                          severity=80),
            SemanticCheck(
                "event_bus.events_by_type 的 Go 扩展事件均已登记",
                not unregistered_events,
                f"已登记并从形状对比中扣除={stripped_events}；未登记={unregistered_events}",
                severity=80,
            ),
        ]
        notes = []
        if stripped_events:
            notes.append(
                "已登记 Go 扩展事件（计数键不参与形状比较）：" + ", ".join(stripped_events)
                + f"，登记表 {self.extensions.path}"
            )
        self.results.append(evaluate("会话统计", "GET", "/api/sessions/{id}/stats", p, g, checks, notes=notes))

        # tasks
        p, g, _ = pair("/api/sessions/{session}/tasks")
        checks = [
            SemanticCheck("tasks 都是数组",
                          isinstance(values_at(p.payload, "tasks"), list) and isinstance(values_at(g.payload, "tasks"), list)),
        ]
        notes = [
            f"状态码 Python {p.status} / Go {g.status}"
            + ("（该会话尚无任务列表，两边同为 404，属预期一致）" if p.status == g.status == 404 else "")
        ]
        self.results.append(
            evaluate("会话任务", "GET", "/api/sessions/{id}/tasks", p, g, checks, notes=notes)
        )

    # -- restart / stale-session scenario ----------------------------------

    def probe_stream_status(self, side: Side, path: str) -> tuple[int, str]:
        """Open a streaming route, read status + Content-Type, then hang up."""
        url = side.base_url + path
        request = urllib.request.Request(url, headers={"Accept": "text/event-stream"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")[:200]
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return 0, str(exc)

    def probe_events_status(self, side: Side, session_id: str) -> tuple[int, str]:
        """Open the session SSE route and report only its status and Content-Type."""
        return self.probe_stream_status(side, f"/api/sessions/{session_id}/events")

    def storm_loop(
        self, side: Side, session_id: str, body: dict[str, Any], window: float, cap: int
    ) -> dict[str, Any]:
        """Simulate one client recovery loop and measure what it costs.

        The loop mirrors the frontend: subscribe to ``/events``; on a non-200,
        POST ``/api/sessions`` and try the same id again.  Two bodies are
        interesting — ``{}`` (a blank create, what a naive client does) and
        ``{"queen_resume_from": id}`` (what ``pages/queen-dm.tsx`` does in its
        ``onSessionGone`` handler).
        """
        post_statuses: list[int] = []
        post_latencies: list[float] = []
        created_ids: list[str] = []
        events_statuses: list[int] = []
        first_status, _ = self.probe_events_status(side, session_id)
        events_statuses.append(first_status)
        healed = False
        deadline = time.time() + window
        while time.time() < deadline and len(post_statuses) < cap:
            if first_status == 200:
                # A live stream needs no recovery; do not spin on it.
                time.sleep(0.25)
                first_status, _ = self.probe_events_status(side, session_id)
                events_statuses.append(first_status)
                continue
            posted_at = time.time()
            created = http_request("POST", side.base_url + "/api/sessions", body=body, timeout=180)
            post_latencies.append((time.time() - posted_at) * 1000.0)
            post_statuses.append(created.status)
            if isinstance(created.payload, dict):
                new_id = created.payload.get("session_id")
                if isinstance(new_id, str):
                    created_ids.append(new_id)
            status, _ = self.probe_events_status(side, session_id)
            events_statuses.append(status)
            if status == 200:
                healed = True
                break
            time.sleep(0.01)
        return {
            "post_count": len(post_statuses),
            "post_statuses": sorted(set(post_statuses)),
            "post_min_ms": round(min(post_latencies), 1) if post_latencies else None,
            "post_median_ms": round(statistics.median(post_latencies), 1) if post_latencies else None,
            "post_max_ms": round(max(post_latencies), 1) if post_latencies else None,
            "events_first": events_statuses[0] if events_statuses else 0,
            "events_statuses": sorted(set(events_statuses)),
            "events_after": events_statuses[-1] if events_statuses else 0,
            "healed": healed,
            "created_id_reused": session_id in created_ids,
            "distinct_created_ids": len(set(created_ids)),
            "cap": cap,
            "window": window,
        }

    def probe_restart_scenario(self) -> None:
        """Create → restart → reopen the old session id.

        A page whose URL carries a session id that is on disk but no longer in
        memory gets 404 from ``/events``.  Two recovery strategies are measured
        on both sides for the same window:

        * ``blank``  — POST ``{}``: a brand-new session, old id stays dead.
        * ``resume`` — POST ``{"queen_resume_from": id}``: what the DM page's
          ``onSessionGone`` handler actually sends to rebind the queen.
        """
        assert self.py and self.go
        scenario: dict[str, Any] = {"sides": {}}
        for side, sid_key in ((self.py, "py_sid"), (self.go, "go_sid")):
            sid = str(self.flow[sid_key])
            restart_side(side)

            detail = self.get(side, f"/api/sessions/{sid}")
            listing = self.get(side, "/api/sessions")
            live_ids = _ids(values_at(listing.payload, "sessions"), "session_id")

            window = self.args.stale_seconds
            cap = self.args.stale_post_cap
            blank = self.storm_loop(side, sid, {}, window, cap)
            resume = self.storm_loop(side, sid, {"queen_resume_from": sid}, window, min(cap, 10))

            scenario["sides"][side.key] = {
                "restart_seconds": side.restart_seconds,
                "detail_status": detail.status,
                "in_list": sid in live_ids,
                "list_size": len(live_ids),
                "blank": blank,
                "resume": resume,
            }

        py_s = scenario["sides"]["python"]
        go_s = scenario["sides"]["go"]
        scenario["consistent"] = py_s["blank"]["events_first"] == go_s["blank"]["events_first"]
        scenario["conclusion"] = self.restart_conclusion(py_s, go_s)
        self.flow["restart"] = scenario

    @staticmethod
    def restart_conclusion(py_s: dict[str, Any], go_s: dict[str, Any]) -> str:
        py_blank, go_blank = py_s["blank"], go_s["blank"]
        py_resume, go_resume = py_s["resume"], go_s["resume"]
        if py_blank["events_first"] != go_blank["events_first"]:
            if py_blank["events_first"] == 200:
                return (
                    f"Go 独有回归：重启后 Python 对旧 id 的 `/events` 返回 200，Go 返回 "
                    f"{go_blank['events_first']}。这个 404 就是前端 POST /api/sessions 重试循环的触发点。"
                )
            return (
                f"Python 独有：重启后 Python 的 `/events` 返回 {py_blank['events_first']}，Go 返回 200。"
            )
        if py_blank["events_first"] == 200:
            return "两边对陈旧 session id 的 `/events` 都返回 200，未复现 404 触发的重试。"

        slow = py_blank["post_median_ms"] or 0
        fast = go_blank["post_median_ms"] or 0
        ratio = (slow / fast) if fast else 0
        blank_line = (
            f"空创建（POST `{{}}`）两边都陷入循环：Python {py_blank['post_count']} 次 / Go "
            f"{go_blank['post_count']} 次（{go_blank['window']:g}s 窗口，上限 {go_blank['cap']}），"
            f"中位耗时 Python {py_blank['post_median_ms']}ms / Go {go_blank['post_median_ms']}ms"
            + (f"，约 {ratio:.0f}×" if ratio else "")
            + "。"
        )
        if py_resume["healed"] and not go_resume["healed"]:
            return (
                "前端真实的自愈路径（POST `queen_resume_from=<旧 id>`）只有 Python 能恢复："
                f"Python 第 {py_resume['post_count']} 次 POST 后旧 id 的 `/events` 回到 200，循环自行停止；"
                f"Go 在 {go_resume['window']:g}s 窗口内试了 {go_resume['post_count']} 次"
                f"（上限 {go_resume['cap']}），旧 id 始终 {go_resume['events_after']}，"
                "因此同一个页面在 Go 上会持续重试。"
                + blank_line
                + "结论：404 本身是上游同构行为，但「恢复后能否继续流」是 Go 独有缺口，"
                "这才是重试风暴在 Go 上放大的根因；Go 每次 POST 又快 "
                + (f"{ratio:.0f}×" if ratio else "得多")
                + "，把同一个循环推得更高频。"
            )
        if py_resume["healed"] and go_resume["healed"]:
            return (
                "两边都会自愈：POST `queen_resume_from=<旧 id>` 之后旧 id 的 `/events` 都回到 200，"
                "前端循环会停止。差别只在速率放大器：" + blank_line
            )
        if not py_resume["healed"] and not go_resume["healed"]:
            return (
                "两边都不自愈：POST `queen_resume_from=<旧 id>` 之后旧 id 的 `/events` 仍非 200"
                f"（Python {py_resume['events_after']} / Go {go_resume['events_after']}），"
                "因此重试风暴不是 Go 独有，上游同构触发。" + blank_line
            )
        return "两边行为相反：Python 不自愈而 Go 自愈。" + blank_line

    # -- evidence ----------------------------------------------------------

    def collect_artifacts(self) -> None:
        """Record on-disk facts that explain the empty responses.

        The parity table says *what* differs; these numbers say why — e.g. a
        Go home with zero ``events.jsonl`` files cannot serve history from
        disk no matter how many turns ran.
        """
        assert self.py and self.go
        evidence: dict[str, Any] = {}
        for side in (self.py, self.go):
            if side is None:
                continue
            events = sorted(side.home.glob("**/events.jsonl"))
            queens = sorted(
                path.name
                for path in (side.home / "queens").glob("*")
                if path.is_dir()
            ) if (side.home / "queens").is_dir() else []
            sessions = sorted(side.home.glob("**/sessions/session_*"))
            evidence[side.key] = {
                "events_jsonl": len(events),
                "events_lines": sum(len(p.read_text(errors="replace").splitlines()) for p in events[:50]),
                "queen_dirs": queens,
                "session_dirs": len(sessions),
            }
        self.evidence = evidence

    # -- findings ----------------------------------------------------------

    def collect_findings(self) -> None:
        assert self.py and self.go
        for crash in self.crashes:
            self.findings.append(
                (
                    100,
                    f"{crash['label']} 进程在对比过程中退出（exit={crash['returncode']}），其后的端点只会返回连接失败",
                    "process:crash",
                )
            )
        for result in self.results:
            if result.ok:
                continue
            group = f"{result.method} {result.path}"
            if result.py_status != result.go_status:
                self.findings.append(
                    (95, f"{result.method} {result.path} 状态码不一致：Python {result.py_status} / Go {result.go_status}", group)
                )
            diff = result.shape_diff
            if diff.missing_in_go:
                preview = ", ".join(diff.missing_in_go[:5])
                self.findings.append(
                    (60, f"{result.method} {result.path} Go 缺少 {len(diff.missing_in_go)} 个字段：{preview}", group)
                )
            if diff.type_mismatch:
                preview = "; ".join(diff.type_mismatch[:4])
                self.findings.append(
                    (45, f"{result.method} {result.path} 字段类型不一致：{preview}", group)
                )
            if diff.extra_in_go:
                preview = ", ".join(diff.extra_in_go[:5])
                self.findings.append(
                    (12, f"{result.method} {result.path} Go 多出 {len(diff.extra_in_go)} 个字段：{preview}", group)
                )
            for check in result.semantic:
                if not check.ok:
                    self.findings.append(
                        (check.severity, f"{result.method} {result.path} — {check.label}：{check.detail}", group)
                    )

        sse = self.flow.get("sse") if self.flow else None
        if sse:
            py_types = set(sse["py"].payload_types)  # type: ignore[index]
            go_types = set(sse["go"].payload_types)  # type: ignore[index]
            missing = sorted(py_types - go_types)
            if missing:
                self.findings.append(
                    (85, "SSE 事件序列：Go 少发 " + ", ".join(missing[:8]) + f" 等 {len(missing)} 种事件类型", "flow:sse")
                )
            if self.extensions is not None:
                sse_diff = self.extensions.classify_sse(py_types, go_types)
                if sse_diff["unregistered_extras"]:
                    self.findings.append(
                        (
                            85,
                            "SSE 事件序列：Go 多发未登记的生命周期事件 "
                            + ", ".join(sse_diff["unregistered_extras"][:8])
                            + f" 等 {len(sse_diff['unregistered_extras'])} 种；"
                            "要么对齐 Python，要么在 "
                            f"{self.extensions.path} 登记并提供 emitter/consumer 证据",
                            "flow:sse",
                        )
                    )
                if sse_diff["expected_not_observed"]:
                    self.findings.append(
                        (
                            70,
                            "SSE 事件序列：登记为每轮必发的 Go 扩展未出现 "
                            + ", ".join(sse_diff["expected_not_observed"])
                            + "（登记表已过期或 emitter 回归）",
                            "flow:sse",
                        )
                    )
        chat = self.flow.get("chat") if self.flow else None
        if chat and chat["py"].status != chat["go"].status:  # type: ignore[index]
            self.findings.append((95, "POST /chat 状态码不一致", "flow:chat"))

        restart = self.flow.get("restart") if self.flow else None
        if restart:
            py_s = restart["sides"]["python"]
            go_s = restart["sides"]["go"]
            if py_s["blank"]["events_first"] != go_s["blank"]["events_first"]:
                self.findings.append(
                    (
                        95,
                        "重启后陈旧会话：/events Python "
                        f"{py_s['blank']['events_first']} / Go {go_s['blank']['events_first']}"
                        "（前端重试风暴的触发点）",
                        "flow:restart",
                    )
                )
            elif py_s["resume"]["healed"] != go_s["resume"]["healed"]:
                self.findings.append(
                    (
                        95,
                        "重启后 `queen_resume_from` 自愈：Python "
                        f"{'恢复' if py_s['resume']['healed'] else '未恢复'} / Go "
                        f"{'恢复' if go_s['resume']['healed'] else '未恢复'}"
                        f"（旧 id 的 /events 最终 Python {py_s['resume']['events_after']} / Go {go_s['resume']['events_after']}）",
                        "flow:restart",
                    )
                )

        for gap in self.read_gaps:
            self.findings.append(
                (
                    int(gap["severity"]),
                    f"已登记读取差异 {gap['method']} {gap['path']} — {gap['observed']}；{gap['reason']}",
                    f"read-gap:{gap['path']}",
                )
            )

    def top_findings(self, limit: int = 5) -> list[str]:
        ordered = sorted(self.findings, key=lambda item: -item[0])
        seen_groups: set[str] = set()
        out: list[str] = []
        for _, text, group in ordered:
            if group in seen_groups:
                continue
            seen_groups.add(group)
            out.append(text)
            if len(out) >= limit:
                break
        return out

    # -- report ------------------------------------------------------------

    def report_text(self) -> str:
        assert self.py and self.go
        passed = sum(1 for r in self.results if r.ok)
        total = len(self.results)
        flow_checks = self.flow.get("checks", []) if self.flow else []
        flow_ok = bool(flow_checks) and all(c.ok for c in flow_checks)

        lines: list[str] = []
        lines.append("# Go hive vs Python hive — API 行为对比报告")
        lines.append("")
        lines.append(f"- 生成时间：{now_iso()}")
        lines.append(f"- 仓库：`{REPO_ROOT}`")
        lines.append(f"- 分支 / 提交：`{self.git_branch()}` / `{self.git_commit()}`")
        lines.append(f"- Python hive：`{self.py.version}`，端口 `{self.py.port}`，HIVE_HOME `{self.py.home}`")
        lines.append(f"- Go hive：`{self.go.version}`，端口 `{self.go.port}`，HIVE_HOME `{self.go.home}`")
        lines.append(
            f"- LLM：provider=`{LLM_PROVIDER}` model=`{LLM_MODEL}` api_base=`{LLM_API_BASE}` key_env=`{LLM_KEY_ENV}`"
        )
        lines.append(
            f"- 启动耗时：Python {self.py.start_seconds}s / Go {self.go.start_seconds}s"
        )
        if self.phases:
            lines.append(
                "- 阶段耗时：" + " → ".join(f"{p['label']} {p['seconds']}s" for p in self.phases)
            )
        lines.append(
            "- 进程存活：Python "
            + ("正常" if self.py.process and self.py.process.poll() is None else "已退出")
            + " / Go "
            + ("正常" if self.go.process and self.go.process.poll() is None else "已退出")
        )
        lines.append("")
        lines.append(f"**端点对比：{passed}/{total} PASS，{total - passed} FAIL。**")
        if self.read_gaps:
            lines.append(f"**扩展读取：另有 {len(self.read_gaps)} 条真实读取缺口已登记（不计入 PASS，明细见下）。**")
        if self.closed_read_gaps:
            lines.append(
                f"**扩展读取：{len(self.closed_read_gaps)} 条原登记缺口本次实测已一致"
                "（保持同一探针，不计入 PASS，明细见下）。**"
            )
        if flow_checks:
            lines.append(
                f"**流程对比：{'PASS' if flow_ok else 'FAIL'}**（"
                f"{sum(1 for c in flow_checks if c.ok)}/{len(flow_checks)} 项通过）"
            )
        lines.append("")
        lines.append("> 对比规则：状态码必须相同；JSON 键集合与类型（递归，数组取前 3 个元素）必须相同；")
        lines.append("> 动态值（id、时间戳、端口等）不参与比较。`额外字段` 记入差异但仍判 FAIL，")
        lines.append("> 因为本报告服务于后续修复，需要看到完整缺口。")
        lines.append("")
        lines.append("## 结论")
        lines.append("")
        failed = [r for r in self.results if not r.ok]
        if failed:
            lines.append(
                f"- 端点契约 {passed}/{total} 通过；{len(failed)} 条 FAIL，逐条见下方端点明细。"
            )
        else:
            lines.append(
                f"- 端点契约 {passed}/{total} 全部通过：状态码相同，JSON 键集合与类型一致，"
                "端点级语义检查全部成立。"
            )
            if self.closed_read_gaps:
                lines.append(
                    f"- 另有 {len(self.closed_read_gaps)} 条原登记读取缺口本次实测一致（同一探针保持校验）。"
                )
        lines.append("")

        lines.append("## 汇总")
        lines.append("")
        lines.append("| # | 端点 | 方法 | 状态码 (Py/Go) | 结果 | 差异数 |")
        lines.append("|---|------|------|----------------|------|--------|")
        for index, result in enumerate(self.results, 1):
            verdict = "PASS" if result.ok else "FAIL"
            lines.append(
                f"| {index} | `{result.path}` | {result.method} | {result.py_status}/{result.go_status} | **{verdict}** | {result.diff_count} |"
            )
        lines.append("")

        if self.read_gaps or self.unsupported_reads or self.closed_read_gaps:
            covered, contract_total, remaining = self.read_route_coverage()
            matrix_routes, gap_routes, closed_routes = self.route_coverage_sets()
            contract_shapes = self.contract_get_shapes()
            lines.append("## 扩展读取覆盖（P3-BEHAV）")
            lines.append("")
            lines.append(
                "上一节只统计两侧一致（PASS）的探针；本节列出**实测但不一致**的读取路由、"
                "**本次实测已一致**的原登记缺口，以及**当前 home 无法诚实构造输入**的路由，"
                "三者都不计入 PASS。"
            )
            lines.append("")
            lines.append(
                "扩展矩阵覆盖契约全部 GET path shape，并对已有路由补充固定输入分支："
                "不存在的会话/Queen 的 404 与空页、浏览器与运行日志查询、事件历史游标边界、"
                "记忆路径边界、Colony 表行/变更游标，以及 Worker 分页。"
                "Queen 工具库与 Colony 工具目录登记同一 csv_sql 根因；"
                "健康资源等待两侧进入采样态后比较（`HIVE_RESOURCE_INTERVAL_S=0.5`）；"
                "SPA fallback 与运行日志游标续读按各自的进程状态校验。"
            )
            lines.append("")
            lines.append(
                f"- 契约 GET 路由：{covered}/{contract_total} 条已有实测探针"
                + ("（按 path shape 去重；HEAD 视作同一路由）" if contract_total else "")
            )
            lines.append(
                f"- 覆盖构成：端点矩阵 PASS {len(matrix_routes & contract_shapes)} 条；"
                f"登记读取缺口 {len(gap_routes & contract_shapes)} 条；"
                f"已一致缺口 {len(closed_routes & contract_shapes)} 条"
            )
            lines.append(f"- 已登记读取缺口：{len(self.read_gaps)} 条（下表的差异均为实测，不是推测）")
            lines.append(f"- 本次实测已一致：{len(self.closed_read_gaps)} 条（同一探针，仍不计入 PASS）")
            lines.append(f"- 未纳入：{len(self.unsupported_reads)} 条（需要参数/桌面态，未伪造输入）")
            lines.append("")
            if self.read_gaps:
                lines.append("### 已登记读取缺口")
                lines.append("")
                lines.append("| 端点 | 方法 | 状态码 (Py/Go) | 实测差异 | 原因 |")
                lines.append("|------|------|----------------|----------|------|")
                for gap in self.read_gaps:
                    lines.append(
                        f"| `{gap['path']}` | {gap['method']} | {gap['py_status']}/{gap['go_status']} | "
                        f"{gap['observed']} | {gap['reason']} |"
                    )
                lines.append("")
                lines.append(
                    "> 这些是读路由的真实行为缺口：Go 侧缺少字段/数据或状态码不同。"
                    "在修复前它们保持登记状态，不用“两边都 404”或空数组把差异藏进 PASS。"
                )
                lines.append("")
            if self.closed_read_gaps:
                lines.append("### 本次实测已一致的读取缺口")
                lines.append("")
                lines.append("| 端点 | 方法 | 状态码 (Py/Go) | 实测结果 | 校验含义 |")
                lines.append("|------|------|----------------|----------|----------|")
                for gap in self.closed_read_gaps:
                    lines.append(
                        f"| `{gap['path']}` | {gap['method']} | {gap['py_status']}/{gap['go_status']} | "
                        f"{gap['observed']} | {gap['reason']} |"
                    )
                lines.append("")
                lines.append(
                    "> 这些探针仍每次运行都比对；一旦再次不一致，会自动回到上面的“已登记读取缺口”。"
                )
                lines.append("")
            if self.unsupported_reads:
                lines.append("### 未纳入的读取路由")
                lines.append("")
                lines.append("| 端点 | 方法 | 观测状态 | 原因 |")
                lines.append("|------|------|----------|------|")
                for item in self.unsupported_reads:
                    lines.append(
                        f"| `{item['path']}` | {item['method']} | {item['status']} | {item['reason']} |"
                    )
                lines.append("")
            if remaining:
                lines.append("### 契约中仍无实测探针的 GET 路由")
                lines.append("")
                reasons = {
                    re.sub(r"\{[^}]+\}", "{}", (gap["route"] or gap["path"]).split("?", 1)[0]): gap["reason"]
                    for gap in self.read_gaps
                }
                reasons.update(
                    {
                        re.sub(r"\{[^}]+\}", "{}", (item["route"] or item["path"]).split("?", 1)[0]): item["reason"]
                        for item in self.closed_read_gaps
                    }
                )
                reasons.update(
                    {
                        re.sub(r"\{[^}]+\}", "{}", (item["route"] or item["path"]).split("?", 1)[0]): item["reason"]
                        for item in self.unsupported_reads
                    }
                )
                for shape in remaining:
                    lines.append(f"- `{shape}` — {reasons.get(shape, '未配置探针（需补探针或登记原因）')}")
                lines.append("")
            elif contract_total:
                lines.append(
                    f"- 无未覆盖 shape：{contract_total}/{contract_total} 个契约 GET path shape 均有实测探针。"
                )
                lines.append("")

        if self.crashes:
            lines.append("## 服务进程异常退出")
            lines.append("")
            for crash in self.crashes:
                lines.append(
                    f"### {crash['label']} — exit code `{crash['returncode']}`"
                )
                lines.append("")
                lines.append("```text")
                lines.append(crash["log"])
                lines.append("```")
                lines.append("")
            lines.append(
                "该侧进程退出后，后续端点只会返回连接失败（状态码 0），因此它们的 FAIL 记录的是"
                "“服务不在了”，不是“协议不一致”；上面的日志尾部才是根因证据。"
            )
            lines.append("")

        lines.append("## 端点明细")
        lines.append("")
        for index, result in enumerate(self.results, 1):
            verdict = "PASS" if result.ok else "FAIL"
            lines.append(f"### {index}. {result.method} `{result.path}` — {verdict}")
            lines.append("")
            lines.append(f"- 状态码：Python `{result.py_status}` / Go `{result.go_status}`")
            for note in result.notes:
                lines.append(f"- 备注：{note}")
            if result.shape_diff:
                if result.shape_diff.missing_in_go:
                    lines.append(
                        f"- 仅 Python 有的字段（{len(result.shape_diff.missing_in_go)}）："
                        + format_key_list(result.shape_diff.missing_in_go)
                    )
                if result.shape_diff.extra_in_go:
                    lines.append(
                        f"- 仅 Go 有的字段（{len(result.shape_diff.extra_in_go)}）："
                        + format_key_list(result.shape_diff.extra_in_go)
                    )
                if result.shape_diff.type_mismatch:
                    lines.append(
                        f"- 类型不一致（{len(result.shape_diff.type_mismatch)}）："
                        + "; ".join(result.shape_diff.type_mismatch[:15])
                    )
            for check in result.semantic:
                mark = "✓" if check.ok else "✗"
                detail = f" — {check.detail}" if check.detail else ""
                lines.append(f"- {mark} {check.label}{detail}")
            if not result.ok:
                lines.append("")
                lines.append("<details><summary>响应摘要</summary>")
                lines.append("")
                lines.append(f"Python：`{result.py_preview}`")
                lines.append("")
                lines.append(f"Go：`{result.go_preview}`")
                lines.append("")
                lines.append("</details>")
            lines.append("")

        lines.append("## 流程对比（创建会话 → /chat → 落盘 → SSE）")
        lines.append("")
        if not self.flow.get("chat"):
            lines.append("本次运行使用 `--skip-flow`，未执行对话流程。")
            lines.append("")
        else:
            chat = self.flow["chat"]
            parts = self.flow["parts"]
            assistant = self.flow["assistant"]
            sse = self.flow["sse"]
            lines.append(f"- 提示词：`{CHAT_PROMPT}`")
            lines.append(
                f"- POST `/api/sessions/{{id}}/chat`：Python `{chat['py'].status}` / Go `{chat['go'].status}`"
            )
            lines.append(
                f"- assistant 落盘 part 数：Python {sum(1 for p in parts['py'] if p.get('role') == 'assistant')} / "
                f"Go {sum(1 for p in parts['go'] if p.get('role') == 'assistant')}"
            )
            lines.append(
                f"- 回复文本：Python `{str(assistant['py'])[:120]}` / Go `{str(assistant['go'])[:120]}`"
            )
            py_keys = sorted({k for p in parts["py"] if p.get("role") == "assistant" for k in p if not k.startswith("_")})
            go_keys = sorted({k for p in parts["go"] if p.get("role") == "assistant" for k in p if not k.startswith("_")})
            lines.append(f"- assistant part 字段：Python `{py_keys}` / Go `{go_keys}`")
            lines.append("")
            for check in self.flow.get("checks", []):
                mark = "✓" if check.ok else "✗"
                detail = f" — {check.detail}" if check.detail else ""
                lines.append(f"- {mark} {check.label}{detail}")
            lines.append("")
            if self.extensions is not None:
                lines.append(
                    f"> Go 扩展事件登记表：`{self.extensions.path}`。"
                    "SSE 与 `stats.event_bus.events_by_type` 的额外类型只在该表登记后才判 PASS；"
                    "未登记的多发事件仍是 FAIL。"
                )
                lines.append("")
                lines.append("| 已登记 Go 扩展事件 | 分类 | 每轮必发 | 理由（摘要） |")
                lines.append("|---|---|---|---|")
                for extension in self.extensions.extensions:
                    expected = "是" if extension.expected_in_chat_flow else "否"
                    lines.append(
                        f"| `{extension.event}` | {extension.classification} | {expected} | {extension.reason} |"
                    )
                lines.append("")
            lines.append(
                "> 注：Python 额外落盘的 assistant part 是会话创建时的开场白；"
                "`event:` 名称差异属于线格式（Python 只发 `data:`，Go 额外带 `event:` 名），"
                "当前前端 `api/client.ts::subscribeSse` 会解析但 `onEvent` 不消费事件名，所以不影响现有 UI。"
            )
            lines.append("")
            lines.append(f"### SSE（各订阅 {self.args.sse_seconds:g} 秒）")
            lines.append("")
            lines.append(
                f"**Python 事件 type 序列（去重保序）：** `{self.unique_sequence(sse['py'].payload_types)}`"
            )
            lines.append("")
            lines.append(
                f"**Go 事件 type 序列（去重保序）：** `{self.unique_sequence(sse['go'].payload_types)}`"
            )
            lines.append("")
            lines.append(
                f"- 帧数：Python {len(sse['py'].frames)} / Go {len(sse['go'].frames)}"
            )
            lines.append(
                f"- 完整事件 type 序列（按到达顺序，最多 80 帧）：Python `{self.compact_sequence(sse['py'].payload_types)}`"
            )
            lines.append(
                f"- 完整事件 type 序列（按到达顺序，最多 80 帧）：Go `{self.compact_sequence(sse['go'].payload_types)}`"
            )
            lines.append(
                f"- SSE `event:` 名称：Python `{sorted(set(sse['py'].event_names))}` / Go `{sorted(set(sse['go'].event_names))}`"
            )
            lines.append(
                f"- 仅 Python 有的事件类型：`{sorted(set(sse['py'].payload_types) - set(sse['go'].payload_types))}`"
            )
            lines.append(
                f"- 仅 Go 有的事件类型：`{sorted(set(sse['go'].payload_types) - set(sse['py'].payload_types))}`"
            )
            lines.append("")

        restart = self.flow.get("restart") if self.flow else None
        if restart:
            lines.append("## 场景对比：重启后打开已不在内存的会话")
            lines.append("")
            lines.append(
                "模拟前端：先用返回的 session id 打开会话页，然后重启 serve（同端口、同 HIVE_HOME），"
                "再用旧 id 订阅 `/events`；若 `/events` 非 200，就像页面那样再 POST 一次 `/api/sessions`。"
                f"两种请求体各测 {self.args.stale_seconds:g} 秒："
                "`blank` = `{}`（新建一个无关会话），`resume` = `{\"queen_resume_from\": 旧 id}`"
                "（`pages/queen-dm.tsx` 的 `onSessionGone` 实际发的恢复请求）。"
            )
            lines.append("")
            lines.append("| 指标 | Python | Go |")
            lines.append("|------|--------|----|")
            py_s = restart["sides"]["python"]
            go_s = restart["sides"]["go"]
            py_blank, go_blank = py_s["blank"], go_s["blank"]
            py_resume, go_resume = py_s["resume"], go_s["resume"]
            lines.append(f"| 重启耗时 | {py_s['restart_seconds']}s | {go_s['restart_seconds']}s |")
            lines.append(f"| GET `/api/sessions/{{旧 id}}` | {py_s['detail_status']} | {go_s['detail_status']} |")
            lines.append(f"| 旧会话出现在 `/api/sessions` 列表 | {py_s['in_list']} | {go_s['in_list']} |")
            lines.append(f"| `/events` 首次状态码 | {py_blank['events_first']} | {go_blank['events_first']} |")
            lines.append(
                f"| `/events` 状态码集合（blank 循环） | {py_blank['events_statuses']} | {go_blank['events_statuses']} |"
            )

            def count_label(side_stats: dict[str, Any]) -> str:
                if side_stats["post_count"] >= side_stats["cap"]:
                    return f"≥{side_stats['post_count']}（达上限）"
                return str(side_stats["post_count"])

            lines.append(
                f"| blank：POST 次数 | {count_label(py_blank)} | {count_label(go_blank)} |"
            )
            lines.append(f"| blank：POST 状态码集合 | {py_blank['post_statuses']} | {go_blank['post_statuses']} |")
            lines.append(
                f"| blank：POST 耗时 min/中位/max | {py_blank['post_min_ms']}/{py_blank['post_median_ms']}/{py_blank['post_max_ms']}ms "
                f"| {go_blank['post_min_ms']}/{go_blank['post_median_ms']}/{go_blank['post_max_ms']}ms |"
            )

            def rate(value: float | None) -> str:
                if not value:
                    return "n/a"
                if value >= 1000:
                    return "<1/s"
                return f"≈{1000.0 / value:.0f}/s"

            lines.append(
                f"| blank：按中位耗时折算的创建速率 | {rate(py_blank['post_median_ms'])} | {rate(go_blank['post_median_ms'])} |"
            )
            lines.append(f"| resume：POST 次数 | {count_label(py_resume)} | {count_label(go_resume)} |")
            lines.append(
                f"| resume：POST 后旧 id 的 `/events` | {py_resume['events_after']} | {go_resume['events_after']} |"
            )
            lines.append(
                f"| resume：旧 id 是否恢复可订阅 | {py_resume['healed']} | {go_resume['healed']} |"
            )
            lines.append(
                f"| resume：POST 返回的 session id 是否复用旧 id | {py_resume['created_id_reused']} | {go_resume['created_id_reused']} |"
            )
            lines.append(
                f"| resume：产生的不同 session id 数 | {py_resume['distinct_created_ids']} | {go_resume['distinct_created_ids']} |"
            )
            lines.append(
                f"| resume：POST 耗时 min/中位/max | {py_resume['post_min_ms']}/{py_resume['post_median_ms']}/{py_resume['post_max_ms']}ms "
                f"| {go_resume['post_min_ms']}/{go_resume['post_median_ms']}/{go_resume['post_max_ms']}ms |"
            )
            if go_blank["post_count"] >= go_blank["cap"] or py_blank["post_count"] >= py_blank["cap"]:
                lines.append("")
                lines.append(
                    f"> blank 循环 POST 计数上限 {go_blank['cap']} 次：达到上限的一侧记 `≥{go_blank['cap']}`，真实速率看折算值。"
                )
            lines.append("")
            lines.append(f"**结论：** {restart['conclusion']}")
            lines.append("")

        top = self.top_findings(5)
        if self.evidence:
            py_e = self.evidence.get("python", {})
            go_e = self.evidence.get("go", {})
            lines.append("## 磁盘证据")
            lines.append("")
            lines.append("| 证据 | Python | Go |")
            lines.append("|------|--------|----|")
            lines.append(
                f"| `events.jsonl` 文件数 | {py_e.get('events_jsonl')} | {go_e.get('events_jsonl')} |"
            )
            lines.append(
                f"| `events.jsonl` 总行数（前 50 个文件） | {py_e.get('events_lines')} | {go_e.get('events_lines')} |"
            )
            lines.append(
                f"| `queens/` 下的身份目录 | `{py_e.get('queen_dirs')}` | `{go_e.get('queen_dirs')}` |"
            )
            lines.append(
                f"| 会话目录数 | {py_e.get('session_dirs')} | {go_e.get('session_dirs')} |"
            )
            lines.append("")
            empty_sides = [
                side
                for side, stats in (("Python", py_e), ("Go", go_e))
                if not stats.get("events_jsonl")
            ]
            if empty_sides:
                lines.append(
                    "".join(empty_sides)
                    + " 的 HIVE_HOME 里没有 `events.jsonl`：该侧的 history / snapshot / stats 只能为空，"
                    "不是序列化差异，是这些数据从未被写入。"
                )
            else:
                lines.append(
                    "两侧的 `events.jsonl` 与会话树都随会话创建落盘；上表用于核对同一组文件的规模。"
                )
            lines.append("")

        lines.append("## 最重要的 5 个差异")
        lines.append("")
        if top:
            for index, text in enumerate(top, 1):
                lines.append(f"{index}. {text}")
        else:
            lines.append("无：所有探针完全一致。")
        lines.append("")

        lines.append("## 复现")
        lines.append("")
        lines.append("```bash")
        lines.append("cd go_hive/go-hive && CGO_ENABLED=0 go build -trimpath -tags embed_ui -o dist/hive-embed ./cmd/hive")
        lines.append("uv run python go_hive/scripts/api_parity.py")
        lines.append("```")
        lines.append("")
        lines.append(
            "脚本每次自行挑选空闲端口、创建临时 HIVE_HOME、拉起两侧 serve，结束后清理（`--keep` 可保留）。"
        )
        lines.append(
            "Go 以 `-tags embed_ui` 构建时，Python 侧需存在已构建的 `core/frontend/dist`（或 wheel 内的 "
            "`framework/server/frontend`），否则未注册 `/api/*` 的 SPA fallback 探针会因两侧前端可用性不同而误报。"
        )
        lines.append("")
        return "\n".join(lines)

    @staticmethod
    def unique_sequence(values: list[str]) -> str:
        seen: set[str] = set()
        out: list[str] = []
        for value in values:
            if value in seen:
                continue
            seen.add(value)
            out.append(value)
        return " → ".join(out) if out else "<none>"

    @staticmethod
    def compact_sequence(values: list[str], limit: int = 80) -> str:
        if not values:
            return "<none>"
        head = " → ".join(values[:limit])
        if len(values) > limit:
            head += f" → …（共 {len(values)} 帧）"
        return head

    def git_branch(self) -> str:
        try:
            return subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=20,
            ).stdout.strip() or "<unknown>"
        except (OSError, subprocess.TimeoutExpired):
            return "<unknown>"

    def git_commit(self) -> str:
        try:
            return subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=20,
            ).stdout.strip() or "<unknown>"
        except (OSError, subprocess.TimeoutExpired):
            return "<unknown>"

    def matrix_payload(self) -> dict[str, Any]:
        """Machine-readable view of every probe, gap and coverage count.

        Additive output only: the Markdown report and PASS/FAIL logic are
        unchanged.  ``verdict`` uses the same ``EndpointResult.ok`` property as
        the summary table, and a registered gap never appears as PASS here.
        """
        matrix, gaps, closed = self.route_coverage_sets()
        shapes = self.contract_get_shapes()
        covered = matrix | gaps | closed
        contract_total = 0
        contract_path = REPO_ROOT / "go_hive" / "contracts" / "api-routes.json"
        try:
            data = json.loads(contract_path.read_text(encoding="utf-8"))
            routes = data.get("python", {}).get("routes", [])
            contract_total = len(routes) if isinstance(routes, list) else 0
        except (OSError, json.JSONDecodeError):
            contract_total = 0
        passed = sum(1 for r in self.results if r.ok)
        flow_checks = self.flow.get("checks", [])
        return {
            "generated_at": now_iso(),
            "repo": str(REPO_ROOT),
            "branch": self.git_branch(),
            "commit": self.git_commit(),
            "versions": {
                "python": self.py.version if self.py else "",
                "go": self.go.version if self.go else "",
            },
            "totals": {
                "probes": len(self.results),
                "passed": passed,
                "failed": len(self.results) - passed,
                "flow_pass": all(c.ok for c in flow_checks) if flow_checks else None,
                "contract_routes": contract_total,
                "contract_get_shapes": len(shapes),
                "covered_get_shapes": len(covered.intersection(shapes)),
                "read_gaps": len(self.read_gaps),
                "closed_read_gaps": len(self.closed_read_gaps),
                "unsupported_reads": len(self.unsupported_reads),
                "remaining_get_shapes": sorted(shapes - covered),
            },
            "results": [
                {
                    "name": r.name,
                    "method": r.method,
                    "path": r.path,
                    "route": self._normalized_route(r.route or r.path),
                    "py_status": r.py_status,
                    "go_status": r.go_status,
                    "verdict": "PASS" if r.ok else "FAIL",
                    "diff_count": r.diff_count,
                    "shape_diff": {
                        "count": r.shape_diff.count,
                        "missing_in_go": list(r.shape_diff.missing_in_go),
                        "extra_in_go": list(r.shape_diff.extra_in_go),
                        "type_mismatch": list(r.shape_diff.type_mismatch),
                    },
                    "checks": [
                        {"label": c.label, "ok": c.ok, "detail": c.detail}
                        for c in r.semantic
                    ],
                    "notes": list(r.notes),
                }
                for r in self.results
            ],
            "read_gaps": list(self.read_gaps),
            "closed_read_gaps": list(self.closed_read_gaps),
            "unsupported_reads": list(self.unsupported_reads),
        }

    # -- lifecycle ---------------------------------------------------------

    def run(self) -> int:
        exit_code = 1
        try:
            self.prepare()
            steps = [
                ("静态端点", self.probe_static),
                ("创建会话", self.create_sessions),
                ("扩展读取", self.probe_extended_reads),
            ]
            if not self.args.skip_flow:
                steps.append(("对话流程", self.run_flow))
            steps.append(("会话端点", self.probe_session_surface))
            if not self.args.skip_flow and not self.args.skip_restart:
                steps.append(("重启场景", self.probe_restart_scenario))

            for label, step in steps:
                started = time.time()
                step()
                self.phases.append({"label": label, "seconds": round(time.time() - started, 2)})
                if self.record_crashes():
                    print(f"[parity] aborting after «{label}»: a server exited mid-run")
                    break
            self.collect_artifacts()
            self.collect_findings()
            report = self.report_text()
            report_path = Path(self.args.report).expanduser()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(report, encoding="utf-8")
            passed = sum(1 for r in self.results if r.ok)
            flow_ok = all(c.ok for c in self.flow.get("checks", [])) if self.flow.get("checks") else None
            print("")
            print(f"[parity] report: {report_path}")
            if self.args.matrix_json:
                matrix_path = Path(self.args.matrix_json).expanduser()
                matrix_path.parent.mkdir(parents=True, exist_ok=True)
                matrix_path.write_text(
                    json.dumps(self.matrix_payload(), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print(f"[parity] matrix: {matrix_path}")
            print(f"[parity] endpoints: {passed}/{len(self.results)} PASS")
            if self.read_gaps:
                print(f"[parity] read gaps: {len(self.read_gaps)} registered (not counted as PASS)")
            if self.closed_read_gaps:
                print(f"[parity] read gaps: {len(self.closed_read_gaps)} previously registered now match")
            if self.unsupported_reads:
                print(f"[parity] read routes unsupported on a fresh home: {len(self.unsupported_reads)}")
            if flow_ok is not None:
                print(f"[parity] flow: {'PASS' if flow_ok else 'FAIL'}")
            for index, text in enumerate(self.top_findings(5), 1):
                print(f"[parity] diff {index}: {text}")
            exit_code = 0 if passed == len(self.results) and flow_ok is not False and not self.crashes else 1
        finally:
            if self.py:
                terminate(self.py)
            if self.go:
                terminate(self.go)
            if not self.args.keep and self.root.is_dir():
                shutil.rmtree(self.root, ignore_errors=True)
        return exit_code


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Go vs Python hive API parity harness")
    parser.add_argument("--go-dir", default=str(DEFAULT_GO_DIR), help="Go module directory")
    parser.add_argument("--go-binary", default=str(DEFAULT_GO_BINARY), help="Go binary (built if missing)")
    parser.add_argument("--no-build", action="store_true", help="Fail instead of building the Go binary")
    parser.add_argument("--report", default=str(DEFAULT_REPORT), help="Report path")
    parser.add_argument(
        "--matrix-json",
        default="",
        help="Optional machine-readable matrix path (same probes/verdicts as the report)",
    )
    parser.add_argument(
        "--extensions",
        default=str(DEFAULT_EXTENSION_REGISTRY),
        help="Machine-checked Go event-taxonomy extension registry",
    )
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Shell env file with the LLM key")
    parser.add_argument("--workdir", default="", help="Directory for temp HIVE_HOMEs (default: TMPDIR)")
    parser.add_argument("--port-python", type=int, default=0, help="Pin the Python port")
    parser.add_argument("--port-go", type=int, default=0, help="Pin the Go port")
    parser.add_argument("--sse-seconds", type=float, default=10.0, help="SSE window per side")
    parser.add_argument("--reply-timeout", type=float, default=CHAT_REPLY_TIMEOUT_S, help="Seconds to wait for the assistant turn")
    parser.add_argument("--skip-flow", action="store_true", help="Endpoint probes only; no LLM call")
    parser.add_argument("--skip-restart", action="store_true", help="Skip the restart / stale-session scenario")
    parser.add_argument("--stale-seconds", type=float, default=10.0, help="Restart-scenario measurement window")
    parser.add_argument("--stale-post-cap", type=int, default=30, help="Max POST /api/sessions during that window (bounds LLM spend)")
    parser.add_argument("--keep", action="store_true", help="Keep the temp HIVE_HOMEs and logs")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        return Harness(args).run()
    except ParityError as exc:
        print(f"[parity] error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
