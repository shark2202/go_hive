#!/usr/bin/env python3
"""Generate the Hive memory/soul reference (zh-CN HTML + JSON).

Recomputes the numbers it cites from source:
  - memory note caps + categories      (agents/queen/queen_memory_v2.py)
  - reflection cadence                 (config.py MemoryReflectionConfig)
  - recall modes + wait budget         (config.py MemoryRecallConfig)
  - past-conversation recall knobs     (tools/src/memory_tools/recall.py)
  - timeline files / batch / cooldown  (agents/queen/timeline.py)
  - soul sections + defaults           (config.py SoulConfig / _DEFAULT_SOUL_SECTIONS)

Usage: python3 go_hive/scripts/gen_memory_doc.py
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
OUT_HTML = REPO / "go_hive" / "docs" / "memory-and-soul.html"
OUT_JSON = REPO / "go_hive" / "docs" / "memory-and-soul.json"
ESC = lambda s: html.escape(str(s), quote=True)

STORES = [
    ("global", "~/.hive/memories/global/", "所有 queen / colony 共享（关于你与业务的事实）"),
    ("colony", "~/.hive/memories/colonies/<name>/", "单个 colony 的事实"),
    ("queen", "~/.hive/memories/agents/queens/<name>/", "单个 queen 的事实"),
    ("agent", "~/.hive/memories/agents/<name>/", "单个 worker-agent 的事实"),
]

LAYERS = [
    ("Memory notes", "她知道什么", "提炼后的结论性事实，markdown 文件"),
    ("Recall", "此刻该想起哪些", "选择器：把相关笔记挑出来注入 reminder（不是存储）"),
    ("Past conversations", "原话里说过什么", "往期会话的带日期摘录，自动放在每条消息前"),
    ("Timeline", "什么时候发生了什么", "从用户消息抽取的带日期条目，供 search_timeline"),
    ("Soul", "她成了谁", "第一人称自述，每天反思修订，骑在 system prompt"),
]

FILES = [
    ("memory notes", "agents/queen/queen_memory_v2.py", "目录、frontmatter、扫描与限额"),
    ("memory log", "agents/queen/memory_log.py", "每次变更写 log.jsonl（before/after、作者、证据）"),
    ("reflection", "agents/queen/reflection_agent.py", "短反思 / 长反思 / 压缩触发"),
    ("recall selector", "agents/queen/recall_selector.py", "LLM 挑笔记（index 模式不做挑选）"),
    ("recall reminders", "agent_loop/memory_reminders.py", "MemoryRecall / MemoryIndex 两个 reminder source"),
    ("past recall", "agent_loop/past_conversations_reminder.py", "每条消息前的摘录注入（3s 超时）"),
    ("past recall core", "tools/src/memory_tools/recall.py", "BM25、TOP_K、字符预算、扩展规则"),
    ("message search", "tools/src/memory_tools/{index,tool}.py", "search_messages 的镜像缓存与工具"),
    ("timeline", "agents/queen/timeline.py", "抽取、游标、live/stop/backfill 触发"),
    ("timeline tool", "tools/src/memory_tools/timeline.py", "search_timeline"),
    ("soul store", "agents/queen/soul.py", "soul.json / history / proposals / log"),
    ("soul reflection", "agents/queen/soul_reflection.py", "每日反思、证据校验、review/auto"),
]


def git_head() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO / "core"), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def const(path: Path, name: str, kind: str = "int"):
    src = path.read_text()
    if kind == "int":
        m = re.search(rf"^{name}(?:\s*:\s*int)?\s*=\s*(\d+)", src, re.MULTILINE)
        return int(m.group(1)) if m else 0
    if kind == "float":
        m = re.search(rf"^{name}(?:\s*:\s*float)?\s*=\s*([\d.]+)", src, re.MULTILINE)
        return float(m.group(1)) if m else 0.0
    m = re.search(rf'^{name}(?:\s*:\s*str)?\s*=\s*"([^"]*)"', src, re.MULTILINE)
    return m.group(1) if m else ""


def dataclass_defaults(path: Path, cls: str) -> dict:
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            out = {}
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.value is not None:
                    try:
                        out[item.target.id] = ast.literal_eval(item.value)
                    except Exception:
                        out[item.target.id] = ast.unparse(item.value)
            return out
    raise SystemExit(f"{cls} not found")


def soul_sections() -> list[dict]:
    tree = ast.parse((FW / "config.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_DEFAULT_SOUL_SECTIONS" for t in node.targets):
            out = []
            values = node.value.elts if isinstance(node.value, ast.Tuple) else []
            for elt in values:
                if not isinstance(elt, ast.Call):
                    continue
                args = [ast.literal_eval(a) for a in elt.args]
                kw = {k.arg: ast.literal_eval(k.value) for k in elt.keywords}
                out.append({"key": args[0], "description": args[1], "limit": args[2],
                            "evidence": kw.get("evidence", 1), "max_age_days": kw.get("max_age_days")})
            return out
    raise SystemExit("_DEFAULT_SOUL_SECTIONS not found")


def tuple_const(path: Path, name: str) -> list[str]:
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        value = None
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == name for t in node.targets):
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            value = node.value
        if isinstance(value, ast.Tuple):
            return [ast.literal_eval(e) for e in value.elts]
    return []


def grab(pattern: str, text: str, default: str = "?") -> str:
    m = re.search(pattern, text)
    return m.group(1) if m else default


def scrape() -> dict:
    mem = FW / "agents" / "queen" / "queen_memory_v2.py"
    recall_py = REPO / "tools" / "src" / "memory_tools" / "recall.py"
    timeline_py = FW / "agents" / "queen" / "timeline.py"
    past_py = FW / "agent_loop" / "past_conversations_reminder.py"
    cfg = FW / "config.py"
    return {
        "memory": {
            "max_files": const(mem, "MAX_FILES"),
            "max_file_bytes": const(mem, "MAX_FILE_SIZE_BYTES"),
            "categories": list(tuple_const(mem, "GLOBAL_MEMORY_CATEGORIES")),
        },
        "reflection": dataclass_defaults(cfg, "MemoryReflectionConfig"),
        "recall": dataclass_defaults(cfg, "MemoryRecallConfig"),
        "recall_modes": list(tuple_const(cfg, "MEMORY_RECALL_MODES")),
        "past": {
            "top_k": const(recall_py, "TOP_K"),
            "max_terms": const(recall_py, "MAX_TERMS"),
            "user_chars": const(recall_py, "USER_CHARS"),
            "reply_chars": const(recall_py, "REPLY_CHARS"),
            "expand_per_session": const(recall_py, "EXPAND_PER_SESSION"),
            "expand_total": const(recall_py, "EXPAND_TOTAL"),
            "expand_floor": const(recall_py, "EXPAND_FLOOR", "float"),
            "timeout_s": float(grab(r'RECALL_TIMEOUT_S\s*=\s*float\(os\.environ\.get\("HIVE_PAST_RECALL_TIMEOUT",\s*"([\d.]+)"\)\)', past_py.read_text(), "3")),
        },
        "timeline": {
            "file": grab(r'TIMELINE_FILE\s*=\s*"([^"]+)"', timeline_py.read_text(), "timeline.jsonl"),
            "meta": grab(r'META_FILE\s*=\s*"([^"]+)"', timeline_py.read_text(), "timeline_meta.json"),
            "batch_messages": int(grab(r'LIVE_BATCH_MESSAGES\s*=.*?"(\d+)"', timeline_py.read_text(), "3")),
            "cooldown_s": float(grab(r'LIVE_COOLDOWN_S\s*=.*?"([\d.]+)"', timeline_py.read_text(), "300")),
            "backfill_sessions": 10,
        },
        "soul": {
            "sections": soul_sections(),
            "config": dataclass_defaults(cfg, "SoulConfig"),
        },
    }


def table(headers, rows, widths=None):
    th = "".join((f'<th style="width:{widths[i]}">{h}</th>' if widths else f"<th>{h}</th>")
                 for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tablewrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def code(s: str) -> str:
    return f"<code>{ESC(s)}</code>"


def build(data: dict) -> str:
    d = data
    m, r, p, t, s = d["memory"], d["recall"], d["past"], d["timeline"], d["soul"]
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
.callout{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4;overflow-wrap:anywhere} .callout.bad{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7} .callout.info{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}
.toc{display:flex;flex-wrap:wrap;gap:7px;margin-top:18px} .toc a{font-size:12px;border:1px solid var(--line);background:var(--panel);padding:5px 9px;border-radius:999px;color:var(--muted)} .toc a:hover{color:var(--text);text-decoration:none}
ul,ol{margin:7px 0 7px 20px;padding:0} li{margin:4px 0;color:#c6d2df} footer{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}
figure.diagram{background:var(--code);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;margin:16px 0;max-width:100%}
figure.diagram figcaption{color:var(--muted);font-size:12px;margin-top:8px}
@media(max-width:560px){table{font-size:12px}th,td{padding:7px 6px}.toc a{padding:8px 12px;font-size:13px;min-height:44px;display:inline-flex;align-items:center}}
@media(max-width:760px){.tablewrap table{min-width:760px}}
"""
    cards = f"""
<div class="grid g4">
<div class="card"><div class="k">Memory 帽</div><div class="v">{m['max_files']} × {m['max_file_bytes']//1024}KB</div><div class="d">每 scope 文件数 × 单文件上限</div></div>
<div class="card"><div class="k">Recall</div><div class="v">{len(r)} 模式</div><div class="d">{' / '.join(d['recall_modes'])}；wait ≤{r['wait_seconds']:.0f}s</div></div>
<div class="card"><div class="k">Past conversations</div><div class="v">TOP {p['top_k']}</div><div class="d">{p['user_chars']}/{p['reply_chars']} 字符；{p['timeout_s']:.0f}s 超时</div></div>
<div class="card"><div class="k">Soul</div><div class="v">{len(s['sections'])} 段</div><div class="d">每天 {s['config']['hour']} 点后；{s['config']['mode']} 模式</div></div>
</div>"""

    diagrams = """profile（她该是谁）
        │
        ▼
soul（她成了谁） ── 每日反思修订，骑在 system prompt

memory notes（结论）┐
timeline（带日期）   ├─► recall（挑相关的）─► reminder ─► 她开口前看到
past conversations  ┘        （原话摘录还会自动放前面）"""

    mem_rows = [(f"<b>{ESC(k)}</b>", code(v), ESC(note)) for k, v, note in STORES]
    layer_rows = [(f"<b>{ESC(a)}</b>", ESC(b), ESC(c)) for a, b, c in LAYERS]
    soul_rows = [
        (f"<b>{ESC(x['key'])}</b>", ESC(x['description']), f"{x['limit']} 字",
         f"{x['evidence']} 条证据" if x['evidence'] > 1 else "1 条",
         f"{x['max_age_days']} 天过期" if x['max_age_days'] else "—")
        for x in s['sections']
    ]
    file_rows = [(f"<b>{ESC(a)}</b>", code(b), ESC(c)) for a, b, c in FILES]

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hive Memory &amp; Soul · 记忆、时间线与自我</title>
<style>{css}</style></head><body><div class="wrap">
<header><div class="eyebrow">Hive · Memory &amp; Soul</div><h1>Memory &amp; Soul <span>记忆 · 时间线 · 召回 · 自我</span></h1>
<p class="lede">Queen 的「知识 + 自我」五件套：memory notes（知道什么）、recall（此刻想起哪些）、past conversations（原话）、timeline（何时发生）、soul（成了谁）。全部文件式、无向量库；worker 无记忆。</p>
<div class="meta"><span>生成：<b>{ESC(d['generated_at'])}</b></span><span>基线：<b>core @ {ESC(d['baseline'])}</b></span><span>口径：<b>以代码为准</b></span><span>产物：<b>HTML + memory-and-soul.json</b></span></div>
<div class="toc"><a href="#s00">总览</a><a href="#s01">Memory notes</a><a href="#s02">Recall</a><a href="#s03">Past conversations</a><a href="#s04">Timeline</a><a href="#s05">Soul</a><a href="#s06">关系与边界</a><a href="#s07">代码索引</a><a href="#s08">维护</a></div></header>

<section id="s00"><h2><span class="num">00</span>总览</h2>
{cards}
{table(["层", "回答的问题", "是什么"], layer_rows, widths=["18%", "24%", "58%"])}
<figure class="diagram"><pre>{ESC(diagrams)}</pre><figcaption>profile 定义「她该是谁」；soul 记录「她成了谁」；memory / timeline / past conversations 是三类知识，recall 负责把相关的拉到眼前。</figcaption></figure>
</section>

<section id="s01"><h2><span class="num">01</span>Memory notes（记忆笔记）</h2>
<p>每个记忆是一个带 YAML frontmatter 的 <code>.md</code> 文件，按 scope 分目录：</p>
{table(["scope", "目录", "用途"], mem_rows, widths=["14%", "40%", "46%"])}
<p>限额：每目录最多 <b>{m['max_files']}</b> 个文件、每文件硬上限 <b>{m['max_file_bytes']:,} 字节</b>；global 的常用类别是 {", ".join(code(c) for c in m['categories'])}。</p>
<h3>谁写、谁读</h3>
<ul>
<li><b>写</b>：反思代理（后台 fire-and-forget）。短反思每 <b>{d['reflection']['every_turns']}</b> 个已答回合跑一次；长反思每 <b>{d['reflection']['long_every']}</b> 次短反思一次，并额外在 <code>CONTEXT_COMPACTED</code> 时运行，做去重/整理/裁剪；模型用 <code>{d['reflection']['model']}</code> 槽。</li>
<li><b>读</b>：经 recall 注入，或索引模式下列清单由她自己读；也可被 <code>search_messages</code> 命中（镜像缓存）。</li>
<li><b>可追溯</b>：每个 scope 的 <code>log.jsonl</code> 记录每次变更的 when / who / why / 证据 / before-after；文件 frontmatter 带 <code>author</code>、<code>learned</code>、<code>confirmed</code>；owner 手写的文件 agent 不能覆盖或退休（<code>OwnerWritten</code>）。</li>
</ul>
</section>

<section id="s02"><h2><span class="num">02</span>Recall（召回选择器）</h2>
<p>每次用户消息：扫描相关 scope（每个 ≤{m['max_files']} 个文件）→ 读 header（frontmatter + 前 30 行）→ 用一个小 LLM 结构化输出挑选最相关的笔记 → 注入成 reminder。它<b>只看用户 query</b>（不看完整对话）以保持便宜；任何错误返回空列表，绝不阻塞主对话。</p>
{table(["模式", "行为"], [
    (code("index"), "不挑选：把每个笔记的名字 + 描述列给她，她自己按需读（默认）"),
    (code("wait"), f"答前挑选完成；最长等 {r['wait_seconds']:.0f}s，超时则该条消息跳过召回"),
    (code("background"), "答后才挑：结果在中途或下一条消息到达"),
], widths=["16%", "84%"])}
<p class="sub">配置：<code>memory_recall</code> 段；env <code>HIVE_MEMORY_RECALL</code> 可覆盖 mode。两个提醒源：<code>MemoryRecallReminderSource</code>（注入挑中的笔记）与 <code>MemoryIndexReminderSource</code>（列全部清单），都在 SESSION_START / USER_PROMPT_SUBMIT / POST_COMPACT 触发。</p>
</section>

<section id="s03"><h2><span class="num">03</span>Past conversations（往期对话）</h2>
<p>每条用户消息前，系统用 <b>BM25</b> 对镜像缓存里的往期轮次打分，取最相关的 <b>{p['top_k']}</b> 条，渲染成带日期的摘录块注入；用户文本权重 ×2（事实多在用户话里），每条窗口 {p['user_chars']} / {p['reply_chars']} 字符，最多 {p['max_terms']} 个查询词。</p>
<ul>
<li><b>扩展</b>：命中后在同一会话内最多追加 {p['expand_per_session']} 条，总计 {p['expand_total']} 条，且分数不得低于最佳分的 {p['expand_floor']:.2f}。</li>
<li><b>超时</b>：{p['timeout_s']:.0f}s 内没召回完就放弃该条消息（回合照常进行）。</li>
<li><b>主动搜索</b>：工具 <code>search_messages</code> 搜派生镜像缓存（只索引范围内文本，rg 级速度）；质量用 LongMemEval 测。</li>
<li><b>scope</b>：绑定 colony 时搜 colony 历史，否则搜该 queen 的历史；自动排除当前会话。</li>
</ul>
</section>

<section id="s04"><h2><span class="num">04</span>Timeline（时间线）</h2>
<p>把用户消息里的<b>事件 / 事实 / 计划</b>抽取成带日期的一条（相对日期按会话日期解析），存到会话目录：</p>
<pre>{ESC(t['file'])}      一行一条
{ESC(t['meta'])}   {{"user_turns": n, ...}} 抽取游标</pre>
<ul>
<li><b>只读用户消息</b>（事实所在，且约占文本十分之一）。</li>
<li><b>触发</b>：live 回合后——累计 {t['batch_messages']} 条新用户消息或 {t['cooldown_s']:.0f}s 冷却到点；会话 stop 时 flush；订阅时回填最近 {t['backfill_sessions']} 个历史会话。</li>
<li><b>读取</b>：工具 <code>search_timeline</code>（"几次 / 何时 / 现在是什么"），比 raw transcript 搜索更准；开关 <code>memory_timeline</code>。</li>
</ul>
</section>

<section id="s05"><h2><span class="num">05</span>Soul（灵魂）</h2>
<p>第一人称的短自述：<b>profile 说她该是谁，memory 说她知道什么，soul 说她成了谁</b>。每天反思一次修订，骑在 system prompt 里紧跟 identity；与 identity 冲突时以 identity 为先。</p>
{table(["段", "含义", "上限", "证据", "时效"], soul_rows, widths=["12%", "48%", "10%", "14%", "16%"])}
<p>反思规则（默认）：{s['config']['hour']} 点后运行；<code>{s['config']['mode']}</code> 模式（review=改动等审批 / auto=立即生效）；一次最多 {s['config']['max_edits']} 处改动，首稿最多 {s['config']['bootstrap_edits']} 处；每次读每会话最新 {s['config']['session_chars']:,} 字符、每条消息 {s['config']['message_chars']} 字符；引用证据必须逐字出现在读过的文本里，需要 2 条证据的段落必须来自不同人/不同会话。</p>
<h3>存储</h3>
<pre>queens/&lt;queen_id&gt;/soul/
  soul.json            {{"version", "updated_at", "sections": {{key: [{{text, date}}]}}}}
  history/v&lt;n&gt;.json    每个曾经生效的版本
  proposals/&lt;id&gt;.json 一次反思提议的改动及结果
  log.jsonl           每个新版本：谁、为什么、改了哪些
  state.json          反思簿记（每会话读到哪、上次运行日）</pre>
</section>

<section id="s06"><h2><span class="num">06</span>关系与边界</h2>
<ul>
<li><b>不是 RAG / 无向量库</b>：全部是文件 + 关键词/BM25 + LLM 挑选；可 grep、可人读、可版本化。</li>
<li><b>只对 queen 生效</b>：worker 无记忆，每次从头；它们通过 tracker / report 通信。</li>
<li><b>三层知识各司其职</b>：notes=结论、timeline=日期条目、past=原话片段；不要用 notes 存流水账，也不要用 past 回答"几次/何时"。</li>
<li><b>写入门控</b>：短反思每 {d['reflection']['every_turns']} 回合、长反思去重；owner 手写文件不可被覆盖；soul 默认 review 需审批；证据必须逐字。</li>
<li><b>隐私边界</b>：这些文件都在本机 <code>$HIVE_HOME</code> 下；没有云端记忆同步。</li>
</ul>
<div class="callout info"><b>一句话</b>：memory 是「她查得到的笔记」，timeline 是「她查得到的日历」，past conversations 是「她翻得到的聊天记录」，recall 是「此刻把哪几条拿到眼前」，soul 是「她每天写的自我小结」。</div>
</section>

<section id="s07"><h2><span class="num">07</span>代码索引</h2>
{table(["模块", "文件", "内容"], file_rows, widths=["18%", "42%", "40%"])}
</section>

<section id="s08"><h2><span class="num">08</span>维护与复用</h2>
<ol>
<li><b>重算</b>：<code>python3 go_hive/scripts/gen_memory_doc.py</code>（写 <code>memory-and-soul.html</code> + <code>memory-and-soul.json</code>）。</li>
<li>数字全部现场读取：限额、反思节奏、recall 模式与等待、TOP_K/字符预算、timeline 批量/冷却、soul 段落与默认值；改代码后重跑即可。</li>
<li><b>相关页</b>：<a href="loop-vocabulary.html">Hive 术语表</a> · <a href="event-bus.html">Event Bus</a> · <a href="hive-concepts-inventory.html">概念清单</a> · <a href="hive-core-designs.html">核心机制调研</a> · <a href="../../docs/memory-benchmark.md">memory-benchmark.md（LongMemEval）</a> · <a href="../../docs/key_concepts/queen.md">key_concepts/queen.md</a>。</li>
</ol>
</section>

<footer>
<p>生成器：<code>go_hive/scripts/gen_memory_doc.py</code> · 数据：<a href="memory-and-soul.json">memory-and-soul.json</a> · 基线：<code>core @ {ESC(d['baseline'])}</code> · 生成时间：{ESC(d['generated_at'])}</p>
<p>相关：<a href="loop-vocabulary.html">术语表</a> · <a href="event-bus.html">Event Bus</a> · <a href="hive-concepts-inventory.html">概念清单</a> · <a href="module-interfaces.html">接口不变量</a></p>
</footer>
</div></body></html>"""


def main() -> None:
    data = {
        "schema": "hive-memory-soul/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M") + " CST",
        "baseline": git_head(),
        "stores": [{"scope": a, "dir": b, "purpose": c} for a, b, c in STORES],
        "layers": [{"layer": a, "question": b, "what": c} for a, b, c in LAYERS],
        **scrape(),
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    OUT_HTML.write_text(build(data))
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")
    print(f"wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"memory={data['memory']} recall={data['recall']} modes={data['recall_modes']} "
          f"past_top_k={data['past']['top_k']} soul_sections={len(data['soul']['sections'])}")


if __name__ == "__main__":
    main()
