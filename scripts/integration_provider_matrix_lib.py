#!/usr/bin/env python3
"""Build a static provider-to-Go presence matrix for the MCP tool surface.

The matrix answers one bounded question: for every provider tool enumerated in
``go_hive/docs/integration-surface.json`` (``kind == "tool"``), is the same
name present as an exact quoted string literal in production Go source, and
where?  It does **not** claim behavioral equivalence, execution reachability or
parity: ``matrix_kind`` is ``static_presence_only`` and
``integration_parity`` stays ``not_computed``.

Design rules:
  - The Python surface artifact is read, never regenerated or edited.
  - Go files are scanned with a comment-stripping state machine, so a name in
    a comment does not count. ``*_test.go`` and ``vendor/`` are excluded.
  - Every anchor is ``<repo-relative-path>:<line>`` plus the enclosing
    top-level symbol and its declaration line. Anchors are re-resolved against
    the file before the payload is written.
  - Ordered rows, no wall-clock timestamp and ``sort_keys=True`` output make
    ``--check`` a byte comparison.
  - Tools absent from production Go get an explicit ``go_missing`` status and
    reason; deliberately unported actions get ``out_of_scope`` with a reason
    and evidence paths. The manifest sentinel is excluded from row counts.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SURFACE_REL = Path("go_hive/docs/integration-surface.json")
ARTIFACT_REL = Path("go_hive/docs/integration-provider-matrix.json")
REPORT_REL = Path("go_hive/docs/integration-provider-matrix.md")
CONTRACT_ARTIFACT_REL = Path("go_hive/docs/integration-contract-parity.json")
CONTRACT_REPORT_REL = Path("go_hive/docs/integration-contract-parity.md")
GENERATOR_REL = "go_hive/scripts/gen_integration_provider_matrix.py"
GO_ROOT_REL = Path("go_hive/go-hive")
INTEGRATION_PREFIX = "go_hive/go-hive/internal/tools/integrations/"

EXPECTED_PROVIDER_TOOLS = 865
EXPECTED_SENTINELS = 1
SENTINEL_NAME = "__aden_verified_manifest"
MATRIX_KIND = "static_presence_only"
INTEGRATION_PARITY = "not_computed"

STATUSES = ("go_present", "go_missing", "out_of_scope")
PRESENCE_INTEGRATION = "integration_package"
PRESENCE_OTHER = "other_production_path"

# Deliberate exclusions with in-repo evidence. Keys must exist in the Python
# surface; a key that disappears is reported as drift by check_payload().
OUT_OF_SCOPE: dict[str, dict] = {
    "csv_sql": {
        "reason": (
            "DuckDB-backed CSV SQL action is intentionally not ported; the Go "
            "CLI catalog advertises it as unavailable and registers no execution stub."
        ),
        "evidence": [
            "go_hive/go-hive/internal/cli/toolcatalog/library.go:202",
            "go_hive/docs/harness-parity.md:64",
            "go_hive/docs/CHANGELOG.md:144",
        ],
    },
    "excel_sql": {
        "reason": (
            "DuckDB-backed Excel SQL action is intentionally not ported (no native "
            "DuckDB dependency); it is absent from the Go catalog and has no stub."
        ),
        "evidence": [
            "go_hive/docs/harness-parity.md:64",
            "go_hive/docs/CHANGELOG.md:144",
            "go_hive/docs/integrations-evidence-audit.md:10",
        ],
    },
}

ORIGIN_RANK = {
    "integration_code": 0,
    "integration_catalog": 1,
    "senders_package": 2,
    "credentials_registry": 3,
    "tools_runtime": 4,
    "cli_catalog": 5,
    "other_production": 6,
}
SYMBOL_RANK = {"func": 0, "method": 0, "const": 1, "type": 2, "var": 3}

_TOP_DECL = re.compile(r"^(func|type|var|const)\b")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_STRING_LITERAL = re.compile(r'"([A-Za-z0-9_]+)"')


def strip_go_comments(text: str) -> str:
    """Replace // and /* */ comments with spaces, preserving line numbers.

    Strings and raw strings are kept intact. Go has no nested block comments.
    """
    out: list[str] = []
    index = 0
    length = len(text)
    state = "code"
    while index < length:
        char = text[index]
        if state == "code":
            if char == '"':
                state = "string"
                out.append(char)
            elif char == "`":
                state = "raw"
                out.append(char)
            elif char == "/" and index + 1 < length and text[index + 1] == "/":
                state = "line"
                out.append("  ")
                index += 2
                continue
            elif char == "/" and index + 1 < length and text[index + 1] == "*":
                state = "block"
                out.append("  ")
                index += 2
                continue
            else:
                out.append(char)
        elif state == "string":
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                state = "code"
        elif state == "raw":
            out.append(char)
            if char == "`":
                state = "code"
        elif state == "line":
            if char == "\n":
                out.append("\n")
                state = "code"
            else:
                out.append(" ")
        else:  # block
            if char == "*" and index + 1 < length and text[index + 1] == "/":
                out.append("  ")
                index += 2
                state = "code"
                continue
            out.append("\n" if char == "\n" else " ")
        index += 1
    return "".join(out)


def _resolve_symbol(lines: list[str], lineno: int) -> tuple[str, str, int]:
    """Return (symbol, symbol_kind, declaration_line) for a line (1-based)."""
    index = lineno - 1
    while index >= 0:
        line = lines[index]
        match = _TOP_DECL.match(line)
        if not match:
            index -= 1
            continue
        kind = match.group(1)
        rest = line[match.end() :].strip()
        if kind == "func":
            if rest.startswith("("):
                depth = 0
                end = -1
                for position, char in enumerate(rest):
                    if char == "(":
                        depth += 1
                    elif char == ")":
                        depth -= 1
                        if depth == 0:
                            end = position
                            break
                if end < 0:
                    return "", "method", index + 1
                receiver = _IDENT.search(rest[1:end])
                after = rest[end + 1 :].lstrip()
                name_match = _IDENT.match(after)
                if not name_match:
                    return "", "method", index + 1
                name = name_match.group(0)
                return (f"{receiver.group(0)}.{name}" if receiver else name), "method", index + 1
            name_match = _IDENT.match(rest)
            return (name_match.group(0) if name_match else ""), "func", index + 1
        if kind == "type":
            name_match = _IDENT.match(rest)
            return (name_match.group(0) if name_match else ""), "type", index + 1
        if rest.startswith("("):
            # Grouped var/const block: use the entry that contains this line.
            for position in range(lineno - 1, index, -1):
                entry = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|$)", lines[position])
                if entry:
                    return entry.group(1), kind, position + 1
            return "", f"{kind}_block", index + 1
        name_match = _IDENT.match(rest)
        return (name_match.group(0) if name_match else ""), kind, index + 1
    return "", "package", 1


def _anchor_origin(rel: str) -> str:
    if rel == f"{INTEGRATION_PREFIX}catalog_gen.go":
        return "integration_catalog"
    if rel.startswith(INTEGRATION_PREFIX):
        return "integration_code"
    if rel.startswith("go_hive/go-hive/internal/senders/"):
        return "senders_package"
    if rel.startswith("go_hive/go-hive/internal/credentials/"):
        return "credentials_registry"
    if rel.startswith("go_hive/go-hive/internal/tools/"):
        return "tools_runtime"
    if rel.startswith("go_hive/go-hive/internal/cli/"):
        return "cli_catalog"
    return "other_production"


def _package_name(lines: list[str]) -> str:
    for line in lines[:20]:
        match = re.match(r"^package\s+([A-Za-z_][A-Za-z0-9_]*)", line)
        if match:
            return match.group(1)
    return ""


def iter_go_files(repo: Path) -> list[Path]:
    root = repo / GO_ROOT_REL
    if not root.is_dir():
        raise FileNotFoundError(f"Go root not found: {root}")
    return [
        path
        for path in sorted(root.rglob("*.go"))
        if not path.name.endswith("_test.go")
        and "vendor" not in path.relative_to(root).parts
        and "testdata" not in path.relative_to(root).parts
    ]


def scan_go(repo: Path, names: set[str]) -> dict[str, list[dict]]:
    """Map provider tool name -> production Go anchors (sorted, deduped)."""
    anchors: dict[str, dict[tuple[str, str], dict]] = {name: {} for name in names}
    for path in iter_go_files(repo):
        rel = path.relative_to(repo).as_posix()
        raw = path.read_text(encoding="utf-8", errors="replace")
        if set(_STRING_LITERAL.findall(raw)).isdisjoint(names):
            continue
        code_lines = strip_go_comments(raw).splitlines()
        package = _package_name(code_lines)
        package_dir = Path(rel).parent.as_posix()
        origin = _anchor_origin(rel)
        for lineno, line in enumerate(code_lines, 1):
            for match in _STRING_LITERAL.finditer(line):
                name = match.group(1)
                if name not in names:
                    continue
                symbol, symbol_kind, decl_line = _resolve_symbol(code_lines, lineno)
                anchor = {
                    "anchor": f"{rel}:{lineno}",
                    "symbol": symbol,
                    "symbol_kind": symbol_kind,
                    "decl_anchor": f"{rel}:{decl_line}",
                    "package": package,
                    "package_dir": package_dir,
                    "origin": origin,
                }
                anchors[name][(anchor["anchor"], symbol)] = anchor
    return {
        name: sorted(
            found.values(),
            key=lambda item: (
                ORIGIN_RANK.get(item["origin"], 99),
                SYMBOL_RANK.get(item["symbol_kind"], 99),
                item["anchor"],
            ),
        )
        for name, found in anchors.items()
    }


def load_surface(repo: Path) -> dict:
    path = repo / SURFACE_REL
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("tools", [])
    providers = sorted((row for row in rows if row.get("kind") == "tool"), key=lambda r: r["name"])
    sentinels = sorted((row for row in rows if row.get("kind") == "sentinel"), key=lambda r: r["name"])
    digest_source = "".join(f"{row['name']}\t{row['anchor']}\n" for row in sorted(rows, key=lambda r: (r["name"], r["anchor"])))
    recomputed = hashlib.sha256(digest_source.encode("utf-8")).hexdigest()
    return {
        "payload": data,
        "providers": providers,
        "sentinels": sentinels,
        "surface_digest": data.get("digest", ""),
        "surface_digest_ok": recomputed == data.get("digest"),
    }


def _decl_ok(lines: list[str], decl_line: int, symbol_kind: str, symbol: str) -> bool:
    if not symbol or not 1 <= decl_line <= len(lines):
        return False
    line = lines[decl_line - 1]
    if symbol_kind == "method":
        return line.startswith("func ") and symbol.rsplit(".", 1)[-1] in line
    if symbol_kind == "func":
        return bool(re.match(rf"^func\s+{re.escape(symbol)}\b", line))
    if symbol_kind == "type":
        return bool(re.match(rf"^type\s+{re.escape(symbol)}\b", line))
    if symbol_kind in ("var", "const"):
        if re.match(rf"^\s*{re.escape(symbol)}\s*=", line):
            return True
        return bool(re.match(rf"^{symbol_kind}\s+{re.escape(symbol)}\b", line))
    if symbol_kind in ("var_block", "const_block"):
        return bool(re.match(rf"^{symbol_kind[:-6]}\s*\(", line))
    return False


def anchor_problems(repo: Path, row: dict, cache: dict[str, list[str]] | None = None) -> list[str]:
    """Re-resolve every recorded anchor against the checkout."""
    problems: list[str] = []
    cache = {} if cache is None else cache
    for field in ("go_anchors", "other_mentions"):
        for entry in row.get(field, []):
            anchor = entry.get("anchor", "")
            decl_anchor = entry.get("decl_anchor", "")
            path_text, _, line_text = anchor.rpartition(":")
            if not path_text or not line_text.isdigit():
                problems.append(f"{row['name']}: malformed anchor {anchor!r}")
                continue
            path = repo / path_text
            if not path.is_file() or not path_text.startswith(GO_ROOT_REL.as_posix() + "/"):
                problems.append(f"{row['name']}: anchor file missing/outside Go root: {anchor}")
                continue
            if path.name.endswith("_test.go"):
                problems.append(f"{row['name']}: test-file anchor is not production: {anchor}")
                continue
            if path_text not in cache:
                cache[path_text] = strip_go_comments(
                    path.read_text(encoding="utf-8", errors="replace")
                ).splitlines()
            lines = cache[path_text]
            lineno = int(line_text)
            if not 1 <= lineno <= len(lines):
                problems.append(f"{row['name']}: anchor out of range: {anchor}")
                continue
            if f'"{row["name"]}"' not in lines[lineno - 1]:
                problems.append(f"{row['name']}: anchor line no longer contains the exact name: {anchor}")
                continue
            decl_path, _, decl_line_text = decl_anchor.rpartition(":")
            if decl_path != path_text or not decl_line_text.isdigit():
                problems.append(f"{row['name']}: malformed decl anchor {decl_anchor!r}")
                continue
            if not _decl_ok(lines, int(decl_line_text), entry.get("symbol_kind", ""), entry.get("symbol", "")):
                problems.append(f"{row['name']}: symbol declaration not found at {decl_anchor}")
    return problems


def _digest_source(rows: list[dict]) -> str:
    return "".join(
        "\t".join(
            [
                row["name"],
                row["status"],
                row["presence"] or "",
                "|".join(entry["anchor"] for entry in row["go_anchors"]),
            ]
        )
        + "\n"
        for row in rows
    )


def payload_digest(rows: list[dict]) -> str:
    return hashlib.sha256(_digest_source(rows).encode("utf-8")).hexdigest()


def build_artifact(repo: Path = REPO_ROOT) -> dict:
    surface = load_surface(repo)
    providers = surface["providers"]
    names = {row["name"] for row in providers}
    scanned = scan_go(repo, names)

    rows: list[dict] = []
    anchor_count = 0
    for provider in providers:
        name = provider["name"]
        found = scanned.get(name, [])
        presence = [a for a in found if a["origin"] in ("integration_code", "integration_catalog", "senders_package")]
        mentions = [a for a in found if a not in presence]

        if name in OUT_OF_SCOPE:
            status = "out_of_scope"
            presence_kind = None
            reason = OUT_OF_SCOPE[name]["reason"]
            evidence = OUT_OF_SCOPE[name]["evidence"]
            go_anchors: list[dict] = []
        elif presence:
            status = "go_present"
            presence_kind = (
                PRESENCE_INTEGRATION
                if any(a["origin"] in ("integration_code", "integration_catalog") for a in presence)
                else PRESENCE_OTHER
            )
            reason = None
            evidence = []
            go_anchors = presence
        elif mentions:
            status = "go_missing"
            presence_kind = None
            reason = (
                "name appears only in non-binding Go registries (credentials, tier list or "
                "catalog listing), not in an integration package or production action binding"
            )
            evidence = []
            go_anchors = []
        else:
            status = "go_missing"
            presence_kind = None
            reason = "no exact quoted occurrence of this tool name in production Go source"
            evidence = []
            go_anchors = []
        anchor_count += len(go_anchors)
        rows.append(
            {
                "name": name,
                "module": provider["module"],
                "python_anchor": provider["anchor"],
                "status": status,
                "presence": presence_kind,
                "reason": reason,
                "evidence": evidence,
                "go_anchors": go_anchors,
                "other_mentions": mentions,
                "occurrence_count": len(found),
            }
        )

    rows.sort(key=lambda row: row["name"])
    status_counts = Counter(row["status"] for row in rows)
    presence_counts = Counter(row["presence"] for row in rows if row["presence"])
    providers_summary = []
    for module in sorted({row["module"] for row in rows}):
        subset = [row for row in rows if row["module"] == module]
        present = sum(1 for row in subset if row["status"] == "go_present")
        providers_summary.append(
            {
                "module": module,
                "provider_tools": len(subset),
                "go_present": present,
                "go_present_integration_package": sum(
                    1 for row in subset if row["presence"] == PRESENCE_INTEGRATION
                ),
                "go_present_other_production_path": sum(
                    1 for row in subset if row["presence"] == PRESENCE_OTHER
                ),
                "go_missing": sum(1 for row in subset if row["status"] == "go_missing"),
                "out_of_scope": sum(1 for row in subset if row["status"] == "out_of_scope"),
                "presence_ratio": f"{present / len(subset):.3f}",
            }
        )

    name_counts = Counter(row["name"] for row in rows)
    duplicate_names = sorted(name for name, count in name_counts.items() if count > 1)
    invalid: list[str] = []
    anchor_cache: dict[str, list[str]] = {}
    for row in rows:
        invalid.extend(anchor_problems(repo, row, anchor_cache))

    counts = {
        "provider_tools": len(rows),
        "providers": len(providers_summary),
        "sentinels_excluded": len(surface["sentinels"]),
        "total_rows": len(rows),
        "go_present": status_counts.get("go_present", 0),
        "go_present_integration_package": presence_counts.get(PRESENCE_INTEGRATION, 0),
        "go_present_other_production_path": presence_counts.get(PRESENCE_OTHER, 0),
        "go_missing": status_counts.get("go_missing", 0),
        "out_of_scope": status_counts.get("out_of_scope", 0),
        "anchors_total": anchor_count,
        "anchor_files": len({entry["anchor"].rpartition(":")[0] for row in rows for entry in row["go_anchors"]}),
        "anchor_packages": len({entry["package_dir"] for row in rows for entry in row["go_anchors"]}),
        "other_mentions": sum(len(row["other_mentions"]) for row in rows),
    }
    checks = {
        "expected_provider_tools": EXPECTED_PROVIDER_TOOLS,
        "covered_provider_tools": len(rows),
        "expected_sentinels": EXPECTED_SENTINELS,
        "surface_provider_tools": surface["payload"].get("counts", {}).get("provider_tools"),
        "surface_sentinels": surface["payload"].get("counts", {}).get("sentinels"),
        "surface_digest": surface["surface_digest"],
        "surface_digest_ok": surface["surface_digest_ok"],
        "duplicate_names": duplicate_names,
        "missing_names": sorted(names - {row["name"] for row in rows}),
        "unexpected_names": sorted({row["name"] for row in rows} - names),
        "sentinel_rows_excluded": sorted(row["name"] for row in surface["sentinels"]),
        "status_sum": sum(status_counts.get(status, 0) for status in STATUSES),
        "per_provider_sum": sum(summary["provider_tools"] for summary in providers_summary),
        "anchors_ok": anchor_count - len(invalid),
        "anchors_invalid": sorted(set(invalid)),
        "anchor_format": "<repo-relative-path>:<line>; decl_anchor resolves the enclosing symbol",
    }

    return {
        "schema_version": 1,
        "generator": GENERATOR_REL,
        "matrix_kind": MATRIX_KIND,
        "integration_parity": INTEGRATION_PARITY,
        "source": {
            "surface_artifact": SURFACE_REL.as_posix(),
            "surface_digest": surface["surface_digest"],
            "go_root": GO_ROOT_REL.as_posix(),
            "go_glob": "**/*.go",
            "go_excludes": ["*_test.go", "vendor/**", "testdata/**"],
            "definition": (
                "exact double-quoted string literal equal to the provider tool name in a "
                "comment-stripped, non-test Go file; anchor carries the enclosing top-level symbol"
            ),
        },
        "counts": counts,
        "checks": checks,
        "contract_evidence": {
            "artifact": CONTRACT_ARTIFACT_REL.as_posix(),
            "report": CONTRACT_REPORT_REL.as_posix(),
            "generator": "go_hive/scripts/gen_integration_contract_parity.py",
            "compared_fields": ["tool_name", "action_set", "required_keys", "optional_keys", "enums"],
            "runtime_behavior": "not_computed",
            "note": (
                "separate contract-only matrix; it does not change this matrix's "
                "static_presence_only scope or claim runtime equivalence"
            ),
        },
        "go_only": {
            "status": "not_computed",
            "reason": "row set is the Python provider surface; Go-only registry names are outside this matrix",
        },
        "status_definitions": {
            "go_present": "at least one exact name anchor in the integration package or another production Go action binding",
            "go_missing": "no binding anchor; the row reason states why",
            "out_of_scope": "deliberately unported with an explicit reason and in-repo evidence paths",
        },
        "providers": providers_summary,
        "tools": rows,
        "digest": payload_digest(rows),
    }


def dumps(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def check_payload(payload: dict) -> list[str]:
    """Invariants that do not depend on the tracked artifact bytes."""
    problems: list[str] = []
    counts = payload["counts"]
    checks = payload["checks"]
    if payload.get("matrix_kind") != MATRIX_KIND:
        problems.append(f"matrix_kind must be {MATRIX_KIND!r}")
    if payload.get("integration_parity") != INTEGRATION_PARITY:
        problems.append(f"integration_parity must be {INTEGRATION_PARITY!r}")
    contract_evidence = payload.get("contract_evidence") or {}
    if contract_evidence.get("artifact") != CONTRACT_ARTIFACT_REL.as_posix():
        problems.append("contract_evidence.artifact must name the bounded contract matrix")
    if contract_evidence.get("runtime_behavior") != "not_computed":
        problems.append("contract_evidence.runtime_behavior must be 'not_computed'")
    if payload.get("digest") != payload_digest(payload["tools"]):
        problems.append("matrix digest does not match the tool rows")
    for count_name in ("provider_tools", "total_rows"):
        if counts.get(count_name) != EXPECTED_PROVIDER_TOOLS:
            problems.append(f"{count_name} {counts.get(count_name)!r} != {EXPECTED_PROVIDER_TOOLS}")
    for check_name in ("covered_provider_tools", "status_sum", "per_provider_sum"):
        if checks.get(check_name) != EXPECTED_PROVIDER_TOOLS:
            problems.append(f"{check_name} {checks.get(check_name)!r} != {EXPECTED_PROVIDER_TOOLS}")
    if counts.get("sentinels_excluded") != EXPECTED_SENTINELS:
        problems.append(f"sentinels_excluded {counts.get('sentinels_excluded')!r} != {EXPECTED_SENTINELS}")
    if checks.get("surface_provider_tools") != EXPECTED_PROVIDER_TOOLS:
        problems.append("surface artifact provider count is not 865")
    if checks.get("surface_sentinels") != EXPECTED_SENTINELS:
        problems.append("surface artifact sentinel count is not 1")
    if not checks.get("surface_digest_ok"):
        problems.append("surface artifact digest does not match its tool rows")
    if checks.get("duplicate_names"):
        problems.append(f"duplicate provider names: {', '.join(checks['duplicate_names'])}")
    if checks.get("missing_names"):
        problems.append(f"missing provider names: {', '.join(checks['missing_names'])}")
    if checks.get("unexpected_names"):
        problems.append(f"unexpected provider names: {', '.join(checks['unexpected_names'])}")
    if checks.get("anchors_invalid"):
        problems.append(f"{len(checks['anchors_invalid'])} invalid anchors")
    if counts.get("go_present") != (
        counts.get("go_present_integration_package", 0) + counts.get("go_present_other_production_path", 0)
    ):
        problems.append("go_present total does not equal its two presence buckets")
    if counts.get("go_present", 0) + counts.get("go_missing", 0) + counts.get("out_of_scope", 0) != EXPECTED_PROVIDER_TOOLS:
        problems.append("status counts do not partition the provider tool set")
    if checks.get("anchors_ok") != counts.get("anchors_total"):
        problems.append("anchors_ok does not equal anchors_total")
    for row in payload["tools"]:
        if row["status"] not in STATUSES:
            problems.append(f"{row['name']}: unknown status {row['status']!r}")
        if row["status"] == "go_present" and not row["go_anchors"]:
            problems.append(f"{row['name']}: go_present without an anchor")
        if row["status"] != "go_present" and not row["reason"]:
            problems.append(f"{row['name']}: {row['status']} without a reason")
        if row["status"] != "go_present" and row["go_anchors"]:
            problems.append(f"{row['name']}: non-present row carries go_anchors")
    for name, spec in OUT_OF_SCOPE.items():
        row = next((row for row in payload["tools"] if row["name"] == name), None)
        if row is None:
            problems.append(f"out_of_scope tool missing from surface: {name}")
        elif row["status"] != "out_of_scope":
            problems.append(f"{name}: expected out_of_scope, got {row['status']}")
        elif not spec["evidence"]:
            problems.append(f"{name}: out_of_scope has no evidence paths")
    return problems


def artifact_problems(repo: Path = REPO_ROOT) -> tuple[dict, list[str]]:
    payload = build_artifact(repo)
    problems = check_payload(payload)
    for rel, expected in ((ARTIFACT_REL, dumps(payload)), (REPORT_REL, render_report(payload))):
        path = repo / rel
        if not path.exists():
            problems.append(f"artifact missing: {rel.as_posix()}")
        elif path.read_text(encoding="utf-8") != expected:
            problems.append(f"artifact stale: {rel.as_posix()}")
    return payload, problems


def summary_line(payload: dict) -> str:
    counts = payload["counts"]
    return (
        f"rows={counts['total_rows']} "
        f"go_present={counts['go_present']} "
        f"(integration={counts['go_present_integration_package']}, "
        f"other={counts['go_present_other_production_path']}) "
        f"go_missing={counts['go_missing']} out_of_scope={counts['out_of_scope']} "
        f"anchors={payload['checks']['anchors_ok']}/{counts['anchors_total']} "
        f"digest={payload['digest'][:12]}"
    )


def render_report(payload: dict) -> str:
    counts = payload["counts"]
    checks = payload["checks"]
    lines = [
        "# Integration provider matrix (static presence only)",
        "",
        f"Generated by `{GENERATOR_REL}` from `{SURFACE_REL.as_posix()}`. Do not edit by hand;",
        "run the generator instead.",
        "",
        "**Scope.** This matrix records only whether each Python provider tool name is present as",
        "an exact string literal in production Go source. `matrix_kind=static_presence_only`;",
        "`integration_parity=not_computed`. A name match is not evidence of behavioral",
        "equivalence, execution reachability or test coverage.",
        "",
        f"**Contract evidence.** `{CONTRACT_REPORT_REL.as_posix()}` (generated by",
        "`go_hive/scripts/gen_integration_contract_parity.py`) compares tool names, module action sets,",
        "required/optional input keys and enum/literal values for these rows. It stays contract-only:",
        "`runtime_behavior=not_computed`.",
        "",
        "## Global counts",
        "",
        "| metric | value |",
        "| --- | ---: |",
        f"| provider tools | {counts['provider_tools']} |",
        f"| providers | {counts['providers']} |",
        f"| sentinels excluded | {counts['sentinels_excluded']} |",
        f"| go_present | {counts['go_present']} |",
        f"| go_present in integration package | {counts['go_present_integration_package']} |",
        f"| go_present on another production path | {counts['go_present_other_production_path']} |",
        f"| go_missing | {counts['go_missing']} |",
        f"| out_of_scope | {counts['out_of_scope']} |",
        f"| anchors | {checks['anchors_ok']}/{counts['anchors_total']} |",
        f"| anchor files | {counts['anchor_files']} |",
        "",
        "## Status definitions",
        "",
        "- `go_present`: at least one anchor in `go_hive/go-hive/internal/tools/integrations`",
        "  or another production Go action binding (for example `internal/senders`).",
        "- `go_missing`: no binding anchor; the reason says why.",
        "- `out_of_scope`: deliberately unported with an explicit reason and evidence paths.",
        "- The manifest sentinel `__aden_verified_manifest` is `kind=sentinel` and excluded from",
        "  all provider counts.",
        "",
        "## Per-provider summary",
        "",
        "| provider | tools | go_present | integration | other path | out_of_scope | go_missing |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for provider in payload["providers"]:
        lines.append(
            f"| `{provider['module']}` | {provider['provider_tools']} | {provider['go_present']} | "
            f"{provider['go_present_integration_package']} | "
            f"{provider['go_present_other_production_path']} | {provider['out_of_scope']} | "
            f"{provider['go_missing']} |"
        )
    lines.extend(
        [
            "",
            "## Non-present tools",
            "",
        ]
    )
    non_present = [row for row in payload["tools"] if row["status"] != "go_present"]
    if not non_present:
        lines.append("None.")
    else:
        lines.append("| tool | status | reason | evidence |")
        lines.append("| --- | --- | --- | --- |")
        for row in non_present:
            evidence = ", ".join(f"`{item}`" for item in row["evidence"]) or "-"
            lines.append(f"| `{row['name']}` | `{row['status']}` | {row['reason']} | {evidence} |")
    lines.extend(
        [
            "",
            "## Verify",
            "",
            "```sh",
            "uv run --no-project python3 go_hive/scripts/gen_integration_provider_matrix.py --check",
            "uv run --no-project python3 go_hive/scripts/test_gen_integration_provider_matrix.py",
            "```",
            "",
            f"Surface digest: `{checks['surface_digest']}`. Matrix digest: `{payload['digest']}`.",
            "",
        ]
    )
    return "\n".join(lines)
