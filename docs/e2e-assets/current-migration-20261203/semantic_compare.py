#!/usr/bin/env python3
"""Semantic no-loss comparison for two inventory.py snapshots.

Byte hashes decide file identity. A changed file that is a log is ignored.
A changed JSON/JSONL file whose parsed value is identical is reported as
format-only (language-specific serialization). A changed SQLite database with
identical schema, user_version, row counts and row-content hashes is reported
as db-logical-equal. Anything else is a semantic change and fails the gate.
Additions are reported separately; they are not data loss.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

LOG_RE = re.compile(r"(^|/)(logs?|browser-logs)/|\.log$", re.IGNORECASE)
RUNTIME_RE = re.compile(r"^(cache|maintenance|browser-logs|tool-artifacts)/")


def load(path: str) -> tuple[dict[str, dict], dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {entry["path"]: entry for entry in data["entries"]}, data


def canonical_json_bytes(raw: bytes) -> str | None:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_jsonl(raw: bytes) -> str | None:
    rows = []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sqlite_logical(path: str) -> dict | None:
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        user_version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        schema = {}
        rows = {}
        for table in tables:
            columns = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            schema[table] = [[column[1], column[2], column[3], column[5]] for column in columns]
            values = connection.execute(f'SELECT * FROM "{table}"').fetchall()
            digests = sorted(
                hashlib.sha256(repr(tuple(value)).encode("utf-8")).hexdigest()
                for value in values
            )
            rows[table] = {"count": len(values), "row_hashes": digests}
        return {"user_version": user_version, "schema": schema, "rows": rows}
    finally:
        connection.close()


def classify_modified(rel: str, before: dict, after: dict, before_root: str, after_root: str) -> dict:
    if LOG_RE.search(rel):
        return {"classification": "log_ignored"}
    before_path = os.path.join(before_root, rel)
    after_path = os.path.join(after_root, rel)
    suffix = Path(rel).suffix.lower()
    if suffix == ".json":
        left = canonical_json_bytes(Path(before_path).read_bytes())
        right = canonical_json_bytes(Path(after_path).read_bytes())
        if left is not None and right is not None and left == right:
            return {"classification": "format_only_json"}
    elif suffix == ".jsonl":
        left = canonical_jsonl(Path(before_path).read_bytes())
        right = canonical_jsonl(Path(after_path).read_bytes())
        if left is not None and right is not None and left == right:
            return {"classification": "format_only_jsonl"}
    elif suffix in {".db", ".sqlite", ".sqlite3"}:
        left = sqlite_logical(before_path)
        right = sqlite_logical(after_path)
        if left is not None and right is not None and left == right:
            return {"classification": "db_logical_equal"}
    return {"classification": "semantic_change"}


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: semantic_compare.py <before.json> <after.json> <out.json>", file=sys.stderr)
        return 2
    before, bmeta = load(sys.argv[1])
    after, ameta = load(sys.argv[2])
    before_root = bmeta["root"]
    after_root = ameta["root"]

    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified: list[dict] = []
    mtime_only: list[str] = []
    for rel in sorted(set(before) & set(after)):
        old, new = before[rel], after[rel]
        fields = {
            key: [old.get(key), new.get(key)]
            for key in ("kind", "mode", "size", "sha256", "target")
            if old.get(key) != new.get(key)
        }
        if fields:
            entry = {"path": rel, "fields": fields}
            entry.update(classify_modified(rel, old, new, before_root, after_root))
            modified.append(entry)
        elif old.get("mtime_ns") != new.get("mtime_ns"):
            mtime_only.append(rel)

    removed_unexpected = [path for path in removed if not LOG_RE.search(path)]
    added_unexpected = [path for path in added if not (LOG_RE.search(path) or RUNTIME_RE.match(path))]
    semantic_changes = [entry for entry in modified if entry["classification"] == "semantic_change"]
    log_ignored = [entry for entry in modified if entry["classification"] == "log_ignored"]
    format_only = [entry for entry in modified if entry["classification"].startswith("format_only")]
    db_logical = [entry for entry in modified if entry["classification"] == "db_logical_equal"]

    verdict = "pass" if not removed_unexpected and not semantic_changes else "fail"
    result = {
        "before": sys.argv[1],
        "after": sys.argv[2],
        "before_root": before_root,
        "after_root": after_root,
        "before_counts": {key: bmeta[key] for key in (
            "file_count", "dir_count", "symlink_count", "other_count", "total_bytes")},
        "after_counts": {key: ameta[key] for key in (
            "file_count", "dir_count", "symlink_count", "other_count", "total_bytes")},
        "added_count": len(added),
        "removed_count": len(removed),
        "modified_count": len(modified),
        "mtime_only_count": len(mtime_only),
        "unchanged_count": len(set(before) & set(after)) - len(modified),
        "log_ignored_count": len(log_ignored),
        "format_only_count": len(format_only),
        "db_logical_equal_count": len(db_logical),
        "semantic_change_count": len(semantic_changes),
        "removed_unexpected_count": len(removed_unexpected),
        "added_unexpected_count": len(added_unexpected),
        "added": added,
        "removed": removed,
        "modified": modified,
        "mtime_only_sample": mtime_only[:20],
        "verdict": verdict,
    }
    Path(sys.argv[3]).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "verdict", "added_count", "removed_count", "modified_count", "log_ignored_count",
        "format_only_count", "db_logical_equal_count", "semantic_change_count",
        "removed_unexpected_count", "added_unexpected_count", "unchanged_count")}, sort_keys=True))
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
