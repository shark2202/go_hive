import os,re,json,sqlite3,collections
GOROOT="/Users/mac/hive/go_hive/go-hive"
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
IDX=json.load(open("go_decl_index.json"))
PAT=re.compile(r'//\s*Parity:\s*(\S+?)::([A-Za-z_]\w*)')
DECL=re.compile(r'^(?:func\s+(?:\([^)]*\)\s*)?|type\s+|const\s+|var\s+)([A-Za-z_]\w*)')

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

db=sqlite3.connect(DB)
rows=db.execute("""SELECT unit_id,pkg FROM analysis_units WHERE status='done'
                   AND (evidence IS NULL OR evidence='') ORDER BY lines DESC""").fetchall()
print("待补证据单元:",len(rows))
out={}
for uid,pkg in rows:
    fs=files_for(pkg)
    anns=[]      # (py,sym,relfile,line)
    exports=[]   # (sym,relfile,line)
    for p in fs:
        rel=os.path.relpath(p,GOROOT)
        try: txt=open(p,encoding="utf-8",errors="ignore").read().split("\n")
        except: continue
        for i,ln in enumerate(txt,1):
            m=PAT.search(ln)
            if m and not m.group(2).startswith("_"): anns.append((m.group(1),m.group(2),rel,i))
            d=DECL.match(ln)
            if d:
                s=d.group(1)
                if s and s[0].isupper(): exports.append((s,rel,i))
    hits=[];miss=[]
    seen=set()
    for py,sym,rel,line in anns:
        if sym in seen: continue
        seen.add(sym)
        g=IDX.get(norm(sym))
        if g: hits.append(f"{sym}→{g[1]}:{g[2]}")
        else: miss.append(f"{sym}(注解 {rel}:{line})")
    parts=[]
    if anns:
        parts.append(f"Parity 注解 {len(seen)} 个去重符号")
        if hits: parts.append("命中 "+"；".join(hits[:7])+("…" if len(hits)>7 else ""))
        if miss: parts.append("未见同名 "+"；".join(miss[:5])+("…" if len(miss)>5 else ""))
    else:
        parts.append("0 条 Parity 注解（该单元为 Go 侧重组切块，无符号级映射可核）")
    if exports:
        ex=[f"{s}@{rel}:{l}" for s,rel,l in exports[:4]]
        parts.append(f"包内导出声明 {len(exports)} 个，抽 "+"；".join(ex))
    out[uid]="；".join(parts)
for k,v in list(out.items())[:6]: print("\n--",k,":\n  ",v[:300])
json.dump(out,open("evidence_backfill.json","w"),ensure_ascii=False,indent=1)
print("\n生成:",len(out),"条")
