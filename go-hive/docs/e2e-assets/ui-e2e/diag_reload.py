import json, subprocess, time, sys
ORCA="/usr/local/bin/orca"
BASE="http://127.0.0.1:8788"

def o(*a, t=90):
    try:
        p=subprocess.run([ORCA,*a,"--json"],capture_output=True,
                         text=True,timeout=t)
    except subprocess.TimeoutExpired:
        return {"ok":False,"error":"timeout"}
    try:
        return json.loads(p.stdout)
    except Exception:
        return {"ok":False,"raw":p.stdout[:300],"err":p.stderr[:300]}

def state(pg):
    e=("JSON.stringify({u:location.href,"
       "links:document.querySelectorAll(\"a[href*='/colony/']\").length,"
       "len:(document.body.innerText||'').length,"
       "head:(document.body.innerText||'').slice(0,200)})")
    r=o("eval","--page",pg,"--expression",e)
    if not r.get("ok"):
        return {"ok":False,"err":json.dumps(r.get("error"))[:160]}
    return json.loads(r["result"]["result"])

def poll(pg,label,n=6,gap=2):
    for i in range(n):
        time.sleep(gap)
        print(f" {label} {i} {json.dumps(state(pg))[:260]}",flush=True)

tabs=o("tab","list")
want=None
for t in tabs.get("result",{}).get("tabs",[]):
    if "8788" in (t.get("url") or ""):
        want=t
        break
if not want:
    print("no existing 8788 tab"); sys.exit(1)
pg=want["browserPageId"]
print(f"existing tab {pg} loaded={want.get('loaded')}",flush=True)
poll(pg,"before",3,2)
print("--- reload ---",flush=True)
print(json.dumps(o("goto","--page",pg,"--url",BASE+"/"))[:200],flush=True)
poll(pg,"after ",6,3)
print("--- page-context fetch ---",flush=True)
e=("fetch('/api/discover').then(r=>r.text())"
   ".then(t=>JSON.stringify({s:t.length}))"
   ".catch(e=>JSON.stringify({e:String(e)}))")
print(json.dumps(o("eval","--page",pg,"--expression",e))[:400],flush=True)
print("--- console ---",flush=True)
c=o("console","--page",pg,"--limit","60")
print(json.dumps(c)[:1500],flush=True)
