import re,os,json,sys
P="/Users/mac/hive/core/framework/server"
G="/Users/mac/hive/go_hive/go-hive/internal/server"
def norm(p):
    p=re.sub(r'\{[^}]*\}','{}',p)
    return p.rstrip('/') or '/'
py=set()
pat=re.compile(r'\w+\.add_(get|post|put|delete|patch)\(\s*[\'"]([^\'"]+)')
for f in os.listdir(P):
    if not f.endswith('.py'): continue
    txt=open(os.path.join(P,f),encoding='utf-8',errors='ignore').read()
    for m in pat.finditer(txt):
        py.add((m.group(1).upper(), norm(m.group(2))))
# multiline add_get(\n "path"
pat2=re.compile(r'\w+\.add_(get|post|put|delete|patch)\(\s*\n\s*[\'"]([^\'"]+)')
for f in os.listdir(P):
    if not f.endswith('.py'): continue
    txt=open(os.path.join(P,f),encoding='utf-8',errors='ignore').read()
    for m in pat2.finditer(txt):
        py.add((m.group(1).upper(), norm(m.group(2))))
go=set()
patg=re.compile(r'HandleFunc\(\s*"(GET|POST|PUT|DELETE|PATCH)\s+([^"\s]+)"')
patg2=re.compile(r'HandleFunc\(\s*"([^"\s]+)"')
for dp,dn,fn in os.walk(G):
    for f in fn:
        if not f.endswith('.go') or f.endswith('_test.go'): continue
        txt=open(os.path.join(dp,f),encoding='utf-8',errors='ignore').read()
        for m in patg.finditer(txt):
            go.add((m.group(1), norm(m.group(2))))
        for m in patg2.finditer(txt):
            p=m.group(1)
            if p.startswith('/'):
                go.add(("GET", norm(p)))
pypaths={p for _,p in py}; gopaths={p for _,p in go}
print(f"py routes {len(py)} unique paths {len(pypaths)}")
print(f"go routes {len(go)} unique paths {len(gopaths)}")
only_py=sorted(pypaths-gopaths); only_go=sorted(gopaths-pypaths)
print(f"\n### 只在 Python 侧 ({len(only_py)})"); [print("  -",x) for x in only_py]
print(f"\n### 只在 Go 侧 ({len(only_go)})"); [print("  +",x) for x in only_go]
json.dump({"py":sorted(py),"go":sorted(go)}, open("routes.json","w"))
