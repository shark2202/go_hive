"""剪枝版全仓扫描：os.walk + 跳过重目录。"""
import ast, os, re, pathlib
from collections import Counter

REPO = "/Users/mac/hive"
SKIP = {"node_modules",".git","dist","build",".venv","__pycache__",".hive_go",".mypy_cache","site-packages","venv","target"}
CH = {"hive","telegram","slack"}

py_hits, go_hits, ts_hits = [],[],[]
def walk(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP and not d.startswith(".")]
        for fn in fns:
            yield os.path.join(dp, fn)

files = list(walk(REPO))
print(f"# 扫描文件数 {len(files)}")

for f in files:
    if f.endswith(".py"):
        try: tree = ast.parse(open(f,encoding="utf-8",errors="ignore").read())
        except Exception: continue
        for n in ast.walk(tree):
            if isinstance(n,(ast.Set,ast.Tuple,ast.List)):
                vals=[e.value for e in n.elts if isinstance(e,ast.Constant) and isinstance(e.value,str)]
                if len(vals)==len(n.elts) and len(vals)>=2 and CH.issubset(set(vals)):
                    py_hits.append((f.replace(REPO+"/",""), n.lineno, sorted(vals)))
            if isinstance(n,ast.Compare):
                s=ast.unparse(n)
                if "channel" in s and any(f'"{c}"' in s for c in CH):
                    py_hits.append((f.replace(REPO+"/",""), n.lineno, ["cmp", s[:70]]))
    elif f.endswith(".go"):
        txt=open(f,encoding="utf-8",errors="ignore").read()
        for m in re.finditer(r'"([a-z_]{3,12})"', txt):
            if m.group(1) in CH:
                go_hits.append((f.replace(REPO+"/",""), txt[:m.start()].count("\n")+1, m.group(1)))
    elif f.endswith((".ts",".tsx")):
        txt=open(f,encoding="utf-8",errors="ignore").read()
        for i,line in enumerate(txt.splitlines(),1):
            if re.search(r"""['"](telegram|slack)['"]""", line, re.I) and "hannel" in line:
                ts_hits.append((f.replace(REPO+"/",""), i, line.strip()[:100]))

print("\n=== PY 通道集合字面量 ===")
for h in sorted(py_hits): print(f"  {h[0]}:L{h[1]}  {h[2]}")
print(f"\n=== GO 命中 {len(go_hits)} 处，按文件 ===")
for k,v in Counter(h[0] for h in go_hits).most_common(15): print(f"  {v:3d}  {k}")
print(f"\n=== TS 命中 {len(ts_hits)} 处 ===")
for h in ts_hits[:20]: print(f"  {h[0]}:L{h[1]}  {h[2]}")
