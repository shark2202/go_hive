import json,os,sqlite3,collections
db="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
c=sqlite3.connect(db)
rows=c.execute("SELECT unit_id,pkg,files,lines FROM analysis_units WHERE side='go' AND COALESCE(status,'pending')!='done' ORDER BY lines DESC").fetchall()
for uid,pkg,f,l in rows:
    p=os.path.join("bundles", uid.replace(':','__').replace('/','_')+".json")
    if not os.path.exists(p): print(f"{uid} MISSING"); continue
    d=json.load(open(p))
    refs=d.get("py_refs_seen_here") or []
    cnt=collections.Counter()
    for r in refs:
        # r like "core/framework/tools/xxx.py::Sym" or "framework/..."
        path=r.split("::")[0]
        parts=[x for x in path.split("/") if x]
        if "framework" in parts:
            i=parts.index("framework")
            pkg=parts[i+1] if len(parts)>i+1 else "?"
        elif "tools" in parts and "src" in parts:
            pkg="tools/src/"+"/".join(parts[parts.index("src")+1:parts.index("src")+2] or ["?"])
        else:
            pkg=parts[0] if parts else "?"
        cnt[pkg]+=1
    top=", ".join(f"{k}:{v}" for k,v in cnt.most_common(4))
    print(f"{uid:46s} n={len(refs):3d}  {top}")
