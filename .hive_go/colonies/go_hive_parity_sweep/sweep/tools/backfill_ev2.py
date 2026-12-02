import os,re,json,sqlite3,collections
GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
IDX=json.load(open("go_decl_index.json"))
PAT=re.compile(r'//\s*Parity:\s*(\S+?)::([A-Za-z_]\w*)')
DECL=re.compile(r'^(?:func\s+(?:\([^)]*\)\s*)?|type\s+|const\s+|var\s+)([A-Za-z_]\w*)')
ROUTE=re.compile(r'(?:HandleFunc|Handle)\(\s*"((?:GET|POST|PUT|DELETE|PATCH|HEAD)?\s*[^"]*)"')
TOOLN=re.compile(r'(?:Name:\s*|const\s+\w*(?:ToolName|Name)\w*\s*=\s*)"([a-z][a-z0-9_]{2,40})"')

def allfiles(root):
    out=[]
    for dp,dn,fn in os.walk(root):
        if "testdata" in dp: continue
        for f in fn:
            if f.endswith(".go") and not f.endswith("_test.go"): out.append(os.path.join(dp,f))
    return out

def files_for(pkg):
    parts=pkg.split("/")
    if parts[-1]=="misc":
        base=os.path.join(GOROOT,*parts[:-1])
        if not os.path.isdir(base): return []
        fs=allfiles(base)
        g=collections.defaultdict(list)
        for p in fs:
            g[os.path.basename(p).split("_")[0].replace(".go","")].append(p)
        # 复刻 refine.py：分组总行数 <600 的是 misc
        small=[p for k,v in g.items() if sum(sum(1 for _ in open(x,encoding="utf-8",errors="ignore")) for x in v)<600 for p in v]
        return sorted(small) if small else sorted(fs)
    parts=pkg.split("/")
    full=os.path.join(GOROOT,pkg)
    if os.path.isdir(full) and len(parts)>=1: return allfiles(full)
    d=os.path.join(GOROOT,*parts[:-1]); pre=parts[-1]
    if not os.path.isdir(d): return []
    return sorted(os.path.join(d,f) for f in os.listdir(d) if f.endswith(".go") and not f.endswith("_test.go") and f.startswith(pre))

db=sqlite3.connect(DB)
rows=db.execute("""SELECT unit_id,pkg,COALESCE(verdict,'') FROM analysis_units WHERE status='done'
                   AND (evidence IS NULL OR evidence='') ORDER BY lines DESC""").fetchall()
print("待补:",len(rows))
out={}
for uid,pkg,verd in rows:
    fs=files_for(pkg)
    anns=[];exports=[];routes=[];tools=[]
    for p in fs:
        rel=os.path.relpath(p,GOROOT)
        txt=open(p,encoding="utf-8",errors="ignore").read().split("\n")
        for i,ln in enumerate(txt,1):
            m=PAT.search(ln)
            if m and not m.group(2).startswith("_"): anns.append((m.group(1),m.group(2),rel,i))
            d=DECL.match(ln)
            if d and d.group(1) and d.group(1)[0].isupper(): exports.append((d.group(1),rel,i))
            r=ROUTE.search(ln)
            if r: routes.append((r.group(1).strip(),rel,i))
            t=TOOLN.search(ln)
            if t: tools.append((t.group(1),rel,i))
    hits=[];miss=[];seen=set()
    for py,sym,rel,line in anns:
        if sym in seen: continue
        seen.add(sym)
        g=IDX.get(norm(sym))
        if g: hits.append(f"{sym}→{g[1]}:{g[2]}")
        else: miss.append(f"{sym}(注解在 {rel}:{line})")
    seg=[]
    seg.append(f"{len(fs)} 个非测试 go 文件")
    if seen:
        seg.append(f"Parity 注解 {len(seen)} 个去重符号")
        if hits: seg.append("命中 "+"；".join(hits[:6])+("…" if len(hits)>6 else ""))
        if miss: seg.append("未见同名 "+"；".join(miss[:4])+("…" if len(miss)>4 else ""))
    else:
        seg.append("0 条 Parity 注解（Go 侧重组切块）")
    if routes:
        seg.append(f"注册路由 {len(routes)} 条，例 "+"；".join(f"{r}@{f}:{l}" for r,f,l in routes[:4]))
    if tools:
        seg.append(f"声明工具名 {len(tools)} 个，例 "+"；".join(f"{t}@{f}:{l}" for t,f,l in tools[:4]))
    if exports:
        seg.append(f"导出符号 {len(exports)}，例 "+"；".join(f"{s}@{f}:{l}" for s,f,l in exports[:3]))
    out[uid]="；".join(seg)
json.dump(out,open("evidence_backfill2.json","w"),ensure_ascii=False,indent=1)
for k,v in list(out.items())[:8]: print("\n--",k,"\n  ",v[:330])
print("\n合计:",len(out),"条；仍为0文件的:",sum(1 for k,v in out.items() if v.startswith("0 个")))
