# MCP Apps 宿主支持 — 设计目标、不变量与形式化

日期：2026-12-18 · 状态：设计定稿（实现随本设计落地） · 规范：MCP Apps `io.modelcontextprotocol/ui`，spec `2026-01-26`（stable，SEP-1865）

> 一句话：go_hive 作为 **MCP 宿主（client）**，对声明了 `_meta.ui.resourceUri` 的工具，把 `ui://` 资源渲染到聊天里的**沙箱 iframe**，并用 JSON-RPC over postMessage 在 View 与宿主之间代理 `tools/call` / `resources/read`。无 `_meta.ui` 的工具走原路径，字节不变。

---

## 0. 背景与范围

### 0.1 现状（改动前）

| 规范要求 | 改动前现状 |
|---|---|
| `initialize.capabilities.extensions["io.modelcontextprotocol/ui"]` | 三种传输均发送 `capabilities: {}` |
| 工具 `_meta.ui.resourceUri` / `visibility` | `tools/list` 只解 `name/description/inputSchema` |
| `resources/read` 取 `ui://` 资源 | 宿主侧从不读资源；`hive mcp run` 仅作文本打印 |
| 沙箱 iframe + postMessage 桥 | 前端 `iframe` / `postMessage` 匹配数为 0 |
| 结果中的 `structuredContent` / `_meta` | 被 `SplitMCPContent` 压平为 text + image |

### 0.2 范围

**实现（host 子集，覆盖 spec 2026-01-26 的 host 义务）：**

1. 扩展能力协商（client 侧声明；记录 server 侧声明）
2. `_meta.ui` 解析（嵌套形式 + 已弃用的扁平 `ui/resourceUri`），`visibility` 准入
3. `ui://` 资源读取、MIME 门禁、服务端缓存（TTL + 容量）
4. 工具结果双通道：模型通道（text，不变）/ UI 通道（原始 `CallToolResult`）
5. Web 宿主的 **双 iframe 沙箱代理**（第二来源），CSP 由 `_meta.ui.csp` 构造并注入
6. postMessage 桥：`ui/initialize` 握手、`tool-input` / `tool-result`、`tools/call`、`resources/read`、`ui/open-link`、`ui/message`、`ui/update-model-context`、`ui/request-display-mode`、`ui/notifications/size-changed`、`ui/resource-teardown`、`ping`、`notifications/message`
7. 审计日志（View 发起的每个 RPC）

**明确不做（登记为后续）：** `externalUrl` 内容类型；`domain`（专属来源）分配；多 View 间通信；截图/预览；`tool-input-partial` 流式参数（宿主 MAY）；`ui/notifications/host-context-changed` 的主题/尺寸推送（宿主 MAY，首版仅随 `initialize` 下发 `hostContext`）。

**不在改动面：** `internal/mcpregistry/nativecli`（`hive mcp run` 是 CLI，不渲染 UI；其 initialize 帧被 parity 测试钉住）、`internal/queenmail/mcp_stdio.go`（hive 作为 *server*，首版不对外提供 UI 资源）。

---

## 1. 设计目标

| ID | 目标 | 可验证方式 |
|---|---|---|
| **G1 规范一致** | 实现 spec 2026-01-26 host 义务子集；字段名、消息名、错误码与规范逐字一致 | 契约测试逐字段断言；`docs/e2e-assets/mcp-apps/` 固定帧 |
| **G2 零回归** | 无 `_meta.ui` 的工具走**改动前同一条代码路径**：同样的 JSON-RPC 帧、同样的结果压平、同样的事件 | 既有 parity 测试全绿 + 性质测试 `TestMCPAppsNonUIToolPathUnchanged` |
| **G3 优雅降级** | app 路径任一步失败（资源缺失、MIME 不符、读失败、超限、无沙箱来源）都退化为模型本应收到的文本结果；UI 故障永不变成 agent 可见错误 | 性质测试 `TestMCPAppsDegradationEquivalence`；模型检查器 INV-17 |
| **G4 构造即安全** | 不可信服务端内容：(a) 不能在宿主来源执行；(b) 不经宿主策略检查不能触达任何宿主能力；(c) 不能跨服务端调用；(d) 不能调用非 `app` 可见工具；(e) 不能放松 CSP；(f) 不能让宿主在 `initialized` 之前向 View 发消息 | INV-06…INV-14，模型检查器穷举 + 定理 T2/T3 |
| **G5 可审计** | View 发起的每个 RPC 记录 method / server / tool / 结果 | `mcp_app_rpc` 日志行；e2e 资产断言 |
| **G6 回放稳定** | 转录事件携带**描述符**而非 HTML，刷新后可重渲染，且事件日志不被 HTML 撑大 | `tool_call_completed.ui` 字段契约；前端回放测试 |
| **G7 资源有界** | HTML ≤ 2 MiB；缓存 ≤ 128 条、TTL 10 min；每 View 并发代理请求 ≤ 8；View→宿主消息 ≤ 50/s | 常量 + 单测 |
| **G8 形式化落地** | 协议子集有显式状态机模型；安全不变量在有限模型上**穷举**检查；关键定理有书面证明；实现与模型共享同一组不变量 ID | `formal/MCPAppsHost.tla`、`internal/mcpapps/formal`、[证明文档](2026-12-18-mcp-apps-host-proof.md) |

---

## 2. 架构

```
MCP server ──stdio/http/sse──▶ ┌──────────── go_hive (Go) ──────────────────────────────┐
   tools/list {_meta.ui}       │ internal/tools/mcp_apps.go      类型、_meta.ui 解析、CSP  │
   resources/read ui://        │ internal/tools/mcp_apps_client.go  MCPAppsClient 接口+3实现 │
   tools/call (raw result)     │ internal/tools/mcp_ui_resource.go  资源缓存 + MIME 门禁    │
                               │ internal/tools/mcp_registry.go   visibility 准入、UI 执行器 │
                               │ internal/cli/mcp_loader.go       进程级 MCPAppsHost（路由用）│
                               │ internal/server/routesmcp/       apps-config / ui-resource │
                               │                                  / ui-call + 沙箱监听      │
                               │ internal/mcpapps/{policy,formal} 纯策略函数 + 模型检查器    │
                               └──────────────┬───────────────────────────┬──────────────┘
        SSE tool_call_completed {ui:{…}}     │                           │ 第二来源（不同端口）
                                              ▼                           ▼
┌──────────────────────── frontend (React) ───────────────────────────────────────────────┐
│ chat-helpers.ts  保留 entry.ui（描述符）      ChatPanel.tsx  渲染 <McpAppView ui=…/>      │
│ McpAppView.tsx   宿主桥：postMessage ⇄ JSON-RPC；校验 event.source；限速；teardown        │
│ mcp-apps/bridge.ts  纯函数：解析/分类/校验/构造 initialize result（可单测）              │
│ api/mcp.ts       fetchUiResource / callAppTool                                             │
└──────────────────────────────┬─────────────────────────────────────────────────────────┘
                               │ iframe src = sandboxOrigin/mcp-apps-sandbox.html
                               ▼
                   ┌──────── 沙箱代理页（来源 ≠ 宿主） ────────┐
                   │ sandbox="allow-scripts allow-same-origin" │
                   │ 收 sandbox-resource-ready → 建 inner iframe │
                   │ inner: sandbox="allow-scripts"（无 same-origin）│
                   │ srcdoc = HTML + <meta CSP>；双向转发非 sandbox-* 消息 │
                   └──────────────────────────────────────────┘
```

### 2.1 组件职责

| 组件 | 职责 | 不做 |
|---|---|---|
| `tools.ParseMCPToolUI` | 从 `_meta` 解析 `resourceUri`、`visibility`；规范化；丢弃非法值 | 不发网络请求 |
| `tools.MCPAppsClient` | `ReadResource(uri)`、`CallToolRaw(name,args)` | 不解释策略 |
| `tools.UIResourceCache` | (server,uri)→内容；TTL、容量、大小上限 | 不构造 CSP |
| `tools.BuildCSP(meta)` | 由 `_meta.ui.csp` 构造策略串 | 不接受策略串以外的来源 |
| `tools.InjectCSPMeta(html, csp)` | 把 `<meta http-equiv=CSP>` 注入 HTML | 不改写其它内容 |
| `mcpapps`（纯函数包） | `ValidateOpenLink`、`IsAppCallable`、`SandboxAttribute()`、`NormalizeMCPAppsMimeType` | 无 I/O |
| `mcpRuntime`（进程级） | 路由用：按 server 取 client、取工具元数据 | 不持有会话状态 |
| `McpAppView` | 每个工具调用一个实例；持有 phase 状态机 | 不直接访问 iframe 内容 |

### 2.2 数据流（一次带 UI 的工具调用）

```
1. 注册：tools/list → MCPTool{UI:{ResourceUri,Visibility}} → registry
        visibility ∌ "model" ⇒ 不进 agent 工具表；仅登记为 app 工具
2. 调用：agent → executor → client.CallToolRaw → MCPCallResult{Content,StructuredContent,Meta,IsError}
3. 执行器返回 envelope {"_text": SplitMCPContent(content).text, "_images": …, "_ui": {descriptor}}
4. wrapToolResult → ToolResult{Content=_text, ImageContent, UIContent=[descriptor]}
5. agentloop：Content 进对话（模型通道）；UIContent 不进对话
6. emitter → tool_call_completed.data.ui = descriptor（含 raw result 与 arguments）
7. 前端：ChatPanel 渲染 McpAppView(ui) → GET ui-resource → 沙箱代理 → View
8. View: ui/initialize → 宿主应答 → initialized → tool-input → tool-result
9. View: tools/call → POST ui-call（同 server、app 可见）→ 结果回到 View
```

`descriptor`（即事件的 `ui` 字段）：

```json
{
  "resource_uri": "ui://weather/dashboard",
  "server": "weather",
  "tool": "get_weather",
  "arguments": {"location":"SF"},
  "result": {"content":[…], "structuredContent":{…}, "_meta":{…}, "isError":false},
  "mime_types": ["text/html;profile=mcp-app"]
}
```

---

## 3. 协议状态机（宿主侧，每个 View 一个实例）

```
            ┌────────────┐ proxy-ready    ┌──────────────┐ resource-ready(HTML+CSP)
 mount ───▶ │ Mounting   │ ─────────────▶ │ ProxyReady   │ ──────────────────────┐
            └────────────┘                └──────────────┘                        │
                                                                                ▼
   ┌───────────────────┐  ui/initialize(req)   ┌────────────────────┐   initialized(notif)
   │ AwaitingInitialize│ ────────────────────▶ │ AwaitingInitialized│ ───────────────────┐
   └───────────────────┘   respond init result └────────────────────┘                     │
            │ 重复 initialize ⇒ -32600（不回退 phase）                                       ▼
            │                                                                   ┌───────┐
            └──────────────────────────────────────────────────────────────────▶│ Ready │
                                                                                └───┬───┘
       Ready 内：宿主按序发送 tool-input（≤1 次）→ tool-result（结果已知时）                │
       View 可发：tools/call、resources/read、ui/message、ui/update-model-context、        │
                 ui/open-link、ui/request-display-mode、ping、notifications/message、      │
                 ui/notifications/size-changed                                             │
                                                                                                │ unmount
                                                     ui/resource-teardown(req) ◀──────────┘
                                                     等待 ≤ T_teardown（默认 2s）
                                                                │
                                                                ▼
                                                          ┌───────────┐
                                                          │ TornDown  │ → 移除 iframe
                                                          └───────────┘
```

**宿主 → View 的发送规则（与 phase 的关系）：**

| 消息 | 允许的 phase |
|---|---|
| `ui/notifications/sandbox-resource-ready`（发给代理，非 View） | `ProxyReady` |
| `McpUiInitializeResult`（应答） | `AwaitingInitialize`（应答后进入 `AwaitingInitialized`） |
| `ui/notifications/tool-input` | `Ready`，至多 1 次 |
| `ui/notifications/tool-result` | `Ready`，且 `tool-input` 已发 |
| `ui/resource-teardown` | `Ready` |
| 任何对 View 请求的 response | 任意 phase（应答不改变 phase） |

**View → 宿主请求的处理规则：**

| 方法 | phase 要求 | 宿主策略检查 | 失败错误码 |
|---|---|---|---|
| `ui/initialize` | `AwaitingInitialize` | 重复 ⇒ 拒绝 | `-32600` |
| `tools/call` | `Ready` | server 绑定 + `visibility ∋ app` | `-32602`（不可见）/ `-32000`（执行失败透传） |
| `resources/read` | `Ready` | server 绑定；`uri` 任意 MCP 资源（同 server） | `-32602` |
| `ui/open-link` | `Ready` | `http(s)` 且用户确认 | `-32000` |
| `ui/message` | `Ready` | 文本块、长度上限 | `-32602` |
| `ui/update-model-context` | `Ready` | 覆盖式存储（最后一条生效） | `-32602` |
| `ui/request-display-mode` | `Ready` | `mode ∈ appCapabilities.availableDisplayModes` 且宿主支持；否则返回当前 mode | 成功（返回实际 mode） |
| `ping` | 任意 | — | — |
| `notifications/message` | 任意 | 记日志 | — |

---

## 4. 不变量

### 4.1 协议与生命周期

| ID | 不变量 | 非形式陈述 |
|---|---|---|
| **INV-MCPAPP-01** | NoPreInitSend | 宿主向 View 发送的任何**应用层**消息（非应答）只在 `Ready` 发出；`initialized` 之前宿主只会向**代理**发 `sandbox-resource-ready` |
| **INV-MCPAPP-02** | SingleInit | 每个 View 宿主至多应答一次 `ui/initialize`；重复请求得到 `-32600` 且不改变 phase |
| **INV-MCPAPP-03** | OneRespPerId | 对 View 的每个请求 id，宿主恰发送一个同 id 的 response；对 notification 永不发送 response |
| **INV-MCPAPP-04** | InputBeforeResult | `tool-input` 至多发送一次，且先于任何 `tool-result` |
| **INV-MCPAPP-05** | TeardownBeforeUnmount | 从 `Ready` 移除 iframe 之前必已发送 `ui/resource-teardown`；等待有上界 `T_teardown` |

### 4.2 安全

| ID | 不变量 | 非形式陈述 |
|---|---|---|
| **INV-MCPAPP-06** | SourceBinding | 宿主只接受 `event.source === 自家代理.contentWindow` 的消息；代理只转发 `event.source === 自家 inner.contentWindow` 的消息 |
| **INV-MCPAPP-07** | ServerScoping | View 的 `tools/call` / `resources/read` 只在**交付该 View 资源的服务端**的连接上执行；消息体不能改变目标服务端 |
| **INV-MCPAPP-08** | AppVisibility | View 的 `tools/call(t)` 成功 ⇒ `visibility(t) ∋ "app"`（默认 `["model","app"]`）；`visibility(t) = ["app"]` ⇒ `t` 不出现在 agent 工具表 |
| **INV-MCPAPP-09** | CSPNonLoosening | `origins(CSP(r)) ⊆ Keywords ∪ D(r)`，其中 `D(r)` 是 `_meta.ui.csp` 中出现的来源集合，`Keywords = {'self','unsafe-inline','none',data:}` |
| **INV-MCPAPP-10** | MimeGate | HTML 送达代理 ⇒ 它来自一次 `resources/read`，其 `contents[0].uri == 请求 uri` 且规范化 MIME `== text/html;profile=mcp-app` |
| **INV-MCPAPP-11** | InnerSandboxFixed | inner iframe 的 `sandbox` 属性恒为 `allow-scripts`；永不包含 `allow-same-origin`、`allow-top-navigation`、`allow-popups`、`allow-forms` |
| **INV-MCPAPP-12** | OriginSeparation | `origin(proxy) ≠ origin(host)`；配置解析时不满足 ⇒ apps 整体禁用（不是静默降级到同源） |
| **INV-MCPAPP-13** | Bounded | HTML ≤ `MaxHTMLBytes`；缓存条目 ≤ `MaxEntries` 且 TTL ≤ `MaxTTL`；每 View 在途代理请求 ≤ `MaxInflight`；View→宿主消息速率 ≤ `MaxMsgRate` |
| **INV-MCPAPP-14** | OpenLinkConsent | `ui/open-link` 只打开 `http:`/`https:` URL，且必须经用户显式确认 |

### 4.3 保真与降级

| ID | 不变量 | 非形式陈述 |
|---|---|---|
| **INV-MCPAPP-15** | ResultFidelity | 送达 View 的 `ui/notifications/tool-result.params` 与服务端返回的 `CallToolResult`（`content`、`structuredContent`、`_meta`、`isError`）逐字段相等 |
| **INV-MCPAPP-16** | ModelContextIsolation | `structuredContent` 与 `_meta` 永不进入模型对话；模型看到的工具结果文本与无 UI 时完全相同 |
| **INV-MCPAPP-17** | GracefulDegradation | app 路径任一步失败 ⇒ agent 的 `ToolResult` 与非 app 路径逐字节相同 |
| **INV-MCPAPP-18** | NonUIPathUnchanged | 无 `_meta.ui` 的工具：不调用 `CallToolRaw`、不产生 `_ui`、事件无 `ui` 字段；JSON-RPC 帧与改动前一致 |

### 4.4 活性

| ID | 活性 | 非形式陈述 |
|---|---|---|
| **LIV-MCPAPP-01** | InitAnswered | 合规 View 发出 `ui/initialize` 后，宿主最终应答 |
| **LIV-MCPAPP-02** | TeardownTerminates | teardown 等待不超过 `T_teardown`；卸载永不阻塞 |

---

## 5. 安全模型

### 5.1 信任边界

| 主体 | 信任级别 | 说明 |
|---|---|---|
| MCP server 及其 HTML/JS | **不可信** | 视为攻击者：可交付恶意 HTML、可试图越权调用、可钓鱼 |
| 沙箱代理页 | 可信（宿主代码，第二来源） | 只做转发与 inner iframe 装载 |
| 宿主页面与 `/api` | 可信 | 同来源；沙箱来源不能读取其响应（无 CORS 头） |
| 用户 | 可信 | `ui/open-link` 的最终裁决者 |

### 5.2 威胁 → 缓解 → 不变量

| 威胁 | 缓解 | 不变量 |
|---|---|---|
| 恶意 HTML 在宿主来源执行 | 第二来源代理 + inner `sandbox=allow-scripts`（无 same-origin ⇒ 不透明来源） | INV-11, INV-12 |
| View 读宿主 DOM/localStorage | 同源策略：来源不同 | INV-12 |
| View 冒充另一个 View | `event.source` 绑定 | INV-06 |
| View 调用其它 server 的工具 | 处理器闭包绑定 server，消息体无 server 参数 | INV-07 |
| View 调用隐藏工具 | `visibility ∋ app` 检查 | INV-08 |
| View 放宽 CSP 外联 | CSP 只由 `_meta.ui.csp` 构造；多个 CSP meta 只能相交 | INV-09 |
| 非 app 资源被当 HTML 渲染 | MIME + uri 门禁 | INV-10 |
| 钓鱼链接 | `ui/open-link` 仅 http(s) + 用户确认；inner 无 `allow-top-navigation`/`allow-popups` | INV-14, INV-11 |
| 资源耗尽 | 大小/容量/并发/速率上限 | INV-13 |
| UI 故障干扰 agent | 降级到文本 | INV-17 |

### 5.3 CSP 构造（与规范 §Security Implications 一致）

```
default-src 'none';
script-src 'self' 'unsafe-inline' {resourceDomains*};
style-src  'self' 'unsafe-inline' {resourceDomains*};
connect-src 'self' {connectDomains*};          ← 规范文本；go_hive 额外剔除 'self' 以外的隐式来源见 §5.4
img-src    'self' data: {resourceDomains*};
font-src   'self' {resourceDomains*};
media-src  'self' data: {resourceDomains*};
frame-src  {frameDomains*} | 'none';
object-src 'none';
base-uri    {baseUriDomains*} | 'self';
```

每个 `{…*}` 是对 `_meta.ui.csp` 对应数组的 **逐字拼接**（经属性转义）。来源 token 只可能来自 `D(r)`，这就是 INV-09 的构造性证明（见证明文档 T3）。

### 5.4 一处有意收紧

规范 CSP 示例里 `connect-src 'self' …`。在 `srcdoc` inner iframe 中 `'self'` 是不透明来源，实际等价于无；保留它不会放宽，因此**逐字遵循规范**，不自行改写。

---

## 6. 形式化概览

详细模型与证明见 [2026-12-18-mcp-apps-host-proof.md](2026-12-18-mcp-apps-host-proof.md)。这里给出索引：

| 产物 | 位置 | 作用 |
|---|---|---|
| TLA+ 模块 | `formal/MCPAppsHost.tla` + `.cfg` | 人可读的形式状态机；不变量以 TLA+ 公式书写 |
| Go 穷举检查器 | `go-hive/internal/mcpapps/formal/` | 在 CI 中机器检查同一组不变量（无需 Java/TLC） |
| 性质测试 | `go-hive/internal/mcpapps/*_test.go`、`internal/tools/mcp_apps_*_test.go` | 对任意输入检查 CSP、解析、降级等定理的可执行形式 |
| 证明文档 | `docs/2026-12-18-mcp-apps-host-proof.md` | T1–T6 的书面证明 |

| 定理 | 结论 | 方法 |
|---|---|---|
| T1 | INV-01…05 在生命周期模型所有可达状态成立 | 有限模型穷举 + 归纳证明 |
| T2 | INV-07、INV-08 对任意服务端集合与 visibility 赋值成立 | 结构证明（处理器类型不含 server 参数）+ 穷举 |
| T3 | INV-09 对任意 `_meta.ui.csp` 成立 | 对指令列表归纳 + 性质测试 |
| T4 | INV-15、16、17、18 | 执行器分支的案例分析 |
| T5 | LIV-01、02 | 构造性（无阻塞等待；teardown 定时器） |
| T6 | 来源隔离 | 浏览器同源策略论证 |

---

## 7. 配置与运维

| 键 | 默认 | 说明 |
|---|---|---|
| `mcp.apps.enabled` | `false` | 总开关（默认关闭：开启会多起一个 loopback 监听）。开启时 initialize 声明扩展并渲染；关闭时带 UI 的工具退化为纯文本 |
| `mcp.apps.sandbox_origin` | 自动 | 形如 `http://127.0.0.1:<port>`；必须与宿主来源不同（INV-12）。为空时 serve 自动在 loopback 上另开一个端口 |
| `mcp.apps.max_html_bytes` | `2097152` | INV-13 |
| `mcp.apps.cache_ttl_seconds` | `600` | INV-13 |

新增路由（登记到 `contracts/api-routes.json` 的 Go 额外路由例外）：

| 路由 | 用途 |
|---|---|
| `GET /api/mcp/apps-config` | `{enabled, sandboxOrigin, mimeTypes}` |
| `GET /api/mcp/servers/{name}/ui-resource?uri=ui://…` | 取 UI 资源（服务端缓存；MIME 门禁） |
| `POST /api/mcp/servers/{name}/ui-call` | View 的 `tools/call` 代理（server 绑定 + app 可见） |

沙箱监听：`GET <sandbox_origin>/mcp-apps-sandbox.html`，响应头 `Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-src 'self' blob: data:`；`X-Content-Type-Options: nosniff`。

---

## 8. 测试策略

| 层 | 内容 |
|---|---|
| 单测（Go） | `_meta.ui` 解析矩阵（嵌套/扁平/非法/缺省）；MIME 规范化；CSP 构造逐指令；CSP 注入三种 HTML 形态；缓存 TTL/容量；三种传输的 `ReadResource`/`CallToolRaw`（用假服务端） |
| 性质测试（Go） | `origins(CSP(r)) ⊆ Keywords ∪ D(r)`；非 UI 工具路径不变；降级等价；sandbox 属性恒等；open-link 方案 |
| 模型检查（Go） | 穷举状态空间，断言 INV-01…05、07、08；输出状态数 |
| 前端（vitest） | bridge 解析/分类/源校验/限速；`McpAppView` 用合成 message 事件驱动握手与 tool-call 代理；回放保留 `ui` |
| 契约 | `api-routes.json` 登记；`sse-frames` 不变（无 UI 工具的黄金流不受影响） |
| e2e 资产 | `docs/e2e-assets/mcp-apps/`：一个最小 MCP Apps server（stdio，Python/Node 任一）+ 固定的 initialize / tools/list / resources/read 帧 |
