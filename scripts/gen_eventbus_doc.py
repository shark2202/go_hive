#!/usr/bin/env python3
"""Generate the Event Bus reference (zh-CN HTML + JSON).

Sources of truth (read at generation time):
  - core/framework/host/event_bus.py        (EventType members, AgentEvent, bus API)
  - go_hive/go-hive/internal/eventbus/      (Go parity type set)

The design narrative is curated; the 77-type table and the Python↔Go drift check
are recomputed on every run — a new upstream event type shows up as "ungrouped"
instead of being silently dropped.

Usage: python3 go_hive/scripts/gen_eventbus_doc.py
"""
from __future__ import annotations

import ast
import html
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PY = REPO / "core" / "framework" / "host" / "event_bus.py"
GO_TYPE = REPO / "go_hive" / "go-hive" / "internal" / "eventbus" / "event_type.go"
OUT_HTML = REPO / "go_hive" / "docs" / "event-bus.html"
OUT_JSON = REPO / "go_hive" / "docs" / "event-bus.json"
ESC = lambda s: html.escape(str(s), quote=True)

# Curated grouping. Coverage is checked at runtime: any member not listed here
# is rendered under "未分组（新增）" so upstream additions cannot vanish.
GROUPS = [
    ("执行生命周期", ["EXECUTION_STARTED", "EXECUTION_COMPLETED", "EXECUTION_FAILED",
                 "EXECUTION_PAUSED", "EXECUTION_RESUMED", "EXECUTION_RESURRECTED",
                 "PAYMENT_REQUIRED"]),
    ("状态 / 目标", ["STATE_CHANGED", "STATE_CONFLICT", "GOAL_PROGRESS", "GOAL_ACHIEVED",
                "CONSTRAINT_VIOLATION"]),
    ("流 / 节点循环", ["STREAM_STARTED", "STREAM_STOPPED", "NODE_LOOP_STARTED",
                  "NODE_LOOP_ITERATION", "NODE_LOOP_COMPLETED"]),
    ("LLM 输出与工具", ["LLM_TEXT_DELTA", "LLM_REASONING_DELTA", "LLM_TURN_COMPLETE",
                   "TOOL_CALL_STARTED", "TOOL_CALL_COMPLETED", "TOOL_CALL_REPLAY_DETECTED"]),
    ("客户端交互 / 人机确认", ["CLIENT_OUTPUT_DELTA", "CLIENT_REASONING", "CLIENT_INPUT_REQUESTED",
                       "CLIENT_INPUT_RECEIVED", "CLIENT_INPUT_COMMITTED",
                       "CLIENT_CREDENTIAL_FORM_REQUESTED", "CREDENTIALS_REQUIRED",
                       "SKILL_INSTALL_REQUESTED", "SKILL_INSTALL_DECIDED",
                       "COLONY_SUGGESTION_REQUESTED"]),
    ("诊断 / 判定 / 卡死", ["NODE_INTERNAL_OUTPUT", "NODE_INPUT_BLOCKED", "NODE_STALLED",
                     "NODE_TOOL_DOOM_LOOP", "JUDGE_VERDICT", "NODE_RETRY",
                     "STREAM_TTFT_EXCEEDED", "STREAM_INACTIVE", "STREAM_NUDGE_SENT",
                     "LOOP_STATE_CHANGED", "REMINDER_INJECTED"]),
    ("Worker / Colony / Queen", ["WORKER_COMPLETED", "WORKER_FAILED", "WORKER_COLONY_LOADED",
                                 "COLONY_CREATED", "SUBAGENT_REPORT", "QUEEN_PHASE_CHANGED",
                                 "QUEEN_IDENTITY_SELECTED", "SESSION_FORKED",
                                 "SESSION_TITLE_UPDATED"]),
    ("上下文管理", ["CONTEXT_COMPACTION_STARTED", "CONTEXT_COMPACTED", "CONTEXT_USAGE_UPDATED"]),
    ("触发 / 外部事件", ["WEBHOOK_RECEIVED", "TRIGGER_AVAILABLE", "TRIGGER_ACTIVATED",
                   "TRIGGER_DEACTIVATED", "TRIGGER_FIRED", "TRIGGER_REMOVED",
                   "TRIGGER_UPDATED", "MISSED_TRIGGERS"]),
    ("任务计划", ["TASK_CREATED", "TASK_UPDATED", "TASK_DELETED", "TASK_LIST_RESET",
              "TASK_LIST_REATTACH_MISMATCH"]),
    ("快照 / 自定义", ["SESSION_SNAPSHOT", "CUSTOM"]),
    ("升级", ["ESCALATION_REQUESTED"]),
    ("全局 app 事件", ["CREDENTIAL_PROVIDER_CONNECTED", "CREDENTIAL_PROVIDER_DISCONNECTED",
                 "TOOL_CATALOG_REFRESHED", "TOOLS_CONFIG_CHANGED", "CRM_CHANGED"]),
]

CONSUMERS = [
    ("会话 SSE 实时流", "server/routes_events.py:304", "subscribe 全量/过滤后写入每客户端 Queue(1000)"),
    ("会话 SSE 回放", "server/routes_events.py:390", "按 seq 重放环缓冲中可见聊天/工具/任务子集，先注 SESSION_SNAPSHOT"),
    ("全局 SSE", "server/routes_events.py:533", "/api/events/global：凭据/工具目录/CRM 等 app 级刷新"),
    ("colony 调度器", "host/colony_runtime.py:1281", "SUBAGENT_REPORT → drain 待办队列（worker 终态自动排下一单）"),
    ("wait_worker_reports", "host/colony_runtime.py:2191", "临时订阅 SUBAGENT_REPORT，按 worker_id 收敛结果"),
    ("Queen timeline", "agents/queen/timeline.py:420", "订阅 LLM_TURN_COMPLETE 抽日期事实"),
    ("Queen reflection", "agents/queen/reflection_agent.py:1010", "订阅轮次/工具事件触发反思笔记"),
    ("会话标题", "server/session_titles.py:141", "订阅 CLIENT_OUTPUT_DELTA 生成标题"),
    ("Webhook 触发器", "tools/queen_lifecycle_tools.py:963", "WEBHOOK_RECEIVED + filter_stream=trigger_id → 注入女王回合"),
    ("Sentinel 在场判断", "server/routes_events.py:311", "sse_client_count：有人看时才不必升级到消息渠道"),
]

BOUNDARIES = [
    ("进程内，不是网络总线", "asyncio pub/sub；跨机不可用。对外只经 SSE（/api/sessions/{id}/events、/api/events/global）与 events/history。"),
    ("有界环缓冲", "每会话默认 max_history=1000，全局 200；老事件被丢弃，回放不是无限历史。"),
    ("best-effort 扇出", "handler 并发上限 10、单 handler 15s 超时；异常只记日志。慢订阅者最多拖 publisher 15s。"),
    ("SSE 队列会丢", "每客户端 Queue(1000)；关键事件满则断开重同步，非关键事件满则丢弃（前端靠快照兜底）。"),
    ("日志不是账本", "events.jsonl 会裁掉 full_request 等重诊断字段；业务真相在 tracker / tasks.json / conversation parts。"),
    ("worker 碎屑默认不上行", "女王 SSE 只带 worker 的 meta（start/progress/finish）；看某个 worker 要 ?watch=worker:<id>。"),
]

JOBS = [
    ("解耦", "生产者（AgentLoop / colony / sentinel / trigger）只发布，不知道消费者是谁；消费者（SSE / 调度器 / 标题 / 反思）各自订阅。"),
    ("控制信号", "不只是遥测：SUBAGENT_REPORT 驱动调度与等待；WEBHOOK_RECEIVED 驱动触发器；CLIENT_INPUT_REQUESTED 解锁输入；LOOP_STATE_CHANGED 是 UI 权威状态。"),
    ("可重放 / 可审计", "seq + 环缓冲 + events.jsonl + events/history 支撑刷新、重连、冷恢复与事后取证。"),
    ("多消费者扇出", "同一条事件同时喂前端、调度、标题、记忆反思，不需要彼此知道。"),
]

SEPARATION = [
    ("Event Bus", "瞬时信号：发生了什么、现在该注意什么", "内存环缓冲 + events.jsonl（诊断/回放）"),
    ("Tracker", "持久事实：每个工作单元一行、结果可查", "tracker.db"),
    ("Plan", "意图：要做什么、做到哪一步", "tasks.json"),
    ("Reminder Hub", "注意力：在固定时点注入短建议", "注入对话，不落盘"),
    ("Trigger", "外部唤醒：定时 / webhook", "colony triggers.json"),
    ("Sentinel", "停车决策：催办 / 收工 / 升级给人", "escalations/*.json"),
]


def git_head(path: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def py_types() -> dict[str, str]:
    tree = ast.parse(PY.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "EventType":
            out: dict[str, str] = {}
            for item in node.body:
                if isinstance(item, ast.Assign):
                    tgt = item.targets[0]
                    if isinstance(tgt, ast.Name) and isinstance(item.value, ast.Constant):
                        out[tgt.id] = str(item.value.value)
            return out
    raise SystemExit("EventType not found")


def go_types() -> dict[str, str]:
    """const name → wire value from internal/eventbus/event_type.go."""
    out: dict[str, str] = {}
    for line in GO_TYPE.read_text().splitlines():
        m = re.match(r'^\s*(?:const\s+)?(\w+)\s+EventType\s*=\s*"([^"]+)"', line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def table(headers, rows, widths=None):
    th = "".join((f'<th style="width:{widths[i]}">{h}</th>' if widths else f"<th>{h}</th>")
                 for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tablewrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def code(s: str) -> str:
    return f"<code>{ESC(s)}</code>"


def build(data: dict) -> str:
    css = """
:root{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}
*{box-sizing:border-box} body{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1280px;margin:0 auto;padding:44px 26px 80px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:30px;line-height:1.25;margin:10px 0 10px;letter-spacing:-.02em} h1 span{color:var(--accent)}
.lede{color:var(--muted);max-width:1040px;font-size:15px} .meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px} .meta b{color:var(--text)}
section{margin:38px 0} h2{font-size:22px;margin:0 0 8px} h2 .num{color:var(--accent);font-size:14px;margin-right:8px} h3{font-size:15.5px;margin:22px 0 8px;color:#cfdae6}
p{color:#c6d2df;margin:8px 0} .sub{color:var(--muted);font-size:12.5px}
.grid{display:grid;gap:12px} .g4{grid-template-columns:repeat(4,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .g2{grid-template-columns:repeat(2,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:900px){.g4{grid-template-columns:1fr 1fr}.g3{grid-template-columns:1fr 1fr}} @media(max-width:560px){.g4,.g3,.g2{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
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
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}}
@media(max-width:760px){.tablewrap table{min-width:760px}}
@media(max-width:560px){.toc a{padding:8px 12px;font-size:13px;min-height:44px;display:inline-flex;align-items:center}}
"""

    groups = data["groups"]
    type_rows = []
    for g in groups:
        for m in g["members"]:
            type_rows.append((ESC(g["name"]), f"<code>{ESC(m['const'])}</code>",
                              f"<code>{ESC(m['value'])}</code>"))
    for m in data["ungrouped"]:
        type_rows.append(("<b>未分组（新增）</b>", f"<code>{ESC(m['const'])}</code>",
                          f"<code>{ESC(m['value'])}</code>"))

    cards = f"""
<div class="grid g4">
<div class="card"><div class="k">事件类型</div><div class="v">{data['counts']['types_python']}</div><div class="d">EventType（Python）· Go {data['counts']['types_go']}</div></div>
<div class="card"><div class="k">Bus 实例</div><div class="v">1 / 会话</div><div class="d">+ 1 个进程级全局 bus（max_history 200）</div></div>
<div class="card"><div class="k">环缓冲</div><div class="v">1000</div><div class="d">每会话默认；回放不是无限历史</div></div>
<div class="card"><div class="k">扇出上限</div><div class="v">10</div><div class="d">并发 handler；单个 15s 超时</div></div>
</div>"""

    pipe = """用户消息 / trigger / sentinel / worker
        │
        ▼  (AgentLoop 在固定点调用 emit_*)
   ┌──────────── EventBus.publish ────────────┐
   │ 1 seq++ (锁内)                            │
   │ 2 环缓冲 append (max_history)             │
   │ 3 粘性 LoopState 单元                     │
   │ 4 tool_index 盖章                         │
   │ 5 events.jsonl / worker log / debug log   │
   │ 6 匹配 subscriptions → 并发 handler       │
   └───────────────────────────────────────────┘
        │                    │
        ▼                    ▼
   SSE 客户端队列       进程内订阅者（调度/标题/反思/触发器）"""

    pipe_html = f"<figure class='diagram'><pre>{ESC(pipe)}</pre><figcaption>publish() 的固定六步；任何一步失败都不会阻断后续投递（磁盘写失败会自愈重开）。</figcaption></figure>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Event Bus · Hive 的进程内事件总线</title>
<style>{css}</style></head><body><div class="wrap">
<header><div class="eyebrow">Hive · Event Bus</div><h1>Event Bus <span>进程内事件总线</span></h1>
<p class="lede">一句话：它是 <b>进程内的 asyncio pub/sub</b>，把「很多 loop 发生的事」扇出成「一个 loop + 一块屏幕」；对外只经 SSE 与 events.jsonl 暴露，不是网络消息总线。下面写清数据模型、发布/订阅/回放、磁盘日志、77 个事件类型、消费方与边界。</p>
<div class="meta"><span>生成：<b>{ESC(data['generated_at'])}</b></span><span>基线：<b>core @ {ESC(data['baseline'])}</b></span><span>Python 类型：<b>{data['counts']['types_python']}</b> · Go：<b>{data['counts']['types_go']}</b></span><span>产物：<b>HTML + event-bus.json</b></span></div>
<div class="toc"><a href="#s00">结论与边界</a><a href="#s01">数据模型</a><a href="#s02">发布管线</a><a href="#s03">订阅与回放</a><a href="#s04">SSE</a><a href="#s05">磁盘日志</a><a href="#s06">77 类型</a><a href="#s07">消费方</a><a href="#s08">为什么</a><a href="#s09">与其他机制分工</a><a href="#s10">Go 对位</a><a href="#s11">维护</a></div></header>

<section id="s00"><h2><span class="num">00</span>结论与边界</h2>
{cards}
<div class="callout info"><b>是内部的。</b><code>core/framework/host/event_bus.py</code> 的 <code>EventBus</code> 是进程内 pub/sub：每个会话一个实例（<code>session_manager.py:583</code>），另有一个进程级全局 bus（<code>max_history=200</code>）。唯一对外面是只读投影：<code>GET /api/sessions/{{id}}/events</code>、<code>GET /api/events/global</code>、<code>GET /api/sessions/{{id}}/events/history</code>。</div>
{table(["边界", "说明"], [(f"<b>{ESC(a)}</b>", ESC(b)) for a, b in BOUNDARIES], widths=["24%", "76%"])}
</section>

<section id="s01"><h2><span class="num">01</span>数据模型</h2>
<p><code>AgentEvent</code> 的字段：<code>type</code>（EventType）、<code>stream_id</code>（谁发的：queen / worker / trigger）、<code>node_id</code>/<code>execution_id</code>、<code>data</code>（自由字典）、<code>timestamp</code>、<code>correlation_id</code>、<code>colony_id</code>（广播作用域）、<code>run_id</code>（一次 trigger 调用的分隔线）、<code>seq</code>（bus 盖的单调序号）。</p>
<ul>
<li><b>seq</b>：发布时在锁内自增，前端用它去重「磁盘历史」与「SSE 回放」两条路径的重复事件。</li>
<li><b>tool_index</b>：TOOL_CALL_STARTED 时盖章，TOOL_CALL_COMPLETED 复用，保证工具 pill 的 ID 稳定。</li>
<li><b>run_id</b>：仅 run 分隔需要时出现；<code>to_dict()</code> 按需带上。</li>
<li><b>colony_id</b>：<code>StreamEventBus</code> 代理发布时统一盖章——DM 会话为会话 id，colony 会话为 colony 名；它是<b>广播作用域</b>，不等于磁盘身份（磁盘身份看 ColonyBinding）。</li>
</ul>
</section>

<section id="s02"><h2><span class="num">02</span>发布管线（publish 的六步）</h2>
{pipe_html}
<ol>
<li><b>iteration offset</b>：冷恢复后给 <code>data.iteration</code> 统一加偏移，避免 SSE 与 events.jsonl 的迭代号不一致。</li>
<li><b>seq + 环缓冲</b>：锁内自增并入 <code>_event_history</code>；超过 <code>max_history</code> 截掉最旧。</li>
<li><b>粘性 LoopState</b>：<code>LOOP_STATE_CHANGED</code>（非 worker 流）写入 <code>_latest_loop_state</code>；快照只读这个单元，不重新推导。</li>
<li><b>tool_index</b>：工具事件盖章，跨回放路径稳定。</li>
<li><b>写盘</b>：会话 <code>events.jsonl</code>（若已 <code>set_session_log</code>）→ 按 resolver 分流 worker 日志 → 可选 <code>HIVE_DEBUG_EVENTS</code> 全局 JSONL。磁盘副本会剥掉 <code>full_request</code> 这类重诊断字段。</li>
<li><b>扇出</b>：匹配 subscriptions → <code>asyncio.gather</code> 并发执行；信号量 10、单 handler 15s 超时；异常只记日志，best-effort。</li>
</ol>
<div class="callout bad"><b>代价</b>：<code>publish()</code> 是 <code>await</code> 的——一个慢订阅者最多把发布者拖 15s。需要「绝不阻塞」的路径应把工作丢给后台任务，而不是在 handler 里做重活。</div>
</section>

<section id="s03"><h2><span class="num">03</span>订阅与回放</h2>
<p><code>subscribe(event_types=[...], handler, filter_stream/node/execution/colony)</code> 返回 <code>sub_id</code>；<code>_matches()</code> 先查类型再查四个可选过滤；<code>unsubscribe()</code> 摘除。</p>
<ul>
<li><b>get_history</b>：反序、可按 type/stream/execution 过滤、默认 limit=100（最多读环缓冲里的 1000 条）。</li>
<li><b>wait_for</b>：临时订阅 + <code>asyncio.wait_for</code>，是「等一个事件」的语法糖；超时返回 None，finally 里必退订。</li>
<li><b>compute_session_snapshot</b>：每次 SSE 新订阅先注入 <code>SESSION_SNAPSHOT</code>——busy 状态、当前工具、待答问题、未决请求 seq；让刷新/重连立刻恢复「她还在干活吗」。</li>
<li><b>回放子集</b>：只重放会生成可见聊天/工具/任务状态的类型；执行/节点生命周期不重放（避免重复状态推进）；触发器事件幂等，重放以保证新开的 colony 看到自己的 triggers。</li>
</ul>
</section>

<section id="s04"><h2><span class="num">04</span>SSE 细节（对外唯一实时面）</h2>
<ul>
<li><b>每客户端队列</b> <code>Queue(1000)</code>；关键事件（turn 结束、loop 状态、工具完成、提问、skill 安装等）队列满时<b>断开重同步</b>；高频非关键事件满则丢弃。</li>
<li><b>worker 碎屑默认不上行</b>：女王 feed 只带每个 worker 的 meta（start/progress/finish）；要看某个 worker 的逐轮细节需 <code>?watch=worker:&lt;id&gt;</code>（或 <code>*</code>，调试用）。</li>
<li><b>SSE 连接数</b>被 Sentinel 读取（<code>session.sse_client_count</code>）：有人看时不轻易升级到 Telegram/Slack/Hive Inbox。</li>
<li><b>全局 SSE</b>（<code>/api/events/global</code>）只承载 app 级事件：凭据连断、工具目录刷新、tools 配置变更、CRM 写入。</li>
</ul>
</section>

<section id="s05"><h2><span class="num">05</span>磁盘日志（events.jsonl 与自愈）</h2>
<ul>
<li><b>每会话一份</b> <code>events.jsonl</code>（会话目录下），<code>set_session_log()</code> 挂载后 always-on；<code>events/history</code> 端点读它做回放。</li>
<li><b>worker 单独日志</b>：<code>set_worker_log_resolver()</code> 按 stream_id 解析到 worker 目录；女王日志只保留能渲染 worker 气泡的 meta 事件。</li>
<li><b>EventLogFile 自愈</b>：写失败（closed handle / EIO / ENOSPC）时重开一次并重写；重开也失败才置 broken 并停止刷 WARN——避免 2026-07-02 那类「一次坏写导致整场会话静默丢事件」。</li>
<li><b>诊断开关</b> <code>HIVE_DEBUG_EVENTS=1</code>（或给目录）另写一份全量 JSONL。</li>
<li><b>不是账本</b>：日志用于回放/取证，不承担「完成了多少」的真相；那是 tracker 的职责。</li>
</ul>
</section>

<section id="s06"><h2><span class="num">06</span>{data['counts']['types_python']} 个事件类型（按域分组）</h2>
<p class="sub">表由生成器从 <code>EventType</code> 直接抽取；新增类型若未进 <code>GROUPS</code> 会落在「未分组（新增）」而不是消失。Python {data['counts']['types_python']} / Go {data['counts']['types_go']}，漂移：缺失 {len(data['counts']['missing_in_go'])} / 多余 {len(data['counts']['extra_in_go'])}。</p>
{table(["域", "常量", "wire 值"], type_rows, widths=["26%", "37%", "37%"])}
</section>

<section id="s07"><h2><span class="num">07</span>谁在消费</h2>
{table(["消费者", "位置", "用途"], [(f"<b>{ESC(a)}</b>", code(b), ESC(c)) for a, b, c in CONSUMERS], widths=["20%", "32%", "48%"])}
</section>

<section id="s08"><h2><span class="num">08</span>为什么存在</h2>
<p><code>coordination.md</code> 的定义：<b>「Event bus 是 colony 的实时神经系统」</b>——worker 的报告以 <code>SUBAGENT_REPORT</code> 回到 Queen，实时转录经它上屏；它让「很多 loop」在<b>没有共享调用栈</b>的情况下汇成「一个 loop + 一块屏幕」。</p>
{table(["职责", "具体"], [(f"<b>{ESC(a)}</b>", ESC(b)) for a, b in JOBS], widths=["18%", "82%"])}
<div class="callout"><b>一句话</b>：它换来的不是「消息队列」，而是<b>可替换的拓扑</b>——新增一个消费者（比如反思、标题、CRM 面板）不需要改任何生产者。</div>
</section>

<section id="s09"><h2><span class="num">09</span>与其他机制的分工</h2>
{table(["机制", "性质", "落盘"], [(f"<b>{ESC(a)}</b>", ESC(b), code(c)) for a, b, c in SEPARATION], widths=["18%", "46%", "36%"])}
<div class="callout bad"><b>反模式</b>：用 Event Bus 传递「必须送达」的业务状态。环缓冲有界、SSE 队列会丢、handler 会超时——正确性必须落在 tracker / tasks.json / conversation parts 上。</div>
</section>

<section id="s10"><h2><span class="num">10</span>go_hive 对位</h2>
<p>Go 侧是完整移植：<code>internal/eventbus/{{bus,emit,event_type,event_type_lookup,event_log,global,snapshot,events_policy}}.go</code>；<code>event_type.go</code> 有 <b>{data['counts']['types_go']}</b> 个类型，与 Python 的 {data['counts']['types_python']} 个按 wire 值比对：缺失 <b>{len(data['counts']['missing_in_go'])}</b>、多余 <b>{len(data['counts']['extra_in_go'])}</b>。SSE 路由同形（<code>internal/server/chat_routes.go:36</code> <code>GET /api/sessions/{{id}}/events</code>；<code>/api/events/global</code> 有独立测试）。</p>
<p class="sub">校验：<code>python3 go_hive/scripts/gen_eventbus_doc.py</code> 会重算上述数字；若上游加/删类型，本页与 JSON 同步变化，并列出漂移。</p>
</section>

<section id="s11"><h2><span class="num">11</span>维护与复用</h2>
<ol>
<li><b>重算</b>：<code>python3 go_hive/scripts/gen_eventbus_doc.py</code>（同时写 <code>event-bus.html</code> 与 <code>event-bus.json</code>）。</li>
<li><b>新增事件类型</b>：先从 <code>EventType</code> 加成员，再把常量名放进 <code>GROUPS</code>；漏放会显示在「未分组（新增）」——这是故意的可见失败。</li>
<li><b>改消费方</b>：更新 <code>CONSUMERS</code> 的 file:line；改边界/职责叙述时同步改 <code>BOUNDARIES</code>/<code>JOBS</code>。</li>
<li><b>相关页</b>：<a href="hive-concepts-inventory.html">Hive 概念清单</a>（L4 信号层）· <a href="loop-vocabulary.html">Hive 术语表</a>（park / nudge / stall / Sentinel）· <a href="memory-and-soul.html">Memory &amp; Soul</a>（记忆 / 时间线 / 召回 / 自我）· <a href="hive-package-atlas.html">包结构地图</a>（host 包）· <a href="module-interfaces.html">模块接口与不变量</a> · <a href="../../docs/key_concepts/coordination.md">coordination.md</a> · <a href="../../docs/key_concepts/runtime_spine.md">runtime_spine.md</a>。</li>
</ol>
</section>

<footer>
<p>生成器：<code>go_hive/scripts/gen_eventbus_doc.py</code> · 数据：<a href="event-bus.json">event-bus.json</a> · 基线：<code>core @ {ESC(data['baseline'])}</code> · 生成时间：{ESC(data['generated_at'])}</p>
<p>相关：<a href="hive-concepts-inventory.html">概念清单</a> · <a href="loop-vocabulary.html">Hive 术语表</a> · <a href="memory-and-soul.html">Memory &amp; Soul</a> · <a href="hive-package-atlas.html">包结构地图</a> · <a href="module-interfaces.html">接口不变量</a> · <a href="hive-core-designs.html">核心设计</a></p>
</footer>
</div></body></html>"""


def main() -> None:
    py = py_types()
    go = go_types()
    py_vals = set(py.values())
    go_vals = set(go.values())
    covered = {m for _, members in GROUPS for m in members}
    groups = []
    for name, members in GROUPS:
        rows = [{"const": m, "value": py.get(m, "MISSING")} for m in members if m in py]
        groups.append({"name": name, "members": rows})
    ungrouped = [{"const": k, "value": v} for k, v in py.items() if k not in covered]
    data = {
        "schema": "hive-event-bus/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M") + " CST",
        "baseline": git_head(REPO / "core"),
        "counts": {
            "types_python": len(py),
            "types_go": len(go),
            "missing_in_go": sorted(py_vals - go_vals),
            "extra_in_go": sorted(go_vals - py_vals),
        },
        "groups": groups,
        "ungrouped": ungrouped,
        "consumers": [{"name": a, "where": b, "purpose": c} for a, b, c in CONSUMERS],
        "boundaries": [{"title": a, "detail": b} for a, b in BOUNDARIES],
        "jobs": [{"job": a, "detail": b} for a, b in JOBS],
        "separation": [{"mechanism": a, "nature": b, "storage": c} for a, b, c in SEPARATION],
        "surfaces": [
            "GET /api/sessions/{session_id}/events",
            "GET /api/sessions/{session_id}/events/history",
            "GET /api/events/global",
        ],
        "go_files": [
            "internal/eventbus/bus.go", "internal/eventbus/emit.go",
            "internal/eventbus/event_type.go", "internal/eventbus/event_log.go",
            "internal/eventbus/global.go", "internal/eventbus/snapshot.go",
            "internal/eventbus/events_policy.go",
        ],
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    OUT_HTML.write_text(build(data))
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")
    print(f"wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"types py={len(py)} go={len(go)} groups={len(groups)} ungrouped={len(ungrouped)} "
          f"missing_in_go={len(data['counts']['missing_in_go'])} extra_in_go={len(data['counts']['extra_in_go'])}")


if __name__ == "__main__":
    main()
