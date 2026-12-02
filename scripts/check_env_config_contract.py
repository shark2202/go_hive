#!/usr/bin/env python3
"""Report-only gate for the frozen env/config contract.

Reads:
  go_hive/contracts/env-vars.json
  go_hive/contracts/config-keys.json
  go_hive/docs/env-config-contract-diff.md

and compares them with a fresh, read-only scan of the checked-out tree.

Default mode is REPORT ONLY (exit 0) by design: the freeze landed before the
gaps it measures are fixed, so a hard failure would block every unrelated lane.
`--check` (alias `--strict`) turns drift into exit 1 for release-time use.

Reports:
  * env counts vs the published audit rule (89/96/66/23/30) and per-name
    missing/extra relative to the manifest inventory;
  * the six P0 env residuals' dispositions, with both-side anchors, a reason,
    a matching support-ledger entry and a test that must exist;
  * the residual `kind` and its machine check from env_residual_verify.py
    (dead-read shadowing, per-site defaults, dead constant, reliability
    fallback), so a registered difference cannot outlive its evidence;
  * the CPython-generated env-parse-vectors.json fixture (freshness), which
    internal/pyenv asserts against;
  * configuration.json keys by status (aligned / go_partial / python_only /
    go_only / unread / *_differs) — the "missing", "extra" and "type" buckets;
  * the registered configuration residuals: mcp.* = go_only / go_extension,
    channels.<name>.enabled = go_partial / partial, created_at = unread (never
    counted as read);
  * anchors that no longer resolve (a reader moved or was deleted);
  * manifest staleness (fresh generation differs from the committed files).

Parity-exempt rationale: this is a Go-side governance artifact over generated
JSON manifests. The Python reference has no equivalent test or gate; nothing in
it exercises runtime behaviour, so there is no upstream test to bind to.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import env_config_contract_data as data  # noqa: E402
import env_residual_verify as residual_verify  # noqa: E402
import freeze_env_config_contract as freeze  # noqa: E402
import gen_env_parse_vectors as parse_vectors  # noqa: E402


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        print(f"ERROR: {path} is not valid JSON: {exc}")
        return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--strict", action="store_true", help="exit 1 on drift / count mismatch")
    parser.add_argument("--check", action="store_true", help="alias for --strict (deterministic no-drift gate)")
    args = parser.parse_args(argv)
    strict = args.strict or args.check

    root = Path(args.root).resolve()
    problems: list[str] = []

    env_path = root / "go_hive/contracts/env-vars.json"
    cfg_path = root / "go_hive/contracts/config-keys.json"
    doc_path = root / "go_hive/docs/env-config-contract-diff.md"
    env = load(env_path)
    cfg = load(cfg_path)

    print("== env/config contract gate (report-only unless --check/--strict) ==")
    if env is None or cfg is None:
        msg = "manifest(s) missing: " + ", ".join(str(p) for p in (env_path, cfg_path) if not p.exists())
        print(msg)
        return 1 if strict else 0
    if env == {} or cfg == {}:
        problems.append("manifest is not valid JSON")
        env = env or {}
        cfg = cfg or {}

    # ---- env: reproduce the published audit counts ------------------------
    audit = freeze.scan_audit_literals(root)
    reproduced = {
        "python": len(audit["python"]),
        "go": len(audit["go"]),
        "common": len(audit["common"]),
        "python_only": len(audit["python_only"]),
        "go_only": len(audit["go_only"]),
    }
    expected = env.get("verification", {}).get("expected", freeze.AUDIT_EXPECTED)
    counts_match = reproduced == expected
    print(f"env audit reproduced: {reproduced} (expected {expected}) -> {'MATCH' if counts_match else 'MISMATCH'}")
    if not counts_match:
        problems.append("env audit counts no longer match the published audit")

    manifest_names = {v["name"] for v in env.get("variables", [])}
    inventory = env.get("inventory", {})
    inv_names = set(inventory.get("common", [])) | set(inventory.get("python_only", [])) | set(inventory.get("go_only", []))
    if inv_names - manifest_names:
        print(f"env MISSING from variables[]: {sorted(inv_names - manifest_names)}")
        problems.append("env inventory names missing from variables[]")
    if manifest_names - inv_names:
        print(f"env EXTRA in variables[] (not in inventory): {sorted(manifest_names - inv_names)}")
        problems.append("env variables[] contains names outside the audit inventory")
    status_counts = Counter(v.get("status") for v in env.get("variables", []))
    print(f"env read-evidence status: {dict(sorted(status_counts.items()))}")

    # ---- config: anchors, counts, type/default buckets -------------------
    stale_anchors = []
    for entry in data.CONFIG_KEYS:
        for side in ("py", "go"):
            for anchor in entry[side]:
                try:
                    freeze.resolve_evidence(root, anchor)
                except SystemExit as exc:
                    stale_anchors.append(f"{entry['path']} [{side}] {exc}")
    if stale_anchors:
        print(f"config STALE ANCHORS ({len(stale_anchors)}):")
        for line in stale_anchors[:20]:
            print("  " + line)
        problems.append("configuration.json contract has stale reader anchors")

    cfg_status = Counter()
    for section in cfg.get("sections", []):
        for key in section.get("keys", []):
            cfg_status[key.get("status")] += 1
    total_keys = sum(cfg_status.values())
    print(f"config keys: {total_keys} -> {dict(sorted(cfg_status.items()))}")
    print(
        "  missing (python_only)={} extra (go_only)={} runtime-partial={} "
        "type/default/parse differences={}".format(
            cfg_status.get("python_only", 0),
            cfg_status.get("go_only", 0),
            cfg_status.get("go_partial", 0),
            cfg_status.get("type_differs", 0) + cfg_status.get("default_differs", 0) + cfg_status.get("parse_differs", 0),
        )
    )
    for status in ("python_only", "go_only"):
        names = [
            k["path"]
            for section in cfg.get("sections", [])
            for k in section.get("keys", [])
            if k.get("status") == status
        ]
        print(f"  {status}: {names}")

    # ---- configuration residuals: explicit classification -----------------
    cfg_by_path = {
        k["path"]: k
        for section in cfg.get("sections", [])
        for k in section.get("keys", [])
    }
    config_classification = {
        "mcp.enabled": "go_only",
        "mcp.namespace": "go_only",
        "mcp.timeout_seconds": "go_only",
        "mcp.servers": "go_only",
        "channels.<name>.enabled": "go_partial",
        "created_at": "unread",
    }
    bad_config = []
    for path, expected_status in config_classification.items():
        actual_status = (cfg_by_path.get(path) or {}).get("status")
        if actual_status != expected_status:
            bad_config.append(f"{path}: {actual_status!r} != {expected_status!r}")
    aligned_paths = {path for path, key in cfg_by_path.items() if key.get("status") == "aligned"}
    if "created_at" in aligned_paths:
        bad_config.append("created_at is counted as read (aligned)")
    if bad_config:
        print("config CLASSIFICATION DRIFT:")
        for line in bad_config:
            print("  " + line)
        problems.append("configuration residual classification changed")
    else:
        print(
            "config classified residuals: mcp.*=go_only(4), "
            "channels.<name>.enabled=go_partial, created_at=unread (not counted as read)"
        )

    ledger_path = root / "go_hive/contracts/config-support-ledger.json"
    ledger = load(ledger_path) or {}
    ledger_keys = {entry.get("path"): entry for entry in ledger.get("keys", [])}
    ledger_env = {}
    for entry in ledger.get("env_vars", []):
        for name in entry.get("names", []):
            ledger_env[name] = entry
    expected_ledger = {
        "mcp.enabled": "go_extension",
        "mcp.namespace": "go_extension",
        "mcp.timeout_seconds": "go_extension",
        "mcp.servers": "go_extension",
        "channels.<name>.enabled": "partial",
        "created_at": "unread",
    }
    bad_ledger = [
        f"{path}: ledger status {(ledger_keys.get(path) or {}).get('status')!r} != {status!r}"
        for path, status in expected_ledger.items()
        if (ledger_keys.get(path) or {}).get("status") != status
    ]
    if bad_ledger:
        print("support-ledger CLASSIFICATION DRIFT:")
        for line in bad_ledger:
            print("  " + line)
        problems.append("support-ledger classification changed")
    else:
        print("support ledger: mcp.*=go_extension, channels.<name>.enabled=partial, created_at=unread")

    # ---- env P0 residuals: disposition + registration ---------------------
    residuals = env.get("p0_residuals") or []
    expected_residuals = {entry["name"]: entry for entry in data.ENV_RESIDUALS}
    actual_residuals = {entry.get("name"): entry for entry in residuals}
    var_by_name = {v.get("name"): v for v in env.get("variables", [])}
    if set(actual_residuals) != set(expected_residuals):
        print(f"env P0 residual set mismatch: manifest={sorted(actual_residuals)} expected={sorted(expected_residuals)}")
        problems.append("env p0_residuals set changed")

    test_funcs: set[str] = set()
    test_re = re.compile(r"(?m)^func (Test[A-Za-z0-9_]+)\(")
    for test_path in (root / "go_hive/go-hive").rglob("*_test.go"):
        try:
            test_funcs.update(test_re.findall(test_path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue

    residual_problems = []
    for name, expected in expected_residuals.items():
        entry = actual_residuals.get(name)
        if entry is None:
            residual_problems.append(f"{name}: missing from p0_residuals")
            continue
        if entry.get("disposition") != expected["disposition"]:
            residual_problems.append(f"{name}: disposition {entry.get('disposition')!r} != {expected['disposition']!r}")
        if entry.get("kind") != expected.get("kind"):
            residual_problems.append(f"{name}: manifest kind {entry.get('kind')!r} != {expected.get('kind')!r}")
        if entry.get("manifest_status") != (var_by_name.get(name) or {}).get("status"):
            residual_problems.append(f"{name}: manifest_status does not match variables[].status")
        if not entry.get("python") or not entry.get("go"):
            residual_problems.append(f"{name}: registration lacks a reference or Go anchor")
        if not str(entry.get("reason") or "").strip():
            residual_problems.append(f"{name}: registration lacks a reason")
        ledger_entry = ledger_env.get(name)
        if ledger_entry is None:
            residual_problems.append(f"{name}: no config-support-ledger env entry")
        else:
            ledger_status = ledger_entry.get("status")
            if expected["disposition"] == "aligned" and ledger_status != "wired":
                residual_problems.append(f"{name}: aligned residual but ledger status {ledger_status!r}")
            if expected["disposition"] == "registered" and ledger_status not in ("partial", "unsupported", "platform_diff"):
                residual_problems.append(f"{name}: registered residual but ledger status {ledger_status!r}")
        for test_name in entry.get("tests", []):
            if test_name not in test_funcs:
                residual_problems.append(f"{name}: named test {test_name} does not exist")
        for problem in residual_verify.verify(root, expected):
            residual_problems.append(problem)
    if residual_problems:
        print("env P0 residual DRIFT:")
        for line in residual_problems:
            print("  " + line)
        problems.append("env P0 residual registration changed")
    else:
        print(
            "env P0 residuals: "
            + ", ".join(
                f"{name}={entry['disposition']}[{entry['kind']}]"
                for name, entry in sorted(actual_residuals.items())
            )
        )

    # ---- staleness -------------------------------------------------------
    py_occ = freeze.scan_python(root)
    go_occ = freeze.scan_go(root)
    fresh_env = freeze.build_env_manifest(root, py_occ, go_occ)
    fresh_cfg = freeze.build_config_manifest(root)
    fresh_doc = freeze.build_doc(fresh_env, fresh_cfg)
    if json.loads(json.dumps(fresh_env)) != env:
        print("STALE: contracts/env-vars.json differs from a fresh build")
        problems.append("env-vars.json staleness")
    if json.loads(json.dumps(fresh_cfg)) != cfg:
        print("STALE: contracts/config-keys.json differs from a fresh build")
        problems.append("config-keys.json staleness")
    if not doc_path.exists() or doc_path.read_text(encoding="utf-8") != fresh_doc:
        print("STALE: docs/env-config-contract-diff.md differs from a fresh build")
        problems.append("diff doc staleness")
    vectors_path = root / "go_hive/contracts/env-parse-vectors.json"
    fresh_vectors = json.dumps(parse_vectors.build(), indent=2, sort_keys=False, ensure_ascii=False) + "\n"
    if not vectors_path.exists() or vectors_path.read_text(encoding="utf-8") != fresh_vectors:
        print("STALE: contracts/env-parse-vectors.json differs from a fresh CPython generation")
        problems.append("env-parse-vectors.json staleness")

    if problems:
        print("RESULT: REPORT — " + "; ".join(sorted(set(problems))))
        return 1 if strict else 0
    print("RESULT: OK — manifests match the tree and the published env audit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
