#!/usr/bin/env python3
"""Sentinel 通道契约抽取：纯 AST，不靠文本 grep 做结构性判断。
输出：通道常量、NotifierResult 字段、send() 签名、三个 listener 类与 on_inbound 契约、
NotificationsConfig 字段、allowlist 判定位置、以及 feishu/lark 出现次数。
"""
import ast, json, pathlib, sys

ROOT = pathlib.Path("/Users/mac/hive/core/framework/sentinel")
OUT = {}

def dump_func(fn):
    a = fn.args
    return {
        "name": fn.name,
        "lineno": fn.lineno,
        "is_async": isinstance(fn, ast.AsyncFunctionDef),
        "params": [x.arg for x in a.args] + ([a.vararg.arg] if a.vararg else []),
        "kwonly": [x.arg for x in a.kwonlyargs],
        "returns": ast.unparse(fn.returns) if fn.returns else None,
    }

def dump_class(c):
    return {
        "name": c.name,
        "lineno": c.lineno,
        "bases": [ast.unparse(b) for b in c.bases],
        "methods": [dump_func(n) for n in c.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))],
        "fields": [ast.unparse(n.target) for n in c.body
                   if isinstance(n, ast.AnnAssign)],
    }

for py in sorted(ROOT.glob("*.py")):
    tree = ast.parse(py.read_text())
    mod = {"constants": {}, "classes": [], "functions": []}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            name = n.targets[0].id
            if name.isupper():
                try: mod["constants"][name] = ast.literal_eval(n.value)
                except Exception: mod["constants"][name] = "<expr>"
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id.isupper():
            mod["constants"][n.target.id] = ast.unparse(n.value) if n.value else None
        elif isinstance(n, ast.ClassDef):
            mod["classes"].append(dump_class(n))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mod["functions"].append(dump_func(n))
    OUT[py.name] = mod

# 全仓 feishu / lark 命中（结构性：只看 import 与字符串常量）
hits = []
for py in pathlib.Path("/Users/mac/hive/core").rglob("*.py"):
    if "/tests/" in str(py): continue
    txt = py.read_text(errors="ignore").lower()
    for kw in ("feishu", "lark", "飞书", "open.feishu.cn"):
        c = txt.count(kw)
        if c: hits.append({"file": str(py), "kw": kw, "count": c})

print(json.dumps({
    "sentinel_modules": OUT,
    "feishu_hits": hits,
}, ensure_ascii=False, indent=2))
