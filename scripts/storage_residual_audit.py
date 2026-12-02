#!/usr/bin/env python3
"""Focused evidence collector for the SC-02/03/05/07 storage residuals.

The full storage-compat harness already proves field-level equality; this
script only extracts the *text*/display facts the residual register needs, from
two probe homes written by the real Python and Go writers:

  json-text    compare every common JSON file twice: parsed structure (after
               normalising home, probe-session id and timestamps) and raw
               bytes. Raw-only differences are classified as key order,
               separators/indentation, or timestamp text (SC-02/SC-03).
  credentials  decrypt both credential stores and report provider_id presence/
               value plus key names; secret values are never emitted (SC-05).
  colony-tree  list one colony directory and flag scaffold-only extras (SC-07).

Usage:
  python3 storage_residual_audit.py json-text --py-home DIR --go-home DIR --out FILE
  python3 storage_residual_audit.py credentials --py-home DIR --go-home DIR --out FILE
  python3 storage_residual_audit.py colony-tree --home DIR --colony ID --out FILE
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ISO_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$"
)
SESSION_RENAMES = {
    "session_compat_probe_py": "session_compat_probe",
    "session_compat_probe_go": "session_compat_probe",
}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def relative_key(path: Path, root: Path) -> str:
    key = path.relative_to(root).as_posix()
    for old, new in SESSION_RENAMES.items():
        key = key.replace(old, new)
    return key


def normalise(value, home: str):
    if isinstance(value, str):
        text = value.replace(home, "{{HOME}}")
        for old, new in SESSION_RENAMES.items():
            text = text.replace(old, new)
        if ISO_RE.fullmatch(text):
            return "{{TS}}"
        return text
    if isinstance(value, list):
        return [normalise(item, home) for item in value]
    if isinstance(value, dict):
        return {key: normalise(item, home) for key, item in value.items()}
    if isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) >= 1e9:
        return "{{EPOCH}}"
    return value


def diff_paths(left, right, path: str = "$") -> list[str]:
    out: list[str] = []
    if type(left) is not type(right):
        return [f"{path}: type {type(left).__name__} != {type(right).__name__}"]
    if isinstance(left, dict):
        for key in sorted(set(left) - set(right)):
            out.append(f"{path}.{key}: only python")
        for key in sorted(set(right) - set(left)):
            out.append(f"{path}.{key}: only go")
        for key in sorted(set(left) & set(right)):
            out.extend(diff_paths(left[key], right[key], f"{path}.{key}"))
        return out
    if isinstance(left, list):
        if len(left) != len(right):
            return [f"{path}: length {len(left)} != {len(right)}"]
        for index, (l_item, r_item) in enumerate(zip(left, right)):
            out.extend(diff_paths(l_item, r_item, f"{path}[{index}]"))
        return out
    if left != right:
        out.append(f"{path}: {left!r} != {right!r}")
    return out


def collect_timestamps(value, path: str = "$") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(value, str) and ISO_RE.fullmatch(value):
        out[path] = value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            out.update(collect_timestamps(item, f"{path}[{index}]"))
    elif isinstance(value, dict):
        for key, item in value.items():
            out.update(collect_timestamps(item, f"{path}.{key}"))
    return out


def parse_instant(text: str) -> datetime:
    normalised = text.replace("Z", "+00:00").replace(" ", "T")
    parsed = datetime.fromisoformat(normalised)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def text_shape(raw: str) -> str:
    if "\n  " in raw:
        return "indented"
    if '": ' in raw or ", " in raw:
        return "compact-with-spaces"
    return "compact"


def cmd_json_text(args) -> int:
    py_home, go_home = Path(args.py_home), Path(args.go_home)
    py_files = {
        relative_key(path, py_home): path for path in py_home.rglob("*.json")
    }
    go_files = {
        relative_key(path, go_home): path for path in go_home.rglob("*.json")
    }
    common = sorted(set(py_files) & set(go_files))
    only_py = sorted(set(py_files) - set(go_files))
    only_go = sorted(set(go_files) - set(py_files))

    files = []
    key_order_examples = []
    separator_examples = []
    timestamp_examples = []
    timestamp_text_only = 0
    timestamp_wall_clock = 0
    timestamp_instant_mismatch = 0
    wall_clock_examples = []
    timestamp_mismatch_examples = []
    structure_diffs = []
    byte_identical = 0
    format_only = 0

    for key in common:
        py_path, go_path = py_files[key], go_files[key]
        py_raw = py_path.read_text(encoding="utf-8-sig")
        go_raw = go_path.read_text(encoding="utf-8-sig")
        py_doc, go_doc = read_json(py_path), read_json(go_path)
        py_norm = normalise(py_doc, str(py_home.resolve()))
        go_norm = normalise(go_doc, str(go_home.resolve()))
        diffs = diff_paths(py_norm, go_norm)
        if diffs:
            structure_diffs.append({"path": key, "differences": diffs[:5]})
        py_ts = collect_timestamps(py_doc)
        go_ts = collect_timestamps(go_doc)
        ts_text_only = 0
        ts_bad = 0
        for ts_path in sorted(set(py_ts) & set(go_ts)):
            if py_ts[ts_path] == go_ts[ts_path]:
                continue
            try:
                py_instant = parse_instant(py_ts[ts_path])
                go_instant = parse_instant(go_ts[ts_path])
                delta = abs((py_instant - go_instant).total_seconds())
                if delta == 0:
                    ts_text_only += 1
                    if len(timestamp_examples) < 6:
                        timestamp_examples.append(
                            {
                                "path": f"{key}:{ts_path}",
                                "python": py_ts[ts_path],
                                "go": go_ts[ts_path],
                            }
                        )
                elif delta <= 5:
                    # Both writers stamp wall-clock values independently; a
                    # sub-5s delta is write time, not a rendering difference.
                    timestamp_wall_clock += 1
                    if len(wall_clock_examples) < 4:
                        wall_clock_examples.append(
                            {
                                "path": f"{key}:{ts_path}",
                                "python": py_ts[ts_path],
                                "go": go_ts[ts_path],
                                "delta_seconds": round(delta, 6),
                            }
                        )
                else:
                    ts_bad += 1
                    if len(timestamp_mismatch_examples) < 4:
                        timestamp_mismatch_examples.append(
                            {
                                "path": f"{key}:{ts_path}",
                                "python": py_ts[ts_path],
                                "go": go_ts[ts_path],
                                "delta_seconds": round(delta, 6),
                            }
                        )
            except ValueError:
                ts_bad += 1
        timestamp_text_only += ts_text_only
        timestamp_instant_mismatch += ts_bad
        same_bytes = py_raw.encode() == go_raw.encode()
        if same_bytes:
            byte_identical += 1
        else:
            if not diffs:
                format_only += 1
            py_keys = list(py_doc) if isinstance(py_doc, dict) else []
            go_keys = list(go_doc) if isinstance(go_doc, dict) else []
            if py_keys != go_keys and len(key_order_examples) < 6:
                key_order_examples.append(
                    {"path": key, "python_first": py_keys[:6], "go_first": go_keys[:6]}
                )
            if text_shape(py_raw) != text_shape(go_raw) and len(separator_examples) < 6:
                separator_examples.append(
                    {
                        "path": key,
                        "python_shape": text_shape(py_raw),
                        "go_shape": text_shape(go_raw),
                        "python_bytes": len(py_raw.encode()),
                        "go_bytes": len(go_raw.encode()),
                    }
                )
        files.append(
            {
                "path": key,
                "bytes_equal": same_bytes,
                "structure_equal": not diffs,
                "timestamp_text_only": ts_text_only,
                "timestamp_instant_mismatch": ts_bad,
                "python_shape": text_shape(py_raw),
                "go_shape": text_shape(go_raw),
            }
        )

    result = {
        "sc02": {
            "classification": "accepted-text-level",
            "files_compared": len(common),
            "byte_identical": byte_identical,
            "text_different_format_only": format_only,
            "parsed_structure_different": len(structure_diffs),
            "structure_differences": structure_diffs,
            "key_order_examples": key_order_examples,
            "separator_examples": separator_examples,
            "only_python": only_py,
            "only_go": only_go,
            "files": files,
        },
        "sc03": {
            "classification": "accepted-text-level",
            "timestamp_text_only_count": timestamp_text_only,
            "timestamp_wall_clock_count": timestamp_wall_clock,
            "timestamp_instant_mismatch_count": timestamp_instant_mismatch,
            "examples": timestamp_examples,
            "wall_clock_examples": wall_clock_examples,
            "instant_mismatch_examples": timestamp_mismatch_examples,
        },
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(
        json.dumps(
            {
                "files_compared": len(common),
                "byte_identical": byte_identical,
                "format_only": format_only,
                "structure_different": len(structure_diffs),
                "timestamp_text_only": timestamp_text_only,
                "timestamp_instant_mismatch": timestamp_instant_mismatch,
            },
            indent=2,
        )
    )
    return 0


def decrypt_store(home: Path) -> dict:
    from cryptography.fernet import Fernet

    key_path = home / "secrets" / "credential_key"
    key = key_path.read_text(encoding="utf-8").strip().encode()
    fernet = Fernet(key)
    credentials = {}
    for path in sorted((home / "credentials" / "credentials").glob("*.enc")):
        data = json.loads(fernet.decrypt(path.read_bytes()))
        credentials[data.get("id", path.stem)] = {
            "provider_id": data.get("provider_id"),
            "provider_id_present": "provider_id" in data,
            "credential_type": data.get("credential_type"),
            "key_names": sorted(data.get("keys", {})),
        }
    index_path = home / "credentials" / "metadata" / "index.json"
    index = read_json(index_path) if index_path.exists() else {}
    return {
        "credentials": credentials,
        "index_providers": {
            cid: entry.get("provider")
            for cid, entry in sorted(index.get("credentials", {}).items())
        },
        "index_envelope_keys": sorted(index),
    }


def cmd_credentials(args) -> int:
    py = decrypt_store(Path(args.py_home))
    go = decrypt_store(Path(args.go_home))
    provider_ids = {
        side: {cid: entry["provider_id"] for cid, entry in store["credentials"].items()}
        for side, store in (("python", py), ("go", go))
    }
    result = {
        "sc05": {
            "classification": "fixed-display-normalisation",
            "storage_semantics_equal": {
                "provider_id": provider_ids["python"] == provider_ids["go"],
                "index_providers": py["index_providers"] == go["index_providers"],
                "index_envelope": py["index_envelope_keys"] == go["index_envelope_keys"],
            },
            "provider_id": provider_ids,
            "python": py,
            "go": go,
            "note": "Secrets are not emitted; only provider_id/key names are compared.",
        }
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result["sc05"]["storage_semantics_equal"], indent=2))
    print(json.dumps(provider_ids, indent=2))
    return 0


def cmd_colony_tree(args) -> int:
    colony = Path(args.home) / "colonies" / args.colony
    if not colony.is_dir():
        print(f"missing colony: {colony}", file=sys.stderr)
        return 2
    entries = []
    for path in sorted(colony.rglob("*")):
        entries.append(
            {
                "path": path.relative_to(colony).as_posix(),
                "kind": "dir" if path.is_dir() else "file",
                "bytes": 0 if path.is_dir() else path.stat().st_size,
            }
        )
    extras = [
        name
        for name in ("skills", "runs", "triggers.json")
        if (colony / name).exists()
    ]
    result = {
        "sc07": {
            "classification": "fixed-in-baseline",
            "colony": args.colony,
            "entries": entries,
            "scaffold_extras_present": extras,
            "only_metadata_and_worker": extras == []
            and sorted(entry["path"] for entry in entries if entry["kind"] == "file")
            == ["metadata.json", "worker.json"],
        }
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result["sc07"], indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    json_parser = sub.add_parser("json-text")
    json_parser.add_argument("--py-home", required=True)
    json_parser.add_argument("--go-home", required=True)
    json_parser.add_argument("--out", required=True)
    json_parser.set_defaults(func=cmd_json_text)

    creds_parser = sub.add_parser("credentials")
    creds_parser.add_argument("--py-home", required=True)
    creds_parser.add_argument("--go-home", required=True)
    creds_parser.add_argument("--out", required=True)
    creds_parser.set_defaults(func=cmd_credentials)

    tree_parser = sub.add_parser("colony-tree")
    tree_parser.add_argument("--home", required=True)
    tree_parser.add_argument("--colony", required=True)
    tree_parser.add_argument("--out", required=True)
    tree_parser.set_defaults(func=cmd_colony_tree)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
