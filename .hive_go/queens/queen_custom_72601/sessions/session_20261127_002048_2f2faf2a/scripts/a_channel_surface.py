"""用 ast 结构化抽取 sentinel 的通道面（不靠正则）。"""
import ast, json, pathlib

ROOT = pathlib.Path("/Users/mac/hive/core/framework")
TARGETS = [ROOT/"sentinel", ROOT/"agent_loop/internals/sentinel_tool.py", ROOT/"server/routes_sentinel.py"]

CHANNEL_HINTS = ("hive","telegram","slack","feishu","lark","dingtalk","wecom","discord","email","webhook")

def walk_files(p):
    if p.is_file():
        yield p
    else:
        for f in sorted(p.rglob("*.py")):
            if "/tests/" in str(f): continue
            yield f

out = {"set_literals": [], "dict_literals": [], "dispatch": [], "classes": [], "call_sites": []}

for tgt in TARGETS:
    for f in walk_files(tgt):
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError as e:
            out.setdefault("parse_errors", []).append([str(f), str(e)])
            continue
        rel = str(f).replace(str(ROOT)+"/", "")
        for node in ast.walk(tree):
            # 集合/元组/列表字面量，元素全是通道名
            if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
                strs = [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if len(strs) == len(node.elts) and len(strs) >= 2:
                    hit = [s for s in strs if s.lower() in CHANNEL_HINTS]
                    if len(hit) >= 2:
                        out["set_literals"].append({"file": rel, "line": node.lineno, "values": strs})
            # 赋值：_VALID_CHANNELS = {...}
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for tg in targets:
                    if isinstance(tg, ast.Name) and "CHANNEL" in tg.id.upper():
                        v = node.value
                        if isinstance(v, (ast.Set, ast.Tuple, ast.List)):
                            out["dict_literals"].append({
                                "file": rel, "line": node.lineno, "name": tg.id,
                                "values": [e.value for e in v.elts if isinstance(e, ast.Constant)],
                            })
            # 分发：if ch == "x" / elif ch in {...}
            if isinstance(node, ast.Compare):
                s = ast.unparse(node)
                if any(h in s for h in CHANNEL_HINTS) and ("channel" in s or "chan" in s):
                    out["dispatch"].append({"file": rel, "line": node.lineno, "expr": s})
            if isinstance(node, ast.FunctionDef) and any(k in node.name.lower() for k in ("send","listener","inbound","channel")):
                out["classes"].append({
                    "kind": "func", "file": rel, "line": node.lineno, "name": node.name,
                    "args": [a.arg for a in node.args.args],
                })
            if isinstance(node, ast.ClassDef) and "Listener" in node.name:
                out["classes"].append({"kind":"class","file": rel,"line": node.lineno,"name": node.name,
                                       "bases":[ast.unparse(b) for b in node.bases]})
            # 字符串常量里出现通道名
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                v = node.value
                if v.lower() in CHANNEL_HINTS and len(v) <= 12:
                    out["call_sites"].append({"file": rel, "line": node.lineno, "literal": v})

out["set_literals"].sort(key=lambda x:(x["file"],x["line"]))
print(json.dumps(out, ensure_ascii=False, indent=1))
