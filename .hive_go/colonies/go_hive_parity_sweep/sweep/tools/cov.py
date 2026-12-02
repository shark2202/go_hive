import json, sys, os
B="bundles"
d=json.load(open(os.path.join(B, sys.argv[1]+".json")))
ann={}
for e in d["parity_links"]:
    for l in e["links"]:
        ann.setdefault(l["py_sym"], set()).add(l["go"])
todo=[]
for f in d["py_files"]:
    mod=f["path"].split("/")[-1]
    for kind,name,line in f["syms"]:
        if name.startswith("_"): continue
        keys=[k for k in ann if k.split(".")[-1]==name]
        todo.append((mod,kind,name,line,bool(keys)))
cov=sum(1 for t in todo if t[4])
print(f"# {d['pkg']} files={d['py_total_files']} loc={d['py_total_loc']} links={d['parity_link_count']} pysyms={len(ann)} publicsyms={len(todo)} annotated={cov}")
miss=[t for t in todo if not t[4]]
print("## MISSING (no // Parity: annotation points at this symbol name)")
for m in miss: print(f"  {m[0]}:{m[3]} {m[1]} {m[2]}")
