#!/usr/bin/env python3
"""Compare the live Python and Go session tool surfaces.

Inputs are the raw dumps produced by audit_capture.py / py_registry_probe.py /
go_audit_dump_test.go / go_reflection_dump_test.go. Output is the machine
matrix behind REPORT.md: every Python tool and every Go tool gets exactly one
disposition.

Normalization (the repo's documented rules, docs/tool-contract-diff.md
§14.1/§18.6):
  * strip pydantic ``title`` keys;
  * strip CONTEXT_PARAMS (agent_id, colony_id, data_dir, principal, profile,
    profile_display_name, session_cwd) from properties and required;
  * empty ``required`` == absent;
  * numeric equivalence (25.0 == 25).
Description comparison is verbatim; no description normalization is claimed.

Usage:
    python3 compare_surfaces.py --raw <dir> --out matrix.json
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONTEXT_PARAMS = {
    "agent_id",
    "colony_id",
    "data_dir",
    "principal",
    "profile",
    "profile_display_name",
    "session_cwd",
}


def normalize_schema(value: Any) -> Any:
    if isinstance(value, dict):
        out = {key: normalize_schema(item) for key, item in value.items() if key != "title"}
        properties = out.get("properties")
        if isinstance(properties, dict):
            for name in CONTEXT_PARAMS:
                properties.pop(name, None)
        required = out.get("required")
        if isinstance(required, list):
            kept = [item for item in required if item not in CONTEXT_PARAMS]
            if kept:
                out["required"] = kept
            else:
                out.pop("required", None)
        return out
    if isinstance(value, list):
        return [normalize_schema(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def tool_map(tools: list[dict]) -> dict[str, dict]:
    return {tool["function"]["name"]: tool["function"] for tool in tools}


def _residual_reason(py_schema: Any, go_schema: Any) -> str:
    py_props = (py_schema or {}).get("properties") or {}
    go_props = (go_schema or {}).get("properties") or {}
    extra_context = sorted(set(py_props) & CONTEXT_PARAMS - set(go_props))
    if extra_context:
        return "context_param_reference_layer: " + ",".join(extra_context)
    if isinstance(go_schema, dict) and isinstance(py_schema, dict):
        if "required" in go_schema and not (go_schema.get("required") or []) and "required" not in py_schema:
            return "empty_required_materialized"
    return "other_representation"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    raw = args.raw
    py_session = load(raw / "python-session.json")
    go_session = load(raw / "go-session.json")
    py_registry = load(raw / "python-registry.json")
    go_registry = load(raw / "go-registry.json")
    go_reflection = load(raw / "go-reflection.json")

    py_eager = tool_map(py_session["initial_tools"])
    py_loaded = tool_map(py_session["loaded_tools"])
    py_searchable = set(py_session["inventory"]["searchable"])
    py_disabled = set(py_session["inventory"]["disabled"])
    py_unavailable = set(py_session["inventory"]["unavailable"])
    py_catalogue = {
        tool["name"]: tool
        for server in py_session["catalogue"]["mcp_servers"]
        for tool in server["tools"]
    }
    py_lifecycle = py_registry["lifecycle"]
    py_reflection = py_registry["reflection"]

    go_live = tool_map(go_session["loaded_tools"])
    go_inventory = go_session["inventory"]
    go_registry_map = {row["name"]: row for row in go_registry["registry"]}
    go_reflection_map = {row["name"]: row for row in go_reflection["reflection"]}

    # Python reference per name. The request layer wins over the catalogue
    # layer, exactly as the frozen-contract loader does.
    python: dict[str, dict] = {}
    for name, tool in py_eager.items():
        python[name] = {
            "where": ["eager"],
            "description": tool.get("description") or "",
            "schema": tool.get("parameters"),
            "callable": True,
            "advertised": True,
        }
    for name in py_searchable:
        tool = py_loaded[name]
        entry = python.setdefault(
            name,
            {
                "where": ["searchable"],
                "description": tool.get("description") or "",
                "schema": tool.get("parameters"),
                "callable": True,
                "advertised": True,
            },
        )
        if "searchable" not in entry["where"]:
            entry["where"].append("searchable")
    for name in py_disabled:
        tool = py_catalogue.get(name) or {}
        python.setdefault(
            name,
            {
                "where": ["disabled"],
                "description": tool.get("description") or "",
                "schema": tool.get("input_schema"),
                "callable": False,
                "advertised": True,
            },
        )
    for name in py_unavailable:
        python.setdefault(
            name,
            {
                "where": ["unavailable"],
                "description": "",
                "schema": None,
                "callable": False,
                "advertised": True,
            },
        )
    for name, tool in py_lifecycle.items():
        entry = python.setdefault(
            name,
            {
                "where": ["lifecycle_catalogue"],
                "description": tool["description"],
                "schema": tool["parameters"],
                "callable": False,
                "advertised": False,
            },
        )
        if "lifecycle_catalogue" not in entry["where"]:
            entry["where"].append("lifecycle_catalogue")
    for name, tool in py_reflection.items():
        python[name] = {
            "where": ["reflection_side_agent"],
            "description": tool["description"],
            "schema": tool["parameters"],
            "callable": False,
            "advertised": False,
        }

    # Go target per name. Live request definitions win over registry-only
    # definitions (e.g. write_skill vs the skills package copy).
    go: dict[str, dict] = {}
    for name, tool in go_live.items():
        go[name] = {
            "where": ["flat_live"],
            "description": tool.get("description") or "",
            "schema": tool.get("parameters"),
            "model_visible": True,
        }
    for name, row in go_registry_map.items():
        go.setdefault(
            name,
            {
                "where": ["registry_grouped" if name not in go_live else "flat_live"],
                "description": row["description"],
                "schema": row["parameters"],
                "model_visible": name in go_live,
            },
        )
    for name, row in go_reflection_map.items():
        go[name] = {
            "where": ["reflection_side_agent"],
            "description": row["description"],
            "schema": row["parameters"],
            "model_visible": False,
        }

    # Disposition for every Python-only name. These are the dispositions the
    # live inventory reports for the default queen_growth DM profile.
    python_only_disposition = {
        "adjust_sender": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "list_senders": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "list_suppressed": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "pick_sender": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "send_campaign": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "send_from_sender": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "sender_history": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "setup_email_sender": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "suppress_recipient": ("upstream-disabled-or-out-of-scope", "upstream-unavailable: email-sender MCP server not registered in the disposable home; Go gates the grouped sender suite off by default"),
        "csv_sql": ("upstream-disabled-or-out-of-scope", "upstream-disabled MCP catalogue row; Go keeps the Tool Library row and does not register a DuckDB executor"),
        "search_timeline": ("upstream-disabled-or-out-of-scope", "feature-gated off by default (HIVE_MEMORY_TIMELINE unset); Go implements it behind the same gate"),
        "delete_memory_file": ("outside-session", "reflection side-agent tool; Go memory.ReflectionTools is byte-identical but is never in the session catalogue"),
        "list_memory_files": ("outside-session", "reflection side-agent tool; Go memory.ReflectionTools is byte-identical but is never in the session catalogue"),
        "read_memory_file": ("outside-session", "reflection side-agent tool; Go memory.ReflectionTools is byte-identical but is never in the session catalogue"),
        "write_memory_file": ("outside-session", "reflection side-agent tool; Go memory.ReflectionTools is byte-identical but is never in the session catalogue"),
    }

    rows = []
    counts = {
        "shared_raw": 0,
        "shared_normalized": 0,
        "go_extension": 0,
        "upstream_disabled_or_out_of_scope": 0,
        "outside_session": 0,
        "true_missing": 0,
    }
    raw_residuals = []
    semantic_residuals = []
    true_gaps = []

    for name in sorted(set(python) | set(go)):
        py = python.get(name)
        target = go.get(name)
        if py is not None and target is not None:
            desc_equal = py["description"] == target["description"]
            raw_equal = py["schema"] == target["schema"]
            norm_equal = normalize_schema(py["schema"]) == normalize_schema(target["schema"])
            if py["where"] == ["reflection_side_agent"] and target["where"] == ["reflection_side_agent"]:
                classification = "outside-session"
                counts["outside_session"] += 1
            elif raw_equal and desc_equal:
                classification = "shared-raw"
                counts["shared_raw"] += 1
            elif norm_equal and desc_equal:
                classification = "shared-normalized"
                counts["shared_normalized"] += 1
                raw_residuals.append(
                    {
                        "tool": name,
                        "kind": "schema-representation",
                        "reason": _residual_reason(py["schema"], target["schema"]),
                    }
                )
            else:
                classification = "true-missing"
                counts["true_missing"] += 1
                true_gaps.append(name)
                semantic_residuals.append(
                    {
                        "tool": name,
                        "description_equal": desc_equal,
                        "raw_schema_equal": raw_equal,
                        "normalized_schema_equal": norm_equal,
                    }
                )
            rows.append(
                {
                    "name": name,
                    "classification": classification,
                    "python_where": py["where"],
                    "go_where": target["where"],
                    "python_callable": py["callable"],
                    "go_model_visible": target["model_visible"],
                    "description_equal": desc_equal,
                    "schema_raw_equal": raw_equal,
                    "schema_normalized_equal": norm_equal,
                }
            )
            continue

        if py is not None:
            classification, note = python_only_disposition.get(
                name, ("true-missing", "no Go implementation or equivalent found")
            )
            if classification == "upstream-disabled-or-out-of-scope":
                counts["upstream_disabled_or_out_of_scope"] += 1
            elif classification == "outside-session":
                counts["outside_session"] += 1
            else:
                counts["true_missing"] += 1
                true_gaps.append(name)
            rows.append(
                {
                    "name": name,
                    "classification": classification,
                    "python_where": py["where"],
                    "go_where": [],
                    "python_callable": py["callable"],
                    "go_model_visible": False,
                    "description_equal": None,
                    "schema_raw_equal": None,
                    "schema_normalized_equal": None,
                    "note": note,
                }
            )
            continue

        # Go-only.
        classification = "go-extension"
        counts["go_extension"] += 1
        if target["where"] == ["registry_grouped"]:
            extension_kind = "grouped-module"
        elif name.startswith("browser_"):
            extension_kind = "browser-flat-alias"
        elif name.startswith("similarweb_v5_"):
            extension_kind = "similarweb-flat-alias"
        else:
            extension_kind = "flat-catalogue-extension"
        rows.append(
            {
                "name": name,
                "classification": classification,
                "extension_kind": extension_kind,
                "python_where": [],
                "go_where": target["where"],
                "python_callable": False,
                "go_model_visible": target["model_visible"],
                "description_equal": None,
                "schema_raw_equal": None,
                "schema_normalized_equal": None,
                "note": (
                    "grouped integration module; registry-only, not model-visible in flat mode"
                    if target["where"] == ["registry_grouped"]
                    else "flat lazy loadable; not in the Python queen_growth surface"
                ),
            }
        )

    shared = [row for row in rows if row["classification"].startswith("shared")]
    shared_descriptions = sum(1 for row in shared if row["description_equal"])
    shared_raw = sum(1 for row in shared if row["schema_raw_equal"])
    shared_norm = sum(1 for row in shared if row["schema_normalized_equal"])

    # Session-visible (eager + searchable after loading) is the surface a
    # default queen_growth DM can call; report it separately from the full
    # union, because disabled/unavailable/catalogue rows are not callable.
    session_names = {
        name
        for name, entry in python.items()
        if entry["callable"] and "reflection_side_agent" not in entry["where"]
    }
    session_shared = [row for row in shared if row["name"] in session_names]
    session_raw = sum(1 for row in session_shared if row["schema_raw_equal"])
    session_norm = sum(1 for row in session_shared if row["schema_normalized_equal"])
    session_desc = sum(1 for row in session_shared if row["description_equal"])

    go_flat = [name for name, entry in go.items() if entry["where"] == ["flat_live"]]
    go_grouped = [name for name, entry in go.items() if entry["where"] == ["registry_grouped"]]

    matrix = {
        "schema_version": "1.0",
        "kind": "hive-tool-surface-audit",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "normalization": {
            "description": "verbatim (no normalization claimed)",
            "schema": "strip pydantic title; strip CONTEXT_PARAMS; empty required == absent; numeric equivalence (25.0 == 25)",
            "context_params": sorted(CONTEXT_PARAMS),
            "rule_source": "go_hive/docs/tool-contract-diff.md §14.1/§18.6",
        },
        "surfaces": {
            "python": {
                "total": len(python),
                "eager": len(py_eager),
                "searchable": len(py_searchable),
                "disabled": len(py_disabled),
                "unavailable": len(py_unavailable),
                "lifecycle_catalogue_only": len(
                    [name for name, entry in python.items() if entry["where"] == ["lifecycle_catalogue"]]
                ),
                "reflection_side_agent": len(py_reflection),
                "callable_session": len(session_names),
                "first_request_eager_names": [tool["function"]["name"] for tool in py_session["initial_tools"]],
                "searchable_reminder": py_session["initial_searchable_reminder"],
            },
            "go": {
                "total": len(go),
                "flat_live": len(go_flat),
                "flat_eager": len(go_session["initial_tools"]),
                "flat_lazy": len(go_session["inventory"]["searchable"]),
                "registry_grouped": len(go_grouped),
                "model_visible_first_request": len(go_session["initial_tools"]),
                "searchable_reminder": go_session["initial_searchable_reminder"],
                "inventory": go_inventory,
            },
        },
        "counts": {
            "python_total": len(python),
            "go_total": len(go),
            "go_session_total": len(go) - len(go_reflection_map),
            "go_outside_session": len(go_reflection_map),
            "shared": len(shared),
            "shared_raw": shared_raw,
            "shared_normalized": shared_norm,
            "shared_descriptions_verbatim": shared_descriptions,
            "session_callable_shared": len(session_shared),
            "session_callable_raw": session_raw,
            "session_callable_normalized": session_norm,
            "session_callable_descriptions": session_desc,
            "go_extension": counts["go-extension"] if "go-extension" in counts else counts["go_extension"],
            "upstream_disabled_or_out_of_scope": counts["upstream_disabled_or_out_of_scope"],
            "outside_session": counts["outside_session"],
            "true_missing": counts["true_missing"],
        },
        "classification_counts": counts,
        "availability_parity": {
            "first_request_names_equal": [
                tool["function"]["name"] for tool in py_session["initial_tools"]
            ]
            == [tool["function"]["name"] for tool in go_session["initial_tools"]],
            "first_request_order_equal": [
                tool["function"]["name"] for tool in py_session["initial_tools"]
            ]
            == [tool["function"]["name"] for tool in go_session["initial_tools"]],
            "searchable_reminder_equal": sorted(py_session["initial_searchable_reminder"])
            == sorted(go_session["initial_searchable_reminder"]),
            "python_searchable_count": len(py_searchable),
            "go_searchable_count": len(go_session["inventory"]["searchable"]),
            "python_disabled_count": len(py_disabled),
            "go_disabled_count": len(go_session["inventory"]["disabled"]),
            "python_unavailable_count": len(py_unavailable),
            "go_unavailable_count": len(go_session["inventory"]["unavailable"]),
        },
        "true_gaps": true_gaps,
        "raw_representation_residuals": raw_residuals,
        "semantic_residuals": semantic_residuals,
        "python_only": [row for row in rows if not row["python_where"] == [] and not row["go_where"]],
        "go_only": [row for row in rows if not row["go_where"] == [] and not row["python_where"]],
        "rows": rows,
    }
    # Keep the summary lists small in the report; the rows carry the full data.
    matrix["python_only"] = [row for row in rows if row["python_where"] and not row["go_where"]]
    matrix["go_only"] = [row for row in rows if row["go_where"] and not row["python_where"]]

    args.out.write_text(json.dumps(matrix, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "python": len(python),
                "go": len(go),
                "shared": len(shared),
                "shared_raw": shared_raw,
                "shared_normalized": shared_norm,
                "descriptions": shared_descriptions,
                "session_callable": len(session_shared),
                "session_raw": session_raw,
                "session_normalized": session_norm,
                "go_extension": counts["go_extension"],
                "upstream": counts["upstream_disabled_or_out_of_scope"],
                "outside_session": counts["outside_session"],
                "true_missing": counts["true_missing"],
                "raw_residuals": [row["tool"] for row in raw_residuals],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
