import os,re,json,sqlite3,sys
PYROOT="/Users/mac/hive"; GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
IDX=json.load(open("go_decl_index.json"))
def resolve(pypath):
    for c in (os.path.join(PYROOT,pypath),os.path.join(PYROOT,"core",pypath),
              os.path.join(PYROOT,"core/framework",pypath)):
        if os.path.isfile(c): return c
    return None
def pydefs(p):
    out=[]
    try: lines=open(p,encoding="utf-8",errors="ignore").read().split("\n")
    except: return out
    for i,ln in enumerate(lines,1):
        m=re.match(r'^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(',ln) or re.match(r'^class\s+([A-Za-z_]\w*)',ln)
        if m and not m.group(1).startswith("_"): out.append((m.group(1),i))
    return out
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
PAT=re.compile(r'//\s*Parity:\s*(\S+?)::([A-Za-z_]\w*)')
db=sqlite3.connect(DB)
pkg=sys.argv[1]
row=db.execute("SELECT unit_id,lines FROM analysis_units WHERE pkg=?",(pkg,)).fetchone()
if not row: print("not found"); sys.exit()
u,loc=row
fs=files_for(pkg)
annots=[]
for p in fs:
    t=open(p,encoding="utf-8",errors="ignore").read()
    for m in PAT.finditer(t):
        annots.append((os.path.relpath(p,GOROOT),m.group(1),m.group(2)))
print(f"== {pkg}  {loc} 行  {len(fs)} 文件  {len(annots)} 条注解 ==")
pyfiles={}
for gf,pyf,sym in annots:
    pp=resolve(pyf)
    if pp and pp not in pyfiles: pyfiles[pp]=pyf
print(f"解析到 Python 文件 {len(pyfiles)} 个")
unres=[]
for pp,pypath in sorted(pyfiles.items()):
    for sym,ln in pydefs(pp):
        if norm(sym) not in IDX: unres.append((pypath,ln,sym))
print(f"Python 公开符号去重后 {len({s for pp in pyfiles for s,_ in pydefs(pp)})} 个；Go 声明索引中未见 {len(unres)} 个")
for a,b,c in unres[:25]: print(f"   {a}:{b}  {c}")
if len(unres)>25: print(f"   ... 另 {len(unres)-25} 个")
json.dump({"pkg":pkg,"unresolved":unres}, open(f"/tmp/cu_{pkg.replace('/','_')}.json","w"))
