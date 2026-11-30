#!/usr/bin/env python3
"""Build a bounded per-tool contract parity matrix for the integration surface.

The matrix raises the evidence one level above ``integration-provider-matrix``
(static name presence): for every one of the 865 Python provider tools in
``go_hive/docs/integration-surface.json`` it compares the *published contract
fields that both sides expose*:

  * tool / action name,
  * the provider module's action set,
  * required input-schema keys,
  * optional input-schema keys,
  * ``Literal[...]`` value sets (Python) against ``enum`` lists (Go).

It does **not** compute runtime behaviour. ``contract_parity`` is
``computed_bounded`` for the fields above; ``runtime_behavior`` stays
``not_computed`` on every row and at the top level, and ``integration_parity``
stays ``not_computed``. A contract-aligned row is not evidence of equivalent
execution, response shape, side effects, credential handling or test coverage.

Data sources:
  * Python: ``go_hive/docs/integration-surface.json`` anchors, re-parsed with
    ``ast`` to read each ``@mcp.tool`` function's signature.
  * Go: the effective integration catalog, dumped by ``go test`` through an
    in-memory overlay file (nothing is written into the checkout). The dump
    calls every zero-argument registry constructor under
    ``go_hive/go-hive/internal/tools/integrations`` so new batches are picked
    up without editing provider code.

Design rules:
  * Rows are ordered by tool name; no wall-clock timestamp; ``sort_keys=True``
    output makes ``--check`` a byte comparison.
  * Harness-injected context parameters (``agent_id``, ``session_id``,
    ``workspace_id``, ``session_cwd``) are excluded from a row only when Go
    does not publish them at all; the exclusion is recorded per row.
  * A Go action that resolves to conflicting metadata in more than one
    registry makes the row ``contract_unverifiable`` instead of picking one.
  * Every row carries a unique verdict from ``STATUSES``; the generator exits
    nonzero on an unclassified row.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SURFACE_REL = Path("go_hive/docs/integration-surface.json")
STATIC_MATRIX_REL = Path("go_hive/docs/integration-provider-matrix.json")
ARTIFACT_REL = Path("go_hive/docs/integration-contract-parity.json")
REPORT_REL = Path("go_hive/docs/integration-contract-parity.md")
GENERATOR_REL = "go_hive/scripts/gen_integration_contract_parity.py"
GO_ROOT_REL = Path("go_hive/go-hive")
INTEGRATIONS_REL = GO_ROOT_REL / "internal/tools/integrations"

EXPECTED_PROVIDER_TOOLS = 865
EXPECTED_SENTINELS = 1
EXPECTED_OUT_OF_SCOPE = 2
EXPECTED_GO_MISSING = 0
SENTINEL_NAME = "__aden_verified_manifest"
MATRIX_KIND = "generated_contract_parity"
CONTRACT_PARITY = "computed_bounded"
RUNTIME_BEHAVIOR = "not_computed"
INTEGRATION_PARITY = "not_computed"

STATUSES = ("contract_aligned", "contract_diff", "contract_unverifiable", "out_of_scope")

# Harness context parameters. These are injected by the Python runtime (or the
# Go session) rather than supplied by the model, so a Go schema that omits one
# is not a provider-contract difference. The exclusion is per row and only
# applies when Go does not publish the key at all.
CONTEXT_PARAMS = ("agent_id", "session_cwd", "session_id", "workspace_id")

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

# Differences that are structural, not missing metadata. A row is listed here
# only when the computed diff matches this exact signature; any different or
# additional diff keeps `contract_diff` without a reason, and check_payload
# refuses to publish it until someone documents it.
STRUCTURAL_DIFFS: dict[str, dict] = {
    "cloudflare_create_firewall_rule": {
        "reason": (
            "Python names the firewall-policy argument `action`; every multi-action Go integration "
            "tool reserves `action` for the action selector. integrationkit.Tool.Schema publishes the "
            "selector and ignores a provider property of the same name, so the Go action publishes "
            "the same argument as `rule_action`. Renaming the selector would change a catalog-wide "
            "public contract; this row remains a contract_diff."
        ),
        "evidence": [
            "go_hive/go-hive/internal/tools/integrationkit/catalog.go:69",
            "go_hive/go-hive/internal/tools/integrations/cloudflare/catalog_security.go:84",
        ],
        "diffs": [
            {"field": "required_keys", "python_only": ["action"], "go_only": ["rule_action"]},
        ],
    },
}

TYPE_MAP = {
    "str": "string",
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "list": "array",
    "dict": "object",
    "List": "array",
    "Dict": "object",
}


class ContractError(Exception):
    """A row cannot be parsed into a contract comparison."""


def dumps(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def _surface_payload(repo: Path) -> dict:
    path = repo / SURFACE_REL
    return json.loads(path.read_text(encoding="utf-8"))


def _surface_digest(rows: list[dict]) -> str:
    source = "".join(
        f"{row['name']}\t{row['anchor']}\n" for row in sorted(rows, key=lambda r: (r["name"], r["anchor"]))
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _static_matrix(repo: Path) -> dict:
    path = repo / STATIC_MATRIX_REL
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Go catalog dump
# ---------------------------------------------------------------------------

_REGISTRY_FUNC = re.compile(
    r"^func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*\*\s*(?:integrationkit\.)?Registry\b",
    re.MULTILINE,
)


def _zero_arg_variadic(params: str) -> bool:
    """True when every parameter is variadic (so a zero-argument call compiles)."""
    text = params.strip()
    if not text:
        return True
    return all("..." in part for part in text.split(","))


def _go_files(directory: Path) -> list[Path]:
    return [
        path
        for path in sorted(directory.glob("*.go"))
        if not path.name.endswith("_test.go") and not path.name.startswith(".")
    ]


def constructor_expressions(repo: Path) -> tuple[list[str], list[tuple[str, str, list[str]]]]:
    """Discover zero-argument registry constructors.

    Returns ``(root_calls, domain_packages)`` where ``domain_packages`` is a
    list of ``(import_alias, import_path, [call, ...])``.
    """
    go_root = repo / GO_ROOT_REL
    module = ""
    for line in (go_root / "go.mod").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^module\s+(\S+)", line)
        if match:
            module = match.group(1)
            break
    if not module:
        raise ContractError(f"go.mod has no module directive: {go_root / 'go.mod'}")

    integrations = repo / INTEGRATIONS_REL
    if not integrations.is_dir():
        raise ContractError(f"integration package not found: {integrations}")

    root_calls: list[str] = []
    for path in _go_files(integrations):
        text = path.read_text(encoding="utf-8", errors="replace")
        for name, params in _REGISTRY_FUNC.findall(text):
            if not _zero_arg_variadic(params):
                continue
            call = f"{name}()"
            if call not in root_calls:
                root_calls.append(call)

    domain: list[tuple[str, str, list[str]]] = []
    for directory in sorted(integrations.iterdir()):
        if not directory.is_dir() or directory.name.startswith((".", "_")):
            continue
        calls: list[str] = []
        for path in _go_files(directory):
            text = path.read_text(encoding="utf-8", errors="replace")
            for name, params in _REGISTRY_FUNC.findall(text):
                if not name[:1].isupper() or not _zero_arg_variadic(params):
                    continue
                call = f"{name}()"
                if call not in calls:
                    calls.append(call)
        if not calls:
            continue
        alias = "cp_" + re.sub(r"\W", "_", directory.name)
        import_path = f"{module}/internal/tools/integrations/{directory.name}"
        domain.append((alias, import_path, calls))

    if not root_calls and not domain:
        raise ContractError("no Go registry constructors discovered")
    return root_calls, domain


def render_go_dump(repo: Path) -> str:
    root_calls, domain = constructor_expressions(repo)
    root_calls = sorted(root_calls, key=lambda call: (call != "New()", call))
    imports = "\n".join(f'\t{alias} "{path}"' for alias, path, _ in domain)
    if imports:
        imports = "\n" + imports
    expressions = [f"\t\t{call}," for call in root_calls]
    for alias, _, calls in domain:
        expressions.extend(f"\t\t{alias}.{call}," for call in calls)
    body = "\n".join(expressions)
    return f'''package integrations

import (
\t"encoding/json"
\t"os"
\t"testing"
{imports}
)

// TestIntegrationContractParityDump is injected with `go test -overlay` by
// go_hive/scripts/gen_integration_contract_parity.py; it is never written to
// the checkout.
func TestIntegrationContractParityDump(t *testing.T) {{
\tout := os.Getenv("INTEGRATION_CONTRACT_PARITY_OUT")
\tif out == "" {{
\t\tt.Fatal("INTEGRATION_CONTRACT_PARITY_OUT is not set")
\t}}
\tregistries := []*Registry{{
{body}
\t}}
\ttools := make([]*Tool, 0, 2048)
\tfor _, registry := range registries {{
\t\ttools = append(tools, registry.Tools()...)
\t}}
\tdata, err := json.Marshal(tools)
\tif err != nil {{
\t\tt.Fatalf("marshal integration catalog: %v", err)
\t}}
\tif err := os.WriteFile(out, data, 0o644); err != nil {{
\t\tt.Fatalf("write integration catalog: %v", err)
\t}}
}}
'''


_GO_CACHE: dict[str, list[dict]] = {}


def load_go_catalog(repo: Path = REPO_ROOT, *, refresh: bool = False) -> list[dict]:
    """Return the effective Go integration catalog (deduplicated tools)."""
    key = str(repo.resolve())
    if not refresh and key in _GO_CACHE:
        return _GO_CACHE[key]

    go_root = repo / GO_ROOT_REL
    source = render_go_dump(repo)
    with tempfile.TemporaryDirectory(prefix="integration-contract-parity-") as tmp:
        tmp_path = Path(tmp)
        dump_path = tmp_path / "catalog.json"
        overlay_path = tmp_path / "overlay.json"
        overlay_path.write_text(
            json.dumps(
                {
                    "Replace": {
                        str((repo / INTEGRATIONS_REL / "contract_parity_dump_test.go").resolve()): str(
                            tmp_path / "contract_parity_dump_test.go"
                        )
                    }
                }
            ),
            encoding="utf-8",
        )
        (tmp_path / "contract_parity_dump_test.go").write_text(source, encoding="utf-8")
        env = {
            **dict(os.environ),
            "INTEGRATION_CONTRACT_PARITY_OUT": str(dump_path),
        }
        try:
            result = subprocess.run(
                [
                    "go",
                    "test",
                    "-overlay",
                    str(overlay_path),
                    "-run",
                    "^TestIntegrationContractParityDump$",
                    "-count=1",
                    "./internal/tools/integrations",
                ],
                cwd=go_root,
                capture_output=True,
                text=True,
                env=env,
                timeout=600,
            )
        except FileNotFoundError as exc:
            raise ContractError("go binary not found on PATH; the Go catalog dump requires the Go toolchain") from exc
        except subprocess.TimeoutExpired as exc:
            raise ContractError("go test catalog dump timed out after 600s") from exc
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip()
            raise ContractError(f"go test catalog dump failed (exit {result.returncode}):\n{output[-4000:]}")
        if not dump_path.is_file():
            raise ContractError("go test catalog dump produced no output file")
        try:
            tools = json.loads(dump_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ContractError(f"Go catalog dump is not valid JSON: {exc}") from exc

    if not isinstance(tools, list) or not tools:
        raise ContractError("Go catalog dump is empty or not a list")
    _GO_CACHE[key] = tools
    return tools


def index_go_catalog(tools: list[dict]) -> tuple[dict[str, dict], dict[str, set[str]], list[str]]:
    """Index actions by name.

    Returns ``(bindings, tool_actions, conflicts)``. ``bindings[name]`` is
    ``{"tool": str, "action": dict, "binding_count": int}`` for a unique
    action name; differing metadata under the same name is reported in
    ``conflicts`` and the row must stay unverifiable.
    """
    by_name: dict[str, list[tuple[str, str]]] = defaultdict(list)
    tool_actions: dict[str, set[str]] = defaultdict(set)
    for tool in tools:
        tool_name = tool.get("Name") or ""
        actions = tool.get("Actions") or []
        for action in actions:
            action_name = action.get("Name")
            if not isinstance(action_name, str) or not action_name:
                raise ContractError(f"Go tool {tool_name!r} has an action without a name")
            by_name[action_name].append((tool_name, json.dumps(action, sort_keys=True)))
            tool_actions[tool_name].add(action_name)

    bindings: dict[str, dict] = {}
    conflicts: list[str] = []
    for name, entries in by_name.items():
        unique = sorted(set(entries))
        metadata = {payload for _, payload in unique}
        tools_for_name = sorted({tool for tool, _ in unique})
        if len(metadata) != 1 or len(tools_for_name) != 1:
            conflicts.append(name)
            continue
        bindings[name] = {
            "tool": tools_for_name[0],
            "action": json.loads(unique[0][1]),
            "binding_count": len(unique),
        }
    return bindings, dict(tool_actions), sorted(conflicts)


# ---------------------------------------------------------------------------
# Python contract extraction
# ---------------------------------------------------------------------------

_LITERAL = re.compile(r"^Literal\[(.*)\]$", re.DOTALL)


def _literal_values(annotation: str) -> list | None:
    match = _LITERAL.match(annotation.strip())
    if not match:
        return None
    try:
        values = ast.literal_eval("[" + match.group(1) + "]")
    except (ValueError, SyntaxError) as exc:
        raise ContractError(f"cannot parse Literal annotation {annotation!r}: {exc}") from exc
    if not isinstance(values, list):
        raise ContractError(f"Literal annotation {annotation!r} did not produce a list")
    return values


def normalize_type(annotation: str) -> str | None:
    """Map a Python annotation to a JSON-schema type (informational only)."""
    text = annotation.strip()
    if not text:
        return None
    if text.startswith("Optional[") and text.endswith("]"):
        text = text[len("Optional[") : -1]
    if "|" in text:
        parts = [part.strip() for part in text.split("|") if part.strip() not in ("None",)]
        text = parts[0] if parts else "str"
    if text.startswith(("list[", "List[", "Sequence[")):
        return "array"
    if text.startswith(("dict[", "Dict[", "Mapping[")):
        return "object"
    return TYPE_MAP.get(text.split("[", 1)[0])


def parse_python_tool(repo: Path, row: dict) -> dict:
    """Read one ``@mcp.tool`` function signature from its surface anchor."""
    anchor = row.get("anchor", "")
    path_text, _, line_text = anchor.rpartition(":")
    if not path_text or not line_text.isdigit():
        raise ContractError(f"malformed surface anchor {anchor!r}")
    path = repo / path_text
    if not path.is_file():
        raise ContractError(f"surface file missing: {path_text}")
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as exc:
        raise ContractError(f"cannot parse {path_text}: {exc}") from exc

    target_line = int(line_text)
    matches = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(getattr(decorator, "lineno", None) == target_line for decorator in node.decorator_list)
    ]
    if len(matches) != 1:
        raise ContractError(f"anchor {anchor!r} resolves to {len(matches)} function definitions")
    node = matches[0]
    if not any("mcp.tool" in ast.unparse(decorator) for decorator in node.decorator_list):
        raise ContractError(f"anchor {anchor!r} does not point at an @mcp.tool decorator")

    args = list(node.args.posonlyargs) + list(node.args.args)
    no_default = object()
    # Rebuild with a sentinel so an explicit ``= None`` is distinguishable.
    defaults: list[object] = [no_default] * (len(args) - len(node.args.defaults)) + list(node.args.defaults)
    if node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
        raise ContractError(f"{row['name']}: keyword-only/vararg parameters are not supported")

    params: list[dict] = []
    for arg, default in zip(args, defaults):
        if arg.arg in ("self", "cls"):
            continue
        annotation = ast.unparse(arg.annotation) if arg.annotation else ""
        params.append(
            {
                "name": arg.arg,
                "required": default is no_default,
                "annotation": annotation,
                "type": normalize_type(annotation),
                "enum": _literal_values(annotation),
            }
        )
    return {"function": node.name, "params": params}


# ---------------------------------------------------------------------------
# Contract comparison
# ---------------------------------------------------------------------------


def compare_contract(python_params: list[dict], go_action: dict) -> dict:
    """Compare the published contract fields of one Python tool and Go action."""
    go_params = go_action.get("Params") or {}
    go_required = sorted(set(go_action.get("Required") or []))
    go_param_keys = set(go_params)
    go_optional = sorted(go_param_keys - set(go_required))

    python_required = {param["name"] for param in python_params if param["required"]}
    python_optional = {param["name"] for param in python_params if not param["required"]}
    python_only = (python_required | python_optional) - go_param_keys
    context_excluded = sorted(python_only & set(CONTEXT_PARAMS))
    excluded = set(context_excluded)
    compared_required = sorted(python_required - excluded)
    compared_optional = sorted(python_optional - excluded)

    diffs: list[dict] = []
    if compared_required != go_required:
        diffs.append(
            {
                "field": "required_keys",
                "python_only": sorted(set(compared_required) - set(go_required)),
                "go_only": sorted(set(go_required) - set(compared_required)),
            }
        )
    if compared_optional != go_optional:
        diffs.append(
            {
                "field": "optional_keys",
                "python_only": sorted(set(compared_optional) - set(go_optional)),
                "go_only": sorted(set(go_optional) - set(compared_optional)),
            }
        )

    enum_rows: list[dict] = []
    python_enum_params = {param["name"]: param["enum"] for param in python_params if param["enum"] is not None}
    for param in python_params:
        values = param["enum"]
        if values is None:
            continue
        go_param = go_params.get(param["name"])
        go_values = go_param.get("enum") if isinstance(go_param, dict) else None
        if go_values is None:
            enum_rows.append({"param": param["name"], "python": values, "go": None, "match": False})
            diffs.append(
                {
                    "field": "enums",
                    "param": param["name"],
                    "kind": "not_published_by_go",
                    "python": values,
                    "go": None,
                }
            )
        else:
            match = list(go_values) == list(values)
            enum_rows.append({"param": param["name"], "python": values, "go": list(go_values), "match": match})
            if not match:
                diffs.append(
                    {
                        "field": "enums",
                        "param": param["name"],
                        "kind": "values_differ",
                        "python": values,
                        "go": list(go_values),
                    }
                )
    for name, schema in go_params.items():
        if name in python_enum_params or not isinstance(schema, dict) or "enum" not in schema:
            continue
        enum_rows.append({"param": name, "python": None, "go": list(schema["enum"]), "match": False})
        diffs.append(
            {
                "field": "enums",
                "param": name,
                "kind": "go_only",
                "python": None,
                "go": list(schema["enum"]),
            }
        )

    return {
        "required_keys": {
            "python": sorted(python_required),
            "python_compared": compared_required,
            "go": go_required,
            "python_only": sorted(set(compared_required) - set(go_required)),
            "go_only": sorted(set(go_required) - set(compared_required)),
            "match": compared_required == go_required,
        },
        "optional_keys": {
            "python": sorted(python_optional),
            "python_compared": compared_optional,
            "go": go_optional,
            "python_only": sorted(set(compared_optional) - set(go_optional)),
            "go_only": sorted(set(go_optional) - set(compared_optional)),
            "match": compared_optional == go_optional,
        },
        "context_params_excluded": context_excluded,
        "enums": enum_rows,
        "diffs": diffs,
    }


def _structural_residual(name: str, diffs: list[dict]) -> dict | None:
    """Return the documented structural residual when the diff matches exactly."""
    spec = STRUCTURAL_DIFFS.get(name)
    if spec is None:
        return None
    actual = json.dumps(diffs, ensure_ascii=False, sort_keys=True)
    expected = json.dumps(spec["diffs"], ensure_ascii=False, sort_keys=True)
    return spec if actual == expected else None


def _action_set(
    python_names: set[str],
    module_go_tools: list[str],
    tool_actions: dict[str, set[str]],
) -> dict:
    go_names: set[str] = set()
    for tool_name in module_go_tools:
        go_names |= tool_actions.get(tool_name, set())
    return {
        "python": sorted(python_names),
        "go": sorted(go_names) if module_go_tools else None,
        "go_tools": sorted(module_go_tools),
        "match": bool(module_go_tools) and python_names == go_names,
        "missing_in_go": sorted(python_names - go_names),
        "extra_in_go": sorted(go_names - python_names),
    }


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------


def _anchor_problem(repo: Path, anchor: str, needle: str | None = None) -> str | None:
    """Return a problem string when an evidence anchor does not resolve."""
    path_text, _, line_text = anchor.rpartition(":")
    if not path_text or not line_text.isdigit():
        return f"malformed anchor {anchor!r}"
    path = repo / path_text
    if not path.is_file():
        return f"missing file {path_text}"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    lineno = int(line_text)
    if not 1 <= lineno <= len(lines):
        return f"line {lineno} out of range in {path_text}"
    if needle is not None and needle not in lines[lineno - 1]:
        return f"line {anchor} does not contain {needle!r}"
    return None


def _evidence_problems(repo: Path, rows: list[dict]) -> list[str]:
    problems: list[str] = []
    for row in rows:
        for evidence in row.get("evidence") or []:
            problem = _anchor_problem(repo, evidence)
            if problem:
                problems.append(f"{row['name']}: {problem}")
        reference = row.get("go_reference")
        if reference:
            problem = _anchor_problem(repo, reference, f'"{row["name"]}"')
            if problem:
                problems.append(f"{row['name']}: go_reference {problem}")
    return sorted(problems)


def _row_digest(rows: list[dict]) -> str:
    source = "".join(
        json.dumps(
            {
                "name": row["name"],
                "status": row["status"],
                "go_tool": row["go_tool"],
                "go_action": row["go_action"],
                "diffs": row["diffs"],
                "required": row["required_keys"],
                "optional": row["optional_keys"],
                "enums": row["enums"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n"
        for row in rows
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def build_artifact(repo: Path = REPO_ROOT, *, go_catalog: list[dict] | None = None) -> dict:
    surface = _surface_payload(repo)
    surface_rows = surface.get("tools", [])
    providers = sorted((row for row in surface_rows if row.get("kind") == "tool"), key=lambda row: row["name"])
    sentinels = sorted((row for row in surface_rows if row.get("kind") == "sentinel"), key=lambda row: row["name"])
    recomputed_surface_digest = _surface_digest(surface_rows)
    static_matrix = _static_matrix(repo)
    static_rows = {row.get("name"): row for row in static_matrix.get("tools", [])}
    static_counts = static_matrix.get("counts", {})

    if go_catalog is None:
        go_catalog = load_go_catalog(repo)
    bindings, tool_actions, conflicts = index_go_catalog(go_catalog)

    module_names: dict[str, set[str]] = defaultdict(set)
    for row in providers:
        module_names[row["module"]].add(row["name"])

    rows: list[dict] = []
    anchor_problems: list[str] = []
    for provider in providers:
        name = provider["name"]
        module = provider["module"]
        base = {
            "name": name,
            "module": module,
            "python_anchor": provider["anchor"],
            "python_function": None,
            "go_tool": None,
            "go_action": None,
            "go_binding_count": 0,
            "go_reference": None,
            "action_set": {
                "python": sorted(module_names[module]),
                "go": None,
                "go_tools": [],
                "match": None,
                "missing_in_go": [],
                "extra_in_go": [],
            },
            "required_keys": None,
            "optional_keys": None,
            "context_params_excluded": [],
            "enums": [],
            "diffs": [],
            "notes": [],
            "reason": None,
            "evidence": [],
            "runtime_behavior": RUNTIME_BEHAVIOR,
        }

        static_row = static_rows.get(name) or {}
        static_anchors = static_row.get("go_anchors") or []
        if static_anchors:
            base["go_reference"] = static_anchors[0].get("anchor")

        if name in OUT_OF_SCOPE:
            base.update(
                {
                    "status": "out_of_scope",
                    "reason": OUT_OF_SCOPE[name]["reason"],
                    "evidence": list(OUT_OF_SCOPE[name]["evidence"]),
                }
            )
            rows.append(base)
            continue

        binding = bindings.get(name)
        if binding is None:
            base["status"] = "contract_unverifiable"
            if name in conflicts:
                base["reason"] = (
                    "Go catalog publishes conflicting metadata for this action name across registries; "
                    "no single contract can be compared."
                )
            elif static_row.get("module") == "senders_tool":
                base["reason"] = (
                    "Go port publishes this action through internal/senders' aggregate description-only "
                    "action menu, outside the integration catalog metadata compared here."
                )
            else:
                base["reason"] = "no Go integration catalog action metadata for this tool name"
            try:
                python = parse_python_tool(repo, provider)
                base["python_function"] = python["function"]
                required = {param["name"] for param in python["params"] if param["required"]}
                optional = {param["name"] for param in python["params"] if not param["required"]}
                base["required_keys"] = {
                    "python": sorted(required),
                    "python_compared": sorted(required),
                    "go": None,
                    "python_only": None,
                    "go_only": None,
                    "match": None,
                }
                base["optional_keys"] = {
                    "python": sorted(optional),
                    "python_compared": sorted(optional),
                    "go": None,
                    "python_only": None,
                    "go_only": None,
                    "match": None,
                }
            except ContractError as exc:
                anchor_problems.append(f"{name}: {exc}")
                base["reason"] = f"{base['reason']}; Python signature unavailable ({exc})"
            rows.append(base)
            continue

        try:
            python = parse_python_tool(repo, provider)
        except ContractError as exc:
            anchor_problems.append(f"{name}: {exc}")
            base.update(
                {
                    "status": "contract_unverifiable",
                    "reason": f"Python signature could not be read: {exc}",
                }
            )
            rows.append(base)
            continue

        base["python_function"] = python["function"]
        if python["function"] != name:
            base["notes"].append(f"python_function_renamed:{python['function']}")

        module_go_tools = sorted(
            {
                bindings[action]["tool"]
                for action in module_names[module]
                if action in bindings
            }
        )
        action_set = _action_set(module_names[module] - set(OUT_OF_SCOPE), module_go_tools, tool_actions)
        base["action_set"] = action_set

        comparison = compare_contract(python["params"], binding["action"])
        base.update(
            {
                "go_tool": binding["tool"],
                "go_action": name,
                "go_binding_count": binding["binding_count"],
                "required_keys": comparison["required_keys"],
                "optional_keys": comparison["optional_keys"],
                "context_params_excluded": comparison["context_params_excluded"],
                "enums": comparison["enums"],
                "diffs": comparison["diffs"],
            }
        )
        if comparison["context_params_excluded"]:
            base["notes"].append("context_params_excluded:" + ",".join(comparison["context_params_excluded"]))
        if binding["binding_count"] > 1:
            base["notes"].append(f"go_binding_count:{binding['binding_count']}")

        if not action_set["match"]:
            base["diffs"].append(
                {
                    "field": "action_set",
                    "python_only": action_set["missing_in_go"],
                    "go_only": action_set["extra_in_go"],
                }
            )
        base["diffs"].sort(key=lambda diff: (diff["field"], str(diff.get("param", "")), diff.get("kind", "")))
        if base["diffs"]:
            base["status"] = "contract_diff"
            residual = _structural_residual(name, base["diffs"])
            if residual is not None:
                base["reason"] = residual["reason"]
                base["evidence"] = list(residual["evidence"])
        else:
            base["status"] = "contract_aligned"
        rows.append(base)

    rows.sort(key=lambda row: row["name"])

    status_counts = Counter(row["status"] for row in rows)
    providers_summary: list[dict] = []
    for module in sorted({row["module"] for row in rows}):
        subset = [row for row in rows if row["module"] == module]
        providers_summary.append(
            {
                "module": module,
                "provider_tools": len(subset),
                "contract_aligned": sum(1 for row in subset if row["status"] == "contract_aligned"),
                "contract_diff": sum(1 for row in subset if row["status"] == "contract_diff"),
                "contract_unverifiable": sum(1 for row in subset if row["status"] == "contract_unverifiable"),
                "out_of_scope": sum(1 for row in subset if row["status"] == "out_of_scope"),
                "context_params_excluded": sum(1 for row in subset if row["context_params_excluded"]),
                "runtime_behavior_not_computed": sum(
                    1 for row in subset if row["runtime_behavior"] == RUNTIME_BEHAVIOR
                ),
            }
        )

    name_counts = Counter(row["name"] for row in rows)
    duplicate_names = sorted(name for name, count in name_counts.items() if count > 1)
    surface_names = {row["name"] for row in providers}
    unclassified = [
        row["name"]
        for row in rows
        if row["status"] not in STATUSES or not isinstance(row.get("diffs"), list)
    ]
    evidence_problems = _evidence_problems(repo, rows)
    diff_field_counts = Counter(diff["field"] for row in rows for diff in row["diffs"])

    counts = {
        "provider_tools": len(rows),
        "providers": len(providers_summary),
        "sentinels_excluded": len(sentinels),
        "contract_aligned": status_counts.get("contract_aligned", 0),
        "contract_diff": status_counts.get("contract_diff", 0),
        "contract_unverifiable": status_counts.get("contract_unverifiable", 0),
        "out_of_scope": status_counts.get("out_of_scope", 0),
        "go_missing": int(static_counts.get("go_missing", 0) or 0),
        "go_action_mapped": sum(1 for row in rows if row["go_action"]),
        "context_excluded_rows": sum(1 for row in rows if row["context_params_excluded"]),
        "diff_rows": sum(1 for row in rows if row["diffs"]),
        "diff_fields": dict(sorted(diff_field_counts.items())),
        "go_catalog_tools": len(tool_actions),
        "go_catalog_actions": len(bindings) + len(conflicts),
    }
    checks = {
        "expected_provider_tools": EXPECTED_PROVIDER_TOOLS,
        "covered_provider_tools": len(rows),
        "unique_provider_tools": len(name_counts),
        "status_sum": sum(status_counts.get(status, 0) for status in STATUSES),
        "per_provider_sum": sum(summary["provider_tools"] for summary in providers_summary),
        "unclassified_rows": unclassified,
        "duplicate_names": duplicate_names,
        "missing_names": sorted(surface_names - set(name_counts)),
        "unexpected_names": sorted(set(name_counts) - surface_names),
        "expected_sentinels": EXPECTED_SENTINELS,
        "surface_sentinels": surface.get("counts", {}).get("sentinels"),
        "surface_provider_tools": surface.get("counts", {}).get("provider_tools"),
        "surface_digest": surface.get("digest", ""),
        "surface_digest_ok": recomputed_surface_digest == surface.get("digest", ""),
        "python_anchor_problems": sorted(anchor_problems),
        "evidence_problems": evidence_problems,
        "go_action_conflicts": conflicts,
        "go_catalog_tools": len(tool_actions),
        "go_catalog_actions": len(bindings) + len(conflicts),
        "go_action_mapped": counts["go_action_mapped"],
        "mapped_plus_unverifiable_plus_out_of_scope": (
            counts["go_action_mapped"]
            + status_counts.get("contract_unverifiable", 0)
            + status_counts.get("out_of_scope", 0)
        ),
        "static_matrix_go_missing": int(static_counts.get("go_missing", 0) or 0),
        "static_matrix_out_of_scope": int(static_counts.get("out_of_scope", 0) or 0),
        "runtime_behavior_rows": sum(1 for row in rows if row["runtime_behavior"] == RUNTIME_BEHAVIOR),
        "context_excluded_rows": counts["context_excluded_rows"],
        "compared_fields": ["tool_name", "action_set", "required_keys", "optional_keys", "enums"],
        "not_compared_fields": ["parameter_json_types", "defaults", "response_shape", "runtime_behavior"],
    }

    return {
        "schema_version": 1,
        "generator": GENERATOR_REL,
        "matrix_kind": MATRIX_KIND,
        "contract_parity": CONTRACT_PARITY,
        "runtime_behavior": RUNTIME_BEHAVIOR,
        "integration_parity": INTEGRATION_PARITY,
        "source": {
            "surface_artifact": SURFACE_REL.as_posix(),
            "surface_digest": surface.get("digest", ""),
            "static_matrix": STATIC_MATRIX_REL.as_posix(),
            "go_root": GO_ROOT_REL.as_posix(),
            "go_catalog": (
                "integrations.New() plus every zero-argument *Registry constructor under "
                "internal/tools/integrations, dumped through go test -overlay"
            ),
            "definition": (
                "Per provider tool: the Python @mcp.tool signature compared with the Go catalog "
                "action of the same name on tool name, module action set, required keys, optional "
                "keys and Literal/enum values."
            ),
        },
        "counts": counts,
        "checks": checks,
        "status_definitions": {
            "contract_aligned": (
                "Every compared field matches after documented harness context parameters are "
                "excluded from the Python side; not evidence of runtime equivalence."
            ),
            "contract_diff": "At least one compared contract field differs; every difference is listed in row.diffs.",
            "contract_unverifiable": (
                "The tool is in scope but no comparable Go integration catalog action metadata "
                "exists; never counted as aligned."
            ),
            "out_of_scope": "Deliberately unported with an explicit reason and in-repo evidence paths.",
        },
        "providers": providers_summary,
        "tools": rows,
        "digest": _row_digest(rows),
    }


def check_payload(payload: dict) -> list[str]:
    """Invariants that do not depend on the tracked artifact bytes."""
    problems: list[str] = []
    counts = payload.get("counts", {})
    checks = payload.get("checks", {})
    rows = payload.get("tools", [])

    if payload.get("matrix_kind") != MATRIX_KIND:
        problems.append(f"matrix_kind must be {MATRIX_KIND!r}")
    if payload.get("contract_parity") != CONTRACT_PARITY:
        problems.append(f"contract_parity must be {CONTRACT_PARITY!r}")
    if payload.get("runtime_behavior") != RUNTIME_BEHAVIOR:
        problems.append(f"runtime_behavior must be {RUNTIME_BEHAVIOR!r}")
    if payload.get("integration_parity") != INTEGRATION_PARITY:
        problems.append(f"integration_parity must be {INTEGRATION_PARITY!r}")
    if payload.get("digest") != _row_digest(rows):
        problems.append("artifact digest does not match the tool rows")

    if counts.get("provider_tools") != EXPECTED_PROVIDER_TOOLS:
        problems.append(f"provider_tools {counts.get('provider_tools')!r} != {EXPECTED_PROVIDER_TOOLS}")
    if counts.get("sentinels_excluded") != EXPECTED_SENTINELS:
        problems.append(f"sentinels_excluded {counts.get('sentinels_excluded')!r} != {EXPECTED_SENTINELS}")
    if counts.get("out_of_scope") != EXPECTED_OUT_OF_SCOPE:
        problems.append(f"out_of_scope {counts.get('out_of_scope')!r} != {EXPECTED_OUT_OF_SCOPE}")
    if counts.get("go_missing") != EXPECTED_GO_MISSING:
        problems.append(f"go_missing {counts.get('go_missing')!r} != {EXPECTED_GO_MISSING}")
    if counts.get("go_action_mapped") != counts.get("go_catalog_actions"):
        problems.append("mapped Go action count does not equal the Go catalog action count")
    if checks.get("mapped_plus_unverifiable_plus_out_of_scope") != EXPECTED_PROVIDER_TOOLS:
        problems.append("mapped + unverifiable + out_of_scope rows do not cover all 865 provider tools")
    for check_name in ("covered_provider_tools", "unique_provider_tools", "status_sum", "per_provider_sum"):
        if checks.get(check_name) != EXPECTED_PROVIDER_TOOLS:
            problems.append(f"{check_name} {checks.get(check_name)!r} != {EXPECTED_PROVIDER_TOOLS}")
    if checks.get("surface_provider_tools") != EXPECTED_PROVIDER_TOOLS:
        problems.append("surface artifact provider count is not 865")
    if checks.get("surface_sentinels") != EXPECTED_SENTINELS:
        problems.append("surface artifact sentinel count is not 1")
    if not checks.get("surface_digest_ok"):
        problems.append("surface artifact digest does not match its tool rows")
    if checks.get("unclassified_rows"):
        problems.append(f"unclassified rows: {', '.join(checks['unclassified_rows'])}")
    if checks.get("duplicate_names"):
        problems.append(f"duplicate provider names: {', '.join(checks['duplicate_names'])}")
    if checks.get("missing_names"):
        problems.append(f"missing provider names: {', '.join(checks['missing_names'])}")
    if checks.get("unexpected_names"):
        problems.append(f"unexpected provider names: {', '.join(checks['unexpected_names'])}")
    if checks.get("python_anchor_problems"):
        problems.append(f"python anchor problems: {len(checks['python_anchor_problems'])}")
    if checks.get("evidence_problems"):
        problems.append(f"evidence anchor problems: {len(checks['evidence_problems'])}")
    if checks.get("go_action_conflicts"):
        problems.append(f"conflicting Go action metadata: {', '.join(checks['go_action_conflicts'])}")
    if checks.get("static_matrix_go_missing") != EXPECTED_GO_MISSING:
        problems.append("static matrix reports go_missing != 0")
    if checks.get("static_matrix_out_of_scope") != EXPECTED_OUT_OF_SCOPE:
        problems.append("static matrix reports out_of_scope != 2")
    if checks.get("runtime_behavior_rows") != EXPECTED_PROVIDER_TOOLS:
        problems.append("not every row carries runtime_behavior=not_computed")
    if checks.get("context_excluded_rows") != counts.get("context_excluded_rows"):
        problems.append("context-excluded row count does not match the rows")

    status_sum = (
        counts.get("contract_aligned", 0)
        + counts.get("contract_diff", 0)
        + counts.get("contract_unverifiable", 0)
        + counts.get("out_of_scope", 0)
    )
    if status_sum != EXPECTED_PROVIDER_TOOLS:
        problems.append("status counts do not partition the provider tool set")
    if counts.get("diff_rows") != counts.get("contract_diff", 0):
        problems.append("diff_rows does not equal contract_diff")

    for row in rows:
        name = row.get("name", "<unnamed>")
        status = row.get("status")
        if status not in STATUSES:
            problems.append(f"{name}: unclassified status {status!r}")
            continue
        if row.get("runtime_behavior") != RUNTIME_BEHAVIOR:
            problems.append(f"{name}: runtime_behavior must be {RUNTIME_BEHAVIOR!r}")
        if status == "contract_aligned":
            if row.get("diffs"):
                problems.append(f"{name}: contract_aligned with diffs")
            if row.get("action_set", {}).get("match") is not True:
                problems.append(f"{name}: contract_aligned without a matching action set")
            if row.get("required_keys", {}).get("match") is not True:
                problems.append(f"{name}: contract_aligned without matching required keys")
            if row.get("optional_keys", {}).get("match") is not True:
                problems.append(f"{name}: contract_aligned without matching optional keys")
        elif status == "contract_diff":
            if not row.get("diffs"):
                problems.append(f"{name}: contract_diff without a diff")
            elif not row.get("reason"):
                problems.append(
                    f"{name}: contract_diff without a documented structural reason "
                    "(add the exact diff to STRUCTURAL_DIFFS)"
                )
        elif status == "contract_unverifiable":
            if not row.get("reason"):
                problems.append(f"{name}: contract_unverifiable without a reason")
            if row.get("diffs"):
                problems.append(f"{name}: contract_unverifiable carries diffs")
        else:  # out_of_scope
            if not row.get("reason") or not row.get("evidence"):
                problems.append(f"{name}: out_of_scope without reason/evidence")
            if name not in OUT_OF_SCOPE:
                problems.append(f"{name}: out_of_scope not declared in OUT_OF_SCOPE")

    for name, spec in OUT_OF_SCOPE.items():
        row = next((row for row in rows if row.get("name") == name), None)
        if row is None:
            problems.append(f"out_of_scope tool missing from surface: {name}")
        elif row.get("status") != "out_of_scope":
            problems.append(f"{name}: expected out_of_scope, got {row.get('status')!r}")
        elif not spec["evidence"]:
            problems.append(f"{name}: out_of_scope has no evidence paths")
    return problems


def artifact_problems(repo: Path = REPO_ROOT, *, go_catalog: list[dict] | None = None) -> tuple[dict, list[str]]:
    payload = build_artifact(repo, go_catalog=go_catalog)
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
        f"rows={counts['provider_tools']} "
        f"aligned={counts['contract_aligned']} "
        f"diff={counts['contract_diff']} "
        f"unverifiable={counts['contract_unverifiable']} "
        f"out_of_scope={counts['out_of_scope']} "
        f"go_missing={counts['go_missing']} "
        f"runtime_behavior={payload['runtime_behavior']} "
        f"digest={payload['digest'][:12]}"
    )


def _render_diff(diff: dict) -> str:
    field = diff["field"]
    if field == "enums":
        if diff.get("kind") == "not_published_by_go":
            return f"`{diff['param']}`: Python Literal {diff['python']} is not published as a Go enum"
        if diff.get("kind") == "go_only":
            return f"`{diff['param']}`: Go enum {diff['go']} has no Python Literal counterpart"
        return f"`{diff['param']}`: Python {diff['python']} != Go {diff['go']}"
    parts = []
    if diff.get("python_only"):
        parts.append("python-only: " + ", ".join(diff["python_only"]))
    if diff.get("go_only"):
        parts.append("go-only: " + ", ".join(diff["go_only"]))
    return "; ".join(parts)


def render_report(payload: dict) -> str:
    counts = payload["counts"]
    checks = payload["checks"]
    lines = [
        "# Integration contract parity (bounded, contract-only)",
        "",
        f"Generated by `{GENERATOR_REL}` from `{SURFACE_REL.as_posix()}` and the Go integration catalog.",
        "Do not edit by hand; run the generator instead.",
        "",
        "**Scope.** One row per Python provider tool (865; the manifest sentinel is excluded). Each row compares",
        "the published tool/action name, the provider module's action set, required input keys, optional input",
        "keys and `Literal[...]` value sets against the Go catalog action of the same name.",
        f"`matrix_kind={MATRIX_KIND}`, `contract_parity={CONTRACT_PARITY}`, `runtime_behavior={RUNTIME_BEHAVIOR}`, "
        f"`integration_parity={INTEGRATION_PARITY}`.",
        "",
        "**Not claimed.** This matrix does not establish runtime behaviour, execution reachability, response",
        "shape, side effects, credential handling or test coverage. Parameter JSON types and defaults are",
        "outside this matrix's compared field set and are not scored as aligned or different.",
        "",
        "## Global counts",
        "",
        "| metric | value |",
        "| --- | ---: |",
        f"| provider tools | {counts['provider_tools']} |",
        f"| providers | {counts['providers']} |",
        f"| sentinels excluded | {counts['sentinels_excluded']} |",
        f"| contract_aligned | {counts['contract_aligned']} |",
        f"| contract_diff | {counts['contract_diff']} |",
        f"| contract_unverifiable | {counts['contract_unverifiable']} |",
        f"| out_of_scope | {counts['out_of_scope']} |",
        f"| go_missing | {counts['go_missing']} |",
        f"| rows with diff fields | {counts['diff_rows']} |",
        f"| rows with context exclusions | {counts['context_excluded_rows']} |",
        f"| Go catalog tools | {counts['go_catalog_tools']} |",
        f"| Go catalog actions (unique) | {counts['go_catalog_actions']} |",
        "",
        "## Status definitions",
        "",
        "- `contract_aligned`: every compared field matches after documented harness context parameters are",
        "  excluded from the Python side. This is not evidence of runtime equivalence.",
        "- `contract_diff`: at least one compared contract field differs; every difference is listed below.",
        "- `contract_unverifiable`: the tool is in scope but no comparable Go integration catalog action",
        "  metadata exists; it is never counted as aligned.",
        "- `out_of_scope`: deliberately unported with an explicit reason and in-repo evidence paths.",
        "- The manifest sentinel `__aden_verified_manifest` is `kind=sentinel` and excluded from all counts.",
        "",
        "## Residual contract diffs",
        "",
    ]
    diff_rows = [row for row in payload["tools"] if row["status"] == "contract_diff"]
    if not diff_rows:
        lines.append("None.")
    else:
        lines.append(f"{len(diff_rows)} rows have at least one compared-field difference.")
        lines.append("")
        lines.append("| tool | field | detail |")
        lines.append("| --- | --- | --- |")
        for row in diff_rows:
            for diff in row["diffs"]:
                detail = _render_diff(diff).replace("|", "\\|")
                lines.append(f"| `{row['name']}` | `{diff['field']}` | {detail} |")
        lines.extend(
            [
                "",
                "These are published-schema differences, not runtime-behaviour findings.",
            ]
        )
        for row in diff_rows:
            if row.get("reason"):
                lines.append(f"- `{row['name']}`: {row['reason']}")
                if row.get("evidence"):
                    lines.append(
                        "  Evidence: " + ", ".join(f"`{item}`" for item in row["evidence"])
                    )

    lines.extend(["", "## Unverifiable rows", ""])
    unverifiable = [row for row in payload["tools"] if row["status"] == "contract_unverifiable"]
    if not unverifiable:
        lines.append("None.")
    else:
        lines.append("| tool | module | reason | Go reference |")
        lines.append("| --- | --- | --- | --- |")
        for row in unverifiable:
            reference = f"`{row['go_reference']}`" if row.get("go_reference") else "-"
            lines.append(f"| `{row['name']}` | `{row['module']}` | {row['reason']} | {reference} |")

    lines.extend(["", "## Out of scope", ""])
    out_of_scope = [row for row in payload["tools"] if row["status"] == "out_of_scope"]
    if not out_of_scope:
        lines.append("None.")
    else:
        lines.append("| tool | reason | evidence |")
        lines.append("| --- | --- | --- |")
        for row in out_of_scope:
            evidence = ", ".join(f"`{item}`" for item in row["evidence"])
            lines.append(f"| `{row['name']}` | {row['reason']} | {evidence} |")

    lines.extend(["", "## Context-excluded parameters", ""])
    context_rows = [row for row in payload["tools"] if row["context_params_excluded"]]
    if not context_rows:
        lines.append("None.")
    else:
        lines.append(
            "These Python parameters are injected by the harness and are not published by the Go action; "
            "they are excluded from the key comparison and recorded here."
        )
        lines.append("")
        lines.append("| tool | excluded parameters |")
        lines.append("| --- | --- |")
        for row in context_rows:
            lines.append(f"| `{row['name']}` | {', '.join(row['context_params_excluded'])} |")

    lines.extend(
        [
            "",
            "## Per-provider summary",
            "",
            "| provider | tools | aligned | diff | unverifiable | out_of_scope |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for provider in payload["providers"]:
        lines.append(
            f"| `{provider['module']}` | {provider['provider_tools']} | {provider['contract_aligned']} | "
            f"{provider['contract_diff']} | {provider['contract_unverifiable']} | {provider['out_of_scope']} |"
        )

    lines.extend(
        [
            "",
            "## Verify",
            "",
            "```sh",
            "uv run --no-project python3 go_hive/scripts/gen_integration_contract_parity.py --check",
            "uv run --no-project python3 go_hive/scripts/test_gen_integration_contract_parity.py",
            "```",
            "",
            f"Surface digest: `{checks['surface_digest']}`. Contract matrix digest: `{payload['digest']}`.",
            "",
        ]
    )
    return "\n".join(lines)
