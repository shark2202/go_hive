#!/usr/bin/env python3
"""Logical no-loss comparison for a v2-format -> current-format serve run.

The home changes layout when the current build starts: agents/queens moves to
queens/, agents/<colony>/* moves to colonies/<colony>/workers/*,
colonies/<colony>/data moves to colonies/<colony>/tracker, and legacy
colonies/<colony>/queen sessions move under colonies/<colony>/queens/.

A path-keyed tree diff would call those moves "data loss". This tool instead
extracts a layout-independent logical snapshot (queen, session, colony,
worker, memory, skill, credential, prompt and config entities) and compares
the semantic digest of every file/row. JSON is compared after parsing, so
language-specific key order/indentation is format-only; SQLite is compared by
schema, user_version, row count and row hashes. It never reads credential
plaintext and never emits file contents, only digests.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

IGNORED_TOP = {"logs", "cache", "maintenance", "browser-logs", "tool-artifacts", "lsp-servers"}
IGNORED_NAMES = {".DS_Store"}
IGNORED_SUFFIXES = {".db-wal", ".db-shm", ".sqlite-wal", ".sqlite-shm"}
DB_SUFFIXES = {".db", ".sqlite", ".sqlite3"}


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_safe(value):
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    return value


def canonical_json_bytes(raw: bytes):
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_jsonl(raw: bytes):
    rows = []
    try:
        text = raw.decode("utf-8")
        for line in text.splitlines():
            if not line.strip():
                continue
            rows.append(json.loads(line))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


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


def sqlite_logical(path: Path) -> dict | None:
    try:
        connection = sqlite_connect_readonly(path)
    except sqlite3.Error:
        return None
    try:
        user_version = connection.execute("PRAGMA user_version").fetchone()[0]
        master = connection.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master "
            "WHERE type IN ('table','index','trigger','view') ORDER BY type, name"
        ).fetchall()
        tables = [row[1] for row in master if row[0] == "table"]
        rows = {}
        columns = {}
        for table in tables:
            info = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            columns[table] = [[c[1], c[2], c[3], c[5]] for c in info]
            values = connection.execute(f'SELECT * FROM "{table}"').fetchall()
            hashes = sorted(
                digest_bytes(repr(tuple(value)).encode("utf-8")) for value in values
            )
            rows[table] = {
                "count": len(values),
                "row_hashes": hashes,
                "values": [json_safe(value) for value in values],
            }
        return {
            "user_version": user_version,
            "schema": [[row[0], row[1], row[2], row[3]] for row in master],
            "columns": columns,
            "rows": rows,
        }
    finally:
        connection.close()


def semantic_token(path: Path):
    suffix = path.suffix.lower()
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return ["unreadable", str(exc)]
    if suffix in DB_SUFFIXES:
        logical = sqlite_logical(path)
        return ["sqlite", logical] if logical is not None else ["sqlite-unreadable"]
    if suffix == ".json":
        canonical = canonical_json_bytes(raw)
        if canonical is not None:
            if path.name == "worker.json":
                parsed = json.loads(canonical)
                if isinstance(parsed, dict) and "input_data" in parsed:
                    parsed = dict(parsed)
                    parsed.pop("input_data", None)
                    canonical = json.dumps(parsed, sort_keys=True, ensure_ascii=False,
                                           separators=(",", ":"))
            return ["json", canonical]
    if suffix == ".jsonl":
        canonical = canonical_jsonl(raw)
        if canonical is not None:
            return ["jsonl", canonical]
    return ["bytes", digest_bytes(raw)]


def file_map(root: Path, paths, base: Path | None = None) -> dict:
    out = {}
    for path in paths:
        if not path.is_file() or path.name in IGNORED_NAMES:
            continue
        if any(str(path).endswith(s) for s in IGNORED_SUFFIXES):
            continue
        rel = str(path.relative_to(base or root))
        out[rel] = semantic_token(path)
    return out


def find_queen_roots(home: Path) -> list[Path]:
    roots = []
    for candidate in (home / "agents" / "queens", home / "queens"):
        if candidate.is_dir():
            roots.append(candidate)
    return roots


def collect_queens(home: Path, state: dict) -> None:
    for queens_root in find_queen_roots(home):
        for queen_dir in sorted(p for p in queens_root.iterdir() if p.is_dir()):
            if queen_dir.name.startswith("."):
                continue
            files = [
                p for p in queen_dir.rglob("*")
                if p.is_file() and "sessions" not in p.relative_to(queen_dir).parts
            ]
            key = queen_dir.name
            if key in state["queens"]:
                state["conflicts"].append(f"duplicate queen {key}")
                continue
            state["queens"][key] = {
                "layout": "agents" if queens_root.name == "queens" and queens_root.parent.name == "agents" else "root",
                "files": file_map(home, files, queen_dir),
            }


def collect_sessions(home: Path, state: dict) -> None:
    for path in sorted(home.rglob("session_*")):
        if not path.is_dir():
            continue
        parent = path.parent.name
        if parent not in {"sessions", "queen"}:
            continue
        sid = path.name
        if sid in state["sessions"]:
            state["conflicts"].append(f"duplicate session {sid}")
            continue
        rel_parts = path.relative_to(home).parts
        colony = ""
        queen = ""
        try:
            if len(rel_parts) >= 4 and rel_parts[0] == "queens":
                queen = rel_parts[1]
            elif len(rel_parts) >= 5 and rel_parts[0] == "colonies" and rel_parts[2] == "queens":
                colony = rel_parts[1]
                queen = rel_parts[3]
            elif len(rel_parts) >= 4 and rel_parts[0] == "colonies" and rel_parts[2] == "queen":
                colony = rel_parts[1]
            elif len(rel_parts) >= 4 and rel_parts[0] == "agents" and rel_parts[1] == "queens":
                queen = rel_parts[2]
            elif len(rel_parts) >= 4 and rel_parts[0] == "agents":
                colony = rel_parts[1]
        except IndexError:
            pass
        meta = {}
        meta_path = path / "meta.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                meta = {}
        state["sessions"][sid] = {
            "path": str(path.relative_to(home)),
            "queen": queen,
            "colony": colony,
            "meta_queen": meta.get("queen_id"),
            "meta_colony": meta.get("colony_id"),
            "colony_fork": bool(meta.get("colony_fork")),
            "files": file_map(home, path.rglob("*"), path),
        }


def collect_colonies(home: Path, state: dict) -> None:
    colonies_dir = home / "colonies"
    if not colonies_dir.is_dir():
        return
    for colony_dir in sorted(p for p in colonies_dir.iterdir() if p.is_dir()):
        if colony_dir.name.startswith("."):
            continue
        name = colony_dir.name
        files = []
        workers = {}
        worker_dirs = {}
        seed_files = []
        tracker_db = None
        colony_db = None
        for path in colony_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(colony_dir)
            parts = rel.parts
            if parts[0] == "queens" or parts[0] == "queen":
                continue  # sessions are compared by session id
            if parts[0] == "workers":
                if len(parts) < 2:
                    continue
                worker = parts[1]
                worker_dirs[worker] = colony_dir / "workers" / worker
                workers.setdefault(worker, []).append(path)
                continue
            if parts[0] == "seed_conversation":
                seed_files.append(path)
                continue
            if parts[0] in {"tracker", "data"} and path.name == "tracker.db":
                tracker_db = path
                continue
            if parts[0] in {"tracker", "data"} and path.name.startswith("tracker.db-"):
                continue
            if path.name == "colony.db":
                colony_db = path
                continue
            if path.name.startswith("colony.db-"):
                continue
            files.append(path)
        if name in state["colonies"]:
            state["conflicts"].append(f"duplicate colony {name}")
            continue
        state["colonies"][name] = {
            "path": str(colony_dir.relative_to(home)),
            "files": file_map(colony_dir, files, colony_dir),
            "workers": {
                worker: file_map(worker_dirs[worker], paths, worker_dirs[worker])
                for worker, paths in sorted(workers.items())
            },
            "seed_conversation": file_map(colony_dir / "seed_conversation", seed_files,
                                          colony_dir / "seed_conversation"),
            "tracker": sqlite_logical(tracker_db) if tracker_db else None,
            "colony_db": sqlite_logical(colony_db) if colony_db else None,
        }

    # v2 has agents/<colony>/<worker>; fold it into the same worker map and
    # agents/<colony>/worker/conversations into seed_conversation.
    agents_dir = home / "agents"
    if agents_dir.is_dir():
        for colony_dir in sorted(p for p in agents_dir.iterdir() if p.is_dir()):
            if colony_dir.name == "queens":
                continue
            name = colony_dir.name
            colony = state["colonies"].get(name)
            if colony is None:
                continue
            for entry in sorted(p for p in colony_dir.iterdir() if p.is_dir()):
                if entry.name == "worker":
                    conversations = entry / "conversations"
                    if conversations.is_dir():
                        colony["seed_conversation"] = file_map(colony_dir, conversations.rglob("*"), conversations)
                    continue
                if entry.name in colony["workers"]:
                    state["conflicts"].append(f"duplicate worker {name}/{entry.name}")
                    continue
                colony["workers"][entry.name] = file_map(colony_dir, entry.rglob("*"), entry)


def collect_flat(home: Path, state: dict) -> None:
    state["memories"] = file_map(home, (home / "memories").rglob("*")) if (home / "memories").is_dir() else {}
    state["skills"] = file_map(home, (home / "skills").rglob("*")) if (home / "skills").is_dir() else {}

    for rel in ("configuration.json", "custom_prompts.json", "trusted_repos.json",
                "senders/senders.json", "mcp_registry/installed.json", "lsp.json"):
        path = home / rel
        if path.is_file():
            state["root_files"][rel] = semantic_token(path)

    key_path = home / "secrets" / "credential_key"
    if key_path.is_file():
        state["credentials"]["key_sha256"] = digest_bytes(key_path.read_bytes())
    index_path = home / "credentials" / "metadata" / "index.json"
    if index_path.is_file():
        index = json.loads(index_path.read_text(encoding="utf-8"))
        index.pop("store_path", None)
        state["credentials"]["index"] = index
    enc_dir = home / "credentials" / "credentials"
    if enc_dir.is_dir():
        state["credentials"]["files"] = {
            path.name: digest_bytes(path.read_bytes()) for path in sorted(enc_dir.glob("*")) if path.is_file()
        }

    state["markers"] = {
        ".migrated-v2": (home / ".migrated-v2").is_file(),
        ".migrated-v3": (home / ".migrated-v3").is_file(),
        "colony_sessions_v1": (home / "colonies" / ".migrations" / "colony_sessions_v1").is_file(),
        "tracker_db": (home / "colonies" / ".migrations" / "tracker" / "tracker.db").is_file(),
    }


def snapshot(home: Path) -> dict:
    state = {
        "root": str(home.resolve()),
        "queens": {},
        "sessions": {},
        "colonies": {},
        "memories": {},
        "skills": {},
        "root_files": {},
        "credentials": {},
        "markers": {},
        "conflicts": [],
    }
    collect_queens(home, state)
    collect_sessions(home, state)
    collect_colonies(home, state)
    collect_flat(home, state)
    return state


def tracker_semantic(data: dict | None) -> dict | None:
    if not data:
        return None
    rows = data["rows"]
    user_tables = {
        table: {"columns": data["columns"].get(table, []), "values": rows[table]["values"]}
        for table in sorted(rows) if not table.startswith("_tracker_")
    }
    return {
        "user_version": data["user_version"],
        "user_tables": user_tables,
        "registry": rows.get("_tracker_registry", {}).get("values", []),
        "meta_custom": [
            row for row in rows.get("_tracker_meta", {}).get("values", [])
            if row and row[0] != "schema_version"
        ],
        "changes": rows.get("_tracker_changes", {}).get("values", []),
    }


def compare_maps(label: str, before: dict, after: dict, out: dict) -> None:
    missing = sorted(set(before) - set(after))
    added = sorted(set(after) - set(before))
    changed = sorted(key for key in set(before) & set(after) if before[key] != after[key])
    out["categories"][label] = {
        "before": len(before),
        "after": len(after),
        "missing": missing,
        "added": added,
        "changed": changed,
    }
    if missing:
        out["failures"].append({"category": label, "issue": "missing", "keys": missing})
    if changed:
        out["failures"].append({"category": label, "issue": "changed", "keys": changed})
    if added:
        out["added"].append({"category": label, "keys": added})


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: logical_compare.py <before-home> <after-home> <out.json>", file=sys.stderr)
        return 2
    before_home = Path(sys.argv[1]).resolve()
    after_home = Path(sys.argv[2]).resolve()
    before = snapshot(before_home)
    after = snapshot(after_home)

    out = {
        "before_root": str(before_home),
        "after_root": str(after_home),
        "conflicts": before["conflicts"] + after["conflicts"],
        "categories": {},
        "failures": list(before["conflicts"]) + list(after["conflicts"]),
        "added": [],
        "expected_layout_moves": [],
        "markers": {"before": before["markers"], "after": after["markers"]},
    }

    def project_queens(data):
        return {name: item["files"] for name, item in data.items()}

    def project_sessions(data):
        return {sid: item["files"] for sid, item in data.items()}

    def project_colonies(data):
        return {
            name: {"files": item["files"], "colony_db": item["colony_db"]}
            for name, item in data.items()
        }

    for label, project in (
        ("queens", project_queens),
        ("sessions", project_sessions),
        ("colonies", project_colonies),
        ("memories", lambda data: data),
        ("skills", lambda data: data),
        ("root_files", lambda data: data),
    ):
        compare_maps(label, project(before[label]), project(after[label]), out)

    # Workers and seed conversations are nested under colonies; compare them
    # explicitly so a lost worker is not hidden in a colony-level diff.
    for kind in ("workers", "seed_conversation"):
        b = {f"{c}/{k}" if kind == "workers" else c: v for c, data in before["colonies"].items()
             for k, v in (data[kind].items() if kind == "workers" else [(c, data[kind])])}
        a = {f"{c}/{k}" if kind == "workers" else c: v for c, data in after["colonies"].items()
             for k, v in (data[kind].items() if kind == "workers" else [(c, data[kind])])}
        compare_maps(kind, b, a, out)

    compare_maps("colony_db", {c: data["colony_db"] for c, data in before["colonies"].items()
                              if data["colony_db"] is not None},
                 {c: data["colony_db"] for c, data in after["colonies"].items()
                  if data["colony_db"] is not None}, out)

    # Tracker: the current build upgrades a v2 tracker (user_version 2 / 0) to
    # user_version 3 and installs change triggers. That is the documented
    # current-format upgrade, not data loss. The gate is: every user table's
    # schema and rows are identical, the existing registry is identical, custom
    # meta keys survive, and the change log survives.
    out["tracker_upgrade"] = {}
    for colony in sorted(set(before["colonies"]) & set(after["colonies"])):
        b = tracker_semantic(before["colonies"][colony]["tracker"])
        a = tracker_semantic(after["colonies"][colony]["tracker"])
        ok = bool(a) and bool(b) and a["user_version"] == 3 and \
            a["user_tables"] == b["user_tables"] and \
            a["registry"] == b["registry"] and \
            a["meta_custom"] == b["meta_custom"] and \
            (a["changes"] or []) == (b["changes"] or [])
        out["tracker_upgrade"][colony] = {
            "before_user_version": (before["colonies"][colony]["tracker"] or {}).get("user_version"),
            "after_user_version": (after["colonies"][colony]["tracker"] or {}).get("user_version"),
            "user_tables_preserved": bool(b) and bool(a) and a["user_tables"] == b["user_tables"],
            "registry_preserved": bool(b) and bool(a) and a["registry"] == b["registry"],
            "custom_meta_preserved": bool(b) and bool(a) and a["meta_custom"] == b["meta_custom"],
            "changes_preserved": bool(b) and bool(a) and (a["changes"] or []) == (b["changes"] or []),
            "ok": ok,
        }
        if not ok:
            out["failures"].append({"category": "tracker_semantic", "issue": "changed", "keys": [colony]})

    # worker.json is rewritten by the startup tracker binding step (same as
    # Python `_patch_worker_configs`): the legacy `input_data` keys are replaced
    # by a resolved `binding` object. The non-binding config must be identical;
    # record the upgrade instead of treating it as config loss.
    out["worker_binding_upgrades"] = []
    for colony in sorted(set(before["colonies"]) & set(after["colonies"])):
        pairs = [("worker.json",
                  before_home / "colonies" / colony / "worker.json",
                  after_home / "colonies" / colony / "worker.json")]
        worker_names = sorted(set(before["colonies"][colony].get("workers", {})) |
                              set(after["colonies"][colony].get("workers", {})))
        for worker in worker_names:
            pairs.append((f"workers/{worker}/worker.json",
                          before_home / "agents" / colony / worker / "worker.json",
                          after_home / "colonies" / colony / "workers" / worker / "worker.json"))
            pairs.append((f"workers/{worker}/worker.json",
                          before_home / "colonies" / colony / "workers" / worker / "worker.json",
                          after_home / "colonies" / colony / "workers" / worker / "worker.json"))
        seen = set()
        for label, before_path, after_path in pairs:
            if label in seen or not before_path.is_file() or not after_path.is_file():
                continue
            seen.add(label)
            before_cfg = json.loads(before_path.read_text(encoding="utf-8"))
            after_cfg = json.loads(after_path.read_text(encoding="utf-8"))
            non_before = {k: v for k, v in before_cfg.items() if k != "input_data"}
            non_after = {k: v for k, v in after_cfg.items() if k != "input_data"}
            legacy = sorted(set((before_cfg.get("input_data") or {})) &
                            {"db_path", "colony_data_dir", "tracker_db_path", "colony_id"})
            binding = (after_cfg.get("input_data") or {}).get("binding")
            if non_before != non_after:
                out["failures"].append({"category": "worker_config", "issue": "changed",
                                        "keys": [f"{colony}/{label}"]})
            if legacy or binding:
                out["worker_binding_upgrades"].append({
                    "colony": colony,
                    "config": label,
                    "legacy_keys_removed": legacy,
                    "binding_present": isinstance(binding, dict),
                    "binding_name": (binding or {}).get("name") if isinstance(binding, dict) else None,
                    "non_binding_config_unchanged": non_before == non_after,
                })
                if not isinstance(binding, dict):
                    out["failures"].append({"category": "worker_binding", "issue": "missing",
                                            "keys": [f"{colony}/{label}"]})

    compare_maps("credential_metadata", {"index": before["credentials"].get("index"),
                                         "key": before["credentials"].get("key_sha256")},
                 {"index": after["credentials"].get("index"),
                  "key": after["credentials"].get("key_sha256")}, out)
    compare_maps("credential_ciphertext", before["credentials"].get("files", {}),
                 after["credentials"].get("files", {}), out)

    # Session ownership moves are expected when a session's meta binds it to a
    # colony; record them so the evidence shows the move was understood.
    for sid in sorted(set(before["sessions"]) & set(after["sessions"])):
        b, a = before["sessions"][sid], after["sessions"][sid]
        if (b["colony"], b["path"]) != (a["colony"], a["path"]):
            out["expected_layout_moves"].append({
                "session_id": sid,
                "from": b["path"],
                "to": a["path"],
                "colony_before": b["colony"],
                "colony_after": a["colony"],
                "meta_colony": a["meta_colony"],
            })

    expected_marker_after = {".migrated-v2": True, ".migrated-v3": True,
                             "colony_sessions_v1": True, "tracker_db": True}
    marker_ok = after["markers"] == expected_marker_after
    out["markers"]["expected_after"] = expected_marker_after
    out["markers"]["ok"] = marker_ok
    if not marker_ok:
        out["failures"].append({"category": "markers", "issue": "unexpected", "keys": after["markers"]})

    counts = {
        label: len(before[label]) for label in ("queens", "sessions", "colonies", "memories", "skills")
    }
    out["counts"] = {
        "before": counts,
        "after": {
            label: len(after[label]) for label in ("queens", "sessions", "colonies", "memories", "skills")
        },
    }
    out["verdict"] = "pass" if not out["failures"] else "fail"
    Path(sys.argv[3]).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": out["verdict"],
        "counts": out["counts"],
        "failures": len(out["failures"]),
        "expected_layout_moves": len(out["expected_layout_moves"]),
        "markers_ok": marker_ok,
    }, sort_keys=True))
    return 0 if out["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
