#!/usr/bin/env python3
"""Go hive vs Python hive — bounded API write/state matrix.

Companion to ``api_parity.py``.  The read harness deliberately stays
side-effect free; this script exercises the write routes a fresh install can
use without touching user state, credentials, the network, or the real
``~/.hive`` home:

  * config: feature flags, memory settings, profile, LLM selection, LLM
    sections, provider library, rate limits, sentinel tuning, external skills
  * models: custom endpoints, a non-LLM slot reset, and a slot switched to a
    local OpenAI-compatible stub
  * MCP server registry: add, disable, enable, mode, local health handshake,
    remove
  * prompts: create, patch, read back, delete, 404 after delete
  * memory files: create, update, history, restore, delete, 404 after delete
  * sessions: create, record-message, attachment upload, report bundle, fork,
    presence, dismiss-pivot, task archive/unarchive, mark-colony-spawned,
    title update, queen-session get/select/new, bootable colony load and
    unload, worker stop-all/unknown-stop, cancel-queen, resolve-missed,
    pending skill-install approval, delete, history delete
  * session timer triggers: create, patch, deactivate, activate, idempotent
    repeats
  * queens: profile/persona/LLM/tools/avatar, soul save/rollback/proposal
    acceptance, custom queen create/remove/restore, queen-scoped skill CRUD
  * colonies: chunked import + legacy multipart import + scaffold, worker
    profiles, notifications put/get/test (Hive channel, not connected), tool
    allowlist, tracker row update, rename, soft delete, upload cancel
  * credentials: unknown-provider key validation and an agent credential check
    with `verify=false`
  * user-scoped skill upload
  * browser context close (no browser running -> empty list)
  * agent metadata patch, credential check, and soft delete

Every probe runs against throwaway ``HIVE_HOME`` directories and local ports;
the script never reads or writes the caller's real home.  It compares HTTP
status codes, recursive JSON key/type shape, endpoint-specific semantic values,
and the observable state transitions produced by follow-up reads.  Existing
read checks in ``api_parity.py`` are not modified.

Route coverage is explicit for all 131 non-GET contract routes: every route is
either probed here or carries one precise reason code from
``api_write_coverage.py``.

Usage:
    uv run python go_hive/scripts/api_write_matrix.py
    uv run python go_hive/scripts/api_write_matrix.py --keep
    uv run python go_hive/scripts/api_write_matrix.py --no-build --port-python 18900 --port-go 18901

Exit codes: 0 when every write probe passes, 1 when a probe fails, 2 when the
harness itself cannot prepare the two servers or the contract coverage is
incomplete.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

import api_parity as ap  # noqa: E402 - path setup must come first
import api_write_coverage as coverage  # noqa: E402 - path setup must come first

DEFAULT_GO_DIR = REPO_ROOT / "go_hive" / "go-hive"
DEFAULT_GO_BINARY = DEFAULT_GO_DIR / "dist" / "hive-embed"
EVIDENCE_DIR = REPO_ROOT / "go_hive" / "docs" / "e2e-assets" / "api-write-full-20261203"
DEFAULT_REPORT = EVIDENCE_DIR / "REPORT.md"
DEFAULT_JSON = EVIDENCE_DIR / "matrix.json"
DEFAULT_ROUTE_COVERAGE = EVIDENCE_DIR / "route-coverage.json"
DEFAULT_ENV_FILE = Path.home() / ".hive-go" / "env"

PROMPT_TITLE = "Write Matrix Prompt"
PROMPT_TITLE_UPDATED = "Write Matrix Prompt v2"
MEMORY_REL = "global/write-matrix-probe.md"
SESSION_TITLE = "Write Matrix Session"
TRIGGER_NAME = "Write Matrix Timer"
TRIGGER_TASK = "write matrix probe"
TRIGGER_TASK_UPDATED = "write matrix probe updated"
EXTERNAL_SKILL_NAME = "write-matrix-skill"
COLONY_ID = "matrix_colony"
COLONY_RENAMED = "matrix_colony_b"
LEGACY_COLONY_ID = "matrix_legacy"
SCAFFOLD_COLONY_ID = "matrix_scaffold"
CUSTOM_QUEEN_ID = "matrix_queen"
CUSTOM_SKILL_NAME = "matrix-custom-skill"
CUSTOM_SKILL_RENAMED = "matrix-custom-skill-v2"
LOAD_COLONY_ID = "matrix_load_colony"
SKILL_INSTALL_ID = "matrix-skill-request"
SKILL_INSTALL_NAME = "matrix-installed-skill"
SOUL_PROPOSAL_ID = "matrix-soul-proposal"
SOUL_ITEM_TEXT = "write matrix soul item"
SOUL_PROPOSAL_TEXT = "write matrix proposal item"
AGENT_NAME = "matrix_agent"
ATTACHMENT_NAME = "matrix-note.txt"
ATTACHMENT_BODY = "matrix attachment body"
RECORDED_MESSAGE = "matrix recorded message"
RATE_LIMIT_KEY = "linkedin.invite.daily"
RATE_LIMIT_VALUE = 25
RATE_LIMIT_RESTORED = 50

# A failed probe only stops the run when it is not registered here.  Each entry
# must carry the same honesty standard as api_parity.py's read gaps: measured
# evidence and a reason, never a guess.  A registered gap is not PASS.
REGISTERED_WRITE_GAPS: dict[str, str] = {
    "女王技能-重载": (
        "Go returns an extra `live` object (`live.reloaded/runtimes/targets/errors/failed`) that the Python "
        "reference does not return; the shared fields match. The Go payload exposes useful reload telemetry, so "
        "this is registered as a shape gap rather than silently trimmed."
    ),
}

WriteChecks = Callable[[object, object, dict[str, Any], dict[str, Any]], list[ap.SemanticCheck]]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _norm_dates(text: object) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "<date>", text)


def _find_item(payload: object, container: str, key: str, value: object) -> dict[str, Any] | None:
    items = ap.values_at(payload, container)
    if not isinstance(items, list):
        return None
    for item in items:
        if isinstance(item, dict) and item.get(key) == value:
            return item
    return None


def _items(payload: object, container: str) -> list[Any]:
    items = ap.values_at(payload, container)
    return items if isinstance(items, list) else []


def _find_item_by(payload: object, container: str, match: dict[str, object]) -> dict[str, Any] | None:
    items = ap.values_at(payload, container)
    if not isinstance(items, list):
        return None
    for item in items:
        if isinstance(item, dict) and all(item.get(key) == value for key, value in match.items()):
            return item
    return None


def _check(label: str, ok: bool, detail: str = "") -> ap.SemanticCheck:
    return ap.SemanticCheck(label, ok, detail)


def _same(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    return _check(label, pv == gv, f"python={pv!r} go={gv!r}")


def _same_nonempty_str(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    ok = isinstance(pv, str) and pv != "" and isinstance(gv, str) and gv != ""
    return _check(label, ok and pv == gv, f"python={pv!r} go={gv!r}")


def _both_nonempty_str(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    ok = isinstance(pv, str) and pv != "" and isinstance(gv, str) and gv != ""
    return _check(label, ok, f"python={pv!r} go={gv!r}")


def _same_bool(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    return _check(label, isinstance(pv, bool) and pv == gv, f"python={pv!r} go={gv!r}")


def _same_number(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    ok = isinstance(pv, (int, float)) and not isinstance(pv, bool)
    ok = ok and isinstance(gv, (int, float)) and not isinstance(gv, bool)
    return _check(label, ok and pv == gv, f"python={pv!r} go={gv!r}")


def _both_number(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    ok = isinstance(pv, (int, float)) and not isinstance(pv, bool)
    ok = ok and isinstance(gv, (int, float)) and not isinstance(gv, bool)
    return _check(label, ok, f"python={pv!r} go={gv!r}")


def _same_text(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    pn, gn = _norm_dates(pv), _norm_dates(gv)
    return _check(label, pn != "" and pn == gn, f"python={pn[:160]!r} go={gn[:160]!r}")


def _nonempty_list(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    ok = isinstance(pv, list) and pv and isinstance(gv, list) and gv
    return _check(label, bool(ok), f"python={pv!r} go={gv!r}")


def _empty_list(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    return _check(label, pv == [] and gv == [], f"python={pv!r} go={gv!r}")


def _list_field(
    label: str,
    container: str,
    match: dict[str, object],
    field: str,
    expected: object,
) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        py_item = _find_item_by(py, container, match)
        go_item = _find_item_by(go, container, match)
        pv = ap.values_at(py_item, field) if py_item is not None else None
        gv = ap.values_at(go_item, field) if go_item is not None else None
        return [
            _check(
                label,
                py_item is not None and go_item is not None and pv == expected and gv == expected,
                f"python={pv!r} go={gv!r}",
            )
        ]

    return checks


def _list_contains(label: str, dotted: str, value_key: str, expected: object) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        items = ap.values_at(py, dotted)
        pv = bool(
            isinstance(items, list)
            and any(isinstance(item, dict) and item.get(value_key) == expected for item in items)
        )
        items = ap.values_at(go, dotted)
        gv = bool(
            isinstance(items, list)
            and any(isinstance(item, dict) and item.get(value_key) == expected for item in items)
        )
        return [_check(label, pv and gv, f"python={pv} go={gv}")]

    return checks


def _list_has_value(label: str, dotted: str, expected: object) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
        return [
            _check(
                label,
                isinstance(pv, list) and expected in pv and isinstance(gv, list) and expected in gv,
                f"python={pv!r} go={gv!r}",
            )
        ]

    return checks


def _event_content(label: str, event_type: str, content: str) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        def found(payload: object) -> bool:
            events = ap.values_at(payload, "events")
            if not isinstance(events, list):
                return False
            return any(
                isinstance(event, dict)
                and event.get("type") == event_type
                and ap.values_at(event, "data.content") == content
                for event in events
            )

        return [_check(label, found(py) and found(go), f"python={found(py)} go={found(go)}")]

    return checks


def _path_suffix(label: str, dotted: str, suffix: str) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
        ok = isinstance(pv, str) and pv.endswith(suffix) and isinstance(gv, str) and gv.endswith(suffix)
        return [_check(label, ok, f"python={pv!r} go={gv!r}")]

    return checks


def _side_echo(label: str, dotted: str, ctx_key: str) -> WriteChecks:
    def checks(py: object, go: object, pctx: dict[str, Any], gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
        return [
            _check(
                label,
                pv == pctx.get(ctx_key) and gv == gctx.get(ctx_key),
                f"python={pv!r} go={gv!r}",
            )
        ]

    return checks


def _item_field(
    label: str,
    container: str,
    key: str,
    ctx_key: str,
    field: str,
    expected: object | None = None,
) -> WriteChecks:
    """Assert one field of the item stored under ``ctx_key``.

    When ``expected`` is None the value must echo that side's stored id; when it
    is given both sides must carry exactly that value.
    """

    def checks(py: object, go: object, pctx: dict[str, Any], gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        py_item = _find_item(py, container, key, pctx.get(ctx_key))
        go_item = _find_item(go, container, key, gctx.get(ctx_key))
        pv = ap.values_at(py_item, field) if py_item is not None else None
        gv = ap.values_at(go_item, field) if go_item is not None else None
        wanted_py = pctx.get(ctx_key) if expected is None else expected
        wanted_go = gctx.get(ctx_key) if expected is None else expected
        return [
            _check(
                label,
                py_item is not None and go_item is not None and pv == wanted_py and gv == wanted_go,
                f"python={pv!r} go={gv!r}",
            )
        ]

    return checks


def _item_absent(label: str, container: str, key: str, ctx_key: str) -> WriteChecks:
    def checks(py: object, go: object, pctx: dict[str, Any], gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        py_item = _find_item(py, container, key, pctx.get(ctx_key))
        go_item = _find_item(go, container, key, gctx.get(ctx_key))
        return [
            _check(
                label,
                py_item is None and go_item is None,
                f"python={py_item is not None} go={go_item is not None}",
            )
        ]

    return checks


def _side_dict_equals(label: str, dotted: str, ctx_key: str) -> WriteChecks:
    def checks(py: object, go: object, pctx: dict[str, Any], gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
        return [
            _check(
                label,
                pv == pctx.get(ctx_key) and gv == gctx.get(ctx_key),
                f"python={pv!r} go={gv!r}",
            )
        ]

    return checks


def _same_id_template(label: str, dotted: str, ctx_key: str) -> WriteChecks:
    """Compare two messages after replacing each side's dynamic id."""

    def checks(py: object, go: object, pctx: dict[str, Any], gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
        pid, gid = pctx.get(ctx_key), gctx.get(ctx_key)
        pn = pv.replace(str(pid), "<id>") if isinstance(pv, str) and pid else pv
        gn = gv.replace(str(gid), "<id>") if isinstance(gv, str) and gid else gv
        return [
            _check(
                label,
                isinstance(pn, str) and pn != "" and pn == gn,
                f"python={pn!r} go={gn!r}",
            )
        ]

    return checks


def _feature_names(py: object, go: object) -> list[ap.SemanticCheck]:
    py_features = ap.values_at(py, "features")
    go_features = ap.values_at(go, "features")
    pnames = sorted(py_features) if isinstance(py_features, dict) else []
    gnames = sorted(go_features) if isinstance(go_features, dict) else []
    pvals = list(py_features.values()) if isinstance(py_features, dict) else []
    gvals = list(go_features.values()) if isinstance(go_features, dict) else []
    return [
        _check(
            "feature 名称集合相同",
            pnames == gnames and len(pnames) == 4,
            f"python={pnames} go={gnames}",
        ),
        _check(
            "feature 值都是布尔",
            all(isinstance(value, bool) for value in pvals) and all(isinstance(value, bool) for value in gvals),
            f"python={pvals} go={gvals}",
        ),
    ]


def _soul_item_text(payload: object, key: str, index: int = 0) -> object:
    sections = ap.values_at(payload, "sections")
    if not isinstance(sections, list):
        return None
    for section in sections:
        if not isinstance(section, dict) or section.get("key") != key:
            continue
        items = section.get("items")
        if isinstance(items, list) and len(items) > index and isinstance(items[index], dict):
            return items[index].get("text")
    return None


def _soul_item_check(label: str, key: str, expected: str, index: int = 0) -> WriteChecks:
    def checks(py: object, go: object, _pctx: dict[str, Any], _gctx: dict[str, Any]) -> list[ap.SemanticCheck]:
        pv = _soul_item_text(py, key, index)
        gv = _soul_item_text(go, key, index)
        return [_check(label, pv == expected and gv == expected, f"python={pv!r} go={gv!r}")]

    return checks


class _ModelsEndpointHandler(http.server.BaseHTTPRequestHandler):
    """Local OpenAI-compatible /models endpoint for the model-slot probe."""

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if self.path.rstrip("/") not in ("/v1/models", "/models"):
            self.send_error(404)
            return
        body = json.dumps({"data": [{"id": "matrix-model", "max_context_tokens": 8192}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base signature
        pass


@dataclass
class DiskEvidence:
    label: str
    python: object
    go: object


class WriteMatrix:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.root = (
            Path(args.workdir).expanduser()
            if args.workdir
            else Path(os.environ.get("TMPDIR", "/tmp")) / f"hive-write-matrix-{os.getpid()}"
        )
        self.py: ap.Side | None = None
        self.go: ap.Side | None = None
        self.results: list[ap.EndpointResult] = []
        self.ctx: dict[str, dict[str, Any]] = {"python": {}, "go": {}}
        self.state: dict[str, Any] = {}
        self.disk: list[DiskEvidence] = []
        self.phases: list[dict[str, Any]] = []
        self.route_rows: list[dict[str, Any]] = []
        self.coverage_summary: dict[str, Any] = {}
        self.models_server: http.server.ThreadingHTTPServer | None = None
        self.models_api_base = ""

    # -- setup -------------------------------------------------------------

    def prepare(self) -> None:
        if not (REPO_ROOT / "core" / "framework" / "cli.py").is_file():
            raise ap.ParityError(f"cannot find the Python hive checkout under {REPO_ROOT}")
        go_dir = Path(self.args.go_dir).expanduser()
        if not (go_dir / "cmd" / "hive").is_dir():
            raise ap.ParityError(f"cannot find the Go hive checkout under {go_dir}")
        binary = Path(self.args.go_binary).expanduser()
        if not binary.is_file():
            if self.args.no_build:
                raise ap.ParityError(f"Go binary missing: {binary} (run without --no-build)")
            tags = []
            if (go_dir / "internal" / "server" / "uiembed" / "dist" / "index.html").is_file():
                tags = ["-tags", "embed_ui"]
            proc = subprocess.run(
                ["go", "build", *tags, "-o", str(binary), "./cmd/hive"],
                cwd=str(go_dir),
                capture_output=True,
                text=True,
                timeout=900,
            )
            if proc.returncode != 0:
                raise ap.ParityError(f"go build failed:\n{proc.stdout}\n{proc.stderr}")

        file_env = ap.load_env_file(Path(self.args.env_file).expanduser())
        if ap.LLM_KEY_ENV not in os.environ and ap.LLM_KEY_ENV in file_env:
            os.environ[ap.LLM_KEY_ENV] = file_env[ap.LLM_KEY_ENV]
        if not os.environ.get(ap.LLM_KEY_ENV):
            raise ap.ParityError(
                f"{ap.LLM_KEY_ENV} is not set and not present in {self.args.env_file}. "
                "POST /api/sessions starts a queen runtime; set the key or use --skip-flow "
                "in api_parity.py for a read-only run."
            )

        self.root.mkdir(parents=True, exist_ok=True)
        self.models_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ModelsEndpointHandler)
        threading.Thread(target=self.models_server.serve_forever, daemon=True).start()
        self.models_api_base = f"http://127.0.0.1:{self.models_server.server_address[1]}/v1"
        self.ctx["python"]["models_api_base"] = self.models_api_base
        self.ctx["go"]["models_api_base"] = self.models_api_base
        py_home, py_key = ap.make_home(self.root, "python-home", ap.LLM_KEY_ENV)
        go_home, go_key = ap.make_home(self.root, "go-home", ap.LLM_KEY_ENV)

        py_port = self.args.port_python or ap.free_port()
        go_port = self.args.port_go or ap.free_port()
        while go_port == py_port:
            go_port = ap.free_port()

        self.py = ap.Side("python", "Python hive", py_port, py_home, self.root / "logs" / "python.log")
        self.go = ap.Side("go", "Go hive", go_port, go_home, self.root / "logs" / "go.log")

        base_env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "HIVE_HOME",
                "HIVE_CREDENTIAL_KEY",
                "HIVE_RUNTIME_PORT",
                "HIVE_DESKTOP_TOKEN",
                "HIVE_CLOUD_BASE",
                "HIVE_CLOUD_JWT",
            }
        }
        base_env["PYTHONUNBUFFERED"] = "1"
        py_tmp = self.root / "tmp-python"
        go_tmp = self.root / "tmp-go"
        py_tmp.mkdir(parents=True, exist_ok=True)
        go_tmp.mkdir(parents=True, exist_ok=True)
        py_env = dict(base_env, HIVE_HOME=str(py_home), HIVE_CREDENTIAL_KEY=py_key, TMPDIR=str(py_tmp))
        go_env = dict(base_env, HIVE_HOME=str(go_home), HIVE_CREDENTIAL_KEY=go_key, TMPDIR=str(go_tmp))
        py_env["HIVE_RESOURCE_INTERVAL_S"] = "0.5"
        go_env["HIVE_RESOURCE_INTERVAL_S"] = "0.5"

        uv = shutil.which("uv")
        if uv is None:
            raise ap.ParityError("uv is not on PATH; the Python side is started with `uv run --offline hive`")
        self.py.argv = [uv, "run", "--offline", "hive", "serve", "--host", "127.0.0.1", "--port", str(py_port)]
        self.py.cwd = REPO_ROOT
        self.py.env = py_env
        self.go.argv = [str(binary), "serve", "--host", "127.0.0.1", "--port", str(go_port)]
        self.go.cwd = go_dir
        self.go.env = go_env

        print(f"[write-matrix] python home: {py_home}")
        print(f"[write-matrix] go home:     {go_home}")
        print(f"[write-matrix] ports: python={py_port} go={go_port}")
        self.py.started_at = time.time()
        ap.spawn(self.py)
        self.go.started_at = time.time()
        ap.spawn(self.go)
        ap.wait_health(self.py, ap.MAX_HEALTH_WAIT_S)
        ap.wait_health(self.go, ap.MAX_HEALTH_WAIT_S)
        self.py.version = self.read_version([uv, "run", "--offline", "hive", "--version"], REPO_ROOT, py_env)
        self.go.version = self.read_version([str(binary), "--version"], go_dir, go_env)

    @staticmethod
    def read_version(argv: list[str], cwd: Path, env: dict[str, str]) -> str:
        try:
            proc = subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=60)
            return proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "<unknown>"
        except (OSError, subprocess.TimeoutExpired):
            return "<unknown>"

    # -- HTTP helpers ------------------------------------------------------

    def _request(
        self,
        side: ap.Side,
        method: str,
        path: str,
        body: object | None,
        *,
        raw: bytes | None = None,
        content_type: str = "",
    ) -> ap.HttpResult:
        if raw is None:
            return ap.http_request(method, side.base_url + path, body=body, timeout=120)
        headers = {"Accept": "application/json", "Content-Type": content_type}
        request = urllib.request.Request(side.base_url + path, data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw_body = response.read().decode("utf-8", errors="replace")
                status = response.status
        except urllib.error.HTTPError as exc:
            raw_body = exc.read().decode("utf-8", errors="replace")
            status = exc.code
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return ap.HttpResult(status=0, payload=None, raw="", error=str(exc))
        try:
            payload = json.loads(raw_body) if raw_body.strip() else None
        except json.JSONDecodeError:
            return ap.HttpResult(status=status, payload=None, raw=raw_body, error="non-JSON body")
        return ap.HttpResult(status=status, payload=payload, raw=raw_body)

    @staticmethod
    def _format_value(value: object, ctx: dict[str, Any]) -> object:
        if isinstance(value, str):
            if value.startswith("{") and value.endswith("}") and value[1:-1] in ctx:
                return ctx[value[1:-1]]
            return value
        if isinstance(value, list):
            return [WriteMatrix._format_value(item, ctx) for item in value]
        if isinstance(value, dict):
            return {
                str(WriteMatrix._format_value(key, ctx)): WriteMatrix._format_value(item, ctx)
                for key, item in value.items()
            }
        return value

    def step(
        self,
        name: str,
        method: str,
        path_template: str,
        *,
        body: object | None = None,
        raw: bytes | None = None,
        content_type: str = "",
        expect: int = 200,
        checks: WriteChecks | None = None,
        route: str = "",
        notes: list[str] | None = None,
        ignore_prefixes: set[str] | None = None,
        requires_json: bool = True,
    ) -> tuple[ap.HttpResult, ap.HttpResult]:
        assert self.py and self.go
        py_path = path_template.format(**self.ctx["python"])
        go_path = path_template.format(**self.ctx["go"])
        py_body = self._format_value(body, self.ctx["python"]) if body is not None else None
        go_body = self._format_value(body, self.ctx["go"]) if body is not None else None
        py = self._request(self.py, method, py_path, py_body, raw=raw, content_type=content_type)
        go = self._request(self.go, method, go_path, go_body, raw=raw, content_type=content_type)

        semantic: list[ap.SemanticCheck] = [
            _check(
                f"状态码为 {expect}",
                py.status == expect and go.status == expect,
                f"python={py.status} go={go.status}",
            )
        ]
        if checks is not None:
            semantic.extend(checks(py.payload, go.payload, self.ctx["python"], self.ctx["go"]))
        result = ap.evaluate(
            name,
            method,
            route or path_template,
            py,
            go,
            semantic,
            requires_json=requires_json,
            notes=notes,
            ignore_prefixes=ignore_prefixes,
            route=route or path_template,
        )
        self.results.append(result)
        marker = "PASS" if result.ok else "FAIL"
        print(f"[write-matrix] {marker:4s} {name}: python={py.status} go={go.status}")
        return py, go

    def remember(self, key: str, py: ap.HttpResult, go: ap.HttpResult, field: str) -> None:
        self.remember_value(key, py, go, field)

    def remember_value(self, key: str, py: ap.HttpResult, go: ap.HttpResult, dotted: str) -> None:
        py_value = ap.values_at(py.payload, dotted)
        go_value = ap.values_at(go.payload, dotted)
        if py_value is None or go_value is None:
            raise ap.ParityError(f"{key}: both sides must return a value at {dotted!r}")
        self.ctx["python"][key] = py_value
        self.ctx["go"][key] = go_value

    @staticmethod
    def session_dir(side: ap.Side, session_id: str) -> Path:
        for candidate in (side.home / "queens").rglob(f"{session_id}/meta.json"):
            return candidate.parent
        raise ap.ParityError(f"cannot locate session dir for {session_id}")

    @staticmethod
    def _read_config(home: Path) -> dict[str, Any]:
        path = home / "configuration.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    @staticmethod
    def _write_config(home: Path, config: dict[str, Any]) -> None:
        (home / "configuration.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    def configure_soul(self, queen_id: str) -> None:
        """Give the throwaway queens a soul config; there is no API route that creates one."""
        assert self.py and self.go
        for side in (self.py, self.go):
            config = self._read_config(side.home)
            soul = config.setdefault("soul", {})
            queens = soul.setdefault("queens", {})
            queens[queen_id] = {
                "enabled": True,
                "sections": [{"key": "now", "title": "Now", "limit": 300}],
            }
            self._write_config(side.home, config)

    def write_soul_proposal(self, queen_id: str, base_version: int) -> None:
        assert self.py and self.go
        proposal = {
            "id": SOUL_PROPOSAL_ID,
            "created_at": "2026-12-05T00:00:00+08:00",
            "base_version": base_version,
            "edits": [
                {
                    "op": "add",
                    "section": "now",
                    "text": SOUL_PROPOSAL_TEXT,
                    "old": "",
                    "date": "",
                    "evidence": [],
                    "reason": "",
                    "expired": False,
                }
            ],
            "summary": "write matrix probe",
            "status": "pending",
            "applied": [],
            "sources": [],
            "bootstrap": False,
            "probes": [],
        }
        for side in (self.py, self.go):
            folder = side.home / "queens" / queen_id / "soul" / "proposals"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{SOUL_PROPOSAL_ID}.json").write_text(json.dumps(proposal), encoding="utf-8")

    def write_skill_install_request(self) -> None:
        assert self.py and self.go
        request = [
            {
                "id": SKILL_INSTALL_ID,
                "name": SKILL_INSTALL_NAME,
                "description": "write matrix installed skill",
                "body": "# Matrix Installed Skill\n\nBody.\n",
                "files": [],
                "requested_at": "2026-12-05T00:00:00+08:00",
                "status": "pending",
            }
        ]
        for side in (self.py, self.go):
            directory = self.session_dir(side, str(self.ctx[side.key]["session_id"]))
            (directory / "skill_installs.json").write_text(json.dumps(request), encoding="utf-8")
        self.ctx["python"]["skill_install_id"] = SKILL_INSTALL_ID
        self.ctx["go"]["skill_install_id"] = SKILL_INSTALL_ID

    def observe_dm_worker_fallbacks(self) -> None:
        """Record the DM-session worker fallback difference without asserting parity.

        Upstream gives every queen DM session a unified ColonyRuntime; the Go DM
        session is runtime-free.  The loaded-colony probes above exercise the
        real worker registry; this observation keeps the DM-state difference
        visible instead of hiding it behind those probes.
        """
        assert self.py and self.go
        observations: dict[str, Any] = {}
        cases = [
            ("stop_all", "POST", "/workers/stop-all", None),
            ("stop_unknown", "POST", "/workers/no_such_worker/stop", None),
            ("cancel_queen", "POST", "/cancel-queen", None),
        ]
        for label, method, suffix, body in cases:
            py = self._request(self.py, method, f"/api/sessions/{self.ctx['python']['session_id']}{suffix}", body)
            go = self._request(self.go, method, f"/api/sessions/{self.ctx['go']['session_id']}{suffix}", body)
            observations[label] = {
                "python": {"status": py.status, "payload": py.payload},
                "go": {"status": go.status, "payload": go.payload},
            }
        self.state["dm_worker_fallback_observation"] = observations

    # -- config scenarios --------------------------------------------------

    def run_config_features(self) -> None:
        py_base, go_base = self.step(
            "配置功能开关-基线",
            "GET",
            "/api/config/features",
            route="/api/config/features",
            checks=lambda py, go, _pctx, _gctx: _feature_names(py, go),
        )
        self.ctx["python"]["features_baseline"] = ap.values_at(py_base.payload, "features")
        self.ctx["go"]["features_baseline"] = ap.values_at(go_base.payload, "features")

        py, go = self.step(
            "配置功能开关-写入",
            "PUT",
            "/api/config/features",
            body={"features": {"memory_timeline": True}},
            route="/api/config/features",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("memory_timeline 已打开", py, go, "features.memory_timeline"),
                _same_number("colonies_applied 是数字", py, go, "colonies_applied"),
            ],
        )
        self.state["features_after_write"] = {"python": py.payload, "go": go.payload}

        self.step(
            "配置功能开关-读回",
            "GET",
            "/api/config/features",
            route="/api/config/features",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("memory_timeline 读回为 true", py, go, "features.memory_timeline"),
            ],
        )
        self.step(
            "配置功能开关-恢复",
            "PUT",
            "/api/config/features",
            body={"features": self.ctx["python"]["features_baseline"]},
            route="/api/config/features",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("恢复后 memory_timeline 为 false", py, go, "features.memory_timeline"),
            ],
        )
        py, go = self.step(
            "配置功能开关-恢复读回",
            "GET",
            "/api/config/features",
            route="/api/config/features",
            checks=lambda py, go, pctx, gctx: [
                _side_dict_equals("features 恢复到基线", "features", "features_baseline")(py, go, pctx, gctx)[0],
                _feature_names(py, go)[0],
            ],
        )
        self.state["features_after_restore"] = {"python": py.payload, "go": go.payload}

    def run_config_memory(self) -> None:
        py_base, go_base = self.step(
            "记忆设置-基线",
            "GET",
            "/api/config/memory",
            route="/api/config/memory",
            checks=lambda py, go, _pctx, _gctx: [
                _same("recall_mode 相同", py, go, "memory.recall_mode"),
                _same("recall_modes 相同", py, go, "memory.recall_modes"),
            ],
        )
        py_mode = ap.values_at(py_base.payload, "memory.recall_mode")
        go_mode = ap.values_at(go_base.payload, "memory.recall_mode")
        if not isinstance(py_mode, str) or not isinstance(go_mode, str):
            raise ap.ParityError("memory baseline did not expose recall_mode")
        self.ctx["python"]["recall_mode_baseline"] = py_mode
        self.ctx["go"]["recall_mode_baseline"] = go_mode
        target = "background" if py_mode != "background" else "index"

        self.step(
            "记忆设置-写入",
            "PUT",
            "/api/config/memory",
            body={"memory": {"recall_mode": target}},
            route="/api/config/memory",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    f"recall_mode 写入为 {target}",
                    ap.values_at(py, "memory.recall_mode") == target
                    and ap.values_at(go, "memory.recall_mode") == target,
                    f"python={ap.values_at(py, 'memory.recall_mode')!r} go={ap.values_at(go, 'memory.recall_mode')!r}",
                ),
                _same("recall_modes 不变", py, go, "memory.recall_modes"),
            ],
        )
        self.step(
            "记忆设置-读回",
            "GET",
            "/api/config/memory",
            route="/api/config/memory",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    f"recall_mode 读回为 {target}",
                    ap.values_at(py, "memory.recall_mode") == target
                    and ap.values_at(go, "memory.recall_mode") == target,
                    f"python={ap.values_at(py, 'memory.recall_mode')!r} go={ap.values_at(go, 'memory.recall_mode')!r}",
                ),
            ],
        )
        self.step(
            "记忆设置-恢复",
            "PUT",
            "/api/config/memory",
            body={"memory": {"recall_mode": self.ctx["python"]["recall_mode_baseline"]}},
            route="/api/config/memory",
            checks=lambda py, go, _pctx, _gctx: [
                _same("recall_mode 恢复为 index", py, go, "memory.recall_mode"),
            ],
        )
        py, go = self.step(
            "记忆设置-恢复读回",
            "GET",
            "/api/config/memory",
            route="/api/config/memory",
            checks=lambda py, go, pctx, gctx: [
                _check(
                    "recall_mode 恢复到基线",
                    ap.values_at(py, "memory.recall_mode") == pctx.get("recall_mode_baseline")
                    and ap.values_at(go, "memory.recall_mode") == gctx.get("recall_mode_baseline"),
                    f"python={ap.values_at(py, 'memory.recall_mode')!r} go={ap.values_at(go, 'memory.recall_mode')!r}",
                ),
            ],
        )
        self.state["memory_after_restore"] = {"python": py.payload, "go": go.payload}

    def run_config_profile(self) -> None:
        py_base, go_base = self.step(
            "用户档案-基线",
            "GET",
            "/api/config/profile",
            route="/api/config/profile",
            checks=lambda py, go, _pctx, _gctx: [
                _same("displayName 相同", py, go, "displayName"),
                _same("about 相同", py, go, "about"),
            ],
        )
        self.ctx["python"]["profile_baseline"] = py_base.payload if isinstance(py_base.payload, dict) else {}
        self.ctx["go"]["profile_baseline"] = go_base.payload if isinstance(go_base.payload, dict) else {}

        self.step(
            "用户档案-写入",
            "PUT",
            "/api/config/profile",
            body={"displayName": "Write Matrix User", "about": "write matrix probe"},
            route="/api/config/profile",
            checks=lambda py, go, _pctx, _gctx: [
                _same("displayName 写入相同", py, go, "displayName"),
                _same("about 写入相同", py, go, "about"),
                _same("theme 不变", py, go, "theme"),
            ],
        )
        self.step(
            "用户档案-读回",
            "GET",
            "/api/config/profile",
            route="/api/config/profile",
            checks=lambda py, go, _pctx, _gctx: [
                _same("displayName 读回相同", py, go, "displayName"),
                _same("about 读回相同", py, go, "about"),
                _same("density 不变", py, go, "density"),
            ],
        )
        baseline = self.ctx["python"]["profile_baseline"]
        self.step(
            "用户档案-恢复",
            "PUT",
            "/api/config/profile",
            body={
                "displayName": baseline.get("displayName", ""),
                "about": baseline.get("about", ""),
            },
            route="/api/config/profile",
            checks=lambda py, go, _pctx, _gctx: [
                _same("displayName 恢复相同", py, go, "displayName"),
                _same("about 恢复相同", py, go, "about"),
            ],
        )
        py, go = self.step(
            "用户档案-恢复读回",
            "GET",
            "/api/config/profile",
            route="/api/config/profile",
            checks=lambda py, go, pctx, gctx: [
                _check(
                    "档案恢复到基线",
                    py == pctx.get("profile_baseline") and go == gctx.get("profile_baseline"),
                    f"python={py!r} go={go!r}",
                ),
            ],
        )
        self.state["profile_after_restore"] = {"python": py.payload, "go": go.payload}

    def run_config_extended(self) -> None:
        assert self.py and self.go
        skill_root_py = self.py.home / "external-skills"
        skill_root_go = self.go.home / "external-skills"
        for root in (skill_root_py, skill_root_go):
            directory = root / EXTERNAL_SKILL_NAME
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "SKILL.md").write_text(
                "---\nname: write-matrix-skill\ndescription: write matrix external skill\n---\n\n# Write Matrix\n\nBody.\n",
                encoding="utf-8",
            )
        self.ctx["python"]["external_skills_dir"] = str(skill_root_py)
        self.ctx["go"]["external_skills_dir"] = str(skill_root_go)

        self.step(
            "外部技能源-写入",
            "PUT",
            "/api/config/external-skills",
            body={"paths": ["{external_skills_dir}"]},
            route="/api/config/external-skills",
            checks=lambda py, go, pctx, gctx: [
                _check(
                    "paths 回显请求路径",
                    ap.values_at(py, "paths") == [pctx.get("external_skills_dir")]
                    and ap.values_at(go, "paths") == [gctx.get("external_skills_dir")],
                    f"python={ap.values_at(py, 'paths')!r} go={ap.values_at(go, 'paths')!r}",
                ),
                _check(
                    "resolved 存在且发现 1 个技能",
                    bool(
                        _items(py, "resolved")
                        and _items(py, "resolved")[0].get("exists") is True
                        and _items(py, "resolved")[0].get("skills") == 1
                        and _items(go, "resolved")
                        and _items(go, "resolved")[0].get("exists") is True
                        and _items(go, "resolved")[0].get("skills") == 1
                    ),
                    f"python={ap.values_at(py, 'resolved')!r} go={ap.values_at(go, 'resolved')!r}",
                ),
            ],
        )
        self.step(
            "外部技能源-读回",
            "GET",
            "/api/config/external-skills",
            route="/api/config/external-skills",
            checks=lambda py, go, pctx, gctx: [
                _check(
                    "paths 读回请求路径",
                    ap.values_at(py, "paths") == [pctx.get("external_skills_dir")]
                    and ap.values_at(go, "paths") == [gctx.get("external_skills_dir")],
                    f"python={ap.values_at(py, 'paths')!r} go={ap.values_at(go, 'paths')!r}",
                ),
            ],
        )
        self.step(
            "外部技能源-重置",
            "PUT",
            "/api/config/external-skills",
            body={"paths": []},
            route="/api/config/external-skills",
            checks=lambda py, go, _pctx, _gctx: [_empty_list("paths 重置为空", py, go, "paths")],
        )

        self.step(
            "LLM 配置-基线",
            "GET",
            "/api/config/llm",
            route="/api/config/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("provider 相同", py, go, "provider"),
                _same("model 相同", py, go, "model"),
            ],
        )
        self.step(
            "LLM 配置-自定义端点写入",
            "PUT",
            "/api/config/llm",
            body={
                "custom": True,
                "provider": "openai",
                "model": ap.LLM_MODEL,
                "api_base": ap.LLM_API_BASE,
                "api_key_env_var": ap.LLM_KEY_ENV,
            },
            route="/api/config/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("provider 写入相同", py, go, "provider"),
                _same("model 写入相同", py, go, "model"),
                _same("api_base 写入相同", py, go, "api_base"),
                _same("api_key_env_var 写入相同", py, go, "api_key_env_var"),
                _same_bool("has_api_key 为 true", py, go, "has_api_key"),
                _both_number("sessions_swapped 是数字", py, go, "sessions_swapped"),
            ],
        )
        self.step(
            "LLM 配置-读回",
            "GET",
            "/api/config/llm",
            route="/api/config/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("provider 读回相同", py, go, "provider"),
                _same("model 读回相同", py, go, "model"),
                _same("api_base 读回相同", py, go, "api_base"),
            ],
        )

        self.step(
            "LLM 槽位-写入 worker_llm",
            "PUT",
            "/api/config/llm-sections",
            body={
                "role": "worker_llm",
                "section": {"provider": "openai", "model": "gpt-test", "api_base": "http://127.0.0.1:1/v1"},
                "validate": False,
            },
            route="/api/config/llm-sections",
            checks=lambda py, go, _pctx, _gctx: [
                _same("role 回显 worker_llm", py, go, "role"),
                _same("section.model 回显", py, go, "section.model"),
                _same("section.api_base 回显", py, go, "section.api_base"),
            ],
        )
        self.step(
            "LLM 槽位-读回 worker_llm",
            "GET",
            "/api/config/llm-sections",
            route="/api/config/llm-sections",
            checks=lambda py, go, _pctx, _gctx: [
                _same("worker_llm.model 读回", py, go, "worker_llm.model"),
            ],
        )
        self.step(
            "LLM 槽位-清空 worker_llm",
            "PUT",
            "/api/config/llm-sections",
            body={"role": "worker_llm", "section": None},
            route="/api/config/llm-sections",
            checks=lambda py, go, _pctx, _gctx: [_same("section 清空为 null", py, go, "section")],
        )

        self.step(
            "供应商库-写入",
            "PUT",
            "/api/config/provider-library",
            body={
                "name": "write-matrix-lib",
                "section": {"provider": "openai", "model": "gpt-test", "api_base": "http://127.0.0.1:1/v1"},
            },
            route="/api/config/provider-library",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("section.model 回显", py, go, "section.model"),
            ],
        )
        self.step(
            "供应商库-读回",
            "GET",
            "/api/config/provider-library",
            route="/api/config/provider-library",
            checks=lambda py, go, _pctx, _gctx: [
                _same("library 条目存在", py, go, "library.write-matrix-lib.model"),
            ],
        )
        self.step(
            "供应商库-应用到 judge",
            "POST",
            "/api/config/provider-library/apply",
            body={"name": "write-matrix-lib", "role": "judge", "validate": False},
            route="/api/config/provider-library/apply",
            checks=lambda py, go, _pctx, _gctx: [
                _same("role 回显 judge", py, go, "role"),
                _same("section.model 回显", py, go, "section.model"),
                _both_number("sessions_swapped 是数字", py, go, "sessions_swapped"),
            ],
        )
        self.step(
            "供应商库-清空 judge",
            "PUT",
            "/api/config/llm-sections",
            body={"role": "judge", "section": None},
            route="/api/config/llm-sections",
            checks=lambda py, go, _pctx, _gctx: [_same("section 清空为 null", py, go, "section")],
        )
        self.step(
            "供应商库-删除",
            "PUT",
            "/api/config/provider-library",
            body={"name": "write-matrix-lib", "section": None},
            route="/api/config/provider-library",
            checks=lambda py, go, _pctx, _gctx: [_same("section 为 null", py, go, "section")],
        )

        self.step(
            "速率限制-基线",
            "GET",
            "/api/config/rate-limits",
            route="/api/config/rate-limits",
            checks=lambda py, go, _pctx, _gctx: [
                _list_field(
                    "invite daily 为 50", "limits", {"platform": "linkedin", "action_type": "invite"}, "daily", 50
                )(py, go, _pctx, _gctx)[0],
            ],
        )
        self.step(
            "速率限制-写入",
            "PUT",
            "/api/config/rate-limits",
            body={"limits": {RATE_LIMIT_KEY: RATE_LIMIT_VALUE}},
            route="/api/config/rate-limits",
            checks=lambda py, go, _pctx, _gctx: [
                _list_field(
                    f"invite daily 写入为 {RATE_LIMIT_VALUE}",
                    "limits",
                    {"platform": "linkedin", "action_type": "invite"},
                    "daily",
                    RATE_LIMIT_VALUE,
                )(py, go, _pctx, _gctx)[0],
            ],
        )
        self.step(
            "速率限制-读回",
            "GET",
            "/api/config/rate-limits",
            route="/api/config/rate-limits",
            checks=lambda py, go, _pctx, _gctx: [
                _list_field(
                    f"invite daily 读回为 {RATE_LIMIT_VALUE}",
                    "limits",
                    {"platform": "linkedin", "action_type": "invite"},
                    "daily",
                    RATE_LIMIT_VALUE,
                )(py, go, _pctx, _gctx)[0],
            ],
        )
        self.step(
            "速率限制-恢复",
            "PUT",
            "/api/config/rate-limits",
            body={"limits": {RATE_LIMIT_KEY: RATE_LIMIT_RESTORED}},
            route="/api/config/rate-limits",
            checks=lambda py, go, _pctx, _gctx: [
                _list_field(
                    "invite daily 恢复为 50",
                    "limits",
                    {"platform": "linkedin", "action_type": "invite"},
                    "daily",
                    RATE_LIMIT_RESTORED,
                )(py, go, _pctx, _gctx)[0],
            ],
        )

        self.step(
            "Sentinel 配置-写入",
            "PUT",
            "/api/config/sentinel",
            body={"sentinel": {"write_matrix_probe": True}},
            route="/api/config/sentinel",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("write_matrix_probe 写入", py, go, "sentinel.write_matrix_probe"),
            ],
        )
        self.step(
            "Sentinel 配置-读回",
            "GET",
            "/api/config/sentinel",
            route="/api/config/sentinel",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("write_matrix_probe 读回", py, go, "sentinel.write_matrix_probe"),
            ],
        )
        self.step(
            "Sentinel 配置-重置",
            "PUT",
            "/api/config/sentinel",
            body={"sentinel": {}},
            route="/api/config/sentinel",
            checks=lambda py, go, _pctx, _gctx: [_same("sentinel 重置为空", py, go, "sentinel")],
        )

        png = b"\x89PNG\r\n\x1a\n" + b"write-matrix-avatar"
        raw, ctype = self.multipart({}, "avatar", "avatar.png", png, "image/png")
        self.step(
            "用户头像-上传",
            "POST",
            "/api/config/profile/avatar",
            raw=raw,
            content_type=ctype,
            route="/api/config/profile/avatar",
            checks=lambda py, go, _pctx, _gctx: [
                _same("avatar_url 相同", py, go, "avatar_url"),
            ],
        )

    # -- prompts / memories ------------------------------------------------

    def run_prompts(self) -> None:
        py, go = self.step(
            "提示词-创建",
            "POST",
            "/api/prompts",
            body={
                "title": PROMPT_TITLE,
                "content": "write matrix probe content",
                "category": "custom",
                "tags": ["probe"],
                "skills": [],
            },
            expect=201,
            route="/api/prompts",
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("id 非空", py, go, "id"),
                _same("title 相同", py, go, "title"),
                _same("content 相同", py, go, "content"),
                _same("category 相同", py, go, "category"),
                _same_bool("custom 为 true", py, go, "custom"),
                _same("tags 相同", py, go, "tags"),
                _same("skills 相同", py, go, "skills"),
            ],
        )
        self.remember("prompt_id", py, go, "id")
        self.state["prompt_created"] = {"python": py.payload, "go": go.payload}

        self.step(
            "提示词-创建后读回",
            "GET",
            "/api/prompts",
            route="/api/prompts",
            checks=lambda py, go, pctx, gctx: [
                _item_field("title 读回相同", "prompts", "id", "prompt_id", "title", PROMPT_TITLE)(py, go, pctx, gctx)[
                    0
                ],
                _item_field("content 读回相同", "prompts", "id", "prompt_id", "content", "write matrix probe content")(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.step(
            "提示词-更新",
            "PATCH",
            "/api/prompts/{prompt_id}",
            body={"title": PROMPT_TITLE_UPDATED, "tags": ["probe", "updated"]},
            route="/api/prompts/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("id 回显", "id", "prompt_id")(py, go, pctx, gctx)[0],
                _same("title 更新相同", py, go, "title"),
                _same("tags 更新相同", py, go, "tags"),
            ],
        )
        self.step(
            "提示词-更新后读回",
            "GET",
            "/api/prompts",
            route="/api/prompts",
            checks=lambda py, go, pctx, gctx: [
                _item_field("title 读回为 v2", "prompts", "id", "prompt_id", "title", PROMPT_TITLE_UPDATED)(
                    py, go, pctx, gctx
                )[0],
                _item_field("tags 读回为 updated", "prompts", "id", "prompt_id", "tags", ["probe", "updated"])(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.step(
            "提示词-删除",
            "DELETE",
            "/api/prompts/{prompt_id}",
            route="/api/prompts/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("deleted 回显", "deleted", "prompt_id")(py, go, pctx, gctx)[0],
            ],
        )
        py, go = self.step(
            "提示词-删除后读回",
            "GET",
            "/api/prompts",
            route="/api/prompts",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "提示词列表为空",
                    ap.values_at(py, "prompts") == [] and ap.values_at(go, "prompts") == [],
                    f"python={ap.values_at(py, 'prompts')!r} go={ap.values_at(go, 'prompts')!r}",
                )
            ],
        )
        self.state["prompts_after_delete"] = {"python": py.payload, "go": go.payload}
        self.step(
            "提示词-删除后更新为 404",
            "PATCH",
            "/api/prompts/{prompt_id}",
            body={"title": "should not exist"},
            expect=404,
            route="/api/prompts/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("error 相同", py, go, "error"),
            ],
        )

    def run_memories(self) -> None:
        py, go = self.step(
            "记忆文件-创建",
            "POST",
            f"/api/memories/file?path={MEMORY_REL}",
            body={
                "name": "Write Matrix Memory",
                "body": "write matrix memory body",
                "description": "write matrix probe",
                "type": "profile",
            },
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("created 为 true", py, go, "created"),
                _same("name 相同", py, go, "name"),
                _same("description 相同", py, go, "description"),
                _same("type 相同", py, go, "type"),
                _same("scope 相同", py, go, "scope"),
                _same("path 相同", py, go, "path"),
                _same_text("content 相同（日期归一）", py, go, "content"),
            ],
        )
        self.state["memory_created"] = {"python": py.payload, "go": go.payload}
        self.step(
            "记忆文件-创建后读回",
            "GET",
            f"/api/memories/file?path={MEMORY_REL}",
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 读回相同", py, go, "name"),
                _same("type 读回相同", py, go, "type"),
                _same_text("content 读回相同（日期归一）", py, go, "content"),
            ],
        )
        py, go = self.step(
            "记忆文件-更新",
            "PUT",
            f"/api/memories/file?path={MEMORY_REL}",
            body={"content": "write matrix memory body updated"},
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _same("author 为 owner", py, go, "author"),
                _same_text("content 更新相同（日期归一）", py, go, "content"),
            ],
        )
        self.state["memory_updated"] = {"python": py.payload, "go": go.payload}
        self.step(
            "记忆文件-更新后读回",
            "GET",
            f"/api/memories/file?path={MEMORY_REL}",
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "content 读回包含更新正文",
                    "write matrix memory body updated" in str(ap.values_at(py, "content"))
                    and "write matrix memory body updated" in str(ap.values_at(go, "content")),
                    f"python={str(ap.values_at(py, 'content'))[:160]!r} go={str(ap.values_at(go, 'content'))[:160]!r}",
                )
            ],
        )
        py_hist, go_hist = self.step(
            "记忆文件-历史",
            "GET",
            f"/api/memories/history?path={MEMORY_REL}",
            route="/api/memories/history",
            checks=lambda py, go, _pctx, _gctx: [
                _nonempty_list("changes 非空", py, go, "changes"),
            ],
        )
        py_changes = ap.values_at(py_hist.payload, "changes")
        go_changes = ap.values_at(go_hist.payload, "changes")
        if not isinstance(py_changes, list) or not py_changes or not isinstance(go_changes, list) or not go_changes:
            raise ap.ParityError("memory history did not return changes")
        self.ctx["python"]["memory_change_n"] = py_changes[0].get("n")
        self.ctx["go"]["memory_change_n"] = go_changes[0].get("n")
        self.step(
            "记忆文件-恢复到创建版本",
            "POST",
            f"/api/memories/restore?path={MEMORY_REL}",
            body={"n": "{memory_change_n}"},
            route="/api/memories/restore",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "content 恢复为创建正文",
                    "write matrix memory body" in str(ap.values_at(py, "content"))
                    and "write matrix memory body" in str(ap.values_at(go, "content"))
                    and "updated" not in str(ap.values_at(py, "content"))
                    and "updated" not in str(ap.values_at(go, "content")),
                    f"python={str(ap.values_at(py, 'content'))[:160]!r} go={str(ap.values_at(go, 'content'))[:160]!r}",
                )
            ],
        )
        self.step(
            "记忆文件-删除",
            "DELETE",
            f"/api/memories/file?path={MEMORY_REL}",
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _same("deleted 相同", py, go, "deleted"),
            ],
        )
        py, go = self.step(
            "记忆文件-删除后读回 404",
            "GET",
            f"/api/memories/file?path={MEMORY_REL}",
            expect=404,
            route="/api/memories/file",
            checks=lambda py, go, _pctx, _gctx: [
                _same("error 相同", py, go, "error"),
            ],
        )
        self.state["memory_after_delete"] = {"python": py.payload, "go": go.payload}

    # -- credentials / models / MCP / agents -------------------------------

    def run_credentials_models_mcp(self) -> None:
        py, go = self.step(
            "凭据-保存",
            "POST",
            "/api/credentials",
            body={"credential_id": "write_matrix_dummy", "keys": {"api_key": "dummy-value"}},
            expect=201,
            route="/api/credentials",
            checks=lambda py, go, _pctx, _gctx: [
                _same("saved 回显", py, go, "saved"),
            ],
        )
        self.state["credential_saved"] = {"python": py.payload, "go": go.payload}
        self.step(
            "凭据-读回",
            "GET",
            "/api/credentials/write_matrix_dummy",
            route="/api/credentials/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("credential_id 回显", py, go, "credential_id"),
                _same("credential_type 相同", py, go, "credential_type"),
                _same("key_names 相同", py, go, "key_names"),
                _both_nonempty_str("created_at 非空", py, go, "created_at"),
            ],
        )
        self.step(
            "凭据-删除",
            "DELETE",
            "/api/credentials/write_matrix_dummy",
            route="/api/credentials/{}",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("deleted 为 true", py, go, "deleted")],
        )
        self.step(
            "本地凭据-保存",
            "POST",
            "/api/credentials/local",
            body={"credential_id": "write_matrix_local", "account": "probe", "keys": {"api_key": "dummy"}},
            expect=201,
            route="/api/credentials/local",
            checks=lambda py, go, _pctx, _gctx: [
                _same("saved 回显", py, go, "saved"),
                _same("status 相同", py, go, "status"),
                _same("identity 相同", py, go, "identity"),
                _same("valid 同为 null", py, go, "valid"),
                _same("message 同为 null", py, go, "message"),
            ],
        )
        self.step(
            "本地凭据-删除",
            "DELETE",
            "/api/credentials/local/write_matrix_local/probe",
            route="/api/credentials/local/{}/{}",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("deleted 为 true", py, go, "deleted")],
        )
        self.step(
            "凭据-校验未知供应商",
            "POST",
            "/api/credentials/validate-key",
            body={"provider_id": "write-matrix-unknown", "api_key": "dummy"},
            route="/api/credentials/validate-key",
            notes=["Unknown providers short-circuit without a network call on both sides."],
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("valid 为 true", py, go, "valid"),
                _same("message 相同", py, go, "message"),
            ],
        )

        self.step(
            "模型端点-写入",
            "PUT",
            "/api/models/endpoints/write_matrix_ep",
            body={"api_base": "http://127.0.0.1:1/v1"},
            route="/api/models/endpoints/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("api_base 回显", py, go, "api_base"),
                _same_bool("builtin 为 false", py, go, "builtin"),
                _same_bool("has_key 为 false", py, go, "has_key"),
            ],
        )
        self.step(
            "模型端点-删除",
            "DELETE",
            "/api/models/endpoints/write_matrix_ep",
            route="/api/models/endpoints/{}",
            checks=lambda py, go, _pctx, _gctx: [_same("deleted 回显", py, go, "deleted")],
        )
        self.step(
            "模型槽位-删除 worker_llm",
            "DELETE",
            "/api/models/slots/worker_llm",
            route="/api/models/slots/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("slot 回显", py, go, "slot"),
                _same("summary 为 null", py, go, "summary"),
                _both_number("sessions_switched 是数字", py, go, "sessions_switched"),
            ],
        )
        self.step(
            "模型端点-本地探测服务",
            "PUT",
            "/api/models/endpoints/write_matrix_probe_ep",
            body={"api_base": "{models_api_base}"},
            route="/api/models/endpoints/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("api_base 回显", py, go, "api_base"),
            ],
        )
        self.step(
            "模型槽位-切换到本地端点",
            "PUT",
            "/api/models/slots/worker_llm",
            body={"source": "endpoint", "endpoint": "write_matrix_probe_ep", "model": "matrix-model"},
            route="/api/models/slots/{}",
            notes=["The endpoint lists models from a local OpenAI-compatible stub, so no provider network is used."],
            checks=lambda py, go, _pctx, _gctx: [
                _same("slot 回显", py, go, "slot"),
                _same("summary.provider 为 openai", py, go, "summary.provider"),
                _same("summary.endpoint 回显", py, go, "summary.endpoint"),
                _same("summary.model 回显", py, go, "summary.model"),
                _same("summary.api_base 回显", py, go, "summary.api_base"),
                _both_number("sessions_switched 是数字", py, go, "sessions_switched"),
            ],
        )
        self.step(
            "模型槽位-清理本地端点槽位",
            "DELETE",
            "/api/models/slots/worker_llm",
            route="/api/models/slots/{}",
            checks=lambda py, go, _pctx, _gctx: [_same("summary 为 null", py, go, "summary")],
        )
        self.step(
            "模型端点-清理本地探测服务",
            "DELETE",
            "/api/models/endpoints/write_matrix_probe_ep",
            route="/api/models/endpoints/{}",
            checks=lambda py, go, _pctx, _gctx: [_same("deleted 回显", py, go, "deleted")],
        )

        self.step(
            "MCP 服务-添加",
            "POST",
            "/api/mcp/servers",
            body={
                "name": "write-matrix-mcp",
                "transport": "stdio",
                "command": "/bin/true",
                "args": [],
            },
            expect=201,
            route="/api/mcp/servers",
            checks=lambda py, go, _pctx, _gctx: [
                _same("server.name 回显", py, go, "server.name"),
                _same("server.source 为 local", py, go, "server.source"),
                _same("server.transport 为 stdio", py, go, "server.transport"),
                _same("server.mode 为 tools", py, go, "server.mode"),
                _same_bool("server.enabled 为 true", py, go, "server.enabled"),
            ],
        )
        self.step(
            "MCP 服务-停用",
            "POST",
            "/api/mcp/servers/write-matrix-mcp/disable",
            body={},
            route="/api/mcp/servers/{}/disable",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same_bool("enabled 为 false", py, go, "enabled"),
            ],
        )
        self.step(
            "MCP 服务-启用",
            "POST",
            "/api/mcp/servers/write-matrix-mcp/enable",
            body={},
            route="/api/mcp/servers/{}/enable",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same_bool("enabled 为 true", py, go, "enabled"),
            ],
        )
        self.step(
            "MCP 服务-切换模式",
            "POST",
            "/api/mcp/servers/write-matrix-mcp/mode",
            body={"mode": "cli"},
            route="/api/mcp/servers/{}/mode",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("mode 为 cli", py, go, "mode"),
            ],
        )
        self.step(
            "MCP 服务-健康检查",
            "POST",
            "/api/mcp/servers/write-matrix-mcp/health",
            body={},
            route="/api/mcp/servers/{}/health",
            notes=[
                "Spawns the locally registered /bin/true stdio server; both sides report an unhealthy handshake "
                "without network access. Error text is transport-specific and is not compared."
            ],
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("status 为 unhealthy", py, go, "status"),
                _same_number("tools 为 0", py, go, "tools"),
                _both_nonempty_str("error 非空", py, go, "error"),
            ],
        )
        self.step(
            "MCP 服务-列表包含",
            "GET",
            "/api/mcp/servers",
            route="/api/mcp/servers",
            checks=lambda py, go, _pctx, _gctx: [
                _list_contains("列表包含 write-matrix-mcp", "servers", "name", "write-matrix-mcp")(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.step(
            "MCP 服务-移除",
            "DELETE",
            "/api/mcp/servers/write-matrix-mcp",
            route="/api/mcp/servers/{}",
            checks=lambda py, go, _pctx, _gctx: [_same("removed 回显", py, go, "removed")],
        )
        self.step(
            "MCP 服务-移除后列表",
            "GET",
            "/api/mcp/servers",
            route="/api/mcp/servers",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "列表不再包含 write-matrix-mcp",
                    not any(
                        isinstance(item, dict) and item.get("name") == "write-matrix-mcp"
                        for item in _items(py, "servers")
                    )
                    and not any(
                        isinstance(item, dict) and item.get("name") == "write-matrix-mcp"
                        for item in _items(go, "servers")
                    ),
                    "python/go list checked",
                )
            ],
        )
        self.step(
            "浏览器上下文-全部关闭",
            "POST",
            "/api/browser/contexts/close",
            body={"all": True},
            route="/api/browser/contexts/close",
            checks=lambda py, go, _pctx, _gctx: [_empty_list("closed 为空", py, go, "closed")],
        )

        assert self.py and self.go
        agent_py = self.py.home / "colonies" / AGENT_NAME
        agent_go = self.go.home / "colonies" / AGENT_NAME
        for directory in (agent_py, agent_go):
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "metadata.json").write_text('{"name":"matrix_agent"}', encoding="utf-8")
        self.ctx["python"]["agent_dir"] = str(agent_py)
        self.ctx["go"]["agent_dir"] = str(agent_go)
        self.step(
            "Agent-凭据检查",
            "POST",
            "/api/credentials/check-agent",
            body={"agent_path": "{agent_dir}", "verify": False},
            route="/api/credentials/check-agent",
            notes=["verify=false keeps the check local: the fixture agent declares no credential nodes."],
            checks=lambda py, go, _pctx, _gctx: [
                _same("required 为空", py, go, "required"),
                _same_bool("has_aden_key 为 false", py, go, "has_aden_key"),
            ],
        )
        self.step(
            "Agent-元数据更新",
            "PATCH",
            "/api/agents/metadata",
            body={"agent_path": "{agent_dir}", "icon": "rocket"},
            route="/api/agents/metadata",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("ok 为 true", py, go, "ok")],
        )
        self.step(
            "Agent-软删除",
            "DELETE",
            "/api/agents",
            body={"agent_path": "{agent_dir}", "purge": False},
            route="/api/agents",
            checks=lambda py, go, _pctx, _gctx: [
                _path_suffix("deleted 指向 matrix_agent", "deleted", "/colonies/matrix_agent")(py, go, _pctx, _gctx)[0],
                _same_bool("purged 为 false", py, go, "purged"),
            ],
        )

    # -- sessions / triggers ----------------------------------------------

    def run_sessions_and_triggers(self) -> None:
        py, go = self.step(
            "会话-创建",
            "POST",
            "/api/sessions",
            body={},
            expect=201,
            route="/api/sessions",
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("session_id 非空", py, go, "session_id"),
                _same_nonempty_str("queen_id 非空", py, go, "queen_id"),
                _same("queen_phase 相同", py, go, "queen_phase"),
                _same("colony_id 同为 null", py, go, "colony_id"),
                _same_bool("has_worker 同为 false", py, go, "has_worker"),
            ],
        )
        self.remember("session_id", py, go, "session_id")
        self.remember("queen_id", py, go, "queen_id")
        self.state["session_created"] = {"python": py.payload, "go": go.payload}

        self.step(
            "会话-创建后详情",
            "GET",
            "/api/sessions/{session_id}",
            route="/api/sessions/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same("queen_id 相同", py, go, "queen_id"),
                _same("queen_phase 相同", py, go, "queen_phase"),
            ],
        )
        self.step(
            "会话-记录消息",
            "POST",
            "/api/sessions/{session_id}/record-message",
            body={"message": RECORDED_MESSAGE},
            route="/api/sessions/{}/record-message",
            checks=lambda py, go, _pctx, _gctx: [
                _same("status 为 recorded", py, go, "status"),
                _both_number("seq 是数字", py, go, "seq"),
            ],
        )
        self.step(
            "会话-记录后事件历史",
            "GET",
            "/api/sessions/{session_id}/events/history?limit=20",
            route="/api/sessions/{}/events/history",
            ignore_prefixes={"events[].data"},
            checks=lambda py, go, _pctx, _gctx: [
                _event_content("存在 client_input_received 事件", "client_input_received", RECORDED_MESSAGE)(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.step(
            "会话-presence",
            "POST",
            "/api/sessions/{session_id}/presence",
            body={},
            route="/api/sessions/{}/presence",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("ok 为 true", py, go, "ok"),
                _same_bool("resumed 为 false", py, go, "resumed"),
            ],
        )
        self.step(
            "会话-关闭 colony 弹窗",
            "POST",
            "/api/sessions/{session_id}/dismiss-colony-pivot",
            body={},
            route="/api/sessions/{}/dismiss-colony-pivot",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("dismissed 为 false", py, go, "dismissed"),
                _same("reason 为 no_pending_pivot", py, go, "reason"),
            ],
        )
        self.step(
            "会话-清空已完成任务",
            "POST",
            "/api/sessions/{session_id}/tasks/clear-completed",
            body={},
            route="/api/sessions/{}/tasks/clear-completed",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _empty_list("archived 为空", py, go, "archived"),
            ],
        )
        self.step(
            "会话-恢复归档任务",
            "POST",
            "/api/sessions/{session_id}/tasks/unarchive",
            body={"task_ids": []},
            route="/api/sessions/{}/tasks/unarchive",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _empty_list("restored 为空", py, go, "restored"),
            ],
        )
        self.step(
            "会话-标记 colony 已生成",
            "POST",
            "/api/sessions/{session_id}/mark-colony-spawned",
            body={"colony_id": "write-matrix-colony"},
            route="/api/sessions/{}/mark-colony-spawned",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same_bool("colony_spawned 为 true", py, go, "colony_spawned"),
                _same("spawned_colony_id 回显", py, go, "spawned_colony_id"),
            ],
        )
        attachment_raw, attachment_ctype = self.multipart(
            {}, "file", ATTACHMENT_NAME, ATTACHMENT_BODY.encode(), "text/plain"
        )
        py, go = self.step(
            "会话-上传附件",
            "POST",
            "/api/sessions/{session_id}/upload-attachment",
            raw=attachment_raw,
            content_type=attachment_ctype,
            route="/api/sessions/{}/upload-attachment",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same("filename 相同", py, go, "filename"),
                _same("path 相同", py, go, "path"),
                _same("content_type 相同", py, go, "content_type"),
                _same("original_name 相同", py, go, "original_name"),
                _same("extracted_text 相同", py, go, "extracted_text"),
                _empty_list("page_images 为空", py, go, "page_images"),
            ],
        )
        self.state["attachment_uploaded"] = {"python": py.payload, "go": go.payload}
        py, go = self.step(
            "会话-报告包",
            "POST",
            "/api/sessions/{session_id}/report-bundle",
            body={"description": "write matrix probe", "severity": "low"},
            route="/api/sessions/{}/report-bundle",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("ok 为 true", py, go, "ok"),
                _same("content_type 相同", py, go, "content_type"),
                _same("marker.description 相同", py, go, "marker.description"),
                _same("marker.severity 为 low", py, go, "marker.severity"),
                _both_number("size 是数字", py, go, "size"),
                _both_nonempty_str("sha256 非空", py, go, "sha256"),
                _both_number("stats.files 是数字", py, go, "stats.files"),
            ],
        )
        self.remember_value("bundle_path", py, go, "bundle_path")
        self.state["report_bundle"] = {"python": py.payload, "go": go.payload}
        py, go = self.step(
            "会话-分叉",
            "POST",
            "/api/sessions/{session_id}/fork",
            body={},
            expect=201,
            route="/api/sessions/{}/fork",
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("fork session_id 非空", py, go, "session_id"),
                _same_nonempty_str("fork queen_id 非空", py, go, "queen_id"),
            ],
        )
        self.remember("fork_session_id", py, go, "session_id")
        self.state["session_forked"] = {"python": py.payload, "go": go.payload}
        self.step(
            "会话-分叉后历史",
            "GET",
            "/api/sessions/history",
            route="/api/sessions/history",
            ignore_prefixes={"sessions[].forked_from"},
            checks=lambda py, go, pctx, gctx: [
                _item_field("fork 在历史中为 cold", "sessions", "session_id", "fork_session_id", "cold", True)(
                    py, go, pctx, gctx
                )[0],
                _item_field("fork 在历史中非 live", "sessions", "session_id", "fork_session_id", "live", False)(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.step(
            "会话-标题更新",
            "PATCH",
            "/api/sessions/{session_id}/title",
            body={"title": SESSION_TITLE},
            route="/api/sessions/{}/title",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same("title 相同", py, go, "title"),
            ],
        )
        self.step(
            "会话-标题读回",
            "GET",
            "/api/sessions/history",
            route="/api/sessions/history",
            ignore_prefixes={"sessions[].forked_from", "sessions[].title"},
            checks=lambda py, go, pctx, gctx: [
                _item_field("history title 相同", "sessions", "session_id", "session_id", "title", SESSION_TITLE)(
                    py, go, pctx, gctx
                )[0],
                _item_field("history live 为 true", "sessions", "session_id", "session_id", "live", True)(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.step(
            "女王会话-获取",
            "POST",
            "/api/queen/{queen_id}/session",
            body={},
            route="/api/queen/{}/session",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same("queen_id 回显", py, go, "queen_id"),
                _same("status 为 live", py, go, "status"),
            ],
        )
        self.step(
            "女王会话-选择当前会话",
            "POST",
            "/api/queen/{queen_id}/session/select",
            body={"session_id": "{session_id}"},
            route="/api/queen/{}/session/select",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same("queen_id 回显", py, go, "queen_id"),
                _same("status 为 live", py, go, "status"),
            ],
        )
        py, go = self.step(
            "触发器-创建",
            "POST",
            "/api/sessions/{session_id}/triggers",
            body={
                "name": TRIGGER_NAME,
                "task": TRIGGER_TASK,
                "trigger_type": "timer",
                "trigger_config": {"interval_minutes": 60},
            },
            route="/api/sessions/{}/triggers",
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("trigger_id 非空", py, go, "trigger_id"),
                _same("name 相同", py, go, "name"),
                _same("trigger_type 相同", py, go, "trigger_type"),
                _same_number("interval_minutes 为 60", py, go, "trigger_config.interval_minutes"),
            ],
        )
        self.remember("trigger_id", py, go, "trigger_id")
        self.step(
            "触发器-创建后列表",
            "GET",
            "/api/sessions/{session_id}/triggers",
            route="/api/sessions/{}/triggers",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "触发器数量为 1",
                    len(ap.values_at(py, "triggers") or []) == 1 and len(ap.values_at(go, "triggers") or []) == 1,
                    f"python={len(ap.values_at(py, 'triggers') or [])} go={len(ap.values_at(go, 'triggers') or [])}",
                ),
                _item_field("enabled 为 true", "triggers", "trigger_id", "trigger_id", "enabled", True)(
                    py, go, _pctx, _gctx
                )[0],
                _item_field("task 相同", "triggers", "trigger_id", "trigger_id", "task", TRIGGER_TASK)(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.step(
            "触发器-更新",
            "PATCH",
            "/api/sessions/{session_id}/triggers/{trigger_id}",
            body={"task": TRIGGER_TASK_UPDATED, "trigger_config": {"interval_minutes": 90}},
            route="/api/sessions/{}/triggers/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("trigger_id 回显", "trigger_id", "trigger_id")(py, go, pctx, gctx)[0],
                _same("task 更新相同", py, go, "task"),
                _same_number("interval_minutes 更新为 90", py, go, "trigger_config.interval_minutes"),
            ],
        )
        self.step(
            "触发器-更新后列表",
            "GET",
            "/api/sessions/{session_id}/triggers",
            route="/api/sessions/{}/triggers",
            checks=lambda py, go, pctx, gctx: [
                _item_field(
                    "task 读回为 updated", "triggers", "trigger_id", "trigger_id", "task", TRIGGER_TASK_UPDATED
                )(py, go, pctx, gctx)[0],
                _item_field(
                    "interval 读回为 90", "triggers", "trigger_id", "trigger_id", "trigger_config.interval_minutes", 90
                )(py, go, pctx, gctx)[0],
            ],
        )
        self.step(
            "触发器-停用",
            "POST",
            "/api/sessions/{session_id}/triggers/{trigger_id}/deactivate",
            route="/api/sessions/{}/triggers/{}/deactivate",
            checks=lambda py, go, pctx, gctx: [
                _same("status 为 deactivated", py, go, "status"),
                _side_echo("trigger_id 回显", "trigger_id", "trigger_id")(py, go, pctx, gctx)[0],
            ],
        )
        py, go = self.step(
            "触发器-停用后列表",
            "GET",
            "/api/sessions/{session_id}/triggers",
            route="/api/sessions/{}/triggers",
            checks=lambda py, go, pctx, gctx: [
                _item_field("enabled 读回为 false", "triggers", "trigger_id", "trigger_id", "enabled", False)(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.state["trigger_after_deactivate"] = {"python": py.payload, "go": go.payload}
        self.step(
            "触发器-重复停用幂等",
            "POST",
            "/api/sessions/{session_id}/triggers/{trigger_id}/deactivate",
            route="/api/sessions/{}/triggers/{}/deactivate",
            checks=lambda py, go, _pctx, _gctx: [
                _same("status 为 already_inactive", py, go, "status"),
            ],
        )
        self.step(
            "触发器-启用",
            "POST",
            "/api/sessions/{session_id}/triggers/{trigger_id}/activate",
            route="/api/sessions/{}/triggers/{}/activate",
            checks=lambda py, go, pctx, gctx: [
                _same("status 为 activated", py, go, "status"),
                _side_echo("trigger_id 回显", "trigger_id", "trigger_id")(py, go, pctx, gctx)[0],
            ],
        )
        py, go = self.step(
            "触发器-启用后列表",
            "GET",
            "/api/sessions/{session_id}/triggers",
            route="/api/sessions/{}/triggers",
            checks=lambda py, go, pctx, gctx: [
                _item_field("enabled 读回为 true", "triggers", "trigger_id", "trigger_id", "enabled", True)(
                    py, go, pctx, gctx
                )[0],
                _item_field("task 保持 updated", "triggers", "trigger_id", "trigger_id", "task", TRIGGER_TASK_UPDATED)(
                    py, go, pctx, gctx
                )[0],
            ],
        )
        self.state["trigger_after_activate"] = {"python": py.payload, "go": go.payload}
        self.step(
            "触发器-重复启用幂等",
            "POST",
            "/api/sessions/{session_id}/triggers/{trigger_id}/activate",
            route="/api/sessions/{}/triggers/{}/activate",
            checks=lambda py, go, _pctx, _gctx: [
                _same("status 为 already_active", py, go, "status"),
            ],
        )
        queen_id = str(self.ctx["python"]["queen_id"])
        blob = self.build_colony_tar(
            LOAD_COLONY_ID,
            worker_config={
                "name": "Matrix Load Colony",
                "description": "write matrix colony load probe",
                "tools": [],
                "goal": {"description": "write matrix colony load probe"},
                "queen_name": queen_id,
            },
        )
        py, go = self.step(
            "会话-Colony 导入初始化",
            "POST",
            "/api/colonies/import/init",
            body={
                "total_bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "filename": f"{LOAD_COLONY_ID}.tar.gz",
            },
            expect=201,
            route="/api/colonies/import/init",
            checks=lambda py, go, _pctx, _gctx: [_both_nonempty_str("upload_id 非空", py, go, "upload_id")],
        )
        self.remember("load_upload_id", py, go, "upload_id")
        self.step(
            "会话-Colony 导入分块",
            "PUT",
            "/api/colonies/import/chunk/{load_upload_id}?offset=0",
            raw=blob,
            content_type="application/octet-stream",
            route="/api/colonies/import/chunk/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    "received 等于分块长度",
                    ap.values_at(py, "received") == len(blob) and ap.values_at(go, "received") == len(blob),
                    f"python={ap.values_at(py, 'received')!r} go={ap.values_at(go, 'received')!r}",
                )
            ],
        )
        self.step(
            "会话-Colony 导入完成",
            "POST",
            "/api/colonies/import/finalize/{load_upload_id}",
            expect=201,
            route="/api/colonies/import/finalize/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same_bool("replaced 为 false", py, go, "replaced"),
            ],
        )
        py, go = self.step(
            "会话-加载 Colony",
            "POST",
            "/api/sessions/{session_id}/colony",
            body={"colony_id": LOAD_COLONY_ID},
            route="/api/sessions/{}/colony",
            notes=[
                "Uses a bootable fixture colony (worker.json included). queen_phase differs after load "
                "(Python stays independent, Go moves to colony) and is recorded as state, not asserted."
            ],
            checks=lambda py, go, _pctx, _gctx: [
                _same("colony_id 回显", py, go, "colony_id"),
                _same_bool("has_worker 为 true", py, go, "has_worker"),
                _path_suffix("agent_path 指向加载的 colony", "agent_path", f"/colonies/{LOAD_COLONY_ID}")(
                    py, go, _pctx, _gctx
                )[0],
                _same("queen_id 相同", py, go, "queen_id"),
            ],
        )
        self.state["session_colony_loaded"] = {"python": py.payload, "go": go.payload}
        self.step(
            "会话-停止全部 Worker",
            "POST",
            "/api/sessions/{session_id}/workers/stop-all",
            body={},
            route="/api/sessions/{}/workers/stop-all",
            checks=lambda py, go, _pctx, _gctx: [
                _same("stopped 为空", py, go, "stopped"),
                _same_number("stopped_count 为 0", py, go, "stopped_count"),
                _same_number("queued_cancelled 为 0", py, go, "queued_cancelled"),
                _same("timed_out 为空", py, go, "timed_out"),
                _same("errors 为 null", py, go, "errors"),
            ],
        )
        self.step(
            "会话-停止未知 Worker",
            "POST",
            "/api/sessions/{session_id}/workers/no_such_worker/stop",
            body={},
            expect=404,
            route="/api/sessions/{}/workers/{}/stop",
            checks=lambda py, go, _pctx, _gctx: [_same("error 相同", py, go, "error")],
        )
        self.step(
            "会话-取消女王回合",
            "POST",
            "/api/sessions/{session_id}/cancel-queen",
            body={},
            route="/api/sessions/{}/cancel-queen",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("cancelled 为 true", py, go, "cancelled"),
                _same("workers.stopped 为空", py, go, "workers.stopped"),
                _same_number("workers.stopped_count 为 0", py, go, "workers.stopped_count"),
                _same("workers.errors 为 null", py, go, "workers.errors"),
            ],
        )
        self.step(
            "会话-解决错过触发器",
            "POST",
            "/api/sessions/{session_id}/colony/resolve_missed",
            body={"decisions": {}},
            route="/api/sessions/{}/colony/resolve_missed",
            checks=lambda py, go, _pctx, _gctx: [_same("results 为空", py, go, "results")],
        )
        self.step(
            "会话-卸载 Colony",
            "DELETE",
            "/api/sessions/{session_id}/colony",
            route="/api/sessions/{}/colony",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same_bool("colony_unloaded 为 true", py, go, "colony_unloaded"),
            ],
        )
        self.step(
            "会话-Colony 夹具清理",
            "DELETE",
            f"/api/colonies/{LOAD_COLONY_ID}",
            route="/api/colonies/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("deleted 回显", py, go, "deleted"),
                _same_bool("purged 为 false", py, go, "purged"),
            ],
        )
        self.observe_dm_worker_fallbacks()
        self.write_skill_install_request()
        self.step(
            "会话-批准技能安装",
            "POST",
            "/api/sessions/{session_id}/skill-installs/{skill_install_id}",
            body={"decision": "approve"},
            route="/api/sessions/{}/skill-installs/{}",
            notes=[
                "The pending request is a matrix-written fixture; approving installs it into the shared skill library."
            ],
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("decision 为 approve", py, go, "decision"),
                _path_suffix("installed_path 指向共享技能库", "installed_path", f"/skills/{SKILL_INSTALL_NAME}")(
                    py, go, _pctx, _gctx
                )[0],
                _same_bool("replaced 为 false", py, go, "replaced"),
                _same_bool("queen_told 为 true", py, go, "queen_told"),
            ],
        )
        self.step(
            "会话-删除",
            "DELETE",
            "/api/sessions/{session_id}",
            route="/api/sessions/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same_bool("stopped 为 true", py, go, "stopped"),
            ],
        )
        self.step(
            "会话-删除后 live 列表不再包含",
            "GET",
            "/api/sessions",
            route="/api/sessions",
            checks=lambda py, go, pctx, gctx: [
                _item_absent("live 列表不含已删会话", "sessions", "session_id", "session_id")(py, go, pctx, gctx)[0],
            ],
        )
        py, go = self.step(
            "会话-删除后详情转 cold",
            "GET",
            "/api/sessions/{session_id}",
            route="/api/sessions/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "session_id")(py, go, pctx, gctx)[0],
                _same_bool("live 为 false", py, go, "live"),
                _same_bool("cold 为 true", py, go, "cold"),
                _same_bool("has_messages 为 true", py, go, "has_messages"),
            ],
        )
        self.state["session_after_delete"] = {"python": py.payload, "go": go.payload}
        self.step(
            "会话-重复删除为 404",
            "DELETE",
            "/api/sessions/{session_id}",
            expect=404,
            route="/api/sessions/{}",
            checks=lambda py, go, pctx, gctx: [
                _same_id_template("error 相同（id 归一）", "error", "session_id")(py, go, pctx, gctx)[0],
            ],
        )
        self.capture_session_disk()
        self.step(
            "会话-从历史删除",
            "DELETE",
            "/api/sessions/history/{session_id}",
            route="/api/sessions/history/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("deleted 回显", "deleted", "session_id")(py, go, pctx, gctx)[0],
            ],
        )
        self.step(
            "会话-历史删除后读回",
            "GET",
            "/api/sessions/history",
            route="/api/sessions/history",
            checks=lambda py, go, pctx, gctx: [
                _item_absent("历史不含已删会话", "sessions", "session_id", "session_id")(py, go, pctx, gctx)[0],
            ],
        )
        self.step(
            "会话-删除 fork 历史",
            "DELETE",
            "/api/sessions/history/{fork_session_id}",
            route="/api/sessions/history/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("deleted 回显 fork", "deleted", "fork_session_id")(py, go, pctx, gctx)[0],
            ],
        )
        self.step(
            "会话-fork 历史删除后读回",
            "GET",
            "/api/sessions/history",
            route="/api/sessions/history",
            checks=lambda py, go, pctx, gctx: [
                _item_absent("历史不含 fork 会话", "sessions", "session_id", "fork_session_id")(py, go, pctx, gctx)[0],
            ],
        )
        py, go = self.step(
            "女王会话-新建",
            "POST",
            "/api/queen/{queen_id}/session/new",
            body={},
            route="/api/queen/{}/session/new",
            notes=["Creates a fresh queen DM session with no initial prompt, so no model turn is spent."],
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("session_id 非空", py, go, "session_id"),
                _same("queen_id 回显", py, go, "queen_id"),
                _same("status 为 created", py, go, "status"),
            ],
        )
        self.remember("new_session_id", py, go, "session_id")
        self.step(
            "女王会话-清理新建会话",
            "DELETE",
            "/api/sessions/{new_session_id}",
            route="/api/sessions/{}",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("session_id 回显", "session_id", "new_session_id")(py, go, pctx, gctx)[0],
                _same_bool("stopped 为 true", py, go, "stopped"),
            ],
        )

    # -- queens ------------------------------------------------------------

    def run_queens(self) -> None:
        self.step(
            "女王-初始化偏好",
            "POST",
            "/api/queen/initialize-preferences",
            body={"queens": {"{queen_id}": {"n": "Matrix Growth"}}},
            route="/api/queen/initialize-preferences",
            checks=lambda py, go, pctx, gctx: [
                _list_has_value("initialized 包含 queen", "initialized", pctx.get("queen_id"))(py, go, pctx, gctx)[0],
                _list_has_value("initialized 包含 queen (go)", "initialized", gctx.get("queen_id"))(py, go, pctx, gctx)[
                    0
                ],
            ],
        )
        self.step(
            "女王-模型写入",
            "PUT",
            "/api/queen/{queen_id}/llm",
            body={
                "section": {
                    "provider": "openai",
                    "model": "gpt-test",
                    "api_base": "http://127.0.0.1:1/v1",
                    "api_key": "x",
                },
                "validate": False,
            },
            route="/api/queen/{}/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same("section.model 回显", py, go, "section.model"),
                _both_number("sessions_switched 是数字", py, go, "sessions_switched"),
            ],
        )
        self.step(
            "女王-模型读回",
            "GET",
            "/api/queen/{queen_id}/llm",
            route="/api/queen/{}/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same("section.model 读回", py, go, "section.model"),
                _both_nonempty_str("default_model 非空", py, go, "default_model"),
            ],
        )
        self.step(
            "女王-模型清空",
            "PUT",
            "/api/queen/{queen_id}/llm",
            body={"section": None},
            route="/api/queen/{}/llm",
            checks=lambda py, go, _pctx, _gctx: [
                _same("section 清空为 null", py, go, "section"),
                _both_number("sessions_switched 是数字", py, go, "sessions_switched"),
            ],
        )
        self.step(
            "女王-档案更新",
            "PATCH",
            "/api/queen/{queen_id}/profile",
            body={"title": "Matrix Probe"},
            route="/api/queen/{}/profile",
            checks=lambda py, go, pctx, gctx: [
                _side_echo("id 回显", "id", "queen_id")(py, go, pctx, gctx)[0],
                _same("name 为 Matrix Growth", py, go, "name"),
                _same("title 为 Matrix Probe", py, go, "title"),
                _same_bool("has_avatar 为 false", py, go, "has_avatar"),
            ],
        )
        self.step(
            "女王-人格写入",
            "PUT",
            "/api/queen/{queen_id}/persona",
            body={"persona": {"title": "Matrix Persona"}},
            route="/api/queen/{}/persona",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same("persona.title 写入", py, go, "persona.title"),
            ],
        )
        self.step(
            "女王-人格读回",
            "GET",
            "/api/queen/{queen_id}/persona",
            route="/api/queen/{}/persona",
            checks=lambda py, go, _pctx, _gctx: [
                _same("persona.title 读回", py, go, "persona.title"),
                _same("persona.name 读回", py, go, "persona.name"),
            ],
        )
        png = b"\x89PNG\r\n\x1a\n" + b"write-matrix-queen-avatar"
        raw, ctype = self.multipart({}, "avatar", "avatar.png", png, "image/png")
        self.step(
            "女王-头像上传",
            "POST",
            "/api/queen/{queen_id}/avatar",
            raw=raw,
            content_type=ctype,
            route="/api/queen/{}/avatar",
            checks=lambda py, go, pctx, gctx: [
                _same("avatar_url 相同", py, go, "avatar_url"),
                _same_bool("has_avatar 为 true", py, go, "has_avatar"),
            ],
        )
        self.step(
            "女王-头像读回",
            "GET",
            "/api/queen/{queen_id}/profile",
            route="/api/queen/{}/profile",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("has_avatar 读回为 true", py, go, "has_avatar")],
        )
        self.step(
            "女王-头像删除",
            "DELETE",
            "/api/queen/{queen_id}/avatar",
            route="/api/queen/{}/avatar",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("has_avatar 为 false", py, go, "has_avatar")],
        )
        self.step(
            "女王-头像删除后读回",
            "GET",
            "/api/queen/{queen_id}/profile",
            route="/api/queen/{}/profile",
            checks=lambda py, go, _pctx, _gctx: [_same_bool("has_avatar 读回为 false", py, go, "has_avatar")],
        )
        self.step(
            "女王-工具白名单写入",
            "PATCH",
            "/api/queen/{queen_id}/tools",
            body={"enabled_mcp_tools": None},
            route="/api/queen/{}/tools",
            ignore_prefixes={"mcp_servers[].tools[].input_schema"},
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same("enabled_mcp_tools 为 null", py, go, "enabled_mcp_tools"),
                _nonempty_list("categories 非空", py, go, "categories"),
            ],
        )
        self.step(
            "女王-工具白名单重置",
            "DELETE",
            "/api/queen/{queen_id}/tools",
            route="/api/queen/{}/tools",
            ignore_prefixes={"mcp_servers[].tools[].input_schema"},
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same("enabled_mcp_tools 为 null", py, go, "enabled_mcp_tools"),
                _nonempty_list("categories 非空", py, go, "categories"),
            ],
        )
        self.step(
            "女王技能-重载",
            "POST",
            "/api/queen/{queen_id}/skills/reload",
            body={},
            route="/api/queen/{}/skills/reload",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("ok 为 true", py, go, "ok"),
                _same("kind 为 queen", py, go, "kind"),
            ],
        )
        self.step(
            "女王-灵魂配置读回",
            "GET",
            "/api/queen/{queen_id}/soul",
            route="/api/queen/{}/soul",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same_bool("enabled 为 false", py, go, "enabled"),
            ],
        )

        self.step(
            "自定义女王-创建",
            "POST",
            "/api/queen/create",
            body={"name": "Matrix Queen", "title": "Probe", "queen_id": CUSTOM_QUEEN_ID},
            expect=201,
            route="/api/queen/create",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen.id 回显", py, go, "queen.id"),
                _same("queen.name 回显", py, go, "queen.name"),
                _same("queen.title 回显", py, go, "queen.title"),
                _same_bool("queen.custom 为 true", py, go, "queen.custom"),
            ],
        )
        self.step(
            "女王技能-创建",
            "POST",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills",
            body={
                "name": CUSTOM_SKILL_NAME,
                "description": "write matrix custom skill",
                "body": "# Write Matrix Skill\n\nBody.",
                "enabled": True,
            },
            expect=201,
            route="/api/queen/{}/skills",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _both_nonempty_str("installed_path 非空", py, go, "installed_path"),
                _same_bool("replaced 为 false", py, go, "replaced"),
                _same_bool("enabled 为 true", py, go, "enabled"),
                _same("provenance 相同", py, go, "provenance"),
            ],
        )
        self.step(
            "女王技能-正文读回",
            "GET",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills/{CUSTOM_SKILL_NAME}/body",
            route="/api/queen/{}/skills/{}/body",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("description 相同", py, go, "description"),
                _both_nonempty_str("body 非空", py, go, "body"),
                _same_bool("editable 为 true", py, go, "editable"),
            ],
        )
        self.step(
            "女王技能-更新开关",
            "PATCH",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills/{CUSTOM_SKILL_NAME}",
            body={"enabled": False},
            route="/api/queen/{}/skills/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same_bool("enabled 为 false", py, go, "enabled"),
                _same_bool("ok 为 true", py, go, "ok"),
            ],
        )
        self.step(
            "女王技能-正文更新",
            "PUT",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills/{CUSTOM_SKILL_NAME}/body",
            body={"description": "write matrix custom skill", "body": "# Write Matrix Skill v2\n\nBody."},
            route="/api/queen/{}/skills/{}/body",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _both_nonempty_str("installed_path 非空", py, go, "installed_path"),
            ],
        )
        self.step(
            "女王技能-重命名",
            "POST",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills/{CUSTOM_SKILL_NAME}/rename",
            body={"new_name": CUSTOM_SKILL_RENAMED},
            route="/api/queen/{}/skills/{}/rename",
            checks=lambda py, go, _pctx, _gctx: [
                _same("old_name 回显", py, go, "old_name"),
                _same("new_name 回显", py, go, "new_name"),
                _same_bool("ok 为 true", py, go, "ok"),
            ],
        )
        self.step(
            "女王技能-删除",
            "DELETE",
            f"/api/queen/{CUSTOM_QUEEN_ID}/skills/{CUSTOM_SKILL_RENAMED}",
            route="/api/queen/{}/skills/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same_bool("removed 为 true", py, go, "removed"),
            ],
        )
        self.step(
            "自定义女王-移除",
            "POST",
            f"/api/queen/{CUSTOM_QUEEN_ID}/remove",
            body={},
            route="/api/queen/{}/remove",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same_bool("removed 为 true", py, go, "removed"),
            ],
        )
        self.step(
            "自定义女王-恢复",
            "POST",
            f"/api/queen/{CUSTOM_QUEEN_ID}/restore",
            body={},
            route="/api/queen/{}/restore",
            checks=lambda py, go, _pctx, _gctx: [
                _same("queen_id 回显", py, go, "queen_id"),
                _same_bool("removed 为 false", py, go, "removed"),
            ],
        )

        queen_id = str(self.ctx["python"]["queen_id"])
        self.configure_soul(queen_id)
        py, go = self.step(
            "女王灵魂-手写保存",
            "PUT",
            "/api/queen/{queen_id}/soul",
            body={"sections": {"now": [{"text": SOUL_ITEM_TEXT, "date": "2026-12-05"}]}},
            route="/api/queen/{}/soul",
            notes=["The soul config is a matrix-written fixture: a fresh queen has none and no API route creates it."],
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("enabled 为 true", py, go, "enabled"),
                _same_number("version 为 1", py, go, "version"),
                _soul_item_check("now 条目写入", "now", SOUL_ITEM_TEXT)(py, go, _pctx, _gctx)[0],
                _list_field("history 记录 version 1", "history", {"version": 1}, "note", "edited by hand")(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.state["soul_after_put"] = {"python": py.payload, "go": go.payload}
        self.step(
            "女王灵魂-回滚到版本 1",
            "POST",
            "/api/queen/{queen_id}/soul/rollback",
            body={"version": 1},
            route="/api/queen/{}/soul/rollback",
            checks=lambda py, go, _pctx, _gctx: [
                _same_number("version 为 2", py, go, "version"),
                _soul_item_check("now 条目保留", "now", SOUL_ITEM_TEXT)(py, go, _pctx, _gctx)[0],
                _list_field("history 记录回滚", "history", {"version": 2}, "note", "back to version 1")(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.write_soul_proposal(queen_id, base_version=2)
        self.step(
            "女王灵魂-接受建议",
            "POST",
            f"/api/queen/{queen_id}/soul/proposals/{SOUL_PROPOSAL_ID}/decide",
            body={"accept": [0]},
            route="/api/queen/{}/soul/proposals/{}/decide",
            notes=["The pending proposal is a matrix-written fixture, matching the on-disk proposal format."],
            checks=lambda py, go, _pctx, _gctx: [
                _same_number("version 为 3", py, go, "version"),
                _soul_item_check("建议条目写入", "now", SOUL_PROPOSAL_TEXT, 1)(py, go, _pctx, _gctx)[0],
                _list_field("history 记录建议应用", "history", {"version": 3}, "changes", 1)(py, go, _pctx, _gctx)[0],
            ],
        )

    # -- colonies ----------------------------------------------------------

    def build_colony_tar(self, colony_id: str, *, worker_config: dict[str, Any] | None = None) -> bytes:
        db_path = self.root / f"tracker-{colony_id}.db"
        if db_path.exists():
            db_path.unlink()
        con = sqlite3.connect(db_path)
        try:
            con.execute("CREATE TABLE probe (id TEXT PRIMARY KEY, name TEXT)")
            con.execute("INSERT INTO probe VALUES ('r1', 'one')")
            con.commit()
        finally:
            con.close()
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
            metadata = json.dumps({"name": colony_id, "id": colony_id}).encode("utf-8")
            info = tarfile.TarInfo(f"{colony_id}/metadata.json")
            info.size = len(metadata)
            tf.addfile(info, io.BytesIO(metadata))
            info = tarfile.TarInfo(f"{colony_id}/tracker/tracker.db")
            info.size = db_path.stat().st_size
            with db_path.open("rb") as handle:
                tf.addfile(info, handle)
            skill = b"# Colony Skill\n\nBody.\n"
            info = tarfile.TarInfo(f"{colony_id}/skills/colony-skill/SKILL.md")
            info.size = len(skill)
            tf.addfile(info, io.BytesIO(skill))
            if worker_config is not None:
                worker = json.dumps(worker_config, ensure_ascii=False).encode("utf-8")
                info = tarfile.TarInfo(f"{colony_id}/worker.json")
                info.size = len(worker)
                tf.addfile(info, io.BytesIO(worker))
        return buffer.getvalue()

    def run_colonies(self) -> None:
        blob = self.build_colony_tar(COLONY_ID)
        self.step(
            "Colony 导入-初始化",
            "POST",
            "/api/colonies/import/init",
            body={
                "total_bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "filename": f"{COLONY_ID}.tar.gz",
            },
            expect=201,
            route="/api/colonies/import/init",
            checks=lambda py, go, _pctx, _gctx: [
                _both_nonempty_str("upload_id 非空", py, go, "upload_id"),
                _same_number("received 为 0", py, go, "received"),
            ],
        )
        py, go = self.step(
            "Colony 导入-初始化回显",
            "POST",
            "/api/colonies/import/init",
            body={
                "total_bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "filename": f"{COLONY_ID}-2.tar.gz",
            },
            expect=201,
            route="/api/colonies/import/init",
            checks=lambda py, go, _pctx, _gctx: [_both_nonempty_str("upload_id 非空", py, go, "upload_id")],
        )
        self.remember("upload_id", py, go, "upload_id")
        self.state["colony_import_init"] = {"python": py.payload, "go": go.payload}
        self.step(
            "Colony 导入-分块",
            "PUT",
            "/api/colonies/import/chunk/{upload_id}?offset=0",
            raw=blob,
            content_type="application/octet-stream",
            route="/api/colonies/import/chunk/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _check(
                    f"received 等于 {len(blob)}",
                    ap.values_at(py, "received") == len(blob) and ap.values_at(go, "received") == len(blob),
                    f"python={ap.values_at(py, 'received')!r} go={ap.values_at(go, 'received')!r}",
                )
            ],
        )
        self.step(
            "Colony 导入-完成",
            "POST",
            "/api/colonies/import/finalize/{upload_id}",
            expect=201,
            route="/api/colonies/import/finalize/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _both_nonempty_str("path 非空", py, go, "path"),
                _same_number("files_imported 为 3", py, go, "files_imported"),
                _same_bool("replaced 为 false", py, go, "replaced"),
            ],
        )
        self.step(
            "Colony 数据表-更新行",
            "PATCH",
            f"/api/colonies/{COLONY_ID}/data/tables/probe/rows",
            body={"pk": {"id": "r1"}, "updates": {"name": "two"}},
            route="/api/colonies/{}/data/tables/{}/rows",
            checks=lambda py, go, _pctx, _gctx: [_same_number("updated 为 1", py, go, "updated")],
        )
        self.step(
            "Colony 工作档案-写入",
            "POST",
            f"/api/colonies/{COLONY_ID}/worker_profiles",
            body={"name": "probe-profile", "task": "probe task"},
            expect=201,
            route="/api/colonies/{}/worker_profiles",
            checks=lambda py, go, _pctx, _gctx: [
                _list_contains("worker_profiles 含 probe-profile", "worker_profiles", "name", "probe-profile")(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.step(
            "Colony 工作档案-列表",
            "GET",
            f"/api/colonies/{COLONY_ID}/worker_profiles",
            route="/api/colonies/{}/worker_profiles",
            checks=lambda py, go, _pctx, _gctx: [
                _list_contains("worker_profiles 含 probe-profile", "worker_profiles", "name", "probe-profile")(
                    py, go, _pctx, _gctx
                )[0],
            ],
        )
        self.step(
            "Colony 工作档案-删除",
            "DELETE",
            f"/api/colonies/{COLONY_ID}/worker_profiles/probe-profile",
            route="/api/colonies/{}/worker_profiles/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("deleted 为 true", py, go, "deleted"),
                _same("profile_name 回显", py, go, "profile_name"),
            ],
        )
        self.step(
            "Colony 通知-写入",
            "PUT",
            f"/api/colony/{COLONY_ID}/notifications",
            body={"sentinel_enabled": False, "channel": "telegram", "target": {}, "allowlist": []},
            route="/api/colony/{}/notifications",
            checks=lambda py, go, _pctx, _gctx: [
                _same("colony_id 回显", py, go, "colony_id"),
                _same_bool("sentinel_enabled 为 false", py, go, "sentinel_enabled"),
                _same("channel 为 telegram", py, go, "channel"),
            ],
        )
        self.step(
            "Colony 通知-读回",
            "GET",
            f"/api/colony/{COLONY_ID}/notifications",
            route="/api/colony/{}/notifications",
            checks=lambda py, go, _pctx, _gctx: [
                _same("colony_id 回显", py, go, "colony_id"),
                _same_bool("sentinel_enabled 为 false", py, go, "sentinel_enabled"),
            ],
        )
        self.step(
            "Colony 通知-切换到 Hive 通道",
            "PUT",
            f"/api/colony/{COLONY_ID}/notifications",
            body={"sentinel_enabled": False, "channel": "hive", "target": {"probe": True}, "allowlist": []},
            route="/api/colony/{}/notifications",
            checks=lambda py, go, _pctx, _gctx: [
                _same("channel 为 hive", py, go, "channel"),
            ],
        )
        self.step(
            "Colony 通知-测试发送",
            "POST",
            f"/api/colony/{COLONY_ID}/notifications/test",
            body={},
            route="/api/colony/{}/notifications/test",
            notes=[
                "The Hive channel returns its in-band not-connected result without a cloud JWT/base; "
                "the disposable homes carry neither, so no external message is sent."
            ],
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("ok 为 false", py, go, "ok"),
                _same("message_id 同为 null", py, go, "message_id"),
                _both_nonempty_str("error 非空", py, go, "error"),
                _same("error 相同", py, go, "error"),
            ],
        )
        self.step(
            "Colony 工具白名单-写入",
            "PATCH",
            f"/api/colony/{COLONY_ID}/tools",
            body={"enabled_mcp_tools": None},
            route="/api/colony/{}/tools",
            checks=lambda py, go, _pctx, _gctx: [
                _same("colony_id 回显", py, go, "colony_id"),
                _same("enabled_mcp_tools 为 null", py, go, "enabled_mcp_tools"),
                _same_number("refreshed_runtimes 为 0", py, go, "refreshed_runtimes"),
            ],
        )
        self.step(
            "Colony 重命名",
            "POST",
            f"/api/colonies/{COLONY_ID}/rename",
            body={"new_name": COLONY_RENAMED},
            route="/api/colonies/{}/rename",
            checks=lambda py, go, _pctx, _gctx: [
                _same_bool("renamed 为 true", py, go, "renamed"),
                _same("old_name 回显", py, go, "old_name"),
                _same("new_name 回显", py, go, "new_name"),
            ],
        )
        assert self.py and self.go
        self.state["colony_metadata_after_rename"] = {
            "python": self.read_colony_metadata(self.py, COLONY_RENAMED),
            "go": self.read_colony_metadata(self.go, COLONY_RENAMED),
        }
        self.step(
            "Colony 软删除",
            "DELETE",
            f"/api/colonies/{COLONY_RENAMED}",
            route="/api/colonies/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("deleted 回显", py, go, "deleted"),
                _same_bool("purged 为 false", py, go, "purged"),
            ],
        )

        legacy = self.build_colony_tar(LEGACY_COLONY_ID)
        raw, ctype = self.multipart({}, "file", f"{LEGACY_COLONY_ID}.tar.gz", legacy, "application/gzip")
        self.step(
            "Colony 旧版导入",
            "POST",
            "/api/colonies/import",
            raw=raw,
            content_type=ctype,
            expect=201,
            route="/api/colonies/import",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _both_nonempty_str("path 非空", py, go, "path"),
                _same_number("files_imported 为 3", py, go, "files_imported"),
                _same_bool("replaced 为 false", py, go, "replaced"),
            ],
        )
        self.step(
            "Colony 旧版导入-软删除",
            "DELETE",
            f"/api/colonies/{LEGACY_COLONY_ID}",
            route="/api/colonies/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("deleted 回显", py, go, "deleted"),
                _same_bool("purged 为 false", py, go, "purged"),
            ],
        )
        self.step(
            "Colony 脚手架-创建",
            "POST",
            f"/api/colonies/{SCAFFOLD_COLONY_ID}/scaffold",
            body={"queen_name": "queen_growth"},
            route="/api/colonies/{}/scaffold",
            checks=lambda py, go, _pctx, _gctx: [
                _same("colony_id 回显", py, go, "colony_id"),
                _same_bool("scaffolded 为 true", py, go, "scaffolded"),
            ],
        )
        self.step(
            "Colony 脚手架-软删除",
            "DELETE",
            f"/api/colonies/{SCAFFOLD_COLONY_ID}",
            route="/api/colonies/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("deleted 回显", py, go, "deleted"),
                _same_bool("purged 为 false", py, go, "purged"),
            ],
        )

        cancel_blob = b"abcd"
        py, go = self.step(
            "Colony 导入-取消初始化",
            "POST",
            "/api/colonies/import/init",
            body={
                "total_bytes": len(cancel_blob),
                "sha256": hashlib.sha256(cancel_blob).hexdigest(),
                "filename": "cancel.tar",
            },
            expect=201,
            route="/api/colonies/import/init",
            checks=lambda py, go, _pctx, _gctx: [_both_nonempty_str("upload_id 非空", py, go, "upload_id")],
        )
        self.remember("cancel_upload_id", py, go, "upload_id")
        self.step(
            "Colony 导入-取消",
            "DELETE",
            "/api/colonies/import/{cancel_upload_id}",
            expect=204,
            requires_json=False,
            route="/api/colonies/import/{}",
        )

    # -- user-scoped skill upload -----------------------------------------

    def run_skill_upload(self) -> None:
        body = (
            "---\nname: matrix-upload-skill\ndescription: write matrix uploaded skill\n---\n\n"
            "# Matrix Upload\n\nBody.\n"
        ).encode()
        raw, ctype = self.multipart({"scope": "user", "enabled": "true"}, "file", "SKILL.md", body, "text/markdown")
        self.step(
            "技能上传-用户作用域",
            "POST",
            "/api/skills/upload",
            raw=raw,
            content_type=ctype,
            expect=201,
            route="/api/skills/upload",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _both_nonempty_str("installed_path 非空", py, go, "installed_path"),
                _same_bool("replaced 为 false", py, go, "replaced"),
                _same("scope 为 user", py, go, "scope"),
                _same("target_id 为 null", py, go, "target_id"),
                _same_bool("enabled 为 true", py, go, "enabled"),
            ],
        )
        self.step(
            "技能上传-详情读回",
            "GET",
            "/api/skills/matrix-upload-skill",
            route="/api/skills/{}",
            checks=lambda py, go, _pctx, _gctx: [
                _same("name 回显", py, go, "name"),
                _same("description 相同", py, go, "description"),
                _both_nonempty_str("body 非空", py, go, "body"),
            ],
        )

    # -- evidence ----------------------------------------------------------

    @staticmethod
    def read_colony_metadata(side: ap.Side, colony_id: str) -> object:
        path = side.home / "colonies" / colony_id / "metadata.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return "<parse-error>"

    def capture_session_disk(self) -> None:
        assert self.py and self.go
        snapshot: dict[str, dict[str, object]] = {}
        for side in (self.py, self.go):
            session_id = self.ctx[side.key].get("session_id")
            meta: object = None
            attachment = False
            triggers: list[str] = []
            if isinstance(session_id, str):
                for candidate in (side.home / "queens").rglob(f"{session_id}/meta.json"):
                    try:
                        meta = json.loads(candidate.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        meta = "<parse-error>"
                    break
                attachment = any(
                    candidate.is_file()
                    for candidate in (side.home / "queens").rglob(f"{session_id}/data/attachments/{ATTACHMENT_NAME}")
                )
            for candidate in side.home.rglob("triggers.json"):
                triggers.append(str(candidate.relative_to(side.home)))
            snapshot[side.key] = {"meta": meta, "attachment": attachment, "triggers": triggers}
        self.state["session_disk_before_history_delete"] = snapshot

    @staticmethod
    def multipart(
        fields: dict[str, str],
        file_field: str,
        filename: str,
        data: bytes,
        content_type: str,
    ) -> tuple[bytes, str]:
        boundary = "HiveWriteMatrix" + secrets.token_hex(12)
        buffer = io.BytesIO()
        for name, value in fields.items():
            buffer.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        buffer.write(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
                f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
            ).encode()
        )
        buffer.write(data)
        buffer.write(b"\r\n")
        buffer.write(f"--{boundary}--\r\n".encode())
        return buffer.getvalue(), f"multipart/form-data; boundary={boundary}"

    def collect_disk_evidence(self) -> None:
        assert self.py and self.go
        for side in (self.py, self.go):
            session_id = self.ctx[side.key].get("session_id")
            cfg_path = side.home / "configuration.json"
            cfg = {}
            if cfg_path.is_file():
                try:
                    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    cfg = {"<parse-error>": True}
            cfg_subset = {
                key: cfg.get(key)
                for key in (
                    "memory_timeline",
                    "memory_recall",
                    "user_profile",
                    "external_skills",
                    "provider_library",
                    "sentinel",
                    "rate_limits",
                    "model_endpoints",
                    "queen_llm",
                    "worker_llm",
                )
                if key in cfg
            }
            self.disk.append(DiskEvidence(f"{side.key}: configuration.json 子集", cfg_subset, None))

            prompts_path = side.home / "custom_prompts.json"
            prompts_value: object = None
            if prompts_path.is_file():
                try:
                    prompts_value = json.loads(prompts_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    prompts_value = "<parse-error>"
            self.disk.append(DiskEvidence(f"{side.key}: custom_prompts.json", prompts_value, None))

            memory_path = side.home / "memories" / "global" / "write-matrix-probe.md"
            self.disk.append(
                DiskEvidence(
                    f"{side.key}: {MEMORY_REL} 残留",
                    memory_path.is_file(),
                    None,
                )
            )

            meta: object = None
            if isinstance(session_id, str):
                for candidate in (side.home / "queens").rglob(f"{session_id}/meta.json"):
                    try:
                        meta = json.loads(candidate.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        meta = "<parse-error>"
                    break
            self.disk.append(DiskEvidence(f"{side.key}: 会话 meta.json", meta, None))

            triggers: list[str] = []
            for candidate in side.home.rglob("triggers.json"):
                triggers.append(str(candidate.relative_to(side.home)))
            self.disk.append(DiskEvidence(f"{side.key}: triggers.json 文件", triggers, None))

            mcp_path = side.home / "mcp_registry" / "installed.json"
            mcp_value: object = None
            if mcp_path.is_file():
                try:
                    mcp_value = json.loads(mcp_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    mcp_value = "<parse-error>"
            self.disk.append(DiskEvidence(f"{side.key}: mcp_registry/installed.json", mcp_value, None))

            colony_meta: object = None
            colony_meta_path = side.home / "colonies" / COLONY_RENAMED / "metadata.json"
            if colony_meta_path.is_file():
                try:
                    colony_meta = json.loads(colony_meta_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    colony_meta = "<parse-error>"
            self.disk.append(DiskEvidence(f"{side.key}: colony metadata.json", colony_meta, None))

            tracker_row: object = None
            tracker_path = side.home / "colonies" / COLONY_RENAMED / "tracker" / "tracker.db"
            if tracker_path.is_file():
                try:
                    con = sqlite3.connect(tracker_path)
                    try:
                        tracker_row = con.execute("SELECT id, name FROM probe").fetchall()
                    finally:
                        con.close()
                except sqlite3.Error as exc:
                    tracker_row = f"<sqlite-error: {exc}>"
            self.disk.append(DiskEvidence(f"{side.key}: colony tracker probe row", tracker_row, None))

            queen_skills = (
                sorted(
                    str(path.relative_to(side.home))
                    for path in (side.home / "queens" / CUSTOM_QUEEN_ID / "skills").rglob("SKILL.md")
                )
                if (side.home / "queens" / CUSTOM_QUEEN_ID).is_dir()
                else []
            )
            self.disk.append(DiskEvidence(f"{side.key}: 自定义女王技能文件", queen_skills, None))

            user_skill = side.home / "skills" / "matrix-upload-skill" / "SKILL.md"
            self.disk.append(DiskEvidence(f"{side.key}: 用户技能上传文件", user_skill.is_file(), None))

            attachment_path = None
            if isinstance(session_id, str):
                for candidate in (side.home / "queens").rglob(f"{session_id}/data/attachments/{ATTACHMENT_NAME}"):
                    attachment_path = candidate
                    break
            self.disk.append(
                DiskEvidence(f"{side.key}: 会话附件文件", bool(attachment_path and attachment_path.is_file()), None)
            )

            bundle_path = self.ctx[side.key].get("bundle_path")
            self.disk.append(
                DiskEvidence(
                    f"{side.key}: report bundle 文件",
                    bool(isinstance(bundle_path, str) and Path(bundle_path).is_file()),
                    None,
                )
            )

            avatar_path = side.home / "avatar.png"
            queen_avatar_path = side.home / "queens" / str(self.ctx[side.key].get("queen_id")) / "avatar.png"
            self.disk.append(
                DiskEvidence(
                    f"{side.key}: 用户/女王头像残留",
                    {"user": avatar_path.is_file(), "queen": queen_avatar_path.is_file()},
                    None,
                )
            )

    def crash_check(self, phase: str) -> None:
        assert self.py and self.go
        for side in (self.py, self.go):
            if side.process is not None and side.process.poll() is not None:
                raise ap.ParityError(
                    f"{side.label} exited during «{phase}» (code={side.process.returncode}).\n"
                    f"tail:\n{ap.log_tail(side.log_path)}"
                )

    # -- report ------------------------------------------------------------

    def _finalize_coverage(self) -> None:
        self.route_rows = coverage.build_route_coverage(self.results)
        self.coverage_summary = coverage.summarize_coverage(self.route_rows)

    def summary(self) -> dict[str, Any]:
        failed = [result for result in self.results if not result.ok]
        unregistered = [result for result in failed if result.name not in REGISTERED_WRITE_GAPS]
        mutating = [result for result in self.results if result.method not in ("GET", "HEAD")]
        reads = [result for result in self.results if result.method in ("GET", "HEAD")]
        unique_mutating = {(result.method, result.route) for result in mutating}
        write_shapes = {coverage.normalize_route(result.route) for result in mutating}
        return {
            "total": len(self.results),
            "passed": len(self.results) - len(failed),
            "failed": len(failed),
            "mutating_calls": len(mutating),
            "unique_mutating_routes": len(unique_mutating),
            "write_path_shapes": len(write_shapes),
            "read_probes": len(reads),
            "non_get_contract_routes": self.coverage_summary.get("contract_non_get", 0),
            "non_get_probed": self.coverage_summary.get("probed", 0),
            "non_get_not_probed": self.coverage_summary.get("not_probed", 0),
            "non_get_block_classes": self.coverage_summary.get("not_probed_block_class_counts", {}),
            "registered_gaps": [
                {"name": result.name, "route": result.route, "reason": REGISTERED_WRITE_GAPS[result.name]}
                for result in failed
                if result.name in REGISTERED_WRITE_GAPS
            ],
            "unregistered_failures": [result.name for result in unregistered],
        }

    def report_text(self) -> str:
        assert self.py and self.go
        summary = self.summary()
        phases_text = (
            " → ".join(f"{phase['label']} {phase['seconds']}s" for phase in self.phases)
            if self.phases
            else "<not recorded>"
        )
        lines: list[str] = [
            "# Go hive vs Python hive — bounded API write/state matrix",
            "",
            f"- Generated: `{now_iso()}`",
            f"- Repository: `{REPO_ROOT}`",
            f"- Branch: `{self.git_value(['rev-parse', '--abbrev-ref', 'HEAD'])}`",
            f"- Commit: `{self.git_value(['rev-parse', '--short', 'HEAD'])}`",
            f"- Baseline (main): `{self.git_value(['rev-parse', '--short', 'main'])}`",
            f"- Python hive: `{self.py.version}`, port `{self.py.port}`, HIVE_HOME `{self.py.home}`",
            f"- Go hive: `{self.go.version}`, port `{self.go.port}`, HIVE_HOME `{self.go.home}`",
            f"- Phases: {phases_text}",
            "",
            f"**Write probes: {summary['passed']}/{summary['total']} PASS, {summary['failed']} FAIL "
            f"({len(summary['registered_gaps'])} registered gaps, "
            f"{len(summary['unregistered_failures'])} unregistered).**",
            "",
            f"**Mutating comparisons: {summary['mutating_calls']} mutating HTTP calls, "
            f"{summary['unique_mutating_routes']} unique method+route, "
            f"{summary['write_path_shapes']} write path shapes; "
            f"{summary['read_probes']} follow-up/read probes.**",
            "",
            f"**Non-GET contract coverage: {summary['non_get_probed']}/{summary['non_get_contract_routes']} probed, "
            f"{summary['non_get_not_probed']} not probed (every one classified in "
            f"`route-coverage.json`).**",
            "",
            "> Comparison rules: status codes must match; recursive JSON key sets and types must match",
            "> (values such as ids, timestamps, ports and mtimes are not compared); endpoint-specific",
            "> semantic checks assert the values that encode the write and the post-write state.",
            "> A registered gap is measured and explained, never counted as PASS.",
            "",
            "## Summary",
            "",
            "| # | Probe | Method | Route | Status (Py/Go) | Result | Diff count |",
            "|---|-------|--------|-------|----------------|--------|------------|",
        ]
        for index, result in enumerate(self.results, 1):
            status = (
                "registered gap"
                if (not result.ok and result.name in REGISTERED_WRITE_GAPS)
                else ("**PASS**" if result.ok else "**FAIL**")
            )
            lines.append(
                f"| {index} | {result.name} | {result.method} | `{result.route}` | "
                f"{result.py_status}/{result.go_status} | {status} | {result.diff_count} |"
            )

        lines.extend(
            [
                "",
                "## Coverage",
                "",
                f"- {summary['mutating_calls']} mutating HTTP calls across "
                f"{summary['unique_mutating_routes']} unique method+route probes "
                f"({summary['write_path_shapes']} path shapes), plus {summary['read_probes']} follow-up reads.",
                "- Config: features, memory settings, profile, LLM selection, LLM sections, provider library,",
                "  rate limits, sentinel tuning, external skill roots, user avatar.",
                "- Credentials: encrypted dummy credential CRUD, local named account save/delete,",
                "  unknown-provider key validation, agent credential check (verify=false).",
                "- Models: custom endpoint create/delete, worker_llm slot create through a local",
                "  OpenAI-compatible stub, slot reset.",
                "- MCP: add, disable, enable, mode, local /bin/true health handshake, list, remove;",
                "  browser context close.",
                "- Prompts: create, list, patch, list, delete, empty list, 404 after delete.",
                "- Memory files: create, get, update, get, history, restore, delete, 404 after delete.",
                "- Sessions: create, detail, record-message, events history, attachment upload, report bundle,",
                "  fork, presence, dismiss-pivot, task archive/unarchive, mark-colony-spawned, title,",
                "  queen-session get/select, bootable colony load, worker stop-all/unknown-stop, cancel-queen,",
                "  resolve-missed, colony unload, pending skill-install approval, delete, live-list removal,",
                "  cold detail, history delete for both original and fork, fresh queen-session create + cleanup.",
                "- Timer triggers: create, list, patch task + interval, deactivate, list, idempotent deactivate,",
                "  activate, list, idempotent activate.",
                "- Queens: initialize-preferences, LLM set/get/clear, profile patch, persona put/get,",
                "  avatar upload/get/delete, tools patch/reset, skill reload, soul read, hand-written soul save,",
                "  rollback, proposal acceptance, custom queen create/remove/restore and queen-scoped",
                "  skill create/get/patch/body/rename/delete.",
                "- Colonies: chunked import init/chunk/finalize, legacy multipart import, scaffold, tracker row",
                "  update, worker profile put/list/delete, notifications put/get, Hive-channel test send",
                "  (not connected, no network), tool allowlist, rename, soft delete (imported, legacy,",
                "  scaffold), import cancel.",
                "- User-scoped skill upload + detail read; agent metadata patch + soft delete.",
                "- Not exercised: routes whose success path needs an external service or model turn",
                "  (`external-blocked`: CRM, global DB, Telegram/Slack, Aden resync, message classification,",
                "  chat, compact-and-fork, trigger run, queen-context, soul reflection/probing, queen-mail),",
                "  and routes that would mutate the host desktop, destructive state, or an unbounded live",
                "  runtime (`not-safe`: reveal routes, janitor, credential-form on a live turn). Each carries",
                "  a precise reason code and block class in `route-coverage.json`.",
                "",
                "### Recorded state observation (not a PASS)",
                "",
                "After `POST /api/colonies/{}/rename`, both HTTP responses match, but Go also rewrites",
                "`metadata.json` to the new id (`name` + `colony_id`) while Python leaves `name` at the old id",
                "(and has no `colony_id`). The Go side has a deliberate repoint test for this; it is recorded as",
                "a disk-state divergence, not silently counted as a passing state comparison.",
                "",
                "A DM queen session is also a known structural difference: Python gives every session a",
                "unified `ColonyRuntime`, while the Go DM session is runtime-free. With a colony loaded the",
                "worker/cancel routes above match; after unload they do not: Go returns the explicit",
                "`No active colony` fallback for stop-all, 503 for an unknown worker, and an empty `workers`",
                "object from cancel-queen, where Python returns its empty stop summary, 404, and the same",
                "summary inside cancel-queen. `matrix.json` records those six responses under",
                "`dm_worker_fallback_observation`; they are deliberately not counted as PASS.",
                "",
                "`queen_phase` after colony load is likewise recorded as state: Python reports `independent`,",
                "Go reports `colony`; the response shape and the write fields match, so the probe asserts the",
                "colony binding rather than hiding a failing value comparison.",
                "",
                "## Non-GET route coverage",
                "",
                f"- Contract non-GET routes: **{summary['non_get_contract_routes']}**",
                f"- Probed by this matrix: **{summary['non_get_probed']}**",
                f"- Not probed: **{summary['non_get_not_probed']}**",
                f"- Reason counts: `{json.dumps(self.coverage_summary.get('not_probed_reason_counts', {}), ensure_ascii=False)}`",
                f"- Block classes: `{json.dumps(self.coverage_summary.get('not_probed_block_class_counts', {}), ensure_ascii=False)}`",
                "",
                "| # | Method | Route shape | Coverage | Reason code | Block class | Reason |",
                "|---|--------|-------------|----------|-------------|-------------|--------|",
            ]
        )
        for index, row in enumerate(self.route_rows, 1):
            reason = row["reason"].replace("|", "\\|")
            lines.append(
                f"| {index} | {row['method']} | `{row['shape']}` | {row['coverage']} | "
                f"{row['reason_code']} | {row['block_class']} | {reason} |"
            )

        lines.extend(
            [
                "",
                "## State evidence",
                "",
            ]
        )
        for key, value in self.state.items():
            lines.append(f"### {key}")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)[:4000])
            lines.append("```")
            lines.append("")

        if self.disk:
            lines.extend(
                [
                    "## Disk evidence",
                    "",
                    "| Item | Python | Go |",
                    "|------|--------|----|",
                ]
            )
            by_label: dict[str, dict[str, object]] = {}
            for item in self.disk:
                side, _, label = item.label.partition(": ")
                by_label.setdefault(label, {})[side] = item.python
            for label, values in by_label.items():
                lines.append(
                    f"| {label} | {self._short_json(values.get('python'))} | {self._short_json(values.get('go'))} |"
                )
            lines.append("")

        lines.extend(["## Probe detail", ""])
        for index, result in enumerate(self.results, 1):
            lines.append(f"### {index}. {result.method} `{result.route}` — {result.name}")
            lines.append("")
            lines.append(f"- Status: Python `{result.py_status}` / Go `{result.go_status}`")
            if result.notes:
                for note in result.notes:
                    lines.append(f"- Note: {note}")
            for check in result.semantic:
                mark = "✓" if check.ok else "✗"
                detail = f" — {check.detail}" if check.detail else ""
                lines.append(f"- {mark} {check.label}{detail}")
            if result.shape_diff:
                diff = result.shape_diff
                if diff.missing_in_go:
                    lines.append(
                        f"- Shape: Go missing {len(diff.missing_in_go)} fields: {', '.join(diff.missing_in_go[:12])}"
                    )
                if diff.extra_in_go:
                    lines.append(
                        f"- Shape: Go extra {len(diff.extra_in_go)} fields: {', '.join(diff.extra_in_go[:12])}"
                    )
                if diff.type_mismatch:
                    lines.append(f"- Shape: type mismatches: {'; '.join(diff.type_mismatch[:8])}")
            lines.append("")

        lines.extend(
            [
                "## Reproduce",
                "",
                "```bash",
                f"cd {REPO_ROOT}",
                "uv run python go_hive/scripts/api_write_matrix.py --port-python 18900 --port-go 18901",
                "# --no-build reuses the binary at go_hive/go-hive/dist/hive-embed",
                "```",
                "",
                "The script starts both servers on the given local ports with throwaway",
                "`HIVE_HOME` directories and per-side `TMPDIR`; `--keep` preserves the homes and",
                "logs for inspection. Existing read checks live in `go_hive/scripts/api_parity.py`",
                "and were not changed by this matrix. Machine-readable artifacts:",
                "`matrix.json` and `route-coverage.json` in this directory.",
                "",
            ]
        )
        if summary["unregistered_failures"]:
            lines.append("## Unregistered failures")
            lines.append("")
            for name in summary["unregistered_failures"]:
                lines.append(f"- `{name}`")
            lines.append("")
        if summary["registered_gaps"]:
            lines.append("## Registered gaps")
            lines.append("")
            lines.append("| Probe | Route | Reason |")
            lines.append("|-------|-------|--------|")
            for gap in summary["registered_gaps"]:
                lines.append(f"| {gap['name']} | `{gap['route']}` | {gap['reason']} |")
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _short_json(value: object, limit: int = 180) -> str:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        return text if len(text) <= limit else text[:limit] + "…"

    @staticmethod
    def git_value(argv: list[str]) -> str:
        try:
            proc = subprocess.run(["git", *argv], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=20)
            return proc.stdout.strip() or "<unknown>"
        except (OSError, subprocess.TimeoutExpired):
            return "<unknown>"

    def write_matrix_json(self, path: Path) -> None:
        payload = {
            "generated": now_iso(),
            "branch": self.git_value(["rev-parse", "--abbrev-ref", "HEAD"]),
            "commit": self.git_value(["rev-parse", "--short", "HEAD"]),
            "baseline": self.git_value(["rev-parse", "--short", "main"]),
            "python": {
                "version": self.py.version if self.py else "",
                "port": self.py.port if self.py else 0,
                "home": str(self.py.home) if self.py else "",
            },
            "go": {
                "version": self.go.version if self.go else "",
                "port": self.go.port if self.go else 0,
                "home": str(self.go.home) if self.go else "",
            },
            "summary": self.summary(),
            "coverage_summary": self.coverage_summary,
            "route_coverage": self.route_rows,
            "results": [
                {
                    "name": result.name,
                    "method": result.method,
                    "route": result.route,
                    "py_status": result.py_status,
                    "go_status": result.go_status,
                    "ok": result.ok,
                    "diff_count": result.diff_count,
                    "shape_diff": {
                        "missing_in_go": result.shape_diff.missing_in_go,
                        "extra_in_go": result.shape_diff.extra_in_go,
                        "type_mismatch": result.shape_diff.type_mismatch,
                    },
                    "checks": [
                        {"label": check.label, "ok": check.ok, "detail": check.detail} for check in result.semantic
                    ],
                    "notes": result.notes,
                    "py_preview": result.py_preview,
                    "go_preview": result.go_preview,
                }
                for result in self.results
            ],
            "state": self.state,
            "disk": [{"label": item.label, "python": item.python, "go": item.go} for item in self.disk],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def write_route_coverage_json(self, path: Path) -> None:
        payload = {
            "generated": now_iso(),
            "branch": self.git_value(["rev-parse", "--abbrev-ref", "HEAD"]),
            "commit": self.git_value(["rev-parse", "--short", "HEAD"]),
            "contract": "go_hive/contracts/api-routes.json",
            "summary": self.coverage_summary,
            "routes": self.route_rows,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def write_commands(self, path: Path) -> None:
        text = f"""# API write/full matrix — commands

Repository: `{REPO_ROOT}`
Branch: `{self.git_value(["rev-parse", "--abbrev-ref", "HEAD"])}`
Commit: `{self.git_value(["rev-parse", "--short", "HEAD"])}`
Baseline: `{self.git_value(["rev-parse", "--short", "main"])}`
Generated: `{now_iso()}`

## Run the write/state matrix

```bash
cd {REPO_ROOT}
uv run python go_hive/scripts/api_write_matrix.py --port-python 18900 --port-go 18901
```

The matrix builds `go_hive/go-hive/dist/hive-embed` when missing (with the
`embed_ui` build tag only when a UI dist is present) and starts both servers on
the given local ports with throwaway `HIVE_HOME` directories and per-side
`TMPDIR`. Pass `--no-build` to reuse an existing binary.

Exit code 0 means every probe passed except registered gaps. Artifacts:

- `{DEFAULT_REPORT}`
- `{DEFAULT_JSON}`
- `{DEFAULT_ROUTE_COVERAGE}`

The matrix starts both servers with throwaway `HIVE_HOME` directories under
`$TMPDIR` and per-side `TMPDIR`; no real home or network credential is used.
Pass `--keep` to preserve homes and logs for inspection.

## Read parity (unchanged)

The read harness is not modified by this lane. Its existing coverage is recorded in
`go_hive/docs/e2e-assets/api-write-matrix-20261202/` and the source of truth is
`go_hive/scripts/api_parity.py`:

```bash
cd /Users/mac/hive/.wt/lane-api-write-full
uv run python go_hive/scripts/api_parity.py --skip-flow
```

## Commit order

1. `api_write_matrix.py` + `api_write_coverage.py` (runner and route classification).
2. `go_hive/docs/e2e-assets/api-write-full-20261203/` (report, matrix, route coverage).
"""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    # -- lifecycle ---------------------------------------------------------

    def run(self) -> int:
        exit_code = 1
        try:
            self.prepare()
            scenarios = [
                ("配置功能开关", self.run_config_features),
                ("记忆设置", self.run_config_memory),
                ("用户档案", self.run_config_profile),
                ("扩展配置", self.run_config_extended),
                ("凭据/模型/MCP/Agent", self.run_credentials_models_mcp),
                ("提示词 CRUD", self.run_prompts),
                ("记忆文件 CRUD", self.run_memories),
                ("会话与触发器", self.run_sessions_and_triggers),
                ("女王写面", self.run_queens),
                ("Colony 写面", self.run_colonies),
                ("技能上传", self.run_skill_upload),
            ]
            for label, scenario in scenarios:
                started = time.time()
                scenario()
                self.phases.append({"label": label, "seconds": round(time.time() - started, 2)})
                self.crash_check(label)
            self.collect_disk_evidence()
            self._finalize_coverage()

            report_path = Path(self.args.report).expanduser()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(self.report_text(), encoding="utf-8")
            json_path = Path(self.args.json).expanduser()
            self.write_matrix_json(json_path)
            coverage_path = Path(self.args.route_coverage).expanduser()
            self.write_route_coverage_json(coverage_path)
            self.write_commands(report_path.with_name("COMMANDS.md"))

            summary = self.summary()
            print("")
            print(f"[write-matrix] report: {report_path}")
            print(f"[write-matrix] json:   {json_path}")
            print(f"[write-matrix] coverage: {coverage_path}")
            print(
                f"[write-matrix] write probes: {summary['passed']}/{summary['total']} PASS, {summary['failed']} failed"
            )
            print(
                f"[write-matrix] mutating comparisons: {summary['mutating_calls']} calls, "
                f"{summary['unique_mutating_routes']} unique method+route, {summary['write_path_shapes']} shapes"
            )
            print(
                f"[write-matrix] non-GET coverage: {summary['non_get_probed']}/{summary['non_get_contract_routes']} "
                f"probed, {summary['non_get_not_probed']} classified"
            )
            for gap in summary["registered_gaps"]:
                print(f"[write-matrix] registered gap: {gap['name']} — {gap['reason']}")
            for name in summary["unregistered_failures"]:
                print(f"[write-matrix] FAIL: {name}")
            exit_code = 0 if not summary["unregistered_failures"] else 1
        finally:
            if self.models_server is not None:
                self.models_server.shutdown()
                self.models_server.server_close()
                self.models_server = None
            if self.py:
                ap.terminate(self.py)
            if self.go:
                ap.terminate(self.go)
            if not self.args.keep and self.root.is_dir():
                shutil.rmtree(self.root, ignore_errors=True)
        return exit_code


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Go vs Python hive bounded API write/state matrix")
    parser.add_argument("--go-dir", default=str(DEFAULT_GO_DIR), help="Go module directory")
    parser.add_argument("--go-binary", default=str(DEFAULT_GO_BINARY), help="Go binary (built if missing)")
    parser.add_argument("--no-build", action="store_true", help="Fail instead of building the Go binary")
    parser.add_argument("--report", default=str(DEFAULT_REPORT), help="Markdown report path")
    parser.add_argument("--json", default=str(DEFAULT_JSON), help="Machine-readable matrix JSON path")
    parser.add_argument(
        "--route-coverage", default=str(DEFAULT_ROUTE_COVERAGE), help="Non-GET route coverage JSON path"
    )
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Shell env file with the LLM key")
    parser.add_argument("--workdir", default="", help="Directory for temp HIVE_HOMEs (default: TMPDIR)")
    parser.add_argument("--port-python", type=int, default=0, help="Pin the Python port")
    parser.add_argument("--port-go", type=int, default=0, help="Pin the Go port")
    parser.add_argument("--keep", action="store_true", help="Keep the temp HIVE_HOMEs and logs")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        return WriteMatrix(args).run()
    except (ap.ParityError, coverage.CoverageError) as exc:
        print(f"[write-matrix] error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
