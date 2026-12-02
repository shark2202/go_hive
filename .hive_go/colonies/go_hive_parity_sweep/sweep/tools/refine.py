import os,sqlite3,collections,json
ROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
LU=json.load(open("/tmp/_lu.json")) if os.path.exists("/tmp/_lu.json") else None
ASSIGNED=json.load(open("/tmp/_assigned.json"))
db=sqlite3.connect(DB)
new=[]
for pkg,assigned in ASSIGNED.items():
    d=os.path.join(ROOT,pkg); files=[]
    for dp,dn,fn in os.walk(d):
        if "testdata" in dp: continue
        for f in fn:
            if f.endswith(".go") and not f.endswith("_test.go"):
                rp=os.path.relpath(os.path.join(dp,f),ROOT)
                if rp not in assigned: files.append((rp,sum(1 for _ in open(os.path.join(ROOT,rp),encoding="utf-8",errors="ignore"))))
    g=collections.defaultdict(list)
    for rp,n in files:
        k=os.path.basename(rp).split("_")[0].replace(".go","")
        g[k].append((rp,n))
    big=[k for k in g if sum(n for _,n in g[k])>=600]
    small=[k for k in g if k not in big]
    for k in big:
        fs=g[k]; new.append((f"go:{pkg.replace('/','_')}__{k}",pkg+"/"+k,sum(n for _,n in fs)))
    if small:
        fs=[x for k in small for x in g[k]]
        new.append((f"go:{pkg.replace('/','_')}__misc",pkg+"/misc",sum(n for _,n in fs)))
    db.execute("DELETE FROM analysis_units WHERE pkg=? AND side='go'",(pkg+"/rest",))
for u,sub,l in new:
    db.execute("INSERT OR REPLACE INTO analysis_units (unit_id,side,pkg,rel,lines,status,updated_at) VALUES (?,?,?,?,?,'pending',datetime('now'))",(u,'go',sub,"go-hive/"+sub,l))
db.commit()
for u,sub,l in sorted(new,key=lambda x:-x[2]): print(f"  {l:6d}  {sub}")
print("总单元:",db.execute("SELECT COUNT(*) FROM analysis_units").fetchone()[0])
print("pending:",db.execute("SELECT COUNT(*),SUM(lines) FROM analysis_units WHERE COALESCE(status,'pending')!='done'").fetchone())
