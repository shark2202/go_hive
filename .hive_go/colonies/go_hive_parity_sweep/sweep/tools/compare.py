import json,re
tn=json.load(open("toolnames3.json")) if False else None
import os
PY="/Users/mac/hive/tools/src/aden_tools/tools"
# 重新抽 python（@mcp.tool）
py={}
for d in sorted(os.listdir(PY)):
    p=os.path.join(PY,d)
    if not os.path.isdir(p): continue
    names=set()
    for f in os.listdir(p):
        if not f.endswith(".py"): continue
        lines=open(os.path.join(p,f),encoding="utf-8",errors="ignore").read().split("\n")
        armed=False
        for ln in lines:
            s=ln.strip()
            if s.startswith("@mcp.tool") or s.startswith("@app.tool"): armed=True; continue
            if armed:
                m=re.match(r'(?:async )?def ([a-z][A-Za-z0-9_]*)\s*\(', s)
                if m: names.add(m.group(1)); armed=False
                elif s and not s.startswith(("@","#",")")): armed=False
    if names: py[d]=sorted(names)
go=set(json.load(open("gonames.json"))["go"])
def stem(d): return d[:-5] if d.endswith("_tool") else d
rows=[]
for d,v in sorted(py.items()):
    s=stem(d); hit=[];miss=[]
    for n in v:
        if n in go or f"{s}_{n}" in go: hit.append(n)
        else: miss.append(n)
    rows.append((d,len(v),len(hit),miss))
rows.sort(key=lambda r:(-len(r[3]),-r[1]))
print(f"全命中 {sum(1 for r in rows if not r[3])} | 部分 {sum(1 for r in rows if r[3] and r[2])} | 零命中 {sum(1 for r in rows if not r[2])}")
print(f"python 工具总数 {sum(r[1] for r in rows)}  命中 {sum(r[2] for r in rows)}")
print("\n===== 零命中 =====")
for d,n,h,m in rows:
    if not h: print(f"  {d:32s} {n:3d}  {', '.join(m[:3])}")
print("\n===== 部分命中 =====")
for d,n,h,m in rows:
    if h and m: print(f"  {d:32s} {h}/{n} miss({len(m)}): {', '.join(m[:6])}")
json.dump({"rows":[[r[0],r[1],r[2],r[3]] for r in rows]}, open("compare.json","w"), ensure_ascii=False)
