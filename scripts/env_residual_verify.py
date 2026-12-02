"""Machine checks for the P0 environment-variable residual dispositions.

`env_config_contract_data.ENV_RESIDUALS` registers every residual that is not
`aligned`. A prose reason alone goes stale: the Python read may gain a consumer,
a per-site default may be unified, or a malformed-value crash path may be
fixed, and the manifest would keep claiming the old difference. Each residual
therefore declares a `kind` and a `verify` spec, and this module re-derives the
claim from the checked-out reference and Go sources:

  go_only_effect       The Python read is shadowed by a profile value that is
                       always present, so it cannot change the Python runtime;
                       Go honours it as an operator extension.
  per_site_defaults    The reference itself uses different defaults per call
                       site (and raises on garbage); Go keeps the shipped
                       per-site default. The distinct default set is re-derived.
  dead_python_constant A module-level Python read has no consumer; the only live
                       gate is a `== "1"` comparison, which Go copies exactly.
  reliability_fallback Valid values parse identically on both sides; only the
                       malformed-input path differs (Python raises at import,
                       Go falls back).

`verify()` returns problem strings (empty means the registered claim still
holds). The contract gate fails on any problem in `--check`/`--strict` mode.
"""

from __future__ import annotations

import ast
import math
import os
import re
from pathlib import Path

KINDS = {
    "aligned",
    "go_only_effect",
    "per_site_defaults",
    "dead_python_constant",
    "reliability_fallback",
}


def verify(root: Path, entry: dict) -> list[str]:
    """Re-derive one residual's registered claim against the tree at `root`."""
    name = entry.get("name") or "<unnamed>"
    kind = entry.get("kind")
    if kind not in KINDS:
        return [f"{name}: unknown residual kind {kind!r}"]
    if kind == "aligned":
        return []
    spec = entry.get("verify")
    if not isinstance(spec, dict) or not spec:
        return [f"{name}: kind {kind!r} needs a verify spec"]
    verifier = {
        "go_only_effect": _verify_go_only_effect,
        "per_site_defaults": _verify_per_site_defaults,
        "dead_python_constant": _verify_dead_python_constant,
        "reliability_fallback": _verify_reliability_fallback,
    }[kind]
    return [f"{name}: {problem}" for problem in verifier(root, spec)]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _read(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8", errors="replace")


def _parse(root: Path, rel: str) -> ast.Module:
    return ast.parse(_read(root, rel))


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _module_int_constants(tree: ast.Module) -> dict[str, int]:
    """Module-level `NAME = <int>` / `NAME: int = <int>` bindings."""
    consts: dict[str, int] = {}
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        if target is None or not isinstance(value, ast.Constant):
            continue
        if isinstance(value.value, bool) or not isinstance(value.value, int):
            continue
        consts[target] = value.value
    return consts


def _is_test_path(rel: str) -> bool:
    path = rel.replace("\\", "/")
    return (
        "/tests/" in path
        or "/test/" in path
        or path.endswith("_test.py")
        or "conftest" in path
        or "/testdata/" in path
    )


def _python_prod_files(root: Path) -> list[Path]:
    """The Python production scan scope: core/**, tools/**, root launchers.

    `scripts/**` is tool_dev in freeze_env_config_contract's scope, and test
    paths are test scope, so neither can widen or narrow a production residual
    claim.
    """
    files: list[Path] = []
    for sub in ("core", "tools"):
        base = root / sub
        if not base.exists():
            continue
        files.extend(sorted(base.rglob("*.py")))
    for name in ("hive", "hive.ps1", "quickstart.sh", "quickstart.ps1"):
        path = root / name
        if path.exists():
            files.append(path)
    return [
        path
        for path in files
        if not any(part in str(path) for part in (".venv/", "node_modules/", ".git/"))
        and not _is_test_path(str(path.relative_to(root)))
    ]


# ---------------------------------------------------------------------------
# go_only_effect: MAX_ITER cap
# ---------------------------------------------------------------------------


def _mutation_targets(tree: ast.Module) -> set[str]:
    """Names mutated after definition: item/field assignment, del, pop/clear."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                    names.add(target.value.id)
                elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                    names.add(target.value.id)
        elif isinstance(node, ast.Delete):
            for target in node.targets:
                if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                    names.add(target.value.id)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.attr in {"pop", "clear", "update", "setdefault", "append", "extend", "remove"}
        ):
            names.add(node.func.value.id)
    return names


def _verify_go_only_effect(root: Path, spec: dict) -> list[str]:
    problems: list[str] = []
    fallback_constant = spec["fallback_constant"]

    profile = _parse(root, spec["profile_file"])
    profile_dicts: dict[str, ast.Dict] = {}
    for node in profile.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in spec["profile_dicts"]
            and isinstance(node.value, ast.Dict)
        ):
            profile_dicts[node.targets[0].id] = node.value
    for dict_name in spec["profile_dicts"]:
        node = profile_dicts.get(dict_name)
        if node is None:
            problems.append(f"{spec['profile_file']} no longer defines the {dict_name} dict literal")
            continue
        keys = [key.value for key in node.keys if isinstance(key, ast.Constant)]
        if spec["fallback_key"] not in keys:
            problems.append(f"{dict_name} no longer sets {spec['fallback_key']!r}; the Python fallback may be live")
            continue
        value = node.values[keys.index(spec["fallback_key"])]
        if not (isinstance(value, ast.Constant) and value.value == fallback_constant):
            problems.append(f"{dict_name}[{spec['fallback_key']!r}] is no longer the {fallback_constant} literal")

    orchestrator = _parse(root, spec["orchestrator_file"])
    aliases: dict[str, str] = {}
    for node in ast.walk(orchestrator):
        if isinstance(node, ast.ImportFrom) and node.module == spec["import_module"]:
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name
    for alias, source in spec["merge_sources"].items():
        if aliases.get(alias) != source:
            problems.append(f"{spec['orchestrator_file']} no longer imports {source} as {alias}")

    merge_target = spec["merge_target"]
    merge_assigns = [
        node
        for node in ast.walk(orchestrator)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == merge_target for target in node.targets)
    ]
    if len(merge_assigns) != 1:
        problems.append(f"expected exactly one assignment to {merge_target}, found {len(merge_assigns)}")
    else:
        value = merge_assigns[0].value
        merged_names = {node.id for node in ast.walk(value) if isinstance(node, ast.Name)}
        if not isinstance(value, ast.Dict) or set(spec["merge_sources"]) - merged_names:
            problems.append(f"{merge_target} no longer copies the imported loop profiles")

    fallback_name = spec["fallback_name"]
    fallback_assigns = [
        node
        for node in ast.walk(orchestrator)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == fallback_name for target in node.targets)
    ]
    if len(fallback_assigns) != 1:
        problems.append(f"expected exactly one assignment to {fallback_name}, found {len(fallback_assigns)}")
    else:
        value = fallback_assigns[0].value
        if not (
            isinstance(value, ast.IfExp)
            and isinstance(value.orelse, ast.Constant)
            and value.orelse.value == fallback_constant
        ):
            problems.append(f"{fallback_name} no longer falls back to {fallback_constant}")

    get_calls = [
        node
        for node in ast.walk(orchestrator)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get"
        and len(node.args) >= 2
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == spec["fallback_key"]
        and isinstance(node.args[1], ast.Name)
        and node.args[1].id == fallback_name
    ]
    if not get_calls:
        problems.append(f"no .get({spec['fallback_key']!r}, {fallback_name}) read: the shadowing claim is stale")
    mutated_profiles = _mutation_targets(profile) & set(spec["profile_dicts"])
    if mutated_profiles:
        problems.append(f"loop profile(s) mutated after definition: {sorted(mutated_profiles)}")
    if merge_target in _mutation_targets(orchestrator):
        problems.append(f"{merge_target} is mutated after the copy, so the profile value may be gone")
    return problems


# ---------------------------------------------------------------------------
# per_site_defaults: HIVE_BRIDGE_PORT
# ---------------------------------------------------------------------------


def _bridge_python_default(call: ast.Call, consts: dict[str, int], global_consts: dict[str, int]) -> str | None:
    func = call.func
    is_environ_get = (
        isinstance(func, ast.Attribute)
        and func.attr == "get"
        and (
            (isinstance(func.value, ast.Attribute) and func.value.attr == "environ")
            or (isinstance(func.value, ast.Name) and func.value.id == "environ")
        )
    )
    is_getenv = isinstance(func, ast.Attribute) and func.attr == "getenv"
    if not (is_environ_get or is_getenv) or len(call.args) < 2:
        return None
    first = call.args[0]
    if not (isinstance(first, ast.Constant) and first.value == "HIVE_BRIDGE_PORT"):
        return None
    default = call.args[1]
    if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) and default.func.id == "str" and default.args:
        default = default.args[0]
    if isinstance(default, ast.Name) and default.id in consts:
        return str(consts[default.id])
    if isinstance(default, ast.Name) and default.id in global_consts:
        return str(global_consts[default.id])
    if isinstance(default, ast.Constant) and isinstance(default.value, (int, str)) and not isinstance(default.value, bool):
        return str(default.value)
    return f"<unresolved:{ast.unparse(default)}>"


def _python_bridge_sites(root: Path, global_consts: dict[str, int]) -> dict[str, list[str]]:
    observed: dict[str, list[str]] = {}
    for path in _python_prod_files(root):
        if path.suffix != ".py":
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        consts = _module_int_constants(tree)
        sites: list[tuple[int, int, str]] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            default = _bridge_python_default(node, consts, global_consts)
            if default is not None:
                sites.append((node.lineno, node.col_offset, default))
        if sites:
            observed[str(path.relative_to(root))] = [default for _, _, default in sorted(sites)]
    return observed


_GO_BRIDGE_READ_RE = re.compile(r'pyenv\.Int\(\s*"HIVE_BRIDGE_PORT"\s*,\s*([A-Za-z_][A-Za-z0-9_]*|\d+)\s*\)')
_GO_INT_CONST_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\d+)\s*$", re.MULTILINE)


def _go_bridge_sites(root: Path) -> dict[str, list[str]]:
    """Raw default tokens (a literal or a same-file constant name) per file."""
    observed: dict[str, list[str]] = {}
    base = root / "go_hive/go-hive/internal"
    for path in sorted(base.rglob("*.go")):
        if path.name.endswith("_test.go"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        tokens = _GO_BRIDGE_READ_RE.findall(text)
        if tokens:
            observed[str(path.relative_to(root))] = tokens
    return observed


def _as_int(token: str) -> int | None:
    try:
        return int(token)
    except (TypeError, ValueError):
        return None


def _verify_per_site_defaults(root: Path, spec: dict) -> list[str]:
    problems: list[str] = []

    python_sites = _python_bridge_sites(root, spec.get("python_constants", {}))
    for rel, expected in spec["python_reads"].items():
        actual = python_sites.get(rel)
        if actual != expected:
            problems.append(f"Python {rel} HIVE_BRIDGE_PORT defaults {actual!r} != registered {expected!r}")
    for rel in sorted(set(python_sites) - set(spec["python_reads"])):
        problems.append(f"new Python HIVE_BRIDGE_PORT read site {rel}: {python_sites[rel]!r}")

    distinct: set[int] = set()
    for sites in python_sites.values():
        for token in sites:
            value = _as_int(token)
            if value is not None:
                distinct.add(value)
    if sorted(distinct) != sorted(spec["python_distinct_defaults"]):
        problems.append(
            f"Python per-site default set {sorted(distinct)} != registered {sorted(spec['python_distinct_defaults'])}"
        )

    for rel, expected_count in spec.get("python_plus_one", {}).items():
        if _read(root, rel).count("bridge_port + 1") != expected_count:
            problems.append(f"{rel} no longer computes bridge_port + 1 at {expected_count} site(s)")
    for rel in spec.get("python_raw_bind", []):
        if 'int(os.getenv("HIVE_BRIDGE_PORT", str(BRIDGE_PORT)))' not in _read(root, rel):
            problems.append(f"{rel} no longer binds the raw HIVE_BRIDGE_PORT value")

    go_sites = _go_bridge_sites(root)
    for rel, expected in spec["go_reads"].items():
        actual = go_sites.get(rel)
        if actual != expected:
            problems.append(f"Go {rel} HIVE_BRIDGE_PORT defaults {actual!r} != registered {expected!r}")
    for rel in sorted(set(go_sites) - set(spec["go_reads"])):
        problems.append(f"new Go HIVE_BRIDGE_PORT read site {rel}: {go_sites[rel]!r}")
    for rel, sites in go_sites.items():
        consts = dict(_GO_INT_CONST_RE.findall(_read(root, rel)))
        for token in sites:
            value = int(token) if token.isdigit() else (int(consts[token]) if token in consts else None)
            if value != spec["go_default"]:
                problems.append(f"Go {rel} no longer defaults to {spec['go_default']} (got {token!r})")
        if not re.search(r"port\s*\+\s*1", _read(root, rel)):
            problems.append(f"Go {rel} no longer probes HIVE_BRIDGE_PORT + 1")

    for rel in spec.get("legacy_fallback_files", []):
        if "9230" not in _read(root, rel):
            problems.append(f"{rel} no longer carries the legacy 9230 status fallback")
    return problems


# ---------------------------------------------------------------------------
# dead_python_constant: HIVE_DESKTOP_MODE
# ---------------------------------------------------------------------------


def _eval_env(expression: str, name: str, value: str | None):
    """Evaluate an upstream expression with `name` temporarily set to `value`."""
    saved = os.environ.get(name)
    had = name in os.environ
    try:
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
        return eval(expression, {"os": os})  # noqa: S307 - fixed repo expression
    finally:
        if had:
            assert saved is not None
            os.environ[name] = saved
        else:
            os.environ.pop(name, None)


def _canonical_expression(expression: str) -> str:
    """Quote/whitespace-insensitive form of one expression (via ast.unparse)."""
    return _normalize(ast.unparse(ast.parse(expression, mode="eval").body))


def _verify_dead_python_constant(root: Path, spec: dict) -> list[str]:
    problems: list[str] = []
    symbol_re = re.compile(rf"\b{re.escape(spec['symbol'])}\b")
    occurrences: list[tuple[str, int, str]] = []
    for path in _python_prod_files(root):
        rel = str(path.relative_to(root))
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if symbol_re.search(line):
                occurrences.append((rel, lineno, line.strip()))
    if len(occurrences) != 1:
        problems.append(
            f"{spec['symbol']} has {len(occurrences)} production reference(s), expected only the dead definition: "
            + "; ".join(f"{rel}:{lineno}" for rel, lineno, _ in occurrences[:5])
        )
    elif occurrences[0][0] != spec["definition_file"] or spec["definition_expr"] not in occurrences[0][2]:
        problems.append(
            f"{spec['symbol']} definition moved or changed: {occurrences[0][0]}:{occurrences[0][1]} "
            f"{occurrences[0][2]!r}"
        )

    live_gate = _read(root, spec["live_gate_file"])
    if spec["live_gate_expr"] not in live_gate:
        problems.append(f"{spec['live_gate_file']} no longer contains the live gate {spec['live_gate_expr']!r}")
    go_gate = _read(root, spec["go_gate_file"])
    if spec["go_gate_expr"] not in go_gate:
        problems.append(f"{spec['go_gate_file']} no longer contains {spec['go_gate_expr']!r}")

    bool_expr = f"bool(os.environ.get(\"HIVE_DESKTOP_MODE\"))"
    gate_expr = f"os.environ.get(\"HIVE_DESKTOP_MODE\") == \"1\""
    for raw, (want_bool, want_gate) in spec["semantics"].items():
        value = None if raw == "unset" else raw
        got_bool = _eval_env(bool_expr, spec["env_name"], value)
        got_gate = _eval_env(gate_expr, spec["env_name"], value)
        if [got_bool, got_gate] != [want_bool, want_gate]:
            problems.append(
                f"HIVE_DESKTOP_MODE={raw!r} settles as ({got_bool}, {got_gate}), registered ({want_bool}, {want_gate})"
            )
    return problems


# ---------------------------------------------------------------------------
# reliability_fallback: HIVE_PAST_RECALL_TIMEOUT
# ---------------------------------------------------------------------------


def _float_or_error(token: str) -> float | str:
    if token == "ValueError":
        return "ValueError"
    if token == "nan":
        return math.nan
    if token == "inf":
        return math.inf
    if token == "-inf":
        return -math.inf
    return float(token)


def _verify_reliability_fallback(root: Path, spec: dict) -> list[str]:
    problems: list[str] = []
    tree = _parse(root, spec["python_file"])
    assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == spec["symbol"]
    ]
    if len(assignments) != 1:
        problems.append(f"{spec['python_file']} no longer has one module-level {spec['symbol']} assignment")
        return problems
    source_expression = _normalize(ast.unparse(assignments[0].value))
    canonical = _canonical_expression(spec["expression"])
    if _canonical_expression(source_expression) != canonical:
        problems.append(f"{spec['symbol']} expression changed: {source_expression!r} != {spec['expression']!r}")

    for raw, expected in spec["cases"].items():
        value = None if raw == "unset" else raw
        try:
            result = _eval_env(canonical, spec["env_name"], value)
        except ValueError:
            result = "ValueError"
        wanted = _float_or_error(expected)
        if wanted == "ValueError" or result == "ValueError":
            if (wanted == "ValueError") != (result == "ValueError"):
                problems.append(f"{spec['symbol']} with {raw!r} settles {result!r}, registered {wanted!r}")
            continue
        assert not isinstance(wanted, str) and not isinstance(result, str)
        if math.isnan(wanted) or math.isnan(result):
            if not (math.isnan(wanted) and math.isnan(result)):
                problems.append(f"{spec['symbol']} with {raw!r} settles {result!r}, registered {wanted!r}")
            continue
        if float(result) != float(wanted):
            problems.append(f"{spec['symbol']} with {raw!r} settles {result!r}, registered {wanted!r}")

    for rel, helpers in spec["go_readers"].items():
        text = _read(root, rel)
        for helper in helpers:
            if helper not in text:
                problems.append(f"Go {rel} no longer routes through {helper!r}")
    return problems
