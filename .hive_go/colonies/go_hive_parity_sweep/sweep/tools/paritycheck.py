import os,re,json,sqlite3
GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def files_for(pkg):
    parts=pkg.split("/")
    if len(parts)==2:
        d=os.path.join(GOROOT,pkg); out=[]
        for dp,dn,fn in os.walk(d):
            if "testdata" in dp: continue
            for f in fn:
                if f.endswith(".go") and not f.endswith("_test.go"): out.append(os.path.join(dp,f))
        return out
    d=os.path.join(GOROOT,*parts[:-1]); pre=parts[-1]
    if not os.path.isdir(d): return []
    return [os.path.join(d,f) for f in os.listdir(d) if f.endswith(".go") and not f.endswith("_test.go") and f.startswith(pre)]
# 全树符号索引
GLOBAL=set(); GLOBALFILES=[]
for dp,dn,fn in os.walk(GOROOT):
    if "testdata" in dp: continue
    for f in fn:
        if f.endswith(".go") and not f.endswith("_test.go"):
            p=os.path.join(dp,f); GLOBALFILES.append(p)
            t=open(p,encoding="utf-8",errors="ignore").read()
            for m in re.finditer(r'^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)',t,re.M): GLOBAL.add(norm(m.group(1)))
            for m in re.finditer(r'^type\s+([A-Za-z_]\w*)',t,re.M): GLOBAL.add(norm(m.group(1)))
            for m in re.finditer(r'^\s*([A-Z][A-Za-z0-9_]*)\s*(?:string\s*)?=\s*"',t,re.M): GLOBAL.add(norm(m.group(1)))
PAT=re.compile(r'//\s*Parity:\s*(\S+?)::([A-Za-z_]\w*)')
rows=sqlite3.connect(DB).execute("SELECT pkg,lines FROM analysis_units WHERE COALESCE(status,'pending')!='done' ORDER BY lines DESC").fetchall()
print(f"{'单元':36s} {'注解':>4s} {'全树缺':>5s}  样例")
tot=0
for pkg,l in rows:
    fs=files_for(pkg); syms=[]
    for p in fs:
        t=open(p,encoding="utf-8",errors="ignore").read()
        syms+= PAT.findall(t)
    miss=sorted({f"{a}::{b}" for a,b in syms if not b.startswith("_") and norm(b) not in GLOBAL})
    tot+=len(miss)
    print(f"{pkg:36s} {len(syms):>4d} {len(miss):>5d}  {', '.join(miss[:3])[:60]}")
print("候选缺口总数:",tot)
