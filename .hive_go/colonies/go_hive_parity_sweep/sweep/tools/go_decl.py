import os,re
GO="/Users/mac/hive/go_hive/go-hive/internal"
pats=[("Name:",re.compile(r'\bName:\s+"([a-z][a-z0-9_]{3,})"')),
      ("action:",re.compile(r'\baction:\s+"([a-z][a-z0-9_]{3,})"')),
      ("Action:",re.compile(r'\bAction:\s+"([a-z][a-z0-9_]{3,})"')),
      ("ToolName",re.compile(r'ToolName\s*(?:string)?\s*=\s*"([a-z][a-z0-9_]{3,})"'))]
allnames=set(); per={}; bykind={}
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        p=os.path.join(dp,f)
        rel=os.path.relpath(p,GO)
        if not (rel.startswith("tools/") or rel.startswith("senders/") or "tool_surface" in rel or rel.startswith("mcpregistry/") or rel.startswith("cli/session_tools") or rel.startswith("cli/queen_tool")): continue
        txt=open(p,encoding="utf-8",errors="ignore").read()
        for kind,rx in pats:
            for m in rx.findall(txt):
                allnames.add(m); bykind[kind]=bykind.get(kind,0)+1
                per.setdefault(rel,set()).add(m)
print("distinct declared tool names:",len(allnames))
print("raw hit counts:",bykind)
print("files with decls:",len(per))
big=sorted(((len(v),k) for k,v in per.items()),reverse=True)[:8]
for n,k in big: print(f"  {n:4d}  {k}")
