# -*- coding: utf-8 -*-
import gen_common as G
o = []

def chip(x, y, w, h, text, kind="gen", fs=9):
    fill, stroke = G.THEME[kind]
    return ('        <rect x="%s" y="%s" width="%s" height="%s" rx="4" fill="#0f172a"/>\n'
            '        <rect x="%s" y="%s" width="%s" height="%s" rx="4" fill="%s" stroke="%s" stroke-width="1.2"/>\n'
            '        <text x="%s" y="%s" fill="#fff" font-size="%s" text-anchor="middle">%s</text>'
            % (x, y, w, h, x, y, w, h, fill, stroke, x + w / 2.0, y + h / 2.0 + 3, fs, text))

def label(x, y, t, color="#94a3b8", fs=9, anchor="start"):
    return '        <text x="%s" y="%s" fill="%s" font-size="%s" text-anchor="%s">%s</text>' % (x, y, color, fs, anchor, t)

# ================= Panel A : turn loop =================
o.append(G.boundary(40, 40, 1160, 360, "A · agent_loop 单轮循环  §4  (_run_turn_loop 3938-6124)"))
o.append(G.box(60, 80, 150, 58, "bus", "turn 开始", ["inject_event / 新消息"], fs=10))
o.append(G.box(240, 80, 180, 58, "bus", "预算 / 压缩", ["180k 窗口 · 8k+40% 缓冲"], fs=10))
o.append(G.box(450, 80, 160, 58, "bus", "LLM 调用", ["流式 · 4 条重试通道"], fs=10))
o.append(G.box(640, 80, 175, 58, "back", "有 tool_calls ?", ["解析 finish_reason"], fs=10))
o.append(G.box(950, 80, 180, 58, "back", "交付结果 · 结束", ["TURN_DONE 收尾"], fs=10))

o.append(G.box(640, 200, 175, 58, "bus", "执行工具", ["并行 · 逐个归一化"], fs=10))
o.append(G.box(400, 200, 180, 58, "bus", "结果归一化 / 外溢", ["30k 以上写盘 (§17)"], fs=10))
o.append(G.box(200, 200, 180, 58, "cloud", "PARKED", ["写 _park_reason (3855/3867)"], fs=10))
o.append(G.box(200, 310, 180, 50, "back", "resume", ["inject_event 唤醒"], fs=10))

o.append(G.arrow(210, 109, 238, 109, "#fb923c", marker="arrowhead"))
o.append(G.arrow(420, 109, 448, 109, "#fb923c", marker="arrowhead"))
o.append(G.arrow(610, 109, 638, 109, "#fb923c", marker="arrowhead"))
o.append(G.arrow(815, 109, 948, 109, "#34d399", marker="arrowEmer", label="no", lx=880, ly=103))
o.append(G.arrow(727, 138, 727, 198, "#fb923c", marker="arrowhead", label="yes", lx=748, ly=172))
o.append(G.arrow(638, 229, 582, 229, "#fb923c", marker="arrowhead"))
o.append(G.path("M 490 198 L 490 140", "#fb923c", marker="arrowhead"))
o.append(G.path("M 660 138 L 660 170 L 290 170 L 290 198", "#fbbf24", marker="arrowAmber"))
o.append(G.plate(430, 166, "ask_user / credentials / colony 建议", "#fbbf24", 8))
o.append(G.arrow(290, 258, 290, 308, "#34d399", marker="arrowEmer"))
o.append(G.path("M 200 335 L 135 335 L 135 140", "#34d399", marker="arrowEmer"))
o.append(label(146, 250, "下一轮", "#34d399", 8))
o.append(label(60, 388, "循环体每轮都重新读 _activity；_park_reason 只在 _await_user_input 内写，全仓只有两个写点。", "#64748b", 8))

# ================= Panel B : ParkReason =================
o.append(G.boundary(40, 430, 1160, 280, "B · ParkReason 11 值 · 三个视图与 activity 映射  §4  (agent_loop/reminders.py:113)"))

groups = [
    (60, 320, "健康：按设计停下 (7)", [
        ("ASK_USER", "ask_user 提问待答"),
        ("CREDENTIAL_FORM", "凭据表单待填"),
        ("COLONY_SUGGESTION", "待用户确认建群"),
        ("TURN_DONE", "本轮干净结束"),
        ("AWAITING_QUEEN", "worker 升级等女王"),
        ("USER_STOPPED", "用户点了 Stop"),
        ("COLD_INTERRUPTED", "运行时死亡后重载"),
    ], "back"),
    (395, 280, "异常：失败导致滞留 (3)", [
        ("LLM_ERROR", "LLM 调用失败"),
        ("EMPTY_RESPONSES", "连续空响应"),
        ("DOOM_LOOP", "工具死循环被拦"),
    ], "sec"),
    (690, 230, "非 park 的 INTERRUPTED (3)", [
        ("STREAM_STALL", "TTFT 看门狗触发"),
        ("CRASHED", "execute() 异常退出"),
        ("STALE", "超过无事件窗口"),
    ], "cloud"),
]
for gx, gw, title, items, kind in groups:
    fill, stroke = G.THEME[kind]
    o.append('        <rect x="%s" y="455" width="%s" height="26" rx="4" fill="%s" stroke="%s" stroke-width="1"/>' % (gx, gw, fill, stroke))
    o.append(label(gx + 8, 473, title, "#fff", 9))
    for i, (name, desc) in enumerate(items):
        y = 495 + i * 27
        o.append(chip(gx, y, 132, 20, name, kind, fs=8))
        o.append(label(gx + 140, y + 14, desc, "#94a3b8", 7.5))

# view folding column
vx = 935
o.append('        <rect x="%s" y="455" width="245" height="26" rx="4" fill="rgba(30,41,59,0.6)" stroke="#94a3b8" stroke-width="1"/>' % vx)
o.append(label(vx + 8, 473, "视图折叠（调用方真正分支的三条）", "#fff", 8.5))
views = [
    ("is_external_wait", "ASK_USER / CREDENTIAL_FORM /", "COLONY_SUGGESTION / AWAITING_QUEEN", "idle_nudge 不催，确实在等别人"),
    ("is_silent_park", "TURN_DONE / USER_STOPPED /", "COLD_INTERRUPTED", "不自动续，等真消息"),
    ("is_broken", "LLM_ERROR / EMPTY_RESPONSES /", "DOOM_LOOP", "滞留，值得更快恢复"),
]
for i, (name, l1, l2, note) in enumerate(views):
    y = 495 + i * 54
    o.append(label(vx, y + 8, name, "#7dd3fc", 8.5))
    o.append(label(vx, y + 20, l1, "#94a3b8", 7))
    o.append(label(vx, y + 31, l2, "#94a3b8", 7))
    o.append(label(vx, y + 41, note, "#475569", 6.5))
o.append(label(vx, 662, "activity: 6 种 → AWAITING_USER", "#34d399", 8))
o.append(label(vx, 676, "其余 5 种 → INTERRUPTED", "#fb7185", 8))

o.append(label(60, 702, "activity 的映射写在 ParkReason.activity 里（reminders.py:180 起），是 park 变成顶层状态的唯一权威处。", "#64748b", 8))

# ================= Panel C : object lifecycles =================
o.append(G.boundary(40, 730, 1160, 330, "C · 三条对象生命周期  §23 §20 §15"))

def chain(y, name, note):
    o.append(label(56, y + 24, name, "#7dd3fc", 9))
    o.append(label(56, y + 36, note, "#475569", 6.5))

chain(760, "Session", "内存态由 SessionManager 持有")
sess = [("created", "gen"), ("live", "back"), ("locked", "cloud"), ("archived", "db")]
for i, (t, k) in enumerate(sess):
    o.append(chip(190 + i * 140, 760, 118, 34, t, k, fs=9))
    if i:
        o.append(G.arrow(190 + i * 140 - 22, 777, 190 + i * 140 - 3, 777, "#64748b"))
o.append(chip(770, 760, 150, 34, "cold_interrupted", "sec", fs=8))
o.append(G.path("M 845 794 L 845 818 L 389 818 L 389 797", "#fb7185", dash="4,3", marker="arrowRose"))
o.append(label(620, 833, "重启后重载，park 回 live 并置 _park_reason=COLD_INTERRUPTED", "#fb7185", 7, "middle"))
o.append(label(845, 752, "运行时死亡", "#fb7185", 7, "middle"))

chain(870, "Worker", "orchestrator/node_worker.py:39")
for t, k, x in [("pending", "gen", 190), ("running", "back", 330)]:
    o.append(chip(x, 870, 118, 34, t, k, fs=9))
o.append(G.arrow(310, 887, 328, 887, "#64748b"))
o.append(chip(470, 846, 118, 32, "completed", "back", fs=9))
o.append(chip(470, 898, 118, 32, "failed", "sec", fs=9))
o.append(G.arrow(448, 878, 466, 865, "#64748b"))
o.append(G.arrow(448, 896, 466, 911, "#64748b"))
o.append(label(600, 858, "分支互斥，不是先后", "#94a3b8", 7.5))
o.append(label(600, 870, "failed 不自动重试", "#94a3b8", 7.5))
o.append(label(600, 882, "重试在 AgentLoop 节点内建", "#94a3b8", 7.5))

chain(970, "Task", "tasks 五态 · 30 分钟闲置阈值")
for t, k in [("pending", "gen"), ("in_progress", "back"), ("completed", "back"), ("archived", "db")]:
    i = ["pending", "in_progress", "completed", "archived"].index(t)
    o.append(chip(190 + i * 140, 970, 118, 34, t, k, fs=8.5))
    if i:
        o.append(G.arrow(190 + i * 140 - 22, 987, 190 + i * 140 - 3, 987, "#64748b"))
o.append(chip(470, 1022, 118, 32, "abandoned", "sec", fs=8.5))
o.append(G.path("M 389 1004 L 389 1038 L 466 1038", "#64748b", marker="arrowhead"))
o.append(label(600, 1034, "pending / in_progress 都可放弃", "#94a3b8", 7.5))
o.append(label(600, 1046, "claim 返回五种判别结果，不是布尔", "#94a3b8", 7.5))

cards = [
  ("orange", "三个状态源的优先级", ["<code>_activity</code> 是顶层权威（3 态）", "<code>_park_reason</code> 只在 park 时存在（11 值）", "<code>InterruptCause</code> 只解释非 park 的中断", "三者不可互相推导，读状态必须按这个顺序"]),
  ("cyan", "两个写点，一个读点群", ["<code>_park_reason</code> 只有 3855 / 3867 两处写", "读点 998 / 1021 / 1183 决定唤醒与催办", "写点全在 <code>_await_user_input</code> 内", "新增写点等于新增一种停放语义，需同步三个视图"]),
  ("emerald", "互斥终态不可串成一条线", ["Worker: <code>completed</code> 与 <code>failed</code> 平行分支", "Task: <code>archived</code> 与 <code>abandoned</code> 各自出口", "Session: <code>locked</code> 之后不再接收新对话", "worker 的 AWAITING_QUEEN 是设计内等待，不是故障"]),
]

html = G.page("Hive 生命周期与状态机",
              "agent_loop 单轮循环 · ParkReason 11 值三视图 · Session / Worker / Task 三条对象生命周期",
              "\n".join(o), cards,
              "hive_framework_pilot.md 配套图 2/3 · 状态名逐条取自源码，无推断",
              w=1240, h=1080)
open("02_lifecycle.html", "w", encoding="utf-8").write(html)
print("ok", len(html))
