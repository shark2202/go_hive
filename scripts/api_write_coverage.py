#!/usr/bin/env python3
"""Contract-route classification for the bounded API write/state matrix.

The write matrix only probes routes a throwaway ``HIVE_HOME`` can exercise
without touching the network, the host desktop, real credentials, or another
person's data.  That is a deliberate subset: this module makes the subset
explicit against the frozen contract (``go_hive/contracts/api-routes.json``).

Every non-GET route receives exactly one classification:

* ``probed`` — the matrix measured it on both servers; ``probes`` lists the
  result names.
* ``not_probed`` — one precise reason code, never a hand-wave.  The reason
  codes are:

  ``network``        needs an external service (provider key check, Telegram,
                     Slack, CRM/global-DB backend, Aden resync).
  ``llm``            spends a model turn or needs model output.
  ``runtime``        depends on live worker/queen runtime state that a fresh
                     home cannot create deterministically.
  ``setup``          needs a fixture this matrix does not create (a loaded
                     colony, a pending soul proposal, an authorized
                     Claude-Code queen conversation, a pending skill install).
  ``host_side_effect`` opens a Finder/browser window or otherwise mutates the
                     host desktop outside ``HIVE_HOME``.
  ``destructive``    deletes/cleans state beyond the disposable home or
                     purges user data instead of a reversible soft delete.
  ``process_spawn``  starts a subprocess (MCP health check) rather than
                     writing bounded state.

A route can be probed by the matrix and still fail its comparison; that is a
registered gap, not a PASS.  Classification is about coverage, parity is about
the result.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = REPO_ROOT / "go_hive" / "contracts" / "api-routes.json"


class CoverageError(RuntimeError):
    pass


# Routes this matrix measures on both sides.  Keep this in lockstep with
# api_write_matrix.py: a key here that never reaches both servers fails the run
# instead of silently inflating coverage.
PROBED_ROUTES: frozenset[str] = frozenset(
    {
        "DELETE /api/agents",
        "PATCH /api/agents/metadata",
        "POST /api/browser/contexts/close",
        "POST /api/colonies/import",
        "PUT /api/colonies/import/chunk/{}",
        "POST /api/colonies/import/finalize/{}",
        "POST /api/colonies/import/init",
        "DELETE /api/colonies/import/{}",
        "DELETE /api/colonies/{}",
        "PATCH /api/colonies/{}/data/tables/{}/rows",
        "POST /api/colonies/{}/rename",
        "POST /api/colonies/{}/scaffold",
        "POST /api/colonies/{}/worker_profiles",
        "DELETE /api/colonies/{}/worker_profiles/{}",
        "PUT /api/colony/{}/notifications",
        "PATCH /api/colony/{}/tools",
        "PUT /api/config/external-skills",
        "PUT /api/config/features",
        "PUT /api/config/llm",
        "PUT /api/config/llm-sections",
        "PUT /api/config/memory",
        "PUT /api/config/profile",
        "POST /api/config/profile/avatar",
        "PUT /api/config/provider-library",
        "POST /api/config/provider-library/apply",
        "PUT /api/config/rate-limits",
        "PUT /api/config/sentinel",
        "POST /api/credentials",
        "POST /api/credentials/local",
        "DELETE /api/credentials/local/{}/{}",
        "DELETE /api/credentials/{}",
        "POST /api/mcp/servers",
        "DELETE /api/mcp/servers/{}",
        "POST /api/mcp/servers/{}/disable",
        "POST /api/mcp/servers/{}/enable",
        "POST /api/mcp/servers/{}/mode",
        "DELETE /api/memories/file",
        "POST /api/memories/file",
        "PUT /api/memories/file",
        "POST /api/memories/restore",
        "PUT /api/models/endpoints/{}",
        "DELETE /api/models/endpoints/{}",
        "DELETE /api/models/slots/{}",
        "POST /api/prompts",
        "PATCH /api/prompts/{}",
        "DELETE /api/prompts/{}",
        "POST /api/queen/create",
        "POST /api/queen/initialize-preferences",
        "POST /api/queen/{}/avatar",
        "DELETE /api/queen/{}/avatar",
        "PUT /api/queen/{}/llm",
        "PUT /api/queen/{}/persona",
        "PATCH /api/queen/{}/profile",
        "POST /api/queen/{}/remove",
        "POST /api/queen/{}/restore",
        "POST /api/queen/{}/skills",
        "PATCH /api/queen/{}/skills/{}",
        "PUT /api/queen/{}/skills/{}/body",
        "POST /api/queen/{}/skills/{}/rename",
        "DELETE /api/queen/{}/skills/{}",
        "POST /api/queen/{}/skills/reload",
        "PATCH /api/queen/{}/tools",
        "DELETE /api/queen/{}/tools",
        "POST /api/sessions",
        "DELETE /api/sessions/history/{}",
        "DELETE /api/sessions/{}",
        "POST /api/sessions/{}/dismiss-colony-pivot",
        "POST /api/sessions/{}/fork",
        "POST /api/sessions/{}/mark-colony-spawned",
        "POST /api/sessions/{}/presence",
        "POST /api/sessions/{}/record-message",
        "POST /api/sessions/{}/report-bundle",
        "POST /api/sessions/{}/tasks/clear-completed",
        "POST /api/sessions/{}/tasks/unarchive",
        "PATCH /api/sessions/{}/title",
        "POST /api/sessions/{}/triggers",
        "PATCH /api/sessions/{}/triggers/{}",
        "POST /api/sessions/{}/triggers/{}/activate",
        "POST /api/sessions/{}/triggers/{}/deactivate",
        "POST /api/sessions/{}/upload-attachment",
        "POST /api/skills/upload",
    }
)


# One precise reason for every non-GET route the matrix does not probe.
NOT_PROBED_REASONS: dict[str, tuple[str, str]] = {
    "POST /api/browser/tab/reveal": (
        "host_side_effect",
        "Reveals/focuses a host browser tab through the desktop bridge; the effect is outside the disposable HIVE_HOME and would disturb the operator's browser.",
    ),
    "POST /api/colonies/{}/reveal": (
        "host_side_effect",
        "Runs the platform file manager (`open` on macOS) on a host path; opening a Finder window is a desktop side effect, not bounded API state.",
    ),
    "POST /api/colony/{}/notifications/test": (
        "network",
        "Sends a live Telegram/Slack test notification through the sentinel channel; requires real bot credentials and an external service.",
    ),
    "POST /api/credentials/check-agent": (
        "setup",
        "Loads an agent's credential nodes and health-checks them (`verify=true` by default); needs a real agent path with credentials and performs provider HTTP calls.",
    ),
    "POST /api/credentials/resync": (
        "network",
        "Re-syncs OAuth credentials from the Aden backend; needs ADEN_API_KEY and network access.",
    ),
    "POST /api/credentials/validate-key": (
        "network",
        "Validates a provider key against the provider's HTTP endpoint; explicitly a network health check.",
    ),
    "POST /api/crm/changed": (
        "network",
        "Proxies the team CRM backend (`/v1/...`); the CRM store lives behind the cloud service, not in HIVE_HOME.",
    ),
    "POST /api/crm/claim": (
        "network",
        "Proxies the team CRM backend; claim/release semantics are server-side team state.",
    ),
    "POST /api/crm/grid/{}": (
        "network",
        "Proxies a CRM grid create to the cloud CRM backend.",
    ),
    "POST /api/crm/grid/{}/group-counts": (
        "network",
        "Proxies a CRM group-count query to the cloud CRM backend.",
    ),
    "POST /api/crm/grid/{}/query": (
        "network",
        "Proxies a CRM grid query to the cloud CRM backend.",
    ),
    "DELETE /api/crm/grid/{}/{}": (
        "network",
        "Proxies a CRM record delete to the cloud CRM backend.",
    ),
    "PATCH /api/crm/grid/{}/{}": (
        "network",
        "Proxies a CRM record update to the cloud CRM backend.",
    ),
    "POST /api/crm/grid/{}/{}/stage": (
        "network",
        "Proxies a CRM stage move to the cloud CRM backend.",
    ),
    "POST /api/crm/release": (
        "network",
        "Proxies the team CRM backend; release semantics are server-side team state.",
    ),
    "POST /api/global/data/tables/{}/group-counts": (
        "network",
        "Queries the shared global database service, which is external to both disposable homes.",
    ),
    "POST /api/global/data/tables/{}/query": (
        "network",
        "Queries the shared global database service, which is external to both disposable homes.",
    ),
    "DELETE /api/global/data/tables/{}/rows": (
        "network",
        "Deletes a row in the shared global database service, which is external to both disposable homes.",
    ),
    "PATCH /api/global/data/tables/{}/rows": (
        "network",
        "Updates a row in the shared global database service, which is external to both disposable homes.",
    ),
    "POST /api/global/data/tables/{}/rows": (
        "network",
        "Inserts a row in the shared global database service, which is external to both disposable homes.",
    ),
    "POST /api/maintenance/janitor/run": (
        "destructive",
        "Runs the janitor over HIVE_HOME, retiring stale sessions/artifacts; it is a cleanup action whose timing-dependent deletions would race the matrix's own fixtures.",
    ),
    "POST /api/mcp/servers/{}/health": (
        "process_spawn",
        "Health-checks an MCP server by spawning its subprocess and speaking MCP to it; not a bounded config write.",
    ),
    "POST /api/messages/classify": (
        "llm",
        "Classifies a message with the configured model; spends an LLM turn and needs model output.",
    ),
    "POST /api/messages/classify-colony": (
        "llm",
        "Classifies a colony message with the configured model; spends an LLM turn and needs model output.",
    ),
    "PUT /api/models/slots/{}": (
        "network",
        "Catalog slots validate the provider key over HTTP; endpoint slots list the endpoint's models over HTTP. Both need a reachable provider.",
    ),
    "POST /api/queen-mail/letters": (
        "setup",
        "Requires an authorized Claude-Code queen conversation reference (`from` + mail token) and delivers inter-queen mail; a fresh home has no such conversation.",
    ),
    "POST /api/queen/{}/session": (
        "runtime",
        "Gets or creates a persistent queen session, booting the queen runtime and its MCP servers; session creation is already covered by POST /api/sessions.",
    ),
    "POST /api/queen/{}/session/new": (
        "runtime",
        "Creates and boots a new queen session (queen runtime + MCP tools); a fresh home would spend a model turn.",
    ),
    "POST /api/queen/{}/session/select": (
        "runtime",
        "Selects a persisted queen session and boots it; depends on queen-session state the matrix does not create.",
    ),
    "PUT /api/queen/{}/soul": (
        "setup",
        "A fresh queen has no soul configuration (`enabled:false`); there is no API route that creates one, and writing sections without the config is not a valid write path.",
    ),
    "POST /api/queen/{}/soul/proposals/{}/decide": (
        "setup",
        "Requires a pending soul proposal produced by reflection; a fresh queen has neither a soul config nor a proposal.",
    ),
    "POST /api/queen/{}/soul/proposals/{}/probe": (
        "setup",
        "Requires a pending soul proposal plus probe questions; neither exists on a fresh queen.",
    ),
    "POST /api/queen/{}/soul/reflect": (
        "llm",
        "Runs soul reflection with the queen's model in a background task; spends an LLM turn and writes a proposal.",
    ),
    "POST /api/queen/{}/soul/rollback": (
        "setup",
        "Requires a soul config with a recorded version; a fresh queen reports `no soul`.",
    ),
    "POST /api/sentinel/slack/validate": (
        "network",
        "Calls Slack's API to validate a bot/app token.",
    ),
    "POST /api/sentinel/telegram/detect-chat": (
        "network",
        "Calls the Telegram API to discover chat ids.",
    ),
    "POST /api/sentinel/telegram/validate": (
        "network",
        "Calls the Telegram API to validate a bot token.",
    ),
    "POST /api/sessions/{}/cancel-queen": (
        "runtime",
        "Cancels the queen's in-flight turn and cascades to live workers; its `workers` object mirrors runtime worker state (empty vs detailed) and is not stable contract data.",
    ),
    "POST /api/sessions/{}/chat": (
        "llm",
        "Sends a chat turn to the queen and waits for model output; the read harness already covers the streaming surface without spending a turn here.",
    ),
    "DELETE /api/sessions/{}/colony": (
        "setup",
        "Requires a colony loaded into the session; a fresh queen DM session returns `No colony loaded` and there is no destructive unload to compare without that fixture.",
    ),
    "POST /api/sessions/{}/colony": (
        "setup",
        "Loads a colony into the session and boots its worker runtime; needs a colony fixture and is a runtime lifecycle action.",
    ),
    "POST /api/sessions/{}/colony/resolve_missed": (
        "setup",
        "Requires a loaded colony with missed triggers; a fresh session returns 409 `Colony not loaded`.",
    ),
    "POST /api/sessions/{}/compact-and-fork": (
        "llm",
        "Compacts the conversation with the model before forking; spends an LLM turn.",
    ),
    "POST /api/sessions/{}/credential-form": (
        "setup",
        "Submits a secure credential form for a parked queen turn; needs a correlation id from a live `credentials(collect)` request.",
    ),
    "POST /api/sessions/{}/queen-context": (
        "llm",
        "Queues an external event for the queen's next iteration; delivering it to a live queen can trigger a model turn, and a dead queen is revived first.",
    ),
    "POST /api/sessions/{}/reveal": (
        "host_side_effect",
        "Opens the session folder in the platform file manager; a host desktop action outside HIVE_HOME.",
    ),
    "POST /api/sessions/{}/skill-installs/{}": (
        "setup",
        "Decides a pending skill-install request by id; a fresh home has no pending request.",
    ),
    "POST /api/sessions/{}/triggers/{}/run": (
        "llm",
        "Fires a trigger immediately, which starts a queen turn and spends model tokens.",
    ),
    "POST /api/sessions/{}/workers/stop-all": (
        "runtime",
        "Stops every live worker in the session; there are no live workers in a fresh home, and the response mirrors runtime state.",
    ),
    "POST /api/sessions/{}/workers/{}/stop": (
        "runtime",
        "Stops one live worker by id; the id only exists after a worker was spawned by a queen turn.",
    ),
}


def normalize_route(route: str) -> str:
    """Path shape used by the contract: every parameter becomes ``{}``."""
    path = (route or "").split("?", 1)[0]
    return re.sub(r"\{[^}]+\}", "{}", path)


def load_non_get_routes(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or CONTRACT_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    routes = data.get("python", {}).get("routes", [])
    out: list[dict[str, Any]] = []
    for route in routes:
        method = str(route.get("method") or "").upper()
        if method == "GET":
            continue
        shape = str(route.get("path_shape") or normalize_route(str(route.get("path") or "")))
        if not shape:
            continue
        out.append(
            {
                "method": method,
                "path": str(route.get("path") or shape),
                "shape": shape,
                "handler": str(route.get("handler") or ""),
            }
        )
    return out


def build_route_coverage(results: Iterable[Any], path: Path | None = None) -> list[dict[str, Any]]:
    """Classify every non-GET contract route, validating the probed set.

    ``results`` are ``api_parity.EndpointResult`` objects from the write matrix.
    Both statuses must be non-zero for a probe to count as measured.
    """
    probed: dict[str, list[str]] = {}
    for result in results:
        method = str(getattr(result, "method", "")).upper()
        if method in ("GET", "HEAD"):
            continue
        if int(getattr(result, "py_status", 0) or 0) <= 0 or int(getattr(result, "go_status", 0) or 0) <= 0:
            continue
        key = f"{method} {normalize_route(str(getattr(result, 'route', '') or getattr(result, 'path', '')))}"
        probed.setdefault(key, []).append(str(getattr(result, "name", "")))

    contract = load_non_get_routes(path)
    contract_keys = {f"{route['method']} {route['shape']}" for route in contract}
    unknown_probed = sorted(set(PROBED_ROUTES) - contract_keys)
    if unknown_probed:
        raise CoverageError(f"probed routes absent from contract: {unknown_probed}")
    missing_probes = sorted(set(PROBED_ROUTES) - set(probed))
    if missing_probes:
        raise CoverageError(f"declared probed but never measured on both sides: {missing_probes}")
    stray_probes = sorted(set(probed) - contract_keys)
    if stray_probes:
        raise CoverageError(f"matrix probes not present in the non-GET contract: {stray_probes}")
    declared = PROBED_ROUTES | set(NOT_PROBED_REASONS)
    missing_reasons = sorted(contract_keys - declared)
    if missing_reasons:
        raise CoverageError(f"non-GET routes without a classification: {missing_reasons}")
    overlap = sorted(PROBED_ROUTES & set(NOT_PROBED_REASONS))
    if overlap:
        raise CoverageError(f"routes both probed and classified not-probed: {overlap}")

    rows: list[dict[str, Any]] = []
    for route in contract:
        key = f"{route['method']} {route['shape']}"
        row = dict(route)
        row["key"] = key
        if key in PROBED_ROUTES:
            row.update(
                {
                    "coverage": "probed",
                    "reason_code": "probed",
                    "reason": "Measured against both servers by this matrix; see probes.",
                    "probes": sorted(set(probed.get(key, []))),
                }
            )
        else:
            code, reason = NOT_PROBED_REASONS[key]
            row.update({"coverage": "not_probed", "reason_code": code, "reason": reason, "probes": []})
        rows.append(row)
    rows.sort(key=lambda row: (row["shape"], row["method"]))
    return rows


def summarize_coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    codes = Counter(row["reason_code"] for row in rows if row["coverage"] != "probed")
    probed = [row for row in rows if row["coverage"] == "probed"]
    return {
        "contract_non_get": len(rows),
        "probed": len(probed),
        "not_probed": len(rows) - len(probed),
        "probed_methods": dict(Counter(row["method"] for row in probed)),
        "not_probed_reason_counts": dict(sorted(codes.items())),
        "probed_routes": [row["key"] for row in probed],
        "not_probed_routes": [row["key"] for row in rows if row["coverage"] != "probed"],
    }
