#!/usr/bin/env python3
"""Go hive vs Python hive — bounded API write/state matrix.

Companion to ``api_parity.py``.  The read harness deliberately stays
side-effect free; this script exercises the small set of write routes that a
fresh install can use without touching user state, credentials, the network, or
the real ``~/.hive`` home:

  * config flags / memory settings / user profile (PUT, read back, restore)
  * custom prompts (create, patch, read back, delete, 404 after delete)
  * memory files (create, update, read back, delete, 404 after delete)
  * session create / title update / delete with live -> cold state transition
  * session timer triggers (create, patch, deactivate, activate, idempotent
    re-activate/re-deactivate where the routes expose it)

Every probe runs against throwaway ``HIVE_HOME`` directories and local ports;
the script never reads or writes the caller's real home.  It compares HTTP
status codes, recursive JSON key/type shape, endpoint-specific semantic values,
and the observable state transitions produced by follow-up reads.  Existing
read checks in ``api_parity.py`` are not modified.

Usage:
    uv run python go_hive/scripts/api_write_matrix.py
    uv run python go_hive/scripts/api_write_matrix.py --keep
    uv run python go_hive/scripts/api_write_matrix.py --no-build --report /tmp/write.md

Exit codes: 0 when every write probe passes, 1 when a probe fails, 2 when the
harness itself cannot prepare the two servers.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

import api_parity as ap  # noqa: E402 - path setup must come first

DEFAULT_GO_DIR = REPO_ROOT / "go_hive" / "go-hive"
DEFAULT_GO_BINARY = DEFAULT_GO_DIR / "dist" / "hive-embed"
DEFAULT_REPORT = REPO_ROOT / "go_hive" / "docs" / "e2e-assets" / "api-write-matrix-20261202" / "REPORT.md"
DEFAULT_JSON = DEFAULT_REPORT.with_name("matrix.json")
DEFAULT_ENV_FILE = Path.home() / ".hive-go" / "env"

PROMPT_TITLE = "Write Matrix Prompt"
PROMPT_TITLE_UPDATED = "Write Matrix Prompt v2"
MEMORY_REL = "global/write-matrix-probe.md"
SESSION_TITLE = "Write Matrix Session"
TRIGGER_NAME = "Write Matrix Timer"
TRIGGER_TASK = "write matrix probe"
TRIGGER_TASK_UPDATED = "write matrix probe updated"

# A failed probe only stops the run when it is not registered here.  Each entry
# must carry the same honesty standard as api_parity.py's read gaps: measured
# evidence and a reason, never a guess.
REGISTERED_WRITE_GAPS: dict[str, str] = {}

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


def _same_text(label: str, py: object, go: object, dotted: str) -> ap.SemanticCheck:
    pv, gv = ap.values_at(py, dotted), ap.values_at(go, dotted)
    pn, gn = _norm_dates(pv), _norm_dates(gv)
    return _check(label, pn != "" and pn == gn, f"python={pn[:160]!r} go={gn[:160]!r}")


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
        self.state: dict[str, dict[str, object]] = {}
        self.disk: list[DiskEvidence] = []
        self.phases: list[dict[str, Any]] = []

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
            }
        }
        base_env["PYTHONUNBUFFERED"] = "1"
        py_env = dict(base_env, HIVE_HOME=str(py_home), HIVE_CREDENTIAL_KEY=py_key)
        go_env = dict(base_env, HIVE_HOME=str(go_home), HIVE_CREDENTIAL_KEY=go_key)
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

    def _request(self, side: ap.Side, method: str, path: str, body: object | None) -> ap.HttpResult:
        return ap.http_request(method, side.base_url + path, body=body, timeout=120)

    def step(
        self,
        name: str,
        method: str,
        path_template: str,
        *,
        body: object | None = None,
        expect: int = 200,
        checks: WriteChecks | None = None,
        route: str = "",
        notes: list[str] | None = None,
        ignore_prefixes: set[str] | None = None,
    ) -> tuple[ap.HttpResult, ap.HttpResult]:
        assert self.py and self.go
        py_path = path_template.format(**self.ctx["python"])
        go_path = path_template.format(**self.ctx["go"])
        py = self._request(self.py, method, py_path, body)
        go = self._request(self.go, method, go_path, body)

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
            requires_json=True,
            notes=notes,
            ignore_prefixes=ignore_prefixes,
            route=route or path_template,
        )
        self.results.append(result)
        marker = "PASS" if result.ok else "FAIL"
        print(f"[write-matrix] {marker:4s} {name}: python={py.status} go={go.status}")
        return py, go

    def remember(self, key: str, py: ap.HttpResult, go: ap.HttpResult, field: str) -> None:
        py_value = py.payload.get(field) if isinstance(py.payload, dict) else None
        go_value = go.payload.get(field) if isinstance(go.payload, dict) else None
        if not (isinstance(py_value, str) and py_value and isinstance(go_value, str) and go_value):
            raise ap.ParityError(f"{key}: both sides must return a non-empty {field!r}")
        self.ctx["python"][key] = py_value
        self.ctx["go"][key] = go_value

    # -- scenarios ---------------------------------------------------------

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
            checks=lambda py, go, pctx, gctx: [
                _item_field("history title 相同", "sessions", "session_id", "session_id", "title", SESSION_TITLE)(
                    py, go, pctx, gctx
                )[0],
                _item_field("history live 为 true", "sessions", "session_id", "session_id", "live", True)(
                    py, go, pctx, gctx
                )[0],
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

    # -- evidence ----------------------------------------------------------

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
                key: cfg.get(key) for key in ("memory_timeline", "memory_recall", "user_profile") if key in cfg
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

    def crash_check(self, phase: str) -> None:
        assert self.py and self.go
        for side in (self.py, self.go):
            if side.process is not None and side.process.poll() is not None:
                raise ap.ParityError(
                    f"{side.label} exited during «{phase}» (code={side.process.returncode}).\n"
                    f"tail:\n{ap.log_tail(side.log_path)}"
                )

    # -- report ------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        failed = [result for result in self.results if not result.ok]
        unregistered = [result for result in failed if result.name not in REGISTERED_WRITE_GAPS]
        return {
            "total": len(self.results),
            "passed": len(self.results) - len(failed),
            "failed": len(failed),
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
                "- 13 distinct write path shapes; 16 unique mutating method+route probes",
                "  (23 mutating HTTP calls including restore/idempotency repeats), plus follow-up reads.",
                "- Config flags, memory settings, user profile: write, read back, restore baseline.",
                "- Prompts: create, list, patch, list, delete, empty list, 404 after delete.",
                "- Memory files: create, get, update, get, delete, 404 after delete.",
                "- Sessions: create, detail, title update, history readback, delete, live-list removal, cold detail.",
                "- Timer triggers: create, list, patch task + interval, deactivate, list, idempotent deactivate,",
                "  activate, list, idempotent activate.",
                "- Not exercised: auth/credential writes, cloud/CRM, MCP process installation, skill upload/reload,",
                "  file uploads, and any route that can reach the real user home or the network.",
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

        lines.extend(
            [
                "## Probe detail",
                "",
            ]
        )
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
                "cd go_hive/go-hive",
                "FRONTEND_DIR=/Users/mac/hive/core/frontend \\",
                "FRONTEND_DIST=/Users/mac/hive/core/frontend/dist \\",
                "SKIP_FRONTEND_BUILD=1 OUT=dist/hive-embed bash ../scripts/embed_ui.sh",
                "cd ../..",
                "uv run python go_hive/scripts/api_write_matrix.py --no-build",
                "```",
                "",
                "The script starts both servers on free local ports with throwaway",
                "`HIVE_HOME` directories; `--keep` preserves the homes and logs for",
                "inspection. Existing read checks live in `go_hive/scripts/api_parity.py`",
                "and were not changed by this matrix.",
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

    # -- lifecycle ---------------------------------------------------------

    def run(self) -> int:
        exit_code = 1
        try:
            self.prepare()
            scenarios = [
                ("配置功能开关", self.run_config_features),
                ("记忆设置", self.run_config_memory),
                ("用户档案", self.run_config_profile),
                ("提示词 CRUD", self.run_prompts),
                ("记忆文件 CRUD", self.run_memories),
                ("会话与触发器", self.run_sessions_and_triggers),
            ]
            for label, scenario in scenarios:
                started = time.time()
                scenario()
                self.phases.append({"label": label, "seconds": round(time.time() - started, 2)})
                self.crash_check(label)
            self.collect_disk_evidence()

            report_path = Path(self.args.report).expanduser()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(self.report_text(), encoding="utf-8")
            json_path = Path(self.args.json).expanduser()
            self.write_matrix_json(json_path)

            summary = self.summary()
            print("")
            print(f"[write-matrix] report: {report_path}")
            print(f"[write-matrix] json:   {json_path}")
            print(
                f"[write-matrix] write probes: {summary['passed']}/{summary['total']} PASS, {summary['failed']} failed"
            )
            for gap in summary["registered_gaps"]:
                print(f"[write-matrix] registered gap: {gap['name']} — {gap['reason']}")
            for name in summary["unregistered_failures"]:
                print(f"[write-matrix] FAIL: {name}")
            exit_code = 0 if not summary["unregistered_failures"] else 1
        finally:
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
    except ap.ParityError as exc:
        print(f"[write-matrix] error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
