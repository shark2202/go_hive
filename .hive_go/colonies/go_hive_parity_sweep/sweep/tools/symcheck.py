import os,re,json,sqlite3,sys
PYROOT="/Users/mac/hive"; GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def pydefs(path):
    out=set()
    try: lines=open(path,encoding="utf-8",errors="ignore").read().split("\n")
    except: return out
    for ln in lines:
        m=re.match(r'^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(',ln) or re.match(r'^class\s+([A-Za-z_]\w*)',ln)
        if m and not m.group(1).startswith("_"): out.add(m.group(1))
    return out
def gonames(pkgdir):
    out=set(); files=[]
    d=os.path.join(GOROOT,pkgdir)
    for dp,dn,fn in os.walk(d):
        if "testdata" in dp: continue
        for f in fn:
            if f.endswith(".go") and not f.endswith("_test.go"):
                files.append(os.path.join(dp,f))
    for p in files:
        t=open(p,encoding="utf-8",errors="ignore").read()
        for m in re.finditer(r'^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)',t,re.M): out.add(norm(m.group(1)))
        for m in re.finditer(r'^type\s+([A-Za-z_]\w*)',t,re.M): out.add(norm(m.group(1)))
        for m in re.finditer(r'^\s*([A-Z][A-Za-z0-9_]*)\s*=\s*"',t,re.M): out.add(norm(m.group(1)))
    return out,len(files)
def bundle_for(pkg):
    n="go__"+pkg.replace("/","_")+".json"
    p="bundles/"+n
    if os.path.exists(p):
        d=json.load(open(p)); return d.get("py_refs_seen_here",[])
    # try parent chain
    parts=pkg.split("/")
    for i in range(len(parts)-1,0,-1):
        n="go__"+("_".join(parts[:i]))+".json"
        if os.path.exists("bundles/"+n):
            return json.load(open("bundles/"+n)).get("py_refs_seen_here",[])
    return []
pkgs=[r[0] for r in sqlite3.connect(DB).execute("SELECT pkg FROM analysis_units WHERE COALESCE(status,'pending')!='done' ORDER BY lines DESC")]
report=[]
for pkg in pkgs:
    refs=[r for r in bundle_for(pkg) if r.startswith("core/framework") or r.startswith("framework")]
    if not refs: report.append((pkg,None,0,0,[])); continue
    pysyms=set(); used=[]
    for r in refs[:60]:
        cands=[os.path.join(PYROOT,r),os.path.join(PYROOT,"core/framework",r),os.path.join(PYROOT,"core",r)]
        for c in cands:
            if os.path.isfile(c):
                s=pydefs(c)
                if s: pysyms|=s; used.append(r); break
    g,gnf=gonames(pkg)
    miss=sorted([s for s in pysyms if norm(s) not in g])
    report.append((pkg,len(refs),len(pysyms),len(miss),miss[:12]))
print(f"{'包':38s} {'refs':>4s} {'py符号':>6s} {'缺':>4s}")
for pkg,nref,npy,nmiss,sample in report:
    tag="(无pyrefs)" if nref==0 else f"{nmiss}"
    print(f"{pkg:38s} {str(nref or '-'):>4s} {npy:>6d} {tag:>4s}  {sample if nmiss else ''}")
json.dump([r for r in report],open("symcheck.json","w"),ensure_ascii=False)
