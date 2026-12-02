# -*- coding: utf-8 -*-
CSS = """    * { margin:0; padding:0; box-sizing:border-box; }
    body { font-family:'JetBrains Mono',monospace; background:#020617; min-height:100vh; padding:2rem; color:#fff; }
    .container { max-width:1400px; margin:0 auto; }
    .header { margin-bottom:1.5rem; }
    .header-row { display:flex; align-items:center; gap:1rem; margin-bottom:0.5rem; }
    .pulse-dot { width:12px; height:12px; background:#22d3ee; border-radius:50%; animation:pulse 2s infinite; }
    @keyframes pulse { 0%,100%{opacity:1;} 50%{opacity:0.5;} }
    h1 { font-size:1.5rem; font-weight:700; letter-spacing:-0.025em; }
    .subtitle { color:#94a3b8; font-size:0.875rem; margin-left:1.75rem; }
    .diagram-container { background:rgba(15,23,42,0.5); border-radius:1rem; border:1px solid #1e293b; padding:1.25rem; overflow-x:auto; }
    svg { width:100%; min-width:1000px; display:block; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:1rem; margin-top:1.5rem; }
    .card { background:rgba(15,23,42,0.5); border-radius:0.75rem; border:1px solid #1e293b; padding:1.25rem; }
    .card-header { display:flex; align-items:center; gap:0.5rem; margin-bottom:0.75rem; }
    .card-dot { width:8px; height:8px; border-radius:50%; }
    .card-dot.cyan{background:#22d3ee;} .card-dot.emerald{background:#34d399;}
    .card-dot.violet{background:#a78bfa;} .card-dot.amber{background:#fbbf24;}
    .card-dot.rose{background:#fb7185;} .card-dot.orange{background:#fb923c;}
    .card h3 { font-size:0.875rem; font-weight:600; }
    .card ul { list-style:none; color:#94a3b8; font-size:0.75rem; line-height:1.6; }
    .card li { margin-bottom:0.375rem; }
    .card code { color:#7dd3fc; }
    .footer { text-align:center; margin-top:1.25rem; color:#475569; font-size:0.75rem; }"""

FONT = '<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">'

THEME = {
 "front": ("rgba(8,51,68,0.4)",   "#22d3ee"),
 "back":  ("rgba(6,78,59,0.4)",   "#34d399"),
 "db":    ("rgba(76,29,149,0.4)", "#a78bfa"),
 "cloud": ("rgba(120,53,15,0.3)", "#fbbf24"),
 "sec":   ("rgba(136,19,55,0.4)", "#fb7185"),
 "bus":   ("rgba(251,146,60,0.3)","#fb923c"),
 "gen":   ("rgba(30,41,59,0.5)",  "#94a3b8"),
}

DEFS = """        <defs>
          <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
            <polygon points="0 0, 10 3.5, 0 7" fill="#64748b" />
          </marker>
          <marker id="arrowCyan" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
            <polygon points="0 0, 10 3.5, 0 7" fill="#22d3ee" />
          </marker>
          <marker id="arrowEmer" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
            <polygon points="0 0, 10 3.5, 0 7" fill="#34d399" />
          </marker>
          <marker id="arrowRose" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
            <polygon points="0 0, 10 3.5, 0 7" fill="#fb7185" />
          </marker>
          <marker id="arrowAmber" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
            <polygon points="0 0, 10 3.5, 0 7" fill="#fbbf24" />
          </marker>
          <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#1e293b" stroke-width="0.5"/>
          </pattern>
        </defs>"""


def box(x, y, w, h, kind, title, subs=(), tag=None, tag_color=None, rx=6, fs=11):
    fill, stroke = THEME[kind]
    o = []
    o.append('        <rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="#0f172a"/>' % (x, y, w, h, rx))
    o.append('        <rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" stroke-width="1.5"/>'
             % (x, y, w, h, rx, fill, stroke))
    cx = x + w / 2.0
    ty = y + 19 if subs else y + h / 2.0 + 4
    o.append('        <text x="%s" y="%s" fill="#fff" font-size="%s" font-weight="600" text-anchor="middle">%s</text>'
             % (cx, ty, fs, title))
    for i, s in enumerate(subs):
        o.append('        <text x="%s" y="%s" fill="#94a3b8" font-size="8.5" text-anchor="middle">%s</text>'
                 % (cx, y + 34 + i * 12, s))
    if tag:
        o.append('        <text x="%s" y="%s" fill="%s" font-size="7.5" text-anchor="middle">%s</text>'
                 % (cx, y + h - 6, tag_color or stroke, tag))
    return "\n".join(o)


def boundary(x, y, w, h, label, color="#fbbf24", dash="8,4", rx=12, fill="none"):
    return "\n".join([
        '        <rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" stroke-width="1" stroke-dasharray="%s"/>' % (x, y, w, h, rx, fill, color, dash),
        '        <text x="%s" y="%s" fill="%s" font-size="9" font-weight="600">%s</text>' % (x + 10, y + 15, color, label),
    ])


def arrow(x1, y1, x2, y2, color="#64748b", dash=None, marker="arrowhead", label=None, lx=None, ly=None, lcolor=None):
    o = []
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    o.append('        <line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="1.4"%s marker-end="url(#%s)"/>'
             % (x1, y1, x2, y2, color, d, marker))
    if label:
        o.append('        <text x="%s" y="%s" fill="%s" font-size="8" text-anchor="middle">%s</text>'
                 % (lx if lx is not None else (x1 + x2) / 2.0, ly if ly is not None else (y1 + y2) / 2.0 - 3, lcolor or color, label))
    return "\n".join(o)


def path(d, color="#64748b", dash=None, marker="arrowhead"):
    dd = ' stroke-dasharray="%s"' % dash if dash else ""
    return '        <line x1="0" y1="0" x2="0" y2="0" stroke="none"/>' if False else \
           '        <path d="%s" fill="none" stroke="%s" stroke-width="1.4"%s marker-end="url(#%s)"/>' % (d, color, dd, marker)


def page(title, subtitle, svg, cards, footer, w=1200, h=800):
    card_html = []
    for dot, h3, items in cards:
        lis = "".join("<li>• %s</li>" % i for i in items)
        card_html.append("""      <div class="card">
        <div class="card-header"><div class="card-dot %s"></div><h3>%s</h3></div>
        <ul>%s</ul>
      </div>""" % (dot, h3, lis))
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>%s</title>
  %s
  <style>
%s
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div class="header-row"><div class="pulse-dot"></div><h1>%s</h1></div>
      <p class="subtitle">%s</p>
    </div>
    <div class="diagram-container">
      <svg viewBox="0 0 %d %d">
%s
        <rect width="100%%" height="100%%" fill="url(#grid)" />
%s
      </svg>
    </div>
    <div class="cards">
%s
    </div>
    <p class="footer">%s</p>
  </div>
</body>
</html>
""" % (title, FONT, CSS, title, subtitle, w, h, DEFS, svg, "\n".join(card_html), footer)


def plate(cx, y, text, color="#94a3b8", fs=8, anchor="middle"):
    """文字底板：压在线上时不糊字"""
    w = max(len(text) * fs * 0.62, 20)
    x = cx - w / 2.0 if anchor == "middle" else cx
    return ('        <rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2" fill="#020617" opacity="0.9"/>\n'
            '        <text x="%s" y="%s" fill="%s" font-size="%s" text-anchor="%s">%s</text>'
            % (x, y - fs - 1, w, fs + 4, cx, y, color, fs, anchor, text))
