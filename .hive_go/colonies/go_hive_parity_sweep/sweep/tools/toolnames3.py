import os,re,json
PY="/Users/mac/hive/tools/src/aden_tools/tools"
GO="/Users/mac/hive/go_hive/go-hive"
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

# Go: 精确工具名 = 动作表键（"name": ident) + 注册表字符串
keyre=re.compile(r'^\s*"([a-z][a-z0-9_]*)"\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*,?\s*$', re.M)
go=set()
for dp,dn,fn in os.walk(os.path.join(GO,"internal")):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        txt=open(os.path.join(dp,f),encoding="utf-8",errors="ignore").read()
        go|=set(m.group(1) for m in keyre.finditer(txt))
# 注册表文件里的字符串字面量（builtin/harness 工具在此）
extra=[]
for rel in ["cli/session_tools_harness_groups.go","cli/queen_tool_library.go","tools/category_additions.go","tools/tier_defaults.go","tools/tool_surface.go"]:
    fp=os.path.join(GO,"internal",rel)
    if os.path.exists(fp):
        go|=set(re.findall(r'"([a-z][a-z0-9_]{2,})"', open(fp,encoding="utf-8",errors="ignore").read())); extra.append(rel)
print("go names:", len(go), "| extra registries:", extra)

def stem(d): return d[:-5] if d.endswith("_tool") else d
rows=[]
for d,v in sorted(py.items()):
    s=stem(d); hit=[];miss=[]
    for n in v:
        if n in go or f"{s}_{n}" in go or f"{s}{n}" in go: hit.append(n)
        else: miss.append(n)
    rows.append((d,len(v),len(hit),miss))
rows.sort(key=lambda r:(-len(r[3]),-r[1]))
print(f"\n全命中 {sum(1 for r in rows if not r[3])} | 部分 {sum(1 for r in rows if r[3] and r[2])} | 零命中 {sum(1 for r in rows if not r[2])}")
print("\n===== 零命中 =====")
for d,n,h,m in rows:
    if not h: print(f"  {d:32s} {n:3d}  {', '.join(m[:4])}")
print("\n===== 部分命中 =====")
for d,n,h,m in rows:
    if h and m: print(f"  {d:32s} {h}/{n} miss({len(m)}): {', '.join(m[:5])}")
json.dump({"rows":[[r[0],r[1],r[2],r[3]] for r in rows]}, open("toolnames3.json","w"), ensure_ascii=False)
