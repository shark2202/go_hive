import re, pathlib
FONT = "JetBrains Mono,SF Mono,Menlo,Consolas,monospace"
for f in ["01_architecture.html","02_lifecycle.html","03_sequence.html"]:
    h = open(f, encoding="utf-8").read()
    m = re.search(r'<svg[^>]*>.*?</svg>', h, re.S)
    s = m.group(0)
    # 补 xmlns（独立文件必须），补 font-family 到根节点
    head_end = s.index(">")
    head = s[:head_end]
    if "xmlns=" not in head:
        head += ' xmlns="http://www.w3.org/2000/svg"'
    if "xmlns:xlink=" not in head:
        head += ' xmlns:xlink="http://www.w3.org/1999/xlink"'
    head += ' style="font-family:%s"' % FONT
    s = head + s[head_end:]
    s = '<?xml version="1.0" encoding="UTF-8"?>\n' + s
    out = f.replace(".html", ".svg")
    open(out, "w", encoding="utf-8").write(s)
    print(out, len(s), "bytes")
