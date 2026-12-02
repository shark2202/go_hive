import os,re,json
GOROOT="/Users/mac/hive/go_hive/go-hive"
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
IDX={}   # norm -> (orig, file, line)
for dp,dn,fn in os.walk(GOROOT):
    if "testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        p=os.path.join(dp,f); rel=os.path.relpath(p,GOROOT)
        try: lines=open(p,encoding="utf-8",errors="ignore").read().split("\n")
        except: continue
        for i,ln in enumerate(lines,1):
            for rx in (r'^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)',
                       r'^type\s+([A-Za-z_]\w*)',
                       r'^(?:const|var)\s+([A-Za-z_]\w*)',
                       r'^\s{1,4}([A-Za-z_]\w*)\s*(?:[A-Za-z_\[\]\*\.]+)?\s*=\s*"'):
                m=re.match(rx,ln)
                if m:
                    k=norm(m.group(1))
                    if k and k not in IDX: IDX[k]=(m.group(1),rel,i)
                    break
            # 结构体字段/常量块内的 Name: "x" 形态也收（工具声明）
            m=re.search(r'\bName:\s*"([a-z][a-z0-9_]{3,})"',ln)
            if m:
                k=norm(m.group(1))
                if k not in IDX: IDX[k]=(m.group(1),rel,i)
json.dump(IDX,open("go_decl_index.json","w"))
print("Go 声明索引:",len(IDX),"条")
