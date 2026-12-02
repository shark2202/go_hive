import json,os,sqlite3,re
db="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
c=sqlite3.connect(db)
rows=c.execute("SELECT unit_id, pkg, files, lines FROM analysis_units WHERE side='go' AND COALESCE(status,'pending')!='done' ORDER BY lines DESC").fetchall()
out=[]
for uid,pkg,f,l in rows:
    p=os.path.join("bundles", uid.replace(':','__').replace('/','_')+".json")
    n=0; ver=None
    if os.path.exists(p):
        d=json.load(open(p))
        n=len(d.get("py_refs_seen_here") or [])
        ver=d.get("verdict_suggestion")
    out.append((uid,pkg,f,l,n))
print(f"{'unit':46s} {'files':>5s} {'loc':>7s} {'pyrefs':>6s}")
for uid,pkg,f,l,n in out:
    print(f"{uid:46s} {f:5d} {l:7d} {n:6d}")
print("\n=== pyrefs==0 (三档快判) ===")
print(" ".join(u for u,p,f,l,n in out if n==0))
