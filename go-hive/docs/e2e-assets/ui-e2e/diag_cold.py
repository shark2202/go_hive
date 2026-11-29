import json, subprocess, time, sys
ORCA="/usr/local/bin/orca"; BASE="http://127.0.0.1:8788"

def o(*a, t=90):
    try: p=subprocess.run([ORCA,*a,"--json"],capture_output=True,text=True,timeout=t)
    except subprocess.TimeoutExpired: return {"ok":False,"error":"timeout"}
    try: return json.loads(p.stdout)
    except Exception: return {"ok":False,"raw":p.stdout[:300],"err":p.stderr[:300]}

def ev(pg,expr):
    r=o("eval","--page",pg,"--expression",expr)
    if not r.get("ok"): return {"__err":json.dumps(r.get("error"))[:200]}
    return json.loads(r["result"]["result"])

RES="""JSON.stringify(performance.getEntriesByType('resource')
  .filter(e=>e.name.includes('/api/'))
  .map(e=>({n:e.name.replace(location.origin,''),ms:Math.round(e.duration),
            st:e.responseStatus||null})))"""

ST="""JSON.stringify({u:location.href,
  links:[...document.querySelectorAll("a[href*='/colony/']")].map(a=>a.getAttribute('href')),
  body:(document.body.innerText||'').replace(/\\n+/g,'|').slice(0,300)})"""

create=o("tab","create","--url",BASE+"/")
pg=create.get("result",{}).get("browserPageId")
print("page:",pg, "create_ok:",create.get("ok"), flush=True)
if not pg: print(json.dumps(create)[:400]); sys.exit(2)

for i in range(5):
    time.sleep(3)
    print(f"[{i*3+3}s] {json.dumps(ev(pg,ST))[:400]}", flush=True)

print("\n-- API calls the SPA made --", flush=True)
print(json.dumps(ev(pg,RES))[:1200], flush=True)

print("\n-- console --", flush=True)
c=o("console","--page",pg,"--limit","80")
res=c.get("result") or {}
msgs=res.get("messages") or res.get("console") or []
for m in msgs[:40]:
    if isinstance(m,dict):
        print(f"  {m.get('level','?'):7} {str(m.get('text',''))[:220]}", flush=True)
    else:
        print(f"  {m}", flush=True)
o("tab","close","--page",pg)
