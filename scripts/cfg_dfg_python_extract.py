#!/usr/bin/env python3
"""Extract a bounded, statement-level CFG and local-variable DFG from Python.

This is evidence tooling for go_hive/docs/alignment-gaps-20261202.md (P3-CFG),
not a product component.  It intentionally uses only the Python standard library
so the artifact can be regenerated without dependency changes.

Extraction basis (also recorded in the emitted JSON):
- One CFG node per executable statement; ``if``/``for``/``while`` conditions get
  their own condition nodes, compound statements get explicit join nodes, and
  every function gets entry/exit nodes.
- Edges are control flow only (``seq``/``true``/``false``/``loop``/...).
  Calls are opaque: no interprocedural expansion.
- DFG facts are statement-level reaching definitions for parameters and local
  variables.  ``obj.attr`` and ``obj[key]`` are recorded as uses of ``obj``;
  attributes/keys themselves are not tracked as variables.  Nested scopes
  (lambda/comprehension/nested def) are marked unsupported instead of guessed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

SCHEMA = "hive.cfg-dfg.function/v1"
BUILTINS = {
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float",
    "getattr", "hasattr", "int", "isinstance", "len", "list", "map", "max",
    "min", "print", "range", "repr", "set", "sorted", "str", "sum", "tuple",
    "type", "zip",
}


def _snippet(source: str, node: ast.AST, limit: int = 120) -> str:
    segment = ast.get_source_segment(source, node) or ""
    text = " ".join(segment.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _target_names(target: ast.AST) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        names: list[str] = []
        for elt in target.elts:
            names.extend(_target_names(elt))
        return names
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return []


class _UseVisitor(ast.NodeVisitor):
    """Collect Load-name occurrences, preserving duplicates and gaps."""

    def __init__(self) -> None:
        self.uses: list[dict[str, str]] = []
        self.unsupported: list[str] = []

    def _mark_nested(self, node: ast.AST, kind: str) -> None:
        line = getattr(node, "lineno", "?")
        self.unsupported.append(f"{kind} at line {line} is treated as an opaque expression")

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.uses.append({"name": node.id, "context": "expression"})
        elif isinstance(node.ctx, ast.Del):
            self.unsupported.append(f"del of {node.id} at line {node.lineno} is not modelled")

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._mark_nested(node, "lambda")

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._mark_nested(node, "nested function")

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._mark_nested(node, "nested async function")

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._mark_nested(node, "list comprehension")

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._mark_nested(node, "set comprehension")

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._mark_nested(node, "dict comprehension")

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._mark_nested(node, "generator expression")


class _CallVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.calls: list[ast.Call] = []

    def visit_Call(self, node: ast.Call) -> None:
        self.calls.append(node)
        self.generic_visit(node)


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


class PythonCfgExtractor:
    def __init__(self, source: str, module_functions: set[str], imported_names: set[str]) -> None:
        self.source = source
        self.module_functions = module_functions
        self.imported_names = imported_names
        self.nodes: list[dict] = []
        self.edges: list[dict] = []
        self.regions: list[dict] = []
        self.unsupported: list[str] = []
        self.calls: list[dict] = []
        self.coarse: list[str] = []
        self.func_name = ""
        self.exit_id = ""
        self.loop_stack: list[dict] = []
        self.switch_stack: list[dict] = []
        self.local_vars: set[str] = set()

    # -- graph primitives -------------------------------------------------
    def _new_id(self, n: int) -> str:
        return f"py.{self.func_name}.n{n}"

    def _add_node(
        self,
        kind: str,
        node: ast.AST | None,
        *,
        text: str,
        ops: list[str],
        defs: list[dict] | None = None,
        uses: list[dict] | None = None,
        line: int | None = None,
        end_line: int | None = None,
    ) -> dict:
        item = {
            "id": self._new_id(len(self.nodes)),
            "kind": kind,
            "line": line if line is not None else getattr(node, "lineno", None),
            "end_line": end_line if end_line is not None else getattr(node, "end_lineno", None),
            "text": text,
            "ops": ops,
            "defs": defs or [],
            "uses": uses or [],
        }
        self.nodes.append(item)
        for d in item["defs"]:
            self.local_vars.add(d["name"])
        return item

    def _connect(self, incoming: list[tuple[str, str]], target: str) -> None:
        for src, kind in incoming:
            if not any(e["from"] == src and e["to"] == target and e["kind"] == kind for e in self.edges):
                self.edges.append({"from": src, "to": target, "kind": kind})

    # -- expression analysis ---------------------------------------------
    def _expr(self, node: ast.AST, context: str) -> tuple[list[dict], list[str]]:
        visitor = _UseVisitor()
        visitor.visit(node)
        uses = []
        for use in visitor.uses:
            use["context"] = context
            name = use["name"]
            if name in self.local_vars:
                uses.append(use)
            elif name in self.module_functions or name in self.imported_names or name in BUILTINS:
                # Callee/module/builtin names are not local data-flow variables.
                continue
            else:
                uses.append(use)
        return uses, visitor.unsupported

    def _collect_calls(self, node: ast.AST, text: str) -> None:
        visitor = _CallVisitor()
        visitor.visit(node)
        for call in visitor.calls:
            func = call.func
            callee = " ".join(ast.unparse(func).split())
            dynamic = False
            if isinstance(func, ast.Name):
                form = "name"
                if callee in self.module_functions:
                    resolution = "in_file"
                elif callee in BUILTINS:
                    resolution = "builtin"
                else:
                    resolution = "unresolved_name"
            elif isinstance(func, ast.Attribute):
                form = "selector"
                root = _root_name(func.value)
                if root is None:
                    resolution = "dynamic"
                    dynamic = True
                elif root in self.local_vars:
                    resolution = "method_dispatch"
                    dynamic = True
                else:
                    resolution = "package_or_import"
            else:
                form = "other"
                resolution = "dynamic"
                dynamic = True
            self.calls.append(
                {
                    "node": self._current_node,
                    "line": call.lineno,
                    "callee": callee,
                    "form": form,
                    "resolution": resolution,
                    "dynamic_dispatch": dynamic,
                    "stmt": text,
                }
            )

    # -- statement builders ----------------------------------------------
    def build_block(self, stmts: list[ast.stmt], incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        out = incoming
        for stmt in stmts:
            out = self.build_stmt(stmt, out)
        return out

    def build_stmt(self, stmt: ast.stmt, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            # A bare string expression is a docstring/no-op, not executable control flow.
            return incoming
        if isinstance(stmt, ast.If):
            return self._build_if(stmt, incoming)
        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            return self._build_for(stmt, incoming)
        if isinstance(stmt, ast.While):
            return self._build_while(stmt, incoming)
        if isinstance(stmt, ast.Return):
            return self._build_return(stmt, incoming)
        if isinstance(stmt, (ast.Break, ast.Continue)):
            return self._build_jump(stmt, incoming)
        if isinstance(stmt, ast.Raise):
            uses, unsupported = self._expr(stmt.exc, "raise") if stmt.exc else ([], [])
            self.unsupported.extend(unsupported)
            node = self._add_node("raise", stmt, text=_snippet(self.source, stmt), ops=["raise"], uses=uses)
            self._connect(incoming, node["id"])
            self.edges.append({"from": node["id"], "to": self.exit_id, "kind": "raise"})
            return []
        if isinstance(stmt, ast.Try):
            return self._build_try(stmt, incoming)
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            return self._build_with(stmt, incoming)
        if isinstance(stmt, ast.Match):
            return self._build_match(stmt, incoming)
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self.unsupported.append(f"nested def {stmt.name} at line {stmt.lineno} is opaque")
            node = self._add_node("basic", stmt, text=f"def {stmt.name}(...)", ops=["def"])
            self._connect(incoming, node["id"])
            return [(node["id"], "seq")]
        if isinstance(stmt, ast.ClassDef):
            self.unsupported.append(f"nested class {stmt.name} at line {stmt.lineno} is opaque")
            node = self._add_node("basic", stmt, text=f"class {stmt.name}(...)", ops=["class"])
            self._connect(incoming, node["id"])
            return [(node["id"], "seq")]
        return self._build_simple(stmt, incoming)

    def _build_simple(self, stmt: ast.stmt, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        text = _snippet(self.source, stmt)
        defs: list[dict] = []
        uses: list[dict] = []
        ops = ["stmt"]
        context = "expression"

        if isinstance(stmt, ast.Assign):
            ops = ["assign"]
            for target in stmt.targets:
                for name in _target_names(target):
                    defs.append({"name": name, "kind": "assign"})
                target_uses, unsupported = self._expr(target, "assign_target")
                uses.extend(target_uses)
                self.unsupported.extend(unsupported)
            value_uses, unsupported = self._expr(stmt.value, "assign_rhs")
            uses.extend(value_uses)
            self.unsupported.extend(unsupported)
            context = "assign"
        elif isinstance(stmt, ast.AnnAssign):
            ops = ["assign"]
            for name in _target_names(stmt.target):
                defs.append({"name": name, "kind": "assign"})
            target_uses, unsupported = self._expr(stmt.target, "assign_target")
            uses.extend(target_uses)
            self.unsupported.extend(unsupported)
            if stmt.value is not None:
                value_uses, unsupported = self._expr(stmt.value, "assign_rhs")
                uses.extend(value_uses)
                self.unsupported.extend(unsupported)
            context = "assign"
        elif isinstance(stmt, ast.AugAssign):
            ops = ["assign"]
            target_uses, unsupported = self._expr(stmt.target, "assign_rhs")
            uses.extend(target_uses)
            self.unsupported.extend(unsupported)
            value_uses, unsupported = self._expr(stmt.value, "assign_rhs")
            uses.extend(value_uses)
            self.unsupported.extend(unsupported)
            for name in _target_names(stmt.target):
                defs.append({"name": name, "kind": "augassign"})
            context = "assign"
        elif isinstance(stmt, ast.Expr):
            ops = ["call"] if isinstance(stmt.value, ast.Call) else ["expr"]
            uses, unsupported = self._expr(stmt.value, "expression")
            self.unsupported.extend(unsupported)
            context = "call" if isinstance(stmt.value, ast.Call) else "expression"
        elif isinstance(stmt, ast.Assert):
            ops = ["assert"]
            uses, unsupported = self._expr(stmt.test, "condition")
            self.unsupported.extend(unsupported)
            context = "condition"
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            ops = ["import"]
        elif isinstance(stmt, ast.Delete):
            ops = ["del"]
            uses, unsupported = self._expr(stmt, "expression")
            self.unsupported.extend(unsupported)
            self.unsupported.append(f"del at line {stmt.lineno} is modelled as a use only")
        elif isinstance(stmt, ast.Pass):
            ops = ["pass"]
        elif isinstance(stmt, ast.Global):
            ops = ["global"]
            self.unsupported.append(f"global at line {stmt.lineno} is not modelled")
        elif isinstance(stmt, ast.Nonlocal):
            ops = ["nonlocal"]
            self.unsupported.append(f"nonlocal at line {stmt.lineno} is not modelled")
        else:
            ops = ["stmt"]
            self.unsupported.append(f"{type(stmt).__name__} at line {stmt.lineno} is opaque")
            uses, unsupported = self._expr(stmt, "expression")
            self.unsupported.extend(unsupported)

        node = self._add_node("basic", stmt, text=text, ops=ops, defs=defs, uses=uses)
        self._connect(incoming, node["id"])
        local_vars = {d["name"] for d in defs} | {u["name"] for u in uses}
        self._current_node = node["id"]
        self._collect_calls(stmt, text)
        return [(node["id"], "seq")]

    def _build_if(self, stmt: ast.If, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        test_uses, unsupported = self._expr(stmt.test, "condition")
        self.unsupported.extend(unsupported)
        cond = self._add_node(
            "condition", stmt, text="if " + " ".join(ast.unparse(stmt.test).split()), ops=["cond"], uses=test_uses
        )
        self._connect(incoming, cond["id"])
        self._current_node = cond["id"]
        self._collect_calls(stmt.test, " ".join(ast.unparse(stmt.test).split()))

        then_out = self.build_block(stmt.body, [(cond["id"], "true")])
        if stmt.orelse:
            else_out = self.build_block(stmt.orelse, [(cond["id"], "false")])
        else:
            else_out = [(cond["id"], "false")]
        join = self._add_node("join", stmt, text="endif", ops=[], line=stmt.end_lineno, end_line=stmt.end_lineno)
        for src, kind in then_out + else_out:
            edge_kind = kind if kind in ("true", "false") else "seq"
            self.edges.append({"from": src, "to": join["id"], "kind": edge_kind})
        return [(join["id"], "seq")]

    def _loop_header(self, scan: ast.AST, text: str, uses: list[dict], defs: list[dict]) -> dict:
        header = self._add_node("condition", scan, text=text, ops=["loop"], uses=uses, defs=defs)
        self._current_node = header["id"]
        self._collect_calls(scan, text)
        return header

    def _build_for(self, stmt: ast.For | ast.AsyncFor, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        iter_uses, unsupported = self._expr(stmt.iter, "iter")
        self.unsupported.extend(unsupported)
        target_defs = [
            {"name": name, "kind": "loop_target"} for name in _target_names(stmt.target)
        ]
        header = self._loop_header(
            stmt.iter,
            "for " + " ".join(ast.unparse(stmt.target).split()) + " in " + " ".join(ast.unparse(stmt.iter).split()),
            iter_uses,
            target_defs,
        )
        self._connect(incoming, header["id"])
        after = self._add_node("join", stmt, text="endfor", ops=[], line=stmt.end_lineno, end_line=stmt.end_lineno)
        ctx = {"break": after["id"], "continue": header["id"]}
        self.loop_stack.append(ctx)
        start = len(self.nodes)
        body_out = self.build_block(stmt.body, [(header["id"], "loop")])
        region_ids = [n["id"] for n in self.nodes[start:]]
        self.loop_stack.pop()
        for out in body_out:
            self.edges.append({"from": out[0], "to": header["id"], "kind": "loop-back"})
        if stmt.orelse:
            else_out = self.build_block(stmt.orelse, [(header["id"], "loop-exit")])
            for out in else_out:
                self.edges.append({"from": out[0], "to": after["id"], "kind": "seq"})
        else:
            self.edges.append({"from": header["id"], "to": after["id"], "kind": "loop-exit"})
        self.regions.append(
            {
                "kind": "for",
                "line": stmt.lineno,
                "end_line": stmt.end_lineno,
                "node_ids": region_ids,
            }
        )
        return [(after["id"], "seq")]

    def _build_while(self, stmt: ast.While, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        test_uses, unsupported = self._expr(stmt.test, "condition")
        self.unsupported.extend(unsupported)
        header = self._loop_header(stmt.test, "while " + " ".join(ast.unparse(stmt.test).split()), test_uses, [])
        self._connect(incoming, header["id"])
        after = self._add_node("join", stmt, text="endwhile", ops=[], line=stmt.end_lineno, end_line=stmt.end_lineno)
        self.loop_stack.append({"break": after["id"], "continue": header["id"]})
        start = len(self.nodes)
        body_out = self.build_block(stmt.body, [(header["id"], "loop")])
        region_ids = [n["id"] for n in self.nodes[start:]]
        self.loop_stack.pop()
        for out in body_out:
            self.edges.append({"from": out[0], "to": header["id"], "kind": "loop-back"})
        if stmt.orelse:
            else_out = self.build_block(stmt.orelse, [(header["id"], "loop-exit")])
            for out in else_out:
                self.edges.append({"from": out[0], "to": after["id"], "kind": "seq"})
        else:
            self.edges.append({"from": header["id"], "to": after["id"], "kind": "loop-exit"})
        self.regions.append({"kind": "while", "line": stmt.lineno, "end_line": stmt.end_lineno, "node_ids": region_ids})
        return [(after["id"], "seq")]

    def _build_return(self, stmt: ast.Return, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        uses, unsupported = self._expr(stmt.value, "return") if stmt.value else ([], [])
        self.unsupported.extend(unsupported)
        node = self._add_node("return", stmt, text=_snippet(self.source, stmt), ops=["return"], uses=uses)
        self._connect(incoming, node["id"])
        self._current_node = node["id"]
        self._collect_calls(stmt, _snippet(self.source, stmt))
        self.edges.append({"from": node["id"], "to": self.exit_id, "kind": "return"})
        return []

    def _build_jump(self, stmt: ast.stmt, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        if not self.loop_stack:
            self.unsupported.append(f"{type(stmt).__name__.lower()} outside loop at line {stmt.lineno}")
            kind = "break" if isinstance(stmt, ast.Break) else "continue"
            node = self._add_node("basic", stmt, text=kind, ops=[kind])
            self._connect(incoming, node["id"])
            return [(node["id"], "seq")]
        ctx = self.loop_stack[-1]
        kind = "break" if isinstance(stmt, ast.Break) else "continue"
        target = ctx["break"] if kind == "break" else ctx["continue"]
        node = self._add_node("basic", stmt, text=kind, ops=[kind])
        self._connect(incoming, node["id"])
        self.edges.append({"from": node["id"], "to": target, "kind": kind})
        return []

    def _build_try(self, stmt: ast.Try, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        self.coarse.append("try/except exceptional edges originate at the try marker, not at each raising statement")
        marker = self._add_node("basic", stmt, text="try", ops=["try"])
        self._connect(incoming, marker["id"])
        body_out = self.build_block(stmt.body, [(marker["id"], "seq")])
        join = self._add_node("join", stmt, text="endtry", ops=[], line=stmt.end_lineno, end_line=stmt.end_lineno)
        handler_outs: list[list[tuple[str, str]]] = []
        for handler in stmt.handlers:
            handler_incoming = [(marker["id"], "except")]
            uses: list[dict] = []
            if handler.type is not None:
                uses, unsupported = self._expr(handler.type, "except")
                self.unsupported.extend(unsupported)
            defs = [{"name": handler.name, "kind": "except_target"}] if handler.name else []
            if uses or defs:
                hnode = self._add_node(
                    "basic", handler, text="except", ops=["except"], uses=uses, defs=defs
                )
                self._connect(handler_incoming, hnode["id"])
                handler_incoming = [(hnode["id"], "seq")]
            handler_outs.append(self.build_block(handler.body, handler_incoming))
        else_out = self.build_block(stmt.orelse, body_out) if stmt.orelse else body_out
        all_out = else_out + [out for group in handler_outs for out in group]
        if stmt.finalbody:
            final_out = self.build_block(stmt.finalbody, all_out)
            for out in final_out:
                self.edges.append({"from": out[0], "to": join["id"], "kind": "seq"})
        else:
            for out in all_out:
                self.edges.append({"from": out[0], "to": join["id"], "kind": "seq"})
        return [(join["id"], "seq")]

    def _build_with(self, stmt: ast.With | ast.AsyncWith, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        uses: list[dict] = []
        defs: list[dict] = []
        for item in stmt.items:
            item_uses, unsupported = self._expr(item.context_expr, "with")
            uses.extend(item_uses)
            self.unsupported.extend(unsupported)
            if item.optional_vars is not None:
                for name in _target_names(item.optional_vars):
                    defs.append({"name": name, "kind": "with_target"})
        node = self._add_node("basic", stmt, text=_snippet(self.source, stmt), ops=["with"], uses=uses, defs=defs)
        self._connect(incoming, node["id"])
        return self.build_block(stmt.body, [(node["id"], "seq")])

    def _build_match(self, stmt: ast.Match, incoming: list[tuple[str, str]]) -> list[tuple[str, str]]:
        self.coarse.append("match-case pattern bindings are not fully modelled")
        subject_uses, unsupported = self._expr(stmt.subject, "condition")
        self.unsupported.extend(unsupported)
        cond = self._add_node(
            "condition", stmt, text="match " + " ".join(ast.unparse(stmt.subject).split()), ops=["cond"], uses=subject_uses
        )
        self._connect(incoming, cond["id"])
        join = self._add_node("join", stmt, text="endmatch", ops=[], line=stmt.end_lineno, end_line=stmt.end_lineno)
        for case in stmt.cases:
            case_incoming = [(cond["id"], "case")]
            case_defs = [{"name": n, "kind": "pattern"} for n in _pattern_names(case.pattern)]
            uses: list[dict] = []
            if case.guard is not None:
                uses, unsupported = self._expr(case.guard, "condition")
                self.unsupported.extend(unsupported)
            if case_defs or uses:
                cnode = self._add_node(
                    "basic", case, text="case", ops=["case"], defs=case_defs, uses=uses
                )
                self._connect(case_incoming, cnode["id"])
                case_incoming = [(cnode["id"], "seq")]
            out = self.build_block(case.body, case_incoming)
            for flow in out:
                self.edges.append({"from": flow[0], "to": join["id"], "kind": "seq"})
        return [(join["id"], "seq")]


def _pattern_names(pattern: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(pattern):
        if isinstance(node, ast.MatchAs) and node.name:
            names.append(node.name)
        elif isinstance(node, ast.MatchStar) and node.name:
            names.append(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.append(node.rest)
    return names


def compute_def_use(nodes: list[dict], edges: list[dict], entry_id: str, params: list[str]) -> list[dict]:
    node_by_id = {n["id"]: n for n in nodes}
    preds: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    for edge in edges:
        preds.setdefault(edge["to"], []).append(edge["from"])

    def_meta: dict[tuple[str, str], dict] = {}
    for node in nodes:
        for d in node["defs"]:
            def_meta[(node["id"], d["name"])] = {
                "node": node["id"],
                "line": node["line"],
                "kind": d["kind"],
            }

    out_defs: dict[str, dict[str, set[str]]] = {n["id"]: {} for n in nodes}
    changed = True
    while changed:
        changed = False
        for node in nodes:
            nid = node["id"]
            incoming: dict[str, set[str]] = {}
            if nid == entry_id:
                incoming = {p: {entry_id} for p in params}
            else:
                for pred in preds.get(nid, []):
                    for var, defs in out_defs.get(pred, {}).items():
                        incoming.setdefault(var, set()).update(defs)
            current = {var: set(defs) for var, defs in incoming.items()}
            for d in node["defs"]:
                current[d["name"]] = {nid}
            if current != out_defs[nid]:
                out_defs[nid] = current
                changed = True

    facts: list[dict] = []
    for node in nodes:
        nid = node["id"]
        if nid == entry_id:
            current = {p: {entry_id} for p in params}
        else:
            current = {}
            for pred in preds.get(nid, []):
                for var, defs in out_defs.get(pred, {}).items():
                    current.setdefault(var, set()).update(defs)
        for use in node["uses"]:
            reaching = sorted(current.get(use["name"], set()))
            if not reaching:
                facts.append(
                    {
                        "var": use["name"],
                        "def_node": None,
                        "def_line": None,
                        "def_kind": None,
                        "use_node": nid,
                        "use_line": node["line"],
                        "context": use["context"],
                    }
                )
            for def_node in reaching:
                meta = def_meta.get((def_node, use["name"]))
                if meta is None and def_node == entry_id:
                    meta = {"node": entry_id, "line": node_by_id[entry_id]["line"], "kind": "param"}
                if meta is None:
                    continue
                facts.append(
                    {
                        "var": use["name"],
                        "def_node": def_node,
                        "def_line": meta["line"],
                        "def_kind": meta["kind"],
                        "use_node": nid,
                        "use_line": node["line"],
                        "context": use["context"],
                    }
                )
        for d in node["defs"]:
            current[d["name"]] = {nid}

    facts.sort(key=lambda f: (f["use_line"] or 0, f["use_node"], f["var"], f["def_line"] or 0))
    return facts


def extract_function(
    source: str,
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    module_functions: set[str],
    imported_names: set[str],
) -> dict:
    extractor = PythonCfgExtractor(source, module_functions, imported_names)
    extractor.func_name = fn.name
    params = [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]
    if fn.args.vararg:
        params.append(fn.args.vararg.arg)
    if fn.args.kwarg:
        params.append(fn.args.kwarg.arg)
    entry = extractor._add_node(
        "entry", fn, text=f"def {fn.name}(...)", ops=["entry"], defs=[{"name": p, "kind": "param"} for p in params]
    )
    extractor.exit_id = f"py.{fn.name}.exit"
    exit_node = {
        "id": extractor.exit_id,
        "kind": "exit",
        "line": fn.end_lineno,
        "end_line": fn.end_lineno,
        "text": "return",
        "ops": ["exit"],
        "defs": [],
        "uses": [],
    }
    extractor.nodes.append(exit_node)
    body_out = extractor.build_block(fn.body, [(entry["id"], "seq")])
    for out in body_out:
        extractor.edges.append({"from": out[0], "to": extractor.exit_id, "kind": "seq"})

    reachable: set[str] = set()
    stack = [entry["id"]]
    adjacency: dict[str, list[str]] = {}
    for edge in extractor.edges:
        adjacency.setdefault(edge["from"], []).append(edge["to"])
    while stack:
        current = stack.pop()
        if current in reachable:
            continue
        reachable.add(current)
        stack.extend(adjacency.get(current, []))
    for node in extractor.nodes:
        node["reachable"] = node["id"] in reachable

    facts = compute_def_use(extractor.nodes, extractor.edges, entry["id"], params)
    return {
        "name": fn.name,
        "line": fn.lineno,
        "end_line": fn.end_lineno,
        "params": params,
        "nodes": extractor.nodes,
        "edges": extractor.edges,
        "def_use": facts,
        "calls": extractor.calls,
        "regions": extractor.regions,
        "coarse": extractor.coarse,
        "unsupported": sorted(set(extractor.unsupported)),
        "reachable_nodes": len(reachable),
    }


def extract_file(path: Path, function_names: list[str]) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    module_functions = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    imported_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported_names.add(alias.asname or alias.name)
    found = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    functions: dict[str, dict] = {}
    for name in function_names:
        if name not in found:
            raise SystemExit(f"python function not found: {name} in {path}")
        functions[name] = extract_function(source, found[name], module_functions, imported_names)
    return {
        "file": str(path),
        "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "functions": functions,
    }


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("usage: cfg_dfg_python_extract.py <file> <function[,function...]>", file=sys.stderr)
        return 2
    file_path = Path(argv[1]).resolve()
    names = [name for name in argv[2].split(",") if name]
    print(json.dumps(extract_file(file_path, names), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
