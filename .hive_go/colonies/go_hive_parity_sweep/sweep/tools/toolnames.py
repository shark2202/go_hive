import os,re,json
PY="/Users/mac/hive/tools/src/aden_tools/tools"
GO="/Users/mac/hive/go_hive/go-hive/internal/tools"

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
            if s.startswith("@mcp.tool") or s.startswith("@app.tool"):
                armed=True; continue
            if armed:
                m=re.match(r'(?:async )?def ([a-z][A-Za-z0-9_]*)\s*\(', s)
                if m:
                    names.add(m.group(1)); armed=False
                elif s and not s.startswith(("@","#")) and not s.startswith(")"):
                    armed=False
    if names: py[d]=sorted(names)

gokey=re.compile(r'^\s*"([a-z][a-z0-9_]*)"\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*,?\s*$', re.M)
go=set(); gobyfile={}
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        fp=os.path.join(dp,f)
        txt=open(fp,encoding="utf-8",errors="ignore").read()
        ks=set(m.group(1) for m in gokey.finditer(txt))
        if ks:
            go|=ks; gobyfile[os.path.relpath(fp,GO)]=sorted(ks)

pyset=set()
for v in py.values(): pyset|=set(v)
print(f"python tool dirs with @mcp.tool: {len(py)}   python tool names: {len(pyset)}")
print(f"go action keys: {len(go)}  in {len(gobyfile)} files")
onlypy=sorted(pyset-go); onlygo=sorted(go-pyset)
print(f"\n### 只在 Python ({len(onlypy)})")
for x in onlypy: print("  -",x)
print(f"\n### 只在 Go ({len(onlygo)})")
for x in onlygo: print("  +",x)
json.dump({"py":py,"go":sorted(go),"gobyfile":gobyfile,"only_py":onlypy,"only_go":onlygo}, open("toolnames.json","w"), ensure_ascii=False)
