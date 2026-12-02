import os,re,json,collections
PY="/Users/mac/hive/tools/src/aden_tools/tools"
GO="/Users/mac/hive/go_hive/go-hive/internal"
pats=[re.compile(r'\bName:\s*"([a-z][a-z0-9_]{3,})"'),re.compile(r'\baction:\s*"([a-z][a-z0-9_]{3,})"'),
      re.compile(r'\bAction:\s*"([a-z][a-z0-9_]{3,})"'),re.compile(r'ToolName\s*(?:string)?\s*=\s*"([a-z][a-z0-9_]{3,})"')]
name2file=collections.defaultdict(list)
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        rel=os.path.relpath(os.path.join(dp,f),GO)
        if not rel.startswith("tools/"): continue
        txt=open(os.path.join(dp,f),encoding="utf-8",errors="ignore").read()
        for rx in pats:
            for m in rx.findall(txt): name2file[m].append(rel)
py={}
for d in sorted(os.listdir(PY)):
    p=os.path.join(PY,d)
    if not os.path.isdir(p): continue
    ns=set()
    for f in os.listdir(p):
        if not f.endswith(".py"): continue
        armed=False
        for ln in open(os.path.join(p,f),encoding="utf-8",errors="ignore"):
            s=ln.strip()
            if s.startswith("@mcp.tool") or s.startswith("@app.tool"): armed=True; continue
            if armed:
                m=re.match(r'(?:async )?def ([a-z][A-Za-z0-9_]*)\s*\(',s)
                if m: ns.add(m.group(1)); armed=False
                elif s and not s.startswith(("@","#",")")): armed=False
    if ns: py[d]=ns
def stem(d): return d[:-5] if d.endswith("_tool") else d
rows=[]
for d,ns in sorted(py.items()):
    s=stem(d); files=collections.Counter(); miss=[]
    for n in ns:
        cand=name2file.get(n) or name2file.get(f"{s}_{n}")
        if cand:
            for c in set(cand): files[c]+=1
        else: miss.append(n)
    rows.append({"py":d,"tools":len(ns),"go_files":dict(files),"miss":miss})
ok=[r for r in rows if not r["miss"]]
part=[r for r in rows if r["miss"] and r["go_files"]]
zero=[r for r in rows if r["miss"] and not r["go_files"]]
print(f"python provider dirs={len(rows)}  全落点={len(ok)}  部分={len(part)}  零落点={len(zero)}")
print(f"总工具数={sum(r['tools'] for r in rows)}  有落点={sum(r['tools']-len(r['miss']) for r in rows)}")
print("\n== 零落点 =="); [print(" ",r["py"],r["tools"],r["miss"][:6]) for r in zero]
print("\n== 部分落点 =="); [print(f"  {r['py']:26s} {r['tools']-len(r['miss'])}/{r['tools']} miss={r['miss'][:4]}") for r in part]
json.dump(rows,open("provider_map.json","w"),ensure_ascii=False,indent=1)
print("\n== 落点文件 top15 ==")
c=collections.Counter()
for r in rows:
    for f,n in r["go_files"].items(): c[f]+=n
for f,n in c.most_common(15): print(f"  {n:4d}  {f}")
