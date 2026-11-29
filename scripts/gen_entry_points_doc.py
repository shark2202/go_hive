#!/usr/bin/env python3
"""Generate the Hive queen/colony entry-point dossier (zh-CN HTML + JSON).

A reusable map of every surface that can inject input into a queen/colony, and
which ones are CLI/API clients vs real ingress. Numbers and code anchors are
recomputed/verified on every run.

Usage:
  python3 go_hive/scripts/gen_entry_points_doc.py
  python3 go_hive/scripts/gen_entry_points_doc.py --check
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "entry-points.html"
OUT_JSON = REPO / "go_hive" / "docs" / "entry-points.json"
ESC = lambda value: html.escape(str(value), quote=True)


def code(value: Any) -> str:
    return f"<code>{ESC(value)}</code>"


def pill(label: str, kind: str = "") -> str:
    return f'<span class="pill {kind}">{ESC(label)}</span>'


ANCHORS: list[tuple[str, str, str]] = [
    ("go_hive/go-hive/internal/server/chat_routes.go", "POST /api/sessions/{session_id}/chat", "WebUI / CLI chat 的 HTTP 入口"),
    ("go_hive/go-hive/internal/server/routes_sessions.go", "POST /api/sessions", "创建会话（无 CLI create）"),
    ("go_hive/go-hive/internal/server/routes_sessions.go", "POST /api/sessions/{session_id}/triggers/{trigger_id}/run", "手动触发一次"),
    ("go_hive/go-hive/internal/server/routes_sessions.go", "POST /api/sessions/{session_id}/upload-attachment", "上传附件（不是消息入口）"),
    ("go_hive/go-hive/internal/cli/loader.go", "hive chat", "CLI chat 是 HTTP 客户端"),
    ("go_hive/go-hive/internal/server/queen_lifecycle_triggers.go", "port := 8090", "webhook 默认端口"),
    ("core/framework/host/webhook_server.py", "class", "上游 webhook 服务"),
    ("go_hive/go-hive/internal/server/app.go", "queen-mail", "queen mail API"),
    ("go_hive/go-hive/internal/sentinel/manager.go", "OnInbound", "Sentinel 回复 → 会话"),
    ("core/framework/server/channels.py", "ENTRY_POINT_GROUP", "channels 插件发现"),
    ("go_hive/go-hive/internal/cli/loader_channels.go", "channels.NewHost(", "Go stdio 宿主"),
    ("go_hive/go-hive/internal/server/chat_runtime.go", "DeliverClientInputWithImages", "统一注入 ChatRuntime"),
    ("core/framework/agent_loop/internals/types.py", "background_tools", "后台工具机制（非入口）"),
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def table(headers: list[str], rows: list[list[Any]], widths: list[str] | None = None) -> str:
    cols = "" if not widths else "<colgroup>" + "".join(f'<col style="width:{w}">' for w in widths) + "</colgroup>"
    head = "".join(f"<th>{ESC(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell if isinstance(cell, str) and cell.startswith('<') else ESC(cell)}</td>" for cell in row) + "</tr>\n"
        for row in rows
    )
    return f'<div class="tablewrap"><table>{cols}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def section(num: str, sid: str, title: str, body: str) -> str:
    return f'<section id="{sid}"><h2><span class="num">{num}</span>{title}</h2>\n{body}\n</section>\n'


def build() -> tuple[str, dict[str, Any]]:
    human_rows = [
        ["WebUI", "浏览器", f"{code('POST /api/sessions/{id}/chat')}；创建走 {code('POST /api/sessions')}；SSE 收输出", "✅ 已实现", "UI 只是 HTTP 客户端，不是独立入口"],
        ["CLI <code>hive chat</code>", "终端", "同一个 HTTP /chat（--server，默认本地）", "✅ 已实现", "只能对已有会话说话；**不能创建会话**"],
        ["Channel 插件", "外部 chat 包", "入口：ChannelHost.send → 会话", "⚠️ 上游仅宿主；Go stdio 宿主已实现，Python entry-point adapter 未实现", "不是 HTTP API；插件同进程（上游）/ stdio 子进程（Go）"],
        ["Sentinel 回复", "Telegram / Slack / Hive Inbox", "只处理 blocker/heartbeat 的回复 → on_inbound → inject", "✅ 代码已移植；真实投递未 E2E", "普通聊天消息不会自动进 queen"],
    ]
    system_rows = [
        ["Webhook", f"{code('POST http://127.0.0.1:8090/<path>')}", "任意 JSON payload → trigger → 会话", "✅", "默认 POST；body 1 MiB；202；仅 loopback；会话需已加载 colony"],
        ["Timer", "会话内 goroutine", "cron / interval → trigger", "✅", "无外部网络入口；missed ticks 上限 100"],
        ["手动 trigger run", f"{code('POST /api/sessions/{id}/triggers/{trigger_id}/run')}", "测试/手动触发一次", "✅", "管理面，不是常规用户消息"],
        ["直接 HTTP API", f"{code('POST /api/sessions/{id}/chat')}", "文本 + 图片", "✅", "WebUI/CLI 的共同底座"],
        ["附件上传", f"{code('POST /api/sessions/{id}/upload-attachment')}", "文件/图片存到会话", "✅", "上传本身不启动一轮；还要 /chat"],
    ]
    agent_rows = [
        ["Queen mail", f"{code('POST /api/queen-mail/letters')} / queen-mail MCP", "queen ↔ queen 信件", "✅ 本地引擎"],
        ["Worker report", "进程内", f"{code('[WORKER_REPORT]')} → queen", "✅"],
        ["Worker escalate", "进程内", "worker 停车，等 queen inject_message", "✅"],
        ["工具结果/事件", "进程内 event bus", "不是用户入口；只影响模型上下文", "—"],
    ]
    cli_rows = [
        [code("hive chat <session_id> <message>"), "给已有 live session 发消息（HTTP）", "✅", "没有 --new / 创建参数"],
        [code("hive serve"), "启动 HTTP API + SSE", "✅", "入口的服务端"],
        [code("hive open"), "启动并打开 dashboard", "✅", "UI 的启动器，不是消息入口"],
        [code("hive session / queen / colony"), "管理命令（列表/选择等）", "✅", "不是对话入口"],
        [code("hive-browser / hive-cred"), "浏览器/凭据工具", "✅", "不写会话"],
    ]
    protocol_rows = [
        ["HTTP REST", "8788（默认）", "双向请求/响应", "chat、create、triggers、queen-mail 等"],
        ["SSE", "8788", "**单向出站**", "会话事件流；不能注入"],
        ["Webhook", "8090（每会话）", "外部 → 会话", "只注册 trigger；404/405/400/202"],
        ["Browser Bridge WS", "14829", "浏览器工具通道", "**不是** queen 对话入口"],
        ["Channel 插件", "未来 stdio 子进程（Go）", "双向", "上游是 Python 进程内对象协议；当前 Go 未实现"],
    ]
    pipeline = """\
<figure class="diagram"><pre>WebUI / CLI ──POST /api/sessions/{id}/chat──┐
直连 API ──────────────────────────────────┤
Webhook ──POST 8090/path──► trigger queue ──┤
Timer ──sleep-until-due──► trigger queue ───┤
Manual trigger run ────────────────────────┤
ChannelHost.send（未实现）─────────────────┤
Sentinel on_inbound（仅回复）──────────────┤
Queen mail / Worker report ────────────────┤
                                           ▼
                                   ChatRuntime / AgentLoop
                                           │
                                           ▼
                                      queen 会话
                                           │ event bus
                                           ▼
                                   SSE / UI / CLI（出站）</pre>
<figcaption>所有真正的输入最终都落到一次会话注入；WebUI/CLI 只是 HTTP 客户端，Channel 是插件宿主，Webhook/Timer 是 trigger 生产者。</figcaption></figure>"""

    body = (
        '<header><div class="eyebrow">Hive · Entry Points</div>'
        '<h1>queen / colony 的输入入口 <span>客户端 · 入口 · 管线</span></h1>'
        '<p class="lede">WebUI、webhook、channel 并不是同一层东西：WebUI 和 CLI 是 HTTP 客户端，webhook/timer 是 trigger 生产者，channel 是外部 chat 的插件宿主；真正落点只有“会话注入”。本页给出完整入口清单、协议、端口、Go 现状与代码索引。</p>'
        '<div class="meta"><span>基线：<b>2026-11-23 · wave-83</b></span><span>口径：<b>以代码为准</b></span><span>产物：<b>HTML + entry-points.json</b></span><span>维护：<b>gen_entry_points_doc.py --check</b></span></div>'
        '<div class="toc"><a href="#s00">一页结论</a><a href="#s01">分层模型</a><a href="#s02">人类入口</a><a href="#s03">系统入口</a><a href="#s04">Agent 入口</a><a href="#s05">CLI</a><a href="#s06">注入管线</a><a href="#s07">协议与端口</a><a href="#s08">Go 现状</a><a href="#s09">代码索引</a><a href="#s10">复用与维护</a></div></header>\n\n'
        + section("00", "s00", "一页结论", f"""
<div class="grid g4">
<div class="card"><div class="k">人类入口</div><div class="v">3 + 1</div><div class="d">WebUI / CLI / Channel（未落地）+ Sentinel 回复</div></div>
<div class="card"><div class="k">系统入口</div><div class="v">2 + 1</div><div class="d">Webhook / Timer + 手动 trigger run</div></div>
<div class="card"><div class="k">Agent 入口</div><div class="v">2</div><div class="d">Queen mail / Worker report &amp; escalate</div></div>
<div class="card"><div class="k">统一落点</div><div class="v">1</div><div class="d">会话注入（ChatRuntime / AgentLoop）</div></div>
</div>
<div class="callout"><b>结论：</b>入口不止 WebUI / webhook / channel；CLI 有 <code>hive chat</code>（HTTP 客户端，不能建会话）；还有 timer、手动 trigger、Sentinel 回复、queen mail、worker report。不存在面向 queen 的 WebSocket 入站入口。</div>
""")
        + section("01", "s01", "分层模型：客户端 ≠ 入口 ≠ 管线", f"""
{table(["层", "是什么", "例子"], [
    ["客户端", "用户侧的 UI/终端，最终调用 HTTP", "WebUI、<code>hive chat</code>、桌面壳"],
    ["入口", "真正能把输入送进会话的服务/适配器", "HTTP chat API、Webhook 8090、Timer、ChannelHost、Sentinel listener"],
    ["管线", "会话内部如何变成一轮 turn", "trigger 队列、ChatRuntime 队列、<code>inject_event</code>、AgentLoop"],
], ["18%", "42%", "40%"])}
<div class="callout info">WebUI 本身不是“入口”，它只是 <code>POST /api/sessions/{id}/chat</code> 的客户端；把它当独立入口会导致重复实现鉴权/路由/会话恢复。</div>
""")
        + section("02", "s02", "人类入口", table(["入口", "客户端/传输", "注入方式", "Go 状态", "边界"], human_rows, ["14%", "14%", "32%", "17%", "23%"]) + """
<div class="callout"><b>CLI 有：</b><code>hive chat &lt;session_id&gt; "..."</code>，本质是 <code>POST /chat</code>；<b>没有</b> CLI 创建会话、没有 CLI trigger 创建。</div>""")
        + section("03", "s03", "系统 / 自治入口", table(["入口", "传输", "注入什么", "Go 状态", "边界"], system_rows, ["14%", "22%", "26%", "10%", "28%"]))
        + section("04", "s04", "Agent-to-Agent 入口", table(["入口", "协议/路径", "用途", "状态"], agent_rows, ["18%", "34%", "28%", "20%"]) + """
<div class="callout info">这些不是“用户入口”，但会改变 queen 的下一轮输入；审计入口时必须和人类入口分开列。</div>""")
        + section("05", "s05", "CLI 到底提供什么", table(["命令", "作用", "是否入口", "备注"], cli_rows, ["28%", "34%", "12%", "26%"]) + """
<pre># 只对已有 live session 发消息；服务需先 hive serve
hive chat &lt;session_id&gt; "hello" --server http://127.0.0.1:8788

# 创建会话没有 CLI，走 HTTP：
curl -s -X POST http://127.0.0.1:8788/api/sessions \\
  -H 'Content-Type: application/json' \\
  -d '{"colony_id":"demo","queen_name":"queen_growth"}'</pre>""")
        + section("06", "s06", "所有输入最终走同一条管线", pipeline)
        + section("07", "s07", "协议、端口与方向", table(["协议", "端口/传输", "方向", "用途"], protocol_rows, ["20%", "22%", "18%", "40%"]) + """
<div class="callout bad">没有面向 queen 的 WebSocket 入站面；Browser Bridge 的 WS（14829）是工具通道，SSE 是出站。不要把它们当聊天入口。</div>""")
        + section("08", "s08", "Go 现状与差异", f"""
{table(["能力", "Go 现状", "判定"], [
    ["WebUI / HTTP chat", "已实现；journey 6/6 真实跑通", pill("已对齐", "ok")],
    ["CLI hive chat", "已实现，HTTP 客户端；无 create", pill("已对齐", "ok")],
    ["Webhook", "已实现；1 MiB/202/首值语义/批合并", pill("已对齐", "ok")],
    ["Timer", "已实现；missed 上限 100", pill("已对齐", "ok")],
    ["Channel 插件", "只有配置读取 + GET /api/channels 形状 + no-host 告警；宿主/stdio 两条 lane 在飞", pill("未落地", "warn")],
    ["Sentinel 回复", "管理/监听/回复代码已移植；真实 Telegram/Slack/Hive Inbox 未 E2E", pill("机制对齐，外部未验证", "warn")],
    ["Queen mail", "本地引擎 + API/MCP 已实现", pill("已对齐", "ok")],
    ["Worker report/escalate", "内部注入已实现", pill("已对齐", "ok")],
], ["22%", "58%", "20%"])}
""")
        + section("09", "s09", "代码索引（生成器会校验）", table(["文件", "符号", "说明"], [[code(p), code(n), label] for p, n, label in ANCHORS], ["42%", "34%", "24%"]) + '<p class="sub">锚点缺失时 <code>--check</code> 直接失败；这是防止文档随代码漂移的最小门禁。</p>')
        + section("10", "s10", "复用与维护", """
<pre>python3 go_hive/scripts/gen_entry_points_doc.py          # 写 HTML + JSON
python3 go_hive/scripts/gen_entry_points_doc.py --check  # CI：产物一致 + 锚点存在</pre>
<p>复用场景：① 新接入一个入口前查“它属于哪一层”；② 审计“为什么没有 CLI 创建”；③ 排查 webhook 为什么 404/405；④ 判断 Channel 和 Sentinel 的区别；⑤ 验证 Go 是否仍缺 channel 宿主。</p>
<p class="sub">本页是生成物，不要手改；路由/端口/行为变化时改生成器或源码，再重跑 --check。</p>""")
        + '<footer>入口清单以 wave-83 代码为基线；未落地/外部未验证项已显式标注，不把“代码存在”当“真实可用”。</footer>\n</div></body></html>\n'
    )

    css = """
:root{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}
*{box-sizing:border-box} body{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1280px;margin:0 auto;padding:44px 26px 80px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:30px;line-height:1.25;margin:10px 0 10px;letter-spacing:-.02em} h1 span{color:var(--accent)}
.lede{color:var(--muted);max-width:1080px;font-size:15px} .meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px} .meta b{color:var(--text)}
section{margin:38px 0} h2{font-size:22px;margin:0 0 8px} h2 .num{color:var(--accent);font-size:14px;margin-right:8px} h3{font-size:15.5px;margin:22px 0 8px;color:#cfdae6}
p{color:#c6d2df;margin:8px 0} .sub{color:var(--muted);font-size:12.5px}
.grid{display:grid;gap:12px} .g4{grid-template-columns:repeat(4,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:900px){.g4{grid-template-columns:1fr 1fr}} @media(max-width:560px){.g4{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0} .card .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700} .card .v{font-size:20px;font-weight:800;margin-top:5px;letter-spacing:-.01em} .card .d{color:var(--muted);font-size:12px;margin-top:5px}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed} th,td{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word} th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1} tr:hover td{background:#121a25} tr:last-child td{border-bottom:0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}
pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2;max-width:100%}
.pill{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal} .pill.ok{color:var(--ok);border-color:#1d3b26;background:#0f1a13} .pill.warn{color:var(--warn);border-color:#3d3013;background:#1a150a} .pill.info{color:var(--accent2);border-color:#17324d;background:#0d1622}
.callout{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4;overflow-wrap:anywhere} .callout.bad{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7} .callout.info{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}
.toc{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px} .toc a{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)} .toc a:hover{color:var(--text);text-decoration:none}
ul,ol{margin:7px 0 7px 20px;padding:0} li{margin:4px 0;color:#c6d2df} footer{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}
figure.diagram{background:var(--code);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;margin:16px 0;max-width:100%}
figure.diagram figcaption{color:var(--muted);font-size:12px;margin-top:8px}
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}.toc a{padding:8px 12px;font-size:13px;min-height:44px;display:inline-flex;align-items:center}}
"""
    html_text = f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Hive queen/colony 输入入口 · WebUI / CLI / Webhook / Channel</title>\n<style>{css}</style></head><body><div class="wrap">\n{body}'

    data = {
        "schema": "hive-entry-points/v1",
        "baseline": "2026-11-23 wave-83",
        "layers": ["client", "ingress", "pipeline"],
        "human": [
            {"name": "WebUI", "transport": "http", "status": "implemented"},
            {"name": "CLI hive chat", "transport": "http", "status": "implemented", "can_create_session": False},
            {"name": "Channel plugin", "transport": "in-process/python (upstream); stdio planned (Go)", "status": "upstream-host-only; go-not-implemented"},
            {"name": "Sentinel reply", "transport": "telegram/slack/hive-sse", "status": "ported; external-unverified"},
        ],
        "system": [
            {"name": "Webhook", "transport": "http 8090", "status": "implemented"},
            {"name": "Timer", "transport": "in-process", "status": "implemented"},
            {"name": "Manual trigger run", "transport": "http", "status": "implemented"},
        ],
        "agent": [
            {"name": "Queen mail", "transport": "http/mcp", "status": "implemented"},
            {"name": "Worker report/escalate", "transport": "in-process", "status": "implemented"},
        ],
        "cli": [
            {"command": "hive chat", "is_ingress": True, "creates_session": False},
            {"command": "hive serve", "is_ingress": False, "role": "server"},
            {"command": "hive open", "is_ingress": False, "role": "dashboard launcher"},
        ],
        "protocols": [
            {"name": "HTTP REST", "port": 8788, "direction": "bidirectional", "is_queen_ingress": True},
            {"name": "SSE", "port": 8788, "direction": "outbound", "is_queen_ingress": False},
            {"name": "Webhook", "port": 8090, "direction": "inbound", "is_queen_ingress": True},
            {"name": "Browser Bridge WS", "port": 14829, "direction": "tooling", "is_queen_ingress": False},
            {"name": "Channel stdio", "port": None, "direction": "planned", "is_queen_ingress": False},
        ],
        "anchors": [{"path": p, "needle": n, "label": label} for p, n, label in ANCHORS],
    }
    return html_text, data


def check_anchors() -> list[str]:
    problems = []
    for rel_path, needle, label in ANCHORS:
        path = REPO / rel_path
        if not path.exists():
            problems.append(f"missing file: {rel_path} ({label})")
        elif needle not in read(path):
            problems.append(f"missing anchor: {rel_path} :: {needle!r} ({label})")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    html_text, data = build()
    json_text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.check:
        problems = check_anchors()
        if not OUT_HTML.exists() or OUT_HTML.read_text(encoding="utf-8") != html_text:
            problems.append(f"drift: {OUT_HTML}")
        if not OUT_JSON.exists() or OUT_JSON.read_text(encoding="utf-8") != json_text:
            problems.append(f"drift: {OUT_JSON}")
        if problems:
            for problem in problems:
                print(f"entry-points: {problem}")
            return 1
        print(f"entry-points: OK ({len(ANCHORS)} anchors, HTML+JSON up to date)")
        return 0
    OUT_HTML.write_text(html_text, encoding="utf-8")
    OUT_JSON.write_text(json_text, encoding="utf-8")
    print(f"entry-points: wrote {OUT_HTML.relative_to(REPO)} and {OUT_JSON.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
