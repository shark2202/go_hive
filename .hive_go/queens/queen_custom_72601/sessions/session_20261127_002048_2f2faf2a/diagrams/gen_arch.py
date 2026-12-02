# -*- coding: utf-8 -*-
import gen_common as G
o = []

# ---------- arrows (behind) ----------
o.append(G.arrow(180, 96, 246, 138, "#22d3ee", marker="arrowCyan"))
o.append(G.plate(196, 122, "HTTP / SSE", "#22d3ee", 8))
o.append(G.arrow(480, 96, 352, 138, "#22d3ee", marker="arrowCyan"))
o.append(G.plate(452, 122, "desktop_auth", "#22d3ee", 8))
o.append(G.arrow(790, 96, 726, 138, "#22d3ee", marker="arrowCyan"))
o.append(G.plate(794, 122, "argv", "#22d3ee", 8))
o.append(G.arrow(470, 174, 442, 174, "#34d399", marker="arrowEmer"))
o.append(G.plate(456, 166, "注册", "#34d399", 7.5))
o.append(G.arrow(240, 212, 162, 267, "#34d399", marker="arrowEmer"))
o.append(G.plate(186, 240, "create execution", "#34d399", 7.5))
o.append(G.arrow(155, 341, 155, 403, "#fb923c", marker="arrowhead"))
o.append(G.plate(200, 374, "run_turn", "#fb923c", 7.5))
o.append(G.path("M 516 341 L 516 372 L 330 372 L 330 401", "#fb923c", marker="arrowhead"))
o.append(G.plate(430, 356, "GraphExecutor", "#fb923c", 7.5))
o.append(G.arrow(360, 441, 372, 441, "#fb923c", marker="arrowhead"))
o.append(G.path("M 300 477 L 300 500 L 744 500 L 744 479", "#fb923c", marker="arrowhead"))
o.append(G.plate(520, 490, "chat / stream", "#fb923c", 7.5))
o.append(G.path("M 110 477 L 110 536", "#a78bfa", marker="arrowhead"))
o.append(G.plate(152, 508, "run / message", "#a78bfa", 7.5))
o.append(G.arrow(864, 441, 970, 441, "#fbbf24", marker="arrowAmber"))
o.append(G.plate(916, 433, "HTTPS", "#fbbf24", 7.5))
o.append(G.path("M 136 743 L 136 782 L 1080 782 L 1080 757", "#fb7185", dash="5,4", marker="arrowRose"))
o.append(G.plate(600, 776, "OAuth 授权码流程 / keychain 读取", "#fb7185", 8))

# ---------- entry ----------
o.append(G.box(40, 40, 280, 56, "front", "浏览器前端", ["React + TypeScript · core/frontend"], fs=11))
o.append(G.box(340, 40, 280, 56, "front", "桌面端", ["Electron 外壳 · 共享同一 HTTP 服务"], fs=11))
o.append(G.box(640, 40, 300, 56, "gen", "CLI / 终端", ["hive 命令 · 直接进程内装配"], fs=11))

# ---------- A 接入层 ----------
o.append(G.boundary(40, 112, 880, 113, "接入层  §23 §21"))
o.append(G.box(60, 138, 380, 72, "front", "server", ["aiohttp · 24 路由文件 · 212 端点", "5 个中间件 · 3 条 SSE 通道 · 26,985 行"], tag="端口由配置决定"))
o.append(G.box(470, 138, 380, 72, "front", "loader", ["ToolRegistry · 工具注册与准入闸门", "AgentLoader · 复用本机 CLI 凭据", "8,878 行"]))

# ---------- B 编排 ----------
o.append(G.boundary(40, 243, 880, 118, "编排与调度  §20 §19 §18 §15 §12"))
o.append(G.box(60, 269, 190, 72, "back", "host", ["StreamRuntime · EventBus", "colony_runtime · worker", "13,272 行"]))
o.append(G.box(262, 269, 160, 72, "back", "agents", ["soul 版本化 · 反思", "提示词占 42%", "6,993 行"]))
o.append(G.box(434, 269, 165, 72, "back", "orchestrator", ["图执行器", "仅 event_loop 一种节点", "5,751 行"]))
o.append(G.box(611, 269, 140, 72, "back", "tasks", ["五态任务机", "催办子系统", "3,121 行"]))
o.append(G.box(763, 269, 150, 72, "back", "sentinel", ["告警 · 介入", "Slack / Telegram", "2,090 行"]))

# ---------- C 引擎核 ----------
o.append(G.boundary(40, 379, 880, 115, "执行引擎核  §4 §16 §17"))
o.append(G.box(60, 405, 300, 72, "bus", "agent_loop", ["_run_turn_loop · LoopActivity 3 态", "ParkReason 11 种 · 三层降级", "17,616 行（最大单体）"]))
o.append(G.box(372, 405, 240, 72, "bus", "tools", ["工具实现与元数据", "ToolTierState 分层引擎", "7,213 行"]))
o.append(G.box(624, 405, 240, 72, "bus", "llm", ["LiteLLMProvider · 4 条重试通道", "key_pool 横向漂移", "6,146 行"]))

# ---------- D 状态 ----------
o.append(G.boundary(40, 512, 880, 115, "状态与持久化  §13 §3 §7 §14 §10 §8"))
o.append(G.box(56, 538, 145, 72, "db", "storage", ["ConcurrentStorage", "asyncio.Lock per key", "2,279"]))
o.append(G.box(209, 538, 125, 72, "db", "tracker", ["DecisionTracker", "run→decision", "1,368"]))
o.append(G.box(342, 538, 135, 72, "db", "schemas", ["跨包 Pydantic", "Run / Event / Session", "1,281"]))
o.append(G.box(485, 538, 125, 72, "db", "skills", ["六级作用域", "信任门控", "5,004"]))
o.append(G.box(618, 538, 140, 72, "db", "maintenance", ["保留与清理", "迁移 v2 / v3", "1,834"]))
o.append(G.box(766, 538, 125, 72, "db", "global_db", ["鉴权 · quote_ident", "713"]))

# ---------- E 外设 ----------
o.append(G.boundary(40, 645, 880, 117, "能力与外设  §22 §1 §5 §9 §11 §6"))
o.append(G.box(56, 671, 160, 72, "sec", "credentials", ["CredentialStore 门面", "Fernet 加密 · 三段刷新", "7,922 行"]))
o.append(G.box(224, 671, 110, 72, "gen", "utils", ["atomic_write", "TaskRegistry", "179"]))
o.append(G.box(342, 671, 145, 72, "gen", "observability", ["ContextVar trace", "日志证据链", "432"]))
o.append(G.box(495, 671, 120, 72, "gen", "pipeline", ["中间件链", "787"]))
o.append(G.box(623, 671, 120, 72, "gen", "testing", ["判官 · 审批流", "1,677"]))
o.append(G.box(751, 671, 125, 72, "gen", "debugger", ["CLI 壳", "98"]))

# ---------- external ----------
o.append(G.box(970, 395, 225, 110, "cloud", "LLM 厂商", ["Anthropic / OpenAI", "OpenRouter / MiniMax / Kimi", "含 Claude Code 伪装通道"], tag="外部网络", fs=12))
o.append(G.box(970, 645, 225, 110, "sec", "OAuth / 本地凭据库", ["系统 keychain", "~/.hive 下的授权码 token", "Claude Code / Codex / Kimi"], tag="无网络亦可读", fs=12))

# ---------- legend ----------
ly = 790
o.append('        <text x="40" y="%d" fill="#fff" font-size="10" font-weight="600">Legend</text>' % ly)
items = [("front", "接入层"), ("back", "编排与调度"), ("bus", "执行引擎核"),
         ("db", "状态与持久化"), ("gen", "能力与外设"), ("sec", "安全 / 凭据"), ("cloud", "外部服务")]
x = 40
for kind, label in items:
    fill, stroke = G.THEME[kind]
    o.append('        <rect x="%d" y="%d" width="14" height="9" rx="2" fill="%s" stroke="%s" stroke-width="1"/>' % (x, ly + 10, fill, stroke))
    o.append('        <text x="%d" y="%d" fill="#94a3b8" font-size="8">%s</text>' % (x + 19, ly + 18, label))
    x += 78
o.append('        <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#64748b" stroke-width="1.4" marker-end="url(#arrowhead)"/>' % (x + 6, ly + 14, x + 46, ly + 14))
o.append('        <text x="%d" y="%d" fill="#94a3b8" font-size="8">运行时依赖</text>' % (x + 52, ly + 18))
o.append('        <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#fb7185" stroke-width="1.4" stroke-dasharray="5,4" marker-end="url(#arrowRose)"/>' % (x + 130, ly + 14, x + 170, ly + 14))
o.append('        <text x="%d" y="%d" fill="#94a3b8" font-size="8">授权 / 凭据流</text>' % (x + 176, ly + 18))
o.append('        <text x="40" y="%d" fill="#475569" font-size="7.5">虚线框是同层边界，不是进程边界；真正的进程切分见下方卡片第三条。</text>' % (ly + 38))

cards = [
  ("cyan", "五个包吃掉 62.7% 的代码", ["<code>server</code> 26,985 · <code>agent_loop</code> 17,616", "<code>host</code> 13,272 · <code>loader</code> 8,878", "<code>credentials</code> 7,922", "其余 19 包合计 47,117 行"]),
  ("orange", "依赖方向是自下而上，有一处例外", ["底层：utils / schemas 被所有人用", "中层：storage 是横切状态底座", "上层：server 与 loader 把一切包成进程与 HTTP", "例外：<code>tools</code> 不反向依赖 <code>loader</code>，装配期注入"]),
  ("rose", "两个进程边界", ["HTTP 服务进程：server + host 运行时", "工具子进程：MCP 客户端拉起的 server", "凭据经 <code>credential_store</code> 解析后注入子进程 env", "事件总线只在主进程内，<b>不跨进程</b>"]),
]

html = G.page("Hive core/framework 包级架构",
              "24 个 Python 包 · 五层分层 · 生产源码 121,790 行 · 证据见 hive_framework_pilot.md §0.3",
              "\n".join(o), cards,
              "hive_framework_pilot.md 配套图 1/3 · 数据源 /Users/mac/hive/core/framework",
              w=1240, h=860)
open("01_architecture.html", "w", encoding="utf-8").write(html)
print("arch ok")
