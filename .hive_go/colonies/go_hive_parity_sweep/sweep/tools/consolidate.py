import os,sqlite3,collections
ROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
PKGS=["internal/server","internal/cli","internal/agentloop","internal/credentials","internal/llm"]
db=sqlite3.connect(DB)
new=[]
for pkg in PKGS:
    db.execute("DELETE FROM analysis_units WHERE side='go' AND (pkg=? OR pkg LIKE ?)",(pkg,pkg+"/%"))
    g=collections.defaultdict(list); total=0
    for dp,dn,fn in os.walk(os.path.join(ROOT,pkg)):
        if "testdata" in dp: continue
        for f in fn:
            if not f.endswith(".go") or f.endswith("_test.go"): continue
            rp=os.path.relpath(os.path.join(dp,f),ROOT)
            n=sum(1 for _ in open(os.path.join(ROOT,rp),encoding="utf-8",errors="ignore"))
            g[os.path.basename(rp).split("_")[0].replace(".go","")].append((rp,n)); total+=n
    sizes={k:sum(n for _,n in v) for k,v in g.items()}
    big=sorted([k for k,v in sizes.items() if v>=600],key=lambda k:-sizes[k])
    small=[k for k in g if k not in big]
    sub=0
    for k in big: new.append((f"go:{pkg.replace('/','_')}/{k}",pkg+"/"+k,sizes[k])); sub+=sizes[k]
    if small:
        m=sum(sizes[k] for k in small); new.append((f"go:{pkg.replace('/','_')}/misc",pkg+"/misc",m)); sub+=m
    assert sub==total,(pkg,sub,total)
    print(f"{pkg:22s} 总{total:6d}  →  {len(big)}组 + misc={len(small)}键  校验OK")
for u,sub,l in new:
    db.execute("INSERT OR REPLACE INTO analysis_units (unit_id,side,pkg,rel,lines,status,updated_at) VALUES (?,?,?,?,?,'pending',datetime('now'))",(u,'go',sub,"go-hive/"+sub,l))
db.commit()
print(f"\n细分单元 {len(new)}")
for u,sub,l in sorted(new,key=lambda x:-x[2])[:6]: print(f"  {l:6d}  {sub}")
print("总单元:",db.execute("SELECT COUNT(*) FROM analysis_units").fetchone()[0])
print("done:",db.execute("SELECT COUNT(*),SUM(lines) FROM analysis_units WHERE status='done'").fetchone())
print("pending:",db.execute("SELECT COUNT(*),SUM(lines) FROM analysis_units WHERE COALESCE(status,'pending')!='done'").fetchone())
