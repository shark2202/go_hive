#!/usr/bin/env python3
"""Compare two inventory.py outputs.

Emits a JSON diff: added / removed / modified (mode, size, sha256, target)
plus unchanged counts. mtime is reported separately (flaky across copies is
not a data change); byte identity is decided by sha256.
"""
from __future__ import annotations

import json
import sys


def load(path: str) -> tuple[dict, dict]:
    data = json.load(open(path, encoding="utf-8"))
    return {e["path"]: e for e in data["entries"]}, data


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: compare_inventory.py <before.json> <after.json> <out.json>", file=sys.stderr)
        return 2
    before, bmeta = load(sys.argv[1])
    after, ameta = load(sys.argv[2])

    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified: list[dict] = []
    mtime_only: list[str] = []
    for path in sorted(set(before) & set(after)):
        a, b = before[path], after[path]
        fields = {
            k: [a.get(k), b.get(k)]
            for k in ("kind", "mode", "size", "sha256", "target")
            if a.get(k) != b.get(k)
        }
        if fields:
            modified.append({"path": path, "fields": fields})
        elif a.get("mtime_ns") != b.get("mtime_ns"):
            mtime_only.append(path)

    result = {
        "before": sys.argv[1],
        "after": sys.argv[2],
        "before_counts": {k: bmeta[k] for k in (
            "file_count", "dir_count", "symlink_count", "other_count", "total_bytes")},
        "after_counts": {k: ameta[k] for k in (
            "file_count", "dir_count", "symlink_count", "other_count", "total_bytes")},
        "added_count": len(added),
        "removed_count": len(removed),
        "modified_count": len(modified),
        "mtime_only_count": len(mtime_only),
        "unchanged_count": len(set(before) & set(after)) - len(modified),
        "added": added,
        "removed": removed,
        "modified": modified,
        "mtime_only_sample": mtime_only[:20],
    }
    with open(sys.argv[3], "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({k: result[k] for k in (
        "added_count", "removed_count", "modified_count", "mtime_only_count",
        "unchanged_count", "before_counts", "after_counts")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
