#!/usr/bin/env python3
"""Generate the reusable channel-plugin semantics reference.

Outputs:
  - go_hive/docs/channel-plugin-semantics.html
  - go_hive/docs/channel-plugin-semantics.json

This is a reference artifact for the Python Hive ChannelHost API vs the Go
stdio channel protocol. It is not an implementation-status claim. S-3 remains
the registered discovery gap: Go does not load Python hive.channels entry
points.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "channel-plugin-semantics.html"
OUT_JSON = REPO / "go_hive" / "docs" / "channel-plugin-semantics.json"
ESC = lambda value: html.escape(str(value), quote=True)


def seq(actors, steps):
    """Render a compact ASCII sequence diagram with aligned lifelines.

    actors: [(name, x), ...]
    steps: [(from, to, label), ("note", actor, text), "blank", ...]
    """
    xs = {name: x for name, x in actors}
    width = max(x + len(name) for name, x in actors)
    header = [" "] * width
    for name, x in actors:
        for i, char in enumerate(name):
            header[x + i] = char
    lines = ["".join(header).rstrip()]
    bars = [" "] * width
    for x in xs.values():
        bars[x] = "|"
    lines.append("".join(bars).rstrip())
    for step in steps:
        if step == "blank":
            lines.append("")
            continue
        if step[0] == "note":
            _, actor, text = step
            lines.append((" " * xs[actor] + "| " + text).rstrip())
            continue
        frm, to, label = step
        xf, xt = xs[frm], xs[to]
        if xf < xt:
            inner = xt - xf - 1
            label_part = "-- " + label + " "
            n = inner - len(label_part) - 1
            if n < 1:
                raise ValueError(f"sequence label too long: {label!r}")
            lines.append((" " * xf + "|" + label_part + "-" * n + ">|").rstrip())
        else:
            inner = xf - xt - 1
            label_part = "<-- " + label + " "
            n = inner - len(label_part)
            if n < 1:
                raise ValueError(f"sequence label too long: {label!r}")
            lines.append((" " * xt + "|" + label_part + "-" * n + "|").rstrip())
    return "\n".join(lines)


DATA = {
    "schema_version": 1,
    "feature": "channel-plugin-semantics",
    "status": "reference",
    "title": "Channel 插件语义：Python entry points vs Go stdio",
    "scope": "Python Hive ChannelHost / hive.channels vs go_hive hive-channel/1",
    "verdict": "词汇与对象模型对齐；同名自动发现已对齐（桥接扫描），加载、传输、错误、订阅和交付契约不完全一致。",
    "summary": [
        "Python Hive 通过 importlib.metadata.entry_points(group=\"hive.channels\") 发现插件，在同一进程内导入并实例化 Channel。",
        "go_hive 通过 configuration.json 的 channels.<name>.command 启动子进程，通过逐行 JSON-RPC 说话；enabled 且无 command/entry_point 时按 section 名经内嵌 bridge 惰性发现同名已安装 hive.channels entry point（按 interpreter/python_path/env 缓存），纯 command 配置不启动 Python。",
        "方法名、部分参数和 QueenOutput.kind 是有意对齐的；但 unsubscribe 参数、subscribe 返回、输出 seq/背压、files 类型和错误模型不同。",
        "因此 Python 插件不能原样在 Go 端口运行；要复用必须有一个 Python 适配器，或把渠道按 Go 协议重写。",
        "S-3 是已登记的已知差异，不是当前路由或配置错误。",
    ],
    "literal": {
        "python": "hive.channels",
        "go": "hive-channel/1",
        "shared": "hive",
        "explanation": "前者是 entry-point group 名，后者是 stdio 协议版本；不是别名，也不是逐字对应。",
    },
    "at_a_glance": [
        {"dimension": "发现", "python": "importlib.metadata.entry_points(group=\"hive.channels\") 扫描已安装包", "go": "读 channels.<name>.enabled；无显式 command/entry_point 时按 section 名经 bridge --list 惰性发现同名 entry point", "same": "部分（发现语义对齐，进程边界不同）"},
        {"dimension": "加载", "python": "导入 factory，在 Hive 进程内实例化 Channel", "go": "exec.Command 起一个子进程", "same": "否"},
        {"dimension": "生命周期", "python": "Channel.start() / stop() 协程", "go": "hello -> start -> stop 的 JSON-RPC 请求", "same": "概念对齐，机制不同"},
        {"dimension": "传输", "python": "直接 await ChannelHost 方法", "go": "stdin/stdout 一行一个 JSON 对象，JSON-RPC 2.0 形状", "same": "否"},
        {"dimension": "隔离", "python": "插件崩溃可能影响 Hive 进程", "go": "插件崩溃只影响子进程", "same": "否"},
        {"dimension": "语言", "python": "Python 包", "go": "任何能执行并说协议的进程", "same": "否"},
        {"dimension": "配置", "python": "channels.<name> section + entry point", "go": "channels.<name> section + command/args 或同名 entry point", "same": "section 语义接近；同名发现已对齐"},
        {"dimension": "状态目录", "python": "$HIVE_HOME/channels/<name>", "go": "StateRoot/<name>（serve 时即 $HIVE_HOME/channels/<name>）", "same": "路径语义接近，类型不同"},
    ],
    "methods": [
        {
            "name": "open_session",
            "python": "async open_session(queen_id, *, session_id=None, title=None) -> str；resume/newest successor/new/claim/title",
            "go": "params {queen_id, session_id?, title?} -> result {session_id}；backend 注释明确对齐 upstream",
            "verdict": "对齐",
            "note": "行为意图相同；Python 抛 ChannelError，Go 返回 JSON-RPC error + data.kind。",
        },
        {
            "name": "send",
            "python": "async send(session_id, text, *, images: Sequence[bytes]=(), display_text=None, correlation_id=None) -> str",
            "go": "params {session_id, text, images?: [base64], display_text?, correlation_id?} -> result {session_id}",
            "verdict": "对齐（图片近似）",
            "note": "文本发送对齐；Python 收 bytes，Go 收 base64 字符串；Go 另有 8 张/4 MiB/8 MiB 限制，且不做 Pillow 缩放。",
        },
        {
            "name": "subscribe",
            "python": "subscribe(session_id, handler) -> None；再次订阅替换旧 handler；输出通过回调到达",
            "go": "params {session_id} -> result {subscription_id}；再次订阅替换旧订阅；输出走 output notification",
            "verdict": "对齐（接口不同）",
            "note": "订阅意图和替换语义一致；Go 多出 subscription_id；输出信封多出 subscription_id 和 seq，队列/丢帧另算。",
        },
        {
            "name": "unsubscribe",
            "python": "unsubscribe(session_id) -> None",
            "go": "params {subscription_id} -> result {}",
            "verdict": "近似（API 键不同）",
            "note": "这是最明确的 API 差异：Python 按 session 取消，Go 按 subscription 取消。适配器必须保存 session_id -> subscription_id；行为和上游矩阵一样记为 approximate，不是完全一致。",
        },
        {
            "name": "set_title",
            "python": "set_title(session_id, title)；空标题清除，source=user",
            "go": "params {session_id, title} -> result {}",
            "verdict": "对齐",
            "note": "错误文案/载体不同；空标题清除、source=user 语义一致。",
        },
        {
            "name": "judge",
            "python": "async judge(question, state, *, criteria=None) -> float | None",
            "go": "params {question, state, criteria?} -> result {probability: float | null}",
            "verdict": "对齐",
            "note": "None 对应 null；judge 不可用的日志/错误行为不是同一套异常契约。",
        },
    ],
    "outputs": [
        {"field": "kind", "python": "message / question / error / files / idle", "go": "同名五种", "verdict": "词汇一致"},
        {"field": "session_id", "python": "有", "go": "有", "verdict": "一致"},
        {"field": "text", "python": "str，默认空", "go": "string", "verdict": "一致"},
        {"field": "questions", "python": "list[{id,prompt,options?}]", "go": "[]map[string]any", "verdict": "形状一致"},
        {"field": "files", "python": "list[Path]，session data/attachments 副本", "go": "[]string 绝对路径", "verdict": "语义接近，类型不同"},
        {"field": "subscription_id", "python": "无（handler 绑定 session）", "go": "输出信封有", "verdict": "Go 扩展"},
        {"field": "seq", "python": "无", "go": "每订阅从 1 递增；gap 表示丢帧", "verdict": "Go 扩展，交付保证不同"},
    ],
    "delivery": [
        {"aspect": "顺序", "python": "handler 一次一个，按顺序", "go": "每订阅一个 goroutine，按顺序", "same": "意图一致"},
        {"aspect": "背压", "python": "handler 抛错只记日志，后续输出继续", "go": "有界队列 256，满时丢最旧；seq 出现 gap", "same": "否"},
        {"aspect": "再次订阅", "python": "替换同一 session 的旧 handler", "go": "替换同一 session 的旧订阅", "same": "意图一致"},
        {"aspect": "取消", "python": "按 session_id", "go": "按 subscription_id", "same": "否"},
    ],
    "config": [
        {"item": "channel section", "python": "configuration.json 的 channels.<name>", "go": "同一 section；hello.config 传 map", "same": "是"},
        {"item": "state_dir", "python": "$HIVE_HOME/channels/<name>，Path，属性惰性创建", "go": "StateRoot/<name>；启动前 MkdirAll，hello 传字符串", "same": "路径语义接近"},
        {"item": "discovery", "python": "entry point 名；安装包即出现", "go": "config key；必须有 command", "same": "否"},
        {"item": "命令/参数", "python": "无（in-process）", "go": "command/args/cwd/env", "same": "Go 专属"},
    ],
    "sequence_matrix": [
        {"step": "启动", "python": "start_channels() 扫描 entry points；工厂(ChannelHost) 返回 Channel；await start()", "go": "读 channels.<name>；exec.Command 起进程；hello → start", "same": "概念对齐，机制不同"},
        {"step": "入站", "python": "channel → ChannelHost.send → SessionManager → Queen", "go": "plugin → send JSON-RPC → SessionBackend → Queen", "same": "意图一致"},
        {"step": "订阅", "python": "subscribe(session_id, handler)；回调 QueenOutput", "go": "subscribe → subscription_id；output notification", "same": "近似，接口/交付不同"},
        {"step": "标题/判定", "python": "set_title(session_id, title)；judge(question, state) → float | None", "go": "set_title；judge → {probability: float | null}", "same": "基本一致"},
        {"step": "取消", "python": "unsubscribe(session_id)", "go": "unsubscribe(subscription_id)", "same": "近似（API 键不同）"},
        {"step": "停机", "python": "await channel.stop()；ChannelHost.close()", "go": "stop RPC；进程退出/超时杀进程", "same": "概念对齐"},
    ],
    "sequences": [
        {
            "id": "S1",
            "title": "Python：发现 → 实例化 → start",
            "actors": "hive serve · importlib.metadata · channel package · ChannelHost",
            "diagram": seq(
                [("hive serve", 0), ("importlib.metadata", 26), ("channel package", 54), ("ChannelHost", 78)],
                [
                    ("hive serve", "importlib.metadata", "start_channels()"),
                    ("importlib.metadata", "channel package", "entry_points(...)"),
                    ("importlib.metadata", "hive serve", "[EntryPoint...]"),
                    ("hive serve", "channel package", "load()(ChannelHost)"),
                    ("channel package", "hive serve", "Channel"),
                    ("hive serve", "channel package", "start()"),
                    ("channel package", "ChannelHost", "open_session"),
                    ("channel package", "ChannelHost", "send"),
                    ("channel package", "ChannelHost", "subscribe"),
                    ("ChannelHost", "channel package", "QueenOutput"),
                    ("ChannelHost", "channel package", "handler(output)"),
                ],
            ),
            "note": "入口由 entry point 自动发现；ChannelHost 是进程内活对象；没有 subscription_id，unsubscribe 按 session_id。",
        },
        {
            "id": "S2",
            "title": "Python：一条入站消息与回信",
            "actors": "chat app · channel · ChannelHost · SessionManager · Queen",
            "diagram": seq(
                [("chat app", 0), ("channel", 22), ("ChannelHost", 46), ("SessionManager", 70), ("Queen", 96)],
                [
                    ("chat app", "channel", "inbound"),
                    ("channel", "ChannelHost", "open_session"),
                    ("ChannelHost", "SessionManager", "create/resume"),
                    ("SessionManager", "ChannelHost", "session_id"),
                    ("channel", "ChannelHost", "subscribe"),
                    ("channel", "ChannelHost", "send"),
                    ("ChannelHost", "SessionManager", "deliver"),
                    ("SessionManager", "Queen", "run turn"),
                    ("Queen", "SessionManager", "events"),
                    ("SessionManager", "ChannelHost", "QueenOutput"),
                    ("ChannelHost", "channel", "handler(output)"),
                    ("channel", "chat app", "output"),
                ],
            ),
            "note": "send 返回的 session_id 可能因 fork/successor 变化，channel 必须更新；question 的下一步消息就是回答；files 是 Path；输出 kind 为 message/question/error/files/idle。",
        },
        {
            "id": "S3",
            "title": "Go：stdio 插件启动 → 请求 → output → stop",
            "actors": "hive serve/host · plugin process · Queen",
            "diagram": seq(
                [("hive serve/host", 0), ("plugin process", 28), ("Queen", 62)],
                [
                    ("hive serve/host", "plugin process", "exec.Command"),
                    ("hive serve/host", "plugin process", "hello"),
                    ("plugin process", "hive serve/host", "hello result"),
                    ("hive serve/host", "plugin process", "start"),
                    ("plugin process", "hive serve/host", "started"),
                    ("plugin process", "hive serve/host", "open_session"),
                    ("hive serve/host", "plugin process", "session_id"),
                    ("plugin process", "hive serve/host", "subscribe"),
                    ("hive serve/host", "plugin process", "subscription_id"),
                    ("plugin process", "hive serve/host", "send"),
                    ("hive serve/host", "plugin process", "session_id"),
                    ("hive serve/host", "Queen", "deliver"),
                    ("Queen", "hive serve/host", "events"),
                    ("hive serve/host", "plugin process", "output {seq}"),
                    ("hive serve/host", "plugin process", "stop"),
                    ("plugin process", "hive serve/host", "stopped"),
                ],
            ),
            "note": "Go 的 hello/start/stop 是 host→plugin；open_session/send/subscribe 是 plugin→host；output 是 host→plugin 通知。host 在内部把请求转给 SessionBackend，图中省略。帧是一行一个 JSON 对象。",
        },
        {
            "id": "S4",
            "title": "Python 适配器：复用原插件",
            "actors": "Go host · adapter process · importlib.metadata · Python plugin",
            "diagram": seq(
                [("Go host", 0), ("adapter process", 22), ("importlib.metadata", 48), ("Python plugin", 80)],
                [
                    ("Go host", "adapter process", "hello/start"),
                    ("adapter process", "importlib.metadata", "entry_points"),
                    ("importlib.metadata", "adapter process", "[EntryPoint...]"),
                    ("adapter process", "Python plugin", "factory(proxy_host)"),
                    ("Python plugin", "adapter process", "Channel"),
                    ("adapter process", "Python plugin", "start()"),
                    ("Python plugin", "adapter process", "open_session/send"),
                    ("adapter process", "Go host", "JSON-RPC"),
                    ("Go host", "adapter process", "output"),
                    ("adapter process", "Python plugin", "handler(output)"),
                    ("Go host", "adapter process", "stop"),
                    ("adapter process", "Python plugin", "stop()"),
                    ("Python plugin", "adapter process", "{}"),
                ],
            ),
            "note": "适配器是双向翻译层：session_id ↔ subscription_id、bytes ↔ base64、Exception ↔ JSON-RPC data.kind、回调 ↔ output notification。不是沙箱，也不能让插件直接访问 Go 对象。",
        },
        {
            "id": "S5",
            "title": "Python：控制面（title / judge / unsubscribe）",
            "actors": "Python channel · ChannelHost",
            "diagram": seq(
                [("Python channel", 0), ("ChannelHost", 30)],
                [
                    ("Python channel", "ChannelHost", "set_title"),
                    ("ChannelHost", "Python channel", "ok"),
                    ("Python channel", "ChannelHost", "judge"),
                    ("ChannelHost", "Python channel", "float | null"),
                    ("Python channel", "ChannelHost", "unsubscribe(session_id)"),
                    ("note", "ChannelHost", "handler 不再收到该 session 输出"),
                ],
            ),
            "note": "Python 的 unsubscribe 接收 session_id；judge 返回 float 或 None；set_title 的空标题表示清除。",
        },
        {
            "id": "S6",
            "title": "Go：控制面（title / judge / unsubscribe）",
            "actors": "plugin process · hive serve/host",
            "diagram": seq(
                [("plugin process", 0), ("hive serve/host", 40)],
                [
                    ("plugin process", "hive serve/host", "set_title"),
                    ("hive serve/host", "plugin process", "{}"),
                    ("plugin process", "hive serve/host", "judge"),
                    ("hive serve/host", "plugin process", "{probability}"),
                    ("plugin process", "hive serve/host", "unsubscribe {subscription_id}"),
                    ("note", "hive serve/host", "output notification 停止"),
                ],
            ),
            "note": "Go 的 unsubscribe 接收 subscription_id；judge 的 null 对应 Python None；set_title 同样用空标题清除。",
        },
    ],
    "errors": [
        {"case": "no queen", "python": "ChannelError(\"No queen ...\")", "go": "JSON-RPC error data.kind=no_queen"},
        {"case": "no session", "python": "ChannelError(\"No session ...\")", "go": "data.kind=no_session"},
        {"case": "session locked", "python": "ChannelError(\"Session ... locked ...\")", "go": "data.kind=session_locked"},
        {"case": "queen unavailable", "python": "ChannelError(\"The queen ... can't be started\")", "go": "data.kind=queen_unavailable"},
        {"case": "bad params", "python": "ValueError / TypeError", "go": "data.kind=invalid_params（或 -32602）"},
        {"case": "unknown method", "python": "AttributeError / factory mismatch", "go": "-32601 + data.kind=invalid_params"},
    ],
    "adapter_rules": [
        "若要复用 Python channel：适配器进程用 importlib.metadata.entry_points(group=\"hive.channels\") 加载 factory，再把上游 ChannelHost 调用翻译成 Go 的 JSON-RPC。",
        "必须维护 session_id -> subscription_id 映射；Go 的 unsubscribe 不接受 session_id。",
        "把 Python bytes 图片编码成 base64 放入 images；Go 端解码后仍是 bytes 语义。",
        "把 Python 异常映射成 JSON-RPC error；用 data.kind 保留 no_queen/no_session/session_locked/queen_unavailable/invalid_params/internal。",
        "把 Python handler 回调翻译成 output notification；保留 kind/text/questions/files；必要时补 subscription_id/seq。",
        "处理 seq gap 和 256 队列 drop-oldest；不能假设输出一定不丢。",
        "插件启动顺序是 hello -> start -> stop；Python 的 start()/stop() 协程要包在这两个 RPC 里。",
        "配置只传 channels.<name> section；不要依赖 Python ChannelHost 的 manager、session 对象或进程内全局状态。",
        "Go 端不会扫描 site-packages；entry point 发现必须由适配器自己完成，或改成 Go 原生渠道。",
    ],
    "reuse": [
        "需要兼容现有 Python 渠道插件：写 Python 适配器进程，配置 channels.<name>.command 指向它。",
        "需要纯 Go/无 Python 运行时：按 hive-channel/1 重写渠道；可复用协议和 QueenOutput 词汇，但不能复用 Channel 类。",
        "只需要最小可用渠道：先实现 open_session/send/subscribe/unsubscribe/set_title 五条；judge 可选。",
        "如果只验证 Go 宿主：用 fake stdio plugin 覆盖 hello/start/stop/output/error；不要把它当成真实渠道 E2E。",
    ],
    "limits": [
        "Go start/stop 默认 30s；handshake 10s；普通调用 60s。",
        "Go frame 上限 16 MiB；图片 8 张/4 MiB 单张/8 MiB 总计。",
        "Go 订阅队列 256，满时丢最旧；seq 从 1 递增。",
        "Python start 预算 30s；handler 抛错只记日志。",
        "state_dir 都是 $HIVE_HOME/channels/<name> 语义。",
    ],
    "open_questions": [
        "是否给 Go unsubscribe 增加 session_id 别名，以降低 Python 插件迁移成本？",
        "是否把 seq/drop-oldest 写进 Python 契约，或让 Go 改成阻塞/无丢帧？",
        "files 是否统一为 path 还是 URI？当前 Python 是 Path，Go 是绝对路径字符串。",
        "是否值得在 Go 内嵌 Python 适配器，还是坚持 stdio 外部适配器？",
        "S-3 是否只登记，还是在后续版本实现 entry-point 发现桥？",
        "错误 data.kind 是否作为稳定公共契约发布？",
    ],
    "sources": [
        {"path": "go_hive/docs/channels-host.html", "use": "existing comprehensive channels host design and consistency matrix; this page is the focused semantic reference"},
        {"path": "core/framework/server/channels.py", "use": "ChannelHost, QueenOutput, start_channels, entry point group, state_dir/config"},
        {"path": "go_hive/go-hive/internal/channels/doc.go", "use": "stdio protocol, hello/start/stop, plugin methods, outputs, errors, queue semantics"},
        {"path": "go_hive/go-hive/internal/channels/protocol.go", "use": "ProtocolVersion hive-channel/1; params/results; Output fields"},
        {"path": "go_hive/go-hive/internal/channels/subscription.go", "use": "subscribe replacement, subscription_id, unsubscribe"},
        {"path": "go_hive/go-hive/internal/server/adapters_channels.go", "use": "Go backend parity for open_session/send/subscribe/set_title/judge"},
        {"path": "go_hive/go-hive/internal/channels/host.go", "use": "no command / S-3 adapter message; config/state_dir/hello"},
        {"path": "go_hive/docs/reports/package-parity-20261125.md", "use": "S-3 registered gap"},
    ],
}


def render_html(data: dict) -> str:
    def lis(items):
        return "".join(f"<li>{ESC(x)}</li>" for x in items)

    glance_rows = "".join(
        f"<tr><td>{ESC(x['dimension'])}</td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td><td>{ESC(x['same'])}</td></tr>"
        for x in data["at_a_glance"]
    )
    method_rows = "".join(
        f"<tr><td><code>{ESC(x['name'])}</code></td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td>"
        f"<td>{ESC(x['verdict'])}</td><td>{ESC(x['note'])}</td></tr>"
        for x in data["methods"]
    )
    output_rows = "".join(
        f"<tr><td><code>{ESC(x['field'])}</code></td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td><td>{ESC(x['verdict'])}</td></tr>"
        for x in data["outputs"]
    )
    delivery_rows = "".join(
        f"<tr><td>{ESC(x['aspect'])}</td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td><td>{ESC(x['same'])}</td></tr>"
        for x in data["delivery"]
    )
    config_rows = "".join(
        f"<tr><td>{ESC(x['item'])}</td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td><td>{ESC(x['same'])}</td></tr>"
        for x in data["config"]
    )
    error_rows = "".join(
        f"<tr><td>{ESC(x['case'])}</td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td></tr>"
        for x in data["errors"]
    )
    sequence_rows = "".join(
        f"<tr><td>{ESC(x['step'])}</td><td>{ESC(x['python'])}</td><td>{ESC(x['go'])}</td><td>{ESC(x['same'])}</td></tr>"
        for x in data["sequence_matrix"]
    )
    sequence_blocks = "".join(
        f"""<div class="seqcard"><div class="seqhead"><span class="seqid">{ESC(x['id'])}</span><h3>{ESC(x['title'])}</h3></div>
<p class="seqactors">{ESC(x['actors'])}</p>
<pre class="seq">{ESC(x['diagram'])}</pre>
<p class="seqnote">{ESC(x['note'])}</p></div>"""
        for x in data["sequences"]
    )
    source_items = "".join(
        f"<li><code>{ESC(x['path'])}</code> — {ESC(x['use'])}</li>" for x in data["sources"]
    )
    meta = (
        f"<span>状态：<b>{ESC(data['status'])}</b></span>"
        f"<span>方法：<b>{len(data['methods'])}</b></span>"
        f"<span>输出字段：<b>{len(data['outputs'])}</b></span>"
        f"<span>序列：<b>{len(data['sequences'])}</b></span>"
        f"<span>范围：<b>{ESC(data['scope'])}</b></span>"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>channel-plugin-semantics · Python entry points vs Go stdio</title>
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}}
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}}
a{{color:var(--accent2);text-decoration:none}} a:hover{{text-decoration:underline}}
.wrap{{max-width:1380px;margin:0 auto;padding:44px 26px 80px}}
header{{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}}
.eyebrow{{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}}
h1{{font-size:30px;line-height:1.25;margin:10px 0;letter-spacing:-.02em}} h1 span{{color:var(--accent)}}
.lede{{color:var(--muted);max-width:1120px;font-size:15px}} .meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px}} .meta b{{color:var(--text)}}
section{{margin:38px 0}} h2{{font-size:22px;margin:0 0 8px}} h2 .num{{color:var(--accent);font-size:14px;margin-right:8px}} h3{{font-size:15.5px;margin:16px 0 8px;color:#cfdae6}}
.seqcard{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:14px;margin:16px 0}}
.seqhead{{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}} .seqhead h3{{margin:0}} .seqid{{font:700 11px/1 ui-monospace,monospace;color:var(--accent);border:1px solid #3d3013;background:#1a150a;border-radius:5px;padding:4px 6px}}
.seqactors{{color:var(--muted);font-size:12px;margin:5px 0 8px}}
pre.seq{{background:#080c11;border-color:#1b2734;font-size:11.5px;line-height:1.45}}
.seqnote{{color:#b9c7d6;font-size:12.5px;margin:9px 0 0}}
p{{color:#c6d2df;margin:8px 0}} .sub{{color:var(--muted);font-size:12.5px}}
.grid{{display:grid;gap:12px}} .g2{{grid-template-columns:repeat(2,minmax(0,1fr))}} .g3{{grid-template-columns:repeat(3,minmax(0,1fr))}} .grid>*{{min-width:0}}
@media(max-width:1000px){{.g3{{grid-template-columns:repeat(2,minmax(0,1fr))}}}} @media(max-width:560px){{.g3,.g2{{grid-template-columns:1fr}}.wrap{{padding:30px 16px 60px}}h1{{font-size:24px}}}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0}} .card .k{{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}} .card .d{{color:var(--muted);font-size:12px;margin-top:5px}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}}
table{{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}} th,td{{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word}} th{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1}} tr:hover td{{background:#121a25}} tr:last-child td{{border-bottom:0}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}}
pre{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2}}
.pill{{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal;margin:1px 2px 1px 0}} .pill.ok{{color:var(--ok);border-color:#1d3b26;background:#0f1a13}} .pill.warn{{color:var(--warn);border-color:#3d3013;background:#1a150a}} .pill.bad{{color:var(--bad);border-color:#3d1d1d;background:#1a0f0f}}
.callout{{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4}} .callout.info{{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}} .callout.bad{{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7}}
ul,ol{{margin:7px 0 7px 20px;padding:0}} li{{margin:4px 0;color:#c6d2df}} footer{{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}}
@media(max-width:560px){{table{{font-size:12px}}th,td{{padding:7px 6px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}}}
</style></head><body><div class="wrap">
<header><div class="eyebrow">GO_HIVE · CHANNEL PLUGIN SEMANTICS · REFERENCE</div>
<h1>Channel 插件语义 <span>Python entry points vs Go stdio</span></h1>
<p class="lede">把 Python Hive 的 <code>hive.channels</code> / <code>ChannelHost</code> 与 go_hive 的 <code>hive-channel/1</code> stdio 协议逐项对齐，区分“词汇一致”与“语义一致”。这是可复用资料，不是实现状态证明；S-3 仍是已登记差异。</p>
<div class="meta">{meta}</div>
<div class="callout bad"><b>结论：</b>{ESC(data['verdict'])}</div>
</header>

<section id="summary"><h2><span class="num">00</span>一句话结论</h2>
<div class="grid g2"><div class="card"><div class="k">Python</div><p><code>hive.channels</code> + <code>importlib.metadata.entry_points</code>；进程内 <code>ChannelHost</code> 对象；直接 await 方法。</p></div><div class="card"><div class="k">Go</div><p><code>channels.&lt;name&gt;.command</code> + <code>exec.Command</code>；子进程；<code>hive-channel/1</code> 逐行 JSON-RPC；无显式 command/entry_point 时按 section 名经内嵌 bridge 惰性发现已安装 entry point（按 interpreter/python_path/env 缓存）。</p></div></div>
<div class="callout info"><b>字面：</b><code>{ESC(data['literal']['python'])}</code> 与 <code>{ESC(data['literal']['go'])}</code> 只共享 <code>{ESC(data['literal']['shared'])}</code>；前者是发现组名，后者是协议版本，不是别名。</div>
<div class="callout info"><b>配套文档：</b>宿主设计、完整链路/协议和一致性矩阵见 <a href="channels-host.html">channels-host.html</a>；本页只做 Python/Go 语义对照，不重复宿主实现方案。</div>
<ul>{lis(data['summary'])}</ul></section>

<section id="glance"><h2><span class="num">01</span>两套机制总览</h2>
<div class="tablewrap"><table><thead><tr><th style="width:14%">维度</th><th style="width:38%">Python Hive</th><th style="width:38%">go_hive</th><th style="width:10%">一致？</th></tr></thead><tbody>{glance_rows}</tbody></table></div></section>

<section id="methods"><h2><span class="num">02</span>方法逐项对比</h2>
<p class="sub">方法名/参数名有对齐；行为是否一致要看表里的 verdict，不要只看名字。</p>
<div class="tablewrap"><table><thead><tr><th style="width:11%">方法</th><th style="width:28%">Python ChannelHost</th><th style="width:28%">Go protocol</th><th style="width:10%">判定</th><th style="width:23%">说明</th></tr></thead><tbody>{method_rows}</tbody></table></div>
<div class="callout bad"><b>最硬的差异：</b><code>unsubscribe</code> Python 按 <code>session_id</code>，Go 按 <code>subscription_id</code>；<code>subscribe</code> Python 返回 None，Go 返回 subscription_id。和 <code>channels-host.html</code> 的矩阵口径一致：取消订阅记为 <b>approximate</b>。</div></section>

<section id="outputs"><h2><span class="num">03</span>QueenOutput / 输出交付</h2>
<div class="tablewrap"><table><thead><tr><th style="width:14%">字段</th><th style="width:30%">Python <code>QueenOutput</code></th><th style="width:36%">Go <code>Output</code> / envelope</th><th style="width:20%">判定</th></tr></thead><tbody>{output_rows}</tbody></table></div>
<h3>交付语义</h3>
<div class="tablewrap"><table><thead><tr><th style="width:16%">维度</th><th style="width:32%">Python</th><th style="width:38%">Go</th><th style="width:14%">一致？</th></tr></thead><tbody>{delivery_rows}</tbody></table></div>
<div class="callout info"><b>kinds：</b><code>message</code>、<code>question</code>、<code>error</code>、<code>files</code>、<code>idle</code> 五种词汇一致；<code>question</code> 的下一步消息回答、<code>idle</code> 可忽略等语义也一致。差异在 <code>files</code> 类型、<code>seq</code>、队列丢帧和取消键。</div></section>

<section id="config"><h2><span class="num">04</span>配置、state_dir 与错误</h2>
<div class="tablewrap"><table><thead><tr><th style="width:16%">项</th><th style="width:32%">Python</th><th style="width:38%">Go</th><th style="width:14%">一致？</th></tr></thead><tbody>{config_rows}</tbody></table></div>
<h3>错误模型</h3>
<div class="tablewrap"><table><thead><tr><th style="width:16%">场景</th><th style="width:38%">Python</th><th style="width:46%">Go</th></tr></thead><tbody>{error_rows}</tbody></table></div>
<p><b>state_dir：</b>两者都是 <code>$HIVE_HOME/channels/&lt;name&gt;</code> 语义；Python 是惰性创建的 <code>Path</code>，Go 在启动前创建并把字符串放进 <code>hello.state_dir</code>。 <b>config：</b>两者都是 <code>configuration.json</code> 的 <code>channels.&lt;name&gt;</code> section；Go 通过 <code>hello.config</code> 传 map。</p></section>

<section id="sequences"><h2><span class="num">05</span>交互序列图</h2>
<p class="sub">同一套“发现 → 订阅 → 入站消息 → 输出 → 停机”流程，分别画 Python 进程内、Go stdio、以及 Python 适配器路径。箭头方向表示调用/通知方向，不表示网络层级。</p>
<div class="tablewrap"><table><thead><tr><th style="width:10%">阶段</th><th style="width:38%">Python 进程内</th><th style="width:38%">Go stdio</th><th style="width:14%">判定</th></tr></thead><tbody>{sequence_rows}</tbody></table></div>
{sequence_blocks}
<div class="callout info"><b>读图要点：</b>S1/S2 是 Python 的“对象调用”视角；S3 是 Go 的“请求/通知”视角；S4 把两者接起来。Go 的 <code>output</code> 是 host→plugin 通知，不是 plugin→host 请求；Python 的 <code>handler</code> 是 ChannelHost 回调，不是 RPC。</div></section>

<section id="adapter"><h2><span class="num">06</span>适配器 / 复用规则</h2>
<ol>{lis(data['adapter_rules'])}</ol>
<h3>复用路线</h3><ul>{lis(data['reuse'])}</ul>
<h3>限额</h3><ul>{lis(data['limits'])}</ul></section>

<section id="s3"><h2><span class="num">07</span>S-3 状态与来源</h2>
<div class="callout bad"><b>S-3：</b>Go 只用子进程承载插件，不把 Python 插件加载进 Go 进程；enabled 且无 <code>command</code>/<code>entry_point</code> 时按 section 名经内嵌 bridge 惰性发现同名已安装 entry point，找不到才报 “no command or entry_point configured”。同名发现语义已对齐，加载与进程边界仍是差异，不是 stdio 协议本身的错误。</div>
<h3>来源</h3><ul>{source_items}</ul>
<h3>待拍板</h3><ul>{lis(data['open_questions'])}</ul></section>

<footer>channel-plugin-semantics · Python entry points vs Go stdio · 由 <code>go_hive/scripts/gen_channel_plugin_semantics.py</code> 生成；<code>--check</code> 防漂移 · reference 不等于 implemented</footer>
</div></body></html>
"""


def validate(data: dict) -> None:
    for key in ("methods", "outputs", "at_a_glance", "delivery", "config", "errors", "sequences", "sequence_matrix", "adapter_rules", "reuse", "limits", "sources", "open_questions"):
        if not data.get(key):
            raise ValueError(f"missing section {key}")
    names = [x["name"] for x in data["methods"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate method name")
    seq_ids = [x["id"] for x in data["sequences"]]
    if len(seq_ids) != len(set(seq_ids)):
        raise ValueError("duplicate sequence id")
    allowed = {"open_session", "send", "subscribe", "unsubscribe", "set_title", "judge"}
    if set(names) != allowed:
        raise ValueError(f"method set mismatch: {sorted(set(names) ^ allowed)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    json_text = json.dumps(DATA, ensure_ascii=False, indent=2) + "\n"
    html_text = render_html(DATA)
    validate(DATA)
    if args.check:
        drift = []
        for path, expected in ((OUT_JSON, json_text), (OUT_HTML, html_text)):
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path))
        if drift:
            print("channel-plugin-semantics: DRIFT: " + ", ".join(drift))
            return 1
        print(
            f"channel-plugin-semantics: OK ({len(DATA['methods'])} methods, "
            f"{len(DATA['outputs'])} output fields)"
        )
        return 0
    OUT_JSON.write_text(json_text, encoding="utf-8")
    OUT_HTML.write_text(html_text, encoding="utf-8")
    print(f"channel-plugin-semantics: wrote {OUT_HTML} and {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
