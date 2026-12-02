import os, re, json, sys
ROOT="/Users/mac/hive/go_hive/go-hive"
pat=re.compile(r'\b(func|type|const|var)\s+(\(?[^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)')
methods=re.compile(r'^func\s+\([^)]*\)\s+([A-Za-z_][A-Za-z0-9_]*)')
decls=re.compile(r'^(?:func|type)\s+([A-Za-z_][A-Za-z0-9_]*)')
idx={}
files=0
for dp,dn,fn in os.walk(ROOT):
    if '/.git' in dp: continue
    for f in fn:
        if not f.endswith('.go') or f.endswith('_test.go'): continue
        p=os.path.join(dp,f); files+=1
        try: txt=open(p, encoding='utf-8', errors='ignore').read()
        except: continue
        for line in txt.split('\n'):
            m=methods.match(line) or decls.match(line)
            if m:
                idx.setdefault(m.group(1), []).append(os.path.relpath(p,ROOT))
json.dump({k:v[:3] for k,v in idx.items()}, open(sys.argv[1],'w'))
print("go files",files,"distinct decls",len(idx))
