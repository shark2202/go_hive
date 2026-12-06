#!/usr/bin/env python3
"""Render docs/architecture/ontology.html from architecture/ontology.json.

The JSON is the canonical, agent-oriented model. This renderer is deterministic:
running it twice on the same JSON produces byte-identical HTML (no timestamps).

Usage:
  uv run --no-project python scripts/gen_ontology.py
  uv run --no-project python scripts/gen_ontology.py --check
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "architecture" / "ontology.json"
OUTPUT = ROOT / "docs" / "architecture" / "ontology.html"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def code(value: object) -> str:
    return f"<code>{esc(value)}</code>"


def table(headers: list[str], rows: list[list[str]], cls: str = "") -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
    return (
        f'<div class="tablewrap"><table class="{cls}"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def bullets(items: list[object]) -> str:
    if not items:
        return '<span class="dim">—</span>'
    return "<ul>" + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def class_diagram(model: dict) -> str:
    lines = ["classDiagram"]
    for cls in model["classes"]:
        lines.append(f"  class {cls['id']}")
    for rel in model["relations"]:
        lines.append(
            f'  {rel["from"]} "{esc(rel["cardinality"])}" --> {rel["to"]} : {esc(rel["id"])}'
        )
    return "\n".join(lines)


def render(model: dict) -> str:
    meta = model["meta"]
    classes = model["classes"]
    relations = model["relations"]
    invariants = model["invariants"]
    states = model["states"]
    processes = model["processes"]
    events = model["events"]
    gates = model["gates"]
    gaps = model["gaps"]

    counts = {
        "classes": len(classes),
        "relations": len(relations),
        "invariants": len(invariants),
        "processes": len(processes),
        "events": len(events),
        "gates": len(gates),
    }

    # --- overview / layers / contexts -------------------------------------
    layers_html = table(
        ["层", "depth", "职责", "代表包"],
        [
            [code(l["id"]), str(l["depth"]), esc(l["responsibility"]), esc(", ".join(l["examples"]))]
            for l in model["layers"]
        ],
    )
    contexts_html = table(
        ["上下文", "问题", "核心类", "主要包"],
        [
            [
                f'<b>{esc(c["name"])}</b><br><span class="dim">{esc(c["id"])}</span>',
                esc(c["question"]),
                esc(", ".join(c["classes"])),
                esc(", ".join(c["packages"])),
            ]
            for c in model["contexts"]
        ],
    )

    # --- class catalog by context -----------------------------------------
    by_context: dict[str, list[dict]] = {c["id"]: [] for c in model["contexts"]}
    for cls in classes:
        by_context.setdefault(cls["context"], []).append(cls)
    class_sections = []
    for ctx in model["contexts"]:
        entries = by_context.get(ctx["id"], [])
        if not entries:
            continue
        rows = []
        for cls in entries:
            rows.append(
                [
                    f'<b>{esc(cls["name"])}</b><br><span class="dim">{esc(cls["id"])}</span>',
                    f'<span class="pill">{esc(cls["kind"])}</span>',
                    esc(cls["definition"]),
                    esc(cls["identity"]),
                    esc(" / ".join(cls["attributes"])),
                    code(cls["persistence"]),
                    esc(", ".join(cls["anchors"])),
                ]
            )
        class_sections.append(
            f'<h3 id="classes-{esc(ctx["id"])}">{esc(ctx["name"])} '
            f'<span class="dim">{len(entries)}</span></h3>'
            + table(["类", "类型", "定义", "身份", "关键属性", "持久化", "代码锚点"], rows)
        )
    classes_html = "".join(class_sections)

    # --- relations ---------------------------------------------------------
    relations_html = table(
        ["关系", "域 → 值域", "基数", "语义", "不变量"],
        [
            [
                code(r["id"]),
                f'{esc(r["from"])} → {esc(r["to"])}',
                esc(r["cardinality"]),
                esc(r["semantics"]),
                code(r["invariant"]),
            ]
            for r in relations
        ],
    )

    # --- invariants --------------------------------------------------------
    invariants_html = table(
        ["ID", "不变量", "作用域", "强制手段"],
        [
            [code(i["id"]), esc(i["statement"]), esc(", ".join(i["scope"])), esc(i["enforcement"])]
            for i in invariants
        ],
    )

    # --- states ------------------------------------------------------------
    states_html = table(
        ["实体", "状态", "转移", "说明"],
        [
            [
                f'<b>{esc(s["entity"])}</b>',
                " → ".join(code(x) for x in s["states"]),
                bullets(s["transitions"]),
                esc(s["notes"]),
            ]
            for s in states
        ],
    )

    # --- persistence -------------------------------------------------------
    persistence_html = table(
        ["概念", "路径", "形态", "权威等级", "生产者", "消费者"],
        [
            [
                esc(p["concept"]),
                code(p["path"]),
                esc(p["format"]),
                esc(p["authority"]),
                esc(p["producer"]),
                esc(p["consumer"]),
            ]
            for p in model["persistence"]
        ],
    )

    # --- processes ---------------------------------------------------------
    process_rows = []
    for p in processes:
        process_rows.append(
            [
                code(p["id"]),
                f'<b>{esc(p["name"])}</b>',
                esc(p["trigger"]),
                esc(", ".join(p["actors"])),
                esc(", ".join(p["control"])),
                esc(", ".join(p["terminal"])),
                esc(", ".join(p["gates"])) if p["gates"] else '<span class="dim">—</span>',
            ]
        )
    processes_html = table(
        ["ID", "过程", "触发", "参与者", "控制原语", "终态", "人工闸门"], process_rows
    )

    process_details = []
    for p in processes:
        process_details.append(
            f'<details class="card"><summary><span class="pill">{esc(p["id"])}</span> '
            f'<b>{esc(p["name"])}</b></summary>'
            f'<p class="dim">触发：{esc(p["trigger"])}</p>'
            f'<div class="grid2">'
            f'<div><h4>活动</h4>{bullets(p["activities"])}</div>'
            f'<div><h4>事件/产物</h4>{bullets(p["events"] + p["artifacts"])}</div>'
            f'<div><h4>参与者</h4>{bullets(p["actors"])}</div>'
            f'<div><h4>控制流</h4>{bullets(p["control"])}</div>'
            f'<div><h4>终态</h4>{bullets(p["terminal"])}</div>'
            f'<div><h4>人工闸门</h4>{bullets(p["gates"])}</div>'
            f'</div><p class="dim">代码锚点：{esc(", ".join(p["anchors"]))}</p></details>'
        )
    process_details_html = "".join(process_details)

    # --- events ------------------------------------------------------------
    events_html = table(
        ["Event", "生产者", "消费者", "状态/语义"],
        [
            [code(e["type"]), esc(e["producer"]), esc(", ".join(e["consumers"])), esc(e["transition"])]
            for e in events
        ],
    )

    # --- gates / control ---------------------------------------------------
    gates_html = table(
        ["ID", "闸门", "触发", "默认", "通过后"],
        [[code(g["id"]), esc(g["name"]), esc(g["trigger"]), esc(g["default"]), esc(g["after"])] for g in gates],
    )
    control_html = table(
        ["原语", "语义", "实现"],
        [[code(c["id"]), esc(c["semantics"]), esc(c["implementation"])] for c in model["control_patterns"]],
    )

    # --- diagrams ----------------------------------------------------------
    diagrams = [("static-classes", "静态类图", "classDiagram", class_diagram(model))]
    diagrams.extend((d["id"], d["title"], d["kind"], d["code"]) for d in model["diagrams"])
    diagrams_html = "".join(
        f'<div class="card"><h4>{esc(title)} <span class="dim">{esc(kind)}</span></h4>'
        f'<pre class="mermaid">{esc(code)}</pre></div>'
        for _id, title, kind, code in diagrams
    )

    # --- gaps --------------------------------------------------------------
    gaps_html = table(
        ["领域", "影响", "状态", "说明"],
        [[esc(g["area"]), esc(g["impact"]), code(g["status"]), esc(g["note"])] for g in gaps],
    )

    toc = [
        ("overview", "总览"),
        ("layers", "分层"),
        ("contexts", "限界上下文"),
        ("classes", "类目录"),
        ("relations", "关系"),
        ("invariants", "不变量"),
        ("states", "状态空间"),
        ("persistence", "持久化"),
        ("processes", "过程目录"),
        ("process-details", "过程详情"),
        ("events", "事件映射"),
        ("gates", "人工闸门"),
        ("control", "控制流"),
        ("diagrams", "可视化"),
        ("gaps", "缺口"),
        ("sources", "源与生成"),
    ]
    toc_html = "".join(f'<a href="#{esc(i)}">{esc(label)}</a>' for i, label in toc)

    scope = "、".join(meta["scope"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>go_hive 本体 · 静态结构与过程</title>
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}}
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}}
a{{color:var(--accent2);text-decoration:none}} a:hover{{text-decoration:underline}}
.wrap{{max-width:1360px;margin:0 auto;padding:44px 26px 80px}}
header{{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}}
.eyebrow{{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}}
h1{{font-size:34px;line-height:1.2;margin:10px 0 10px;letter-spacing:-.02em}} h1 span{{color:var(--accent)}}
.lede{{color:var(--muted);max-width:1040px;font-size:15px}}
.meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px}} .meta b{{color:var(--text)}}
.toc{{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px}} .toc a{{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)}}
section{{margin:38px 0}} h2{{font-size:22px;margin:0 0 8px}} h2 .num{{color:var(--accent);font-size:14px;margin-right:8px}} h3{{font-size:16px;margin:24px 0 8px;color:#cfdae6}} h4{{font-size:13px;margin:14px 0 6px;color:#cfdae6}}
p{{color:#c6d2df;margin:8px 0}} .dim{{color:var(--muted);font-size:12px}} .small{{font-size:12px}}
.grid{{display:grid;gap:12px}} .g4{{grid-template-columns:repeat(4,minmax(0,1fr))}} .g6{{grid-template-columns:repeat(6,minmax(0,1fr))}} .g2{{grid-template-columns:1fr 1fr}}
@media(max-width:1000px){{.g6{{grid-template-columns:repeat(3,1fr)}} .g4{{grid-template-columns:repeat(2,1fr)}} .g2{{grid-template-columns:1fr}}}}
@media(max-width:560px){{.g6,.g4{{grid-template-columns:1fr}}.wrap{{padding:30px 16px 60px}}h1{{font-size:25px}}}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;margin:10px 0}} .card .k{{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}} .card .v{{font-size:21px;font-weight:800;margin-top:5px;letter-spacing:-.01em}} .card .d{{color:var(--muted);font-size:12px;margin-top:5px}}
details.card summary{{cursor:pointer;font-size:13px;color:#cfdae6}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2)}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;table-layout:fixed}} th,td{{border-bottom:1px solid var(--line);padding:8px 9px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word}} th{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1}} tr:last-child td{{border-bottom:0}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11.5px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}}
pre{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2}}
ul{{margin:6px 0 6px 18px;padding:0}} li{{margin:3px 0;color:#c6d2df}}
.pill{{display:inline-flex;align-items:center;font-size:10.5px;border-radius:999px;padding:1px 7px;border:1px solid var(--line);color:var(--muted);white-space:nowrap}}
footer{{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}}
</style></head><body><div class="wrap">
<header>
  <div class="eyebrow">GO_HIVE · ONTOLOGY</div>
  <h1>go_hive 本体 <span>静态结构 + 过程</span></h1>
  <p class="lede">面向 agent 的结构化模型见 <code>architecture/ontology.json</code>；本页由它生成，面向人阅读：
  类/关系/不变量/持久化 + 过程/活动/事件/状态机/控制流/人工闸门。包、层、能力、契约的机器可读源仍是 <code>architecture/model.yaml</code>。</p>
  <div class="meta"><span>版本 <b>{esc(meta["version"])}</b></span><span>范围 <b>{esc(scope)}</b></span><span>源 <b>{esc(", ".join(meta["sources"][:4]))}…</b></span></div>
  <div class="toc">{toc_html}</div>
</header>

<section id="overview"><h2><span class="num">00</span>总览</h2>
<div class="grid g6">
  <div class="card"><div class="k">类</div><div class="v">{counts["classes"]}</div><div class="d">实体/值对象/聚合/事件/策略</div></div>
  <div class="card"><div class="k">关系</div><div class="v">{counts["relations"]}</div><div class="d">所有权/引用/参与</div></div>
  <div class="card"><div class="k">不变量</div><div class="v">{counts["invariants"]}</div><div class="d">A1… 永远成立</div></div>
  <div class="card"><div class="k">过程</div><div class="v">{counts["processes"]}</div><div class="d">P01… 生命周期/协调</div></div>
  <div class="card"><div class="k">事件</div><div class="v">{counts["events"]}</div><div class="d">过程/状态映射</div></div>
  <div class="card"><div class="k">人工闸门</div><div class="v">{counts["gates"]}</div><div class="d">审批/升级/表单</div></div>
</div>
<p class="small">读法：静态部分回答“有哪些概念、如何关联、哪些约束永远成立”；过程部分回答“谁在什么触发下，按什么控制流，产生哪些事件/产物，最后停在哪个状态”。</p>
</section>

<section id="layers"><h2><span class="num">01</span>分层</h2>{layers_html}</section>
<section id="contexts"><h2><span class="num">02</span>限界上下文</h2>{contexts_html}</section>
<section id="classes"><h2><span class="num">03</span>类目录</h2>{classes_html}</section>
<section id="relations"><h2><span class="num">04</span>关系</h2>{relations_html}</section>
<section id="invariants"><h2><span class="num">05</span>不变量</h2>{invariants_html}</section>
<section id="states"><h2><span class="num">06</span>状态空间</h2>{states_html}</section>
<section id="persistence"><h2><span class="num">07</span>持久化映射</h2>{persistence_html}</section>
<section id="processes"><h2><span class="num">08</span>过程目录</h2>{processes_html}</section>
<section id="process-details"><h2><span class="num">09</span>过程详情</h2>{process_details_html}</section>
<section id="events"><h2><span class="num">10</span>事件—状态映射</h2>{events_html}</section>
<section id="gates"><h2><span class="num">11</span>人工闸门</h2>{gates_html}</section>
<section id="control"><h2><span class="num">12</span>控制流原语</h2>{control_html}</section>
<section id="diagrams"><h2><span class="num">13</span>可视化</h2>{diagrams_html}</section>
<section id="gaps"><h2><span class="num">14</span>缺口与风险</h2>{gaps_html}</section>
<section id="sources"><h2><span class="num">15</span>源与生成</h2>
<p>结构化源：<code>architecture/ontology.json</code>。本页由 <code>scripts/gen_ontology.py</code> 生成。包/层/能力/契约源：<code>architecture/model.yaml</code>（<code>scripts/gen_arch.py</code> 生成 <code>docs/architecture/*</code>）。</p>
<p>生成：<code>uv run --no-project python scripts/gen_ontology.py</code>；校验：<code>uv run --no-project python scripts/gen_ontology.py --check</code>。</p>
<footer>go_hive ontology · schema {esc(model["schema"])} · source architecture/ontology.json</footer>
</section>
</div>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs";
mermaid.initialize({{ startOnLoad: true, theme: "dark", securityLevel: "loose" }});
</script>
</body></html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail when the HTML is stale")
    args = parser.parse_args()

    model = json.loads(SOURCE.read_text(encoding="utf-8"))
    rendered = render(model)
    if args.check:
        existing = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if existing != rendered:
            print(f"STALE: {OUTPUT} differs from {SOURCE}", file=sys.stderr)
            return 1
        print(f"OK: {OUTPUT} matches {SOURCE}")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"wrote {OUTPUT} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
