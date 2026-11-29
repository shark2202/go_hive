#!/usr/bin/env python3
"""Generate the Hive loop vocabulary glossary (zh-CN HTML + JSON).

Recomputes the counts it cites from source so the glossary cannot rot:
  - ParkReason members            (agent_loop/reminders.py)
  - ReminderPoint members         (agent_loop/reminders.py)
  - Reminder sources registered   (agent_loop/agent_loop.py)
  - Sentinel channels             (sentinel/notifier.py)
  - Sentinel defaults             (sentinel/store.py)
  - Stream-stall / continue-nudge defaults (agent_loop/internals/types.py)
  - stall_check judge threshold   (server/stall_check.py)

Usage: python3 go_hive/scripts/gen_loop_vocabulary.py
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
FW = REPO / "core" / "framework"
OUT_HTML = REPO / "go_hive" / "docs" / "loop-vocabulary.html"
OUT_JSON = REPO / "go_hive" / "docs" / "loop-vocabulary.json"
ESC = lambda s: html.escape(str(s), quote=True)

SOURCE_MAP = {
    "TaskReminderSource": ("tasks", "core/framework/tasks/reminders.py", "有 task 写工具的 agent"),
    "ColonyParallelNudgeSource": ("colony_parallel", "core/framework/agent_loop/colony_parallel_nudge.py", "colony queen"),
    "ActiveWorkersReminderSource": ("active_workers", "core/framework/agent_loop/active_workers_reminder.py", "queen"),
    "PastConversationsReminderSource": ("past_conversations", "core/framework/agent_loop/past_conversations_reminder.py", "queen + recall provider"),
    "MemoryRecallReminderSource": ("memory_recall", "core/framework/agent_loop/memory_reminders.py", "queen + recall provider"),
    "MemoryIndexReminderSource": ("memory_index", "core/framework/agent_loop/memory_reminders.py", "queen + index provider"),
    "TurnContextReminderSource": ("turn_context", "core/framework/agent_loop/turn_context_reminder.py", "queen + turn-context provider"),
    "SearchableToolsReminderSource": ("searchable_tools", "core/framework/agent_loop/tool_skill_reminders.py", "queen / 带 provider 的 agent"),
    "SkillsCatalogReminderSource": ("skills_catalog", "core/framework/agent_loop/tool_skill_reminders.py", "queen"),
    "TrackerSnapshotReminderSource": ("tracker_snapshot", "core/framework/agent_loop/tracker_snapshot_reminder.py", "colony queen"),
    "WorkerTrackerSnapshotReminderSource": ("worker_tracker_snapshot", "core/framework/agent_loop/tracker_snapshot_reminder.py", "colony worker"),
    "ColonyWorkerSnapshotReminderSource": ("colony_worker_snapshot", "core/framework/agent_loop/colony_worker_snapshot_reminder.py", "colony queen"),
    "_idle_nudge_source": ("idle_nudge", "core/framework/agent_loop/idle_nudge.py", "所有 loop"),
    "_escalation_source": ("sentinel_escalation", "core/framework/sentinel/escalation_source.py", "colony queen（opt-in）"),
    "_stream_stall_source": ("stream_stall", "core/framework/agent_loop/stream_stall.py", "所有 loop"),
}

STATE_TERMS = [
    ("turn（回合）", "一次模型回复 + 其工具批 + 结果回填；loop 的最小推进单位。", "不是一次会话。"),
    ("park", "loop 主动挂起等输入（用户回答 / 凭据 / 下一句 / worker 回复）；状态与 cursor 落盘、可恢复。", "不是退出、不是崩溃、不是 Stop。"),
    ("park reason", "为什么停——见下表；`TURN_DONE` 是干净收尾，不是故障。", "≠ InterruptCause（STREAM_STALL / CRASHED / STALE）。"),
    ("idle tick", "ReminderHub 的后台节拍器；park 期间也运行，给 temporal source 一个 nudge 的机会。", "不是用户消息，不产生对话气泡。"),
    ("resume / cold resume", "输入到达后从落盘 cursor 继续；`COLD_INTERRUPTED` 是重启后恢复到等待点。", "不等于自动续跑（要等真实输入）。"),
    ("activity", "loop 顶层状态：`AWAITING_USER`（设计内等待）/ `INTERRUPTED`（异常/停止/未知）。", "由 ParkReason.activity 单点推导，避免两处各自推理。"),
]

ATTENTION_TERMS = [
    ("reminder", "框架在已知时点注入的 advisory 上下文，统一包成 `<system-reminder>…</system-reminder>`；建议而非指令，模型可忽略。", "不是用户消息，也不是强制动作。"),
    ("reminder hub / source / point", "注册表 / 生产者 / 注入时点（SESSION_START、POST_TOOL_USE、POST_COMPACT、IDLE_TICK…）。", "temporal 点的提醒先 park、下一轮边界 drain，避免与 loop 写竞争。"),
    ("nudge", "reminder 里带推力的一类：空闲 / 卡住 / 该推进时催一下；都带 cap 与 cooldown。", "≠ escalate（找人）≠ retry（重跑）。"),
    ("energize", "被 drain 的 reminder 是否叫醒 parked loop；大多数只是下一回合读到的上下文，只有「不叫醒就会烂掉」的才 opt-in。", "默认不唤醒。"),
    ("reminder_injected", "事件总线上的可观测事件：谁在何时插了哪条 reminder；UI/审计可见。", "——"),
]

GUARD_TERMS = [
    ("stream stall", "传输卡住：流开了没有首事件（TTFT）或出过事件后静默（inter-event），watchdog 取消该流并重跑同一轮。", "治的是通道，不是模型。"),
    ("stall detector", "行为原地打转：回复 n-gram 高度相似、工具调用指纹重复 → doom-loop 警告或 park。", "治的是重复，不是传输。"),
    ("stall check", "说了没做：回合宣称/承诺动作却没调用工具就收尾；judge 判概率 ≥ 阈值给一次提醒。", "每条用户消息最多一次，防误判成环。"),
    ("doom loop", "相同工具调用反复出现；breaker 阻断该调用并注入「换个做法」的引导。", "阻断的是调用，不是整个 loop。"),
    ("judge（三件套）", "LLMJudge（criteria 语义判分）/ conversation_judge（Level-2b 质量判分）/ judge 槽（typesafe 概率判官，stall check 用）。", "「judge」不是单一组件。"),
]

AUTONOMY_TERMS = [
    ("Sentinel", "colony queen 的停车自动驾驶：queen park 后 classifier 看目标/未完成任务/最后一句/错误，判 continue / needs_human / done。", "只对 colony queen + opt-in 生效。"),
    ("classify", "一次廉价 LLM 判定，输出三值：`continue`（推一把）/ `needs_human`（升级）/ `done`（收工）。", "硬阻塞（认证/崩溃类）在 classify 之前就决定。"),
    ("escalation", "升级给人的记录 + 投递 + token 路由；人回复后按 token 恢复 queen。", "≠ nudge（推自己继续）。"),
    ("resume", "人回复后从 park 点继续（不是重跑整个任务）。", "——"),
    ("channel", "Sentinel 的出口：`hive`（默认，账号 JWT）/ `telegram` / `slack`；未知值发送时报 unknown channel。", "只有 3 个，无注册表、无 webhook。"),
]

CONFUSABLES = [
    ("三个 stall", "stream stall（传输）≠ stall detector（重复）≠ stall check（言行不一致）。触发条件、预算、后果都不同。"),
    ("nudge / escalate / resume", "nudge = 推它自己继续；escalate = 升级找人；resume = 人回复后继续。"),
    ("park / stop / crash", "park = 设计内等待（可恢复）；stop = 用户主动停（不自动恢复）；crash = 异常退出（重启恢复但等你说话）。"),
]

DIAGRAM = """turn 结束 → park(reason)
                 │
                 ├─ idle tick → idle nudge（只碰异常/未知 park；干净收尾不动）
                 │
                 └─ colony queen + Sentinel 开启
                        └─ classify(continue / needs_human / done)
                              ├─ continue → nudge → 继续干
                              └─ needs_human → escalation → 人回复 → resume

流卡住（stream stall）→ watchdog 取消 → continue-nudge → 重跑同一轮
说了没做（stall check）→ judge 判定 → 一次 reminder
重复调用（doom loop）→ breaker 阻断 → 换路提示"""


def git_head() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO / "core"), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def enum_members(path: Path, cls: str) -> list[tuple[str, str]]:
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            out = []
            for item in node.body:
                if isinstance(item, ast.Assign):
                    tgt = item.targets[0]
                    if isinstance(tgt, ast.Name) and isinstance(item.value, ast.Constant):
                        out.append((tgt.id, str(item.value.value)))
            return out
    raise SystemExit(f"{cls} not found in {path}")


def registered_sources() -> list[str]:
    src = (FW / "agent_loop" / "agent_loop.py").read_text()
    return re.findall(r"_reminder_hub\.register\(\s*(?:self\.)?(\w+)(?:\(\))?\s*\)", src)


def scrape_defaults() -> dict:
    types_src = (FW / "agent_loop" / "internals" / "types.py").read_text()
    store_src = (FW / "sentinel" / "store.py").read_text()
    check_src = (FW / "server" / "stall_check.py").read_text()
    notifier_src = (FW / "sentinel" / "notifier.py").read_text()
    grab = lambda pat, s: (re.search(pat, s).group(1) if re.search(pat, s) else "?")
    return {
        "ttft": grab(r"llm_stream_ttft_timeout_seconds:\s*float\s*=\s*([\d.]+)", types_src),
        "inter_event": grab(r"llm_stream_inter_event_idle_seconds:\s*float\s*=\s*([\d.]+)", types_src),
        "continue_max": grab(r"continue_nudge_max_per_turn:\s*int\s*=\s*(\d+)", types_src),
        "continue_enabled": grab(r"continue_nudge_enabled:\s*bool\s*=\s*(\w+)", types_src),
        "classify_after": grab(r"_DEFAULT_CLASSIFY_AFTER_SECONDS\s*=\s*([\d.]+)", store_src),
        "max_nudges": grab(r"_DEFAULT_MAX_NUDGES_BEFORE_ESCALATE\s*=\s*(\d+)", store_src),
        "default_channel": grab(r'DEFAULT_CHANNEL\s*=\s*"(\w+)"', store_src),
        "sentinel_enabled": grab(r"sentinel_enabled:\s*bool\s*=\s*(\w+)", store_src),
        "stall_threshold": grab(r'threshold",\s*([\d.]+)\)', check_src),
        "channels": re.findall(r'CHANNEL_\w+\s*=\s*"(\w+)"', notifier_src),
    }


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
.grid{display:grid;gap:12px} .g4{grid-template-columns:repeat(4,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .grid>*{min-width:0}
@media(max-width:900px){.g4{grid-template-columns:1fr 1fr}.g3{grid-template-columns:1fr 1fr}} @media(max-width:560px){.g4,.g3{grid-template-columns:1fr}.wrap{padding:30px 16px 60px}h1{font-size:24px}}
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
    d = data["defaults"]
    park_rows = [(code(f"{k}"), code(v)) for k, v in data["park_reasons"]]
    point_rows = [(code(f"{k}"), code(v)) for k, v in data["reminder_points"]]
    src_rows = [(code(v[0]), code(v[1]), ESC(v[2])) for v in data["sources"].values()]

    def term_rows(terms):
        return [(f"<b>{ESC(t)}</b>", body, note) for t, body, note in terms]

    cards = f"""
<div class="grid g4">
<div class="card"><div class="k">Park 原因</div><div class="v">{len(data['park_reasons'])}</div><div class="d">ParkReason 枚举（7 设计内 + 3 异常 + 1 unknown）</div></div>
<div class="card"><div class="k">注入点 / 源</div><div class="v">{len(data['reminder_points'])} / {len(data['sources'])}</div><div class="d">ReminderPoint / hub 注册 source</div></div>
<div class="card"><div class="k">Sentinel</div><div class="v">{d['classify_after']}s</div><div class="d">classify_after；最多 {d['max_nudges']} 次 nudge 后升级</div></div>
<div class="card"><div class="k">流停滞预算</div><div class="v">{d['ttft']} / {d['inter_event']}s</div><div class="d">TTFT / inter-event；continue-nudge ≤{d['continue_max']}/回合</div></div>
</div>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hive 术语表 · loop / 等待 / 守卫 / 自治</title>
<style>{css}</style></head><body><div class="wrap">
<header><div class="eyebrow">Hive · Loop Vocabulary</div><h1>Hive 术语表 <span>等待 · 注意力 · 守卫 · 自治</span></h1>
<p class="lede">nudge、sentinel、park、reminder、stall check 这些词分属四层，混用最容易误判。本页给出每个词的定义、边界（"不是什么"）、默认值与代码索引；数字由生成器从源码重算。</p>
<div class="meta"><span>生成：<b>{ESC(data['generated_at'])}</b></span><span>基线：<b>core @ {ESC(data['baseline'])}</b></span><span>口径：<b>以代码为准</b></span><span>产物：<b>HTML + loop-vocabulary.json</b></span></div>
<div class="toc"><a href="#s00">四层地图</a><a href="#s01">等待与状态</a><a href="#s02">注意力</a><a href="#s03">守卫</a><a href="#s04">自治与人机</a><a href="#s05">易混对照</a><a href="#s06">park 原因表</a><a href="#s07">来源与注入点</a><a href="#s08">维护</a></div></header>

<section id="s00"><h2><span class="num">00</span>四层地图</h2>
{cards}
<figure class="diagram"><pre>{ESC(DIAGRAM)}</pre><figcaption>主流程：park → idle tick / Sentinel 分类 → nudge 或 escalate → resume；三条守卫（stream stall / stall check / doom loop）各自独立。</figcaption></figure>
</section>

<section id="s01"><h2><span class="num">01</span>等待与状态</h2>
{table(["术语", "含义", "边界"], term_rows(data['state_terms']), widths=["18%", "52%", "30%"])}
</section>

<section id="s02"><h2><span class="num">02</span>注意力（reminder 家族）</h2>
{table(["术语", "含义", "边界"], term_rows(data['attention_terms']), widths=["18%", "52%", "30%"])}
</section>

<section id="s03"><h2><span class="num">03</span>守卫：三个 stall 是三件事</h2>
{table(["术语", "含义", "边界"], term_rows(data['guard_terms']), widths=["18%", "52%", "30%"])}
<p class="sub">默认值（实测）：TTFT <code>{d['ttft']}s</code> · inter-event <code>{d['inter_event']}s</code> · continue-nudge ≤<code>{d['continue_max']}</code>/回合（enabled={d['continue_enabled']}）· stall check 阈值 <code>{d['stall_threshold']}</code>（judge 槽）。</p>
</section>

<section id="s04"><h2><span class="num">04</span>自治与人机（Sentinel）</h2>
{table(["术语", "含义", "边界"], term_rows(data['autonomy_terms']), widths=["18%", "52%", "30%"])}
<p class="sub">默认值（实测）：colony 无配置 → <code>sentinel_enabled={d['sentinel_enabled']}</code>、<code>channel={d['default_channel']}</code>；<code>classify_after={d['classify_after']}s</code>；最多 <code>{d['max_nudges']}</code> 次 nudge 后升级。通道枚举：{ " / ".join(code(c) for c in d['channels']) }。</p>
</section>

<section id="s05"><h2><span class="num">05</span>最容易混的三组</h2>
{table(["组", "一句话拆分"], [(f"<b>{ESC(a)}</b>", ESC(b)) for a, b in CONFUSABLES], widths=["24%", "76%"])}
<div class="callout bad"><b>口诀</b>：stall 看「传输 / 重复 / 言行」；nudge 推自己、escalate 找人、resume 接着跑；park 是等待、stop 是你喊停、crash 是它摔了。</div>
</section>

<section id="s06"><h2><span class="num">06</span>Park 原因全表（{len(data['park_reasons'])}）</h2>
{table(["常量", "wire 值"], park_rows, widths=["40%", "60%"])}
<p class="sub">7 个设计内（ask_user / credential_form / colony_suggestion / turn_done / awaiting_queen / user_stopped / cold_interrupted）+ 3 个异常（llm_error / empty_responses / doom_loop）+ unknown。idle nudge 只碰异常与 unknown；干净收尾与外部等待不碰。</p>
</section>

<section id="s07"><h2><span class="num">07</span>Reminder 源与注入点</h2>
<h3>注入点（{len(data['reminder_points'])}）</h3>
{table(["常量", "wire 值"], point_rows, widths=["40%", "60%"])}
<h3>hub 注册的 source（{len(data['sources'])}）</h3>
{table(["source", "代码", "适用"], src_rows, widths=["24%", "46%", "30%"])}
<p class="sub">来源于生成器对 <code>agent_loop.py</code> 里 <code>_reminder_hub.register(...)</code> 的现场扫描；新增 source 未映射时会显示为未分类（不会静默丢失）。</p>
</section>

<section id="s08"><h2><span class="num">08</span>维护与复用</h2>
<ol>
<li><b>重算</b>：<code>python3 go_hive/scripts/gen_loop_vocabulary.py</code>（写 <code>loop-vocabulary.html</code> + <code>loop-vocabulary.json</code>）。</li>
<li><b>数字纪律</b>：park 原因 / 注入点 / source / 通道 / 默认值全部从源码重算；改代码后重跑即可，不要手改页面数字。</li>
<li><b>新增术语</b>：在 <code>STATE_TERMS / ATTENTION_TERMS / GUARD_TERMS / AUTONOMY_TERMS</code> 加条目，并给代码落点。</li>
<li><b>相关页</b>：<a href="event-bus.html">Event Bus（信号层）</a> · <a href="memory-and-soul.html">Memory &amp; Soul（记忆 / 时间线 / 召回 / 自我）</a> · <a href="hive-concepts-inventory.html">概念清单</a> · <a href="stall-check.html">judge 槽与 stall check</a> · <a href="hive-inbox.html">Hive Inbox（升级通道）</a> · <a href="module-interfaces.html">模块接口与不变量</a>。</li>
</ol>
</section>

<footer>
<p>生成器：<code>go_hive/scripts/gen_loop_vocabulary.py</code> · 数据：<a href="loop-vocabulary.json">loop-vocabulary.json</a> · 基线：<code>core @ {ESC(data['baseline'])}</code> · 生成时间：{ESC(data['generated_at'])}</p>
<p>相关：<a href="event-bus.html">Event Bus</a> · <a href="hive-concepts-inventory.html">概念清单</a> · <a href="module-interfaces.html">接口不变量</a> · <a href="hive-core-designs.html">核心设计</a></p>
</footer>
</div></body></html>"""


def main() -> None:
    park = enum_members(FW / "agent_loop" / "reminders.py", "ParkReason")
    points = enum_members(FW / "agent_loop" / "reminders.py", "ReminderPoint")
    regs = registered_sources()
    sources = {}
    for r in regs:
        if r in SOURCE_MAP:
            sources[r] = SOURCE_MAP[r]
        else:
            sources[r] = (r, "（未映射——新增 source 请补 SOURCE_MAP）", "?")
    defaults = scrape_defaults()
    data = {
        "schema": "hive-loop-vocabulary/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M") + " CST",
        "baseline": git_head(),
        "park_reasons": park,
        "reminder_points": points,
        "sources": sources,
        "defaults": defaults,
        "state_terms": STATE_TERMS,
        "attention_terms": ATTENTION_TERMS,
        "guard_terms": GUARD_TERMS,
        "autonomy_terms": AUTONOMY_TERMS,
        "confusables": CONFUSABLES,
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    OUT_HTML.write_text(build(data))
    unmapped = [r for r in regs if r not in SOURCE_MAP]
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")
    print(f"wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"park={len(park)} points={len(points)} sources={len(regs)} channels={defaults['channels']} "
          f"unmapped={unmapped}")


if __name__ == "__main__":
    main()
