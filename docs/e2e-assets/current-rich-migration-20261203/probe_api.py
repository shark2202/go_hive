#!/usr/bin/env python3
"""Read-only API acceptance probe for a rich current-format HIVE_HOME.

Every request is GET. The artifact records status, byte length, body SHA-256
and non-secret counts/ids/shapes; response bodies are never written. Credential
endpoints are reduced to ids/key names — the probe never stores a secret value.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_TASK_SESSIONS = "queens"


def http_get(base: str, path: str, timeout: float) -> tuple[int, str, bytes]:
    request = urllib.request.Request(base + path, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", ""), exc.read()


def shape(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [len(value), shape(value[0]) if value else None]
    return type(value).__name__


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default


def session_ids(queens_dir: Path) -> list[str]:
    ids = []
    if not queens_dir.is_dir():
        return ids
    for queen in sorted(p for p in queens_dir.iterdir() if p.is_dir()):
        sessions = queen / "sessions"
        if not sessions.is_dir():
            continue
        for entry in sorted(p for p in sessions.iterdir() if p.is_dir()):
            ids.append(entry.name)
    return ids


def session_ids_by_meta(queens_dir: Path, *, skip_colony_fork: bool) -> list[str]:
    out = []
    if not queens_dir.is_dir():
        return out
    for queen in sorted(p for p in queens_dir.iterdir() if p.is_dir()):
        sessions = queen / "sessions"
        if not sessions.is_dir():
            continue
        for entry in sorted(p for p in sessions.iterdir() if p.is_dir()):
            meta = read_json(entry / "meta.json", {}) or {}
            if skip_colony_fork and meta.get("colony_fork"):
                continue
            out.append(entry.name)
    return out


def tasks_subjects(path: Path) -> list[str]:
    doc = read_json(path, {}) or {}
    tasks = doc.get("tasks") if isinstance(doc, dict) else None
    if not isinstance(tasks, list):
        return []
    return [str(task.get("subject")) for task in tasks if isinstance(task, dict)]


def sqlite_connect_readonly(path: Path):
    """Open SQLite without write side effects.

    WAL-mode databases without a -shm sidecar refuse `mode=ro`; `immutable=1`
    reads the checkpointed file. The fixture's tracker DBs are checkpointed and
    have no WAL sidecar, so this is the accurate snapshot for comparison.
    """
    last_error = None
    for uri in (f"file:{path}?mode=ro", f"file:{path}?mode=ro&immutable=1"):
        try:
            connection = sqlite3.connect(uri, uri=True)
            connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
            return connection
        except sqlite3.Error as exc:
            last_error = exc
    raise last_error


def home_facts(root: Path) -> dict:
    queens_dir = root / "queens"
    queen_ids = sorted(p.name for p in queens_dir.iterdir() if p.is_dir()) if queens_dir.is_dir() else []
    profile_queens = sorted(
        p.parent.name for p in queens_dir.glob("*/profile.yaml")
    ) if queens_dir.is_dir() else []

    root_history = session_ids_by_meta(queens_dir, skip_colony_fork=True)
    root_sessions_all = session_ids(queens_dir)

    colonies_dir = root / "colonies"
    colony_entries = sorted(p.name for p in colonies_dir.iterdir()) if colonies_dir.is_dir() else []
    visible_colonies = [name for name in colony_entries if not name.startswith(".")]

    colony_sessions = {}
    colony_worker_profiles = {}
    for colony in visible_colonies:
        colony_dir = colonies_dir / colony
        colony_sessions[colony] = session_ids_by_meta(colony_dir / "queens", skip_colony_fork=False)
        metadata = read_json(colony_dir / "metadata.json", {}) or {}
        profiles = metadata.get("worker_profiles") if isinstance(metadata, dict) else None
        names = []
        if isinstance(profiles, list):
            names = sorted(str(p.get("name")) for p in profiles if isinstance(p, dict))
        if not names and (colony_dir / "worker.json").is_file():
            names = ["default"]  # API synthesizes the default worker profile
        colony_worker_profiles[colony] = names

    index_path = root / "credentials" / "metadata" / "index.json"
    credential_ids = []
    index_version = None
    if index_path.is_file():
        index = read_json(index_path, {}) or {}
        index_version = index.get("version")
        raw = index.get("credentials")
        if isinstance(raw, dict):
            credential_ids = sorted(raw)
        elif isinstance(raw, list):
            credential_ids = sorted(str(item.get("id") or item.get("credential_id")) for item in raw)

    memories = []
    memories_dir = root / "memories"
    if memories_dir.is_dir():
        memories = sorted(
            str(path.relative_to(memories_dir))
            for path in memories_dir.rglob("*.md")
            if path.is_file()
        )

    prompts = read_json(root / "custom_prompts.json", []) or []
    prompt_titles = sorted(str(p.get("title")) for p in prompts if isinstance(p, dict))

    tracker_tables = {}
    tracker_path = colonies_dir / "alpha" / "tracker" / "tracker.db"
    if tracker_path.is_file():
        connection = sqlite_connect_readonly(tracker_path)
        try:
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE '_tracker_%' ORDER BY name"
            ):
                tracker_tables[row[0]] = connection.execute(
                    f'SELECT COUNT(*) FROM "{row[0]}"'
                ).fetchone()[0]
        finally:
            connection.close()

    return {
        "root": str(root),
        "queen_ids": queen_ids,
        "queen_profile_count": len(profile_queens),
        "root_history_sessions": root_history,
        "root_all_sessions": root_sessions_all,
        "visible_colonies": visible_colonies,
        "colony_sessions": colony_sessions,
        "colony_worker_profiles": colony_worker_profiles,
        "credential_ids": credential_ids,
        "credentials_metadata_version": index_version,
        "memories": memories,
        "prompt_titles": prompt_titles,
        "tracker_tables": tracker_tables,
        "tracker_changes_rows": (
            sqlite_connect_readonly(tracker_path)
            .execute("SELECT COUNT(*) FROM _tracker_changes")
            .fetchone()[0]
            if tracker_path.is_file() else 0
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18941")
    parser.add_argument("--home", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    home = Path(args.home).resolve()
    facts = home_facts(home)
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
                data = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                error = f"non-JSON body: {exc}"
        ok = status == 200 and not error
        summary: object = shape(data) if data is not None else error
        if ok:
            result = predicate(data, summary, facts)
            if isinstance(result, tuple) and len(result) == 3:
                ok, summary, detail = result
            else:
                ok, summary, detail = bool(result), summary, ""
        else:
            detail = error or f"HTTP {status}"
        record(check_id, path, ok, summary, status, content_type, body, detail)
        return data

    def expect(condition: bool, summary: object, detail: str):
        return bool(condition), summary, detail

    call("health", "/api/health", lambda d, s, f: expect(
        d.get("status") == "ok" and d.get("sessions") == 0,
        {"status": d.get("status"), "sessions": d.get("sessions")},
        "health ok; no live sessions at startup",
    ))
    call("startup_status", "/api/startup-status", lambda d, s, f: expect(
        bool(d.get("ready")), {"ready": d.get("ready"), "stage": d.get("stage")}, "startup ready",
    ))

    def queen_profiles(d, s, f):
        ids = sorted(str(q.get("id")) for q in (d.get("queens") or []))
        return expect(ids == f["queen_ids"], {"count": len(ids), "ids": ids},
                      f"expected {len(f['queen_ids'])} home queen profiles")

    call("queen_profiles", "/api/queen/profiles", queen_profiles)
    call("queen_removed", "/api/queen/removed", lambda d, s, f: expect(
        len(d.get("queens") or []) == 0, {"count": len(d.get("queens") or [])}, "no removed queens",
    ))

    for queen_id in facts["queen_ids"]:
        call(f"queen_profile:{queen_id}", f"/api/queen/{queen_id}/profile", lambda d, s, f: expect(
            isinstance(d, dict) and bool(d), {"keys": sorted(d)}, "profile JSON object",
        ))
        call(f"queen_overview:{queen_id}", f"/api/queen/{queen_id}/overview", lambda d, s, f, q=queen_id: expect(
            isinstance(d.get("sessions"), dict),
            {"queen_id": d.get("queen_id"), "sessions": d.get("sessions", {}).get("count")},
            "queen overview session count",
        ))

    for check_id, path in [
        ("queen_growth_persona", "/api/queen/queen_growth/persona"),
        ("queen_growth_soul", "/api/queen/queen_growth/soul"),
        ("queen_growth_llm", "/api/queen/queen_growth/llm"),
        ("queen_growth_skills", "/api/queen/queen_growth/skills"),
        ("queen_growth_tools", "/api/queen/queen_growth/tools"),
        ("queen_operations_persona", "/api/queen/queen_operations/persona"),
        ("queen_operations_soul", "/api/queen/queen_operations/soul"),
    ]:
        call(check_id, path, lambda d, s, f: expect(isinstance(d, dict) and bool(d), {"keys": sorted(d)},
                                                    "JSON object"))

    def discover(d, s, f):
        paths = [
            str(item.get("path") or "")
            for group in (d.values() if isinstance(d, dict) else [])
            for item in (group if isinstance(group, list) else [])
            if isinstance(item, dict)
        ]
        colonies = sorted(Path(path).name for path in paths)
        return expect(colonies == f["visible_colonies"],
                      {"count": len(paths), "colonies": colonies},
                      f"expected {len(f['visible_colonies'])} visible colonies")

    call("discover", "/api/discover", discover)

    for colony in facts["visible_colonies"]:
        expected = facts["colony_sessions"][colony]
        call(f"colony_sessions:{colony}", f"/api/colonies/{colony}/sessions",
             lambda d, s, f, exp=expected, col=colony: expect(
                 sorted(str(x.get("session_id")) for x in (d.get("sessions") or [])) == sorted(exp),
                 {"count": len(d.get("sessions") or []),
                  "ids": sorted(str(x.get("session_id")) for x in (d.get("sessions") or []))},
                 f"expected {len(exp)} {col} sessions",
             ))
        expected_profiles = facts["colony_worker_profiles"][colony]
        call(f"colony_worker_profiles:{colony}", f"/api/colonies/{colony}/worker_profiles",
             lambda d, s, f, exp=expected_profiles: expect(
                 sorted(str(x.get("name")) for x in (d.get("worker_profiles") or [])) == sorted(exp),
                 {"count": len(d.get("worker_profiles") or []),
                  "names": sorted(str(x.get("name")) for x in (d.get("worker_profiles") or []))},
                 f"expected {len(exp)} worker profiles",
             ))

    call("colony_alpha_active_session", "/api/colonies/alpha/active-session", lambda d, s, f: expect(
        isinstance(d.get("session"), dict) and d["session"].get("has_messages") is True,
        {"session_id": (d.get("session") or {}).get("session_id")}, "colony active session readable",
    ))

    def history(d, s, f):
        ids = sorted(str(x.get("session_id")) for x in (d.get("sessions") or []))
        return expect(ids == sorted(f["root_history_sessions"]),
                      {"count": len(ids), "ids": ids},
                      f"expected {len(f['root_history_sessions'])} cold root queen sessions")

    call("sessions_history", "/api/sessions/history", history)
    call("sessions_live", "/api/sessions", lambda d, s, f: expect(
        len(d.get("sessions") or []) == 0, {"count": len(d.get("sessions") or [])},
        "no live sessions at startup",
    ))

    dm = "session_20260201_000001_aaa11111"
    call("session_cold_detail", f"/api/sessions/{dm}", lambda d, s, f: expect(
        d.get("cold") is True and d.get("has_messages") is True,
        {"session_id": d.get("session_id"), "cold": d.get("cold"), "has_messages": d.get("has_messages")},
        "cold session detail",
    ))

    expected_tasks = tasks_subjects(
        home / "queens" / "queen_growth" / "sessions" / dm / "tasks.json"
    )
    call("session_tasks", f"/api/sessions/{dm}/tasks", lambda d, s, f: expect(
        [str(t.get("subject")) for t in (d.get("tasks") or [])] == expected_tasks,
        {"count": len(d.get("tasks") or []),
         "subjects": [t.get("subject") for t in (d.get("tasks") or [])]},
        "session task snapshot",
    ))

    ops = "session_20260201_000004_ddd44444"
    expected_ops_tasks = tasks_subjects(
        home / "queens" / "queen_operations" / "sessions" / ops / "tasks.json"
    )
    call("operations_tasks", f"/api/sessions/{ops}/tasks", lambda d, s, f: expect(
        [str(t.get("subject")) for t in (d.get("tasks") or [])] == expected_ops_tasks,
        {"count": len(d.get("tasks") or []), "subjects": [t.get("subject") for t in (d.get("tasks") or [])]},
        "operations session tasks",
    ))

    expected_worker_tasks = tasks_subjects(
        home / "colonies" / "alpha" / "workers" / "scout" / "tasks.json"
    )
    call("worker_tasks", "/api/sessions/scout/tasks", lambda d, s, f: expect(
        [str(t.get("subject")) for t in (d.get("tasks") or [])] == expected_worker_tasks,
        {"count": len(d.get("tasks") or []), "subjects": [t.get("subject") for t in (d.get("tasks") or [])]},
        "worker task snapshot",
    ))

    def data_tables(d, s, f):
        names = sorted(str(t.get("name")) for t in (d.get("tables") or []))
        counts = {str(t.get("name")): t.get("row_count") for t in (d.get("tables") or [])}
        return expect(names == sorted(f["tracker_tables"]) and
                      {k: v for k, v in counts.items() if k in f["tracker_tables"]} == f["tracker_tables"],
                      {"tables": names, "row_counts": counts},
                      "tracker table list and row counts match SQLite")

    call("colony_alpha_data_tables", "/api/colonies/alpha/data/tables", data_tables)
    call("colony_alpha_data_changes", "/api/colonies/alpha/data/changes", lambda d, s, f: expect(
        isinstance(d.get("tables"), dict), {"cursor": d.get("cursor"), "tables": sorted(d.get("tables") or {})},
        "tracker change feed readable",
    ))

    def lead_rows(d, s, f):
        rows = d.get("rows") or []
        names = [row.get("name") for row in rows]
        return expect(d.get("total") == 3 and "Acme" in names,
                      {"total": d.get("total"), "rows": len(rows), "names": names},
                      "tracker rows endpoint returns the 3 fixture leads")

    call("colony_alpha_leads_rows", "/api/colonies/alpha/data/tables/leads/rows", lead_rows)

    for check_id, path in [
        ("config_llm", "/api/config/llm"),
        ("config_models", "/api/config/models"),
        ("config_profile", "/api/config/profile"),
        ("config_features", "/api/config/features"),
        ("config_memory", "/api/config/memory"),
        ("config_rate_limits", "/api/config/rate-limits"),
        ("config_provider_library", "/api/config/provider-library"),
        ("config_external_skills", "/api/config/external-skills"),
        ("config_llm_sections", "/api/config/llm-sections"),
    ]:
        call(check_id, path, lambda d, s, f: expect(isinstance(d, dict) and bool(d), {"keys": sorted(d)},
                                                    "config JSON object"))
    call("config_sentinel", "/api/config/sentinel", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "sentinel config JSON object"))

    def credentials(d, s, f):
        values = d.get("credentials") or []
        ids = sorted(str(item.get("credential_id") or item.get("id") or item.get("name")) for item in values)
        unreadable = d.get("unreadable_credentials") or []
        secret_fields = [key for item in values if isinstance(item, dict) for key in item
                         if key in {"keys", "secret", "value", "access_token", "refresh_token", "api_key"}]
        return expect(ids == f["credential_ids"] and not unreadable and not secret_fields,
                      {"count": len(values), "ids": ids, "unreadable": len(unreadable),
                       "secret_fields": secret_fields},
                      f"expected {len(f['credential_ids'])} metadata-only credentials")

    call("credentials", "/api/credentials", credentials)
    call("credential_detail", "/api/credentials/demo_api_key", lambda d, s, f: expect(
        d.get("credential_id") == "demo_api_key" and "api_key" in (d.get("key_names") or [])
        and "keys" not in d,
        {"credential_id": d.get("credential_id"), "key_names": d.get("key_names")},
        "credential metadata; no secret material",
    ))
    call("credential_specs", "/api/credentials/specs", lambda d, s, f: expect(
        len(d.get("specs") or []) > 0, {"specs": len(d.get("specs") or []), "has_aden_key": d.get("has_aden_key")},
        "credential spec catalog",
    ))
    call("credential_oauth_status", "/api/credentials/oauth-status", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "oauth status JSON object",
    ))

    def skills(d, s, f):
        values = d.get("skills") or []
        queens = sorted(str(q.get("id")) for q in (d.get("queens") or []))
        return expect(len(values) > 0 and queens == f["queen_ids"],
                      {"skills": len(values), "queens": len(queens),
                       "colonies": len(d.get("colonies") or [])},
                      "skill catalog and queen scopes")

    call("skills", "/api/skills", skills)
    call("skill_scopes", "/api/skills/scopes", lambda d, s, f: expect(
        sorted(str(q.get("id")) for q in (d.get("queens") or [])) == f["queen_ids"],
        {"queens": len(d.get("queens") or []), "colonies": len(d.get("colonies") or [])},
        "skill scopes",
    ))

    def memories(d, s, f):
        paths = sorted(str(m.get("path")) for m in (d.get("memories") or []))
        return expect(paths == f["memories"], {"count": len(paths), "paths": paths},
                      f"expected {len(f['memories'])} memory files")

    call("memories", "/api/memories", memories)
    call("memories_retired", "/api/memories/retired", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "retired memories JSON object",
    ))

    def prompts(d, s, f):
        titles = sorted(str(p.get("title")) for p in (d.get("prompts") or []))
        return expect(titles == f["prompt_titles"], {"count": len(titles), "titles": titles},
                      f"expected {len(f['prompt_titles'])} custom prompts")

    call("prompts", "/api/prompts", prompts)

    def mcp_servers(d, s, f):
        names = sorted(str(x.get("name")) for x in (d.get("servers") or []))
        required = {"chart-tools", "files-tools", "hive_tools", "memory-tools", "terminal-tools"}
        return expect(required.issubset(set(names)), {"count": len(names), "names": names},
                      "built-in MCP server registry readable")

    call("mcp_servers", "/api/mcp/servers", mcp_servers)
    call("models_overview", "/api/models/overview", lambda d, s, f: expect(
        isinstance(d, dict) and bool(d), {"keys": sorted(d)}, "models overview",
    ))
    call("channels", "/api/channels", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "channels JSON object",
    ))
    call("health_resources", "/api/health/resources", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "resource snapshot JSON object",
    ))
    call("janitor_report", "/api/maintenance/janitor/report", lambda d, s, f: expect(
        isinstance(d, dict), {"keys": sorted(d)}, "janitor report JSON object",
    ))

    failures = [check for check in checks if not check["ok"]]
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base_url": args.base,
        "home": facts,
        "checks": checks,
        "totals": {"checks": len(checks), "passed": len(checks) - len(failures), "failed": len(failures)},
        "failures": [{"id": c["id"], "path": c["path"], "status": c["status"],
                      "detail": c["detail"], "summary": c["summary"]} for c in failures],
        "verdict": "pass" if not failures else "fail",
    }
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], **result["totals"],
                      "home": {k: facts[k] for k in (
                          "queen_profile_count", "visible_colonies", "credential_ids",
                          "tracker_tables", "memories", "prompt_titles")}},
                     sort_keys=True))
    return 0 if result["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
