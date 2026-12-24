# Go Hive · OpenHive 的纯 Go 重写

> Go 模块：`github.com/shark2202/go_hive/go-hive`
> 上游参考：`aden-hive` / `aden-tools` **1.0.15**（提交 `6703b434`），Python 代码在 `/Users/mac/hive/core`
> 状态快照：2026-12-18（v1.0.27-go.1；全部运行时与路由已装配，`go build` / `go vet` 通过）
> 文档语言：简体中文

## 1. 这是什么

这是 OpenHive 的 Go 移植。目标不是「用 Go 写一个类似的东西」，而是：

1. **功能对等**：技能、记忆、会话、凭据、Tracker、AgentLoop、Colony、触发器、事件总线、工具、服务端、CLI 逐项覆盖；
2. **质量对等**：每条上游行为都有对应 Go 测试，并用 `// Parity:` 注解建立可审计映射；
3. **平台优势**：`CGO_ENABLED=0` 下 darwin / linux / windows × amd64 / arm64 六个目标可编译，离线可复现。

三项冲突时的优先级是 **功能对等 > 质量对等 > 平台优势**。完整判定标准见 [00-product-goals.md](00-product-goals.md)。

## 2. 技术栈与硬约束

| 项 | 选择 |
| --- | --- |
| Go | 1.26.11（`go-hive/go.mod`） |
| cgo | 全仓库禁用（`CGO_ENABLED=0`），不依赖系统 SQLite / OpenSSL |
| SQLite | `modernc.org/sqlite v1.60.1`（纯 Go 转译，驱动名 `sqlite`） |
| YAML | `gopkg.in/yaml.v3 v3.0.1`（`SKILL.md` frontmatter） |
| 动态库 | `github.com/ebitengine/purego v0.11.3` 已声明但**当前零 import**，仅按需预留 |
| TTY 探测 | `github.com/mattn/go-isatty v0.0.24`（对齐 Python `sys.stdin.isatty()` 的 ioctl 语义） |
| 离线构建 | `GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod` |
| 新增依赖 | 需要显式批准；不得引入 cgo 或运行时下载 |

## 3. 目录结构

```
go_hive/
├── README.md                  # 本文
├── STATUS.md                  # 实时进度看板（比本文更新更快）
├── 00-product-goals.md        # 产品目标与验收标准
├── 11-product-requirements.md # 功能需求清单（按当前代码推导状态）
├── 12-design.md               # 模块边界、关键决策、数据流
├── 13-cross-platform-and-purego.md
├── 14-quality-assurance.md
├── 15-test-parity-matrix.md   # 测试对等矩阵（快照）
├── COORDINATION.md            # 蜂群章程（RASCI / 所有权 / SOP / PDCA）
├── GOVERNANCE.md              # 目标治理 · 质量门禁 · 时间治理
├── QA_PLAN.md                 # 全流程质量保障（QA 过程 + QC 结果）
├── DELIVERY.md                # 交付报告（已验证 / 未验证 / 缺口）
├── INTEGRATION_BACKLOG.md     # 未实现集成按 P0–P4 分层
├── INTEGRATION_MAP.md         # 装配地图（注册函数 / 依赖 / 冲突约束）
├── ledger.csv                 # 检查点台账
├── TIME_LEDGER.csv            # 计划 vs 实际（里程碑）
├── TIME_EVENTS.csv            # 独立时间记录器的原始采样
├── TIME_POLICY.json           # 时间治理策略（预算/上限/停止规则）
├── TIME_REPORT.md             # 六维裁决报告
├── QA_REPORT.md / QC_REPORT.md
├── scripts/
│   ├── check_parity.sh        # parity 注解门禁
│   ├── checkpoint.sh          # 检查点台账（路由/测试/工具/parity 计数）
│   ├── pace.py                # 步调核算（lane-hour 产能、ETA、EVM）
│   ├── smoke.sh               # G3 集成冒烟（真二进制 + 真 HTTP，13 项断言）
│   ├── qa_audit.py            # QA 过程审计（SOP 合规 / 共享文件越界）
│   ├── qc_check.py            # QC 结果检验（制品 / cgo / 口径 / 回归）
│   ├── timegov.py             # 时间治理六维裁决
│   ├── timegov_record.sh      # 独立时间记录器（常驻）
│   ├── watchdog_report.sh     # 常驻看门狗（每 5 分钟采样，异常告警+汇报）
├── .github/workflows/go.yml   # CI（评审后并入根 .github）
├── go-hive-cloud/             # 云端中继服务（独立 Go 模块：LLM 代理 / inbox / global-db）
├── browserbridge/             # 浏览器桥接守护进程（独立 Go 模块）
└── go-hive/
    ├── go.mod
    ├── Makefile               # test / vet / fmt-check / build / cross / parity / race / lint / ci 等 ~50 个目标
    ├── cmd/hive/              # CLI 入口（`hive` 根命令与子命令）
    ├── cmd/hive-cred/         # 独立凭据入口
    ├── cmd/hive-browser/      # 浏览器命令行入口
    ├── cmd/hive-longmemeval/  # LongMemEval 评测入口
    ├── internal/              # 全部实现包（60+ 个）
    ├── hive/                  # 公开 SDK 外观（语义化版本承诺）
    ├── frontend/              # React + Vite dashboard（构建产物嵌入或从磁盘提供）
    └── e2e/                   # 端到端测试（`-tags e2e`）
```

`01`–`10` 号文档及两个 HTML 是对 **Python 上游**的分析，保留作移植参考，不代表 Go 实现进度。

## 4. 快速开始

```bash
cd go_hive/go-hive

# 首次需要联网预热 module cache
go mod download

# 离线测试（Makefile 已内置离线环境变量）
make test

# 完整门禁：fmt-check + vet + test + cross + parity + parity-targets + wiring-check
make ci
```

等价的手工命令：

```bash
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./...
```

### Make 目标

| 目标 | 作用 |
| --- | --- |
| `make test` | 离线跑全部测试 |
| `make test-v` | 同上，`-v` 输出 |
| `make vet` | `go vet ./...` |
| `make fmt-check` | `gofmt -l .`，有输出即失败 |
| `make build` | `go build ./...`，并产出 `dist/hive` |
| `make embed-ui` | 构建前端并嵌入单二进制（`-tags embed_ui`，产出 `dist/hive-embed`） |
| `make cross` | 六平台交叉编译（darwin / linux / windows × amd64 / arm64） |
| `make race` | `go test -race ./...`（较慢，未纳入 CI 必须项） |
| `make parity` | 调用 `scripts/check_parity.sh` |
| `make lint` | fmt-check、gofumpt-check、vet、staticcheck-check、deadcode-check、gosec-check、deps-check |
| `make ci` | 17 道门禁：fmt-check、gofumpt-check、vet、staticcheck-check、deadcode-check、gosec-check、deps-check、test、cross、parity、parity-targets、wiring-check、compat-check、consistency-matrix-check、coverage-registry-check、consistency-evidence-test、arch-check |

其余目标（`make help` 查看全部）：`embed-ui`、`deps-check`/`deps-update`、`compat-check`、`arch-check`、`vulncheck`、`install-verify`、`refactor-freeze`、`tool-contract-check`、`cli-surface-check` 等。

`make embed-ui` 走 `scripts/embed_ui.sh`：`go:embed` 不能引用包目录之外的
`core/frontend/dist`，脚本先把它复制到 `internal/server/uiembed/dist`，再以
`-tags embed_ui` 编译 `./cmd/hive`。两个 dist 都是 gitignore 的构建产物；脚本在
`dist/index.html` 缺失时会先执行 npm 构建，也可用 `FRONTEND_DIST` 指向预构建
产物、`SKIP_FRONTEND_BUILD=1` 禁止 npm。不带 tag 的 `make build` 行为不变，
仍只从磁盘发现 dashboard；带 tag 的二进制在没有磁盘 dist 时使用内嵌副本。

### 可运行范围（核心会话路径）

以下是最小可运行路径（生产路径为 `defaultServe` → `internal/cli/loader.go` 的 `createChatSession`；末行 E2E 为验证入口）。完整路由面见 `contracts/openapi.json`：

| 能力 | 现状 |
| --- | --- |
| `hive serve` | 默认 `127.0.0.1:8787`，支持 `--host/--port/--colony/--model/--open/--verbose/--debug`；启动后 `GET /api/health` 可用 |
| 会话创建 | `POST /api/sessions` → `201`，响应含 `session_id`；请求键含 `model`、`initial_prompt`、`colony_id`、`session_id`、`queen_name`、`queen_resume_from`、`initial_phase` |
| 对话投递 | `POST /api/sessions/{id}/chat`，体 `{"message":"..."}` → `200 {"status":"queen","delivered":true}`；空消息 `400`、未知会话 `404`、未配置 LLM `503`、已 spawn colony `409` |
| 会话事件流 | `GET /api/sessions/{id}/events`：订阅会话事件总线的 SSE，20 秒心跳，支持 `?types=a,b` 过滤；当前只推送会话总线事件（如 `CLIENT_INPUT_RECEIVED`），**不**推送逐 token 模型流 |
| 真实 HTTP LLM | `llm.NewHTTPProvider` + `Provider.AComplete`：OpenAI-compatible `POST {api_base}/chat/completions`（基址缺 `/v1` 时自动补，默认 `https://api.openai.com/v1`，Bearer）；Anthropic Messages `POST {api_base}/v1/messages`（默认 `https://api.anthropic.com`，`x-api-key` + `anthropic-version: 2023-06-01`）。协议按模型族选择：`anthropic/*`、`claude-*`、`kimi/*`、`hive/*` 用 Anthropic，`openrouter/*` 保持 OpenAI |
| 内建工具 | `read_file`、`write_file`、`terminal_exec`，经 agent loop 真实执行；沙箱根为服务进程 cwd，拒绝越界路径与符号链接逃逸；`terminal_exec` 用 `/bin/bash -lc`，默认 60 秒、上限 600 秒、每路输出 256 KiB |
| 对话持久化 | `<HIVE_HOME>/queens/default/sessions/<session_id>/conversations/parts/*.json`（`agentloop.FileConversationStore`）；以同一 `session_id` 重建会话时从该目录恢复 |
| CLI | `hive chat <session_id> <message> [--server URL]`；`hive session list/stop` |
| E2E | `go test -tags e2e ./e2e/...`：create → chat → 持久化 transcript → 二次 chat；使用 `httptest` 与脚本化 LLM，不访问网络 |

**凭据前置条件**（`resolveChatProvider`：请求 `model` > `serve --model` > `configuration.json` 的 `llm.model` > `gpt-4o-mini`；`llm.api_key_env_var` 可覆盖 key 变量名，`HIVE_API_KEY` 兜底）：

| 模型 | 需要 |
| --- | --- |
| Anthropic / Claude 协议（`anthropic/*`、`claude-*`、`kimi/*`、`hive/*`） | `ANTHROPIC_API_KEY`；可选 `ANTHROPIC_API_BASE` 或 `ANTHROPIC_BASE_URL` |
| OpenAI-compatible（含默认 `gpt-4o-mini`） | `OPENAI_API_KEY`；可选 `OPENAI_BASE_URL` 或 `OPENAI_API_BASE` |
| 本地模型（`ollama/*`、`vllm/*`、`lm_studio/*`、`llamacpp/*`） | 无需 key；`OLLAMA_HOST` 可覆盖端点 |

缺 key 时 `POST /api/sessions` 仍返回可列出的会话，但 `POST /api/sessions/{id}/chat` 返回 `503 {"error":"No LLM configured for this session"}`，不伪造投递成功。

**已补齐（原 P0 延期项）**：全部路由表（27 个 `Register*Routes` 已在 `app.go` 装配，见 `INTEGRATION_MAP.md`）、集成工具（103/104 个上游模块，仅 `file_system_toolkits` 非工具模块不计，见 `REMAINING_MODULES.md`）、Sentinel（`internal/sentinel`）、browser 工具（`internal/tools/integrations/browser_tools.go` + `cmd/hive-browser` + `browserbridge`）、React dashboard（`frontend/`，`make embed-ui` 可嵌入二进制）、queen/colony 多 worker 编排闭环（`internal/colony`：spawn → 并发 worker → `report_to_parent` → 汇总 → 终态）。

**规模（2026-12-18 工作区实测）**：Go 源码 2,220 个文件 / 约 61.5 万行（`internal/` 占 56.9 万行）；`func Test*` **7,205** 个；`// Parity:` **7,807** 条、`// Parity-exempt:` **2,462** 条。发布包含 `hive`/`hive-cred`/`hive-browser`/`browserbridge` 四个二进制，解压后 `hive serve` 会在同目录自动拉起 `browserbridge`（14830 `/health` 200，SIGTERM 一并回收）。平台矩阵见 `docs/support-matrix.md`。

## 5. 当前实现状态

以本工作区实际代码为准（2026-12-18）：

| 包 | 状态 | 说明 |
| --- | --- | --- |
| `internal/atomicfs` | 已完成 | 原子写、JSON/JSONL、复制 |
| `internal/hivehome` | 已完成 | `HIVE_HOME` 与 `~/.hive` 布局 |
| `internal/session` | 已完成 | `state.json` 1.1、parts、cursor、partials、checkpoints、冷会话扫描 |
| `internal/storage` | 已完成 | 会话/对话/检查点持久化、v2→v3 迁移 |
| `internal/credentials` | 已完成 | Fernet、四种存储、模板、provider、store、引导、OAuth2、shell |
| `internal/skills` | 已完成 | 发现、解析、信任、覆写、热重载、写盘、catalog、registry |
| `internal/memory` | 已完成 | 扫描、召回、反思、时间线 |
| `internal/tracker` | 已完成 | SQLite v3、SQL 门禁、绑定、四个工具 |
| `internal/llm` | 已完成 | 能力目录、端点、密钥池、流事件、provider 纯逻辑层与请求塑形；真实 HTTP 传输 `transport.go`（OpenAI-compatible / Anthropic Messages，`AComplete` / `ACompleteStream`，`kimi/`·`hive/` 代理模型改写） |
| `internal/version` | 已完成 | 版本常量 |
| `internal/agentloop` | 已完成 | 核心循环、压缩、停顿/恢复、提醒 hub、运行预算与超时 |
| `internal/agents` | 已完成 | colony 发现分组、元数据与软删除、会话/运行计数、`last_active`、Python `str.title()`/`pathlib` suffix 语义、允许根路径校验 |
| `internal/colony` | 已完成 | `ColonyRuntime`：spawn / `SpawnBatch` / 并发准入 / 自适应预算 / `WaitForWorkerReports` / overseer / playbook 控制 / 触发器管线 / 停止与恢复 |
| `internal/playbook` | 已完成 | 行提取 |
| `internal/ratelimit`、`internal/triggers`、`internal/eventbus` | 已完成 | SQLite 限流、触发器、事件总线 |
| `internal/tasks`、`internal/mcpregistry` | 已完成 | 任务/提醒、MCP 安装/解析/健康检查 |
| `internal/tools` | 已完成 | 注册表/执行器/MCP 客户端与连接池；**MCP Apps 宿主支持**（`io.modelcontextprotocol/ui`，spec 2026-01-26：扩展协商、`_meta.ui`/visibility 准入、`CallToolDual`/`ReadResource`、`ui://` 资源缓存与 MIME 门禁、CSP 构造与注入，见 `docs/2026-12-18-mcp-apps-host-design.md` 与 `formal/`）；`internal/tools/builtin` 内置工具（文件、终端、HTTP、AST、LSP 等）；`internal/tools/integrations` 集成工具 103/104 模块（见 `REMAINING_MODULES.md`） |
| `internal/maintenance` | 已完成 | 三档 janitor + `hive janitor run/status` CLI 入口 |
| `internal/sessionreport` | 已完成 | 凭据脱敏 tar.gz、`user_report.json` 标记、SHA-256 与 manifest |
| `internal/server` | 已完成 | HTTP 服务层：48 个 `routes_*.go` + 14 个路由子包，27 个 `Register*Routes` 在 `app.go` 装配（229 处 `mux.Handle*`）；MCP Apps 路由（`apps-config` / `ui-resource` / `ui-call` / `ui-read`）与第二来源沙箱代理监听（`internal/server/mcpappsandbox`）；SSE 事件流、`SessionManager`、`ChatRuntime`（Queen 会话运行时）、queen 生命周期工具、触发器运行时、sentinel 运行时、配置/LLM/凭据/记忆/技能/colony/MCP 全部路由 |
| `internal/queen` | 已完成 | 13 个默认 queen 档案（`go:embed`）、catalog 读写、角色默认工具/技能、静态提示词与分段；14 条对等测试 |
| `internal/sentinel` | 已完成 | `Manager`（监听器启停 / 刷新）、分类器、通知器、渠道监听、sentinel 工具；13 个源文件 |
| `internal/platform` | 已完成 | `OpenPath` 外部打开（darwin `open` / windows `explorer` / 其他 `xdg-open`）；`term` 目录预留 |
| `cmd/hive`、`internal/cli`、`internal/llmjudge` | 已完成 | 根入口 + `skill`/`debugger`/`mcp`/`janitor`/`globaldb`/`queen-mail-mcp`/`test-approval` 子命令组 + LLMJudge；`serve` 负责全部运行时装配（会话、colony、sentinel、channels、queen mail、MCP、browser bridge），`chat` 接到真实 provider 与持久化 transcript |
| `cmd/hive-cred` | 已完成 | 独立凭据入口 `token`/`browse`/`inspect`，OAuth 先刷新再打印 |
| `cmd/hive-browser` | 已完成 | 浏览器命令行入口（与 `internal/cli/browsercli` 的退出码分类对齐） |
| `cmd/hive-longmemeval` | 已完成 | LongMemEval 评测入口（`internal/longmemeval`） |

2026-12-18 工作区复核：`CGO_ENABLED=0 go build ./...` 与 `go vet ./...` 通过；核心包（`agentloop`/`colony`/`eventbus`/`llm`/`tracker`/`storage`/`session`）测试全部 `ok`。`scripts/check_parity.sh` 对已提交代码为 0 missing；工作区若有未提交的新测试文件，需在提交前补齐 `// Parity:` 或 `// Parity-exempt:` 注解。

缺口与优先级见 [REMAINING_MODULES.md](REMAINING_MODULES.md) 与 [DELIVERY.md](DELIVERY.md)；[14-quality-assurance.md](14-quality-assurance.md) 与 [15-test-parity-matrix.md](15-test-parity-matrix.md) 是对 Python 上游的质量/测试分析，保留作移植参考。

## 6. 文档索引

| 文件 | 内容 |
| --- | --- |
| [00-product-goals.md](00-product-goals.md) | 什么叫「移植完成」、三层验收标准、非目标 |
| [11-product-requirements.md](11-product-requirements.md) | 子系统需求 ID（R-SK/R-ME/R-SE/R-CR/R-TR/R-X）与状态 |
| [12-design.md](12-design.md) | 分层、模块边界、Go 化决策、单轮数据流、触发器计算 |
| [13-cross-platform-and-purego.md](13-cross-platform-and-purego.md) | 无 cgo 设计、六平台矩阵、平台差异清单 |
| [14-quality-assurance.md](14-quality-assurance.md) | parity 契约、离线构建、静态检查、CI、缺口 |
| [15-test-parity-matrix.md](15-test-parity-matrix.md) | Go 测试文件 ↔ Python 测试的逐包矩阵 |
| [DEPENDENCY_INVENTORY.md](DEPENDENCY_INVENTORY.md) | 依赖清单、许可证与编译闭包（自动生成，`make deps-check` 校验） |
| [go-hive/docs/go-quality-gates.md](go-hive/docs/go-quality-gates.md) | 静态检查/死代码/安全扫描/依赖台账门禁与基线更新规则 |
| [STATUS.md](STATUS.md) | 进度看板与并行团队说明 |
| [docs/channels-host.html](docs/channels-host.html) | channels 插件宿主：Host/插件分界、stdio JSON-line 协议、entry-point 兼容、Go 现状与差异 |
| [docs/channel-plugin-semantics.html](docs/channel-plugin-semantics.html) | channel 插件语义对照：Python `ChannelHost` / `hive.channels` vs Go `hive-channel/1`，含 6 张交互序列图 |
| [docs/reminders-and-nudges.html](docs/reminders-and-nudges.html) | reminder / nudge 全清单：点-线-面、15 源、9 注入点、8 条链路、9 个维度、Go 12/3 对齐状态 |
| [docs/budget-reminder-park-design.html](docs/budget-reminder-park-design.html) | Budget / Reminder / Park 为什么存在：控制平面分层、生命周期、8 条交互序列、配置面与已知缺口 |
| [docs/doom-loop.html](docs/doom-loop.html) | Doom loop：工具死循环的指纹规则、两种检测形状、豁免表、按角色分流、Park 生命周期与 4 条交互序列 |
| [docs/budgets.html](docs/budgets.html) | Budget 参考：迭代/工具/上下文/时间/成本五层预算，三档 profile、自适应 colony、优先级与生命周期 |
| [docs/playbook-primitives.html](docs/playbook-primitives.html) | Playbook 原语：8 个运行时原语、worker/converge/lane 选项、工具与生命周期面、Go 原生 JSON 子集与语义边界 |
| [docs/hive-architecture.html](docs/hive-architecture.html) | Hive 设计与实现总览：一个 AgentLoop 原语、Queen/Worker/Colony、四块共享基底、Memory/Soul/Skills、Python 参考与 Go 移植 |
| [docs/distributed-hive.md](docs/distributed-hive.md) | 并联 / 串联设计草案：单机耦合点清单、四个可插拔 seam（Runner/TrackerStore/EventSink/ColonyLease）、远程 worker 与 handoff 串联路线、安全边界与验证实验 |
| [docs/cwd-root-inventory.html](docs/cwd-root-inventory.html) | 路径根（serve/session/queen/colony/worker cwd）与沙盒现状：使用点、Python/Go 差异、workspace 绑定约束 |
| [docs/llm-wiki-spec.html](docs/llm-wiki-spec.html) | LLM-Wiki 研究/规范/移植设计：论文方法、实验结果、批判、Wiki 一等实体与 Binding、工具面、wiki-spec-v1、生命周期与 go_hive 落地 |
| [docs/tracker-report-internals.html](docs/tracker-report-internals.html) | Tracker / Report 原语：`tracker_query`、`tracker_upsert`、`report_to_parent` 的角色边界、数据模型、执行路径、端到端流程、并发/失败/安全与多 Queen 差距 |

上游分析（Python，仅作参考）：[01](01-project-overview.md)、[02](02-architecture.md)、[03](03-agent-loop.md)、[04](04-colony-runtime.md)、[05](05-tools-and-integrations.md)、[06](06-server-and-frontend.md)、[07](07-memory-and-skills.md)、[08](08-storage-and-data.md)、[09](09-engineering.md)、[10](10-assessment.md)，以及单页 [hive-features.html](hive-features.html)。

## 7. 贡献约定

1. **对等优先于惯用法**：落盘格式、错误分支、提示词文本与上游一致；Go 内部结构可以更严格。
2. **每个测试必须声明来源**：`// Parity: core/...py::test_name`，上游没有对应物时用 `// Parity-exempt: 理由`。
3. **不要为了变绿而放宽门禁**：删除断言、跳过测试、放宽 parity 检查都不被接受。
4. **离线与无 cgo 是硬约束**：任何引入 cgo 或运行时下载的方案直接否决。
5. **平台分支集中管理**：业务包不得直接写 `runtime.GOOS`；`internal/platform` 落地后统一收口。

详细评审清单见 [14-quality-assurance.md](14-quality-assurance.md) 第 10 节。
