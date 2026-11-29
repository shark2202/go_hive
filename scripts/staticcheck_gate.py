#!/usr/bin/env python3
"""Staticcheck baseline gate for the go-hive module.

Staticcheck is the Go static analyzer used by this repository. The legacy tree
has a frozen set of findings; this gate makes the *current* count a ceiling so
new code cannot add findings while existing debt is retired incrementally.

The baseline deliberately keys findings by code + relative file + message, not
by line/column: moving code must not invalidate the baseline. Identical messages
inside one file are counted (a Counter) so duplicate findings still matter.

Usage (from go_hive/go-hive):
    python3 ../scripts/staticcheck_gate.py --module .
    python3 ../scripts/staticcheck_gate.py --module . --update

Exit codes:
    0  no new findings (baseline unchanged or reduced)
    1  new findings, stale baseline, or malformed analyzer output
    2  staticcheck is unavailable / could not run
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

BASELINE_SCHEMA = 1
DEFAULT_BASELINE = "internal/quality/staticcheck_baseline.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--module",
        default=".",
        help="module root containing go.mod (default: current directory)",
    )
    parser.add_argument(
        "--baseline",
        default=DEFAULT_BASELINE,
        help=f"baseline path relative to the module root (default: {DEFAULT_BASELINE})",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="rewrite the baseline from the current analyzer output",
    )
    return parser.parse_args()


def relative_path(raw: str, module: Path) -> str:
    path = Path(raw)
    try:
        return path.resolve().relative_to(module.resolve()).as_posix()
    except ValueError:
        # An analyzer diagnostic outside the module is not something this gate
        # can safely own; keep the raw path so it is visible instead of dropped.
        return path.as_posix()


def issue_key(issue: dict, module: Path) -> str:
    location = issue.get("location") or {}
    return "|".join(
        (
            str(issue.get("code") or "?"),
            relative_path(str(location.get("file") or ""), module),
            str(issue.get("message") or ""),
        )
    )


def analyzer_version(module: Path) -> str:
    try:
        completed = subprocess.run(
            ["staticcheck", "-version"],
            cwd=module,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    line = (completed.stdout or completed.stderr).strip().splitlines()
    return line[0] if line else "unknown"


def run_staticcheck(module: Path) -> list[dict]:
    if shutil.which("staticcheck") is None:
        print(
            "staticcheck-gate: BLOCKED — staticcheck is not on PATH.\n"
            "Install it with: go install honnef.co/go/tools/cmd/staticcheck@latest",
            file=sys.stderr,
        )
        raise SystemExit(2)

    try:
        completed = subprocess.run(
            ["staticcheck", "-f", "json", "./..."],
            cwd=module,
            text=True,
            capture_output=True,
            timeout=900,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"staticcheck-gate: BLOCKED — analyzer failed to run: {exc}", file=sys.stderr)
        raise SystemExit(2)

    # staticcheck exits 1 when it reports findings; that is the normal case for
    # this baseline. Any other non-zero code is an analyzer/configuration error.
    if completed.returncode not in (0, 1):
        print(
            f"staticcheck-gate: BLOCKED — staticcheck exited {completed.returncode}\n"
            f"{completed.stderr.strip()}",
            file=sys.stderr,
        )
        raise SystemExit(2)

    issues: list[dict] = []
    for line in completed.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"staticcheck-gate: malformed JSON from staticcheck: {exc}: {line[:200]}", file=sys.stderr)
            raise SystemExit(1)
        if isinstance(payload, dict):
            issues.append(payload)
        elif isinstance(payload, list):
            issues.extend(item for item in payload if isinstance(item, dict))
        else:
            print(f"staticcheck-gate: unexpected analyzer payload: {payload!r}", file=sys.stderr)
            raise SystemExit(1)

    # Guard against a silent analyzer failure that printed no JSON at all.
    if completed.returncode == 1 and not issues:
        print("staticcheck-gate: analyzer reported failure but produced no findings", file=sys.stderr)
        raise SystemExit(1)
    return issues


def load_baseline(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"staticcheck-gate: BLOCKED — baseline missing: {path}", file=sys.stderr)
        raise SystemExit(2)
    except json.JSONDecodeError as exc:
        print(f"staticcheck-gate: BLOCKED — invalid baseline {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    if data.get("schema") != BASELINE_SCHEMA or not isinstance(data.get("issues"), dict):
        print(f"staticcheck-gate: BLOCKED — unsupported baseline schema in {path}", file=sys.stderr)
        raise SystemExit(2)
    return data


def write_baseline(path: Path, module: Path, issues: list[dict], version: str) -> None:
    counts = Counter(issue_key(issue, module) for issue in issues)
    data = {
        "schema": BASELINE_SCHEMA,
        "tool": "staticcheck",
        "version": version,
        "issue_count": sum(counts.values()),
        "unique_findings": len(counts),
        "policy": (
            "frozen legacy findings; new findings fail the gate. "
            "Keyed by code|module-relative file|message so line movement is ignored. "
            "Use --update only when intentionally accepting the current state."
        ),
        "issues": dict(sorted(counts.items())),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"staticcheck-gate: wrote {path} "
        f"({data['issue_count']} findings, {data['unique_findings']} unique)"
    )


def main() -> int:
    args = parse_args()
    module = Path(args.module).resolve()
    if not (module / "go.mod").is_file():
        print(f"staticcheck-gate: BLOCKED — no go.mod under {module}", file=sys.stderr)
        return 2

    baseline_path = (module / args.baseline).resolve()
    issues = run_staticcheck(module)
    version = analyzer_version(module)

    if args.update:
        write_baseline(baseline_path, module, issues, version)
        return 0

    baseline = load_baseline(baseline_path)
    expected = Counter(baseline["issues"])
    current = Counter(issue_key(issue, module) for issue in issues)
    new = current - expected
    fixed = expected - current

    total_new = sum(new.values())
    total_fixed = sum(fixed.values())
    print(
        f"staticcheck: {sum(current.values())} findings "
        f"(baseline {sum(expected.values())}, new {total_new}, retired {total_fixed})"
    )
    if total_new:
        print("staticcheck: NEW findings must be fixed (or explicitly accepted with --update):")
        for key, count in sorted(new.items()):
            print(f"  [{count}x] {key}")
        return 1
    if total_fixed:
        print("staticcheck: baseline is stale (findings were retired); run --update to lower the ceiling")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
