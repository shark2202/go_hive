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

# Go: 所有 snake_case 字符串字面量，范围=工具注册与动作表相关文件
strlit=re.compile(r'"([a-z][a-z0-9_]{2,})"')
go=set(); per={}
targets=[]
for dp,dn,fn in os.walk(os.path.join(GO,"internal")):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        fp=os.path.join(dp,f)
        rel=os.path.relpath(fp,os.path.join(GO,"internal"))
        if not (rel.startswith("tools/") or rel.startswith("cli/session_tools") or
                rel.startswith("cli/tool_surface") or rel.startswith("cli/queen_tool") or
                rel.startswith("mcpregistry/")): continue
        txt=open(fp,encoding="utf-8",errors="ignore").read()
        ks=set(strlit.findall(txt))
        if ks: go|=ks; per[rel]=sorted(ks)

pyset=set()
for v in py.values(): pyset|=set(v)
def match(name):
    if name in go: return True
    # 前缀模糊：slack 的 add_reaction 对 slack_add_reaction
    for k in go:
        if k.endswith("_"+name) or k==name: return True
    return False
onlypy=sorted(n for n in pyset if not match(n))
print(f"python dirs={len(py)} pynames={len(pyset)} goname={len(go)} 未匹配={len(onlypy)}")
rows=[]
for k,v in sorted(py.items()):
    miss=[x for x in v if not match(x)]
    rows.append((k,len(v),len(v)-len(miss),miss))
rows.sort(key=lambda r:(-len(r[3]),-r[1]))
print(f"\n全命中 {sum(1 for r in rows if not r[3])} | 部分 {sum(1 for r in rows if r[3] and r[2])} | 零命中 {sum(1 for r in rows if not r[2])}")
print("\n===== 零命中 =====")
for k,n,h,m in rows:
    if not h: print(f"  {k:32s} {n:3d}  {', '.join(m[:4])}")
print("\n===== 部分命中 =====")
for k,n,h,m in rows:
    if h and m: print(f"  {k:32s} {h}/{n}  miss({len(m)}): {', '.join(m[:5])}")
json.dump({"py":py,"go":sorted(go),"rows":[[r[0],r[1],r[2],r[3]] for r in rows]}, open("toolnames2.json","w"), ensure_ascii=False)
