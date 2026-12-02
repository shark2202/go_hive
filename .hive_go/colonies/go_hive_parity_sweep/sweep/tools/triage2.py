import json,sys,re
raw=json.load(open("go_decls.json"))
d={}
for k,v in raw.items():
    d.setdefault(re.sub(r'[^a-z0-9]','',k.lower()), []).extend(v)
for p in sys.argv[1:]:
    lines=[l for l in open(f"cov/{p}.txt",encoding='utf-8',errors='ignore').read().split('\n') if l.strip()]
    print(f"\n########## {p} ({lines[0]})")
    gone=[]
    for m in lines[1:]:
        name=m.split()[-1]
        if name=='name)': continue
        if re.match(r'^test_', name): continue
        k=re.sub(r'[^a-z0-9]','',name.lower())
        hits=d.get(k,[])
        if not hits: gone.append(name)
    print(f"  GONE {len(gone)}: {' '.join(gone)}")
