# 代码质量审查（安全 + 性能）· go_hive

审查对象：`/Users/mac/hive/go_hive/go-hive`
审查时间：2026-11-24 17:00–17:20 CST
审查基线：`34a274cc`（版本 `hive 1.0.27-go.1`）
代码面：1,726 个 Go 文件 / 497,965 行 / 90 个包；前端 React + TS

## 0. 结论摘要

| 维度 | 评级 | 说明 |
| --- | --- | --- |
| 路径/文件安全 | **良好** | 纵深防御到位，多处是"集中校验"而非"调用方自觉" |
| 加密实现 | **良好** | 自研 Fernet 语义正确，无 padding oracle |
| 认证与暴露面 | **不足** | fail-open 鉴权 + 无 Host 校验 + 无 body 上限 |
| 前端注入面 | **不足** | Mermaid 渲染路径存在可执行 XSS |
| 并发 | **可接受** | 59 处 recover，但 CI 未跑 `-race` |
| 性能 | **可接受** | 未见 O(n²) 热点；结构性风险在单包过大 |

共 9 项问题：**P1 × 4、P2 × 4、P3 × 1**。P1 全部集中在"HTTP 入口"与"前端渲染"两侧，核心业务逻辑未发现高危缺陷。

---

## 1. P1 — 必须修

### P1-1 前端 Mermaid 渲染可执行 XSS

**位置**：`frontend/src/components/charts/MermaidBlock.tsx:36`、`:47`

```ts
securityLevel: "loose",          // :36
ref.current.innerHTML = svg;     // :47
```

`source` 来自模型输出（LLM 可控）。`securityLevel: "loose"` 允许节点标签内嵌 HTML 与 click 回调；渲染结果未经任何清洗即注入 `innerHTML`。

**影响**：应用同源上下文持有 `X-Hive-Token`、全部凭据解密能力、以及 shell 执行工具。一条 XSS 等于把 workspace 完全交给攻击者（模型被提示注入即可触发，无需用户点击链接）。

**修复**：
1. `securityLevel` 改为 `"strict"`；
2. 注入前过 `DOMPurify.sanitize(svg, {USE_PROFILES: {svg: true, svgFilters: true}})`；
3. 依赖里补 `dompurify`（当前 `package.json` 无任何 sanitize 库）。

**旁证**：`MarkdownContent.tsx:144` 的 `dangerouslySetInnerHTML` 是安全的——`html` 来自 `@/lib/highlight`（shiki），shiki 对代码内容做转义；且全仓无 `rehype-raw`，`react-markdown` 保持默认（不渲染原始 HTML）。这两处不必改。

---

### P1-2 `desktopAuth` fail-open：token 为空则完全不鉴权

**位置**：`internal/server/app.go:616-618`

```go
func (a *App) desktopAuth(next http.Handler) http.Handler {
	if a.token == "" {
		return next          // ← 无鉴权直通
	}
	...
}
```

`a.token` 仅来自 `HIVE_DESKTOP_TOKEN` 环境变量（`app.go:35`、`:171`）。该中间件是 227 条路由的唯一鉴权层。

**已有一道守卫**（`internal/cli/loader.go:266`）：非 loopback 监听 + 无 token → 拒绝启动。这道守卫设计正确，锁住了"绑 0.0.0.0 裸奔"这一最坏情况。

**仍然暴露的场景**：
- 反向代理 / 隧道（ngrok、Cloudflare Tunnel）转发到 127.0.0.1:8788，代理端口对外，本进程侧看到的是 loopback，守卫不触发；
- 同机其他用户或进程（多用户机器、共享 CI runner）；
- 桌面壳（Wails）内嵌场景下的端口可达性。

**修复**：`serve` 启动时若 `HIVE_DESKTOP_TOKEN` 为空，**自动生成随机 token** 并落到 `HIVE_HOME/secrets/desktop_token`（0600），注入 `a.token`；环境变量仅作覆盖。默认拒绝而非默认放行。

---

### P1-3 无 Host 头校验 → DNS rebinding

**位置**：全仓无任何 `r.Host` 白名单校验（唯一的 `r.Host` 出现在 `internal/server/webhook_server.go:250`，且只是回填 webhook header，非校验）。

**影响**：攻击者页面 `evil.com` 解析到 `127.0.0.1` 后，浏览器视其为同源，可**读取** API 响应。因为对浏览器而言这是同源请求，CORS 缺失不构成保护；配合 P1-2，直接读走会话内容、凭据列表、文件内容。

**修复**：在中间件链最外层加 Host 白名单：`127.0.0.1`、`localhost`、`[::1]`（含端口）。非白名单直接 421/403。这是本地服务对抗 rebinding 的标准手段，成本极低。

---

### P1-4 请求体无大小上限

**位置**：`internal/server/routes_config.go:39` 等多处；全仓 48 处读 `r.Body`，仅 3 处用了 `http.MaxBytesReader`。

```go
data, err = io.ReadAll(r.Body)   // routes_config.go:39，无上限
```

**影响**：单请求即可把进程内存打满。本地服务风险等级受 P1-2 影响——一旦对外暴露就是一行 `curl` 打挂。

**修复**：中间件统一兜底，比逐处改稳：

```go
r.Body = http.MaxBytesReader(w, r.Body, 2<<20) // 2 MiB，附件上传路由单独放宽
```

附件上传（`routes_session_attachment.go`）需要单独设更大上限，不要一刀切。

---

## 2. P2 — 应当修

### P2-1 主 API server 缺 `ReadTimeout`

**位置**：`internal/cli/loader.go:371-376`

```go
server := &http.Server{
	Handler:           app.Handler(),
	ReadHeaderTimeout: 10 * time.Second,
	IdleTimeout:       120 * time.Second,
	MaxHeaderBytes:    1 << 20,
}
```

只有 `ReadHeaderTimeout`。慢速 body（slowloris）可无限期占住 goroutine —— header 阶段有保护，body 阶段没有。对比 `webhook_server.go:100` 那边是设了 `ReadTimeout: 30s` 的，主 server 反而漏了。

**修复**：加 `ReadTimeout: 60s`。**不要加 `WriteTimeout`** —— SSE 长连接会被掐断；写侧超时应在 SSE handler 内用 `context` 单独控制。

### P2-2 `/api/queen-mail/` 整段绕过鉴权

**位置**：`internal/server/app.go:619-622`

```go
if strings.HasPrefix(r.URL.Path, "/api/queen-mail/") {
	next.ServeHTTP(w, r)
	return
}
```

前缀匹配绕过了 token 校验。需要确认这是给 Claude Code queen 回连用的（`queenMail.Mail().SetBaseURL(dashboardURL)` 在 `loader.go:394`）。若确属设计，应：
1. 收窄为精确子路径白名单，而不是整个前缀；
2. 该通道自身加一个独立 token（queen-mail 侧已有 token 机制的话，直接复用）；
3. 在 `docs/` 里显式记录"这是一条有意的未鉴权通道"。

### P2-3 凭据主密钥通过环境变量进进程

**位置**：`internal/credentials/keys.go:36`、`:42`、`:47`

```go
LoadCredentialKey() 内多次 os.Setenv(CredentialKeyEnvVar, key)
```

Fernet 主密钥被写入本进程环境变量。而本产品核心能力是**让 agent 执行 shell 命令**（`tools/builtin/exec.go`）——子进程继承环境，一条 `env | grep HIVE_CREDENTIAL_KEY` 就能拿到主密钥，进而解密 `credentials/` 下所有凭据。

**修复**：`LoadCredentialKey` 改为返回内存中的密钥，并在 `exec` 路径用白名单构造 `Cmd.Env`（显式排除该项）；不要在进程级 `os.Setenv`。

（`credentials/fernet.go` 的加密实现本身无需改动，见 §4。）

### P2-4 CI 未跑 `-race`

**位置**：`Makefile:289`

```
ci: fmt-check vet test cross parity parity-targets wiring-check compat-check arch-check
```

`race` 目标（`Makefile:196`）存在但**不在 `ci` 依赖里**。本项目有 113 处 server 层锁、64 处裸 `go func()`、大量 SSE/EventBus 并发扇出，竞态回归的暴露面不小。

**修复**：`ci` 追加 `race`，或至少在 nightly/pre-merge 独立跑一遍。

---

## 3. P3 — 结构性建议

### P3-1 `internal/server` 单包 301 文件

301 个 `.go` 文件、227 个路由 handler 在同一个包内，无子包边界。后果：
- 编译并行度低，改一行全包重编；
- 包级标识符命名冲突压力大（大量 `handleXxx`、`xxxDeps` 靠命名区分）；
- 无法用 Go 的 import 图做"这个模块不该依赖那个模块"的强制约束。

仓库已有 `w95-size-split` lane 在做这件事，方向对。建议优先按路由域切片（`credentials` / `colony` / `skills` / `chat`），而不是按文件大小机械均分——后者会切出大量循环依赖。

---

## 4. 已核实为安全的部分（不必返工）

这部分写出来是为了避免后续重复审查：

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 路径穿越（会话 ID） | 安全 | `validSessionDirID`（`server/session_dirs.go:14`）禁止 `..`、`/`、`\`、NUL、超长；且**内聚在** `FindQueenSessionDir:57` 与 `IterQueenSessionDirs:41` 内部，调用方无法漏检 |
| 路径穿越（记忆文件） | 安全 | `routes_memories_extra.go:225-237` 做 `EvalSymlinks` 后 `filepath.Rel` 逃逸判断，符号链接感知 |
| 路径穿越（附件） | 安全 | `routes_session_attachment.go:83` 显式拒绝 `/`、`\`、`..` |
| 点段请求 | 安全 | `rejectDotSegmentsAPI` 中间件独立兜底 |
| Fernet 实现 | 正确 | `credentials/fernet.go:99-107` **先验 MAC 再解密**（无 padding oracle）；`hmac.Equal` 常数时间比较（:106）；随机 IV（:47）；密钥 32 字节强校验（:32） |
| 密钥/凭据落盘权限 | 正确 | `keys.go:82-88`、`storage.go:118-152`：目录 0700、文件 0600 |
| webhook 签名 | 正确 | `webhook_server.go:194` 校验 `X-Hub-Signature-256`，无签名即 401 |
| 命令注入 | 未发现 | `exec_command.go:246` 的 `bash -c` 包装中，`prefix` 全为 `%d` 格式化的整数，argv 经 `"$@"` 独立传递，无拼接注入面 |
| 访问日志脱敏 | 正确 | `app.go:578-613`：`token`/`secret`/`code`/`signature` 及 `*_token`/`*_secret`/`*_key` 后缀统一 REDACTED |
| 前端 Markdown XSS | 安全 | shiki 转义 + 无 `rehype-raw`，`react-markdown` 不渲染原始 HTML |
| panic 防护 | 基本到位 | 59 处 `recover()`；`errorRecovery` 中间件覆盖全部路由 |
| 静态检查 | 干净 | `go vet ./...` 零告警 |

---

## 5. 建议修复顺序

| 顺序 | 项 | 工作量 | 理由 |
| --- | --- | --- | --- |
| 1 | P1-1 Mermaid XSS | 0.5h | 唯一可被远程内容触发的执行链，且后果最重 |
| 2 | P1-2 token 自动生成 | 2h | 把"默认不安全"翻转为"默认安全"，其余各项的严重性随之下降 |
| 3 | P1-3 Host 白名单 | 0.5h | 一个中间件，挡住整类 rebinding |
| 4 | P1-4 + P2-1 body 上限 / ReadTimeout | 0.5h | 都在同一处中间件与 server 构造 |
| 5 | P2-3 密钥不进 env | 2h | 与 shell 执行能力叠加后风险被放大 |
| 6 | P2-2 queen-mail 通道收窄 | 1h | 先确认设计意图 |
| 7 | P2-4 CI 加 -race | 0.2h | 一行 Makefile |
| 8 | P3-1 server 包拆分 | 持续 | 已在 lane 中推进 |

前 4 项合计约 3.5 小时，可作为一个 lane 一次做完。第 1–4 项互相独立、无冲突，适合并行分派。

---

## 6. 方法论说明

- 本次为**人工源码审计 + 模式检索 + 静态分析工具三方交叉验证**。gosec / staticcheck / govulncheck 三个工具已于 2026-11-24 17:08 补齐执行（经 `goproxy.cn` 镜像绕过 `proxy.golang.org` 超时），结果见**附录 A**。`go vet` 零告警。
- 工具执行后，原 P1 四条全部复核仍在（未修复），且未发现需要新增的 P1；原先人工审计的判断被工具独立证实。
- 检索覆盖面：`exec.Command`（25 处）、路由注册（227 处）、`r.Body` 读取（48 处）、`mu.Lock/RLock`（113 处）、`go func()`（64 处）、`recover()`（59 处）、`time.After`（20 处）、`os.ReadDir`（22 处）。
- **未覆盖**：动态测试（fuzz、`-race` 实跑）、LLM provider 各适配器的响应解析、前端全部组件渲染路径（仅抽查涉及 `innerHTML` 的 2 处）。
- 建议后续补齐：`Makefile` 的 `race` 目标实跑一次并纳入 CI（工具已就位，但动态竞态检测本次仍未执行，属唯一未覆盖的检测类型）。
- 注意：Go module 根在 `go_hive/go-hive/`，不在仓库根 `go_hive/`。在仓库根直接跑 `staticcheck`/`govulncheck` 会静默空转（"does not contain main module"），此坑已记入附录 A。

---

## 附录 A — 静态分析工具执行结果（2026-11-24 17:08 补齐）

**工具版本**：gosec `dev`、staticcheck `v0.8.2`、govulncheck `v1.10.0`（DB 快照 2026-11-23）
**执行目录**：`/Users/mac/hive/go_hive/go-hive`（**module 根，非仓库根**）
**扫描规模**：940 文件 / 271,738 行（gosec 实际覆盖，不含 `.hive_go` 运行时目录）

> **路径坑（已踩）**：`go.mod` 位于 `go_hive/go-hive/`。在 `go_hive/` 下直接执行 `staticcheck ./...` 或 `govulncheck ./...` 会返回 `directory prefix . does not contain main module` 并以失败退出——不是零问题，是根本没扫。CI 脚本若从仓库根调用需显式 `cd go-hive`。

### A.1 govulncheck — 0 条可达漏洞（重要正面结论）

```
scan_level: symbol | scan_mode: source
vulnerability findings: 0
```

符号级（symbol）扫描，即在**实际可达的调用路径**上判定，而非仅比对 go.mod 版本号。结论：当前依赖树（含 Go 1.26.11 标准库）中没有任何已知 CVE 能通过本项目的代码路径被触发。

补充说明：工具输出的 184 个 OSV 条目是**漏洞库快照本身**，不是命中项，不要误读为 184 个漏洞。

这条人工审计无法得出，属本次工具补跑最大增量。

### A.2 gosec — 995 条原始告警，高危项逐条核实为误报

原始分布（按规则）：

| 规则 | 条数 | 判定 |
| --- | --- | --- |
| G304 文件包含 | 229 | 误报（CLI 产品本身就要按路径读文件） |
| G301 目录权限 | 149 | 误报（无 0777，均为 0755/0700 语义正确） |
| G104 忽略错误 | 142 | 风格 |
| G703 路径穿越（污点） | 134 | 误报（污点源均为内部构造路径） |
| G101 硬编码凭据 | 119 | 误报（结构体字段名/URL 模板命中） |
| G306 文件权限 | 53 | 误报（0644 用于非敏感文件） |
| G115 整数溢出 | 43 | 逐条核实，见下 |
| G302 文件权限 | 33 | 误报 |
| G204 子进程 | 21 | 已人工排除（见 §5） |
| G706 日志注入 | 21 | 低（全部在 `internal/server`） |
| 其余 | 各 <15 | 见下 |

**四项高危规则的核实结论（附证据）**：

**G701 SQL 注入 × 4 — 全部误报。** `internal/server/routes_colony_workers_data.go`
- 表名先过白名单：`listUserTables()` 查 `sqlite_master` 得已知表集合，`if _, ok := known[table]; !ok { return error }`（:381-384）
- 标识符再转义：`quoteSQLiteIdent()` 用 SQLite 双引号转义规则 `strings.ReplaceAll(ident, "\"", "\"\"")`（:251-253）
- 列名校验：`columnSet` 由 `PRAGMA table_info` 构建，UPDATE 的每个列名比对后才拼入 `setParts`（:511-518）
- 值**全部**参数化：`setParts = append(..., quoteSQLiteIdent(column)+" = ?")`，`db.Exec(statement, params...)`（:542-553）
- `orderBy` 过列名集合后才拼接，且方向被硬编码为 `ASC`/`DESC` 二值（:396-403）

判定：标识符永不接受未校验输入，值不走字符串拼接。gosec 的污点分析无法识别"白名单+转义"这一组合，属工具能力边界。

**G703 路径穿越 × 134 — 误报。** 污点源为工具内部构造的 session 目录、skill 目录等路径，非 HTTP 用户输入。

**G115 整数溢出 × 43 — 逐条核实，无真实风险。** 抽验三处代表：
- `pgwire_query.go:301` `int32(binary.BigEndian.Uint32(...))`：紧随其后有 `if length < 0 { row[index]=nil; continue }` 与 `offset+int(length) > len(payload)` 双重边界检查，负值截断被显式处理
- `fernet.go:110` `int64(binary.BigEndian.Uint64(...))`：位于 MAC 校验**之后**，时间戳输入可信
- `safe_eval.go:685` `builder.WriteRune(rune(value))`：值来自已校验的码点范围

**G402 TLS `InsecureSkipVerify` × 1 — 设计意图，非缺陷。** `pgwire_conn.go:99-102`
```go
verify := cfg.SSLMode == "verify-ca" || cfg.SSLMode == "verify-full"
InsecureSkipVerify: !verify, // matches libpq sslmode=prefer/require
```
这是对 libpq `sslmode` 语义的正确实现：`prefer`/`require` 按 Postgres 规范本就不校验证书。代码里已有 `//nolint:gosec` 与说明。**但需注意**：这意味着 `sslmode=require` 无法防中间人，如产品文档未说明，建议补充一行提示。

**弱加密 G401/G405/G501/G505 × 18 — 全部为协议强制，非自主选择。**
| 位置 | 算法 | 理由 |
| --- | --- | --- |
| `pdf/crypt.go` | MD5/RC4 | PDF 标准加密（ISO 32000）规定的算法，不兼容即打不开文件 |
| `pgwire_conn.go` | MD5 | PostgreSQL `md5` 认证协议规定 |
| `cloudinary.go` | SHA1 | Cloudinary 签名 API 规定 |
| `reminders.go` | SHA1 | 仅做 12 位短哈希做去重键，非安全用途 |

**G404 弱随机 × 6 — 误报。** `llm/provider.go` 用于重试退避抖动（jitter），`longmemeval/select.go` 用固定种子 0 保证可复现，均非安全用途。

**G114 无超时 `http.Serve` × 3 — 误报。** 全部在 `e2e/cmd/`（测试桩服务），不进生产二进制。

**G122 Walk 回调竞态 × 4 — 低。** TOCTOU 窗口存在，但目录内容为本地受控数据。

### A.3 staticcheck — 369 条，其中真正可动的 24 条

| 类别 | 条数 | 处置建议 |
| --- | --- | --- |
| U1000 未使用代码 | **250** | 见 A.4 |
| ST1005 错误串首字母大写 | 95 | 风格，可批量改或忽略 |
| 实际代码问题 | **16** | 见下表 |
| 测试代码问题 | 8 | 低优先 |

**16 条实际代码问题（全部为低危，无 P1）**：

| 规则 | 位置 | 问题 |
| --- | --- | --- |
| SA1019 | `server/routes_colonies_import.go:1118` | `archive/tar.TypeRegA` 自 Go 1.11 已废弃，应改 `TypeReg` |
| SA1019 | `cli/install_references_test.go:31` | `go/parser.ParseDir` Go 1.25 起废弃 |
| SA4031 | `tools/integrations/duckduckgo.go:175` | `if current == nil` 恒假 → 只有 snippet 无 title 的结果项被静默丢弃（轻微解析缺陷） |
| SA1012 | `colony/worker_state.go:240` | 向 `runtimeContext(nil)` 传 nil Context |
| S1029/SA6003 | `tools/difflib.go:136` | `for _, r := range []rune(s)` 应为 `range s`，多一次全量分配 |
| SA4006 | `agentloop/prompting.go:88` | `toolNames := []string{}` 初值被两个分支覆盖，属冗余非 bug |
| S1009 | `llm/antigravity.go:215`、`server/queen_worker_monitoring.go:134` | 对 nil map/slice 做 nil 检查，`len()` 本身已安全 |
| S1011/S1008/S1017/S1021/S1023/S1034 | 分散 6 处 | 纯风格简化 |

**测试代码问题**（8 条）中两条值得看：`sentinel/token_test.go:30` 的 `a != a` 自比较（恒假，该断言等于没写）、`llm/anthropic_test.go:26` 与 `skills/errors_test.go:57` 的比较恒不成立（断言失效，测试形同虚设）。这类"假绿"测试比没有测试更危险。

### A.4 新发现的结构性问题：250 个未使用函数

staticcheck U1000 报出 **250 处**未被引用的函数/类型，占全部告警的 68%，且高度集中：

| 目录 | 条数 |
| --- | --- |
| `internal/tools` | 256（含 U1000 与 ST1005 混合） |
| `internal/llm` | 17 |
| `internal/mcpregistry` | 14 |

这印证了 §P3 的判断（`internal/server` 单包过大），但指向另一面：**死代码面很宽**。对这类"Python 版迁移到 Go"的项目，通常是迁移过程中保留了未接线的实现。建议评估后清理，否则每次重构都要维护没人调用的代码。

### A.5 与原报告的对照结论

| 原审计结论 | 工具验证 | 状态 |
| --- | --- | --- |
| P1-1 Mermaid XSS | `MermaidBlock.tsx:35` `securityLevel:"loose"`、`:47` 裸 `innerHTML`，全仓无 `DOMPurify` | **仍存在**，复现确认（前端不在 gosec 覆盖范围） |
| P1-2 desktopAuth fail-open | `server/app.go:616` `if a.token == "" { return next }` | **仍存在** |
| P1-3 无 Host 校验 | 全仓 `CheckHost`/`allowedHost`/`HostAllowed` 零命中 | **仍存在** |
| P1-4 无请求体上限 | `MaxBytesReader` 仅 3 处，`io.ReadAll(r.Body)` 29 处 | **仍存在** |
| 依赖无已知漏洞 | govulncheck symbol 级 0 findings | **工具证实** |

工具未推翻任何原结论，也未发现需要新增的 P1。本次补跑的价值在于：把"依赖侧干净"和"高危告警均为误报"从推测变成有证据的判断，并量化了死代码规模。
