# Computer-use Bridge（go_hive）架构设计

> 状态：**design only**（2026-12-07）。本文只做设计，不含实现；任何“已实现/已通过”的说法都需要独立证据。
> 基线：`go_hive` main（browserbridge L3a 之后）。
> 参考：`go_hive/browserbridge/`（Browser Bridge 架构）、`go_hive/docs/computer-use-port.json`（2026-11-23 评估，结论是“以后做 opt-in native sidecar”）。
> 底层：Cua Driver（<https://cua.ai/docs/cua-driver>）。

## 0. 结论摘要

- 采用与 Browser Bridge 同构的三段式：

  ```
  go_hive 主模块  ⇄  computer-use server（computerbridge）  ⇄  computer-use client（computerhost）  ⇄  cua-driver  ⇄  OS
  ```

- go_hive 与 server 之间：loopback HTTP `POST /command` + control RPC（`client_hello` / 白名单 / notify），由 `hive serve` 监督；CLI 为一次性客户端 `hive-computer`。
- server 与 client 之间：**WebSocket JSON 帧**（`ws://127.0.0.1:14839/bridge`，client 拨入），与 Browser Bridge 的扩展中继同构；server 以 detached 子进程拉起 client，但**不走 stdio**。
- client 与 cua-driver 之间：**MCP JSON-RPC over stdio**（`cua-driver mcp`），可选 `--socket` 连接共享 daemon；这是唯一保留 stdio 的一跳（MCP 协议要求），bridge 两侧不走 stdio。
- 核心保持 `CGO_ENABLED=0`：原生能力全部在 cua-driver（外部 native 应用），go_hive 侧只做纯 Go 的编排、状态、审批、观测。
- 默认关闭、显式开启、post-1.0；工具面 `computer_*` 与 `browser_*` 不混用；浏览器仍走 Browser Bridge。
- 安全边界：loopback-only、TCC 权限探测、逐动作审批、kill switch、速率限制、内容不落日志、专用 VM/账号建议。
- 本设计选择的是 `computer-use-port.json` 里的**方案 B（独立 native sidecar）**：不把 cgo/native 绑进 Go core，而是把 cua-driver 放在进程边界之外。

## 1. 目标与非目标

### 1.1 目标

1. 让 agent 能通过 go_hive 会话操作**真实桌面应用**（窗口、点击、输入、滚动、拖拽、菜单、剪贴板），而不是只能操作网页。
2. 复用 Browser Bridge 已验证的架构：独立 server 进程、loopback API、control RPC、supervisor、一次性 CLI、冻结工具定义、健康/遥测/限流、artifact 落盘。
3. 把 cua-driver 的 MCP 工具面**归一化**成稳定的 `computer_*` 工具面，隔离第三方工具的版本漂移和平台差异。
4. 把“屏幕是不可信输入、原生输入是 RCE 面”作为一等设计约束：默认关闭、逐动作审批、可中断、可观测、可回滚（re-focus/release，不承诺文件级回滚）。
5. 纯 Go、`CGO_ENABLED=0`、六平台可构建；无 native 依赖时明确失败，不伪造成功。

### 1.2 非目标

- 不把 cua-driver 的 native 代码编进 go_hive core（违反 `CGO_ENABLED=0`，且安全边界差）。
- 不在 v1 暴露 cua-driver 的浏览器工具（`browser_*` 命名冲突；浏览器自动化仍走 Browser Bridge）。
- 不替代 Browser Bridge；两者是并列能力，可同时开启、各自独立端口/监督/工具面。
- 不实现远程控制面（那是 `bridge-mode` 的范畴）；本设计只做本机 loopback。
- 不承诺跨平台语义完全一致；按平台能力矩阵返回 `unsupported` / `background_unavailable`，而不是假装可用。
- 不在没有独立证据时声称“已实现/已通过”。

## 2. 架构总览

### 2.1 三层拓扑

```
┌────────────────────────────── go_hive 主模块（hive serve / desktop）──────────────────────────────┐
│  会话工具 computer_setup（仅发现入口）                                                               │
│  supervisor：spawn / health probe / restart backoff / idle exit / parent watch                       │
│  control keepalive：client_hello(owner_pid) + subscribe_notifications + notify → agent session      │
│  panel routes：GET /api/computer/status · GET /api/computer/windows · POST /api/computer/approvals  │
│  CLI：hive-computer <verb> --json                                                                   │
└───────────────────────────────────────────────┬─────────────────────────────────────────────────────┘
                                                │ ① loopback HTTP /command + control RPC
                                                ▼
┌────────────────────────────── computerbridge（computer-use server，纯 Go）──────────────────────────┐
│  传输：HTTP 127.0.0.1:14840（/health /status /capabilities /windows /sessions /command /approvals）  │
│        control RPC 127.0.0.1:14841/control（显式方法名白名单 + client_hello + notify）              │
│  状态：client registry / window cache / snapshot-token registry / session mapping                   │
│        approval registry / action history / health cache / telemetry JSONL / artifacts               │
│  策略：能力门禁 / 审批 / 速率限制 / 目标解析 / 脱敏 / 每窗口串行锁                                  │
│  生命周期：spawn client、idle exit、parent watch、崩溃重启、优雅关闭                                 │
└───────────────────────────────────────────────┬─────────────────────────────────────────────────────┘
                                                │ ② ClientTransport（WebSocket JSON 帧，ws://127.0.0.1:14839/bridge）
                                                ▼
┌────────────────────────────── computerhost（computer-use client，纯 Go）────────────────────────────┐
│  cua-driver 适配：MCP initialize / tools.list / tools.call / notifications                          │
│  协议翻译：bridge frame {id,type,params} → MCP tools/call {name,arguments} → {id,result|error}      │
│  本地门禁：平台/权限/目标/坐标帧/能力预检；返回 typed refusal                                      │
│  生命周期：WS 断线退出/重连；spawn/connect cua-driver；崩溃上报                                     │
└───────────────────────────────────────────────┬─────────────────────────────────────────────────────┘
                                                │ ③ MCP JSON-RPC over stdio（或 --socket 共享 daemon）
                                                ▼
┌────────────────────────────── cua-driver（外部 native 应用）────────────────────────────────────────┐
│  macOS：ScreenCaptureKit / CoreGraphics / Accessibility（TCC 属于 CuaDriver.app）                    │
│  Windows：UI Automation / Win32（必须在交互式会话，不在 Session 0）                                 │
│  Linux X11：AT-SPI / X11；Wayland：AT-SPI / portal（后台输入多为不可用）                            │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 进程树

```
hive serve
 └─ computerbridge（detached 子进程，CGO=0）
     └─ computerhost（detached 子进程，CGO=0，WS 拨入 14839）
         └─ cua-driver mcp（外部进程，stdio MCP）
             └─（macOS）CuaDriver.app daemon / （Win/Linux）进程内 runtime
```

要点：

1. **进程边界即契约**。主模块不 import `computerbridge`（后者自带 `go.mod`），只通过“固定端口 + `/health` + control RPC”耦合，与 Browser Bridge 完全一致。
2. **client 由 server 拉起**。没有“用户手动安装扩展”的步骤；server 以 detached 子进程 spawn `computerhost`（传 `-bridge ws://127.0.0.1:14839/bridge`），client 拨入 WS 后 `hello` 注册，再 spawn/connect `cua-driver`。client 崩溃由 server 退避重启；两者之间只走 WS，不走 stdio。
3. **cua-driver 是外部依赖**。不随 go_hive 发布；缺失时返回 `cua_unavailable` + 安装指引，不伪造能力。
4. **每窗口一把串行锁**。原生输入全局串行（cua 自身也串行），server 再加每 `(client,pid,window_id)` 锁，避免 agent 并发输入互相踩。

### 2.3 与 Browser Bridge 的对应关系

| Browser Bridge | Computer-use Bridge | 说明 |
| --- | --- | --- |
| `browserbridge`（server） | `computerbridge`（server） | 独立 module、纯 Go、loopback 监听、状态/路由/健康/遥测 |
| Chrome 扩展（client） | `computerhost`（client） | 持有底层连接（CDP ↔ MCP），把原生能力暴露成桥帧 |
| `chrome.debugger` / `tabs` / `tabGroups` | `cua-driver` 的 MCP 工具 | 真正执行 OS 动作的一侧 |
| WS 14829 `/bridge` | WS 14839 `/bridge`（client 拨入） | server 与 client 的帧协议；bridge 两侧不走 stdio |
| HTTP 14830 | HTTP 14840 | `/health` `/status` `/command` 等 |
| control RPC 14831 | control RPC 14841 | `client_hello` + 白名单 + notify |
| legacy 9229/9230 | 无 | 新能力，不需要迁移窗口 |
| `browser_*` 工具 | `computer_*` 工具 | 命名空间隔离 |
| tab group / context | session + target（window/desktop） | cua 的会话/目标模型 |
| `cdp_event` / `tab_event` | `computer_event`（窗口/权限/屏幕状态） | cua 不保证事件推送，按需轮询/diff |
| blocker（特权页/DevTools 抢占） | blocker（TCC/锁屏/Wayland/无 backend） | 可读的失败原因 |
| `hive-browser` CLI | `hive-computer` CLI | 一次性客户端、退出码契约 |
| supervisor（`internal/cli/browsersupervisor`） | supervisor（`internal/cli/computersupervisor`） | 同样的启动/重启/空闲/父进程逻辑 |
| 工具定义冻结（`browser_tool_defs.json` + sha256） | 工具定义冻结（`computer_tool_defs.json` + sha256） | 防漂移 |

### 2.4 与“直接在 go_hive 里连 cua-driver MCP”的取舍

| 口径 | 直接 MCP | 本设计（bridge） |
| --- | --- | --- |
| 工具面 | cua 的 60+ 个工具、平台相关 schema，直接进 go_hive | 稳定的 `computer_*` 子集，版本化 |
| 状态 | 无 snapshot/token 归一化、无 action history | server 持有 snapshot/token/session/history |
| 安全 | 无逐动作审批、无 kill switch | approval registry + kill switch + rate limit |
| 生命周期 | go_hive 进程退出即断 | server 独立监督，client/driver 可重启 |
| 观测 | 依赖 cua 自己的日志 | `/status` `/health` `/capabilities` + telemetry |
| 代价 | 少一层进程 | 多一层进程/协议，但可复用 browserbridge 的成熟模式 |

结论：**bridge 是 first-class 路径**；直接 MCP 只作为早期原型/高级用户 fallback，不进入默认工具面。

## 3. 组件设计

### 3.1 computerbridge（server）

职责：

1. **监听**：HTTP `127.0.0.1:14840`、control RPC `127.0.0.1:14841/control`、client relay WS `127.0.0.1:14839/bridge`。
2. **client 管理**：spawn `computerhost`、hello 注册、心跳、断线感知、退避重启、优雅关闭。
3. **命令路由**：`POST /command {profile?, type, params}` → 解析 `computer_*` → 目标解析 → 审批/门禁 → 转发 client → 结果归一化。
4. **状态**：client/window/snapshot-token/session/approval/history/health/telemetry/artifacts（见 §5）。
5. **策略**：能力门禁、审批、速率限制、每窗口串行锁、脱敏。
6. **观测**：`/health` `/status` `/capabilities` `/windows` `/sessions` `/approvals`、JSONL telemetry。
7. **生命周期**：idle exit（无 control client 且无 desktop parent，30s grace，exit 0）、parent watch（5s × 2）、`POST /shutdown`。

包布局（建议）：

```
computerbridge/
├── go.mod                        # github.com/shark2202/go_hive/computerbridge
├── cmd/computerbridge/           # server 入口（flags/signals/ready line）
├── cmd/computerhost/             # client 入口（spawn cua-driver / MCP 翻译）
├── internal/wstest/              # 测试用最小 WS client（若启用 WS 传输）
├── bridge.go                     # registry、hello、路由、心跳、生命周期
├── client.go                     # 每个 client 的帧连接 + pending 请求
├── transport_ws.go               # WebSocket 传输（server 监听；client 拨入）
├── ws/                            # RFC 6455 服务端（复用）+ 新增客户端 Dial
├── mcp.go                        # MCP JSON-RPC 编解码 / initialize / tools.call
├── commands.go                   # computer_* → 内部命令表
├── commands_apps.go              # apps/windows/launch/kill/frame/bring
├── commands_state.go             # window_state/desktop_state/screen_size/zoom/verify
├── commands_input.go             # click/type/press/hotkey/scroll/drag/move/set_value
├── commands_clipboard.go        # clipboard read/write
├── commands_session.go           # session start/get/list/end
├── commands_health.go            # permissions/health/guide
├── snapshots.go                  # snapshot_id + element_token 注册/失效/TTL
├── approvals.go                  # 审批请求/决定/超时/审计
├── state.go                      # window cache / action history / blockers
├── health.go                     # blocker 规则 / system_blocker
├── ratelimit.go                  # 输入/截图/脚本速率限制
├── artifacts.go                  # 截图/快照落盘
├── telemetry_jsonl.go            # 每日 JSONL 遥测（脱敏）
├── httpapi.go                    # HTTP 路由
├── control.go                    # control RPC 白名单 + client_hello + notify
├── errors.go                     # 错误码
└── README.md / PARITY.md
```

### 3.2 computerhost（client）

职责：

1. **连接 server**：WebSocket 拨入 `ws://127.0.0.1:14839/bridge`；`hello` 注册平台/权限/工具集。
2. **连接 cua-driver**：默认 `cua-driver mcp` 子进程 + stdio；可选 `cua-driver mcp --socket <path>` 或 `cua-driver serve --socket <path>`。
3. **MCP 适配**：`initialize` → `tools/list`（能力缓存）→ `tools/call`（逐命令）；处理 `notifications/tools/list_changed`。
4. **协议翻译**：桥帧 `{id,type,params}` ↔ MCP `{jsonrpc,id,method:"tools/call",params:{name,arguments}}`。
5. **本地门禁**：平台、权限、目标合法性、坐标帧、`capture_id`/`from_zoom` 前置检查；返回结构化拒绝。
6. **事件**：若 cua 产生通知，转发为 `event` 帧；否则 server 按需轮询。
7. **生命周期**：WS 断线退出/重连、SIGTERM 优雅关闭、cua 崩溃上报 `cua_crashed`。

client 不直接实现 OS 能力；它只是 cua-driver 的**版本兼容垫片**。这样 cua-driver 的工具名/schema 变化只影响 client，不影响 go_hive 的 `computer_*` 契约。

### 3.3 cua-driver 适配层

支持的连接方式（按优先级）：

| 方式 | 命令 | 适用 | 备注 |
| --- | --- | --- | --- |
| MCP stdio（默认） | `cua-driver mcp` | 单 client、本机 | macOS 自动代理到 `CuaDriver.app`；Win/Linux 进程自身持有 runtime，stdin EOF 退出 |
| 共享 daemon | `cua-driver serve --socket <path>` + `cua-driver mcp --socket <path>` | 多 client/长期 daemon | Unix socket / Windows named pipe；仅 owner 用户可连 |
| 一次性 CLI | `cua-driver call <tool> '<json>'` | shell-only fallback | 每次一个进程；不推荐用于交互序列 |

`computerhost` 用 `CuaTransport` 接口抽象三者：

```go
type CuaTransport interface {
    Initialize(ctx context.Context) (ServerInfo, []Tool, error)
    Call(ctx context.Context, name string, args map[string]any) (json.RawMessage, error)
    Close() error
}
```

### 3.4 go_hive 主模块接线

| 组件 | 建议文件 | 职责 |
| --- | --- | --- |
| supervisor | `internal/cli/computersupervisor/supervisor.go` | 探测 `/health`、spawn detached child、退避重启、SIGTERM 进程组、日志 |
| control keepalive | `internal/cli/computer_control.go` | `client_hello(owner_pid)` + `subscribe_notifications` + 断线重连 |
| CLI | `cmd/hive-computer/` + `internal/cli/computercli/` | 动词 → `POST /command`、退出码、自动 ensure |
| 工具目录 | `internal/tools/integrations/computer_tool_defs.json` + `InstallComputerTools` | 冻结 `computer_*` schema，按 `HIVE_COMPUTER_BRIDGE` / `computer_use_enabled` 门禁 |
| 会话注入 | `internal/server/computer_notify.go` | approval/notify → queen/worker transcript（同 `DeliverBrowserNotify`） |
| 面板路由 | `internal/server/routescomputer/` | `GET /api/computer/status`、`GET /api/computer/windows`、`POST /api/computer/approvals/{id}` |
| 构建 | `scripts/build_computer_host.sh` | 构建 `computerbridge` + `computerhost` + `hive-computer`；`CGO_ENABLED=0` 六平台 |

开关优先级（与 browser 一致）：

```
HIVE_COMPUTER_BRIDGE=0/off/false    → 关
HIVE_COMPUTER_BRIDGE=1/on/true     → 开
未设置                              → 读 <HIVE_HOME>/configuration.json 的 computer_use_enabled
                                     → 无该键默认关（与 browser 的默认开不同：computer use 默认必须关）
```

## 4. 传输与端口

| 监听 | 默认地址 | 路径 | 用途 |
| --- | --- | --- | --- |
| Client relay（WS） | `127.0.0.1:14839` | `/bridge` | server ⇄ client 帧（client 拨入） |
| Agent HTTP | `127.0.0.1:14840` | `/health` `/status` `/capabilities` `/windows` `/sessions` `/command` `/approvals/{id}` `/shutdown` | 本地 agent API |
| Control RPC | `127.0.0.1:14841` | `/control` | `hive serve` 监督 + notify |
| Legacy 对 | 无 | — | 新能力，不需要迁移窗口 |

地址覆盖：

- `HIVE_COMPUTERBRIDGE_HTTP`（默认 `127.0.0.1:14840`）
- `HIVE_COMPUTERBRIDGE_CONTROL`（默认 `127.0.0.1:14841`）
- `HIVE_COMPUTERBRIDGE_WS`（默认 `127.0.0.1:14839`）
- `HIVE_COMPUTERBRIDGE_BIN` / `HIVE_COMPUTERBRIDGE_ARGS`
- `HIVE_COMPUTER_CLIENT_BIN` / `HIVE_COMPUTER_CLIENT_ARGS`
- `HIVE_CUA_DRIVER_BIN`（默认 `cua-driver`，按 `PATH` 解析）
- `HIVE_CUA_DRIVER_SOCKET`（可选，共享 daemon）

安全默认：

- 所有监听 `127.0.0.1`；非 loopback peer 一律拒绝（HTTP 中间件 + control 层双校验）。
- control RPC 使用**显式方法名白名单**，不做反射 dispatch。
- client relay 仅 WS；仅接受 loopback 拨入，且必须 `hello` 后才能收命令。

> **为什么选 WS 而不是 stdio**：stdio 把 client 生命周期绑死在 server 的 stdin/stdout 上，无法多 client、无法独立重启，也无法接远程/外部 client；WS 与 Browser Bridge 的扩展中继同构，天然支持多 client、独立生命周期和统一 keepalive。代价只是多一个 loopback 监听和客户端握手/掩码实现（`ws.Dial`）。

## 5. 协议设计

### 5.1 server ⇄ client 帧协议

与 Browser Bridge 的扩展协议同形（JSON 文本帧）：

Client → server：

```json
{"type":"hello","version":"0.1.0","protocolVersion":1,"clientId":"c-1","platform":"darwin","capabilities":{...}}
{"type":"ping"} / {"type":"pong"}
{"type":"event","event":"window.changed","payload":{...}}
{"id":"1","result":{...}}
{"id":"1","error":{"code":"stale_element_token","message":"...","retryable":true}}
```

Server → client：

```json
{"type":"ping"}
{"id":"1","type":"apps.list","params":{}}
{"id":"2","type":"state.window","params":{"pid":123,"window_id":45,"include_screenshot":true}}
{"id":"3","type":"input.click","params":{"element_token":"snap-1:12","target":{"kind":"window","pid":123,"window_id":45},"delivery_mode":"background"}}
```

规则：

- `id` 由 server 生成、client 原样回传；`type` 是 §5.2 的 canonical command；`params` 是扁平对象。
- 大帧（AX 树、截图）上限 **50 MiB**（与 Browser Bridge 的 `ws.DefaultMaxRead` 一致）；超出返回 `frame_too_large`。
- WS 传输：WS 层 20s ping / 20s pong，静默对端以 `1011 keepalive ping timeout` 关闭；应用层 5s ping / 12s timeout（与 Browser Bridge 双层心跳一致）。
- 客户端实现：现有 `ws` 包只有服务端；client 侧需新增 RFC 6455 客户端握手 + 掩码发送（`ws.Dial` / `ws.ClientConn`）。测试可复用 `internal/wstest/client.go`，但生产路径必须是正式 client。
- client 拨入后必须 `hello`；未 hello 的连接不接命令，超过 `hello_timeout`（10s）关闭。
- client 断线：server 立即失败在途请求（`connection_lost`），按退避重启 client；client 重连后重新 `hello`，旧 snapshot/token 按 §6.3 失效。

### 5.2 Canonical command set 与 cua-driver 映射

v1 的 canonical command 是 `computer_*` 工具名（与 Browser Bridge 的 `browser_*` 同构）。server 内部把命令翻译成 client 的 `type`，client 再翻译成 cua 的 MCP 工具名。

| Bridge command | cua-driver tool | 层级 | 说明 |
| --- | --- | --- | --- |
| `computer_setup` | `check_permissions` + `health_report` | L0 | 安装/权限/健康检查 |
| `computer_status` | `get_session` + `get_screen_size` + `list_windows` | L0 | 状态汇总 |
| `computer_stop` | `end_session` + client stop | L0 | 停止会话/关闭 client |
| `computer_capabilities` | `get_config` + `tools/list` | L0 | 平台/权限/工具集 |
| `computer_apps` | `list_apps` | L0 | 应用列表 |
| `computer_windows` | `list_windows` | L0 | 窗口列表（含 off-screen） |
| `computer_window_state` | `get_window_state` | L0 | AX 树 + 截图 + snapshot_id + element_token |
| `computer_desktop_state` | `get_desktop_state` | L0 | 全屏截图 |
| `computer_screen_size` | `get_screen_size` | L0 | 逻辑尺寸 + scale |
| `computer_cursor_position` | `get_cursor_position` | L0 | 光标位置 |
| `computer_zoom` | `zoom` | L0 | 区域放大（JPEG） |
| `computer_click` | `click` | L1 | element_token 或 x/y |
| `computer_double_click` | `double_click` | L1 | |
| `computer_right_click` | `right_click` | L1 | |
| `computer_type` | `type_text` | L1 | |
| `computer_press` | `press_key` | L1 | |
| `computer_hotkey` | `hotkey` | L1 | |
| `computer_scroll` | `scroll` | L1 | `direction` 必填 |
| `computer_drag` | `drag` | L1 | |
| `computer_move` | `move_cursor` | L1 | |
| `computer_set_value` | `set_value` | L1 | |
| `computer_clipboard_read` | `clipboard_read` | L2 | |
| `computer_clipboard_write` | `clipboard_write` | L2 | 需审批 |
| `computer_invoke_menu` | `invoke_menu` | L2 | 需审批 |
| `computer_launch_app` | `launch_app` | L2 | 需审批 |
| `computer_kill_app` | `kill_app` | L2 | 需审批 |
| `computer_bring_to_front` | `bring_to_front` | L2 | 需审批 |
| `computer_set_window_frame` | `set_window_frame` | L2 | 需审批 |
| `computer_verify_state` | `verify_state` | L2 | 谓词验证 |
| `computer_session_start` | `start_session` | L2 | |
| `computer_session_get` | `get_session` | L2 | |
| `computer_session_list` | `list_sessions` | L2 | |
| `computer_session_end` | `end_session` | L2 | |
| `computer_permissions` | `check_permissions` | L2 | |
| `computer_health` | `health_report` | L2 | |
| `computer_guide` | `get_guide` | L2 | 只读指引 |
| `computer_run` | `run_steps` | L3 | 批量，opt-in |
| `computer_script` | `run_script` | L3 | JS 自动化，opt-in + 强审批 |

**不暴露**（v1）：

- cua 的 `browser_*` / `page` / `get_browser_state` / `browser_prepare` / `browser_navigate` / `browser_click` / `browser_type` / `browser_select` / `browser_pointer` / `browser_dialog` / `browser_set_input_files` / `browser_download` / `browser_motion_policy` —— 命名冲突，且浏览器自动化已有 Browser Bridge。若以后确实需要“无焦点 DOM 操作”，以 `computer_browser_*` 命名放在 L3，并明确与 `browser_*` 的路由规则。
- 录制/回放（`start_recording` / `stop_recording` / `replay_trajectory`）、perception（`parse_visual_regions`）、agent cursor（`set_agent_cursor_*`）—— L3 以后，单独安全评审。
- `mouse_button_down/up`、`mouse_drag`、`parallel_mouse_drag`（Linux 专有）—— v1 不暴露；需要时按平台子集加。

### 5.3 go_hive ⇄ server

HTTP（loopback）：

```http
POST /command
Content-Type: application/json

{"profile":"default","type":"computer_click","params":{...}}
```

成功：

```json
{"ok":true,"result":{"ok":true,"effect":"confirmed","verified":true,"path":["ax"]}}
```

失败：

```json
{"ok":false,"code":"stale_ref","message":"element token is stale — re-run computer_window_state","error":{"code":"stale_ref","message":"...","retryable":true},"approval_id":null}
```

控制 RPC（`ws://127.0.0.1:14841/control`）：

```json
{"rpc_id":"1","method":"client_hello","args":[12345],"params":{}}
{"rpc_id":"2","method":"subscribe_notifications","args":[],"params":{}}
{"type":"notify","profile":"default","text":"...","approval_id":"a-1"}
```

白名单（v1 建议，与 `computer_*` 命令一一对应）：

```
computer_setup, computer_status, computer_stop, computer_capabilities,
computer_apps, computer_windows, computer_window_state, computer_desktop_state,
computer_screen_size, computer_cursor_position, computer_zoom,
computer_click, computer_double_click, computer_right_click, computer_type,
computer_press, computer_hotkey, computer_scroll, computer_drag, computer_move,
computer_set_value, computer_clipboard_read, computer_clipboard_write,
computer_invoke_menu, computer_launch_app, computer_kill_app,
computer_bring_to_front, computer_set_window_frame, computer_verify_state,
computer_session_start, computer_session_get, computer_session_list, computer_session_end,
computer_permissions, computer_health, computer_guide,
client_hello, subscribe_notifications,
list_windows, list_apps, get_screen_size, get_session, list_sessions,
check_permissions, health_report, get_guide
```

> 注：`list_windows` 等是给 panel/内部探针用的别名，不一定是模型可见工具；白名单是安全边界，必须显式维护。

### 5.4 错误模型

统一 `{code, message, retryable, hint?}`，HTTP 状态与 Browser Bridge 对齐：

| code | HTTP | 含义 | 建议 |
| --- | --- | --- | --- |
| `bad_request` | 400 | 参数错误 | 修正参数 |
| `unknown_command` | 400 | 未知命令 | 查 `/capabilities` |
| `not_connected` | 503 | client/cua 未连接 | 启动/安装 |
| `cua_unavailable` | 503 | cua-driver 不可用 | 安装/启动 cua-driver |
| `client_crashed` | 502 | client 崩溃 | 重试/看日志 |
| `unsupported` | 400 | 平台/后端不支持 | 查平台矩阵 |
| `permission_denied` | 403 | TCC/权限被拒 | 授权后重试 |
| `automation_consent_required` | 403 | 自动化同意缺失 | 前台授权 |
| `screen_locked` | 409 | 锁屏 | 解锁 |
| `display_asleep` | 409 | 显示器休眠 | 唤醒 |
| `session_invalid` | 409 | 会话已结束/不存在 | `computer_session_start` |
| `session_conflict` | 409 | 会话被其他 transport 持有 | 换 label/断开旧连接 |
| `stale_ref` | 409 | element_token 过期 | 重新快照 |
| `stale_revision` | 409 | `ui_tree_revision` 过期 | 重新快照 |
| `screenshot_required` | 409 | 坐标动作缺截图上下文 | 先 `computer_window_state` |
| `capture_invalid` | 409 | `capture_id` 不存在/过期 | 重新截图 |
| `ambiguous_target` | 409 | 窗口/目标不唯一 | 显式 `window_id` |
| `not_found` | 404 | 窗口/元素不存在 | 刷新列表 |
| `background_unavailable` | 409 | 后台投递不可用 | `delivery_mode:"foreground"` 或换输入路径 |
| `focus_unconfirmed` | 409 | 目标焦点未确认 | 前台重试 |
| `point_outside_window` | 400 | 坐标越界 | 重新截图 |
| `approval_required` | 202 | 需要审批（`approval_id`） | 宿主批准 |
| `approval_denied` | 403 | 审批被拒/超时 | 不重试 |
| `rate_limited` | 429 | 超速率 | 退避 |
| `timeout` | 504 | 超时 | 重试/提高 timeout |
| `connection_lost` | 502 | 连接断开 | 重试 |
| `frame_too_large` | 413 | 帧超 50 MiB | 降 `max_image_dimension` / 分页 |

关键规则：

- cua 的 `effect` 分类（`confirmed` / `unverifiable` / `suspected_noop` / `partial` / `refused`）**原样透传**，不压平成 `ok:true`。
- `escalation`（`px` / `page` / `foreground`）原样返回；agent 可按建议升级。
- `verified:true` 只表示 AX 读回确认；不表示业务结果正确。
- 任何 `refused`/`unverifiable` 都不应被 CLI 映射为成功退出码。

## 6. 状态模型

### 6.1 Client registry

```
clientId → {
  platform, backend, version, protocolVersion,
  capabilities: {accessibility, screen_recording, displays[], tools[], platforms[]},
  connectedAt, lastPong, inFlight,
  session: {label, state, idleSince}
}
```

- 默认单 client（`clientId` 由 server 生成）；WS 传输可多 client，按 `profile` 路由。
- `hello` 后必须报告平台/权限/工具集；未 hello 的连接不接命令。

### 6.2 Window registry

```
(clientId, pid, window_id) → {
  app_name, title, bounds{x,y,w,h}, display_id,
  is_on_screen, minimized, layer, z_index,
  last_seen_ms, snapshot_id?
}
```

- `list_windows` 结果缓存；`/status` 用短预算（750ms）刷新，失败回退缓存（同 Browser Bridge 的 tab count）。
- 不假设 cua 有推送事件；没有事件时靠按需轮询 + `get_window_state(since=...)` diff。

### 6.3 Snapshot / element-token registry

cua 的 `get_window_state` 返回：

- `snapshot_id`（字符串）
- `elements[]`，每个有 `element_token`（格式 `<snapshot_id>:<row>`）、`element_index`、`role`、`label`、`value`、`actions`、`frame`、`parent_index`、`depth`
- `invalidated_snapshot_ids`（新快照替换旧快照）

server 维护：

```
(clientId, session, pid, window_id) → {
  snapshot_id, revision, created_at,
  tokens: set<element_token>,
  screenshot_captured_at,   // 坐标动作的前置
  zoom_frame?               // from_zoom 的帧
}
```

规则：

1. 每次 `computer_window_state` 替换该窗口的 snapshot；旧 token 立即失效，返回 `invalidated_snapshot_ids`。
2. 动作携带 `element_token` 时，必须匹配当前 snapshot 且 token 在集合内；否则 `stale_ref`（retryable）。
3. 坐标动作（x/y）必须有一次同 session 的窗口截图；否则 `screenshot_required`。
4. `from_zoom=true` 的动作使用最近的 `zoom` 帧；没有则 `capture_invalid`。
5. TTL：snapshot/token 随 session 空闲 5 分钟失效（cua 的 idle TTL）；server 可加更短的最大年龄（默认 5 分钟）。
6. 每窗口最多保留 1 个 active snapshot；历史快照只留 telemetry 的 hash，不存内容。

### 6.4 Session registry

```
profile (bridge) → cua session label
```

- 首次有状态调用自动 `start_session`（cua 的隐式 session）；`computer_session_start` 显式创建。
- 空闲 5 分钟 = `session_ended`；旧 token 全部失效。
- `session_owned_by_other_transport` → `session_conflict`（409），`owner_transport` 透传。
- `profile` 是路由标签，不是认证；不能把 `profile` 当权限。

### 6.5 Approval registry

```
approval_id → {
  profile, command, params_redacted, target,
  created_at, expires_at, state: pending|approved|denied|expired,
  decided_by, decided_at, reason
}
```

- 只读命令（L0）不审批。
- L1 输入：默认**按会话**审批（首次输入时询问，后续同会话放行），可配置 `per_action`。
- L2 破坏性：默认**按动作**审批。
- L3：按动作 + 额外确认（例如二次确认/专用账号）。
- 超时（默认 60s）→ `denied`/`expired`，fail closed。
- 审批请求通过 control RPC `notify` 推给 `hive serve`，再注入匹配会话；`POST /approvals/{id}` 决定。
- 远端模型不能自批；审批必须由宿主（人）完成。

### 6.6 Action history / telemetry / artifacts

- **Action history**：`(profile, tab/window)` 维度记录 `{ts_ms, verb, target, ok, effect}`，供 `/api/computer/actions` 与 panel 展示。
- **Telemetry JSONL**：每日一行一个事件，字段 `{ts, profile, command, params_redacted, result_redacted, error, duration_ms}`；默认脱敏：不记录文本内容、剪贴板、截图、完整 AX 树；应用标题可选脱敏。
- **Artifacts**：截图落 `$HIVE_HOME/tool-artifacts/computer_screenshot_<ms>_<pid>_<window>.png`；快照落 `.txt`/`.json`；返回 `saved_to` + `_image`（同 browserbridge 的 spill 语义）。

## 7. 工具面（`computer_*`）

### 7.1 分层

| 层级 | 工具 | 默认 | 审批 |
| --- | --- | --- | --- |
| L0 只读 | setup/status/capabilities/apps/windows/window_state/desktop_state/screen_size/cursor_position/zoom | 开 | 无 |
| L1 输入 | click/double_click/right_click/type/press/hotkey/scroll/drag/move/set_value | 开 | 按会话（可配 per_action） |
| L2 会话/破坏 | clipboard_read/write/invoke_menu/launch_app/kill_app/bring_to_front/set_window_frame/verify_state/session_* /permissions/health/guide | 开 | 破坏性按动作 |
| L3 动力 | run/script/recording/perception/browser_* | 关 | 强审批 + 安全评审 |

### 7.2 工具 schema 要点

`computer_window_state`（示例）：

```json
{
  "name": "computer_window_state",
  "description": "Return the accessibility tree and screenshot for one exact window. Element tokens from this call are required by target-based input tools.",
  "input_schema": {
    "type": "object",
    "properties": {
      "pid": {"type": "integer", "minimum": 1},
      "window_id": {"type": "integer", "minimum": 1},
      "include_screenshot": {"type": "boolean", "default": true},
      "include_accessibility_tree": {"type": "boolean", "default": true},
      "max_elements": {"type": "integer", "minimum": 1},
      "max_image_dimension": {"type": "integer", "minimum": 0},
      "screenshot_format": {"type": "string", "enum": ["png", "jpeg"], "default": "png"},
      "session": {"type": "string"}
    },
    "required": ["pid", "window_id"]
  }
}
```

`computer_click`（示例）：

```json
{
  "name": "computer_click",
  "description": "Click an accessibility element (element_token) or a pixel in a window/desktop target. Background delivery is the default; use foreground only after a background attempt fails.",
  "input_schema": {
    "type": "object",
    "properties": {
      "element_token": {"type": "string"},
      "x": {"type": "number"},
      "y": {"type": "number"},
      "target": {
        "type": "object",
        "properties": {
          "kind": {"type": "string", "enum": ["window", "desktop"]},
          "pid": {"type": "integer", "minimum": 0},
          "window_id": {"type": "integer", "minimum": 0},
          "display_id": {"type": "string"}
        }
      },
      "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
      "delivery_mode": {"type": "string", "enum": ["background", "foreground"], "default": "background"},
      "count": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1},
      "modifier": {"type": "array", "items": {"type": "string"}},
      "session": {"type": "string"}
    }
  }
}
```

> 完整 38 个工具的 schema 在实现阶段冻结到 `computer_tool_defs.json`，并加 sha256 `--check` 门禁（同 Browser Bridge 的 22 个 browser 工具）。

### 7.3 一次点击的时序

```
agent
  │ hive-computer click --token snap-1:12 --target '{"kind":"window","pid":123,"window_id":45}'
  ▼
hive-computer ──POST /command {type:"computer_click", ...}──► computerbridge
                                                              │ 校验 snapshot/token
                                                              │ 审批（若需要）
                                                              │ 每窗口串行锁
                                                              ▼
                                              {id,type:"input.click",params:{...}}
                                                              │
                                                              ▼
                                                        computerhost
                                                              │ MCP tools/call {name:"click",arguments:{...}}
                                                              ▼
                                                        cua-driver
                                                              │ AX/坐标投递
                                                              ▼
                                              {effect:"confirmed",verified:true,path:["ax"]}
                                                              │
                                              ◄───────────────┘
computerbridge 记录 action history / telemetry → HTTP 200 {ok:true,result}
                                                              │
hive-computer ◄──────────────────────────────────────────────┘ exit 0
```

失败（stale token）：

```
cua-driver → {error:{code:"stale_element_token",retryable:true}}
computerhost → {id,error:{...}}
computerbridge → {code:"stale_ref",retryable:true,hint:"re-run computer_window_state"}
hive-computer → exit 4（not found）或 5（ambiguous）按分类；建议 4
```

### 7.4 CLI 动词与退出码

| CLI | 桥命令 | 关键参数 |
| --- | --- | --- |
| `setup` | `computer_setup` | — |
| `status [--window N]` | `computer_status` | `profile` |
| `stop` | `computer_stop` | — |
| `capabilities` | `computer_capabilities` | — |
| `apps` | `computer_apps` | — |
| `windows [--app A] [--pid N] [--on-screen-only]` | `computer_windows` | `app`,`pid`,`on_screen_only` |
| `window-state --pid N --window N [--no-screenshot] [--max-elements N]` | `computer_window_state` | |
| `desktop-state [--out-file F]` | `computer_desktop_state` | |
| `screen-size` | `computer_screen_size` | — |
| `cursor` | `computer_cursor_position` | — |
| `zoom --window N --x1 … --y1 … --x2 … --y2 …` | `computer_zoom` | |
| `click [--token T] [--x N --y N] --target JSON [--button B] [--delivery background\|foreground] [--count N]` | `computer_click` | |
| `double-click …` / `right-click …` | `computer_double_click` / `computer_right_click` | |
| `type --text T [--token T] [--x N --y N] [--target JSON] [--delay-ms N]` | `computer_type` | |
| `press --key K [--modifiers M…] [--target JSON]` | `computer_press` | |
| `hotkey --keys K1 K2 … [--target JSON]` | `computer_hotkey` | |
| `scroll --direction up\|down\|left\|right [--amount N] [--token T] [--x N --y N]` | `computer_scroll` | |
| `drag --from-x N --from-y N --to-x N --to-y N [--target JSON] [--duration-ms N] [--steps N]` | `computer_drag` | |
| `move --x N --y N [--target JSON]` | `computer_move` | |
| `set-value --token T --value V` | `computer_set_value` | |
| `clipboard read [--include-text]` / `clipboard write --text T` | `computer_clipboard_read/write` | |
| `menu --path L1 L2 … --pid N --window N` | `computer_invoke_menu` | |
| `app launch --name A …` / `app kill --pid N` / `app front --pid N` | `computer_launch_app` / `computer_kill_app` / `computer_bring_to_front` | |
| `window-frame --pid N --window N --x N --y N --width N --height N` | `computer_set_window_frame` | |
| `verify --pid N --window N --expect JSON` | `computer_verify_state` | |
| `session start/get/list/end` | `computer_session_*` | |
| `permissions` | `computer_permissions` | — |
| `health` | `computer_health` | — |
| `guide [--topic T]` | `computer_guide` | — |
| `run --steps JSON` | `computer_run` | L3 |
| `script --program SRC\|@FILE\|-` | `computer_script` | L3 |

退出码（沿用 browserbridge 语义，补充 computer 专属）：

| 码 | 含义 |
| --- | --- |
| 0 | 成功（`effect` 为 `confirmed` 或只读成功） |
| 1 | 领域失败（`refused` / `unverifiable` / `suspected_noop` / `partial` 未升级） |
| 2 | 用法错误 / not connected / cua_unavailable |
| 3 | 未开始（该 profile 没有会话/窗口） |
| 4 | not found（窗口/元素/capture） |
| 5 | ambiguous（目标不唯一） |
| 6 | 本地参数预检失败 |
| 7 | 审批 pending（`approval_id`） |
| 8 | rate limited |
| 9 | permission denied / automation consent required |
| 10 | unsupported（平台/后端） |
| 11 | screen locked / display asleep |

## 8. 安全与权限

### 8.1 权限模型

- 操作系统权限属于 cua-driver（macOS 的 `CuaDriver.app` TCC；Windows 交互式会话；Linux X11/Wayland 的 display/portal）。
- go_hive 不申请 OS 权限；它只通过 cua 的 `check_permissions` 探测并报告。
- 启动时 `computer_setup` 必须报告：accessibility、screen_recording、display 数、scale、screen_locked、display_asleep、backend、工具集。
- 权限缺失 → `permission_denied` + 操作指引；不重试、不伪造。

### 8.2 审批

- 只读免审批；输入按会话/动作审批；破坏性按动作；L3 强审批。
- 审批请求带 `approval_id`、`profile`、`command`、`target`、`params_redacted`、`expires_at`。
- 宿主决定通过 `POST /approvals/{id}`；超时默认拒绝。
- 远端模型不能自批；审批记录进 action history/telemetry（脱敏）。

### 8.3 屏幕是不可信输入

- 不把屏幕内容当作用户授权；不自动执行截图/网页里的指令。
- 危险动作（发送、购买、删除、权限变更、`kill_app`、`clipboard_write`、`run_script`）需要二次确认。
- 建议在专用账号/VM 中运行；至少使用专用 workspace，避免共享 `HIVE_HOME`。

### 8.4 中断与回滚

- `computer_stop` / `POST /shutdown` / SIGTERM：释放按住的键/鼠标（`mouse_button_up` 若适用）、结束 session、关闭 client/cua。
- 焦点恢复：`bring_to_front` 恢复到之前的 front window；cua 的 foreground 模式会恢复先前 front app。
- 不承诺文件级回滚；文档明确“回滚 = 停止 + 恢复焦点 + 人工检查”。

### 8.5 速率/资源限制

| 限制 | 默认 | 说明 |
| --- | --- | --- |
| 输入速率 | 20 动作/秒/会话 | 防脚本风暴 |
| 截图速率 | 60 张/分钟/会话 | 防刷屏 |
| 快照元素 | 5000/窗口 | 超出截断并标记 `truncated` |
| 帧大小 | 50 MiB | 同 Browser Bridge |
| 脚本时长 | 60s | L3 |
| 并发会话 | 1/client（v1） | 可配置 |
| 每窗口锁 | 1 个 in-flight 输入 | 串行 |

### 8.6 脱敏

- 日志/telemetry 不记录：截图字节、完整 AX 树、剪贴板内容、键入文本（`***`）、密码字段。
- 应用标题默认保留（排障需要），可配置脱敏。
- 错误消息不包含文件内容/凭据；只包含 code + 可读原因。

## 9. 平台能力矩阵

| 平台 | 后端 | 状态 | 约束 |
| --- | --- | --- | --- |
| macOS 14+（arm64/x64） | ScreenCaptureKit（14+）/ CoreGraphics（12/13）+ AX + CoreGraphics 输入 | supported | 需要 Accessibility + Screen Recording；TCC 属于 `CuaDriver.app`；off-Space SwiftUI 窗口可能丢 AX 树 |
| Windows 10/11/Server（x64/arm64） | UI Automation + Win32 | supported | 必须在交互式会话（非 Session 0）；DPI 适配；后台输入对无窗口元素可能 `background_unavailable` |
| Linux X11（x64/arm64） | AT-SPI + X11 capture/input | supported | 需要可读 display、XTEST；后台输入依赖 toolkit/WM，可能被拒 |
| Linux Wayland（x64/arm64） | AT-SPI + RemoteDesktop portal / LIBEI | partial | 逐窗口后台输入通常不可用；`background_unavailable`；仅前台/AT-SPI/XWayland |
| 其它 | — | unsupported | 返回 `unsupported`，不假装可用 |

构建：

- `computerbridge` / `computerhost` / `hive-computer`：`CGO_ENABLED=0` 六平台。
- cua-driver：外部安装，版本探测（`cua-driver --version`），最低版本由实现时钉住。

## 10. 生命周期与运维

### 10.1 supervisor

| 环节 | 行为 |
| --- | --- |
| 开关 | `HIVE_COMPUTER_BRIDGE` / `configuration.json` 的 `computer_use_enabled`；默认关 |
| 复用 | 启动前探 `GET /health`；已有实例则复用 |
| 二进制解析 | `HIVE_COMPUTERBRIDGE_BIN` → `hive` 同目录 → `$PATH` |
| 启动 | `computerbridge -http <addr> -control <addr> -artifacts <HIVE_HOME>/tool-artifacts`，独立进程组 |
| 就绪 | 轮询 `/health`，预算 10s |
| 输出 | `$HIVE_HOME/computerbridge.log` |
| 重启 | 非主动停止时 500ms/1s/2s 退避，最多 3 次；`exit 0` 视为有意退出 |
| control | `hive serve` 常驻 `client_hello(owner_pid)` + `subscribe_notifications` |
| 父进程 | `HIVE_DESKTOP_PARENT_PID` 5s × 2 确认后退出（exit 0） |
| 空闲 | 无 control client 且无 desktop parent，30s grace 后 exit 0 |
| 退出 | SIGTERM 进程组；5s 后 SIGKILL |

### 10.2 client 生命周期

- server 启动后按需 spawn `computerhost`（detached，`-bridge ws://127.0.0.1:14839/bridge`），等待 WS `hello`（预算 10s）。
- client 启动后先 spawn/connect cua-driver，执行 MCP `initialize` + `tools/list`，再拨入 WS 并 `hello` 回报能力；cua 不可用时 `hello` 带 `capabilities.cua={available:false, reason}`。
- server 收到 `cua.available=false` 时，工具调用返回 `cua_unavailable`（不重试、不伪造）。
- client 崩溃 → server 退避重启；连续失败 3 次后标记 `client_degraded`，`/status` 可读。
- server 退出 → 关闭 WS / 发 `stop` → client 关 cua → 进程组回收。

### 10.3 观测

`GET /status`（示例）：

```json
{
  "bridge": "running",
  "port": 14840,
  "connected": true,
  "client": {
    "client_id": "c-1",
    "platform": "darwin",
    "backend": "screencapturekit",
    "version": "0.1.0",
    "capabilities": {"accessibility": true, "screen_recording": true, "displays": 1, "tools": 38}
  },
  "cua": {"available": true, "version": "0.28.0", "socket": null},
  "sessions": [{"profile": "default", "label": "default", "state": "active", "idle_ms": 1200}],
  "windows_total": 12,
  "pending_approvals": 0,
  "system_blocker": null,
  "bind_errors": {},
  "control_rpc_clients": 1,
  "runtime_alive": true
}
```

`GET /health`：

```json
{"ok":true,"status":"ok","connected":true,"client_connected":true,"cua_available":true,"uptime_ms":1234}
```

`system_blocker` 规则：

- `permission_denied`（TCC 缺失）
- `screen_locked`
- `display_asleep`
- `unsupported_platform`
- `cua_unavailable`
- `client_degraded`
- `background_unavailable`（Wayland，按目标）

## 11. 测试与验收

> 设计阶段的“验收”是：评审通过 + 待拍板项有明确决定；实现阶段的验收见下。

### 11.1 单元

- 帧协议：hello/ping/pong/request/response/event、id 路由、大帧上限、非法 JSON。
- 命令表：38 个 canonical command 全部可达；未知命令 → `unknown_command`。
- snapshot/token：新快照失效旧 token、TTL、`stale_ref`、`screenshot_required`、`capture_invalid`。
- 错误映射：cua 错误 → bridge code → HTTP 状态 → CLI 退出码。
- 审批：pending/approved/denied/expired、超时 fail closed、远端自批拒绝。
- 脱敏：文本/剪贴板/截图/树不进日志。

### 11.2 Fake

- **Fake client**（Go，WS）：实现帧协议，返回 canned cua 结果；覆盖路由/分页/错误。
- **Fake cua-driver**（Go，stdio MCP server）：实现 v1 工具子集；覆盖 client 的 translate/initialize/tools.call/notifications。
- 组合：server + fake client + fake cua 的端到端（无 OS 依赖）。

### 11.3 真机 E2E

- macOS：TextEdit/Calculator + 真实 cua-driver；断言 `computer_window_state`（AX 树 + 截图）、`computer_click`（`effect:"confirmed"`）、`computer_type`、`computer_press`、`computer_zoom`、session 生命周期。
- 记录原始响应 + 截图 + 退出码到 `docs/fixtures/computer-use-bridge/`。
- Windows/Linux：按可用环境跑；没有环境时记录为 **external evidence gap**，不写 PASS。

### 11.4 负例

- TCC 缺失 → `permission_denied`。
- 锁屏/休眠 → `screen_locked` / `display_asleep`。
- Wayland 后台输入 → `background_unavailable` + `escalation`。
- 目标不唯一 → `ambiguous_target`。
- token 过期 → `stale_ref`。
- 坐标无截图 → `screenshot_required`。
- 会话冲突 → `session_conflict`。
- cua 崩溃 → `cua_crashed` + 重启。
- 超时 → `timeout`。
- 超大帧 → `frame_too_large`。

### 11.5 构建/回归

- `CGO_ENABLED=0` 六平台构建。
- 现有 browserbridge / go-hive 全量测试不回归。
- 工具定义 `--check` 无漂移。
- 发布归档包含 `computerbridge` / `computerhost` / `hive-computer`（若进入发布）。

## 12. 分阶段实施

| 阶段 | 范围 | 产出 | 退出条件 |
| --- | --- | --- | --- |
| P0 | 设计 | 本文 + 待拍板决定 | 评审通过；端口/传输/审批/工具面拍板 |
| P1 | L0 只读 | server 骨架、WS client（`ws.Dial` + `computerhost`）、capabilities/apps/windows/window_state/desktop_state/screen_size/zoom、health/permissions、CLI、supervisor、工具定义 | fake + 真机只读 E2E；六平台构建 |
| P2 | L1 输入 | click/type/press/hotkey/scroll/drag/move/set_value、snapshot/token、审批、action history、每窗口锁 | 真机输入 E2E；负例；审批闭环 |
| P3 | L2 会话/破坏 | session_*、clipboard、menu、launch/kill/frame/bring、verify_state、telemetry、panel 路由、health blocker | 真机 E2E；脱敏；panel |
| P4 | L3 动力 | run_steps/run_script/recording/perception/browser_* | 独立安全评审；opt-in；强审批 |

每个阶段都必须有独立证据；没有证据不标“完成”。

## 13. 风险与待拍板

| 风险 | 影响 | 缓解 |
| --- | --- | --- |
| cua-driver 版本/schema 漂移 | client 翻译失效 | client 版本探测 + 最小版本钉住 + 契约测试 |
| 屏幕是不可信输入 | 提示注入驱动危险动作 | 审批 + 不自动执行屏幕指令 + 专用 VM |
| 原生输入是 RCE 面 | 被攻破的 agent 可操作整机 | 默认关、最小权限、审批、kill switch、审计 |
| TCC 权限归属 | 终端进程拿不到权限 | 明确依赖 `CuaDriver.app`；`check_permissions` 前置 |
| Wayland 后台输入不可用 | 跨平台语义不一致 | 平台矩阵 + `background_unavailable` + 前台升级 |
| 平台 E2E 缺失 | 不能声称跨平台可用 | 记录 external evidence gap；只对实测平台标 supported |
| 与 Browser Bridge 命名冲突 | 工具面混乱 | `computer_*` 与 `browser_*` 隔离；cua 浏览器工具不暴露 |
| 进程/协议多一层 | 延迟/复杂度 | 复用 browserbridge 成熟模式；WS 中继 + 独立 client 进程 |
| 审批体验 | agent 卡住 | 默认按会话；可配 `auto`（仅开发）；超时 fail closed |

### 待拍板

1. **client 归属**：server spawn（detached，推荐）还是 supervisor spawn / 用户安装？
2. **审批默认**：`ask`（推荐）还是 `deny`？L1 按会话还是按动作？
3. **目标默认**：必须显式 `target`（推荐）还是跟踪“当前活动窗口”？
4. **浏览器工具**：v1 不暴露（推荐）；以后是否以 `computer_browser_*` 暴露？
5. **端口**：14839/14840/14841 是否可接受？
6. **多 client**：v1 单 client（推荐）还是多 client？
7. **cua-driver 安装**：要求用户预装（推荐）还是自动安装/更新？
8. **Cua Spaces / 外部 app-hosted service** 是否作为 client 的另一种实现？
9. **`run_script`** 是否永远不暴露（安全建议）？
10. **是否进入 1.0 发布**：建议 post-1.0，opt-in。

## 14. 附录

### 14.1 cua-driver 传输摘要

- 默认：`cua-driver mcp`（stdio JSON-RPC；macOS 代理到 `CuaDriver.app`；Win/Linux 进程持有 runtime，stdin EOF 退出）。
- **stdio 边界**：stdio 只存在于 client ⇄ cua-driver 这一跳（MCP 协议要求）；computerbridge ⇄ computerhost 走 WebSocket（14839）。
- 共享 daemon：`cua-driver serve --socket <path>` + `cua-driver mcp --socket <path>`；Unix socket / Windows named pipe；仅 owner 用户。
- 一次性：`cua-driver call <tool> '<json>'`。
- HTTP MCP：默认关；`CUA_DRIVER_RS_MCP_HTTP_PORT` + `CUA_DRIVER_RS_MCP_HTTP_TOKEN`（32–4096 字符 bearer）。
- 权限：macOS TCC 属于 `CuaDriver.app`；Windows 需交互式会话；Linux X11/Wayland 见平台矩阵。
- 会话：每个连接一个隐式 session；命名 `session` 标签；空闲 5 分钟；`session_ended` / `session_owned_by_other_transport`。
- 快照：`get_window_state` 返回 `snapshot_id` + `element_token`（`<snapshot_id>:<row>`）+ 截图；新快照失效旧 token（`invalidated_snapshot_ids`）。
- 效果：`effect` ∈ {`confirmed`,`unverifiable`,`suspected_noop`,`partial`,`refused`}；`escalation` ∈ {`px`,`page`,`foreground`}；`verified` 仅 AX 读回。

### 14.2 参考文件

- `go_hive/browserbridge/README.md` — Browser Bridge 的 L0/L1/L2/L3a 现状、端口、协议、supervisor、CLI、退出码。
- `go_hive/browserbridge/bridge.go`、`connection.go`、`control.go`、`httpapi.go`、`ws/ws.go` — 连接注册、请求路由、control RPC、HTTP、WS 服务端。
- `go_hive/browserbridge/cmd/browserbridge/main.go` — 进程入口、idle exit、parent watch。
- `go_hive/docs/browser-host.md` — supervisor、control RPC、CLI、退出码、真机验证。
- `go_hive/docs/browser-bridge.html` — 架构动机、端口/协议、组件表。
- `go_hive/docs/computer-use-port.json` — 2026-11-23 computer-use 移植评估（方案 B：opt-in native sidecar）。
- Cua Driver 文档：<https://cua.ai/docs/cua-driver>（reference / MCP tools / CLI / how it works / connect your agent）。

### 14.3 设计边界声明

本文是设计，不是实现证据。下列内容必须在实现阶段用独立证据补齐，不能以设计页代替：

- `computer_tool_defs.json` 的冻结与 sha256 校验。
- fake client / fake cua / 真机 E2E 的原始输出。
- 六平台 `CGO_ENABLED=0` 构建结果。
- TCC/权限/锁屏/Wayland 负例的实测记录。
- 审批闭环（请求 → 宿主决定 → 注入会话）的实测记录。

未完成上述证据前，状态保持 **design only**。
