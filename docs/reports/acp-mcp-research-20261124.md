# ACP / MCP 协议调研，与 hive ↔ go_hive 现状对账

- 日期：2026-11-24
- 抓取方式：ego-browser 实读官方站点（modelcontextprotocol.io、agentclientprotocol.com、agentcommunicationprotocol.dev）
- 代码核对基线：`/Users/mac/hive` @ `ee4eef33`；Go 模块 `/Users/mac/hive/go_hive/go-hive`
- 性质：调研 + 现状对账，**未改动任何代码**

---

## 0. 结论摘要

1. **"ACP" 现在默认指 Zed 的 Agent Client Protocol**（agentclientprotocol.com，wire version 1），不是 IBM 的 Agent Communication Protocol —— 后者站点首页横幅已写明 *"ACP is now part of A2A under the Linux Foundation"*，属于历史名词。
2. **两者不是竞争关系，是分层**：MCP 管 Agent ↔ 工具/数据；ACP 管 编辑器/客户端 ↔ Agent。ACP 的 `session/new` **直接把 `mcpServers` 数组下发给 Agent**，也就是说 ACP 客户端必须自己充当 MCP host。这一点直接决定 go_hive 的 ACP 落地方式（见 §6.4）。
3. **MCP 最新规范是 `2026-07-28`，相对 `2025-11-25` 是破坏性大版本**：删掉 `initialize` 握手、删掉 `Mcp-Session-Id`、删掉 `resources/subscribe`、删掉 `ping`，新增强制的 `server/discover`，把 server 主动请求改成 MRTR 模式。
4. **go_hive 内部同时存在两个 MCP 协议版本常量**：`internal/tools` 说 `2025-06-18`，`internal/mcpregistry/nativecli` 说 `2025-11-25`。同一个二进制对同一个 MCP 服务器会宣告两个不同版本 —— 这是本次调研发现的**最该先修的一致性问题**。
5. **Python 侧根本没有版本常量**：它用官方 `mcp` SDK（`mcp>=1.0.0`，无上界），版本随 pip 升级自动浮动。Go 侧硬编码 → **SDK 升级时 Python 自动跟、Go 静默落后**，是一次不可观测的 parity 漂移来源。
6. **ACP 在 go_hive 里只有设计、没有实现**：`docs/acp-client-design.json`（49,401 B，status=`design`）明确写着 "No ACP client or acp_* tool exists at HEAD"，`internal/` 下也确实没有 `acp` 包。

---

## 1. ACP 到底是哪个协议

| 名字 | 归属 | 形态 | 现状 |
|---|---|---|---|
| **Agent Client Protocol (ACP)** | Zed 主导，agentclientprotocol.com | JSON-RPC 2.0；stdio 为主，远程 HTTP/WS 仍在草案 | 活跃，wire version **1**，生态里 50+ agent（Claude Agent / Codex CLI / Gemini CLI / Copilot / Cline / Goose / OpenCode / Qwen Code / JetBrains Junie …） |
| Agent Communication Protocol (ACP) | IBM Research → BeeAI | RESTful API、多模态、同步/异步、流式、代理发现、长任务 | **已并入 A2A（Linux Foundation）**，站点横幅明示，只剩迁移文档价值 |

判定依据（实读）：`agentcommunicationprotocol.dev` 首页首屏即 "🚀 IMPORTANT UPDATE — ACP is now part of A2A under the Linux Foundation!"；`agentclientprotocol.com` 首页自述 "standardizes communication between code editors/IDEs and coding agents … similar to how the Language Server Protocol (LSP) standardized language server integration"。

**后文所有 "ACP" 均指 Zed 的 Agent Client Protocol。**

---

## 2. MCP：协议形状

### 2.1 分层与角色

- **数据层**：JSON-RPC 2.0，负责能力/版本发现 + 三类服务端原语 + 客户端原语 + 通知。
- **传输层**：`stdio`（客户端拉起子进程，行分隔 JSON，stderr 可自由打日志）与 `Streamable HTTP`（单个 MCP endpoint 同时支持 POST/GET，可选 SSE 流）。
- **角色**：MCP Host（AI 应用，如 Claude Code / VS Code）为**每个** MCP Server 建一个 MCP Client，一 server 一连接。本地 stdio server 通常只服务一个 client；远程 Streamable HTTP server 服务多个 client。
- 定位：只定义"上下文交换"，**不规定** AI 应用如何使用 LLM 或管理上下文。

### 2.2 原语（这是 MCP 最值得照抄进设计文档的部分）

服务端提供：
- **Tools** —— 模型可调用、可执行（`tools/list` 发现，`tools/call` 执行），模型自主决定调用，规范建议始终保留 human-in-the-loop 的否决能力。
- **Resources** —— 上下文数据（`resources/list`、`resources/read`）。
- **Prompts** —— 可复用交互模板（`prompts/list`、`prompts/get`）。

客户端提供：
- **Elicitation** —— server 反向向用户索取结构化信息（`elicitation/create`）。

**弃用（2026-07-28 起）**：`roots`、`sampling`、`logging`。官方替代方案很直接：roots → 用工具参数/资源 URI/服务器配置传路径；sampling → 直接对接 LLM provider API（协议不再提供经由 client 取 completion 的通道）；logging → stdio 写 stderr 或走 OpenTelemetry。

### 2.3 授权

- 授权是 **OPTIONAL**；HTTP 类传输 SHOULD 遵循该规范；**stdio SHOULD NOT 遵循**，改用环境变量取凭证。
- 规范以 OAuth 2.1 草案 + RFC 8414（AS Metadata）+ RFC 7591（动态客户端注册）+ RFC 9728（Protected Resource Metadata）为底座，只取子集。
- 安全硬要求：校验 `Origin`（防 DNS rebinding）、本地只绑 `127.0.0.1`、所有连接做认证。

---

## 3. MCP `2026-07-28`：相对 `2025-11-25` 的破坏性变化

这一节是本次调研的核心结论，因为**hive 和 go_hive 两边都还在更老的版本上**。

| # | 变化 | SEP | 对现有实现的含义 |
|---|---|---|---|
| 1 | **删掉协议级会话与 `Mcp-Session-Id`**；list 类端点不再随连接变化。需要跨调用状态的 server 改用自己签发、当普通工具参数传的 handle | SEP-2567 | Go 侧 `internal/tools` 与 `nativecli` 都建"session"结构，语义要退化成纯连接封装 |
| 2 | **协议改为无状态**：删掉 `initialize` / `notifications/initialized` 握手。每个请求在 `_meta` 里自带 `io.modelcontextprotocol/protocolVersion` 与 `.../clientCapabilities`（client SHOULD 带 `clientInfo`，server SHOULD 在结果 `_meta` 带 `serverInfo`）。版本不匹配返回 `UnsupportedProtocolVersionError` | SEP-2575 | **两边所有 MCP 表面都要改**，这不是加字段而是改状态机 |
| 3 | **新增强制 RPC `server/discover`**：server MUST 实现，用于宣告支持的版本、能力、身份；客户端可在任何请求前先调它做版本选择，也可在 STDIO 上当作向后兼容探针 | SEP-2575 | 新的"第一个请求" |
| 4 | **`subscriptions/listen` 取代 HTTP GET 端点 + `resources/subscribe`/`unsubscribe`**：一条长生命 POST 响应流，客户端按类型 opt-in（`toolsListChanged` / `promptsListChanged` / `resourcesListChanged` / `resourceSubscriptions`），服务端回 ack 并用 `subscriptionId` 打标 | SEP-2575 | Go queenmail server 现在明确拒绝 `resources/subscribe`（见 §5.2），新版下这个拒绝分支要换成实现 `subscriptions/listen` |
| 5 | **删 `ping`、`logging/setLevel`、`notifications/roots/list_changed`**；日志级别改为每请求 `_meta` 的 `io.modelcontextprotocol/logLevel`，未带该字段的请求 server MUST NOT 发 `notifications/message` | SEP-2575 | `ping` 相关代码（Go nativecli 会应答 ping）全部作废 |
| 6 | **Tasks 移出核心，变成官方扩展 `io.modelcontextprotocol/tasks`**：删阻塞的 `tasks/result`，改 `tasks/get` 轮询 + 新增 `tasks/update`（client→server 输入），删 `tasks/list`，且允许 server 未经 opt-in 直接返回 task handle | SEP-2663 | Go queenmail 现在对 `tasks/*` 一律 `-32601`，新版下要么实现扩展要么明确不宣告该 extension |
| 7 | **MRTR（Multi Round-Trip Requests）取代 server 主动请求**：原先的 `roots/list` / `sampling/createMessage` / `elicitation/create` 主动下发全部废止。Server 改成返回 `resultType:"input_required"` 的 `InputRequiredResult`，带 `inputRequests` 字段；客户端用 `inputResponses` **重发原请求** | SEP-2322 | 这是最伤的一处：所有"server→client 反向调用"的实现要改成"客户端重发" |
| 8 | **所有 result 必须带 `resultType`**：`"complete"` / `"input_required"`。老 server 缺该字段时客户端 MUST 按 `complete` 处理 | SEP-2322 | 兼容方向明确，实现成本低但要逐 result 补 |
| 9 | **删 SSE 可恢复性 / 消息重投**（`Last-Event-ID`、SSE event id）。响应流断了就在途请求丢失，客户端 MUST 用新 request id 重发 | SEP-2575 | 现有"断线续传"假设全部作废 |

次要变更（影响小但要记账）：
- `ClientCapabilities` / `ServerCapabilities` 增加 `extensions` 字段（核心协议之外的扩展挂载点）。
- `_meta` 里标准化 OpenTelemetry trace context 传播（`traceparent` / `tracestate` / `baggage`），SEP-414。
- `tools/list` SHOULD 返回确定顺序，便于客户端缓存、提高 LLM prompt cache 命中率。
- Streamable HTTP POST 要求标准头 `Mcp-Method`、`Mcp-Name`；工具参数可通过 `x-mcp-header` 提升为自定义头（SEP-2243）。
- list/read 类结果新增必填 `ttlMs` + `cacheScope`（`public`/`private`），即 `CacheableResult` 接口（SEP-2549）。
- 资源不存在的错误码由 `-32002` 改为 `-32602`（对齐 JSON-RPC），SEP-2164。
- 授权：AS 应带 RFC 9207 的 `iss`，客户端兑换授权码前 MUST 校验；DCR 要求带 `application_type`（SEP-837）；凭证 MUST 按 issuer 分键，不得跨 AS 复用（SEP-2352）。
- `inputSchema` / `outputSchema` 放宽到任意 JSON Schema 2020-12 关键字，`structuredContent` 允许任意 JSON 值，并要求 `$ref` 解析（SEP-2106）。

治理面：SEP 索引显示 **45 个 Final、1 个 Accepted**。与本主题相关的还有 `SEP-2640 Skills Extension`、`SEP-3415 Events Extension`（2026-10-05）、`SEP-2577 弃用 Roots/Sampling/Logging`、`SEP-2596 特性生命周期与弃用政策`。**这说明 MCP 已经有了版本弃用政策的制度**，hive 侧的兼容策略应显式引用它，而不是凭感觉跟版本。

---

## 4. ACP：协议形状

### 4.1 定位

JSON-RPC 2.0，方法与通知两类消息。目标是把 editor ↔ agent 的解耦做成 LSP 之于语言服务器那样。本地 agent 作为编辑器子进程、stdio 通信；也支持远程场景。

约定：所有文件路径 MUST 绝对路径；行号 1-based；JSON 对象键 camelCase，判别字段字符串值 snake_case；信封字段严格按 JSON-RPC 2.0。

### 4.2 方法表

Agent 侧：

| 方法 | 性质 |
|---|---|
| `initialize` | 基线 —— 协商版本、交换能力 |
| `authenticate` | 基线 —— agent 要求时认证 |
| `session/new` | 基线 —— 建会话（带 `cwd` + `mcpServers`） |
| `session/prompt` | 基线 —— 发用户消息 |
| `session/load` | 可选，需 `loadSession` 能力 |
| `session/resume` | 可选 |
| `logout` | 可选，需 `agentCapabilities.auth.logout` |
| `session/set_mode` | 可选 —— 切换 agent 运行模式 |

Client 侧：

| 方法 | 性质 |
|---|---|
| `session/request_permission` | **基线** —— 工具调用求用户授权 |
| `fs/read_text_file` / `fs/write_text_file` | 可选，需 `fs.readTextFile` / `fs.writeTextFile` |
| `terminal/create` / `output` / `release` / `wait_for_exit` / `kill` | 可选，需 `terminal` 能力 |
| `elicitation/create` | 可选，需对应 elicitation 模式能力 |

通知：`session/cancel`（client→agent）、`session/update`（agent→client）、`elicitation/complete`。

### 4.3 会话与回合

- `session/new` 入参：`{ cwd, mcpServers: [{ name, command, args, env }] }`，返回 `{ sessionId }`。
- prompt 回合：`session/prompt` 发出 → agent 持续发 `session/update`（进度、通知）→ 按需发文件操作/权限请求 → 可选 `session/cancel` 打断 → 回合以 `session/prompt` 的响应 + **stop reason** 收尾。
- `session/update` 的变体全集（2026 版 schema）：`user_message_chunk`、`agent_message_chunk`、`agent_thought_chunk`、`subagent_update`、`session_message`、`session_message_chunk`、`tool_call`、`tool_call_update`、`plan`、`plan_update`、`plan_removed`、`available_commands_update`、`current_mode_update`、`config_option_update`、`session_info_update`、`usage_update`、`notice`、`compaction_update`、`compaction_summary_chunk`。
- 值得注意：**`subagent_update` / `session_message*` 需要 client 的 `subagents` 能力**，`plan*` 需要 `plan` 能力，`notice` 需要 `session.notices`，`compaction*` 需要 `session.compaction`。也就是说 ACP 已经给"多 agent / 子会话 / 上下文压缩"留了标准位 —— 这正好对上 hive 的 colony/worker 与 context compaction 语义。

### 4.4 工具调用上报

`tool_call` 与 `tool_call_update` 都是 `session/update` 的 update 变体：

```json
{ "sessionUpdate": "tool_call", "toolCallId": "call_001",
  "title": "Reading configuration file", "name": "read_file",
  "kind": "read", "status": "pending" }
```

字段语义：
- `toolCallId` 必填，会话内唯一。
- `title` 必填，人读标题；`name` 可选，程序名（**opaque、仅信息性，不宣告能力也不授予授权**）。
- `kind` 用于 UI 选图标/呈现；`status` 默认 `pending`。
- `content[]`、`locations[]`（受影响文件位置）、`rawInput`/`rawOutput`（任意 JSON；**省略与 null 等价**；update 时省略表示"沿用上次的值"）。

---

## 5. ACP 与 MCP 的关系（这条决定实现方案）

不是二选一，是正交分层：

```
编辑器 / IDE  ──ACP(JSON-RPC/stdio)──▶  Coding Agent  ──MCP(JSON-RPC/stdio|HTTP)──▶  工具与数据源
    Client                                Agent(ACP server + MCP host)                 MCP Servers
```

关键点：**ACP 的 `session/new` 就带 `mcpServers`**，编辑器把自己配置的 MCP 服务器列表交给 agent，由 agent 去连接。所以：

- ACP 实现者天然要当 MCP **host**；
- MCP 的进展（尤其 §3 的破坏性变化）会顺着 ACP 传导 —— agent 要能连上新版 MCP server，才能接住编辑器下发的 `mcpServers`。

---

## 6. 仓库现状对账

### 6.1 Python 侧（参考实现）

| 事实 | 证据 |
|---|---|
| 依赖官方 SDK：`mcp>=1.0.0`、`fastmcp>=2.0.0`、`mcp2cli>=3.8,<4` | `core/pyproject.toml:16,17,20` |
| 客户端 1,140 行，**不手写协议**，直接用 `mcp.client.stdio.stdio_client` / `mcp.client.sse.sse_client` / `mcp.StdioServerParameters` | `core/framework/loader/mcp_client.py:341,401,402,541,542` |
| 传输枚举 `stdio / http / unix / sse / harness`（`harness` 是进程内工具组，永不连接） | `mcp_client.py:35`（注释在 `:34`） |
| 连接就绪超时 10s，超时即连接失败而非发布一个"调用必挂"的 session | `mcp_client.py:_CONNECT_READY_TIMEOUT_S` |
| loader 层 MCP 代码合计 4,552 行 | `mcp_client.py` 1140 / `mcp_registry_cli.py` 982 / `mcp_connection_manager.py` 401 / `mcp_errors.py` 97 |
| 服务端 7 条 HTTP 路由（`/api/mcp/servers` CRUD + enable/disable/health/mode），注册表落 `~/.hive/mcp_registry/installed.json`，modes = `tools` \| `cli` | `core/framework/server/routes_mcp.py:303-309` |
| 新注册的 server **下一次 queen session 启动才生效**（活会话保留启动时的工具列表，避免回合中途 cache 失效） | `routes_mcp.py` 模块 docstring |
| hive 自己也当 MCP server：`FastMCP("hive")`，暴露 `list_queens` / `message_queen`，由 Claude Code 以 `--mcp-config` 拉起，环境变量 `HIVE_QUEEN_MAIL_URL` / `_TOKEN` / `_FROM`，超时 180s | `core/framework/server/queen_mail_mcp.py`（66 行） |

**要害：Python 全仓没有 `protocolVersion` 常量**（`grep` 零命中）。它的 wire 版本 = 安装的 `mcp` 包版本；而 `mcp>=1.0.0` 无上界，一次 `pip install -U` 就能把协议版本换掉。

### 6.2 Go 侧

| 表面 | 位置 | 协议版本 | 规模 |
|---|---|---|---|
| MCP 客户端（移植自 `mcp_client.py`） | `internal/tools/mcp_client.go` + `mcp_sse.go` + `mcp_connection_manager.go` | **`2025-06-18`**（`mcp_client.go:70`） | 1102 + 523 |
| MCP 客户端（mcp2cli 路线） | `internal/mcpregistry/nativecli/jsonrpc.go` | **`2025-11-25`**（`jsonrpc.go:14`） | `internal/mcpregistry` 非测试 8,507 行 / 测试 5,478 行 |
| MCP server（移植自 `queen_mail_mcp.py`） | `internal/queenmail/mcp_stdio.go` | 无独立常量 | — |
| ACP | **不存在** | — | 0 |

Go 的实现细节（已核对）：
- `internal/tools`：传输 `stdio` / `http` / `unix` / `sse`（`mcp_client.go:97-101`），走 `initialize` + `notifications/initialized`（`:727,738`）。
- `internal/mcpregistry/nativecli`：`initialize`（`jsonrpc.go:154`）→ version 取 server 答复（"the answer wins"）→ `notifications/initialized`（`:170`）；`call()` 会先应答 server 主动发来的 `roots/list` 与 `ping`（`:50` 注释、`:114` 分支）；`run.go` 覆盖 `resources/templates/list`、`resources/read`、`prompts/get`。
- `internal/queenmail/mcp_stdio.go` 作为 server 支持：`initialize`、`ping`、`tools/list`、`tools/call`、`resources/list`、`resources/templates/list`、`prompts/list`、`prompts/get`、`resources/read`；对 `logging/setLevel`、`completion/complete`、`resources/subscribe`、`resources/unsubscribe`、`tasks/list|get|result|cancel` 一律 `-32601`（`:191-194`）。

### 6.3 已有的 ACP 设计产物

| 产物 | 内容 |
|---|---|
| `docs/acp-client-design.json`（49,401 B）+ `.html` | `schema_version:1`、`feature:acp_client`、**`status: design`**；决策：以独立 `internal/acp` 包实现纯 Go ACP v1 客户端，通过薄适配器暴露 `acp_*` 工具族，acpx 只作行为参考不作 Node 依赖 |
| `scripts/gen_acp_client_design.py`（921 行） | 该 JSON/HTML 的生成器，`DATA` 是唯一真源，带 `--check` 模式 |
| 设计里已记录的事实 | acpx `0.22.0` / commit `e6a5e17`（pre-1.0 alpha）；ACP wire `1`、schema `1.34.1`；传输 `stdio NDJSON`，远程 HTTP/WS 属草案、排除在 v1 外；候选 Go SDK `github.com/coder/acp-go-sdk v1.9.0`（schema 1.34.1、Apache-2.0）仅作参考；**"No ACP client or acp_* tool exists at HEAD"** |
| `docs/agent-runner-matrix.json` | 实测 runner 矩阵：claude 2.1.329 / codex 0.162.1 / pi 1.5.2 / hermes 0.21.5+；opencode、gemini 未安装（空值）。每个 target 都记了对应 ACP adapter（`@agentclientprotocol/claude-agent-acp`、`@agentclientprotocol/codex-acp`） |
| `docs/reports/governance-20261124-0722.md` | 记 "ACP 5 项待拍板"（stdlib vs SDK、验收 adapter、审批策略、content blocks、Claude queen runner 迁移）与 "MCP 设计链尚未落盘" |

### 6.4 与官方规范的差距

| 项 | Python | Go `internal/tools` | Go `mcpregistry` | ACP 设计 |
|---|---|---|---|---|
| 协议版本 | 随 SDK 浮动 | 2025-06-18 | 2025-11-25 | wire 1 / schema 1.34.1 |
| `initialize` 握手 | 有（SDK） | 有 | 有 | 有（ACP 自己的 initialize） |
| `server/discover`（2026-07-28 强制） | 无 | 无 | 无 | 不适用 |
| 无状态 `_meta` 携带版本/能力 | 无 | 无 | 无 | 不适用 |
| `resultType` 字段 | 无 | 无 | 无 | 不适用（ACP 有自己的 result 形状） |
| MRTR / `input_required` | 无 | 无 | 无 | ACP 用 `session/request_permission` 表达同类语义 |
| `subscriptions/listen` | 无 | 无 | 无 | 不适用 |
| `tasks/*` 扩展 | 无 | 无 | 无 | 不适用 |
| roots / sampling | 有（SDK） | 部分（应答 `roots/list`） | 有（应答 `roots/list`） | 不适用 |

结论：**所有 MCP 表面都停在 2026-07-28 之前**，且 Go 内部两个版本互不一致。

---

## 7. 发现的四个真问题（按优先级）

### P0 — Go 内部两个 MCP 协议版本并存
`internal/tools/mcp_client.go:70` = `2025-06-18`，`internal/mcpregistry/nativecli/jsonrpc.go:14` = `2025-11-25`。同一进程里两条路径对同一个 MCP server 宣告不同版本，server 的应答也不同。这会让"哪条路径能连上"取决于用户从哪个入口进（工具注册 vs `hive mcp run`），是典型的静默不一致。
**建议**：抽一个 `internal/mcp/wire`（或包内共享常量）作为唯一版本来源，两条路径都引用它；并加一条测试断言两个常量相等，防止再分叉。

### P0 — Python 无版本锚，Go 硬编码 → 不可观测漂移
Python 靠 `mcp>=1.0.0` 浮动，Go 靠字面常量。SDK 上一个版本，Python 跟上了、Go 不知道。这类漂移不会被 `check_parity` 抓到（那不是测试锚点能表达的语义）。
**建议**：把"当前声明的 MCP 协议版本"提升为契约文件字段（类似 `contracts/tool-capture-meta.json` 里 `python.version` 的做法），并在 CI 里断言 Go 常量 == 契约字段；同时给 `core/pyproject.toml` 的 `mcp` 加上界。

### P1 — MCP 2026-07-28 是破坏性大版本，不能"直接跟"
删 `initialize`、删 session、删 `resources/subscribe`、删 `ping`、改 MRTR，任何一条都会打断现有连接路径。对 go_hive 这种"以 parity 为验收标准"的项目，直接升级会造成 Python/Go 双双向后不兼容，且与 2025 版服务器全部失联。
**建议**：做一次 spike，实现**双栈**：保留 `initialize` 旧路径，新增 `server/discover` + 无状态 `_meta` 新路径，按 server 能力自动选择；`resultType` 缺失按 `complete` 处理（规范本身就要求这样，兼容成本最低）。先落 `resultType` 与 `server/discover` 两个点，其余按需。

### P1 — ACP 的"包独立性"约束与 MCP host 职责冲突（对现有设计的实质异议）
`docs/acp-client-design.json` 要求 `internal/acp` "must not import internal/server, internal/cli or internal/tools/builtin"，以保持可独立测试。但 ACP 的 `session/new` 必须接收 `mcpServers` 并真的去连它们（§5），也就是 ACP 包必须能当 MCP host —— 而 MCP 连接层恰恰在 `internal/tools` 与 `internal/mcpregistry` 里。
两者不处置，落地时只有两个坏选择：在 `internal/acp` 里重写一遍 MCP 客户端（第二份、第三个版本常量），或者违反"不 import"约束。
**建议**：在设计里显式定义一个窄接口（例如 `MCPDialer interface { Dial(ctx, cfg) (MCPConn, error) }`），由 `internal/acp` 消费、在 `internal/tools` 侧实现并注入。这样包独立性保住了，MCP 版本也不必出现第三份。**这条是本次调研最值得在设计链里回填的修正。**

### P2 — ACP 设计里的版本号需要定期复核
设计记 schema `1.34.1`、wire `1`，而 ACP 站点在快速演进（`session/resume`、`subagent_update`、`compaction_*` 这类变体都是后加的）。本次尝试读 `agentclientprotocol.com/protocol/schema` 与 `/protocol/versioning` 两页均超时（见 §8），故**未能复核 schema 是否已越过 1.34.1**。这一条我在报告里标为未核实，不做断言。

---

## 8. 抓取记录与未覆盖项

已实读页面（ego-browser，`modelcontextprotocol.io` / `agentclientprotocol.com` / `agentcommunicationprotocol.dev`）：
- `modelcontextprotocol.io/docs/getting-started/intro`
- `modelcontextprotocol.io/docs/learn/architecture`（含 scope、participants、两层结构、primitives、statelessness、notifications）
- `modelcontextprotocol.io/specification/2025-06-18/basic/transports`
- `modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle`
- `modelcontextprotocol.io/specification/2025-06-18/basic/authorization`
- `modelcontextprotocol.io/specification/2025-06-18/server/tools`
- `modelcontextprotocol.io/specification/2026-07-28/changelog`
- `modelcontextprotocol.io/community/seps`
- `agentclientprotocol.com/`（Introduction）
- `agentclientprotocol.com/protocol/overview`
- `agentclientprotocol.com/protocol/session-setup`
- `agentclientprotocol.com/protocol/prompt-turn`
- `agentclientprotocol.com/protocol/tool-calls`
- `agentclientprotocol.com/overview/agents`
- `agentcommunicationprotocol.dev/`

**未取到（超时，已按"重试一次后停手"处理，不做猜测）**：
- `agentclientprotocol.com/protocol/initialization`
- `agentclientprotocol.com/protocol/versioning`
- `agentclientprotocol.com/protocol/schema`

**主动未覆盖**：
- MCP `2025-11-25` 完整规范（只读了两侧 changelog 与 2025-06-18 正文，中间版本的逐条差异未逐页比对）
- MCP Apps（客户端内嵌交互应用）扩展细节
- `SEP-2640 Skills Extension` 正文（只从 SEP 索引确认存在）
- ACP 各 agent adapter 的实际兼容性（只读了站点的 agent 列表与仓库里的 runner 矩阵）

---

## 9. 建议动作（按成本排序）

1. **（1h）统一 Go 的 MCP 版本常量**并加相等性测试 —— 消掉 P0 的一半。
2. **（2h）把 MCP 协议版本写进契约文件 + CI 断言**，并给 `mcp` 依赖加上界 —— 让漂移可见。
3. **（4h）ACP 设计链回填 `MCPDialer` 窄接口**，把"包独立"与"MCP host 职责"的矛盾在设计层解决，别留到编码时二选一。
4. **（1–2d spike）MCP 2026-07-28 双栈**：先 `resultType` + `server/discover`，保留 `initialize` 兼容路径。
5. **（待拍板）** 设计链里"ACP 5 项"与"MCP 设计链是否落盘"本来就等着决策，本次调研给 P1 那条补了一个具体技术理由，建议一起拍。

---

## 10. 一句话总结

MCP 已经从"带握手的会话协议"变成"无状态 + 发现前置于每请求"的协议，ACP 则是把编辑器到 Agent 这一段标准化、并把 MCP 配置作为会话入参下传。hive 两个版本都还在旧世界，go_hive 更是在内部同时握着两个旧版本号 —— 眼下真正该动的不是追新规范，而是**先把自身体系里的版本真源收敛到一个点**，再谈双栈。
