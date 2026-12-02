import json,sys
d=json.load(open("go_decls.json"))
def variants(name):
    parts=name.split('_')
    v=set()
    for first in (parts[0], parts[0][:1].upper()+parts[0][1:]):
        v.add(first+''.join(x[:1].upper()+x[1:] for x in parts[1:]))
    return v
for p in sys.argv[1:]:
    lines=[l for l in open(f"cov/{p}.txt",encoding='utf-8',errors='ignore').read().split('\n') if l.strip()]
    print(f"\n########## {p}  ({lines[0]})")
    miss=[l.strip() for l in lines[1:]]
    for m in miss:
        name=m.split()[-1]
        hits=[]
        for v in variants(name):
            hits+=d.get(v,[])
        print(f"  {'OK ' if hits else 'GONE'} {name:34s} -> {hits[:2]}")
