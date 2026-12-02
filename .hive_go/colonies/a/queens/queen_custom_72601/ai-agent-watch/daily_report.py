#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI Agent 资讯日报生成器。只读 verdicts.jsonl, 不抓网页。

用法:
  python3 daily_report.py                 # 生成今天(本地 CST)的日报
  python3 daily_report.py --date 2026-11-28
  python3 daily_report.py --dry           # 只打印 markdown, 不落盘

口径: 只列当天 verdict == "keep" 的条目(CST 日期), 没有就写「今日无」。
输出: reports/YYYY-MM-DD.md, 并打印一行 JSON 摘要 {date, keeps, path}。
"""
import json, os, sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
VERDICTS = os.path.join(HERE, "verdicts.jsonl")
REPORTS = os.path.join(HERE, "reports")
CST = timezone(timedelta(hours=8))

PREAMBLE = ("判定口径：只列当日判定为 AI Agent 实质进展的条目 —— 模型发布与能力跃升、"
            "agent 框架与协议、产品与工具发布、开源项目、重要研究结论、关键行业事件。"
            "手机/汽车/影视/人事/股价/算力软文等按口径剔除，不计入。")


def load_rows():
    rows = []
    if not os.path.exists(VERDICTS):
        return rows
    with open(VERDICTS, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def norm_link(u):
    return (u or "").strip().split("?")[0].rstrip("/")


def main():
    args = sys.argv[1:]
    date = None
    if "--date" in args:
        date = args[args.index("--date") + 1]
    if not date:
        date = datetime.now(CST).strftime("%Y-%m-%d")
    dry = "--dry" in args

    keeps, seen = [], set()
    for r in load_rows():
        if r.get("day") != date or r.get("verdict") != "keep":
            continue
        k = norm_link(r.get("link")) or r.get("title", "")
        if k in seen:
            continue
        seen.add(k)
        keeps.append(r)
    keeps.sort(key=lambda r: r.get("ts", ""))

    lines = ["# AI Agent 资讯日报 · %s" % date, "", "> " + PREAMBLE, ""]
    if not keeps:
        lines.append("**今日无**")
        lines.append("")
        lines.append("当日巡检未出现判定为 AI Agent 实质进展的新条目。")
    else:
        lines.append("共 %d 条。" % len(keeps))
        lines.append("")
        for i, r in enumerate(keeps, 1):
            t = (r.get("ts") or "")
            hhmm = t[11:16] if len(t) >= 16 else ""
            if hhmm:
                try:
                    utc = datetime.fromisoformat(t.replace("Z", "+00:00"))
                    hhmm = utc.astimezone(CST).strftime("%H:%M")
                except Exception:
                    pass
            src = r.get("source") or ""
            meta = " · ".join(x for x in (src, hhmm) if x)
            lines.append("%d. **%s**" % (i, r.get("title", "")))
            if meta:
                lines.append("   %s" % meta)
            if r.get("link"):
                lines.append("   <%s>" % r["link"])
            lines.append("")
    md = "\n".join(lines).rstrip() + "\n"

    if dry:
        sys.stdout.write(md)
        return

    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.join(REPORTS, "%s.md" % date)
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    print(json.dumps({"date": date, "keeps": len(keeps), "path": path},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
