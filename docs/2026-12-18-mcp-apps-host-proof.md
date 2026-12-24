# MCP Apps 宿主 — 形式模型与证明

日期：2026-12-18 · 对应设计：[2026-12-18-mcp-apps-host-design.md](2026-12-18-mcp-apps-host-design.md) · 规范：MCP Apps `io.modelcontextprotocol/ui`，spec `2026-01-26`

本文件给出 go_hive MCP Apps 宿主子集的**形式模型**、**不变量**与**定理证明**。三类产物互为印证：

| 产物 | 角色 | 机器检查方式 |
|---|---|---|
| `formal/MCPAppsHost.tla` | 人可读的 TLA+ 状态机，定理以不变量公式书写 | TLC（需 Java；本机无 Java，故下列 cfg 未在此机器上运行） |
| `go-hive/internal/mcpapps/formal/checker.go` | 与 TLA+ 同构的显式状态穷举检查器 | `go test ./internal/mcpapps/formal/`（CI 必跑） |
| `internal/tools/mcp_apps*_test.go`、`routes_mcp_apps_test.go`、`sandbox_test.go`、前端 `bridge.test.ts` | 实现层定理的可执行形式 | `go test` / `vitest` |

**结论先行**：对有限模型（1 个 View、2 个服务端、3 个可见性类别的工具、2 个声明来源 + 1 个"流氓"来源、2 个请求 id、执行日志 ≤ 3）的 4 个配置，穷举 **6 850 个可达状态 / 620 103 条边**（MimeOK 配置）与 **81 / 7 479**（降级配置），INV-01…05、07、08、09、10、15、17 **零违例**；7 个变异（故意注入的宿主 bug）**全部被检出**。无穷部分的定理（CSP 非放宽、服务端绑定、降级等价、活性、来源隔离）在下文逐条证明。

---

## 0. 记法

- 一个 **View** 对应一次带 `_meta.ui` 的工具调用。宿主为它维护一个 phase 状态机。
- `Phase = {Mounting, ProxyReady, AwaitingInitialize, AwaitingInitialized, Ready, TornDown}`。
- `ViewServer ∈ Servers`：交付该 View 资源的服务端（常量）。
- `Vis : Tools → 𝒫({"model","app"})`：工具可见性（常量）。
- `MimeOK ∈ 𝔹`：`resources/read` 的答案是否通过 MIME/URI 门禁（常量；两种取值各跑一次）。
- 宿主与 View 之间的消息为 JSON-RPC 2.0；`ViewRequest(id, m, srvArg, toolArg)` 中 `srvArg` 是 View **声称**的服务端，`toolArg` 是它声称的工具。

状态变量（与 `checker.go` 的 `state` 结构体一一对应）：

| 变量 | 含义 |
|---|---|
| `phase` | 当前阶段 |
| `resourceSent` | 宿主已向代理发送 `sandbox-resource-ready`（仅 MimeOK 时可能） |
| `declared` / `cspOrigins` | 资源声明的 CSP 来源集合 `D(r)` / 宿主构造的策略中出现的来源集合 |
| `initAnswered` | 已应答的 `ui/initialize` 数（0/1） |
| `toolInputSent` / `toolResultSent` | 是否已发送 `tool-input` / `tool-result` |
| `resultKnown` / `serverResult` / `deliveredResult` | 服务端结果是否到达 / 原始结果 / 送达 View 的结果 |
| `requests` / `responses` | 每个请求 id 的请求数与应答数 |
| `preInitSends` | 在非 Ready 阶段向 View 发送的应用层消息数（饱和于 1） |
| `unmountWithoutTeardown` | 是否在 Ready 阶段未经 teardown 卸载 |
| `execLog` | 宿主代 View 执行的 `⟨server, tool⟩` 序列（长度 ≤ 3） |

**抽象掉的东西**（证明不覆盖）：浏览器同源策略的具体实现（T6 单独论证）、超时（teardown 视为瞬时，LIV-02 由定时器构造论证）、传输层（结果作为整体值到达）、代理页的转发细节（INV-06 的代理侧由 `sandbox_test.go` 的代码级断言覆盖）。

---

## 1. 转移关系

动作与前置条件（TLA+ `Next` 的逐条对应）：

| 动作 | 前置 | 效果要点 |
|---|---|---|
| `ProxyReady` | `phase = Mounting` | `phase := ProxyReady` |
| `HostResourceReady(d)` | `phase = ProxyReady`，`d ⊆ Domains` | 若 `MimeOK`：`resourceSent := true`，`declared := d`，`cspOrigins := BuildCSP(d)`，`phase := AwaitingInitialize`；否则 `phase := TornDown` |
| `ViewInit(id)` | `phase = AwaitingInitialize`，`initAnswered = 0` | `initAnswered := 1`，`phase := AwaitingInitialized`，`requests[id]++`，`responses[id]++` |
| `ViewInitDuplicate(id)` | 否则 | phase 不变，`requests[id]++`，`responses[id]++`（错误应答） |
| `ViewNotification("initialized")` | `phase = AwaitingInitialized` | `phase := Ready`；`toolInputSent := true`；若 `resultKnown` 则 `toolResultSent := true, deliveredResult := serverResult`；`preInitSends += [phase' ≠ Ready]` |
| `ViewNotification(m)`，其他 m | 任意 | 无变化，**不应答** |
| `ResultArrives(r)` | `¬resultKnown` | `resultKnown := true, serverResult := r`；若 `phase = Ready` 则转发（`toolResultSent, deliveredResult := r`） |
| `ViewRequest(id, m, srv, t)` | 任意 | `requests[id]++`，`responses[id]++`；`m = tools/call ∧ phase = Ready ∧ "app" ∈ Vis[t]` ⇒ `execLog := execLog · ⟨ViewServer, t⟩`；`m = resources/read ∧ phase = Ready` ⇒ `execLog := execLog · ⟨ViewServer, "resources/read"⟩` |
| `Teardown` | `phase = Ready` | `phase := TornDown` |
| `Unmount` | `phase ≠ Ready` | 无变化 |

注意 `ViewRequest` **忽略 `srv`**：执行服务端恒为 `ViewServer`。这不是模型的"假设"，而是宿主实现的类型事实——见 T2。

---

## 2. 定理与证明

### T1（生命周期安全）— INV-01, 02, 03, 04, 05, 15 在所有可达状态成立

**陈述.** 对 `Spec = Init ∧ □[Next]` 的每个可达状态 `s`：
- (a) `s.preInitSends = 0`
- (b) `s.initAnswered ≤ 1`
- (c) `∀ id : s.responses[id] = s.requests[id]`
- (d) `s.toolResultSent ⇒ s.toolInputSent`
- (e) 从 `s.phase = Ready` 不存在 `Unmount` 边
- (f) `s.toolResultSent ⇒ s.deliveredResult = s.serverResult`

**证明.**
(a) 归纳于动作数。`Init` 给出 `preInitSends = 0`。唯一改变它的是 `AppSends(n)`，它出现在两处：`ViewNotification("initialized")` 与 `ResultArrives`。前者在同一动作内先置 `phase' = Ready` 再调用 `AppSends`，而 `AppSends` 以 **新** phase 判定，故增量为 0；后者的 `AppSends` 只在 `phase = Ready` 分支被调用，增量亦为 0。其余动作不改 `preInitSends`。∎

(b) 只有 `ViewInit` 把 `initAnswered` 从 0 置 1，其前置要求它为 0；`ViewInitDuplicate` 不改它。故 `initAnswered ∈ {0,1}` 恒成立。∎

(c) 每个 `ViewRequest`/`ViewInit`/`ViewInitDuplicate` 动作对 `requests[id]` 与 `responses[id]` 各加 1；通知类动作两者都不加（`ViewNotification` 的 UNCHANGED 列表包含 `requests, responses`）。初始两者相等（均为 0），因此每个动作保持相等。∎

(d) `toolResultSent` 置真的两处：`ViewNotification("initialized")` 同一动作内先置 `toolInputSent' = TRUE`；`ResultArrives` 的 Ready 分支要求 `phase = Ready`，而到达 Ready 的唯一边（`ViewNotification("initialized")`）已置 `toolInputSent = TRUE`，且无动作将其复位。∎

(e) `Unmount` 的前置为 `phase ≠ Ready`。检查器额外断言：任何 Ready 状态的后继中无标签为 `Unmount` 的边。∎

(f) `deliveredResult` 仅在 `toolResultSent` 置真的同一动作中被赋值为 `serverResult`（`ViewNotification` 取当时的 `serverResult`，`ResultArrives` 取刚到达的 `r = serverResult'`）。`serverResult` 只在 `resultKnown = false` 时被 `ResultArrives` 改写，而 `toolResultSent = true` 蕴含 `resultKnown = true`，故其后 `serverResult` 不再变化。∎

**机器检查.** `TestMCPAppsHostInvariants` 对 4 个配置穷举：MimeOK 配置各 6 850 状态 / 620 103 边，降级配置各 81 / 7 479，违例 0。变异 `ResultBeforeInit`（在 AwaitingInitialized 转发结果）触发 (a)；`DoubleRespond` 触发 (c)；`UnmountsReadyView` 触发 (e)。

### T2（服务端绑定与 app 可见性）— INV-07, INV-08 对任意服务端集合与可见性赋值成立

**陈述.** 对任意 `Servers`、`Tools`、`Vis`、`ViewServer`：所有可达状态中，(a) `∀ ⟨σ,t⟩ ∈ execLog : σ = ViewServer`；(b) `∀ ⟨σ,t⟩ ∈ execLog : t ≠ "resources/read" ⇒ "app" ∈ Vis[t]`；(c) `"model" ∉ Vis[t]` 的工具 `t` 不出现在 agent 工具表与可搜索目录中。

**证明.**
(a)（结构证明）模型中 `execLog` 的追加只发生在 `ViewRequest` 的两个分支，且写入的 server 分量是常量 `ViewServer`，从不读取 `srvArg`。实现中对应的事实是类型层面的：`handleUICall(w, r, deps)` 从 `r.PathValue("name")` 取服务端并调用 `host.AppTool(name, toolName)` 与 `host.AppClient(name)`；请求体只解码 `tool` 与 `arguments`（`routes_mcp_apps.go::handleUICall`），**没有任何代码路径把 body 中的字段当作服务端**。前端 `McpAppView` 调用 `mcpAppsApi.callAppTool(server, …)` 时 `server` 取自描述符 `ui.server`（由运行时在注册时写入），不取自消息。因此对任意 `Servers`，(a) 成立。∎

(b) 模型中 `tools/call` 追加日志的前置含 `AppVisible(toolArg)`。实现中 `handleUICall` 要求 `tool.UI.VisibleTo("app")`，否则 403；且 `mcpAppTools` 索引在注册时只收录 `VisibleTo("app")` 的工具（`mcp_registry.go::registerMCPServerInner`）。两层检查任一成立即可。∎

(c) 注册循环在 `mcpTool.UI != nil ∧ ¬VisibleTo("model")` 时 `continue`，该 `continue` 位于目录登记与 `r.Register` 之前，故此类工具既不进 `mcpFullCatalog` 也不进 `r.tools`。`TestMCPAppsAdmissionHidesAppOnlyTools` 固定了这一点。∎

**机器检查.** 变异 `BindsAttackerServer`（改为执行 `srvArg`）触发 INV-07；`IgnoresVisibility` 触发 INV-08。

### T3（CSP 非放宽）— INV-09 对任意 `_meta.ui.csp` 成立

**陈述.** 设 `D(r)` 为资源 `r` 的 `_meta.ui.csp` 四个数组中通过 `cspDomainToken` 校验的来源集合，`K = {"'self'", "'unsafe-inline'", "'none'", "data:"}`。则对任意输入，`origins(BuildCSP(r)) ⊆ K ∪ D(r)`，其中 `origins(p)` 是策略串中所有非指令名 token 的集合。

**证明.** 对 `BuildCSP` 的指令列表归纳。每条指令形如 `name: join(keywords_i, list_i)`，其中 `join` 的输出是 `keywords_i` 与 `cspCleanDomains(list_i)` 的空白连接。`keywords_i ⊆ K`（逐一列出：`'self'`、`'unsafe-inline'`、`data:`、`'none'`，无其他）。`cspCleanDomains(list_i) ⊆ cspDomainList(list_i) ⊆ D(r)`，因为 `cspDomainList` 只保留匹配 `cspDomainToken` 的元素，而 `D(r)` 的定义正是这些元素。两条空列表的回退（`frame-src 'none'`、`base-uri 'self'`）产生的 token 亦属 `K`。指令名本身（`default-src` 等）不是 `origins(·)` 的元素。故每条指令贡献的 token ⊆ `K ∪ D(r)`，有限并保持该包含关系。∎

**推论（注入安全）.** `cspDomainToken` 禁止空白、`;`、`"`、`'`、`<`、`>` 进入来源 token，故一个 token 不能跨越 CSP 指令边界或 HTML 属性边界；`EscapeCSPAttr` 对属性边界再做一次转义。多条 CSP meta 在浏览器中取交集，View 自带的 meta 不能放宽宿主策略。

**机器检查.** `TestBuildCSPNonLoosening` 对 13 种敌意 token 的随机组合运行性质测试；`TestParseMCPCSPDropsMalformedTokens` 固定丢弃规则；`TestInjectCSPMeta` 固定"策略领先文档"与属性转义。

### T4（保真、隔离、降级、零回归）— INV-15, 16, 17, 18

**陈述.** 对带 UI 的工具 `t` 与服务端返回的任意原始结果 `ρ`：
- (a) 送达 View 的 `ui/notifications/tool-result.params` 等于 `DecodeMCPCallResult(ρ)` 的 `content/structuredContent/_meta/isError`；
- (b) 模型对话中的工具结果文本等于 `Legacy(ρ)`——即无 UI 路径对同一 `ρ` 产生的值；
- (c) 若 UI 路径任一步失败（无 Raw、Raw 不可解码、`ReadResource` 失败、MIME 不符、超限），模型结果仍等于 `Legacy(ρ)` 或等于无 UI 路径对同一错误的产出；
- (d) 无 `_meta.ui` 的工具不调用 `CallToolDual`，不产生描述符，事件无 `ui` 字段。

**证明.**
(a) `mcpAppDescriptor` 把 `result.ToMap()` 原样放入描述符；`ToMap` 对 `structuredContent` 保留 `json.RawMessage`（字节级原样），对 `_meta` 原样传递，`isError` 为真时才出现（与规范示例一致，字段相等）。`chat_turn_emitter` → `EmitToolCallCompletedUI` → SSE `data.ui` → `chat-helpers` 保留 `ui[0]` → `McpAppView` 把 `ui.result` 作为 `tool-result` 的 params 发出，中途无变换。∎

(b)(c) 执行器的 UI 分支（`callMCPAppTool`）返回值的模型面永远是 `outcome.Legacy`，而 `outcome.Legacy` 由 `CallToolDual` 在**同一个响应**上用与无 UI 路径**同一个函数**计算（stdio/sse：`mcpCallResultValue`；http：`callToolHTTPDual` 中与 `callToolHTTP` 逐行相同的分支）。`wrapToolResult` 的 `_ui` 分支从 `_legacy` 恢复 `Content/ImageContent`：对 `string`、`{_text,_images}` 信封、其它 map、`nil` 四种情形分别与无 UI 分支的产出相同（见该函数注释与 `switch`）。失败情形：`CallToolDual` 返回错误时，UI 分支执行与无 UI 分支相同的日志与 `{"error": …}` 信封；`Raw` 缺失或不可解码时直接返回 `legacy`。`TestMCPAppsDegradationEquivalence` 对 9 种 `ρ` × 4 种失败方式逐字节比较 `Content`、`ImageContent`、`IsError`。∎

(d) `makeMCPExecutor` 仅在 `ui != nil` 时进入 UI 分支；`ui` 来自 `ParseMCPToolUI(meta)`，无 `_meta.ui` 时为 `nil`。`TestMCPAppsNonUIToolPathUnchanged` 固定 `dualCalls = 0` 与 `UIContent = nil`。既有 parity 测试（`mcp_client_test.go`、`mcp_pagination_test.go`、`mcp_server_requests_test.go`）继续通过，说明无 UI 工具的 JSON-RPC 帧与结果压平未变（`CallTool` 现在是 `CallToolDual` 的投影，但 `initialize` 的 `capabilities` 多了扩展声明——这是规范要求的有意变更，见 §4）。∎

### T5（活性）— LIV-01, LIV-02

**陈述.** (a) 合规 View 发出 `ui/initialize` 后，宿主最终应答；(b) 卸载不会被 teardown 阻塞超过 `T_teardown`。

**证明.** (a) 宿主对 `ui/initialize` 的应答在同一事件处理回调内同步构造并 `postMessage`（`McpAppView` 的 `case "ui/initialize"`），中间没有 `await`、没有网络调用、没有锁；唯一前置是消息通过来源校验与限速。合规 View 在 Ready 前只会发送少量消息，不会耗尽 50/s 的令牌桶。故回调返回前应答已发出。∎

(b) 宿主的卸载路径（`useLayoutEffect` 清理）**同步**发送 `ui/resource-teardown` 后即返回，不等待响应；用户主动关闭时等待被 `MCP_APP_LIMITS.teardownWaitMs = 2000ms` 的定时器封顶。两条路径都不可能无限阻塞。规范中 "SHOULD wait for a response" 的等待在宿主主动卸载时被放弃，这是规范允许的 SHOULD 偏离，已登记为已知取舍。∎

### T6（来源隔离）— INV-11, INV-12

**陈述.** 在遵守同源策略的浏览器中，运行于 inner iframe 的 View 脚本不能读写宿主来源的 DOM、storage 或 cookie，也不能导航顶层窗口或打开弹窗。

**证明.** (i) 代理文档由第二来源 `O_s` 提供，宿主页面来源为 `O_h`，`INV-12` 保证 `O_s ≠ O_h`（`ValidSandboxOrigin`/`OriginEqualsHost` 在配置加载与监听启动两处检查）。(ii) inner iframe 的 `sandbox` 属性恒为 `allow-scripts`（代理代码中唯一的 `setAttribute('sandbox', …)` 值为 `allow-scripts`，且不接受调用方覆盖；`sandbox_test.go` 断言代码中不含其它权限名）。无 `allow-same-origin` 时，浏览器为该 frame 分配**不透明来源**，于是：对 `O_h` 与 `O_s` 的任何访问都是跨源，受 SOP 约束；`window.parent`/`window.top` 仅允许 `postMessage`，`top.location` 赋值被 `allow-top-navigation` 缺失阻止；`window.open` 被 `allow-popups` 缺失阻止；表单提交被 `allow-forms` 缺失阻止。(iii) 宿主只从 `event.source === proxy.contentWindow ∧ event.origin === O_s` 读取消息（`isFromOwnProxy`），代理只从 `event.source === inner.contentWindow` 转发，因此其它 frame 不能冒充该 View（INV-06）。∎

**边界.** 本定理依赖浏览器正确实现 SOP 与 `sandbox` 语义；模型与测试覆盖的是宿主代码的不变量（属性值、来源比较、消息过滤），不是浏览器本身。

---

## 3. 检查器可信吗？— 变异结果

一个从不报错的模型检查器可能只是模型空转。`TestMCPAppsHostCheckerDetectsMutations` 向宿主模型注入 7 个 bug，要求每个都被对应的守护不变量检出：

| 注入的 bug | 被检出的不变量 |
|---|---|
| CSP 构造器输出未声明来源 | INV-09 |
| 同一请求 id 应答两次 | INV-03 |
| 在 `initialized` 之前发送 `tool-result` | INV-01 |
| 在 View 声称的服务端上执行 | INV-07 |
| 跳过 `app` 可见性检查 | INV-08 |
| 在 Ready 阶段未经 teardown 卸载 | INV-05 |
| MIME 门禁失败仍交付资源 | INV-10 |

全部 7 项均被检出；`TestMCPAppsHostReachablePhases` 另行断言 MimeOK 配置确实到达 `Ready` 与 `TornDown`（否则"零违例"可能只是因为 View 从未就绪），降级配置则从未越过 `ProxyReady`。

**状态空间有界性.** 计数器 `requests/responses` 饱和于 2、`preInitSends` 饱和于 1、`execLog` 长度 ≤ 3：这些饱和不损失不变量所需的信息（"是否 ≥ 2 次"与"是否 ≥ 1 次"足以判定违例；更长的日志只重复已出现的 `⟨server, tool⟩` 模式）。

---

## 4. 与规范的有意偏离

| 项 | 规范 | go_hive | 理由 |
|---|---|---|---|
| `initialize.capabilities` | 客户端应声明 `extensions["io.modelcontextprotocol/ui"]` | 已声明（stdio/http/sse） | 规范要求；`hive mcp run` CLI 不声明（它是 CLI，不渲染） |
| teardown 等待 | SHOULD 等待响应 | 宿主主动卸载时不等待（≤ 2s 封顶） | 卸载由转录驱动时不能阻塞 UI；见 T5(b) |
| `pip` 显示模式 | 宿主可支持 | 不支持，`request-display-mode` 返回当前模式 | 首版范围 |
| `ui/notifications/host-context-changed` | 宿主 MAY | 不推送（仅随 `initialize` 下发） | 首版范围 |
| `tool-input-partial` | 宿主 MAY | 不发送 | 首版范围 |
| 内层 `sandbox` 覆盖 | 代理可用调用方给的 `sandbox` | 忽略，恒 `allow-scripts` | INV-11 优先于可配置性 |

---

## 5. 如何复算

```bash
# 机器检查（无需 Java）
cd go-hive && go test ./internal/mcpapps/formal/ -v
go test ./internal/tools/ -run 'MCPApps|CSP|UIResource|DecodeUIResource'
go test ./internal/server/routesmcp/ -run 'Apps|UIResource|UICall'
go test ./internal/server/mcpappsandbox/
cd frontend && npx vitest run src/lib/mcp-apps src/components/mcp-apps

# 若有 Java：用 TLC 复核 TLA+ 模型
# java -jar tla2tools.jar MCPAppsHost.tla -config MCPAppsHost_s0.cfg -workers auto
# java -jar tla2tools.jar MCPAppsHost.tla -config MCPAppsHost_s1.cfg -workers auto
# （第三组：把 cfg 中 MimeOK = FALSE 再跑一次，应无 Ready 可达）
```
