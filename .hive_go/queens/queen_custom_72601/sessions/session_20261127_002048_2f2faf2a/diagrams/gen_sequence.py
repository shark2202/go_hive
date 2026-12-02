# -*- coding: utf-8 -*-
import gen_common as G
o = []

W = 1240
ACTORS = [
    (80,   "前端 / CLI",        "sessions.ts · argv",        "front"),
    (230,  "server",           "app.py · routes_sessions",  "front"),
    (380,  "SessionManager",    "session_manager · 42 方法",  "back"),
    (530,  "ExecManager",      "execution_manager",         "back"),
    (680,  "GraphExecutor",     "orchestrator.py",           "bus"),
    (830,  "AgentLoop",         "_run_turn_loop",            "bus"),
    (980,  "LLM",               "LiteLLMProvider",           "cloud"),
    (1120, "tools",             "invoke + 归一化",            "bus"),
]
BOTTOM = 900

# phase bands
bands = [
    (128, 176, "rgba(34,211,238,0.05)",  "#22d3ee", "① 接入"),
    (176, 465, "rgba(52,211,153,0.05)",  "#34d399", "② 装配"),
    (465, 690, "rgba(251,146,60,0.05)",  "#fb923c", "③ 模型流式"),
    (690, 792, "rgba(15,118,110,0.10)",  "#2dd4bf", "④ 工具执行"),
    (792, 900, "rgba(167,139,250,0.05)", "#a78bfa", "⑤ 收敛与持久化"),
]
for y1, y2, fill, color, name in bands:
    o.append('        <rect x="40" y="%d" width="%d" height="%d" fill="%s"/>' % (y1, W - 80, y2 - y1, fill))
    o.append('        <text x="1232" y="%d" fill="%s" font-size="8" font-weight="600" text-anchor="end">%s</text>' % (y1 + 12, color, name))

# lifelines
for x, name, sub, kind in ACTORS:
    o.append(G.box(x - 70, 60, 140, 44, kind, name, [sub], fs=10))
    o.append('        <line x1="%d" y1="104" x2="%d" y2="%d" stroke="#334155" stroke-width="1" stroke-dasharray="4,4"/>' % (x, x, BOTTOM))
    o.append('        <circle cx="%d" cy="%d" r="3" fill="#475569"/>' % (x, BOTTOM))

def msg(y, x1, x2, text, color="#22d3ee", marker="arrowCyan", dash=None, tx=None, sub=None):
    out = [G.arrow(x1, y, x2, y, color, dash=dash, marker=marker)]
    cx = tx if tx is not None else (x1 + x2) / 2.0
    # text plate so the arrow behind does not cut through glyphs
    tw = max(len(text) * 5.4, 30)
    out.append('        <rect x="%s" y="%s" width="%s" height="11" rx="2" fill="#020617" opacity="0.85"/>'
               % (cx - tw / 2.0, y - 14, tw))
    out.append('        <text x="%s" y="%s" fill="%s" font-size="8.5" text-anchor="middle">%s</text>' % (cx, y - 5, color, text))
    if sub:
        out.append('        <text x="%s" y="%s" fill="#64748b" font-size="7" text-anchor="middle">%s</text>' % (cx, y + 11, sub))
    return "\n".join(out)

def selfcall(y, x, text, color="#fb923c", sub=None):
    out = []
    out.append('        <path d="M %d %d L %d %d L %d %d L %d %d" fill="none" stroke="%s" stroke-width="1.3" marker-end="url(#arrowhead)"/>'
               % (x, y, x + 48, y, x + 48, y + 26, x + 3, y + 26, color))
    out.append('        <text x="%d" y="%s" fill="%s" font-size="8" >%s</text>' % (x + 54, y + 12, color, text))
    if sub:
        out.append('        <text x="%d" y="%s" fill="#64748b" font-size="7">%s</text>' % (x + 54, y + 23, sub))
    return "\n".join(out)

def note(y, x, w, lines, color="#fbbf24"):
    out = ["        <rect x=\"%d\" y=\"%d\" width=\"%d\" height=\"%d\" rx=\"4\" fill=\"rgba(120,53,15,0.25)\" stroke=\"%s\" stroke-width=\"1\"/>"
           % (x, y, w, 14 + 12 * len(lines), color)]
    for i, ln in enumerate(lines):
        out.append('        <text x="%d" y="%d" fill="#fde68a" font-size="7.5">%s</text>' % (x + 8, y + 14 + i * 12, ln))
    return "\n".join(out)

B, C, E, R, A, AM = "#22d3ee", "#34d399", "#2dd4bf", "#a78bfa", "#fb923c", "#fbbf24"

# ① 接入
o.append(msg(152, 80, 230, "POST /api/sessions/{id}/messages", B, "arrowCyan"))
o.append(msg(200, 230, 380, "get_or_create(session_id)", E, "arrowEmer"))
o.append(msg(232, 380, 230, "Session（内存态）", E, "arrowEmer", dash="4,3"))
o.append(note(246, 250, 250, ["摘要 is_stale 才重建 (2141)", "冷会话按磁盘快照恢复"], "#fbbf24"))

# ② 装配
o.append(msg(318, 230, 530, "create_execution(colony, session)", E, "arrowEmer"))
o.append(selfcall(340, 530, "每 stream 一个 StreamRuntime", E))
o.append(msg(396, 530, 680, "每 execution 一个 GraphExecutor", E, "arrowEmer"))
o.append(msg(430, 680, 830, "event_loop 节点 · run_turn", A, "arrowhead"))
o.append(note(432, 700, 230, ["VALID_NODE_TYPES = {event_loop}", "其余五种在 REMOVED_NODE_TYPES"], "#fb923c"))

# ③ 模型
o.append(msg(500, 830, 980, "chat(stream=True, tools=[...])", A, "arrowhead"))
o.append(note(512, 830, 300, ["工具 schema 来自 loader/ToolRegistry 装配期注入",
                              "分层：always-enabled 全量 + 其余只进 searchable 清单"], "#fb923c"))
o.append(msg(566, 980, 830, "delta 流", A, "arrowhead", dash="5,3"))
o.append(msg(592, 980, 830, "tool_calls", A, "arrowhead", dash="5,3"))
o.append(msg(618, 980, 830, "429 / 空响应 / 流中断 → 重试", "#fb7185", "arrowRose", dash="4,3",
             sub="四条通道各自配额：10 / 3 / 3 / 3"))
o.append(msg(676, 830, 80, "SSE 事件回推（经 StreamRuntime）", B, "arrowCyan", dash="3,3",
             tx=470, sub="推送与持久化解耦，先推后写"))

# ④ 工具
o.append(msg(700, 830, 1120, "invoke(name, args)", E, "arrowEmer"))
o.append(selfcall(722, 1120, "准入闸门 + 凭据解析", E, sub="resolve_headers → 占位符替换"))
o.append(msg(782, 1120, 830, "归一化结果 / 外溢写盘", E, "arrowEmer", dash="4,3"))

# ⑤ 收敛
o.append('        <path d="M 830 812 L 884 812 L 884 836 L 833 836" fill="none" stroke="#fb923c" stroke-width="1.3" marker-end="url(#arrowhead)"/>')
o.append('        <text x="890" y="818" fill="#fb923c" font-size="8">下一轮 or finalize</text>')
o.append(msg(852, 830, 680, "节点结果", R, "arrowhead", dash="4,3"))
o.append(msg(880, 680, 530, "execution 完成", R, "arrowhead", dash="4,3"))
o.append(note(806, 400, 300, ["save_run 是 fire-and-forget (168 行)", "内存已更新、磁盘未落是正常窗口"], "#a78bfa"))
o.append('        <line x1="704" y1="824" x2="824" y2="824" stroke="#a78bfa" stroke-width="1.2" stroke-dasharray="3,3"/>')
o.append('        <text x="712" y="820" fill="#a78bfa" font-size="7.5">save_run 异步写盘，不回压主循环</text>')

cards = [
  ("cyan", "三条通道，一个入口", ["会话消息流、worker 输出流、事件流共用 sse.py", "但超时与断连处理各写各的，未统一", "推送由 server 发起，数据由 stream_runtime 给"]),
  ("amber", "凭据在工具调用时才展开", ["配置里只写占位符，调用前一刻替换", "密钥不进提示词、不进工具 schema", "这也是准入闸门能只凭映射判可见性的前提"]),
  ("violet", "持久化是异步的", ["<code>save_run</code> 用 create_task，句柄不留引用", "进程退出时未完成会静默丢失", "所以 storage 需要批量写队列兜底"]),
]

html = G.page("Hive 一次运行的交互时序",
              "从一条用户消息到 SSE 回流：接入 → 装配 → 模型 → 工具 → 收敛，五段相位",
              "\n".join(o), cards,
              "hive_framework_pilot.md 配套图 3/3 · 时序按源码调用关系还原，非抓包",
              w=1240, h=940)
open("03_sequence.html", "w", encoding="utf-8").write(html)
print("ok", len(html))
