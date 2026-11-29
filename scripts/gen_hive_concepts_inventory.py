#!/usr/bin/env python3
"""Generate the Hive concepts inventory (zh-CN HTML + JSON).

Canonical sources:
  - docs/key_concepts/runtime_spine.md  (8 layers / 18 primitives)
  - code enums (ReminderPoint, ParkReason, TaskStatus, WorkerStatus, EventType)
  - curated mechanism list (50) with a code home per item

Outputs:
  go_hive/docs/hive-concepts-inventory.html
  go_hive/docs/hive-concepts-inventory.json

Usage: python3 go_hive/scripts/gen_hive_concepts_inventory.py
"""
from __future__ import annotations

import html
import json
import subprocess
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "hive-concepts-inventory.html"
OUT_JSON = REPO / "go_hive" / "docs" / "hive-concepts-inventory.json"
ESC = lambda s: html.escape(str(s), quote=True)

LAYERS = [
    (1, "Execution", "How does any agent take a step?", ["The Loop"]),
    (2, "Organization", "Who owns what, and who talks to whom?", ["Colony", "Queen", "Worker"]),
    (3, "State", "What are we trying to do? What is actually done?", ["Plan", "Tracker"]),
    (4, "Signals", "What just happened? What should I attend to?", ["Event Bus", "Reminder Hub"]),
    (5, "Methods", "How do we do it? How do we do it at scale?", ["Skill", "Playbook"]),
    (6, "Autonomy", "When does it wake? When does it ask for help?", ["Trigger", "Sentinel"]),
    (7, "Sedimentation", "What have we learned? Who have we become?", ["Memory", "Soul"]),
    (8, "Capability & boundary", "What can it do, and what can't it?", ["Tools", "MCP", "Credentials", "Budgets"]),
]

# (id, layer, name, one-line purpose, code home)
MECHANISMS = [
    ("M01", 1, "AgentLoop", "唯一的执行原语：流式多轮 + 工具执行 + 预算。", "core/framework/agent_loop/agent_loop.py"),
    ("M02", 1, "Turn（回合）", "一次模型回复 + 工具结果回填 + 是否继续的判定；无工具即 park。", "core/framework/agent_loop/agent_loop.py"),
    ("M03", 1, "工具调用执行", "concurrency_safe 的工具并行，其余按序执行。", "core/framework/agent_loop/agent_loop.py"),
    ("M04", 1, "工具预算", "每回合 / 生命周期 / 硬停（worker 30/90/200 口径）。", "core/framework/agent_loop/internals/types.py"),
    ("M05", 1, "上下文压缩", "先清旧工具结果指向文件，再摘最旧回合，最近回合保留。", "core/framework/agent_loop/internals/compaction.py"),
    ("M06", 1, "大结果外置", "超过阈值的结果落盘，只留预览 + 路径 + 检索提示。", "core/framework/agent_loop/internals/tool_result_handler.py"),
    ("M07", 1, "Park / 冷恢复", "等待即落盘；重启从 cursor 精确续跑。", "core/framework/agent_loop/internals/cursor_persistence.py"),
    ("M08", 1, "流停滞守卫", "TTFT 600s 与 inter-event 120s 双预算；超时取消并注入 continue-nudge。", "core/framework/agent_loop/stream_stall.py"),
    ("M09", 1, "重复 / doom-loop 检测", "相似度与工具调用指纹，识别原地打转。", "core/framework/agent_loop/internals/stall_detector.py"),
    ("M10", 1, "stall check", "judge 判定“说了没做”，给一次提醒（每用户回合最多一次）。", "core/framework/server/stall_check.py"),
    ("M11", 1, "judge 流水线", "Level 0 短路 → custom judge → output-key 门 → 2b 质量判分。", "core/framework/agent_loop/internals/judge_pipeline.py"),
    ("M12", 1, "限额", "迭代 / 超时 / 成本 / 并发上限。", "core/framework/agent_loop/internals/types.py"),
    ("M13", 2, "Colony", "一个业务过程的组织与目录边界（一个 tracker、一套 skills/playbooks）。", "core/framework/host/colony_runtime.py"),
    ("M14", 2, "Queen", "常驻、面向用户的 agent；拥有会话、计划与派活权。", "core/framework/agents/queen/"),
    ("M15", 2, "Worker（ephemeral）", "一次性 AgentLoop 克隆：独立上下文、无记忆、结束即报。", "core/framework/host/worker.py"),
    ("M16", 2, "Persistent worker / overseer", "常驻模式：用 inject 接收用户消息；colony 的 queen 即 overseer。", "core/framework/host/worker.py、core/framework/host/colony_runtime.py"),
    ("M17", 2, "Session", "server 侧容器：EventBus + LLM + 会话目录；DM 与 colony 两种住所。", "core/framework/server/session_manager.py"),
    ("M18", 2, "ColonyBinding", "不可变 {name, dir, tracker_db}，保证 queen/worker 打开同一库。", "core/framework/host/colony_binding.py"),
    ("M19", 2, "WorkerProfile", "worker 的可复用规格（模型/工具/提示），colony 元数据的一部分。", "core/framework/host/worker_profiles.py"),
    ("M20", 3, "Plan（tasks.json）", "意图：任务清单与状态，会话级、可恢复。", "core/framework/tasks/store.py"),
    ("M21", 3, "Tracker（tracker.db）", "事实：每单位一行；queen 建表/声明可写列，worker upsert。", "core/framework/host/tracker_db.py、core/framework/tools/tracker_tools.py"),
    ("M22", 3, "运行日志", "playbook run log 与 colony 账本（colony.db）。", "core/framework/host/colony_db.py、core/framework/host/playbook/runner.py"),
    ("M23", 4, "EventBus", "事件信号：worker 报告、生命周期、SSE 都走它。", "core/framework/host/event_bus.py"),
    ("M24", 4, "ReminderHub", "在固定注入点把短建议塞进 loop（15 个源 / 9 个点）。", "core/framework/agent_loop/reminders.py"),
    ("M25", 4, "SSE / live transcript", "把事件流变成前端可见的实时对话。", "core/framework/server/sse.py"),
    ("M26", 4, "Event log", "事件落盘（events.jsonl）供回放/审计。", "core/framework/host/event_log.py"),
    ("M27", 5, "Skill", "SKILL.md 方法包：发现、解析、信任门控、按需注入。", "core/framework/skills/"),
    ("M28", 5, "Playbook", "批量跑法：lane、重试退避、死信、断点续跑、熔断。", "core/framework/tools/playbook_tools.py、core/framework/host/playbook/runner.py"),
    ("M29", 5, "Tool tiers / search_tools", "常开层（全 schema）+ 可搜索层（manifest），按需加载。", "core/framework/tools/tool_tiers.py"),
    ("M30", 6, "Timer trigger", "interval / cron 唤醒 colony queen。", "core/framework/host/triggers.py"),
    ("M31", 6, "Webhook trigger", "入站 HTTP → WEBHOOK_RECEIVED → queen 回合。", "core/framework/host/webhook_server.py、core/framework/host/triggers.py"),
    ("M32", 6, "Missed-fire 补跑", "停机期间错过的触发，加载时补报（有上限）。", "core/framework/host/triggers.py"),
    ("M33", 6, "Sentinel 分类器", "停车时判定 nudge / 判定完成 / 升级给人。", "core/framework/sentinel/classifier.py、core/framework/sentinel/manager.py"),
    ("M34", 6, "Escalation 记录与回复", "升级落盘、token 路由、人类回复恢复 queen。", "core/framework/sentinel/store.py、core/framework/sentinel/listeners.py"),
    ("M35", 7, "Memory 反思笔记", "定期把可复用事实写成 markdown（global/queen scope）。", "core/framework/agents/queen/queen_memory_v2.py"),
    ("M36", 7, "Recall index", "按关键词从历史会话召回相关片段（索引按 owner）。", "core/framework/agents/queen/recall_selector.py、tools/src/memory_tools"),
    ("M37", 7, "Timeline", "抽取带日期的事件/事实/计划（memory_timeline 开关）。", "core/framework/agents/queen/timeline.py"),
    ("M38", 7, "Soul", "每日反思人格与行为准则，落盘到 queens/<id>/soul/。", "core/framework/agents/queen/soul.py、core/framework/agents/queen/soul_reflection.py"),
    ("M39", 8, "Harness 工具组", "进程内 5 组：terminal / files / chart / memory / hive_tools。", "core/framework/tools/harness_tools.py"),
    ("M40", 8, "MCP 外部工具", "外部 MCP server 注册、命名空间注入、与内置工具同 allowlist。", "core/framework/loader/mcp_registry.py"),
    ("M41", 8, "Credentials / hive-cred", "Fernet 凭据库 + 按需取值 CLI（stdout 只打值）。", "core/framework/credentials/"),
    ("M42", 8, "Browser bridge", "用户自己的 Chrome：扩展 + bridge + hive-browser CLI。", "tools/browser-extension/、tools/src/gcu/"),
    ("M43", 8, "附件 / 多模态", "图片/PDF 进入模型请求；不支持的 provider 显式降级。", "core/framework/agent_loop/internals/vision_fallback.py、core/framework/agent_loop/conversation.py"),
    ("M44", 8, "Chart / 图表", "ECharts/Mermaid 渲染（依赖浏览器）。", "tools/src/chart_tools/、core/framework/tools/harness_tools.py"),
    ("M45", 8, "Global DB", "云端团队共享库（跨 colony GTM 数据）。", "core/framework/global_db/"),
    ("M46", "HITL", "ask_user", "agent 提问 → loop park → 用户回答恢复。", "core/framework/agent_loop/internals/synthetic_tools.py、core/framework/agent_loop/agent_loop.py"),
    ("M47", "HITL", "Credential form", "缺凭据时弹出安全表单 → park → 收到后继续。", "core/framework/agent_loop/internals/credential_tool.py、core/framework/server/routes_credentials.py"),
    ("M48", "HITL", "Colony suggestion / 确认", "chat 转 colony 必须用户确认（suggest_colony）。", "core/framework/agent_loop/internals/synthetic_tools.py、core/framework/host/event_bus.py"),
    ("M49", "HITL", "Queen mail", "queen 之间的信件；含 Claude Code queen 与 queen-mail MCP。", "core/framework/server/queen_mail.py、core/framework/server/queen_mail_mcp.py、core/framework/server/claude_code_queens.py"),
    ("M50", "Pipeline", "Pipeline 中间件", "触发期 stage 链：校验/限流/成本/凭据/LLM/MCP/skills。", "core/framework/pipeline/"),
]

ENUMERATIONS = [
    ("一级原语", 18, "8 层之和", "docs/key_concepts/runtime_spine.md"),
    ("概念页", 8, "key_concepts/*.md", "docs/key_concepts/"),
    ("Queen 生命周期工具", 12, "Tool(...) 定义", "core/framework/tools/queen_lifecycle_tools.py"),
    ("Reminder 源", 15, "ReminderSource 实现类（hub 全量注册）", "core/framework/agent_loop/agent_loop.py:898-964（注册点）"),
    ("Reminder 注入点", 9, "ReminderPoint 枚举（8 lifecycle + 1 stream_stalled）", "core/framework/agent_loop/reminders.py:48"),
    ("Event 类型", 77, "EventType 成员", "core/framework/host/event_bus.py:102"),
    ("Queen 人格 YAML", 13, "queen_defaults/*.yaml", "core/framework/agents/queen/queen_defaults/"),
    ("Park 原因", 11, "ParkReason 枚举（7 设计内 + 3 异常 + 1 unknown）", "core/framework/agent_loop/reminders.py:113"),
    ("Task 状态", 5, "TaskStatus 枚举", "core/framework/tasks/models.py:18"),
    ("Worker 状态", 6, "WorkerStatus 枚举", "core/framework/host/worker.py:69"),
    ("Judge 家族", "3 活跃 + 1 legacy", "LLMJudge / conversation_judge / judge 槽 + SubagentJudge", "testing/llm_judge.py、orchestrator/conversation_judge.py、server/judge.py、judge_pipeline.py"),
    ("Stall 家族", 3, "stream stall / doom-loop / stall check", "stream_stall.py、stall_detector.py、server/stall_check.py"),
    ("Sentinel 通道", 3, "hive / telegram / slack", "core/framework/sentinel/notifier.py"),
    ("Harness 工具组", 5, "HARNESS_GROUPS", "core/framework/tools/harness_tools.py:42"),
    ("Skill 扫描面", "9 类根 / 6 scope", "discovery.py", "core/framework/skills/discovery.py:98"),
    ("四基底", 4, "Plan / Tracker / EventBus / ReminderHub", "docs/key_concepts/runtime_spine.md"),
    ("Worker 模式", 2, "ephemeral / persistent", "core/framework/host/worker.py"),
    ("Queen 阶段", 2, "independent / colony", "core/framework/tools/queen_lifecycle_tools.py"),
    ("触发类型", 2, "timer / webhook", "core/framework/host/triggers.py"),
    ("停滞预算", 2, "TTFT 600s / inter-event 120s", "core/framework/agent_loop/stream_stall.py"),
    ("人机确认点", 4, "ask_user / 凭据表单 / 建 colony / Sentinel 升级", "多处"),
]

CONFUSABLES = [
    ("stall 三兄弟",
     "① stream stall：流不吐字（TTFT 600s / inter-event 120s）→ 取消并 nudge；"
     "② stall detector：重复/doom-loop（相似度、工具指纹）；"
     "③ stall check：judge 判定“说了没做”，每用户回合最多提醒一次。",
     "三者触发条件、预算、后果都不同，不能合并成一个“stall”。"),
    ("judge 家族",
     "① LLMJudge（testing/llm_judge.py）：{passes, explanation} 语义判分；"
     "② conversation_judge（orchestrator/）：Level-2b 质量判分（需 graph 节点 criteria）；"
     "③ judge 槽（server/judge.py）：typesafe 概率判官，stall check 用。"
     "另有 legacy SubagentJudge（无生产调用方）。",
     "“judge”不是单一组件；Go 侧 J1/J2/J6 对齐、J3 未移植、J4/J5 范围外。"),
    ("三种状态",
     "Plan = 意图（tasks.json）；Tracker = 事实（tracker.db）；decision_tracker = 运行/决策日志；"
     "另有 park 状态（等待原因）、idle nudge（仅内存）、Sentinel escalation（升级记录）。",
     "混用会导致“计划看起来完成、实际没人知道发生了什么”。"),
]

CODE_MAP = [
    ("agent_loop/", "唯一执行原语及其 internals（reminders、compaction、judge、stall、cursor）"),
    ("host/", "托管层：ColonyRuntime / Worker / EventBus / triggers / webhook / tracker_db / 旧 AgentHost"),
    ("server/", "HTTP/SSE 门面、SessionManager、QueenOrchestrator、judge 槽、channels、queen mail"),
    ("tools/", "Queen 生命周期工具、tracker/playbook/harness、tool_tiers、queen mail 工具"),
    ("agents/", "Queen persona、worker 定义、记忆/反思/召回/时间线"),
    ("tasks/", "会话任务清单（tasks.json）+ 事件 + hooks"),
    ("skills/", "SKILL.md 发现/解析/信任/注入"),
    ("sentinel/", "停车自动驾驶（分类、升级、通知）"),
    ("credentials/", "Fernet 凭据库、hive-cred、OAuth2、Aden 云"),
    ("pipeline/", "触发期中间件链（7 个内置 stage）"),
    ("storage/", "会话与运行时存储"),
    ("orchestrator/", "旧图执行引擎（保留但 colony 不再使用）"),
]


def git_head() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO / "core"), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def table(headers, rows, widths=None):
    th = "".join(
        (f'<th style="width:{widths[i]}">{h}</th>' if widths else f"<th>{h}</th>")
        for i, h in enumerate(headers)
    )
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tablewrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def code(s: str) -> str:
    return f"<code>{ESC(s)}</code>"


def build_html(data: dict) -> str:
    prim_total = sum(len(prims) for _, _, _, prims in LAYERS)
    layer_rows = [
        (f"<b>{n}. {ESC(name)}</b>", "、".join(code(p) for p in prims), ESC(q))
        for n, name, q, prims in LAYERS
    ]
    mech_rows = []
    for mid, layer, name, purpose, home in MECHANISMS:
        mech_rows.append((f"<b>{ESC(mid)}</b>", f"L{layer}", f"<b>{ESC(name)}</b>", ESC(purpose), code(home)))
    enum_rows = [
        (ESC(name), f"<b>{count}</b>", ESC(note), code(src))
        for name, count, note, src in ENUMERATIONS
    ]
    conf_rows = [
        (f"<b>{ESC(title)}</b>", body, ESC(note)) for title, body, note in CONFUSABLES
    ]
    code_rows = [(code(p), ESC(desc)) for p, desc in CODE_MAP]

    css = """
:root{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}
*{box-sizing:border-box} body{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1280px;margin:0 auto;padding:44px 26px 80px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:30px;line-height:1.25;margin:10px 0 10px;letter-spacing:-.02em} h1 span{color:var(--accent)}
.lede{color:var(--muted);max-width:1040px;font-size:15px} .meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px} .meta b{color:var(--text)}
section{margin:38px 0} h2{font-size:22px;margin:0 0 8px} h2 .num{color:var(--accent);font-size:14px;margin-right:8px} h3{font-size:15.5px;margin:24px 0 8px;color:#cfdae6}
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

    cards = f"""
<div class="grid g4">
<div class="card"><div class="k">一级原语</div><div class="v">{prim_total}</div><div class="d">8 层最小集（runtime_spine.md）</div></div>
<div class="card"><div class="k">机制级概念</div><div class="v">{len(MECHANISMS)}</div><div class="d">独立实现 + 独立状态/协议</div></div>
<div class="card"><div class="k">提醒源 / 事件</div><div class="v">15 / 77</div><div class="d">ReminderSource / EventType</div></div>
<div class="card"><div class="k">生命周期工具 / 人格</div><div class="v">12 / 13</div><div class="d">queen_lifecycle_tools / queen_defaults</div></div>
</div>"""

    stack = """┌──────────────────────────────────────────────┐
│ 8. Capability & boundary  Tools/MCP/Cred/Budget│
├──────────────────────────────────────────────┤
│ 7. Sedimentation          Memory · Soul        │
├──────────────────────────────────────────────┤
│ 6. Autonomy               Trigger · Sentinel   │
├──────────────────────────────────────────────┤
│ 5. Methods                Skill · Playbook     │
├──────────────────────────────────────────────┤
│ 4. Signals                EventBus · Reminder  │
├──────────────────────────────────────────────┤
│ 3. State                  Plan · Tracker       │
├──────────────────────────────────────────────┤
│ 2. Organization           Colony · Queen · Wk  │
├──────────────────────────────────────────────┤
│ 1. Execution              The Loop             │
└──────────────────────────────────────────────┘"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hive 概念清单（Concepts Inventory）· go_hive</title>
<style>{css}</style></head><body><div class="wrap">
<header><div class="eyebrow">Hive · Concepts Inventory</div><h1>Hive 概念清单 <span>8 层 / 18 原语 / {len(MECHANISMS)} 机制</span></h1>
<p class="lede">回答“Hive 到底有多少个概念/范围/元素”。按三个粒度给出可复用的清单：官方最小原语集、机制级展开、以及代码里可数的枚举条目。左列有编号，右列有代码落点，便于和 go_hive 对账。</p>
<div class="meta"><span>生成：<b>{ESC(data['generated_at'])}</b></span><span>基线：<b>core @ {ESC(data['baseline'])}</b></span><span>权威来源：<b>runtime_spine.md + 代码枚举</b></span><span>产物：<b>HTML + hive-concepts-inventory.json</b></span></div>
<div class="toc"><a href="#s00">口径</a><a href="#s01">8 层 / 18 原语</a><a href="#s02">机制 50</a><a href="#s03">枚举条目</a><a href="#s04">易混三组</a><a href="#s05">代码落点</a><a href="#s06">与 go_hive 对账</a><a href="#s07">维护</a></div></header>

<section id="s00"><h2><span class="num">00</span>口径：为什么没有单一数字</h2>
{cards}
<table><thead><tr><th style="width:18%">粒度</th><th>计数规则</th><th style="width:22%">数量</th></tr></thead><tbody>
<tr><td><b>一级原语</b></td><td>官方 runtime spine：缺了就散架的最小集合（每层 1–4 个）</td><td><b>{prim_total}</b>（8 层）</td></tr>
<tr><td><b>机制级</b></td><td>有独立实现 + 独立状态/协议/生命周期；纯函数与字段不算</td><td><b>{len(MECHANISMS)}</b></td></tr>
<tr><td><b>枚举条目</b></td><td>代码里可数的成员（事件、提醒源、工具、状态、人格……）</td><td><b>{len(ENUMERATIONS)} 类枚举</b>（不同维度不可相加）</td></tr>
</tbody></table>
<div class="callout info"><b>读法</b>：先看 18 个原语建立骨架，再用 50 个机制查细节，最后用枚举表做对账。<code>park</code>、<code>stall check</code>、<code>tool tiers</code> 属于机制级，不在 18 原语里；<code>task</code>=Plan、<code>tracker</code>=Tracker 在 L3。</div>
</section>

<section id="s01"><h2><span class="num">01</span>官方最小集：8 层 / {prim_total} 个一级原语</h2>
{table(["层", "原语", "回答的问题"], layer_rows, widths=["20%", "40%", "40%"])}
<figure class="diagram"><pre>{ESC(stack)}</pre><figcaption>runtime_spine.md 的 8 层栈；每层都有独立的概念页（见 §07 链接）。</figcaption></figure>
</section>

<section id="s02"><h2><span class="num">02</span>机制级展开：{len(MECHANISMS)} 个</h2>
{table(["ID", "层", "机制", "作用", "代码落点"], mech_rows, widths=["6%", "5%", "18%", "39%", "32%"])}
<p class="sub">编号 M01–M50 是维护用稳定 ID；新增/删除机制时只增不改号（与 INV 规则一致）。</p>
</section>

<section id="s03"><h2><span class="num">03</span>可清点枚举（代码里数得出来）</h2>
{table(["条目", "数量", "依据", "来源"], enum_rows, widths=["24%", "14%", "34%", "28%"])}
<div class="callout"><b>注意</b>：这些数量属于不同维度，不能简单相加成一个“总数”。例如 EventType 77 是信号类型，Reminder 源 15 是注意力生产者，Queen 生命周期工具 12 是工具面——它们不是同一层的东西。</div>
</section>

<section id="s04"><h2><span class="num">04</span>三组最容易混的概念</h2>
{table(["组", "拆解", "为什么要分清"], conf_rows, widths=["16%", "60%", "24%"])}
<div class="callout bad"><b>常见误判</b>：把 stall check 叫“stall 检测”、把 judge 槽叫“judge”、把 Plan 当 Tracker。三者都会导致对机制数量的错误估计（3 个 stall、3+1 个 judge、3 种状态）。</div>
</section>

<section id="s05"><h2><span class="num">05</span>代码落点（按包）</h2>
{table(["包", "承载的概念"], code_rows, widths=["24%", "76%"])}
<p class="sub">包级依赖与规模见 <a href="hive-package-atlas.html">Hive 包结构与架构地图</a>。</p>
</section>

<section id="s06"><h2><span class="num">06</span>与 go_hive 的对账口径（不要混用）</h2>
<div class="tablewrap"><table><thead><tr><th style="width:24%">文档</th><th>回答的问题</th><th style="width:28%">当前结论（2026-11-22）</th></tr></thead><tbody>
<tr><td><code>hive-concepts-inventory.html</code>（本页）</td><td>Hive 有哪些概念、多少个</td><td>8 层 / 18 原语 / 50 机制 / 枚举表</td></tr>
<tr><td><a href="queen-worker-colony-parity-audit.html">queen-worker-colony-parity-audit.html</a></td><td>组织与协作概念在 Go 里接得怎样</td><td>12 aligned / 10 partial / 0 unaligned；双跑 5 场景</td></tr>
<tr><td><a href="concept-flows-real-e2e.md">concept-flows-real-e2e.md</a></td><td>真实模型下的概念流程</td><td>5 场景 aligned；escalation 为参考差</td></tr>
<tr><td><a href="judge-parity.md">judge-parity.md</a></td><td>judge 系列归属</td><td>J1/J2/J6 对齐；J3 未移植；J4/J5 范围外</td></tr>
<tr><td><a href="stall-check-parity.md">stall-check-parity.md</a></td><td>stall check 对齐</td><td>核心行为对齐；两处 Go 适配已登记</td></tr>
<tr><td><a href="appearance-scope-registry.json">appearance-scope-registry.json</a></td><td>24 个“外观”维度的状态</td><td>6 aligned / 17 partial / 1 范围外</td></tr>
</tbody></table></div>
<div class="callout info"><b>边界</b>：本页只做“Hive 概念清点”，不做 Go 接线判定；接线状态以对应审计页/证据为准。历史上 <code>CONCEPT_WIRING_AUDIT</code> 的 80 行（64/13/3，2026-11-19 基线）是旧口径，引用时需注明版本。</div>
</section>

<section id="s07"><h2><span class="num">07</span>维护与复用</h2>
<ol>
<li><b>重算</b>：<code>python3 go_hive/scripts/gen_hive_concepts_inventory.py</code>——同时重写本页与 <code>hive-concepts-inventory.json</code>。</li>
<li><b>改概念</b>：原语改 <code>LAYERS</code>；机制改 <code>MECHANISMS</code>（ID 只增不改）；枚举改 <code>ENUMERATIONS</code>；随后重跑。代码枚举变了（EventType/ReminderPoint/ParkReason 等）要同步改表。</li>
<li><b>口径纪律</b>：新增条目先判断粒度——原语（缺了就散架）→ 机制（独立实现+状态）→ 枚举（代码成员）；不要把条目塞进原语层。</li>
<li><b>相关页</b>：<a href="hive-package-atlas.html">包结构与架构地图</a> · <a href="module-interfaces.html">模块接口与不变量</a> · <a href="event-bus.html">Event Bus 事件总线</a> · <a href="loop-vocabulary.html">Hive 术语表（park / nudge / stall / Sentinel）</a> · <a href="memory-and-soul.html">Memory &amp; Soul（记忆 / 时间线 / 召回 / 自我）</a> · <a href="hive-core-designs.html">核心机制调研</a> · <a href="../../docs/key_concepts/runtime_spine.md">runtime_spine.md</a> · <a href="../../docs/architecture/README.md">architecture/README.md</a>。</li>
</ol>
<div class="callout"><b>复用建议</b>：与 go_hive 对账时，用 JSON 里的 <code>mechanisms[].code</code> 逐一映射到 Go 包（如 M13→internal/colony、M21→internal/tracker），再把结果写进对应审计页；不要在本页直接写“已对齐/未对齐”，避免两份状态漂移。</div>
</section>

<footer>
<p>生成器：<code>go_hive/scripts/gen_hive_concepts_inventory.py</code> · 数据：<a href="hive-concepts-inventory.json">hive-concepts-inventory.json</a> · 基线：<code>core @ {ESC(data['baseline'])}</code> · 生成时间：{ESC(data['generated_at'])}</p>
<p>相关：<a href="hive-package-atlas.html">包结构地图</a> · <a href="module-interfaces.html">接口不变量</a> · <a href="hive-core-designs.html">核心设计</a> · <a href="queen-worker-colony-parity-audit.html">组织概念对账</a> · <a href="judge-parity.md">judge 对账</a></p>
</footer>
</div></body></html>"""


def main() -> None:
    data = {
        "schema": "hive-concepts-inventory/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M") + " CST",
        "baseline": git_head(),
        "counting_rules": {
            "primitive": "runtime_spine 的最小集：缺少即无法构成 colony",
            "mechanism": "有独立实现 + 独立状态/协议/生命周期；纯函数与字段不算",
            "enumeration": "代码中可数的成员；不同维度不可相加",
        },
        "layers": [
            {"n": n, "name": name, "question": q, "primitives": prims}
            for n, name, q, prims in LAYERS
        ],
        "primitives_total": sum(len(p) for _, _, _, p in LAYERS),
        "mechanisms": [
            {"id": mid, "layer": layer, "name": name, "purpose": purpose, "code": home}
            for mid, layer, name, purpose, home in MECHANISMS
        ],
        "enumerations": [
            {"name": name, "count": count, "basis": note, "source": src}
            for name, count, note, src in ENUMERATIONS
        ],
        "confusables": [
            {"topic": title, "detail": body, "why": note}
            for title, body, note in CONFUSABLES
        ],
        "code_map": [{"package": p, "holds": d} for p, d in CODE_MAP],
        "parity_docs": [
            {"doc": "queen-worker-colony-parity-audit.html", "conclusion": "12 aligned / 10 partial / 0 unaligned"},
            {"doc": "concept-flows-real-e2e.md", "conclusion": "5 scenarios aligned; escalation reference-only"},
            {"doc": "judge-parity.md", "conclusion": "J1/J2/J6 aligned; J3 not ported; J4/J5 out of scope"},
            {"doc": "appearance-scope-registry.json", "conclusion": "6 aligned / 17 partial / 1 out of scope"},
        ],
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    OUT_HTML.write_text(build_html(data))
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")
    print(f"wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"primitives={data['primitives_total']} mechanisms={len(MECHANISMS)} enumerations={len(ENUMERATIONS)}")


if __name__ == "__main__":
    main()
