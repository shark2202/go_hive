#!/usr/bin/env python3
"""Generate the computer-use bridge design page (HTML + JSON).

Source of truth: go_hive/docs/computer-use-bridge-design.md
Outputs:
  - go_hive/docs/computer-use-bridge-design.html
  - go_hive/docs/computer-use-bridge-design.json

The page is a *design artifact*: it does not claim that computerbridge,
computerhost or any computer_* tool exists at HEAD. Run with --check to gate
drift between the markdown source and the generated HTML/JSON.

Usage:
  uv run --no-project python go_hive/scripts/gen_computer_use_bridge_design.py
  uv run --no-project python go_hive/scripts/gen_computer_use_bridge_design.py --check
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "go_hive" / "docs" / "computer-use-bridge-design.md"
OUT_HTML = REPO / "go_hive" / "docs" / "computer-use-bridge-design.html"
OUT_JSON = REPO / "go_hive" / "docs" / "computer-use-bridge-design.json"
STYLE_SOURCE = REPO / "go_hive" / "docs" / "bridge-mode-design.html"

AS_OF = "2026-12-07"
SCHEMA = "hive.computer-use-bridge-design/v1"

EXTRA_STYLE = """
.toc{display:flex;flex-wrap:wrap;gap:6px;margin-top:14px}
.toc a{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:3px 9px;text-decoration:none}
.toc a:hover{color:var(--text);border-color:var(--accent2)}
.tablewrap table{table-layout:auto}
"""


def load_style() -> str:
    if not STYLE_SOURCE.exists():
        return ""
    text = STYLE_SOURCE.read_text(encoding="utf-8")
    return "\n".join(re.findall(r"<style>.*?</style>", text, re.S))


def inline(text: str) -> str:
    out = html.escape(text, quote=False)
    # autolinks: <https://...>
    out = re.sub(
        r"&lt;(https?://[^<>\s]+)&gt;",
        lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>',
        out,
    )
    # inline code
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    # bold
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    # links [text](url)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', out)
    return out


def split_row(line: str) -> list[str]:
    cells: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in line.strip().strip("|"):
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    cells.append("".join(buf).strip())
    return cells


def is_sep_row(line: str) -> bool:
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def render_table(lines: list[str]) -> str:
    rows = [split_row(line) for line in lines if line.strip()]
    if not rows:
        return ""
    body = rows[2:] if len(rows) > 1 and is_sep_row(lines[1]) else rows[1:]
    head = "".join(f"<th>{inline(cell)}</th>" for cell in rows[0])
    body_html = "\n".join(
        "<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>"
        for row in body
    )
    return (
        '<div class="tablewrap"><table>'
        f"<thead><tr>{head}</tr></thead><tbody>{body_html}</tbody>"
        "</table></div>"
    )


def render_fence(lang: str, body: list[str]) -> str:
    code = html.escape("\n".join(body), quote=False)
    cls = f' class="language-{html.escape(lang)}"' if lang and lang != "text" else ""
    return f"<pre><code{cls}>{code}</code></pre>"


def render_heading(level: int, text: str) -> str:
    if level == 2:
        match = re.match(r"^(\d+(?:\.\d+)*)[.、]?\s+(.*)$", text)
        if match:
            return (
                f'<h2><span class="num">{match.group(1)}</span>'
                f"{inline(match.group(2))}</h2>"
            )
    return f"<h{level}>{inline(text)}</h{level}>"


def render_blocks(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)
    section_open = False

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # fenced code
        fence = re.match(r"^```(\w*)\s*$", stripped)
        if fence:
            lang = fence.group(1)
            i += 1
            body: list[str] = []
            while i < n and not re.match(r"^```\s*$", lines[i].strip()):
                body.append(lines[i])
                i += 1
            i += 1
            out.append(render_fence(lang, body))
            continue

        # table
        if stripped.startswith("|") and stripped.count("|") >= 2:
            table_lines: list[str] = []
            while i < n and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            out.append(render_table(table_lines))
            continue

        # heading
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            text = heading.group(2).strip()
            if level == 2:
                if section_open:
                    out.append("</section>")
                out.append(f'<section id="s{len([o for o in out if o.startswith("<section id=")]) + 1}">')
                section_open = True
                out.append(render_heading(level, text))
            elif level == 1:
                out.append(render_heading(level, text))
            else:
                out.append(render_heading(level, text))
            i += 1
            continue

        # blockquote
        if stripped.startswith(">"):
            body = []
            while i < n and lines[i].strip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f'<div class="callout info">{inline(" ".join(body))}</div>')
            continue

        # list
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            ordered = bool(re.match(r"^\s*\d+\.\s+", line))
            items: list[str] = []
            while i < n:
                item = re.match(r"^\s*([-*]|\d+\.)\s+(.*)$", lines[i])
                if not item:
                    break
                items.append(item.group(2).strip())
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(
                f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>"
            )
            continue

        # horizontal rule
        if re.match(r"^\s*---\s*$", line):
            out.append("<hr>")
            i += 1
            continue

        # blank
        if not stripped:
            i += 1
            continue

        # paragraph
        para: list[str] = []
        while i < n:
            current = lines[i].strip()
            if (
                not current
                or current.startswith(("#", "|", ">", "```"))
                or current == "---"
                or re.match(r"^\s*([-*]|\d+\.)\s+", lines[i])
            ):
                break
            para.append(current)
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")

    if section_open:
        out.append("</section>")
    return "\n".join(out)


def parse_doc(md: str) -> tuple[str, list[str], str]:
    lines = md.splitlines()
    title = ""
    meta: list[str] = []
    i = 0

    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        title = lines[i].strip()[2:].strip()
        i += 1

    while i < len(lines):
        current = lines[i].strip()
        if not current:
            i += 1
            continue
        if current.startswith(">"):
            meta.append(current[1:].strip())
            i += 1
            continue
        break

    return title, meta, "\n".join(lines[i:])


def toc(body: str) -> str:
    entries: list[str] = []
    index = 0
    for heading in re.findall(r"^##\s+(.*)$", body, re.M):
        index += 1
        text = re.sub(r"^\d+(?:\.\d+)*[.、]?\s*", "", heading.strip())
        entries.append(f'<a href="#s{index}">{inline(text)}</a>')
    return "".join(entries)


def build_html(md: str) -> str:
    title, meta, body = parse_doc(md)
    meta_html = "".join(f"<span>{inline(item)}</span>" for item in meta)
    style = load_style()
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Computer-use Bridge · go_hive 架构设计</title>
{style}
<style>{EXTRA_STYLE}</style>
</head><body><div class="wrap">
<header>
<div class="eyebrow">GO_HIVE · COMPUTER-USE BRIDGE · DESIGN</div>
<h1>Computer-use Bridge <span>· go_hive 架构设计</span></h1>
<p class="lede">参考 Browser Bridge 的三段式（go_hive ⇄ computerbridge ⇄ computerhost ⇄ cua-driver），设计一套默认关闭、纯 Go、CGO=0 的桌面 computer-use 能力：稳定 <code>computer_*</code> 工具面、snapshot/token 状态、逐动作审批、平台能力矩阵与可独立验收的测试链。本文是设计，不是实现证据。</p>
<div class="meta">{meta_html}</div>
<div class="toc">{toc(body)}</div>
</header>
{render_blocks(body)}
<footer>computer-use bridge design · {AS_OF} · 由 <code>go_hive/scripts/gen_computer_use_bridge_design.py</code> 生成；<code>--check</code> 防漂移 · 设计状态不冒充实现状态</footer>
</div></body></html>
"""


def build_json(title: str) -> dict:
    return {
        "schema": SCHEMA,
        "as_of": AS_OF,
        "status": "design",
        "title": title,
        "source_markdown": "go_hive/docs/computer-use-bridge-design.md",
        "decision": (
            "Adopt the Browser Bridge three-tier shape for computer use: "
            "go_hive <-> computerbridge <-> computerhost <-> cua-driver. "
            "go_hive <-> server uses loopback HTTP + control RPC; server <-> "
            "client uses WebSocket JSON frames (ws://127.0.0.1:14839/bridge); "
            "stdio remains only at client <-> cua-driver (MCP). CGO=0, "
            "default off, post-1.0, opt-in."
        ),
        "transport": {
            "go_hive_to_server": "HTTP POST /command + control RPC WebSocket (14840 / 14841)",
            "server_to_client": "WebSocket JSON frames (ws://127.0.0.1:14839/bridge)",
            "client_to_cua": "MCP JSON-RPC over stdio (or --socket shared daemon)",
        },
        "ports": {
            "client_relay_ws": 14839,
            "agent_http": 14840,
            "control_rpc": 14841,
            "legacy": None,
        },
        "tool_count": 38,
        "tiers": {
            "L0_read_only": 11,
            "L1_input": 10,
            "L2_session_destructive": 15,
            "L3_power": 2,
        },
        "phases": [
            "P0 design",
            "P1 L0 read-only",
            "P2 L1 input",
            "P3 L2 session/destructive",
            "P4 L3 power",
        ],
        "open_decisions": [
            "client ownership: server spawn (detached, recommended) vs supervisor spawn vs user install",
            "approval default: ask (recommended) vs deny; L1 per-session vs per-action",
            "target defaulting: explicit target (recommended) vs tracked active window",
            "cua browser tools: exclude in v1 (recommended) vs computer_browser_* in L3",
            "ports 14839/14840/14841",
            "multi-client in v1: single (recommended) vs multi",
            "cua-driver install: pre-install (recommended) vs auto install/update",
            "Cua Spaces / app-hosted service as an alternative client",
            "run_script exposure",
            "whether to enter 1.0 release (recommend post-1.0, opt-in)",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify generated files are current")
    args = parser.parse_args(argv)

    md = SRC.read_text(encoding="utf-8")
    title, _, _ = parse_doc(md)
    html_doc = build_html(md)
    json_doc = json.dumps(build_json(title), ensure_ascii=False, indent=2) + "\n"

    if args.check:
        ok = True
        for path, content in ((OUT_HTML, html_doc), (OUT_JSON, json_doc)):
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                print(f"drift: {path.relative_to(REPO)}", file=sys.stderr)
                ok = False
        if not ok:
            return 1
        print("computer-use bridge design: up to date")
        return 0

    OUT_HTML.write_text(html_doc, encoding="utf-8")
    OUT_JSON.write_text(json_doc, encoding="utf-8")
    print(f"wrote {OUT_HTML.relative_to(REPO)}")
    print(f"wrote {OUT_JSON.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
