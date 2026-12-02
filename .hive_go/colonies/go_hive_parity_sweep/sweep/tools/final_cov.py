import os,re,json
PY="/Users/mac/hive/tools/src/aden_tools/tools"
GO="/Users/mac/hive/go_hive/go-hive/internal"
lit=re.compile(r'"([a-z][a-z0-9_]{4,})"')
go=set(); per={}
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        rel=os.path.relpath(os.path.join(dp,f),GO)
        if not (rel.startswith("tools/") or rel.startswith("senders/") or
                rel.startswith("cli/session_tools") or rel.startswith("cli/queen_tool") or
                "tool_surface" in rel or rel.startswith("mcpregistry/")): continue
        txt=open(os.path.join(dp,f),encoding="utf-8",errors="ignore").read()
        ks=set(lit.findall(txt))
        if ks: go|=ks; per[rel]=sorted(ks)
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
def stem(d): return d[:-5] if d.endswith("_tool") else d
rows=[]
for d,v in sorted(py.items()):
    s=stem(d); hit=[];miss=[]
    for n in v:
        if n in go or f"{s}_{n}" in go: hit.append(n)
        else: miss.append(n)
    rows.append((d,len(v),len(hit),miss))
rows.sort(key=lambda r:(-len(r[3]),-r[1]))
tot=sum(r[1] for r in rows); hitn=sum(r[2] for r in rows)
print(f"python dirs={len(rows)} tools={tot} hit={hitn} miss={tot-hitn}")
print(f"全命中 {sum(1 for r in rows if not r[3])} | 部分 {sum(1 for r in rows if r[3] and r[2])} | 零命中 {sum(1 for r in rows if not r[2])}")
print("\n===== 未命中明细 =====")
for d,n,h,m in rows:
    if m: print(f"  {d:32s} {h}/{n}  miss: {', '.join(m)}")
json.dump({"rows":[[r[0],r[1],r[2],r[3]] for r in rows],"go":sorted(go)}, open("final_cov.json","w"), ensure_ascii=False)
