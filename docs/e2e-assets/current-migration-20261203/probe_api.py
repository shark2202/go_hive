#!/usr/bin/env python3
"""Read-only API smoke probe for a current HIVE_HOME migration run.

Records status, body size, body SHA-256 and non-secret shape/count summaries.
Response bodies are never persisted: credential-bearing endpoints are reduced
to counts and ids before this script writes its artifact.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def http_get(base: str, path: str, timeout: float) -> tuple[int, str, bytes]:
    request = urllib.request.Request(base + path, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", ""), exc.read()


def body_json(body: bytes) -> object:
    return json.loads(body.decode("utf-8"))


def shape(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [len(value), shape(value[0]) if value else None]
    return type(value).__name__


def home_facts(root: Path) -> dict:
    queens_dir = root / "queens"
    queen_dirs = sorted(p.name for p in queens_dir.iterdir() if p.is_dir()) if queens_dir.is_dir() else []
    profile_queens = sorted(p.parent.name for p in queens_dir.glob("*/profile.yaml")) if queens_dir.is_dir() else []
    queen_session_dirs = sum(
        1 for queen in queen_dirs if (queens_dir / queen / "sessions").is_dir()
        for _ in (queens_dir / queen / "sessions").iterdir()
    )
    colonies_dir = root / "colonies"
    colony_entries = sorted(p.name for p in colonies_dir.iterdir()) if colonies_dir.is_dir() else []
    visible_colonies = [name for name in colony_entries if not name.startswith(".")]
    misc_sessions = sorted((root / "_misc").glob("session_*"))
    index_path = root / "credentials" / "metadata" / "index.json"
    credential_count = 0
    index_version = None
    if index_path.is_file():
        index = json.loads(index_path.read_text(encoding="utf-8"))
        index_version = index.get("version")
        credentials = index.get("credentials")
        if isinstance(credentials, dict):
            credential_count = len(credentials)
        elif isinstance(credentials, list):
            credential_count = len(credentials)

    tracker_path = colonies_dir / ".migrations" / "tracker" / "tracker.db"
    tracker: dict = {"path": "colonies/.migrations/tracker/tracker.db", "exists": tracker_path.is_file()}
    if tracker_path.is_file():
        connection = sqlite3.connect(f"file:{tracker_path}?mode=ro", uri=True)
        try:
            tracker["user_version"] = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = [row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            tracker["tables"] = {
                table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                for table in tables
            }
        finally:
            connection.close()

    marker = colonies_dir / ".migrations" / "colony_sessions_v1"
    return {
        "root": str(root),
        "queen_dirs": queen_dirs,
        "queen_profile_count": len(profile_queens),
        "queen_session_dirs": queen_session_dirs,
        "colony_entries": colony_entries,
        "visible_colonies": visible_colonies,
        "misc_session_dirs": len(misc_sessions),
        "credentials_metadata_version": index_version,
        "credentials_count": credential_count,
        "credential_key_present": (root / "secrets" / "credential_key").is_file(),
        "configuration_json_present": (root / "configuration.json").is_file(),
        "markers": {
            ".migrated-v2": (root / ".migrated-v2").is_file(),
            ".migrated-v3": (root / ".migrated-v3").is_file(),
            "colony_sessions_v1": marker.is_file(),
        },
        "tracker": tracker,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18931")
    parser.add_argument("--home", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()

    home = Path(args.home).resolve()
    facts = home_facts(home)
    expected_queens = sorted(facts["queen_dirs"])
    expected_colonies = len(facts["visible_colonies"])
    expected_credentials = facts["credentials_count"]

    checks: list[dict] = []

    def record(check_id: str, path: str, ok: bool, summary: object,
               status: int, content_type: str, body: bytes, detail: str = "") -> None:
        checks.append({
            "id": check_id,
            "path": path,
            "status": status,
            "content_type": content_type,
            "bytes": len(body),
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "ok": bool(ok),
            "summary": summary,
            "detail": detail,
        })

    def call(check_id: str, path: str, predicate) -> object | None:
        status, content_type, body = http_get(args.base, path, args.timeout)
        data = None
        error = ""
        if status == 200:
            try:
                data = body_json(body)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                error = f"non-JSON body: {exc}"
        ok = status == 200 and not error
        summary: object = shape(data) if data is not None else error
        if ok:
            ok, summary, detail = predicate(data, summary, facts)
        else:
            detail = error or f"HTTP {status}"
        record(check_id, path, ok, summary, status, content_type, body, detail)
        return data

    def health(data, summary, _facts):
        ok = data.get("status") == "ok" and data.get("sessions") == 0
        return ok, {"status": data.get("status"), "sessions": data.get("sessions")}, "health status ok, sessions=0"

    call("health", "/api/health", health)

    def startup(data, summary, _facts):
        return bool(data.get("ready")), {"ready": data.get("ready"), "stage": data.get("stage")}, "startup ready"

    call("startup_status", "/api/startup-status", startup)

    def queen_profiles(data, summary, _facts):
        queens = data.get("queens") or []
        ids = sorted(str(q.get("id")) for q in queens)
        ok = ids == expected_queens
        return ok, {"count": len(ids), "ids": ids}, f"expected {len(expected_queens)} home queen profiles"

    call("queen_profiles", "/api/queen/profiles", queen_profiles)

    def queen_removed(data, summary, _facts):
        queens = data.get("queens") or []
        return len(queens) == 0, {"count": len(queens)}, "no removed queens"

    call("queen_removed", "/api/queen/removed", queen_removed)

    def nonempty_object(data, summary, _facts):
        return isinstance(data, dict) and bool(data), summary, "JSON object"

    for check_id, path in [
        ("queen_profile", "/api/queen/queen_technology/profile"),
        ("queen_persona", "/api/queen/queen_technology/persona"),
        ("queen_soul", "/api/queen/queen_technology/soul"),
        ("queen_llm", "/api/queen/queen_technology/llm"),
        ("queen_skills", "/api/queen/queen_technology/skills"),
        ("queen_tools", "/api/queen/queen_technology/tools"),
    ]:
        call(check_id, path, nonempty_object)

    def queen_overview(data, summary, _facts):
        sessions = data.get("sessions") or {}
        ok = sessions.get("count") == facts["queen_session_dirs"]
        return ok, {"queen_id": data.get("queen_id"), "sessions_count": sessions.get("count")}, "queen session count matches home"

    call("queen_overview", "/api/queen/queen_technology/overview", queen_overview)

    def discover(data, summary, _facts):
        total = sum(len(v) for v in data.values()) if isinstance(data, dict) else -1
        ok = isinstance(data, dict) and total == expected_colonies
        return ok, {"categories": shape(data), "entries": total}, f"expected {expected_colonies} visible colonies"

    call("discover", "/api/discover", discover)

    def colony_tools_index(data, summary, _facts):
        colonies = data.get("colonies") or []
        return len(colonies) == expected_colonies, {"count": len(colonies)}, f"expected {expected_colonies} visible colonies"

    call("colonies_tools_index", "/api/colonies/tools-index", colony_tools_index)

    def colony_sessions(data, summary, _facts):
        sessions = data.get("sessions") or []
        return len(sessions) == 0, {"count": len(sessions)}, "no colony sessions in home"

    call("colony_sessions", "/api/colonies/.migrations/sessions", colony_sessions)

    def colony_active(data, summary, _facts):
        return data.get("session") is None, {"session": data.get("session")}, "no active colony session"

    call("colony_active_session", "/api/colonies/.migrations/active-session", colony_active)

    def colony_tables(data, summary, _facts):
        tables = data.get("tables") or []
        return isinstance(tables, list), {"tables": len(tables)}, "colony data surface readable"

    call("colony_data_tables", "/api/colonies/.migrations/data/tables", colony_tables)

    def live_sessions(data, summary, _facts):
        sessions = data.get("sessions") or []
        return len(sessions) == 0, {"count": len(sessions)}, "no live sessions at startup"

    call("sessions_live", "/api/sessions", live_sessions)

    def history_sessions(data, summary, _facts):
        sessions = data.get("sessions") or []
        ok = len(sessions) == facts["queen_session_dirs"]
        return ok, {"count": len(sessions)}, f"expected {facts['queen_session_dirs']} cold queen sessions"

    call("sessions_history", "/api/sessions/history", history_sessions)

    for check_id, path in [
        ("config_llm", "/api/config/llm"),
        ("config_models", "/api/config/models"),
        ("config_profile", "/api/config/profile"),
        ("config_features", "/api/config/features"),
        ("config_memory", "/api/config/memory"),
        ("config_sentinel", "/api/config/sentinel"),
        ("config_rate_limits", "/api/config/rate-limits"),
        ("config_provider_library", "/api/config/provider-library"),
        ("config_external_skills", "/api/config/external-skills"),
        ("config_llm_sections", "/api/config/llm-sections"),
    ]:
        call(check_id, path, nonempty_object if check_id != "config_sentinel" else
             (lambda data, summary, _facts: (isinstance(data, dict), summary, "JSON object")))

    def credentials(data, summary, _facts):
        values = data.get("credentials") or []
        unreadable = data.get("unreadable_credentials") or []
        ok = len(values) == expected_credentials and len(unreadable) == 0
        ids = []
        for item in values:
            if isinstance(item, dict):
                ids.append(item.get("credential_id") or item.get("id") or item.get("name"))
        return ok, {"count": len(values), "unreadable": len(unreadable), "ids": ids}, \
            f"expected {expected_credentials} credentials from metadata index"

    call("credentials", "/api/credentials", credentials)

    def credential_specs(data, summary, _facts):
        specs = data.get("specs") or []
        return len(specs) > 0, {"specs": len(specs), "has_aden_key": data.get("has_aden_key")}, "credential spec catalog readable"

    call("credential_specs", "/api/credentials/specs", credential_specs)

    def oauth_status(data, summary, _facts):
        return isinstance(data, dict), {"keys": sorted(data)}, "oauth status readable"

    call("credential_oauth_status", "/api/credentials/oauth-status", oauth_status)

    def skills(data, summary, _facts):
        values = data.get("skills") or []
        queens = data.get("queens") or []
        ok = len(values) > 0 and sorted(str(q.get("id")) for q in queens) == expected_queens
        return ok, {"skills": len(values), "queens": len(queens), "colonies": len(data.get("colonies") or [])}, \
            "skill catalog and queen scopes readable"

    call("skills", "/api/skills", skills)

    def skill_scopes(data, summary, _facts):
        queens = data.get("queens") or []
        ok = sorted(str(q.get("id")) for q in queens) == expected_queens
        return ok, {"queens": len(queens), "colonies": len(data.get("colonies") or [])}, "skill scopes match home queens"

    call("skill_scopes", "/api/skills/scopes", skill_scopes)

    for check_id, path in [
        ("models_overview", "/api/models/overview"),
        ("mcp_servers", "/api/mcp/servers"),
        ("memories", "/api/memories"),
        ("memories_retired", "/api/memories/retired"),
        ("prompts", "/api/prompts"),
        ("channels", "/api/channels"),
        ("health_resources", "/api/health/resources"),
        ("janitor_report", "/api/maintenance/janitor/report"),
    ]:
        call(check_id, path, nonempty_object if check_id not in
             ("health_resources", "janitor_report") else
             (lambda data, summary, _facts: (isinstance(data, dict), summary, "JSON object")))

    failures = [check for check in checks if not check["ok"]]
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base_url": args.base,
        "home": facts,
        "checks": checks,
        "totals": {"checks": len(checks), "passed": len(checks) - len(failures), "failed": len(failures)},
        "failures": [{"id": check["id"], "path": check["path"], "status": check["status"],
                      "detail": check["detail"], "summary": check["summary"]} for check in failures],
        "verdict": "pass" if not failures else "fail",
    }
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], **result["totals"],
                      "home": {k: facts[k] for k in ("queen_profile_count", "queen_session_dirs",
                                                     "visible_colonies", "credentials_count")}},
                     sort_keys=True))
    return 0 if result["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
