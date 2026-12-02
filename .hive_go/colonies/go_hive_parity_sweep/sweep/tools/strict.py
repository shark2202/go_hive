import os,re,json
PY="/Users/mac/hive/tools/src/aden_tools/tools"
GO="/Users/mac/hive/go_hive/go-hive/internal"
pats=[re.compile(r'\bName:\s+"([a-z][a-z0-9_]{3,})"'),re.compile(r'\baction:\s+"([a-z][a-z0-9_]{3,})"'),
      re.compile(r'\bAction:\s+"([a-z][a-z0-9_]{3,})"'),re.compile(r'ToolName\s*(?:string)?\s*=\s*"([a-z][a-z0-9_]{3,})"')]
decl=set()
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        rel=os.path.relpath(os.path.join(dp,f),GO)
        if not (rel.startswith("tools/") or rel.startswith("senders/") or "tool_surface" in rel or rel.startswith("mcpregistry/") or rel.startswith("cli/session_tools") or rel.startswith("cli/queen_tool")): continue
        txt=open(os.path.join(dp,f),encoding="utf-8",errors="ignore").read()
        for rx in pats: decl|=set(rx.findall(txt))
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
miss=[];tot=0;hit=0
for d,ns in sorted(py.items()):
    s=stem(d)
    for n in ns:
        tot+=1
        if n in decl or f"{s}_{n}" in decl: hit+=1
        else: miss.append(f"{d}:{n}")
print(f"strict: py tools={tot} declared-hit={hit} miss={len(miss)}")
print("missed:", miss[:40])
extra=sorted(decl-set().union(*[set(f"{stem(d)}_{n}" for n in ns)|ns for d,ns in py.items()]))
print(f"\ngo-only declared names: {len(extra)}  sample: {extra[:15]}")
