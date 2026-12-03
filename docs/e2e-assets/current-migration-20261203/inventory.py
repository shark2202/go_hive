#!/usr/bin/env python3
"""Deterministic file-tree inventory for migration evidence.

Records path, kind, mode, size, mtime_ns and (for regular files) sha256.
File *contents* are never emitted, so credential material cannot leak.
Sensitive trees are flagged, not dumped.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import time


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(root: str) -> dict:
    entries: list[dict] = []
    files = dirs = links = other = 0
    total_bytes = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir != ".":
            st = os.lstat(dirpath)
            entries.append({
                "path": rel_dir,
                "kind": "dir",
                "mode": format(stat.S_IMODE(st.st_mode), "04o"),
            })
            dirs += 1
        for name in filenames + dirnames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                entries.append({
                    "path": rel,
                    "kind": "symlink",
                    "mode": format(stat.S_IMODE(st.st_mode), "04o"),
                    "target": os.readlink(full),
                })
                links += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                continue  # reported when walked
            if not stat.S_ISREG(st.st_mode):
                entries.append({
                    "path": rel,
                    "kind": "other",
                    "mode": format(stat.S_IMODE(st.st_mode), "04o"),
                    "size": st.st_size,
                })
                other += 1
                continue
            sensitive = rel.split(os.sep)[0] in {"secrets"} or rel.startswith("credentials/")
            entries.append({
                "path": rel,
                "kind": "file",
                "mode": format(stat.S_IMODE(st.st_mode), "04o"),
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "sha256": digest(full),
                "sensitive": sensitive,
            })
            files += 1
            total_bytes += st.st_size
    entries.sort(key=lambda e: e["path"])
    return {
        "root": os.path.abspath(root),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "file_count": files,
        "dir_count": dirs,
        "symlink_count": links,
        "other_count": other,
        "total_bytes": total_bytes,
        "entries": entries,
    }


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: inventory.py <root> <out.json>", file=sys.stderr)
        return 2
    data = inventory(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({k: data[k] for k in (
        "root", "file_count", "dir_count", "symlink_count", "other_count",
        "total_bytes")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
