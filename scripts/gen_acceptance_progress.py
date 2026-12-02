#!/usr/bin/env python3
"""Generate the independent delivery-progress board for the three acceptance matrices.

Source of truth: go_hive/docs/acceptance-checklists-20261202.md
Outputs:
  go_hive/docs/acceptance-progress.html
  go_hive/docs/acceptance-progress.json

The board is deliberately separate from the checklist page: the checklist records
status/evidence, while this board tracks delivery progress (aligned / partial /
registered / unverified / blocked) and a management-weighted percentage. Neither
percentage is an acceptance PASS: only A counts as aligned.

Usage:
    python3 go_hive/scripts/gen_acceptance_progress.py
    python3 go_hive/scripts/gen_acceptance_progress.py --check
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

GO = Path(__file__).resolve().parents[1]
SOURCE = GO / "docs" / "acceptance-checklists-20261202.md"
OUT_HTML = GO / "docs" / "acceptance-progress.html"
OUT_JSON = GO / "docs" / "acceptance-progress.json"
AS_OF = "2026-12-02"
CODE_POINT = "5906b9240"

MATRICES = (
    {
        "key": "function",
        "title": "功能点清单矩阵",
        "heading": "## 1. 功能点清单矩阵",
        "id_prefix": "F-",
        "status_idx": 4,
        "next_idx": 5,
        "label_idx": 1,
    },
    {
        "key": "business",
        "title": "业务线清单矩阵",
        "heading": "## 2. 业务线清单矩阵",
        "id_prefix": "B-",
        "status_idx": 3,
        "next_idx": 5,
        "label_idx": 1,
    },
    {
        "key": "surface",
        "title": "产品面清单矩阵",
        "heading": "## 3. 产品面清单矩阵",
        "id_prefix": "S-",
        "status_idx": 3,
        "next_idx": 4,
        "label_idx": 1,
    },
)

STATUS_LABELS = {
    "A": "已对齐",
    "P": "部分",
    "R": "已登记",
    "U": "未验证",
    "B": "阻塞",
}
STATUS_WEIGHT = {"A": 1.0, "P": 0.5, "R": 0.25, "U": 0.0, "B": 0.0}
# Most-blocking primary when a cell contains multiple codes:
# P/R -> R (registered residual is the tracked delivery blocker), U/P -> U, P/B -> B.
STATUS_PRIORITY = ("B", "U", "R", "P", "A")


def parse_rows(text: str, spec: dict) -> list[dict]:
    start = text.find(spec["heading"])
    if start < 0:
        raise SystemExit(f"missing section: {spec['heading']}")
    section = text[start + len(spec["heading"]) :]
    next_heading = section.find("\n## ")
    if next_heading >= 0:
        section = section[:next_heading]
    rows: list[dict] = []
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or not cells[0].startswith(spec["id_prefix"]):
            continue
        if len(cells) <= max(spec["status_idx"], spec["next_idx"], spec["label_idx"]):
            raise SystemExit(f"short row in {spec['title']}: {line}")
        raw_status = cells[spec["status_idx"]]
        codes = re.findall(r"\b([APRUB])\b", raw_status)
        if not codes:
            raise SystemExit(f"unknown status {raw_status!r} in {cells[0]}")
        primary = next((code for code in STATUS_PRIORITY if code in codes), codes[0])
        rows.append(
            {
                "id": cells[0],
                "label": cells[spec["label_idx"]],
                "status_raw": raw_status,
                "status": primary,
                "next": cells[spec["next_idx"]],
            }
        )
    if not rows:
        raise SystemExit(f"no rows in {spec['title']}")
    return rows


def summarize(rows: list[dict]) -> dict:
    counts = {key: 0 for key in STATUS_LABELS}
    for row in rows:
        counts[row["status"]] += 1
    total = len(rows)
    strict = counts["A"] / total * 100 if total else 0.0
    weighted = sum(STATUS_WEIGHT[row["status"]] for row in rows) / total * 100 if total else 0.0
    return {
        "total": total,
        "counts": counts,
        "strict_pass_pct": round(strict, 1),
        "weighted_pct": round(weighted, 1),
    }


def build_data(text: str) -> dict:
    matrices = []
    for spec in MATRICES:
        rows = parse_rows(text, spec)
        matrices.append(
            {
                "key": spec["key"],
                "title": spec["title"],
                "rows": rows,
                "summary": summarize(rows),
            }
        )
    all_rows = [row for matrix in matrices for row in matrix["rows"]]
    return {
        "schema": "hive-acceptance-progress/1",
        "as_of": AS_OF,
        "code_point": CODE_POINT,
        "source": "go_hive/docs/acceptance-checklists-20261202.md",
        "status_legend": STATUS_LABELS,
        "weighting": "A=1.0, P=0.5, R=0.25, U=0, B=0; management-only, not acceptance PASS",
        "matrices": matrices,
        "overall": summarize(all_rows),
    }


def chip(status: str) -> str:
    return f'<span class="chip {status.lower()}">{html.escape(status)}</span>'


def render(data: dict) -> str:
    cards = []
    for matrix in data["matrices"]:
        s = matrix["summary"]
        cards.append(
            f'<a class="card" href="#{matrix["key"]}"><div class="k">{html.escape(matrix["title"])}</div>'
            f'<div class="v">{s["strict_pass_pct"]}%</div>'
            f'<div class="d">严格对齐 {s["counts"]["A"]}/{s["total"]} · 加权 {s["weighted_pct"]}%</div></a>'
        )
    s = data["overall"]
    cards.append(
        f'<div class="card total"><div class="k">三张矩阵合计</div>'
        f'<div class="v">{s["strict_pass_pct"]}%</div>'
        f'<div class="d">A {s["counts"]["A"]} / P {s["counts"]["P"]} / R {s["counts"]["R"]} / U {s["counts"]["U"]} / B {s["counts"]["B"]}'
        f' · 加权 {s["weighted_pct"]}%</div></div>'
    )

    sections = []
    for matrix in data["matrices"]:
        s = matrix["summary"]
        counts = s["counts"]
        rows = "\n".join(
            f'<tr><td><code>{html.escape(row["id"])}</code></td><td>{html.escape(row["label"])}</td>'
            f'<td>{chip(row["status"])}<div class="raw">{html.escape(row["status_raw"])}</div></td>'
            f'<td>{html.escape(row["next"])}</td></tr>'
            for row in matrix["rows"]
        )
        sections.append(
            f'<section id="{matrix["key"]}"><h2>{html.escape(matrix["title"])}'
            f'<span class="sub">严格对齐 {counts["A"]}/{s["total"]} · 加权 {s["weighted_pct"]}%</span></h2>'
            f'<div class="counts">'
            f'<span class="pill a">A 已对齐 {counts["A"]}</span>'
            f'<span class="pill p">P 部分 {counts["P"]}</span>'
            f'<span class="pill r">R 已登记 {counts["R"]}</span>'
            f'<span class="pill u">U 未验证 {counts["U"]}</span>'
            f'<span class="pill b">B 阻塞 {counts["B"]}</span>'
            f'</div>'
            f'<div class="tablewrap"><table><thead><tr><th>ID</th><th>条目</th><th>状态</th><th>下一步 / 剩余</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></section>'
        )

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>go_hive 验收清单交付进度</title>
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--blue:#58a6ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}}
.wrap{{max-width:1280px;margin:0 auto;padding:40px 24px 80px}}header{{border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:26px}}
.eyebrow{{color:var(--accent);font-size:11px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}}
h1{{font-size:32px;margin:9px 0;letter-spacing:-.02em}}h1 span{{color:var(--accent)}}p{{color:#c6d2df;margin:8px 0}}
.meta{{display:flex;gap:18px;flex-wrap:wrap;color:var(--muted);font-size:12.5px;margin-top:12px}}.meta b{{color:var(--text)}}
.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0}}
.card{{display:block;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px;color:inherit;text-decoration:none}}
.card:hover{{border-color:var(--accent)}}.card .k{{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:700}}
.card .v{{font-size:26px;font-weight:800;margin-top:5px;color:var(--ok)}}.card.total{{border-color:#3b4b60}}.card .d{{color:var(--muted);font-size:11.5px;margin-top:4px}}
section{{margin:34px 0}}h2{{font-size:21px;margin:0 0 8px}}.sub{{font-size:12.5px;color:var(--muted);font-weight:400;margin-left:10px}}
.counts{{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 12px}}.pill{{padding:2px 8px;border-radius:999px;font-size:11.5px;border:1px solid}}.pill.a{{color:var(--ok);border-color:#1f6f3a}}.pill.p{{color:var(--warn);border-color:#6b4c12}}.pill.r{{color:var(--blue);border-color:#1f4f7a}}.pill.u{{color:var(--muted);border-color:#3b4b60}}.pill.b{{color:var(--bad);border-color:#7a2020}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--panel2)}}table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{border-bottom:1px solid var(--line);padding:9px 10px;text-align:left;vertical-align:top}}th{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.06em;background:#0d141d;position:sticky;top:0}}
td code{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:#d7e3f0}}.raw{{color:var(--muted);font-size:11px;margin-top:3px}}
.chip{{display:inline-block;width:18px;text-align:center;border-radius:5px;padding:1px 4px;font-weight:800;font-size:11px}}.chip.a{{background:#12351f;color:var(--ok)}}.chip.p{{background:#3b2b0d;color:var(--warn)}}.chip.r{{background:#102b45;color:var(--blue)}}.chip.u{{background:#1b2431;color:var(--muted)}}.chip.b{{background:#3b1515;color:var(--bad)}}
.note{{background:#15203a;border-left:3px solid var(--warn);padding:12px 14px;border-radius:6px;margin:14px 0;color:#c6d2df;font-size:12.5px}}
footer{{color:var(--muted);font-size:11.5px;border-top:1px solid var(--line);padding-top:18px;margin-top:36px}}
@media(max-width:900px){{.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}@media(max-width:560px){{.grid{{grid-template-columns:1fr}}.wrap{{padding:28px 14px 60px}}h1{{font-size:25px}}}}
</style></head><body><div class="wrap">
<header><div class="eyebrow">GO_HIVE · ACCEPTANCE DELIVERY</div><h1>验收清单<span>交付进度</span></h1>
<p>三张独立矩阵：功能点、业务线、产品面。状态来自验收清单；本页只统计交付进度，不替代证据，不把“已登记”算作 PASS。</p>
<div class="meta"><span>截至 <b>{data["as_of"]}</b></span><span>产品代码点 <b><code>{html.escape(data["code_point"])}</code></b></span><span>来源 <a href="acceptance-checklists-20261202.md"><b>acceptance-checklists-20261202.md</b></a></span></div></header>
<div class="grid">{''.join(cards)}</div>
<div class="note"><b>口径：</b>严格对齐率 = A / 总数；加权进度 = (A×1.0 + P×0.5 + R×0.25) / 总数，仅供管理排序。R（已登记）、U（未验证）、B（阻塞）都不算完成；门禁绿也不等于行为等价。</div>
{''.join(sections)}
<footer>生成器：<code>go_hive/scripts/gen_acceptance_progress.py</code> · <code>--check</code> 防漂移 · 这是交付进度板，不是验收结论。</footer>
</div></body></html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if generated outputs are stale")
    args = parser.parse_args()
    if not SOURCE.is_file():
        raise SystemExit(f"source missing: {SOURCE}")
    data = build_data(SOURCE.read_text())
    html_text = render(data)
    json_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        stale = []
        if not OUT_HTML.is_file() or OUT_HTML.read_text() != html_text:
            stale.append(str(OUT_HTML))
        if not OUT_JSON.is_file() or OUT_JSON.read_text() != json_text:
            stale.append(str(OUT_JSON))
        if stale:
            print("acceptance-progress: DRIFT: " + ", ".join(stale))
            print("run: python3 go_hive/scripts/gen_acceptance_progress.py")
            return 1
        print("acceptance-progress: OK")
        return 0
    OUT_HTML.write_text(html_text)
    OUT_JSON.write_text(json_text)
    print(f"wrote {OUT_HTML} and {OUT_JSON}")
    for matrix in data["matrices"]:
        s = matrix["summary"]
        print(f"{matrix['title']}: total={s['total']} A={s['counts']['A']} P={s['counts']['P']} R={s['counts']['R']} U={s['counts']['U']} B={s['counts']['B']} strict={s['strict_pass_pct']}% weighted={s['weighted_pct']}%")
    s = data["overall"]
    print(f"overall: total={s['total']} A={s['counts']['A']} P={s['counts']['P']} R={s['counts']['R']} U={s['counts']['U']} B={s['counts']['B']} strict={s['strict_pass_pct']}% weighted={s['weighted_pct']}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
