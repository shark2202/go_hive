# -*- coding: utf-8 -*-
import io, re, sys

P = "hive_framework_pilot.md"
s = io.open(P, encoding="utf-8").read()
lines = s.split("\n")

def section_range(num):
    """Return (start_idx, end_idx) of the '## ...§num' section body (exclusive of heading)."""
    pat = re.compile(r"^## .*§%s\b" % num)
    start = None
    for i, ln in enumerate(lines):
        if pat.match(ln):
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    return (start, end)

order = ["16", "19", "20", "21", "22", "23"]
# insert from the bottom up so earlier indices stay valid
found = {}
for num in order:
    r = section_range(num)
    if r is None:
        print("MISSING section §" + num)
    else:
        found[num] = r
        print("§%s body lines %d..%d" % (num, r[0]+1, r[1]))

for num in sorted(found, key=lambda n: found[n][0], reverse=True):
    start, end = found[num]
    frag = io.open("frag_%s.md" % num, encoding="utf-8").read().rstrip("\n")
    if frag.strip()[:3] not in ("###",):
        print("WARN frag_%s does not start with ###" % num)
    lines[end:end] = frag.split("\n")
    print("inserted frag_%s before line %d" % (num, end + 1))

io.open(P, "w", encoding="utf-8").write("\n".join(lines))
print("written", P)
