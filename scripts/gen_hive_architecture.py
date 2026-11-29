#!/usr/bin/env python3
"""Generate the Hive architecture dossier (zh-CN HTML + JSON).

The page answers the question "Hive 是怎么设计和实现的" at the level between
the package atlas and the deep-dive pages:

  * one execution primitive: AgentLoop;
  * three roles: Queen, Worker, Colony (+ Sentinel as an opt-in supervisor);
  * four shared substrates: tracker, task plan, event bus, reminder hub;
  * long-term layers: memory, soul, skills;
  * quality/autonomy: judge, stall check, Sentinel, park/idle;
  * the Python reference map and the Go port map;
  * the design trade-offs and failure boundaries.

Source of truth: the Python reference under core/framework and the Go port
under go_hive/go-hive. The page is generated; edit this file, not the HTML.

Usage:
  uv run python go_hive/scripts/gen_hive_architecture.py
  uv run python go_hive/scripts/gen_hive_architecture.py --check
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "hive-architecture.html"
OUT_JSON = REPO / "go_hive" / "docs" / "hive-architecture.json"
README = REPO / "go_hive" / "README.md"

ESC = lambda value: html.escape(str(value), quote=True)


def code(value: str) -> str:
    return f"<code>{ESC(value)}</code>"


def pill(text: str, cls: str = "") -> str:
    return f'<span class="pill {cls}">{ESC(text)}</span>'


def table(headers: list[str], rows: list[list[str]], widths: list[str] | None = None) -> str:
    if widths:
        head = "".join(f'<th style="width:{widths[i]}">{h}</th>' for i, h in enumerate(headers))
    else:
        head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        '<div class="tablewrap"><table><thead><tr>'
        + head
        + "</tr></thead><tbody>"
        + body
        + "</tbody></table></div>"
    )


PRINCIPLES: list[dict[str, str]] = [
    {
        "name": "一个执行原语",
        "what": "AgentLoop 是唯一的执行状态机；Queen 是它，Worker 是它的克隆。",
        "why": "Worker 不需要第二套运行时。预算、工具执行、事件、持久化、提醒都在同一条 loop 语义里，行为可比较、可测试。",
    },
    {
        "name": "运行时组织，不预设图",
        "what": "Colony 不维护 DAG、边、节点或 data buffer；Queen 先做，发现需要并行才 spawn。",
        "why": "真实业务流程的形状常常在开工前未知。先画图会把组织僵化在一次猜测上；Hive 把拓扑留到运行时。",
    },
    {
        "name": "先打样，再系统化",
        "what": "execute first, then systematize：先跑通一条路径，再固化成 skill + playbook。",
        "why": "避免为了“平台化”先造抽象；只有被证明有效的路径才值得变成可复用程序。",
    },
    {
        "name": "状态在文件/数据库里",
        "what": "会话、计划、tracker、memory、soul、skills 都落盘；进程只持有执行中的临时状态。",
        "why": "可审计、可迁移、可跨语言复刻，也能在进程崩溃或长时间停车后恢复。",
    },
    {
        "name": "角色能力故意不对称",
        "what": "Queen 拥有对话、计划、记忆和人的回路；Worker 没有记忆、没有人设、没有 escalation。",
        "why": "Worker 要短命、可替换、失败快；需要判断和等人时交回 Queen，避免每个 worker 都变成一个小组织。",
    },
    {
        "name": "信号与账本分离",
        "what": "EventBus 是神经，Tracker 是账本；事件可以重放/丢弃，tracker 行是业务真相。",
        "why": "把实时通知和持久事实混在一起，故障恢复时就不知道信谁。",
    },
    {
        "name": "失败快、可恢复",
        "what": "Worker 有 grace iteration 和 report_to_parent；Queen 提问会 park 落盘；写盘走原子 rename。",
        "why": "长任务一定会遇到失败和等待；设计目标是“失败可见、状态可恢复”，不是“永不失败”。",
    },
    {
        "name": "双实现、行为对等",
        "what": "Python 1.0.15 是参考实现；Go 是移植，文件格式、prompt、错误文案尽量逐字一致。",
        "why": "同一棵 HIVE_HOME 应能被两边读取；`// Parity:` 测试把“像”变成可审计的映射。",
    },
]

ROLES: list[dict[str, str]] = [
    {
        "name": "Queen",
        "what": "有身份的主管，也是 colony 唯一对外对话面。",
        "owns": "对话、持久计划、tracker 读写、需要人拍板的问题、memory/soul、12 个生命周期工具。",
        "lacks": "不直接替 worker 执行所有任务；不把 colony 拓扑写死。",
        "anchor": "core/framework/agent_loop/agent_loop.py · agents/queen/queen_profiles.py · tools/queen_lifecycle_tools.py",
    },
    {
        "name": "Worker",
        "what": "Queen loop 的克隆，注入一个任务和 worker prompt。",
        "owns": "一个任务、一个工作区、一个 report_to_parent；可写 tracker 行、可加载 colony skills。",
        "lacks": "无记忆、无人设、无 escalation、不能派发自己的 worker；终止必须汇报 success/partial/failed。",
        "anchor": "core/framework/host/worker.py · agents/queen/worker_definition.py",
    },
    {
        "name": "Colony",
        "what": "一个目录 = 一个部署单位，也是一台“多 loop 组织”。",
        "owns": "共享 tracker.db、任务计划、event bus、reminder hub、skills、triggers、worker 绑定。",
        "lacks": "没有图、没有边、没有节点、没有 data buffer；worker 之间不直接通信。",
        "anchor": "core/framework/host/colony_runtime.py · colony_binding.py · tracker_db.py",
    },
]

SUBSTRATES: list[dict[str, str]] = [
    {
        "name": "Tracker",
        "truth": "什么做了、什么没做；一行一个工作单元。",
        "writer": "Worker 写行；Queen 用 SQL 验收/读取。",
        "failure": "缺 binding 时工具拒绝执行，不猜路径；避免两个 colony 写错账本。",
        "anchor": "core/framework/host/tracker_db.py · go_hive/go-hive/internal/tracker",
    },
    {
        "name": "Task plan",
        "truth": "接下来要做什么；持久任务表，跨 compaction 存活。",
        "writer": "Queen/agent 的任务工具；worker 有私有 task store。",
        "failure": "计划漂移要由 reminder 拉回；task 工具不是 tracker 的替代品。",
        "anchor": "core/framework/tasks · go_hive/go-hive/internal/tasks",
    },
    {
        "name": "EventBus",
        "truth": "发生了什么；实时信号、worker 报告、UI 流。",
        "writer": "AgentLoop/worker/colony 发布；handler、SSE、events.jsonl 消费。",
        "failure": "事件不是账本；丢失不能作为业务真相丢失的理由，tracker 仍要能查。",
        "anchor": "core/framework/host/event_bus.py · go_hive/go-hive/internal/eventbus",
    },
    {
        "name": "ReminderHub",
        "truth": "现在该把什么注意力拉回来；在生命周期点注入 source 的产出。",
        "writer": "各 reminder source 按角色/phase 注册；hub 合并成 system-reminder。",
        "failure": "结构注册不等于功能注入；需要真实链路测试，尤其是 worker/overseer。",
        "anchor": "core/framework/agent_loop/reminders.py · go_hive/go-hive/internal/agentloop/*reminder*",
    },
]

LIFECYCLE: list[dict[str, str]] = [
    {
        "step": "1. 接收",
        "what": "用户消息进入 session；冷会话从 parts/state 恢复，colony 会话绑定 colony。",
        "state": "session state、conversation parts、binding",
        "failure": "未知会话 404；colony_spawned 的 DM 会话被锁，必须新开。",
    },
    {
        "step": "2. 组装静态前缀",
        "what": "identity → soul → phase base prompt；soul 只在启用且非空时渲染。",
        "state": "queen profile、soul.json、phase",
        "failure": "soul 关闭/损坏读作空；identity 永远优先于 soul。",
    },
    {
        "step": "3. 注入提醒",
        "what": "ReminderHub 在当前 point 收集 source 产出；合并成一个 `<system-reminder>`。",
        "state": "tasks、memory manifest、skills catalog、worker/tracker snapshot",
        "failure": "单个 source 失败不应阻塞主对话；注入内容未变不重复。",
    },
    {
        "step": "4. 模型",
        "what": "LLM 读取 prompt + 工具 schema，返回文本或 tool calls。",
        "state": "Completion（内容、tool calls、usage）",
        "failure": "流卡住由 stream stall 看门狗处理；模型失败走 loop 的错误/停车路径。",
    },
    {
        "step": "5. 工具批",
        "what": "执行 tool calls，结果回填；工具预算、超时、沙箱边界在这里生效。",
        "state": "tool results、tracker 行、文件、浏览器状态",
        "failure": "工具错误作为结果回给模型；结构性失败要修，不可修要停。",
    },
    {
        "step": "6. 事件与落盘",
        "what": "发布事件；transcript、state、checkpoint、memory 反思按策略写盘。",
        "state": "events.jsonl、state.json、parts、memory log",
        "failure": "EventBus 不是账本；写盘失败必须暴露，不能静默假装成功。",
    },
    {
        "step": "7. 停车或继续",
        "what": "text-only 回合可 STOP；提问则 park；静默由 idle nudge；无人值守由 Sentinel。",
        "state": "park reason、idle state、Sentinel 决策",
        "failure": "park 要能等数天；没有 Sentinel 时，问题会一直等人。",
    },
]

LONGTERM: list[dict[str, str]] = [
    {
        "name": "Memory",
        "what": "跨会话的事实层：纯 `.md` 文件，按 global/colony/queen/worker 分作用域。",
        "how": "反思写入；recall 以 `<system-reminder>` 注入；index/wait/background 三模式；每作用域 200 文件、单文件 4 KB。",
        "boundary": "不是向量库；只有 global + 本 queen 自动召回；worker 不参与。",
        "anchor": "core/framework/agents/queen/queen_memory_v2.py · go_hive/go-hive/internal/memory",
    },
    {
        "name": "Soul",
        "what": "Queen 对自己的第一人称叙事，注入静态 system prompt 的 `<soul>`。",
        "how": "每天从聊天反思；默认 review，提案需批准；evidence 必须逐字来自读过的对话；有 history/rollback。",
        "boundary": "identity 在 soul 之前；soul 不能覆盖身份。Go-only sediment 会把 memory 结论写进 soul，绕过 review。",
        "anchor": "core/framework/agents/queen/soul.py · soul_reflection.py · go_hive/go-hive/internal/soul",
    },
    {
        "name": "Skills",
        "what": "打样后固化的方法：`SKILL.md` + 作用域发现 + 信任/覆写。",
        "how": "Queen 先做 pilot，再 `write_skill`；worker 可加载 colony skills；热重载。",
        "boundary": "skill 不是任务状态；tracker 才是断点，playbook 重跑靠 tracker 续跑。",
        "anchor": "core/framework/skills · go_hive/go-hive/internal/skills",
    },
]

QUALITY: list[dict[str, str]] = [
    {
        "name": "Judge",
        "what": "成功标准判定：ACCEPT / RETRY / ESCALATE。",
        "when": "worker/agent 输出后，按 judge cadence。",
        "failure": "judge 槽不可用时不能伪造通过；按配置/调用方策略降级。",
        "anchor": "core/framework/server/judge.py · internals/judge_pipeline.py",
    },
    {
        "name": "Stall check",
        "what": "抓“说了没做”：Queen 声称完成但实际没有工具/状态支持时提醒一次。",
        "when": "用户消息回合；每条用户消息最多一次。",
        "failure": "这是提醒，不是自动改状态；真正验收仍看 tracker/SQL。",
        "anchor": "core/framework/server/stall_check.py",
    },
    {
        "name": "Sentinel",
        "what": "colony 无人值守时的 supervisor：continue / needs_human / done。",
        "when": "park/idle 后，按 colony 开关和间隔。",
        "failure": "没有配置通道时只能停在本地；升级通道是另一条投递链。",
        "anchor": "core/framework/sentinel · go_hive/go-hive/internal/sentinel",
    },
    {
        "name": "Park / idle",
        "what": "提问即停车，状态落盘；静默时 idle nudge 推一下；流卡住时 stream stall 重跑同一 inner turn。",
        "when": "STOP / IDLE_TICK / STREAM_STALLED。",
        "failure": "park 是持久等待，不是 sleep；没有唤醒源就永远等人。",
        "anchor": "core/framework/agent_loop/idle_nudge.py · stream_stall.py",
    },
]

PY_MAP: list[tuple[str, str, str]] = [
    ("执行原语", "core/framework/agent_loop/agent_loop.py", "AgentLoop：模型/工具/压缩/park/judge/reminder 的接线中心"),
    ("提醒", "core/framework/agent_loop/reminders.py + *_reminder.py", "ReminderHub、ReminderSource、ReminderPoint；15 个 source 分散实现"),
    ("Queen", "core/framework/agents/queen/queen_profiles.py + queen_defaults/*.yaml", "13 份人设；profile 注入 system prompt"),
    ("Worker", "core/framework/host/worker.py + agents/queen/worker_definition.py", "ephemeral/persistent 两种模式；worker.json 运行时身份"),
    ("Colony", "core/framework/host/colony_runtime.py + colony_binding.py + tracker_db.py", "spawn clones；无图；不可变 binding；共享账本"),
    ("基底", "core/framework/host/event_bus.py + tasks/ + tracker/", "事件、任务、tracker；信号与账本分离"),
    ("Memory / Soul", "core/framework/agents/queen/queen_memory_v2.py + soul.py + soul_reflection.py", "文件记忆、召回、每日自我反思"),
    ("质量 / 服务", "core/framework/server/judge.py + stall_check.py + session_manager.py", "judge、stall、会话生命周期、HTTP/SSE"),
]

GO_MAP: list[tuple[str, str, str]] = [
    ("执行原语", "go_hive/go-hive/internal/agentloop", "AgentLoop/LoopConfig/park/reminder/judge 接线；Go 侧唯一执行原语"),
    ("Colony / Worker", "go_hive/go-hive/internal/colony", "ColonyRuntime、worker spawn、overseer、playbook、binding"),
    ("Memory / Soul", "go_hive/go-hive/internal/memory · internal/soul", "文件记忆、反思、召回、timeline；soul 反思/sediment"),
    ("事件", "go_hive/go-hive/internal/eventbus", "进程内 pub/sub；事件类型、持久化、handler 扇出"),
    ("账本 / 计划", "go_hive/go-hive/internal/tracker · internal/tasks", "SQLite tracker、任务表、工具"),
    ("服务 / CLI", "go_hive/go-hive/internal/server · cmd/hive", "HTTP/SSE、ChatRuntime、CLI、embedded UI"),
    ("LLM / 工具", "go_hive/go-hive/internal/llm · internal/tools", "provider 纯逻辑/传输、工具注册与执行"),
]

TRADEOFFS: list[dict[str, str]] = [
    {
        "choice": "不预设 DAG",
        "gain": "组织可以按真实流程生长；Queen 先打样，再决定 fan-out。",
        "cost": "协调是隐式的：没有静态边可检查，必须靠 tracker/任务/事件和真实 E2E。",
    },
    {
        "choice": "Worker 无记忆/无 escalation",
        "gain": "worker 短命、可替换、失败快；不会把错误人设/记忆扩散到所有执行单元。",
        "cost": "worker 没有跨任务连续性；上下文必须由 Queen 在任务里重新给。",
    },
    {
        "choice": "文件式 memory",
        "gain": "可读、可审计、可迁移、可跨语言复刻；不需要向量库。",
        "cost": "没有语义检索；陈旧/错误事实会占位，质量靠反思和 owner 审计。",
    },
    {
        "choice": "EventBus 只做信号",
        "gain": "解耦实时消费者；UI/worker/reminder 可以各自订阅。",
        "cost": "不能把事件当账本；业务真相必须落到 tracker/SQL。",
    },
    {
        "choice": "prompt + 工具驱动",
        "gain": "行为灵活，新增能力主要是加 prompt/工具，不是改状态机。",
        "cost": "行为依赖模型；结构测试不能代替真实模型 E2E。",
    },
    {
        "choice": "Python 参考 + Go 移植",
        "gain": "同一棵 HIVE_HOME 两边可读；行为有可审计的 parity 映射。",
        "cost": "Go 受纯 Go/离线/无 cgo 约束；某些 Python 语义要手写兼容助手。",
    },
]

FAILURES: list[dict[str, str]] = [
    ("Worker 失败", "Worker 有 grace iteration；即使预算耗尽，最后仍放开 report_to_parent/task_update/tracker_upsert 收尾。", "report 三态：success / partial / failed；Queen 不用猜。"),
    ("Queen 提问", "提问即 park，状态落盘，可等数天；用户回复后恢复。", "没有 Sentinel/唤醒源时，问题会一直等人。"),
    ("Colony 绑定缺失", "tracker 工具拒绝执行，要求显式 colony_id 或 tracker_db_path。", "绝不猜路径；避免写错账本。"),
    ("事件丢失", "事件不是账本；tracker/state 才是恢复依据。", "关键业务结果必须落行，不能只发事件。"),
    ("上下文压缩", "压缩会丢旧消息；memory 不参与摘要，压缩后 long reflection 尝试沉淀。", "反思失败时可能丢学习；需要 pending/retry 设计。"),
    ("Memory/Soul 漂移", "memory 有 owner guard/log/restore；soul 有 review/evidence/history。", "auto/sediment 会绕过人工 review；见 memory-and-soul 的故障分析。"),
    ("Go 行为漂移", "`// Parity:` 注解 + parity 门禁 + 双跑。", "结构注册通过不等于真实链路通过。"),
]

RELATED: list[tuple[str, str, str]] = [
    ("go_hive/docs/hive-core-designs.html", "核心机制调研", "Queen/Worker/Colony/Reminder/Memory/Judge 的代码锚点"),
    ("go_hive/docs/hive-package-atlas.html", "包结构与架构地图", "core/framework 的包、依赖、SCC"),
    ("go_hive/docs/package-parity-matrix.html", "源码包对照矩阵", "core/framework 包 → Go internal 包：对应物、接线、登记行为与判定"),
    ("go_hive/docs/memory-and-soul.html", "Memory & Soul", "记忆/召回/反思/soul 的深挖"),
    ("go_hive/docs/reminders-and-nudges.html", "Reminders & Nudges", "15 source、9 point、链路与矩阵"),
    ("go_hive/docs/event-bus.html", "Event Bus", "事件类型、发布管线、消费方"),
    ("go_hive/docs/loop-vocabulary.html", "术语表", "park/nudge/stall/Sentinel 的边界"),
    ("go_hive/docs/module-interfaces.html", "模块接口与不变量", "进程边界、存储契约"),
    ("go_hive/docs/support-matrix.md", "支持矩阵", "当前能力状态与未验证项"),
]

ANCHOR_CHECKS: list[tuple[Path, str, str]] = [
    (REPO / "core/framework/agent_loop/agent_loop.py", "class AgentLoop", "Python AgentLoop"),
    (REPO / "core/framework/agent_loop/reminders.py", "class ReminderHub", "Python ReminderHub"),
    (REPO / "core/framework/host/colony_runtime.py", "There are no graphs, no edges, no nodes, no data buffers.", "Colony no-graph invariant"),
    (REPO / "core/framework/host/colony_runtime.py", "class ColonyRuntime", "Python ColonyRuntime"),
    (REPO / "core/framework/tools/queen_lifecycle_tools.py", 'name="run_worker"', "Queen run_worker tool"),
    (REPO / "go_hive/go-hive/internal/agentloop/loop.go", "type AgentLoop struct", "Go AgentLoop"),
    (REPO / "go_hive/go-hive/internal/colony/runtime.go", "type ColonyRuntime struct", "Go ColonyRuntime"),
    (REPO / "go_hive/go-hive/internal/memory/memory.go", "MaxFiles         = 200", "Go memory file cap"),
    (REPO / "go_hive/go-hive/internal/soul/store.go", "func Save(", "Go soul Save"),
    (README, "docs/hive-architecture.html", "README 文档索引"),
]

DIAGRAM = """Colony（一个目录 = 一个部署单位）
  Queen（1 个持久 AgentLoop）
    ├─ 对话 / 计划 / tracker / memory / soul
    ├─ run_worker ──────────────►  Worker clones（N 个短命 loop）
    │                                ├─ 一个任务、无记忆、无 escalation
    │                                ├─ tracker_upsert（写行）
    │                                └─ report_to_parent(success|partial|failed)
    └─ [WORKER_REPORT] ◄──────── event bus
  共享基底：tracker.db · task plan · event bus · reminder hub
  长期层：memory（事实）· soul（自我）· skills（方法）
  质量/自治：judge · stall check · Sentinel · park/idle"""

TURN_DIAGRAM = """用户消息
  → Session / ChatRuntime（恢复 state、parts、colony binding）
  → Queen AgentLoop
  → 静态前缀：identity → soul → phase prompt
  → ReminderHub：在当前 point 注入 source 产出
  → LLM
  → tool calls（file / terminal / browser / tracker / run_worker …）
  → EventBus + transcript/state 落盘
  → STOP / park / IDLE_TICK / STREAM_STALLED
  → 人回复 / Sentinel / worker report → resume"""


def git_head() -> str:
    try:
        return (
            subprocess.run(
                ["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.strip()
            or "unknown"
        )
    except Exception:
        return "unknown"


def now_cst() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M") + " CST"


def build_data() -> dict[str, Any]:
    return {
        "schema": "hive-architecture/1",
        "generated_at": now_cst(),
        "baseline": git_head(),
        "scope": "Python Hive 1.0.15 参考实现 + go_hive 纯 Go 移植",
        "counts": {
            "primitives": 1,
            "roles": len(ROLES),
            "substrates": len(SUBSTRATES),
            "longterm": len(LONGTERM),
            "quality": len(QUALITY),
            "principles": len(PRINCIPLES),
            "lifecycle": len(LIFECYCLE),
            "anchors": len(ANCHOR_CHECKS),
        },
        "principles": PRINCIPLES,
        "roles": ROLES,
        "substrates": SUBSTRATES,
        "lifecycle": LIFECYCLE,
        "longterm": LONGTERM,
        "quality": QUALITY,
        "python_map": [{"layer": a, "path": b, "note": c} for a, b, c in PY_MAP],
        "go_map": [{"layer": a, "path": b, "note": c} for a, b, c in GO_MAP],
        "tradeoffs": TRADEOFFS,
        "failures": [{"name": a, "mechanism": b, "boundary": c} for a, b, c in FAILURES],
        "related": [{"path": a, "label": b, "note": c} for a, b, c in RELATED],
    }


def build_html(data: dict[str, Any]) -> str:
    d = data["counts"]

    principle_rows = [
        [f"<b>{i}</b>", f"<b>{ESC(row['name'])}</b>", ESC(row["what"]), ESC(row["why"])]
        for i, row in enumerate(data["principles"], 1)
    ]
    role_rows = [
        [f"<b>{ESC(row['name'])}</b>", ESC(row["what"]), ESC(row["owns"]), ESC(row["lacks"]), code(row["anchor"])]
        for row in data["roles"]
    ]
    substrate_rows = [
        [f"<b>{ESC(row['name'])}</b>", ESC(row["truth"]), ESC(row["writer"]), ESC(row["failure"]), code(row["anchor"])]
        for row in data["substrates"]
    ]
    lifecycle_rows = [
        [f"<b>{ESC(row['step'])}</b>", ESC(row["what"]), ESC(row["state"]), ESC(row["failure"])]
        for row in data["lifecycle"]
    ]
    longterm_rows = [
        [f"<b>{ESC(row['name'])}</b>", ESC(row["what"]), ESC(row["how"]), ESC(row["boundary"]), code(row["anchor"])]
        for row in data["longterm"]
    ]
    quality_rows = [
        [f"<b>{ESC(row['name'])}</b>", ESC(row["what"]), ESC(row["when"]), ESC(row["failure"]), code(row["anchor"])]
        for row in data["quality"]
    ]
    py_rows = [
        [f"<b>{ESC(row['layer'])}</b>", code(row["path"]), ESC(row["note"])]
        for row in data["python_map"]
    ]
    go_rows = [
        [f"<b>{ESC(row['layer'])}</b>", code(row["path"]), ESC(row["note"])]
        for row in data["go_map"]
    ]
    tradeoff_rows = [
        [f"<b>{ESC(row['choice'])}</b>", ESC(row["gain"]), ESC(row["cost"])]
        for row in data["tradeoffs"]
    ]
    failure_rows = [
        [f"<b>{ESC(row['name'])}</b>", ESC(row["mechanism"]), ESC(row["boundary"])]
        for row in data["failures"]
    ]
    related_rows = [
        [f'<a href="{ESC(row["path"].split("/")[-1])}">{ESC(row["label"])}</a>', code(row["path"]), ESC(row["note"])]
        for row in data["related"]
    ]

    style = """
:root{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}
*{box-sizing:border-box} body{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1280px;margin:0 auto;padding:44px 26px 80px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:30px;line-height:1.25;margin:10px 0 10px;letter-spacing:-.02em} h1 span{color:var(--accent)}
.lede{color:var(--muted);max-width:1100px;font-size:15px} .meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px} .meta b{color:var(--text)}
section{margin:38px 0} h2{font-size:22px;margin:0 0 8px} h2 .num{color:var(--accent);font-size:14px;margin-right:8px} h3{font-size:15.5px;margin:22px 0 8px;color:#cfdae6}
p{color:#c6d2df;margin:8px 0} .sub{color:var(--muted);font-size:12.5px}
.grid{display:grid;gap:12px} .g5{grid-template-columns:repeat(5,minmax(0,1fr))} .g2{grid-template-columns:repeat(2,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:1000px){.g5{grid-template-columns:repeat(2,minmax(0,1fr))}} @media(max-width:560px){.g5{grid-template-columns:1fr}.g2{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0} .card .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700} .card .v{font-size:20px;font-weight:800;margin-top:5px;letter-spacing:-.01em} .card .d{color:var(--muted);font-size:12px;margin-top:5px}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed} th,td{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word} th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1} tr:hover td{background:#121a25} tr:last-child td{border-bottom:0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}
pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2;max-width:100%}
.pill{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal} .pill.ok{color:var(--ok);border-color:#1d3b26;background:#0f1a13} .pill.warn{color:var(--warn);border-color:#3d3013;background:#1a150a} .pill.bad{color:var(--bad);border-color:#3d1d1d;background:#1a0f0f} .pill.info{color:var(--accent2);border-color:#17324d;background:#0d1622}
.callout{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4;overflow-wrap:anywhere} .callout.bad{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7} .callout.info{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}
.toc{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px} .toc a{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)} .toc a:hover{color:var(--text);text-decoration:none}
ul,ol{margin:7px 0 7px 20px;padding:0} li{margin:4px 0;color:#c6d2df} footer{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}
figure.diagram{background:var(--code);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;margin:16px 0;max-width:100%}
figure.diagram figcaption{color:var(--muted);font-size:12px;margin-top:8px}
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}}
@media(max-width:760px){.tablewrap table{min-width:980px}}
@media(max-width:560px){.toc a{padding:8px 12px;font-size:13px;min-height:44px;display:inline-flex;align-items:center}}
"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hive 设计与实现 · 一个原语、三个角色、四块基底</title>
<style>{style}</style></head><body><div class="wrap">
<header><div class="eyebrow">Hive · Architecture Dossier</div><h1>Hive 设计与实现：<span>一个原语 · 三个角色 · 四块基底</span></h1>
<p class="lede">Hive 不是 DAG/工作流引擎，也不是“很多 agent 的聊天群”。它只有一个执行原语 <b>AgentLoop</b>；Queen 是它，Worker 是它的克隆，Colony 是这些 loop 的部署单位。本文从设计原则、角色、一次 turn、共享基底、长期层，到 Python 参考实现与 Go 移植，给出一张可落盘的架构地图。</p>
<div class="meta"><span>生成：<b>{ESC(data['generated_at'])}</b></span><span>基线：<b>{ESC(data['baseline'])}</b></span><span>范围：<b>{ESC(data['scope'])}</b></span><span>产物：<b>HTML + JSON</b></span></div>
<div class="toc"><a href="#s00">总览</a><a href="#s01">设计原则</a><a href="#s02">角色</a><a href="#s03">一次 turn</a><a href="#s04">共享基底</a><a href="#s05">Memory / Soul / Skills</a><a href="#s06">质量与自治</a><a href="#s07">Python 实现</a><a href="#s08">Go 移植</a><a href="#s09">tradeoff</a><a href="#s10">故障边界</a><a href="#s11">证据与维护</a></div></header>

<section id="s00"><h2><span class="num">00</span>总览：一根脊椎</h2>
<div class="grid g5">
<div class="card"><div class="k">执行原语</div><div class="v">{d['primitives']}</div><div class="d">AgentLoop：Queen 与 Worker 共用</div></div>
<div class="card"><div class="k">角色</div><div class="v">{d['roles']}</div><div class="d">Queen / Worker / Colony</div></div>
<div class="card"><div class="k">共享基底</div><div class="v">{d['substrates']}</div><div class="d">Tracker / Tasks / EventBus / ReminderHub</div></div>
<div class="card"><div class="k">长期层</div><div class="v">{d['longterm']}</div><div class="d">Memory / Soul / Skills</div></div>
<div class="card"><div class="k">质量/自治</div><div class="v">{d['quality']}</div><div class="d">Judge / Stall / Sentinel / Park</div></div>
</div>
<div class="callout info"><b>先记住一句话：</b>Hive 的设计是“一个原语，多个设置”。Queen 不是另一种程序，Worker 也不是另一种程序；它们是同一个 loop 在不同 prompt、工具子集、预算和组织位置下的实例。Colony 不画图，它提供一个目录和四块共享基底，让 loop 在运行时生长。</div>
<figure class="diagram"><pre>{ESC(DIAGRAM)}</pre><figcaption>组织图：Queen 持有对话与判断；Worker 是可替换的执行单元；Colony 是目录 + 共享基底；Memory/Soul 只属于 Queen。</figcaption></figure>
</section>

<section id="s01"><h2><span class="num">01</span>设计原则：为什么长这样</h2>
<p class="sub">这八条不是口号，而是代码里能观察到的约束。它们也解释了为什么 Hive 没有 workflow DSL、没有 worker 间消息总线、没有向量数据库。</p>
{table(["#", "原则", "是什么", "为什么"], principle_rows, ["4%", "16%", "34%", "46%"])}
<div class="callout"><b>非目标：</b>不是通用 BPMN/DAG 引擎；不是“全自动无人组织”；不是用向量库替代可读文件；不是为了跨平台而引入 cgo。把这些非目标记住，很多“为什么没有 X”就有答案。</div>
</section>

<section id="s02"><h2><span class="num">02</span>三个角色：Queen / Worker / Colony</h2>
<p class="sub">角色不是三个进程，而是同一个 loop 的三种组织位置。Queen 是持久的主管，Worker 是短命的克隆，Colony 是容纳它们的目录与共享基底。</p>
{table(["角色", "是什么", "拥有什么", "故意没有什么", "代码锚点"], role_rows, ["10%", "24%", "26%", "24%", "16%"])}
<div class="callout info"><b>关键不对称：</b>Queen 拥有“人的回路”（提问、park、Sentinel、memory/soul）；Worker 故意没有这些。Worker 的终止动作是 `report_to_parent`，不是继续扩展组织。Fan-out 属于 Queen，不属于 Worker。</div>
</section>

<section id="s03"><h2><span class="num">03</span>一次 turn 是怎么走的</h2>
<p class="sub">同一个 AgentLoop，在 Queen 和 Worker 上走同一条主链；差别在 prompt、工具子集、预算和“停车后谁来接”。</p>
<figure class="diagram"><pre>{ESC(TURN_DIAGRAM)}</pre><figcaption>主链：输入 → 静态前缀 → 提醒注入 → 模型 → 工具 → 事件/落盘 → 停车或继续。</figcaption></figure>
{table(["步骤", "发生什么", "写到哪里", "失败边界"], lifecycle_rows, ["13%", "39%", "24%", "24%"])}
<div class="callout"><b>注意：</b>EventBus 发布成功不等于业务成功；真正的验收在 tracker/SQL。一次 turn 的“完成”是状态机事件，不是模型说“done”。</div>
</section>

<section id="s04"><h2><span class="num">04</span>四块共享基底：神经、账本、意图、注意力</h2>
<p class="sub">Colony 里所有 loop 共享这四块，但它们回答的问题不同。把它们混在一起，是理解 Hive 最常见的错误。</p>
{table(["基底", "回答什么问题", "谁写 / 谁读", "失败边界", "代码锚点"], substrate_rows, ["10%", "24%", "24%", "28%", "14%"])}
<div class="callout bad"><b>不要把 EventBus 当账本：</b>事件是“发生了什么”的实时信号，可以重放、可以丢；tracker 行才是“什么做了、什么没做”的唯一真相。恢复时先查 tracker，再看事件。</div>
</section>

<section id="s05"><h2><span class="num">05</span>长期层：Memory / Soul / Skills</h2>
<p class="sub">这三层让 Queen 跨会话保持连续，但它们都不是模型权重：都是文件 + prompt 注入。Worker 完全不参与。</p>
{table(["层", "是什么", "怎么实现", "边界", "代码锚点"], longterm_rows, ["9%", "22%", "30%", "27%", "12%"])}
<div class="callout info"><b>一句话区分：</b>Memory 是“事实”，Soul 是“自我叙事”，Skills 是“方法”。Memory 可以被 owner 编辑/删除/恢复；Soul 默认 review，有 evidence 和 history；Skills 是打样后固化的程序性知识。</div>
<p class="sub">深挖：<a href="memory-and-soul.html">Memory &amp; Soul</a>（存储/召回/反思/故障） · <a href="skill-discovery.html">Skill Discovery</a>（扫描面）。</p>
</section>

<section id="s06"><h2><span class="num">06</span>质量与自治：Judge / Stall / Sentinel / Park</h2>
<p class="sub">这些机制不增加“智能”，它们负责在合适的时候说“不对”“还没做”“该找人了”。</p>
{table(["机制", "做什么", "何时", "失败边界", "代码锚点"], quality_rows, ["10%", "28%", "20%", "28%", "14%"])}
<div class="callout"><b>Park 不是 sleep：</b>park 会把状态落盘，可以等数天；唤醒来自用户回复、trigger、Sentinel 或 worker report。没有唤醒源，park 就是永久等待。</div>
</section>

<section id="s07"><h2><span class="num">07</span>Python 参考实现：代码地图</h2>
<p class="sub">上游 Python 1.0.15 是设计真值。下表不是全部文件，而是“读架构时先看哪里”。</p>
{table(["层", "路径", "职责"], py_rows, ["14%", "48%", "38%"])}
<div class="callout info"><b>读法：</b>先读 <code>agent_loop.py</code> 的 loop 状态机，再读 <code>reminders.py</code> 和 <code>host/colony_runtime.py</code>；最后用 <code>queen_memory_v2.py</code>/<code>soul.py</code> 看长期层。<code>12-design.md</code> 是 Go 侧的模块边界说明。</div>
</section>

<section id="s08"><h2><span class="num">08</span>Go 移植：不是重写设计，是对等实现</h2>
<p class="sub">Go 侧的目标是“同一棵 HIVE_HOME 两边可读、同一行为两边可测”。外部行为优先于 Go 惯用法；核心处严格，边界处宽松。</p>
{table(["层", "Go 包", "对应/说明"], go_rows, ["14%", "38%", "48%"])}
<h3>Go 侧四条实现约束</h3>
<ul>
<li><b>纯 Go / 无 cgo：</b>六个平台可交叉编译；SQLite 用 <code>modernc.org/sqlite</code>，不依赖系统库。</li>
<li><b>单写者 + 原子写：</b>文件走同目录 temp + fsync + rename；SQLite 连接池单写者，换可预测的 WAL 行为。</li>
<li><b>宽松读、严格写：</b>损坏的缓存/索引读作空或跳过，不因缓存丢主数据；写出去的数据必须满足 schema。</li>
<li><b>Parity 是门禁：</b>每个测试用 <code>// Parity:</code> 指向 Python 测试；没有对应物时用 <code>// Parity-exempt:</code> 写明理由。</li>
</ul>
<div class="callout"><b>边界：</b>Go 不是逐行翻译。Python 的 duck typing/dict 保序/str() 语义会用 Go 结构体、有序 map、兼容助手显式实现；差异必须可观测、可测试。</div>
</section>

<section id="s09"><h2><span class="num">09</span>设计 trade-off：为什么不是另一种架构</h2>
<p class="sub">每个“没有”都有代价。下表把收益和代价放在一起，避免只讲优点。</p>
{table(["选择", "得到什么", "付出什么"], tradeoff_rows, ["18%", "42%", "40%"])}
</section>

<section id="s10"><h2><span class="num">10</span>故障边界：出问题时信谁</h2>
<p class="sub">架构的可靠性不取决于“永不失败”，而取决于失败时状态是否可见、是否可恢复。</p>
{table(["故障", "机制", "边界/恢复"], failure_rows, ["16%", "48%", "36%"])}
<div class="callout bad"><b>最容易被忽略的边界：</b>结构注册（source/tool 已注册）不等于功能链路（真的注入/真的执行）。验证必须走到真实模型或真实 worker，而不是只数注册表。</div>
</section>

<section id="s11"><h2><span class="num">11</span>证据、相关文档与维护</h2>
<h3>相关文档</h3>
{table(["文档", "路径", "内容"], related_rows, ["20%", "44%", "36%"])}
<h3>生成与检查</h3>
<ul>
<li>生成器：<code>go_hive/scripts/gen_hive_architecture.py</code></li>
<li>产物：<code>go_hive/docs/hive-architecture.html</code>、<code>go_hive/docs/hive-architecture.json</code></li>
<li>防漂移：<code>uv run python go_hive/scripts/gen_hive_architecture.py --check</code>；比对 HTML/JSON 字节，并检查 {d['anchors']} 个代码/文档锚点。</li>
<li>只改生成器，不手改 HTML；改架构行为时同步更新本页、<code>hive-core-designs.html</code> 与 <code>module-interfaces.html</code>。</li>
</ul>
<div class="callout info"><b>范围说明：</b>本文讲“设计与实现骨架”，不替代深挖页。Reminder 的 15 source、Memory/Soul 的故障路径、EventBus 的 77 类型、Go 的当前缺口，分别以对应专页和 <code>support-matrix.md</code> 为准。</div>
</section>

<footer>Hive architecture dossier · 生成物，勿手改 · 基线 {ESC(data['baseline'])} · 相关：<a href="hive-core-designs.html">核心机制</a> · <a href="hive-package-atlas.html">包地图</a> · <a href="package-parity-matrix.html">源码包对照</a> · <a href="memory-and-soul.html">Memory &amp; Soul</a> · <a href="reminders-and-nudges.html">Reminders</a> · <a href="event-bus.html">Event Bus</a> · <a href="module-interfaces.html">模块接口</a></footer>
</div></body></html>"""


def write_outputs(data: dict[str, Any]) -> None:
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    OUT_HTML.write_text(build_html(data))


def check_outputs() -> int:
    problems: list[str] = []
    if not OUT_HTML.exists():
        problems.append(f"missing {OUT_HTML}")
    if not OUT_JSON.exists():
        problems.append(f"missing {OUT_JSON}")
    if problems:
        for problem in problems:
            print(f"hive-architecture: {problem}")
        return 1

    existing = json.loads(OUT_JSON.read_text())
    data = build_data()
    # Keep the checked-in timestamp/baseline stable for a pure --check run.
    data["generated_at"] = existing.get("generated_at", data["generated_at"])
    data["baseline"] = existing.get("baseline", data["baseline"])
    expected_html = build_html(data)
    expected_json = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    if OUT_HTML.read_text() != expected_html:
        problems.append(f"{OUT_HTML} is stale (run the generator)")
    if OUT_JSON.read_text() != expected_json:
        problems.append(f"{OUT_JSON} is stale (run the generator)")

    for path, needle, label in ANCHOR_CHECKS:
        if not path.exists():
            problems.append(f"missing {path} ({label})")
            continue
        if needle not in path.read_text():
            problems.append(f"{path}: missing {label!r} needle {needle!r}")

    if problems:
        for problem in problems:
            print(f"hive-architecture: {problem}")
        return 1
    print(
        "hive-architecture: OK "
        f"({len(PRINCIPLES)} principles, {len(ROLES)} roles, "
        f"{len(SUBSTRATES)} substrates, {len(LIFECYCLE)} lifecycle steps, "
        f"{len(ANCHOR_CHECKS)} anchors, HTML+JSON up to date)"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="check generated files and anchors without writing")
    args = parser.parse_args()
    if args.check:
        return check_outputs()

    data = build_data()
    write_outputs(data)
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")
    print(f"wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(
        f"principles={len(PRINCIPLES)} roles={len(ROLES)} substrates={len(SUBSTRATES)} "
        f"lifecycle={len(LIFECYCLE)} anchors={len(ANCHOR_CHECKS)} baseline={data['baseline']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
