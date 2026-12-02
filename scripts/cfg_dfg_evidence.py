#!/usr/bin/env python3
"""Build the bounded P3-CFG evidence artifact for one Python<->Go handler pair.

The artifact is deliberately narrow: two functions on the Python side (one entry
handler, with its inline entry-point loop) and two Go functions (the handler plus
the helper the Go port extracted the loop into).  It emits CFG nodes/edges and
local-variable def-use facts, then a structural diff.  It makes no behavioural
equivalence claim.

Usage:
    uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py
    uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py --check

Only the Python standard library and the existing Go toolchain are used.
"""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parent
ASSET_DIR = REPO_ROOT / "go_hive" / "docs" / "e2e-assets" / "cfg-dfg-20261202"
ARTIFACT_PATH = ASSET_DIR / "cfg-dfg.json"
REPORT_PATH = ASSET_DIR / "REPORT.md"

SCHEMA = "hive.cfg-dfg.evidence/v1"
BASELINE_REF = "ec2a78111"
SCOPE_ID = "P3-CFG/session-detail-live"

PAIR = {
    "id": "GET /api/sessions/{session_id}",
    "python": {
        "file": "core/framework/server/routes_sessions.py",
        "functions": ["handle_get_live_session"],
    },
    "go": {
        "file": "go_hive/go-hive/internal/server/routes_session_detail.go",
        "functions": ["handleGetLiveSession", "buildEntryPoints"],
    },
    "function_groups": [
        {
            "label": "session detail handler",
            "python": ["handle_get_live_session"],
            "go": ["handleGetLiveSession", "buildEntryPoints"],
            "go_entry": "handleGetLiveSession",
            "note": "Python keeps entry-point projection inline; Go calls buildEntryPoints.",
        }
    ],
    "variable_map": {
        "request": "r",
        "session_id": "sessionID",
        "session": "session",
        "cold_info": "cold",
        "data": "data",
        "t": "def",
        "entry": "entry",
        "mono": "mono",
        "remaining": "remaining",
        "stats": "stat",
    },
}

CRITERIA = {
    "schema_version": 1,
    "node_basis": (
        "One CFG node per executable statement. if/for/while/switch tests get explicit "
        "condition nodes, compound statements get explicit join nodes, and each function gets "
        "entry/exit nodes. Python bare-string docstring expressions are omitted as no-ops."
    ),
    "edge_basis": (
        "Control flow inside the listed functions only: seq/true/false/loop/loop-back/"
        "loop-exit/break/continue/return/raise/except/case/default. Calls are opaque."
    ),
    "def_use_basis": (
        "Statement-level reaching definitions over the extracted CFG for parameters and local "
        "variables only. obj.attr and obj[key] are uses of obj; attributes/keys/selectors are "
        "not separate variables. Function/module/builtin names are not data-flow variables."
    ),
    "order_basis": (
        "Order diff is an LCS over normalized node signatures (kind:first-op) in source order, "
        "excluding entry/exit/join nodes. It reports structural order, not semantic equivalence."
    ),
    "comparison_scope": (
        "Only the listed function bodies. No interprocedural expansion; framework calls and "
        "method dispatch remain unresolved call sites."
    ),
    "equivalence_claim": "none; matching structure would not prove behavioural equivalence",
}


def _load_python_extractor():
    sys.path.insert(0, str(SCRIPTS_DIR))
    import cfg_dfg_python_extract as extractor  # noqa: PLC0415

    return extractor


def _run_go_extractor(file_path: Path, functions: list[str]) -> dict:
    command = [
        "go",
        "run",
        str(SCRIPTS_DIR / "cfg_dfg_go_extract.go"),
        "-file",
        str(file_path),
        "-func",
        ",".join(functions),
    ]
    completed = subprocess.run(command, cwd=REPO_ROOT, text=True, capture_output=True)
    if completed.returncode != 0:
        raise SystemExit(
            "Go CFG/DFG extractor failed:\n"
            + " ".join(command)
            + "\n"
            + completed.stderr
        )
    return json.loads(completed.stdout)


def _rel(path: str | Path) -> str:
    value = Path(path).resolve()
    try:
        return str(value.relative_to(REPO_ROOT))
    except ValueError:
        return str(value)


def _extract_sides() -> tuple[dict, dict]:
    py_file = REPO_ROOT / PAIR["python"]["file"]
    go_file = REPO_ROOT / PAIR["go"]["file"]
    py = _load_python_extractor().extract_file(py_file, PAIR["python"]["functions"])
    go = _run_go_extractor(go_file, PAIR["go"]["functions"])
    py["file"] = PAIR["python"]["file"]
    go["file"] = PAIR["go"]["file"]
    return py, go


def _limit(items: list, limit: int = 12) -> list:
    return items[:limit]


def _order_sequence(nodes: list[dict], include_ids: set[str] | None = None) -> list[dict]:
    sequence = []
    for node in nodes:
        if node["kind"] in {"entry", "exit", "join"}:
            continue
        if include_ids is not None and node["id"] not in include_ids:
            continue
        op = node["ops"][0] if node["ops"] else ""
        sequence.append(
            {
                "sig": f"{node['kind']}:{op}",
                "id": node["id"],
                "line": node["line"],
            }
        )
    return sequence


def _lcs_length(a: list[str], b: list[str]) -> int:
    if not a or not b:
        return 0
    previous = [0] * (len(b) + 1)
    for left in a:
        current = [0]
        for index, right in enumerate(b, start=1):
            if left == right:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(previous[index], current[index - 1]))
        previous = current
    return previous[-1]


def _lcs_diff(label: str, python_seq: list[dict], go_seq: list[dict]) -> dict:
    matcher = difflib.SequenceMatcher(
        a=[item["sig"] for item in python_seq],
        b=[item["sig"] for item in go_seq],
        autojunk=False,
    )
    opcodes = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        opcodes.append(
            {
                "op": tag,
                "python": [item["sig"] for item in python_seq[i1:i2]],
                "go": [item["sig"] for item in go_seq[j1:j2]],
            }
        )
    longest = max(len(python_seq), len(go_seq), 1)
    lcs = _lcs_length(
        [item["sig"] for item in python_seq],
        [item["sig"] for item in go_seq],
    )
    return {
        "label": label,
        "python_length": len(python_seq),
        "go_length": len(go_seq),
        "lcs_length": lcs,
        "ratio": round(lcs / longest, 4),
        "opcodes": opcodes,
        "python_sequence": python_seq,
        "go_sequence": go_seq,
    }


def _var_stats(functions: dict[str, dict]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for fn in functions.values():
        for node in fn["nodes"]:
            for definition in node["defs"]:
                entry = stats.setdefault(
                    definition["name"], {"defs": 0, "uses": 0, "facts": 0, "def_kinds": []}
                )
                entry["defs"] += 1
                entry["def_kinds"].append(definition["kind"])
            for use in node["uses"]:
                entry = stats.setdefault(use["name"], {"defs": 0, "uses": 0, "facts": 0, "def_kinds": []})
                entry["uses"] += 1
        for fact in fn["def_use"]:
            entry = stats.setdefault(fact["var"], {"defs": 0, "uses": 0, "facts": 0, "def_kinds": []})
            entry["facts"] += 1
    for entry in stats.values():
        entry["def_kinds"] = sorted(Counter(entry["def_kinds"]).items())
    return stats


def _counts(functions: dict[str, dict], field: str) -> Counter:
    counter: Counter = Counter()
    for fn in functions.values():
        if field == "node_kind":
            counter.update(node["kind"] for node in fn["nodes"])
        elif field == "edge_kind":
            counter.update(edge["kind"] for edge in fn["edges"])
        elif field == "op":
            for node in fn["nodes"]:
                if node["kind"] not in {"entry", "exit", "join"}:
                    counter.update(node["ops"][:1] or ["none"])
        elif field == "call_resolution":
            counter.update(call["resolution"] for call in fn["calls"])
    return counter


def _count_diff(python: Counter, go: Counter) -> list[dict]:
    rows = []
    for key in sorted(set(python) | set(go)):
        py = python.get(key, 0)
        gv = go.get(key, 0)
        rows.append({"key": key, "python": py, "go": gv, "delta": gv - py})
    return rows


def _function_summary(functions: dict[str, dict]) -> dict[str, dict]:
    return {
        name: {
            "line": fn["line"],
            "nodes": len(fn["nodes"]),
            "edges": len(fn["edges"]),
            "def_use_facts": len(fn["def_use"]),
            "calls": len(fn["calls"]),
            "dynamic_calls": sum(1 for call in fn["calls"] if call["dynamic_dispatch"]),
            "unsupported": len(fn["unsupported"]),
            "coarse": len(fn["coarse"]),
            "reachable_nodes": fn["reachable_nodes"],
        }
        for name, fn in sorted(functions.items())
    }


def _find_region_sequence(fn: dict) -> tuple[list[dict], dict | None]:
    for region in fn.get("regions", []):
        if region["kind"] != "for":
            continue
        ids = set(region["node_ids"])
        # The loop header is not in the body region; prepend it so the sequence
        # starts at the same construct as the Go helper.
        header = next(
            (
                node
                for node in fn["nodes"]
                if node["kind"] == "condition" and node["line"] == region["line"] and "loop" in node["ops"]
            ),
            None,
        )
        if header is not None:
            ids.add(header["id"])
        return _order_sequence(fn["nodes"], ids), region
    return [], None


def _validate_functions(label: str, functions: dict[str, dict]) -> list[str]:
    errors: list[str] = []
    for name, fn in functions.items():
        ids = {node["id"] for node in fn["nodes"]}
        if len(ids) != len(fn["nodes"]):
            errors.append(f"{label}/{name}: duplicate node ids")
        entries = [node for node in fn["nodes"] if node["kind"] == "entry"]
        exits = [node for node in fn["nodes"] if node["kind"] == "exit"]
        if len(entries) != 1:
            errors.append(f"{label}/{name}: expected one entry, found {len(entries)}")
        if len(exits) != 1:
            errors.append(f"{label}/{name}: expected one exit, found {len(exits)}")
        outgoing: dict[str, list[str]] = {node["id"]: [] for node in fn["nodes"]}
        for edge in fn["edges"]:
            if edge["from"] not in ids or edge["to"] not in ids:
                errors.append(
                    f"{label}/{name}: edge endpoint missing ({edge['from']} -> {edge['to']})"
                )
                continue
            outgoing[edge["from"]].append(edge["kind"])
        for node in fn["nodes"]:
            if node["kind"] == "exit" or node["kind"] in {"return", "raise"}:
                continue
            if "break" in node["ops"] or "continue" in node["ops"]:
                continue
            if node["reachable"] and not outgoing[node["id"]]:
                errors.append(f"{label}/{name}: reachable node {node['id']} has no outgoing edge")
            if node["kind"] == "condition" and not (
                {"true", "false", "loop", "loop-exit", "case", "default"} & set(outgoing[node["id"]])
            ):
                errors.append(f"{label}/{name}: condition {node['id']} has no branch edge")
        for fact in fn["def_use"]:
            if fact["use_node"] not in ids:
                errors.append(f"{label}/{name}: def-use use_node missing {fact['use_node']}")
            if fact["def_node"] is not None and fact["def_node"] not in ids:
                errors.append(f"{label}/{name}: def-use def_node missing {fact['def_node']}")
    return errors


def build_artifact() -> dict:
    py, go = _extract_sides()
    py_functions = py["functions"]
    go_functions = go["functions"]
    validation_errors = _validate_functions("python", py_functions) + _validate_functions("go", go_functions)
    if validation_errors:
        raise SystemExit("CFG/DFG extraction validation failed:\n- " + "\n- ".join(validation_errors))

    def_use = {}
    py_vars = _var_stats(py_functions)
    go_vars = _var_stats(go_functions)
    mapped_rows = []
    for py_name, go_name in sorted(PAIR["variable_map"].items()):
        p = py_vars.get(py_name, {"defs": 0, "uses": 0, "facts": 0})
        g = go_vars.get(go_name, {"defs": 0, "uses": 0, "facts": 0})
        counts = (p["defs"], p["uses"], p["facts"])
        go_counts = (g["defs"], g["uses"], g["facts"])
        mapped_rows.append(
            {
                "python": py_name,
                "go": go_name,
                "python_defs": p["defs"],
                "python_uses": p["uses"],
                "python_facts": p["facts"],
                "go_defs": g["defs"],
                "go_uses": g["uses"],
                "go_facts": g["facts"],
                "counts_equal": counts == go_counts,
            }
        )
    def_use["mapped_variables"] = mapped_rows
    def_use["mapped_equal"] = sum(1 for row in mapped_rows if row["counts_equal"])
    def_use["mapped_total"] = len(mapped_rows)
    def_use["python_only"] = [
        {"name": name, **{k: v for k, v in stats.items() if k != "def_kinds"}}
        for name, stats in sorted(py_vars.items())
        if name not in PAIR["variable_map"]
    ]
    def_use["go_only"] = [
        {"name": name, **{k: v for k, v in stats.items() if k != "def_kinds"}}
        for name, stats in sorted(go_vars.items())
        if name not in set(PAIR["variable_map"].values())
    ]

    entry_group = PAIR["function_groups"][0]
    py_entry_name = entry_group["python"][0]
    go_entry_name = entry_group["go_entry"]
    entry_order = _lcs_diff(
        "session detail handler",
        _order_sequence(py_functions[py_entry_name]["nodes"]),
        _order_sequence(go_functions[go_entry_name]["nodes"]),
    )
    region_seq, region = _find_region_sequence(py_functions[py_entry_name])
    go_helper_name = entry_group["go"][1] if len(entry_group["go"]) > 1 else None
    helper_order = None
    if region and go_helper_name:
        helper_order = _lcs_diff(
            "entry-point projection (Python inline for-region vs Go buildEntryPoints)",
            region_seq,
            _order_sequence(go_functions[go_helper_name]["nodes"]),
        )

    node_diff = _count_diff(_counts(py_functions, "node_kind"), _counts(go_functions, "node_kind"))
    edge_diff = _count_diff(_counts(py_functions, "edge_kind"), _counts(go_functions, "edge_kind"))
    op_diff = _count_diff(_counts(py_functions, "op"), _counts(go_functions, "op"))
    call_diff = _count_diff(
        _counts(py_functions, "call_resolution"), _counts(go_functions, "call_resolution")
    )

    structural_python = {
        "functions": _function_summary(py_functions),
        "totals": {
            "functions": len(py_functions),
            "nodes": sum(len(fn["nodes"]) for fn in py_functions.values()),
            "edges": sum(len(fn["edges"]) for fn in py_functions.values()),
            "def_use_facts": sum(len(fn["def_use"]) for fn in py_functions.values()),
            "calls": sum(len(fn["calls"]) for fn in py_functions.values()),
        },
    }
    structural_go = {
        "functions": _function_summary(go_functions),
        "totals": {
            "functions": len(go_functions),
            "nodes": sum(len(fn["nodes"]) for fn in go_functions.values()),
            "edges": sum(len(fn["edges"]) for fn in go_functions.values()),
            "def_use_facts": sum(len(fn["def_use"]) for fn in go_functions.values()),
            "calls": sum(len(fn["calls"]) for fn in go_functions.values()),
        },
    }

    observations = [
        {
            "id": "totals",
            "python": structural_python["totals"],
            "go": structural_go["totals"],
        },
        {
            "id": "entry_order",
            "lcs_length": entry_order["lcs_length"],
            "max_length": max(entry_order["python_length"], entry_order["go_length"]),
            "ratio": entry_order["ratio"],
        },
        {
            "id": "projection_order",
            "lcs_length": helper_order["lcs_length"] if helper_order else None,
            "max_length": max(helper_order["python_length"], helper_order["go_length"]) if helper_order else None,
            "ratio": helper_order["ratio"] if helper_order else None,
        },
        {
            "id": "mapped_variables",
            "equal": def_use["mapped_equal"],
            "total": def_use["mapped_total"],
        },
    ]
    structural_differs = (
        structural_python["totals"]["nodes"] != structural_go["totals"]["nodes"]
        or structural_python["totals"]["edges"] != structural_go["totals"]["edges"]
        or any(row["delta"] != 0 for row in node_diff)
        or any(row["delta"] != 0 for row in edge_diff)
        or entry_order["ratio"] < 1.0
        or (helper_order is not None and helper_order["ratio"] < 1.0)
        or def_use["mapped_equal"] < def_use["mapped_total"]
    )

    artifact = {
        "schema": SCHEMA,
        "scope_id": SCOPE_ID,
        "baseline_ref": BASELINE_REF,
        "pair": PAIR,
        "criteria": CRITERIA,
        "validation": {
            "status": "pass",
            "checks": [
                "edge endpoints exist in the function node set",
                "exactly one entry and one exit node per function",
                "reachable non-terminal nodes have an outgoing edge",
                "condition nodes have at least one branch/loop edge",
                "def-use fact nodes exist",
            ],
            "errors": [],
        },
        "reproduction": {
            "write": "uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py",
            "check": "uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py --check",
        },
        "python": py,
        "go": go,
        "diff": {
            "python": structural_python,
            "go": structural_go,
            "node_kind": node_diff,
            "edge_kind": edge_diff,
            "op_kind": op_diff,
            "call_resolution": call_diff,
            "order": {
                "entry": entry_order,
                "projection": helper_order,
                "python_projection_region": region,
            },
            "def_use": def_use,
            "observations": observations,
            "verdict": {
                "structure": "differs" if structural_differs else "matches-within-criteria",
                "equivalence": "not-assessed",
                "reason": (
                    "Diffs are expected because Go extracts entry-point projection into "
                    "buildEntryPoints (with hoisted getters and a defensive remaining<0 clamp) "
                    "while Python keeps the projection inline; the artifact records the "
                    "difference rather than treating it as a defect or as equivalence."
                )
                if structural_differs
                else "No structural difference was detected within the stated extraction criteria.",
            },
        },
        "claims": {
            "proven": [
                "Both listed function bodies parse and produce CFG nodes/edges with source line anchors.",
                "Every conditional and loop in the listed functions is represented by explicit condition nodes and branch/loop edges within the extracted functions.",
                "Local-variable def-use facts are emitted for both sides with statement-level reaching definitions.",
                "The scoped pair is structurally non-identical under the stated criteria; observed "
                "differences include Go's separate buildEntryPoints helper (hoisted getters and "
                "helper entry/exit) and a defensive remaining<0 clamp absent from Python.",
            ],
            "not_proven": [
                "No behavioural or semantic equivalence is claimed for the handler pair.",
                "No interprocedural CFG/DFG: calls (writeJSON, web.json_response, lookupSession, session methods) are opaque.",
                "Dynamic dispatch, framework routing, JSON serialization, and error text are outside the extraction.",
                "Only one handler pair is covered; no whole-codebase or cross-module CFG/DFG claim.",
                "Python and Go are compared at statement level, not SSA or machine-level data flow.",
            ],
        },
    }
    return artifact


def _format_rows(rows: list[dict]) -> list[str]:
    return [f"| `{row['key']}` | {row['python']} | {row['go']} | {row['delta']:+d} |" for row in rows]


def _opcode_lines(order: dict, limit: int = 8) -> list[str]:
    lines = []
    for opcode in order["opcodes"][:limit]:
        tag = opcode["op"]
        py = ", ".join(opcode["python"]) or "—"
        gv = ", ".join(opcode["go"]) or "—"
        lines.append(f"| {tag} | {py} | {gv} |")
    if len(order["opcodes"]) > limit:
        lines.append(f"| … | {len(order['opcodes']) - limit} more opcode blocks | |")
    return lines


def render_report(artifact: dict) -> str:
    diff = artifact["diff"]
    py_totals = diff["python"]["totals"]
    go_totals = diff["go"]["totals"]
    entry = diff["order"]["entry"]
    projection = diff["order"]["projection"]
    def_use = diff["def_use"]
    lines = [
        "# CFG/DFG differential — P3-CFG scoped pair",
        "",
        f"- Scope: `{artifact['scope_id']}` — `GET /api/sessions/{{session_id}}`",
        f"- Baseline: `{artifact['baseline_ref']}` (lane/cfg-dfg)",
        f"- Python: `{artifact['pair']['python']['file']}` :: `{', '.join(artifact['pair']['python']['functions'])}`",
        f"- Go: `{artifact['pair']['go']['file']}` :: `{', '.join(artifact['pair']['go']['functions'])}`",
        "- Artifact: `go_hive/docs/e2e-assets/cfg-dfg-20261202/cfg-dfg.json`",
        "- This report is generated from the artifact; it is not a behavioural equivalence claim.",
        "",
        "## Extraction criteria",
        "",
        f"- Nodes: {artifact['criteria']['node_basis']}",
        f"- Edges: {artifact['criteria']['edge_basis']}",
        f"- DFG: {artifact['criteria']['def_use_basis']}",
        f"- Order: {artifact['criteria']['order_basis']}",
        f"- Scope: {artifact['criteria']['comparison_scope']}",
        "",
        "## Reproduction",
        "",
        "```bash",
        artifact["reproduction"]["write"],
        artifact["reproduction"]["check"],
        "```",
        "",
        "## Function summary",
        "",
        "| Side | Function | Line | Nodes | Edges | DFG facts | Calls | Dynamic calls |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for side_name, summary in (("Python", diff["python"]), ("Go", diff["go"])):
        for name, fn in summary["functions"].items():
            lines.append(
                f"| {side_name} | `{name}` | {fn['line']} | {fn['nodes']} | {fn['edges']} | "
                f"{fn['def_use_facts']} | {fn['calls']} | {fn['dynamic_calls']} |"
            )
    lines.extend(
        [
            "",
            f"Totals: Python {py_totals['nodes']} nodes / {py_totals['edges']} edges / "
            f"{py_totals['def_use_facts']} facts / {py_totals['calls']} calls; Go "
            f"{go_totals['nodes']} nodes / {go_totals['edges']} edges / "
            f"{go_totals['def_use_facts']} facts / {go_totals['calls']} calls.",
            "",
            f"Graph validation: **{artifact['validation']['status']}** "
            f"({len(artifact['validation']['checks'])} checks: "
            + "; ".join(artifact["validation"]["checks"])
            + ").",
            "",
            "## Node-kind diff",
            "",
            "| Kind | Python | Go | Delta |",
            "|---|---:|---:|---:|",
            *_format_rows(diff["node_kind"]),
            "",
            "## Edge-kind diff",
            "",
            "| Kind | Python | Go | Delta |",
            "|---|---:|---:|---:|",
            *_format_rows(diff["edge_kind"]),
            "",
            "## Order diff — handler entry",
            "",
            f"LCS {entry['lcs_length']} of max({entry['python_length']}, {entry['go_length']}); "
            f"ratio {entry['ratio']:.4f}. Signatures are `node-kind:first-op`.",
            "",
            "| Opcode | Python | Go |",
            "|---|---|---|",
            *_opcode_lines(entry),
            "",
        ]
    )
    if projection:
        lines.extend(
            [
                "## Order diff — entry-point projection",
                "",
                "Python inline `for` region vs Go `buildEntryPoints`. The region starts at the "
                "loop condition node; Go helper entry/exit/join nodes are excluded by the same rule.",
                "",
                f"LCS {projection['lcs_length']} of max({projection['python_length']}, {projection['go_length']}); "
                f"ratio {projection['ratio']:.4f}.",
                "",
                "Go hoists five session getters (`AvailableTriggers`, `TriggerNextFire`, "
                "`TriggerFireStats`, `NowMonotonic`, `NowWall`) plus the output-slice allocation "
                "before its range loop; Python evaluates the getters inside the loop. The leading "
                "inserted Go assignments in the opcode table are that hoist, not missing Python "
                "statements.",
                "",
                "| Opcode | Python | Go |",
                "|---|---|---|",
                *_opcode_lines(projection),
                "",
            ]
        )
    lines.extend(
        [
            "## DFG mapped variables",
            "",
            "Only the curated variable map is compared. Counts are definition occurrences, use "
            "occurrences, and emitted reaching-definition facts, not SSA equivalence.",
            "",
            "| Python | Go | Py defs/uses/facts | Go defs/uses/facts | Counts equal |",
            "|---|---|---:|---:|---|",
        ]
    )
    for row in def_use["mapped_variables"]:
        lines.append(
            f"| `{row['python']}` | `{row['go']}` | {row['python_defs']}/{row['python_uses']}/{row['python_facts']} | "
            f"{row['go_defs']}/{row['go_uses']}/{row['go_facts']} | "
            f"{'yes' if row['counts_equal'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            f"Mapped variables with equal counts: {def_use['mapped_equal']}/{def_use['mapped_total']}. "
            f"Unmapped Python names: {len(def_use['python_only'])}; unmapped Go names: {len(def_use['go_only'])}.",
            "",
            "Visible count differences are structural: Go defines `remaining` twice (initial value "
            "plus the `remaining < 0` clamp) where Python defines it once; Go has a second "
            "`session` definition because the helper takes it as a parameter; Go uses `data` one "
            "fewer time because it passes the map to `writeJSON` while Python returns it. These are "
            "recorded, not judged as defects.",
            "",
            "## Proven / not proven",
            "",
            "**Proven for this scoped pair**",
            "",
            *[f"- {item}" for item in artifact["claims"]["proven"]],
            "",
            "**Not proven**",
            "",
            *[f"- {item}" for item in artifact["claims"]["not_proven"]],
            "",
            "## Limitations",
            "",
            "- Extraction is AST/statement level; it does not model exceptions, goroutine/asyncio "
            "scheduling, or JSON serialization behaviour.",
            "- Function calls are opaque. `writeJSON`/`web.json_response`, `lookupSession`/"
            "`manager.get_session`, and session methods are unresolved call sites.",
            "- Python `getattr`/attribute chains and Go selectors are recorded on the base local "
            "identifier only; field/key flow is not tracked.",
            "- The Go port decomposes entry-point projection into `buildEntryPoints`; the Python "
            "side keeps it inline. The per-function diff reflects that decomposition.",
            "- No dynamic dispatch, interface implementation, or reflection resolution is attempted.",
            "",
            f"Verdict: **structure={diff['verdict']['structure']}**, "
            f"**equivalence={diff['verdict']['equivalence']}**. {diff['verdict']['reason']}",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    check = "--check" in argv[1:]
    artifact = build_artifact()
    artifact_text = json.dumps(artifact, indent=2, sort_keys=True) + "\n"
    report_text = render_report(artifact)
    if not report_text.endswith("\n"):
        report_text += "\n"

    if check:
        problems = []
        if not ARTIFACT_PATH.exists():
            problems.append(f"missing {ARTIFACT_PATH}")
        elif ARTIFACT_PATH.read_text(encoding="utf-8") != artifact_text:
            problems.append(f"stale {ARTIFACT_PATH}")
        if not REPORT_PATH.exists():
            problems.append(f"missing {REPORT_PATH}")
        elif REPORT_PATH.read_text(encoding="utf-8") != report_text:
            problems.append(f"stale {REPORT_PATH}")
        if problems:
            print("CFG/DFG evidence check FAILED:")
            for problem in problems:
                print(f"- {problem}")
            return 1
        print("CFG/DFG evidence check OK")
        return 0

    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_PATH.write_text(artifact_text, encoding="utf-8")
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"wrote {ARTIFACT_PATH.relative_to(REPO_ROOT)}")
    print(f"wrote {REPORT_PATH.relative_to(REPO_ROOT)}")
    print(
        "python nodes/edges/facts: "
        f"{artifact['diff']['python']['totals']['nodes']}/"
        f"{artifact['diff']['python']['totals']['edges']}/"
        f"{artifact['diff']['python']['totals']['def_use_facts']}; "
        "go nodes/edges/facts: "
        f"{artifact['diff']['go']['totals']['nodes']}/"
        f"{artifact['diff']['go']['totals']['edges']}/"
        f"{artifact['diff']['go']['totals']['def_use_facts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
