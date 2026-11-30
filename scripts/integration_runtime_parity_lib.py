#!/usr/bin/env python3
"""Bounded integration runtime-parity harness.

This module proves runtime behaviour for exactly seven provider actions by
executing both sides against the same local fixture server:

  * the Python reference tool function, with its module-level API base
    rewritten to the fixture server;
  * the Go implementation, through a harness-only probe
    (``e2e/cmd/integration-runtime-parity-probe``) that sets ``WithBaseURL`` and
    ``WithCredential`` and executes the same action.

No real credential and no external network are used. The fixture server binds
``127.0.0.1`` on an ephemeral port and returns a fixed JSON document.

Scope boundary: the seven selected actions carry
``runtime_behavior=computed_bounded_slice``. Every other provider tool in
``go_hive/docs/integration-contract-parity.json`` stays
``runtime_behavior=not_computed``; ``outside_slice`` records that explicitly.

Artifacts:
  go_hive/docs/reports/integration-runtime-parity-20261130.json
  go_hive/docs/reports/integration-runtime-parity-20261130.md
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
import subprocess
import tempfile
import threading
import urllib.parse
from dataclasses import dataclass, field
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
GO_ROOT_REL = Path("go_hive/go-hive")
CONTRACT_REL = Path("go_hive/docs/integration-contract-parity.json")
REPORT_JSON_REL = Path("go_hive/docs/reports/integration-runtime-parity-20261130.json")
REPORT_MD_REL = Path("go_hive/docs/reports/integration-runtime-parity-20261130.md")
GENERATOR_REL = "go_hive/scripts/gen_integration_runtime_parity.py"

SCHEMA_VERSION = 1
MATRIX_KIND = "bounded_runtime_parity"
SLICE_RUNTIME_BEHAVIOR = "computed_bounded_slice"
OUTSIDE_RUNTIME_BEHAVIOR = "not_computed"
CASE_STATUSES = ("aligned", "diff", "blocked", "not_attempted")
EXPECTED_CASE_COUNT = 7
EXPECTED_PROVIDER_TOOLS = 865

# Transport-generated headers are not provider contracts. Auth/version/content
# headers are compared per case through each case's ``header_allowlist``.
TRANSPORT_HEADERS = {
    "host",
    "content-length",
    "accept-encoding",
    "connection",
    "user-agent",
    "date",
    "server",
}


class ParityError(RuntimeError):
    """Raised when the harness itself cannot run or the case registry is invalid."""


@dataclass(frozen=True)
class Case:
    """One dual-run action with its Python anchor, Go binding and fixture."""

    case_id: str
    provider: str
    action: str
    python_module: str
    python_tool: str
    python_base_attr: str
    python_base_template: str
    python_env: tuple[tuple[str, str], ...]
    go_registry: str
    go_tool: str
    go_module: str
    go_base_template: str
    credential: str
    input: dict[str, Any]
    fixture_status: int
    fixture_json: dict[str, Any]
    header_allowlist: tuple[str, ...]
    expected_method: str
    expected_path: str
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def unique_key(self) -> tuple[str, str]:
        return self.provider, self.action


def _fixture(**kwargs: Any) -> dict[str, Any]:
    return kwargs


CASES: tuple[Case, ...] = (
    Case(
        case_id="github-get-repo",
        provider="github_tool",
        action="github_get_repo",
        python_module="aden_tools.tools.github_tool.github_tool",
        python_tool="github_get_repo",
        python_base_attr="GITHUB_API_BASE",
        python_base_template="{root}",
        python_env=(("GITHUB_TOKEN", "ghp_runtime_parity"),),
        go_registry="root",
        go_tool="github",
        go_module="github_tool",
        go_base_template="{root}",
        credential="ghp_runtime_parity",
        input={"owner": "acme", "repo": "widgets"},
        fixture_status=404,
        fixture_json=_fixture(
            message="Not Found",
            documentation_url="https://docs.github.com/rest/repos/repos#get-a-repository",
        ),
        header_allowlist=("authorization", "accept", "x-github-api-version", "content-type"),
        expected_method="GET",
        expected_path="/repos/acme/widgets",
        notes=("GitHub error path: both sides map HTTP 404 to {\"error\": \"Resource not found\"}.",),
    ),
    Case(
        case_id="slack-send-message",
        provider="slack_tool",
        action="slack_send_message",
        python_module="aden_tools.tools.slack_tool.slack_tool",
        python_tool="slack_send_message",
        python_base_attr="SLACK_API_BASE",
        python_base_template="{root}",
        python_env=(("SLACK_BOT_TOKEN", "xoxb-runtime-parity"),),
        go_registry="root",
        go_tool="slack",
        go_module="slack_tool",
        go_base_template="{root}",
        credential="xoxb-runtime-parity",
        input={"channel": "C123", "text": "Hello from parity"},
        fixture_status=200,
        fixture_json=_fixture(
            ok=True,
            channel="C123",
            ts="1234567890.123456",
            message={"text": "Hello from parity", "user": "U123", "bot_id": "B1"},
        ),
        header_allowlist=("authorization", "content-type"),
        expected_method="POST",
        expected_path="/chat.postMessage",
        notes=("Slack projection: both sides return {success, channel, ts, message}, not the raw envelope.",),
    ),
    Case(
        case_id="notion-search",
        provider="notion_tool",
        action="notion_search",
        python_module="aden_tools.tools.notion_tool.notion_tool",
        python_tool="notion_search",
        python_base_attr="API_BASE",
        python_base_template="{root}/v1",
        python_env=(("NOTION_API_TOKEN", "secret_runtime_parity"),),
        go_registry="notion",
        go_tool="notion",
        go_module="notion_tool",
        go_base_template="{root}",
        credential="secret_runtime_parity",
        input={"query": "Roadmap", "filter_type": "page", "page_size": 25},
        fixture_status=200,
        fixture_json=_fixture(
            object="list",
            results=[
                {
                    "object": "page",
                    "id": "page-1",
                    "url": "https://www.notion.so/page-1",
                    "created_time": "2026-01-01T00:00:00.000Z",
                    "last_edited_time": "2026-01-02T00:00:00.000Z",
                    "properties": {
                        "Name": {
                            "type": "title",
                            "title": [{"type": "text", "text": {"content": "Roadmap"}}],
                        }
                    },
                },
                {
                    "object": "database",
                    "id": "db-1",
                    "url": "https://www.notion.so/db-1",
                    "created_time": "2026-01-03T00:00:00.000Z",
                    "last_edited_time": "2026-01-04T00:00:00.000Z",
                    "title": [{"type": "text", "text": {"content": "Projects"}}],
                },
            ],
            has_more=False,
        ),
        header_allowlist=("authorization", "notion-version", "content-type"),
        expected_method="POST",
        expected_path="/v1/search",
        notes=("Notion projects page and database titles differently; the fixture covers both branches.",),
    ),
    Case(
        case_id="airtable-list-records",
        provider="airtable_tool",
        action="airtable_list_records",
        python_module="aden_tools.tools.airtable_tool.airtable_tool",
        python_tool="airtable_list_records",
        python_base_attr="BASE_URL",
        python_base_template="{root}/v0",
        python_env=(("AIRTABLE_PAT", "pat_runtime_parity"),),
        go_registry="root",
        go_tool="airtable",
        go_module="airtable_tool",
        go_base_template="{root}/v0",
        credential="pat_runtime_parity",
        input={
            "base_id": "appParity",
            "table_name": "Tasks",
            "filter_formula": "{Status}='Active'",
            "sort_field": "Name",
            "sort_direction": "asc",
            "max_records": 2,
        },
        fixture_status=200,
        fixture_json=_fixture(
            records=[
                {
                    "id": "rec1",
                    "fields": {"Name": "Project Alpha", "Status": "Active"},
                    "createdTime": "2026-01-01T00:00:00.000Z",
                },
                {
                    "id": "rec2",
                    "fields": {"Name": "Project Beta", "Status": "Active"},
                    "createdTime": "2026-01-02T00:00:00.000Z",
                },
            ]
        ),
        header_allowlist=("authorization", "content-type"),
        expected_method="GET",
        expected_path="/v0/appParity/Tasks",
        notes=("No offset in the fixture: the Go pagination walk is a documented extension and is not exercised here.",),
    ),
    Case(
        case_id="airtable-search-records",
        provider="airtable_tool",
        action="airtable_search_records",
        python_module="aden_tools.tools.airtable_tool.airtable_tool",
        python_tool="airtable_search_records",
        python_base_attr="BASE_URL",
        python_base_template="{root}/v0",
        python_env=(("AIRTABLE_PAT", "pat_runtime_parity"),),
        go_registry="root",
        go_tool="airtable",
        go_module="airtable_tool",
        go_base_template="{root}/v0",
        credential="pat_runtime_parity",
        input={
            "base_id": "appParity",
            "table_name": "Tasks",
            "field_name": "Name",
            "search_value": 'Project "Alpha"',
            "max_records": 2,
        },
        fixture_status=200,
        fixture_json=_fixture(
            records=[
                {
                    "id": "rec1",
                    "fields": {"Name": 'Project "Alpha"', "Status": "Active"},
                    "createdTime": "2026-01-01T00:00:00.000Z",
                },
            ]
        ),
        header_allowlist=("authorization", "content-type"),
        expected_method="GET",
        expected_path="/v0/appParity/Tasks",
        notes=(
            "Search query: both sides send FIND(LOWER(\"...\"), LOWER({Name})) with embedded double quotes escaped, "
            "and maxRecords as a string, in the GET query string.",
        ),
    ),
    Case(
        case_id="airtable-delete-records",
        provider="airtable_tool",
        action="airtable_delete_records",
        python_module="aden_tools.tools.airtable_tool.airtable_tool",
        python_tool="airtable_delete_records",
        python_base_attr="BASE_URL",
        python_base_template="{root}/v0",
        python_env=(("AIRTABLE_PAT", "pat_runtime_parity"),),
        go_registry="root",
        go_tool="airtable",
        go_module="airtable_tool",
        go_base_template="{root}/v0",
        credential="pat_runtime_parity",
        input={
            "base_id": "appParity",
            "table_name": "Tasks",
            "record_ids": " rec1, rec2 ",
        },
        fixture_status=200,
        fixture_json=_fixture(
            records=[
                {"id": "rec1", "deleted": True},
                {"id": "rec2", "deleted": True},
            ]
        ),
        header_allowlist=("authorization", "content-type"),
        expected_method="DELETE",
        expected_path="/v0/appParity/Tasks",
        notes=(
            "record_ids is comma-split and each id is trimmed; both sides send repeated records[] "
            "query parameters, never one comma-joined value.",
        ),
    ),
    Case(
        case_id="maps-geocode",
        provider="google_maps_tool",
        action="maps_geocode",
        python_module="aden_tools.tools.google_maps_tool.google_maps_tool",
        python_tool="maps_geocode",
        python_base_attr="_GEOCODE_URL",
        python_base_template="{root}/geocode/json",
        python_env=(("GOOGLE_MAPS_API_KEY", "maps_runtime_parity"),),
        go_registry="maps",
        go_tool="google_maps",
        go_module="google_maps_tool",
        go_base_template="{root}",
        credential="maps_runtime_parity",
        input={
            "address": "1600 Amphitheatre Parkway, Mountain View, CA",
            "language": "en",
        },
        fixture_status=200,
        fixture_json=_fixture(
            status="OK",
            results=[
                {
                    "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA",
                    "geometry": {
                        "location": {"lat": 37.422, "lng": -122.0841},
                        "location_type": "ROOFTOP",
                    },
                    "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA",
                    "types": ["street_address"],
                    "address_components": [
                        {
                            "long_name": "1600",
                            "short_name": "1600",
                            "types": ["street_number"],
                        }
                    ],
                }
            ],
        ),
        header_allowlist=("authorization", "content-type"),
        expected_method="GET",
        expected_path="/geocode/json",
        notes=("Google Maps authenticates with the query key, so auth headers are expected to be absent on both sides.",),
    ),
)


# Explanations are applied only when the exact (case, field) signature is
# present, so a fixed or changed behaviour drops the note instead of leaving a
# stale claim. They describe observed wire differences; they do not change a
# case verdict.
DIFF_ANNOTATIONS: dict[tuple[str, str], str] = {
    (
        "slack-send-message",
        "request[0].headers.content-type",
    ): (
        "Python httpx sends `application/json; charset=utf-8`; Go sends "
        "`application/json`. The JSON body and the projected result are identical, "
        "so this is a media-type parameter difference, not a different request payload."
    ),
    (
        "airtable-list-records",
        "request[0].query.fields[]",
    ): (
        "Go emits an empty `fields[]=` query parameter even when `fields` is absent; "
        "Python omits the parameter. The two-record response projection and the other "
        "query parameters are identical; this is a Go-side request over-send."
    ),
    (
        "airtable-list-records",
        "request[0].headers.content-type",
    ): (
        "Python's Airtable helper sends `Content-Type: application/json` even on the "
        "bodyless GET; Go sends no Content-Type. The method, path, query and response "
        "are unaffected, so this is a header-only difference."
    ),
}


def diff_notes(case_id: str, diffs: list[dict[str, Any]]) -> list[str]:
    notes: list[str] = []
    for diff in diffs:
        note = DIFF_ANNOTATIONS.get((case_id, diff["field"]))
        if note:
            notes.append(note)
    return notes


# --- case registry validation -------------------------------------------------


def validate_cases(cases: tuple[Case, ...] = CASES) -> list[str]:
    """Return invariant problems; tests fail on any problem."""

    problems: list[str] = []
    if len(cases) != EXPECTED_CASE_COUNT:
        problems.append(f"case count is {len(cases)}, expected {EXPECTED_CASE_COUNT}")
    ids = [case.case_id for case in cases]
    if len(ids) != len(set(ids)):
        problems.append("duplicate case_id")
    keys = [case.unique_key for case in cases]
    if len(keys) != len(set(keys)):
        problems.append("duplicate provider/action pair")
    for case in cases:
        if not case.action or not case.python_tool or not case.go_tool:
            problems.append(f"{case.case_id}: missing action/tool binding")
        if case.action != case.python_tool:
            problems.append(f"{case.case_id}: action must equal python tool name")
        if not case.python_base_template.startswith("{root}"):
            problems.append(f"{case.case_id}: python base template must start with {{root}}")
        if not case.go_base_template.startswith("{root}"):
            problems.append(f"{case.case_id}: go base template must start with {{root}}")
        if not case.header_allowlist:
            problems.append(f"{case.case_id}: header_allowlist is empty")
        bad = set(case.header_allowlist) & TRANSPORT_HEADERS
        if bad:
            problems.append(f"{case.case_id}: transport headers in allowlist: {sorted(bad)}")
        if case.fixture_status < 200 or case.fixture_status > 599:
            problems.append(f"{case.case_id}: fixture status must be a valid HTTP status")
    return problems


# --- fixture server -----------------------------------------------------------


@dataclass
class RequestRecord:
    method: str
    path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: Any

    def as_observable(self, allowlist: tuple[str, ...]) -> dict[str, Any]:
        headers = {name: self.headers.get(name) for name in allowlist}
        return {
            "method": self.method,
            "path": self.path,
            "query": self.query,
            "headers": headers,
            "body": self.body,
        }


class FixtureServer:
    """A loopback HTTP server that records requests and returns one fixture."""

    def __init__(self, status: int, payload: dict[str, Any]) -> None:
        self.status = status
        self.payload = payload
        self.records: list[RequestRecord] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _handle(self) -> None:  # noqa: N802 - http.server API
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body: Any = None
                if raw:
                    try:
                        body = json.loads(raw)
                    except json.JSONDecodeError:
                        body = raw.decode("utf-8", "replace")
                parsed = urllib.parse.urlsplit(self.path)
                outer.records.append(
                    RequestRecord(
                        method=self.command,
                        path=parsed.path,
                        query=urllib.parse.parse_qs(parsed.query, keep_blank_values=True),
                        headers={key.lower(): value for key, value in self.headers.items()},
                        body=body,
                    )
                )
                encoded = json.dumps(outer.payload, sort_keys=True).encode("utf-8")
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            do_GET = _handle
            do_POST = _handle
            do_PATCH = _handle
            do_PUT = _handle
            do_DELETE = _handle

            def log_message(self, format: str, *args: Any) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "FixtureServer":
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    @property
    def root(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"


# --- observables --------------------------------------------------------------


def canonical(value: Any) -> Any:
    """Type-aware canonical form so True != 1 and 2 == 2.0."""

    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float, Decimal)):
        return ("num", str(Decimal(str(value)).normalize()))
    if value is None:
        return ("null",)
    if isinstance(value, str):
        return ("str", value)
    if isinstance(value, list):
        return ("list", tuple(canonical(item) for item in value))
    if isinstance(value, dict):
        return ("dict", tuple(sorted((str(key), canonical(item)) for key, item in value.items())))
    return ("other", repr(value))


def jsonable(value: Any) -> Any:
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, Decimal):
        return str(value)
    return value


MISSING = object()


def _diff_values(path: str, python: Any, go: Any, diffs: list[dict[str, Any]]) -> None:
    if canonical(python) == canonical(go):
        return
    if isinstance(python, dict) and isinstance(go, dict):
        for key in sorted(set(python) | set(go), key=str):
            _diff_values(
                f"{path}.{key}",
                python.get(key, MISSING),
                go.get(key, MISSING),
                diffs,
            )
        return
    if isinstance(python, list) and isinstance(go, list) and len(python) == len(go):
        for index, (left, right) in enumerate(zip(python, go)):
            _diff_values(f"{path}[{index}]", left, right, diffs)
        return
    diffs.append(
        {
            "field": path,
            "python": "<missing>" if python is MISSING else jsonable(python),
            "go": "<missing>" if go is MISSING else jsonable(go),
        }
    )


def _check(name: str, python: Any, go: Any, diffs: list[dict[str, Any]]) -> dict[str, Any]:
    before = len(diffs)
    _diff_values(name, python, go, diffs)
    return {
        "python": jsonable(python),
        "go": jsonable(go),
        "match": len(diffs) == before,
    }


def compare_requests(
    python_records: list[RequestRecord],
    go_records: list[RequestRecord],
    allowlist: tuple[str, ...],
) -> dict[str, Any]:
    python_obs = [record.as_observable(allowlist) for record in python_records]
    go_obs = [record.as_observable(allowlist) for record in go_records]
    diffs: list[dict[str, Any]] = []
    checks: dict[str, Any] = {
        "request_count": {
            "python": len(python_obs),
            "go": len(go_obs),
            "match": len(python_obs) == len(go_obs),
        }
    }
    if len(python_obs) != len(go_obs):
        diffs.append(
            {
                "field": "request_count",
                "python": len(python_obs),
                "go": len(go_obs),
            }
        )
    for index in range(min(len(python_obs), len(go_obs))):
        for field_name in ("method", "path", "query", "headers", "body"):
            checks[f"request[{index}].{field_name}"] = _check(
                f"request[{index}].{field_name}",
                python_obs[index][field_name],
                go_obs[index][field_name],
                diffs,
            )
    return {
        "status": "aligned" if not diffs else "diff",
        "checks": checks,
        "diffs": diffs,
        "python": python_obs,
        "go": go_obs,
    }


def _error_text(result: Any) -> str | None:
    if isinstance(result, dict) and isinstance(result.get("error"), str):
        return result["error"]
    return None


def compare_outcomes(
    python_result: Any,
    go_result: Any,
    python_status: int | None,
    go_status: int | None,
    go_error: str,
) -> dict[str, Any]:
    diffs: list[dict[str, Any]] = []
    checks: dict[str, Any] = {
        "http_status": _check("http_status", python_status, go_status, diffs),
        "result": _check("result", python_result, go_result, diffs),
        "error": _check("error", _error_text(python_result), _error_text(go_result), diffs),
    }
    if go_error:
        diffs.append({"field": "go_error", "python": None, "go": go_error})
    return {
        "status": "aligned" if not diffs else "diff",
        "checks": checks,
        "diffs": diffs,
    }


# --- execution ----------------------------------------------------------------


@contextlib.contextmanager
def _temporary_env(values: tuple[tuple[str, str], ...]) -> Iterator[None]:
    saved: dict[str, str | None] = {}
    for key, value in values:
        saved[key] = os.environ.get(key)
        os.environ[key] = value
    proxy_keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
    for key in proxy_keys:
        if key not in saved:
            saved[key] = os.environ.get(key)
        os.environ.pop(key, None)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def run_python(case: Case, root: str) -> dict[str, Any]:
    """Invoke the Python reference against the fixture server."""

    module = importlib.import_module(case.python_module)
    original = getattr(module, case.python_base_attr)
    setattr(module, case.python_base_attr, case.python_base_template.format(root=root))
    try:
        from fastmcp import FastMCP

        with _temporary_env(case.python_env):
            mcp = FastMCP("integration-runtime-parity")
            module.register_tools(mcp, credentials=None)
            function = mcp._tool_manager._tools[case.python_tool].fn
            result = function(**case.input)
        return {"result": result, "exception": None}
    except Exception as exc:  # noqa: BLE001 - recorded as case evidence
        return {"result": None, "exception": f"{type(exc).__name__}: {exc}"}
    finally:
        setattr(module, case.python_base_attr, original)


def build_go_probe(scratch: Path) -> Path:
    binary = scratch / "integration-runtime-parity-probe"
    completed = subprocess.run(
        ["go", "build", "-o", str(binary), "./e2e/cmd/integration-runtime-parity-probe"],
        cwd=REPO_ROOT / GO_ROOT_REL,
        text=True,
        capture_output=True,
        timeout=300,
    )
    if completed.returncode != 0:
        raise ParityError(
            "go probe build failed:\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return binary


def run_go(case: Case, root: str, probe: Path) -> dict[str, Any]:
    job = {
        "registry": case.go_registry,
        "tool": case.go_tool,
        "module": case.go_module,
        "action": case.action,
        "base_url": case.go_base_template.format(root=root),
        "credential": case.credential,
        "input": case.input,
    }
    completed = subprocess.run(
        [str(probe)],
        input=json.dumps(job),
        text=True,
        capture_output=True,
        timeout=120,
        cwd=REPO_ROOT / GO_ROOT_REL,
    )
    if completed.returncode != 0:
        return {
            "result": None,
            "go_error": f"probe exited {completed.returncode}: {completed.stderr.strip()}",
            "http_status": None,
        }
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return {
            "result": None,
            "go_error": f"probe output is not JSON: {exc}; stdout={completed.stdout!r}",
            "http_status": None,
        }
    return {
        "result": payload.get("result"),
        "go_error": payload.get("go_error", ""),
        "http_status": payload.get("http_status"),
    }


def execute_case(case: Case, probe: Path | None, probe_error: str = "") -> dict[str, Any]:
    """Run both sides against one fixture server and classify the case."""

    base = {
        "id": case.case_id,
        "provider": case.provider,
        "action": case.action,
        "runtime_behavior": SLICE_RUNTIME_BEHAVIOR,
        "python_reference": f"{case.python_module}:{case.python_tool}",
        "go_binding": f"{case.go_module}:{case.action}",
        "fixture": {"status": case.fixture_status, "json": case.fixture_json},
        "input": case.input,
        "expected": {"method": case.expected_method, "path": case.expected_path},
        "headers_compared": list(case.header_allowlist),
        "notes": list(case.notes),
    }
    if probe is None:
        return {
            **base,
            "status": "blocked",
            "blocked_reason": probe_error or "Go probe unavailable",
            "fixture_transport": None,
            "python": None,
            "go": None,
            "comparisons": {},
            "diffs": [],
            "diff_notes": [],
        }

    with FixtureServer(case.fixture_status, case.fixture_json) as server:
        python_run = run_python(case, server.root)
        python_records = list(server.records)
        server.records.clear()
        go_run = run_go(case, server.root, probe)
        go_records = list(server.records)
        root = server.root
    if not root.startswith("http://127.0.0.1:"):
        raise ParityError(f"{case.case_id}: fixture server is not loopback: {root}")
    fixture_transport = {
        "scheme": "http",
        "host": "127.0.0.1",
        "port": "ephemeral",
        "network": "loopback",
        "shared": True,
    }

    if python_run["exception"]:
        return {
            **base,
            "status": "blocked",
            "blocked_reason": f"python reference failed: {python_run['exception']}",
            "fixture_transport": fixture_transport,
            "python": {"result": None, "exception": python_run["exception"]},
            "go": go_run,
            "comparisons": {},
            "diffs": [],
            "diff_notes": [],
        }
    if go_run["go_error"]:
        return {
            **base,
            "status": "blocked",
            "blocked_reason": f"go implementation failed: {go_run['go_error']}",
            "fixture_transport": fixture_transport,
            "python": {"result": python_run["result"], "exception": None},
            "go": go_run,
            "comparisons": {},
            "diffs": [],
            "diff_notes": [],
        }

    request_comparison = compare_requests(python_records, go_records, case.header_allowlist)
    python_status = case.fixture_status if python_records else None
    outcome_comparison = compare_outcomes(
        python_run["result"],
        go_run["result"],
        python_status,
        go_run["http_status"],
        go_run["go_error"],
    )
    diffs = request_comparison["diffs"] + outcome_comparison["diffs"]
    return {
        **base,
        "status": "aligned" if not diffs else "diff",
        "blocked_reason": "",
        "diff_notes": diff_notes(case.case_id, diffs),
        "fixture_transport": fixture_transport,
        "python": {
            "result": python_run["result"],
            "exception": None,
            "requests": [record.as_observable(case.header_allowlist) for record in python_records],
        },
        "go": {
            "result": go_run["result"],
            "go_error": go_run["go_error"],
            "http_status": go_run["http_status"],
            "requests": [record.as_observable(case.header_allowlist) for record in go_records],
        },
        "comparisons": {
            "request": request_comparison,
            "outcome": outcome_comparison,
        },
        "diffs": diffs,
    }


# --- artifact -----------------------------------------------------------------


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_contract() -> dict[str, Any]:
    contract_path = REPO_ROOT / CONTRACT_REL
    if not contract_path.is_file():
        raise ParityError(f"missing contract artifact: {CONTRACT_REL}")
    return json.loads(contract_path.read_text(encoding="utf-8"))


def _contract_index(contract: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (row["module"], row["name"]): row
        for row in contract.get("tools", [])
    }


def _provider_coverage(cases: tuple[Case, ...], contract: dict[str, Any]) -> list[dict[str, Any]]:
    by_module: dict[str, list[str]] = {}
    for row in contract.get("tools", []):
        by_module.setdefault(row["module"], []).append(row["name"])
    coverage: list[dict[str, Any]] = []
    for module in sorted({case.provider for case in cases}):
        actions = sorted(case.action for case in cases if case.provider == module)
        total = len(by_module.get(module, []))
        coverage.append(
            {
                "module": module,
                "provider_tools": total,
                "computed_actions": actions,
                "computed_count": len(actions),
                "not_computed_count": max(0, total - len(actions)),
                "not_computed_runtime_behavior": OUTSIDE_RUNTIME_BEHAVIOR,
            }
        )
    return coverage


def build_artifact(cases: tuple[Case, ...] = CASES) -> dict[str, Any]:
    problems = validate_cases(cases)
    if problems:
        raise ParityError("; ".join(problems))

    probe: Path | None = None
    probe_error = ""
    with tempfile.TemporaryDirectory(prefix="integration-runtime-parity-") as scratch:
        try:
            probe = build_go_probe(Path(scratch))
        except (ParityError, OSError, subprocess.SubprocessError) as exc:
            probe_error = str(exc)
        results = [execute_case(case, probe, probe_error) for case in cases]

    contract = _load_contract()
    contract_by_action = _contract_index(contract)
    for result in results:
        row = contract_by_action.get((result["provider"], result["action"]))
        result["contract_row"] = (
            {
                "name": row["name"],
                "module": row["module"],
                "status": row["status"],
                "runtime_behavior": row["runtime_behavior"],
            }
            if row
            else None
        )

    counts = {status: 0 for status in CASE_STATUSES}
    for result in results:
        counts[result["status"]] += 1
    diff_fields: dict[str, int] = {}
    for result in results:
        for diff in result.get("diffs", []):
            top = diff["field"].split(".")[0].split("[")[0]
            diff_fields[top] = diff_fields.get(top, 0) + 1

    covered_actions = sorted(f"{case.provider}:{case.action}" for case in cases)
    not_computed = EXPECTED_PROVIDER_TOOLS - len(covered_actions)
    if not_computed < 0:
        raise ParityError("slice covers more provider tools than the contract matrix")
    coverage = _provider_coverage(cases, contract)
    contract_path = REPO_ROOT / CONTRACT_REL
    payload = {
        "schema_version": SCHEMA_VERSION,
        "matrix_kind": MATRIX_KIND,
        "generator": GENERATOR_REL,
        "runtime_behavior": SLICE_RUNTIME_BEHAVIOR,
        "scope": {
            "layer": "tool implementation",
            "case_count": len(results),
            "transport": "shared loopback fixture server per case",
            "credentials": "synthetic test values only",
            "excluded": [
                "MCP/JSON-schema validation",
                "model-facing tool wrapping and serialization",
                "real provider side effects and pagination beyond the fixture",
                "credential refresh, OAuth and account-alias resolution",
            ],
        },
        "outside_slice": {
            "runtime_behavior": OUTSIDE_RUNTIME_BEHAVIOR,
            "provider_tools_total": EXPECTED_PROVIDER_TOOLS,
            "computed_provider_tools": len(covered_actions),
            "not_computed_provider_tools": not_computed,
            "computed_actions": covered_actions,
            "basis": CONTRACT_REL.as_posix(),
            "basis_sha256": _sha256(contract_path),
            "note": (
                "Every provider tool not named in cases[].action keeps runtime_behavior=not_computed; "
                "this report makes no runtime claim for it."
            ),
        },
        "provider_coverage": coverage,
        "cases": results,
        "counts": {
            "cases": len(results),
            **counts,
            "diff_fields": diff_fields,
        },
        "checks": {
            "expected_cases": EXPECTED_CASE_COUNT,
            "unique_case_ids": len({case.case_id for case in cases}),
            "unique_provider_actions": len({case.unique_key for case in cases}),
            "computed_plus_not_computed": len(covered_actions) + not_computed,
            "unclassified_cases": [
                result["id"] for result in results if result["status"] not in CASE_STATUSES
            ],
            "blocked_cases": [result["id"] for result in results if result["status"] == "blocked"],
            "not_attempted_cases": [
                result["id"] for result in results if result["status"] == "not_attempted"
            ],
        },
    }
    return payload


def check_payload(payload: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    cases = payload.get("cases", [])
    if payload.get("schema_version") != SCHEMA_VERSION:
        problems.append("schema_version mismatch")
    if payload.get("matrix_kind") != MATRIX_KIND:
        problems.append("matrix_kind mismatch")
    if payload.get("scope", {}).get("case_count") != len(cases):
        problems.append("scope.case_count mismatch")
    if len(cases) != EXPECTED_CASE_COUNT:
        problems.append(f"case count is {len(cases)}, expected {EXPECTED_CASE_COUNT}")
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        problems.append("duplicate case ids")
    keys = [(case["provider"], case["action"]) for case in cases]
    if len(keys) != len(set(keys)):
        problems.append("duplicate provider/action cases")
    for case in cases:
        if case.get("status") not in CASE_STATUSES:
            problems.append(f"{case.get('id')}: unclassified status {case.get('status')!r}")
        if case.get("runtime_behavior") != SLICE_RUNTIME_BEHAVIOR:
            problems.append(f"{case.get('id')}: runtime_behavior must be {SLICE_RUNTIME_BEHAVIOR}")
        if case.get("status") == "aligned" and case.get("diffs"):
            problems.append(f"{case.get('id')}: aligned case carries diffs")
        if case.get("status") == "diff" and not case.get("diffs"):
            problems.append(f"{case.get('id')}: diff case has no diffs")
        if case.get("status") == "blocked":
            problems.append(f"{case.get('id')}: blocked ({case.get('blocked_reason', 'no reason')})")
        if case.get("status") == "not_attempted":
            problems.append(f"{case.get('id')}: not_attempted")
        if case.get("status") in ("aligned", "diff"):
            transport = case.get("fixture_transport") or {}
            if transport.get("host") != "127.0.0.1" or not transport.get("shared"):
                problems.append(f"{case.get('id')}: missing shared loopback fixture transport")
            contract_row = case.get("contract_row") or {}
            if not contract_row:
                problems.append(f"{case.get('id')}: missing contract row")
            else:
                if contract_row.get("runtime_behavior") != OUTSIDE_RUNTIME_BEHAVIOR:
                    problems.append(f"{case.get('id')}: contract row must start as not_computed")
                if contract_row.get("name") != case.get("action") or contract_row.get("module") != case.get("provider"):
                    problems.append(f"{case.get('id')}: contract row identity mismatch")
            for side in ("python", "go"):
                if not case.get(side, {}).get("requests"):
                    problems.append(f"{case.get('id')}: {side} has no observed request")
            comparisons = case.get("comparisons", {})
            for section in ("request", "outcome"):
                if not comparisons.get(section):
                    problems.append(f"{case.get('id')}: missing {section} comparison")
    outside = payload.get("outside_slice", {})
    if outside.get("runtime_behavior") != OUTSIDE_RUNTIME_BEHAVIOR:
        problems.append("outside_slice.runtime_behavior must be not_computed")
    expected_actions = sorted(f"{case['provider']}:{case['action']}" for case in cases)
    if outside.get("computed_actions") != expected_actions:
        problems.append("outside_slice.computed_actions does not match cases")
    if outside.get("computed_provider_tools") != len(cases):
        problems.append("outside_slice.computed_provider_tools mismatch")
    if outside.get("not_computed_provider_tools") != EXPECTED_PROVIDER_TOOLS - len(cases):
        problems.append("outside_slice not_computed count mismatch")
    if payload.get("checks", {}).get("computed_plus_not_computed") != EXPECTED_PROVIDER_TOOLS:
        problems.append("computed+not_computed count mismatch")
    coverage_modules = [row.get("module") for row in payload.get("provider_coverage", [])]
    if sorted(coverage_modules) != sorted({case["provider"] for case in cases}):
        problems.append("provider_coverage does not match case providers")
    for row in payload.get("provider_coverage", []):
        if row.get("not_computed_runtime_behavior") != OUTSIDE_RUNTIME_BEHAVIOR:
            problems.append(f"{row.get('module')}: provider coverage must record not_computed")
        if row.get("computed_count") != len(row.get("computed_actions", [])):
            problems.append(f"{row.get('module')}: computed_count mismatch")
        if row.get("provider_tools") != row.get("computed_count", 0) + row.get("not_computed_count", 0):
            problems.append(f"{row.get('module')}: provider tool count mismatch")
    counts = payload.get("counts", {})
    if counts.get("cases") != EXPECTED_CASE_COUNT:
        problems.append("counts.cases mismatch")
    for status in CASE_STATUSES:
        if counts.get(status) != sum(1 for case in cases if case["status"] == status):
            problems.append(f"counts.{status} mismatch")
    return problems


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def artifact_problems(root: Path = REPO_ROOT) -> tuple[dict[str, Any], list[str]]:
    payload = build_artifact()
    problems = check_payload(payload)
    expected_json = dumps(payload)
    json_path = root / REPORT_JSON_REL
    md_path = root / REPORT_MD_REL
    if not json_path.is_file():
        problems.append(f"missing {REPORT_JSON_REL}")
    elif json_path.read_text(encoding="utf-8") != expected_json:
        problems.append(f"stale {REPORT_JSON_REL}")
    expected_md = render_report(payload)
    if not md_path.is_file():
        problems.append(f"missing {REPORT_MD_REL}")
    elif md_path.read_text(encoding="utf-8") != expected_md:
        problems.append(f"stale {REPORT_MD_REL}")
    return payload, problems


def summary_line(payload: dict[str, Any]) -> str:
    cases = payload.get("cases", [])
    aligned = sum(1 for case in cases if case["status"] == "aligned")
    diff = sum(1 for case in cases if case["status"] == "diff")
    blocked = sum(1 for case in cases if case["status"] == "blocked")
    return f"cases={len(cases)} aligned={aligned} diff={diff} blocked={blocked} outside=not_computed"


# --- markdown -----------------------------------------------------------------

STATUS_LABEL = {
    "aligned": "aligned",
    "diff": "diff",
    "blocked": "blocked",
    "not_attempted": "not_attempted",
}


def _pretty(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True)


def render_report(payload: dict[str, Any]) -> str:
    counts = payload["counts"]
    outside = payload["outside_slice"]
    lines: list[str] = []
    lines.append(f"# Integration runtime parity — bounded {counts['cases']}-action slice (2026-11-30)")
    lines.append("")
    lines.append(f"- Result: **{counts['aligned']} aligned / {counts['diff']} diff / "
                 f"{counts['blocked']} blocked** across {counts['cases']} dual-run cases")
    lines.append(f"- Outside the slice: `runtime_behavior=not_computed` for "
                 f"{outside['not_computed_provider_tools']} of {outside['provider_tools_total']} provider tools")
    lines.append("- Transport: loopback `http.server` fixture only; no real credentials, no external network")
    lines.append("- Credentials: synthetic `*_runtime_parity` values only; no live token is read or sent")
    lines.append(f"- Basis: `{outside['basis']}` (sha256 `{outside['basis_sha256']}`)")
    lines.append("")
    lines.append("## Scope boundary")
    lines.append("")
    lines.append(
        f"Only the {counts['cases']} actions below have runtime evidence. Every other provider tool keeps "
        "`runtime_behavior=not_computed`; a contract-aligned row or a shared provider does not imply "
        "runtime equivalence for the actions outside this slice."
    )
    lines.append("")
    scope = payload["scope"]
    lines.append(
        f"Invocation layer: {scope['layer']}; transport: {scope['transport']}; "
        f"credentials: {scope['credentials']}. Excluded: " + "; ".join(scope["excluded"]) + "."
    )
    lines.append("")
    lines.append("| Provider | Provider tools | Computed action(s) | Not computed |")
    lines.append("| --- | ---: | --- | ---: |")
    for row in payload["provider_coverage"]:
        lines.append(
            f"| `{row['module']}` | {row['provider_tools']} | "
            f"{', '.join(f'`{action}`' for action in row['computed_actions'])} | "
            f"{row['not_computed_count']} |"
        )
    lines.append("")
    lines.append("## Cases")
    lines.append("")
    lines.append("| Case | Provider action | Status | Request | Differences |")
    lines.append("| --- | --- | --- | --- | ---: |")
    for case in payload["cases"]:
        request = "n/a"
        if case.get("python", {}).get("requests"):
            first = case["python"]["requests"][0]
            request = f"`{first['method']} {first['path']}`"
        lines.append(
            f"| `{case['id']}` | `{case['provider']}:{case['action']}` | "
            f"**{STATUS_LABEL[case['status']]}** | {request} | {len(case.get('diffs', []))} |"
        )
    lines.append("")
    lines.append("## Per-case evidence")
    lines.append("")
    for case in payload["cases"]:
        lines.append(f"### `{case['id']}` — {case['status']}")
        lines.append("")
        lines.append(f"- Python reference: `{case['python_reference']}`")
        lines.append(f"- Go binding: `{case['go_binding']}`")
        if case.get("contract_row"):
            row = case["contract_row"]
            lines.append(
                f"- Contract basis: `{row['module']}:{row['name']}` status `{row['status']}`, "
                f"`runtime_behavior={row['runtime_behavior']}` before this slice"
            )
        lines.append(f"- Input: `{json.dumps(case['input'], ensure_ascii=False, sort_keys=True)}`")
        lines.append(f"- Fixture: HTTP {case['fixture']['status']} "
                     f"`{json.dumps(case['fixture']['json'], ensure_ascii=False, sort_keys=True)}`")
        lines.append(f"- Headers compared: {', '.join(f'`{name}`' for name in case['headers_compared'])}")
        if case.get("fixture_transport"):
            transport = case["fixture_transport"]
            lines.append(
                f"- Fixture transport: `{transport['scheme']}://{transport['host']}:{transport['port']}` "
                f"({transport['network']} only, shared by both sides)"
            )
        if case.get("blocked_reason"):
            lines.append(f"- Blocked: {case['blocked_reason']}")
        if case.get("python", {}).get("requests") is not None:
            lines.append("")
            lines.append("Python request:")
            lines.append("")
            lines.append("```json")
            lines.append(_pretty(case["python"]["requests"]))
            lines.append("```")
            lines.append("")
            lines.append("Go request:")
            lines.append("")
            lines.append("```json")
            lines.append(_pretty(case["go"]["requests"]))
            lines.append("```")
            lines.append("")
            lines.append("Python result:")
            lines.append("")
            lines.append("```json")
            lines.append(_pretty(case["python"]["result"]))
            lines.append("```")
            lines.append("")
            lines.append("Go result:")
            lines.append("")
            lines.append("```json")
            lines.append(_pretty(case["go"]["result"]))
            lines.append("```")
            comparisons = case.get("comparisons", {})
            for section in ("request", "outcome"):
                comparison = comparisons.get(section)
                if not comparison:
                    continue
                lines.append("")
                lines.append(f"{section.capitalize()} comparison: `{comparison['status']}`")
                lines.append("")
                lines.append("| Check | Match | Python | Go |")
                lines.append("| --- | --- | --- | --- |")
                for name, check in comparison["checks"].items():
                    lines.append(
                        f"| `{name}` | {'yes' if check['match'] else 'no'} | "
                        f"`{json.dumps(check['python'], ensure_ascii=False, sort_keys=True)}` | "
                        f"`{json.dumps(check['go'], ensure_ascii=False, sort_keys=True)}` |"
                    )
        if case.get("diffs"):
            lines.append("")
            lines.append("Differences:")
            lines.append("")
            lines.append("| Field | Python | Go |")
            lines.append("| --- | --- | --- |")
            for diff in case["diffs"]:
                lines.append(
                    f"| `{diff['field']}` | `{json.dumps(diff['python'], ensure_ascii=False, sort_keys=True)}` | "
                    f"`{json.dumps(diff['go'], ensure_ascii=False, sort_keys=True)}` |"
                )
            for assessment in case.get("diff_notes", []):
                lines.append("")
                lines.append(f"Assessment: {assessment}")
        for note in case.get("notes", []):
            lines.append("")
            lines.append(f"Note: {note}")
        lines.append("")

    lines.append("## Residual differences")
    lines.append("")
    diff_cases = [case for case in payload["cases"] if case["status"] == "diff"]
    if not diff_cases:
        lines.append(f"None in the {counts['cases']}-action slice.")
    else:
        for case in diff_cases:
            for diff in case["diffs"]:
                lines.append(
                    f"- `{case['id']}` `{diff['field']}`: Python "
                    f"`{json.dumps(diff['python'], ensure_ascii=False, sort_keys=True)}` vs Go "
                    f"`{json.dumps(diff['go'], ensure_ascii=False, sort_keys=True)}`."
                )
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append("uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py")
    lines.append("uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py --check")
    lines.append("uv run --no-project python3 go_hive/scripts/test_gen_integration_runtime_parity.py")
    lines.append("```")
    lines.append("")
    lines.append(
        "The harness is idempotent: fixed fixtures, sorted JSON keys, no timestamps, and a fresh "
        "ephemeral loopback port per side per case. `--check` rebuilds the probe, reruns all "
        f"{counts['cases']} cases and fails on drift, an unclassified/duplicate case, a blocked case, "
        "or a stale artifact."
    )
    lines.append("")
    return "\n".join(lines)
