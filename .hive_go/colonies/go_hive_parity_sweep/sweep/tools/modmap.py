import json,sys,os
B="bundles"; GO="/Users/mac/hive/go_hive/go-hive"
gofiles={}
for dp,dn,fn in os.walk(GO):
    if '/.git' in dp or '/testdata' in dp: continue
    for f in fn:
        if f.endswith('.go') and not f.endswith('_test.go'):
            gofiles.setdefault(f, []).append(os.path.relpath(os.path.join(dp,f),GO))
pkgs=sys.argv[1:]
for p in pkgs:
    d=json.load(open(os.path.join(B,"py__"+p+".json")))
    mods=sorted({f["path"].split("/")[-1] for f in d["py_files"]})
    print(f"\n########## {p}  ({len(mods)} modules, {d['py_total_loc']} loc)")
    for m in mods:
        base=m[:-3]
        hits=gofiles.get(base+".go",[])
        print(f"  {'OK  ' if hits else 'NONE'} {m:38s} {hits[:1]}")
