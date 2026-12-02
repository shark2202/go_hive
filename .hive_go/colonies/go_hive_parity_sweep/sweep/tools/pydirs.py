import json
d=json.load(open("toolnames.json"))
go=set(d["go"])
rows=[]
for k,v in sorted(d["py"].items()):
    hit=[x for x in v if x in go]; miss=[x for x in v if x not in go]
    rows.append((k,len(v),len(hit),miss))
rows.sort(key=lambda r:(-len(r[3]), -r[1]))
full=[r for r in rows if not r[3]]
part=[r for r in rows if r[3] and r[2]]
none=[r for r in rows if not r[2]]
print(f"全命中 {len(full)} 目录 | 部分命中 {len(part)} | 零命中 {len(none)}")
print("\n========== 零命中（整族未移植） ==========")
for k,n,h,m in none: print(f"  {k:34s} tools={n:3d}  e.g. {', '.join(m[:3])}")
print("\n========== 部分命中（真缺口明细） ==========")
for k,n,h,m in part: print(f"  {k:34s} {h}/{n}  miss: {', '.join(m[:6])}{' ...' if len(m)>6 else ''}")
json.dump({"full":[r[0] for r in full],"part":[[r[0],r[1],r[2],r[3]] for r in part],"none":[[r[0],r[1],r[3]] for r in none]}, open("pydirs.json","w"), ensure_ascii=False)
