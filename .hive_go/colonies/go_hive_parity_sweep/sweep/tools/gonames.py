import os,re,json
GO="/Users/mac/hive/go_hive/go-hive/internal"
name_field=re.compile(r'\bName:\s*"([a-z][a-z0-9_]*)"')
table=re.compile(r'^\s*"([a-z][a-z0-9_]*)"\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*,?\s*$', re.M)
names=set(); per={}
for dp,dn,fn in os.walk(GO):
    if "/testdata" in dp: continue
    for f in fn:
        if not f.endswith(".go") or f.endswith("_test.go"): continue
        fp=os.path.join(dp,f)
        txt=open(fp,encoding="utf-8",errors="ignore").read()
        ks=set(name_field.findall(txt))|set(m.group(1) for m in table.finditer(txt))
        if ks: names|=ks; per[os.path.relpath(fp,GO)]=sorted(ks)
print("go declared tool names:", len(names))
json.dump({"go":sorted(names),"per":per}, open("gonames.json","w"))
