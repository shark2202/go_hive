"""全仓扫通道硬编码点：Python 用 ast 精确找集合字面量/比较，Go 用词法扫描字符串字面量。"""
import ast, pathlib, re, json

REPO = pathlib.Path("/Users/mac/hive")
CH = {"hive","telegram","slack"}

py_hits, go_hits, ts_hits = [], [], []

# ---- Python ----
for f in REPO.rglob("*.py"):
    s = str(f)
    if "/node_modules/" in s or "/.git/" in s or "/tests/" in s or "/.hive_go/" in s: continue
    try: tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
    except Exception: continue
    for node in ast.walk(tree):
        if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
            vals = [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if len(vals) >= 2 and CH.issubset(set(vals)):
                py_hits.append((str(f).replace(str(REPO)+"/",""), node.lineno, vals))
        if isinstance(node, ast.Compare) and len(node.comparators) == 1:
            src = ast.unparse(node)
            if any(f'"{c}"' in src for c in CH) and ("channel" in src):
                py_hits.append((str(f).replace(str(REPO)+"/",""), node.lineno, ["cmp", src[:80]]))

# ---- Go ----
GO_STR = re.compile(r'"([a-z_]{3,12})"')
for f in REPO.rglob("*.go"):
    s = str(f)
    if "/.git/" in s or "/.hive_go/" in s: continue
    try: txt = f.read_text(encoding="utf-8", errors="ignore")
    except Exception: continue
    for m in GO_STR.finditer(txt):
        if m.group(1) in CH:
            ln = txt[:m.start()].count("\n")+1
            go_hits.append((str(f).replace(str(REPO)+"/",""), ln, m.group(1)))

# ---- TS/TSX ----
for f in REPO.rglob("*.[t]s*"):
    s = str(f)
    if "/node_modules/" in s or "/.git/" in s or "/dist/" in s: continue
    try: txt = f.read_text(encoding="utf-8", errors="ignore")
    except Exception: continue
    for ln, line in enumerate(txt.splitlines(), 1):
        if re.search(r"'telegram'|\"telegram\"|'slack'|\"slack\"", line, re.I):
            if "channel" in line.lower() or "Channel" in line:
                ts_hits.append((str(f).replace(str(REPO)+"/",""), ln, line.strip()[:110]))

print("=== PYTHON 通道集合/比较 ===")
for h in py_hits: print(h[0], "L"+str(h[1]), h[2])
print(f"\n=== GO 含通道名的字符串字面量 ({len(go_hits)}) ===")
from collections import Counter
byfile = Counter(h[0] for h in go_hits)
for k,v in byfile.most_common(20): print(f"  {v:3d}  {k}")
print(f"\n=== TS 通道相关行 ({len(ts_hits)}) ===")
for h in ts_hits[:25]: print(" ", h[0], "L"+str(h[1]), h[2])
