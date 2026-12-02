import os,re,json,sqlite3,sys
GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
IDX=json.load(open("go_decl_index.json"))
PAT=re.compile(r'//\s*Parity:\s*(\S+?)::([A-Za-z_]\w*)')
def files_for(pkg):
    parts=pkg.split("/")
    if len(parts)==2:
        out=[]
        for dp,dn,fn in os.walk(os.path.join(GOROOT,pkg)):
            if "testdata" in dp: continue
            for f in fn:
                if f.endswith(".go") and not f.endswith("_test.go"): out.append(os.path.join(dp,f))
        return out
    d=os.path.join(GOROOT,*parts[:-1]); pre=parts[-1]
    if not os.path.isdir(d): return []
    return sorted(os.path.join(d,f) for f in os.listdir(d) if f.endswith(".go") and not f.endswith("_test.go") and f.startswith(pre))
db=sqlite3.connect(DB); out={}
for pkg,loc in db.execute("SELECT pkg,lines FROM analysis_units WHERE status='done' AND evidence_strength='C' ORDER BY lines DESC"):
    syms=set()
    for p in files_for(pkg):
        t=open(p,encoding="utf-8",errors="ignore").read()
        for m in PAT.finditer(t):
            if not m.group(2).startswith("_"):
                syms.add((m.group(1),m.group(2),os.path.relpath(p,GOROOT)))
    miss=sorted([(a,b,c) for a,b,c in syms if norm(b) not in IDX])
    out[pkg]={"loc":loc,"annotated":len(syms),"missing":[[a,b,c] for a,b,c in miss]}
    print(f"{pkg:32s} 行{loc:6d} 注解符号{len(syms):4d}  未见{len(miss):3d}  {', '.join(b for _,b,_ in miss[:4])}")
json.dump(out,open("annot_check.json","w"),ensure_ascii=False,indent=1)
print("\n合计未见:",sum(len(v["missing"]) for v in out.values()))
