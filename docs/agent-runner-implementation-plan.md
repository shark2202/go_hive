# Agent Runner 改造实施方案

> **历史快照说明（2026-12-18 追加）**
>
> 本方案已实施。落地时的文件划分与下表略有出入：`max_sessions` 调度在 `internal/acp/runner.go`，
> ACP queen 配置解码在 `internal/queenmail/config.go`，进程组管理在 `internal/acp/procsys_*.go`，
> 多 kind dashboard 视图在 `internal/server/routesagents/routes_agents.go`。下表其余路径以当前源码为准。

**从 Claude Code 专用到多 agent 接入**

- 日期：2026-12-04
- 状态：已实现（2026-12-05 独立验收 PASS；证据见 `docs/verification/acp-agent-runner.md`）
- 范围：`go_hive/go-hive`
- 关系文档：
  - `docs/agent-runner-protocol.html`（Runner 协议与适配规范草案，2026-11-21）
  - `docs/acp-queen-spec.html`（ACP Queen 需求说明书）
  - `docs/claude-code-queen-runner.md`（现有 Claude Code 运行器事实源）
  - `docs/fake-claude-queen-contract.html`（CLI/stdio 伪装契约）
- 本文定位：把上述草案收敛成**可执行的代码改造计划**——改哪些文件、按什么顺序、每阶段的验收与回滚是什么、兼容怎么保。

---

## 0. 结论摘要

1. **可以做，而且改动面比直觉小。** 生产代码里只有两个文件 import `internal/claudecode`：`internal/server/adapters_qmail.go` 和 `internal/server/claude_code_queens.go`。其余耦合都在包内部，抽象边界清晰。
2. **8 个耦合点里 4 个天然通用**（prompt 进/文本出、一封信一回合、MCP 侧信道、每会话串行 + 全局并发上限），另外 4 个是 Claude 专属（命令行参数、结果 JSON、权限、付费与环境）。
3. **推荐路线（已定稿）**：先抽「Runner 注册表 + 通用 `AgentQueen` 配置」，让 Claude 适配器零行为变化；然后**优先实现 ACP v1 client**，用 ACP 作为第二个、也是后续统一的接入方式；原生 Codex 适配器降为 fallback（可选）。**不要在第二个实现出现前过度抽象。**
4. **兼容策略**：旧配置 `queen_mail.claude_code`、旧 API `/api/claude-code-queens`、旧存储 `HIVE_HOME/claude_code/<id>/`、旧失败文案全部保留；新形态并行引入，Phase 6 才清理兼容层。

## 决策记录

| 日期 | 决策 | 影响 |
| --- | --- | --- |
| 2026-12-04 | 采用 ACP **v1**，并把 ACP 作为多 agent 接入的优先路径 | Phase 3 改为 ACP v1 client + 第一个 ACP queen；原生 Codex 适配器降为 fallback（Phase 5，可选）；Q1 / Q4 关闭 |
| 2026-12-04 | Q2 / Q3 / Q5 / Q6 按建议关闭 | 存储根 `agents/`；未注册 kind 不展示只告警；queen id 全局唯一；`kind` 与 `command` 分离 |
| 2026-12-04 | **现有 Claude Code queen 特性保持不变**（最高优先级不变式） | Phase 1 纯重构；原生 Claude 适配器永不迁移到 ACP；`claude-acp` 只作为独立的第二个 ACP queen（不同 id） |
| 2026-12-04 | Q7 / Q8 按建议关闭；ACP 对话历史必须**可回放** | 转录落盘 `agents/acp/<id>/transcript/<conversation id>.jsonl`，行格式 v1 冻结、按 `seq` 重放 |
| 2026-12-04 | ACP 运行时模型定稿（§3.10，关闭 3 个阻塞项 + 7 个重要项） | 本地 `conversation id` + `provider_session_id`；**每会话一个进程**（idle/上限）；身份注入默认 prompt 前缀、证据门后按 adapter 开关；Q8 修订为「路径约束只针对 conversation id」 |
| 2026-12-04 | 独立评审（不通过）后的修复：B1-B4 / M1-M11 / minors 全部落文档 | 路由点、审计字段 `runner`、删除 prompt 重试、load 参数与重放不落盘、权限规则、配置模型、客户端方法、flags 契约等；详见附录 C |
| 2026-12-04 | 第二轮复审（0 blocker / 6 major）后的修复 | 全局信号量接口与文件落点、max_sessions 调度器、旧 API 双投影、resume/systemPrompt 证据门、authenticate 语义；详见附录 D |
| 2026-12-04 | 第三轮复审（1 blocker / 3 major）后的修复 | `runner` 改为审计专用参数（不进 Letter/inbox）；resume 验收按证据门条件化；调度器 pending+running 双集合；`Runtimes()` 含兼容字段；详见附录 E |
| 2026-12-04 | 第四轮复审（2 blocker / 1 major）后的修复 | `runnerOf` 统一取值 + 5 个审计调用点；`RuntimeFor`/`RuntimeForRef` 合成 Claude 兼容 Runtime；调度器同一 mutex 防丢唤醒；详见附录 F |
| 2026-12-04 | 第五轮复审（1 blocker / 2 major）后的修复 | 合成条件按方法拆分（Inboxes-only 可投递）；Close 纳入 scheduler `closed` 与锁序；sidecar 写前脱敏 env/token；详见附录 G |
| 2026-12-04 | 第六轮复审（0 blocker / 1 major）后的修复 | Close 取消 worker ctx + 有界等待 + limiter 先关；sidecar 递归 denylist 与 direction 定义；详见附录 H |
| 2026-12-04 | 第七轮复审（1 blocker / 1 major）后的修复 | `Mail.Close` 改为 drain → limiter → runner（Claude 优先）→ 有界等待；limiter closed 后 Release no-op / Acquire typed error；sidecar 大小写不敏感递归脱敏；详见附录 I |
| 2026-12-04 | **第八轮复审通过（0 blocker / 0 major / 5 minor）** | 可进入 Phase 0/1；5 条 minor 作为实现前收紧项（附录 J），不构成计划阻塞 |
| 2026-12-04 | Phase 3 证据门：Hermes v1 声明 `resume`；真实回合通过 | `session/resume` 可按 v1 使用；resume/fork/list 是对象需按 presence 判定；Hermes 真实回复 `pong.`（附录 K） |

---

## 不变式：现有 Claude Code queen 特性保持不变

这是本方案的最高优先级约束，任何阶段都不得违反。

| 维度 | 冻结（不得变化） | 允许（内部重构） |
| --- | --- | --- |
| CLI | `-p --output-format json --session-id/--resume --permission-mode --allowedTools --disallowedTools --add-dir --model --append-system-prompt` 的参数与顺序 | 函数拆分、接口改名 |
| 环境/付费 | `CLAUDE_CONFIG_DIR`、`ANTHROPIC_API_KEY`、`ANTHROPIC_BASE_URL`、env 白名单 | 代码搬迁 |
| MCP | `--mcp-config --strict-mcp-config`、`mcp__hive__*`、0600、回合后删除 | — |
| 会话/存储 | `HIVE_HOME/claude_code/<id>/`、`conversations.json` 结构、`started` 语义 | 存储层抽到通用包，但 Claude 路径与格式不变 |
| 失败文案 | 六类逐字文案 | — |
| API | `/api/claude-code-queens` 响应字段与行为 | 新增字段（只增不删） |
| 并发/超时 | 同会话串行、全局上限、超时杀进程树 | — |
| 审计 | `queens/mail.jsonl` 字段与 `dropped` 语义 | 可选新增 **`runner`** 字段（agent kind 或 `hive`；缺失不推断）；`kind` 仍是信件类型；`runner` 只走 `AppendAudit`，不进 `Letter`/inbox/letters |

**验收证据**：

1. 现有测试全绿（Phase 0 基线 + 新增 argv 逐字快照）；
2. 新旧实现同输入同输出对比（Claude 原生路径）；
3. 任何行为差异都按 bug 处理，不允许「顺手改进」。

---

## 1. 目标与非目标

### 1.1 目标

| 编号 | 目标 | 判定标准 |
| --- | --- | --- |
| G1 | 配置层支持任意 agent 类型 | `queen_mail.runners.<kind>.<id>` 可注册；旧 `claude_code` 键自动归一为 `kind="claude-code"` |
| G2 | 运行层不感知 provider | `queenmail` 只依赖通用接口；每种 agent 一个适配器包 |
| G3 | 至少一个 ACP v1 agent 跑通 | 优先通过 ACP v1 接入（Hermes 原生 ACP；`claude-acp` 做第二验证）：收信 → 回合 → 回信 → 审计，真实握手跑通 |
| G4 | dashboard/前端按 kind 展示 | 新 `/api/agent-queens` 路由；旧路由作为别名 |
| G5 | Claude Code 行为零变化 | 现有测试全绿；六类失败文案逐字不变 |

### 1.2 非目标

- 不让外部 agent 成为 colony 成员：不派 worker、不读写 tracker、不共享 Hive 记忆。边界与 `docs/claude-code-queen-model.html` 一致。
- 不改 queen mail 的信件语义：hop/depth/审计/HMAC token/每日限额/并发上限保持原样。
- **不新增第三方依赖**：ACP client 用标准库 `encoding/json` + stdio 实现；Codex 适配器用 `os/exec`。任何依赖变更单独提批准（仓库规则）。
- 不做 agent 之间的直连通信：仍然只经 queen mail。

### 1.3 硬约束

- **现有 Claude Code queen 特性保持不变**：见上文「不变式」；这是最高优先级约束，Phase 1 是纯重构。
- **不伪造能力**：`Capabilities` 必须显式声明；缺 MCP、缺流式、缺续会话都要降级并可见，不许假装成功。
- 进程型 provider 必须杀整个进程树（Windows 已知差异沿用现有 `PLAT-*` 口径）。
- 环境变量白名单：绝不传递 `HIVE_CREDENTIAL_KEY` 与任何 provider 的密钥。
- 每阶段独立可回滚；Phase 1 必须是纯重构。

---

## 2. 现状证据

### 2.1 当前调用链

```
Mail（信件 + hop/depth）
  └─► 按 (queen, 写信人) 找/建会话（conversations.json）
      └─► 信件落盘 inbox/ + inbox.jsonl
          └─► Runner.Notify(queenID)
              └─► 每会话一个 worker（串行）/ 全局 max_parallel_turns
                  └─► 组装 env + argv + MCP 配置
                      └─► claude -p（stdin 传信件文本；超时杀进程树）
                          └─► stdout 最后一个 JSON（is_error/result/num_turns）
                              └─► Mail.DeliverReply（Hive queen 会话 / 另一 queen 收件箱）
                                  └─► queens/mail.jsonl 审计
```

### 2.2 8 个耦合点

| # | 耦合点 | 当前实现 | 位置 | 判定 |
| --- | --- | --- | --- | --- |
| 1 | 进程调用 | `claude -p --output-format json`；prompt 走 stdin；超时杀进程树 | `internal/claudecode/claude_runner_turn.go:120-173`、`:266-317` | **形状专属**（杀进程树/并发上限通用） |
| 2 | 回合结果解析 | 读 stdout 最后一个 JSON：`is_error` / `result` / `num_turns`；退出码 + stderr 尾 500 字 | 同上 `:95-106`、`:393-413` | **Claude 专属** |
| 3 | 会话续跑 | 首轮 `--session-id`，之后 `--resume`；`conversations.json` 的 `started`；lost/taken 各重试一次 | 同上 `:77-92`；`internal/claudecode/conversations.go:216-269` | **语义通用、参数专属** |
| 4 | MCP 注入 | 写 `HIVE_HOME/claude_code/<id>/mcp/<session>.json`（0600，回合后删）+ `--mcp-config --strict-mcp-config` | 同上 `:324-366` | **格式通用、参数/路径专属** |
| 5 | 权限 | `--permission-mode` + 非 bypass 时自动加 `--allowedTools mcp__hive__*` | 同上 `:284-299`；`claude_runner.go:28` | **Claude 专属** |
| 6 | 身份/付费 | `auth=api_key`（`ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL`）或 `subscription`（config_dir 登录）；env 白名单隔离 | 同上 `:181-261` | **Claude 专属**（env 白名单机制通用） |
| 7 | 转录/dashboard | 读 Claude 会话文件 `config/projects/*/<session>.jsonl`，归一成 `letter/text/tool/result` | `internal/claudecode/claude_transcript.go:28-77` | **Claude 专属** |
| 8 | 失败文案/审计 | 六类逐字文案；`queens/mail.jsonl` 审计 | `internal/claudecode/claude_runner_turn.go:36-107` | **机制通用、文案专属** |

### 2.3 影响面（生产代码）

| 文件 | 角色 |
| --- | --- |
| `internal/queenmail/config.go` | 配置解析；`ClaudeQueen` / `Config.ClaudeCode`；18 处使用点集中在 5 个文件 |
| `internal/queenmail/claude_side.go` | `ClaudeInboxes` / `ClaudeRunner` 两个跨界接口 |
| `internal/queenmail/mail.go` | 持有 `claude` / `claudeRunner`，`SetClaude*` 接线 |
| `internal/claudecode/*` | Claude 适配器（runner、store、transcript、inbox、进程组） |
| `internal/server/adapters_qmail.go` | 唯一构造并接线 `claudecode.Runner` / `Store` 的地方 |
| `internal/server/claude_code_queens.go` | dashboard 只读视图 |
| `internal/server/routes_queens_claude_code.go` | `/api/claude-code-queens` 两个路由 |
| `internal/server/app.go:488` | 路由注册 |
| `internal/cli/loader_queen_mail.go:18-35` | serve 启动期接线 |
| `frontend/src/App.tsx:47` | `/claude-code/:queenId` |
| `frontend/src/api/claudeCodeQueens.ts` | 前端 API 类型与调用 |
| `frontend/src/pages/claude-code-queen.tsx`、`org-chart.tsx:346` | 页面与组织图卡片 |

**结论**：抽象边界只有 `queenmail` 的两个接口；把这两个接口泛化，再给每种 agent 一个实现，就是整个改造的主干。

---

## 3. 目标架构

### 3.1 包布局

```
internal/queenmail/            # 协议无关：Letter / Cause / Store / Queue / Mail
  agent_side.go                # 新增：AgentInboxes / AgentRunner / Runtime 注册表
internal/agentstore/           # 新增：conversations + inbox 的通用存储（从 claudecode 抽出）
internal/claudecode/           # 保留：Claude 适配器（runner + transcript + session 文件定位）
internal/acp/                  # 新增：ACP v1 client（JSON-RPC over stdio）+ ACP queen 适配器
internal/codex/                # 可选：Codex 原生适配器（fallback，Phase 5）
internal/server/               # 路由与适配：/api/agent-queens + /api/claude-code-queens 别名
frontend/src/pages/agent-queen.tsx   # 新增：通用页面（kind 参数化）
```

**纪律**：Phase 1 不建 `internal/agentruntime` 这类“未来接口”包。回合级 `Runner` 接口在 Phase 3 接 ACP 时再引入——第二个实现会证明哪些方法真的需要。

### 3.2 配置模型

```go
// AgentQueen 是一位通过 queen mail 接入的外部 agent。
// Claude 字段保持现有形状；其他 kind 的归一化不得套用 Claude 默认值。
type AgentQueen struct {
    Kind string // "claude-code" | "acp" | "codex"(fallback) | ...

    ID    string
    Name  string
    Title string
    // Command 是程序与 Hive 参数之前的前置参数。
    Command []string

    // 通用
    Auth           string // Claude: "api_key"|"subscription"；ACP: "agent"
    Cwd            string
    TimeoutMinutes int
    SystemPrompt   string
    Env            map[string]string

    // Claude 专属（Kind != "claude-code" 时留空）
    APIKey          string
    APIBase         string
    ConfigDir       string
    PermissionMode  string
    AllowedTools    []string
    DisallowedTools []string
    AddDirs         []string
    Model           string

    // ACP 专属
    ProtocolVersion int
    Permission      *PermissionPolicy
    MaxSessions     int // 每 queen 并发会话进程上限，默认 4
    IdleSeconds     int // 会话进程空闲关闭，默认 300
    // KindConfig 是该 kind 的原始 entry（只读逃生口）；类型化字段优先。
    KindConfig map[string]any
}

type PermissionPolicy struct {
    Default          string   // "deny"（默认）| "allow"
    AllowTools       []string
    AllowOptionKinds []string // 默认 ["allow_once"]；"allow_always" 必须显式列出
}

// 兼容别名：现有代码与测试的字段名、结构体字面量无需改。
type ClaudeQueen = AgentQueen

type Config struct {
    Enabled          bool
    Queens           []string
    DailyLimit       int
    MaxDepth         int
    MaxParallelTurns int

    // Agents 是全部 kind，按 id 索引。id 全局唯一。
    Agents     map[string]AgentQueen
    agentOrder []string // 源文件顺序（JSON 插入序）
    // UnknownRunners 保留未注册 kind 的原始条目（kind -> id -> raw）。
    UnknownRunners map[string]map[string]json.RawMessage
}
```

兼容投影（保留现有调用点语义）：

```go
func (c Config) ClaudeQueens() []ClaudeQueen // 过滤 Kind == "claude-code"
func (c Config) Claude(id string) (ClaudeQueen, bool)
```

**解析规则**：

1. `queen_mail.runners.<kind>.<id>` 是规范写法；
2. `queen_mail.claude_code.<id>` 归一为 `runners["claude-code"]`，解析与 `_claude_code_queen` / `ClaudeQueenFromEntry` 逐项一致（字符串 command 单独成程序、未知 auth 回退、`timeout_minutes` 只收 ≥1 整数、env 只收字符串键值）；
3. **归一化按 kind 分派**：`normalizeQueen(q)` 的 Claude 分支原样调用 `normalizeClaudeQueen`；ACP 分支使用 ACP 默认值（`Auth="agent"`、`ProtocolVersion=1`、`Permission{Default:"deny", AllowOptionKinds:["allow_once"]}`、`MaxSessions=4`、`IdleSeconds=300`），**不得**套用 Claude 的 `Auth=api_key` / `Command="claude"` 默认值；`entry.go` 负责解码这五个字段；
4. 未知 kind：原始条目存入 `Config.UnknownRunners`，启动告警一次，不注册、不展示（Q3 已定）；
5. 跨 kind 重复 id：按确定性源顺序先到先得；`runners` 覆盖 legacy `claude_code`，告警一次；
6. `String()` 继续隐藏 `api_key`；`KindConfig` 可能含 `env`/凭据，整体脱敏；**非 Claude kind 的 `Env` 也整体脱敏**（Claude legacy 保持现状，`Env` 脱敏的全局变更另立项）。
7. 每个 decoder 必须显式设置 `Kind`（`ClaudeQueenFromEntry` → `"claude-code"`，ACP decoder → `"acp"`）；程序化构造若 `Kind` 为空，归一化按入口 kind 回填，避免 `Claude(id)` 的 Kind 过滤失效。

### 3.3 邮件侧接口与路由改造（Phase 1）

```go
// AgentInboxes 是「会话与收件箱」侧，现 ClaudeInboxes 的通用化。
type AgentInboxes interface {
    DeliverLetter(queenID, writer, replyTo string, letter Letter) (string, error)
    DeliverReply(ref string, letter Letter) bool
    QueenOf(ref string) (string, bool)
    CauseOf(ref string) *Cause
    SetCause(ref string, cause *Cause)
}

// AgentRunner 是「唤醒与停止」侧，现 ClaudeRunner 的通用化。
type AgentRunner interface {
    Kind() string
    Notify(queenID string)
    NotifyAll()
    Running(ref string) bool // dashboard 的 running 标记
    Close()
}

type Runtime struct {
    Kind    string
    Inboxes AgentInboxes
    Runner  AgentRunner
}

func (m *Mail) SetRuntime(runtime Runtime)
func (m *Mail) RuntimeFor(queenID string) (Runtime, bool) // 经 Config.Agents[id].Kind
func (m *Mail) RuntimeForRef(ref string) (Runtime, bool)  // 经 ref 前缀
func (m *Mail) Runtimes() []Runtime

// Mail 持有进程级全局回合信号量（queen_mail.max_parallel_turns）。
// 所有 runtime 共用，不是每 runtime 各自一个 channel。
func (m *Mail) AcquireTurn(ctx context.Context) error
func (m *Mail) ReleaseTurn()
func (m *Mail) CloseLimiter() // 内部：置 closed 并唤醒所有等待者
```

**limiter 语义（评审 M-1）**：

- 实现为 mutex/cond 或带 `closed` 标志的 permit 池，**不要用 `close(ch)`**。
- `AcquireTurn(ctx)`：closed → typed error `ErrMailClosed`；ctx 取消 → `ctx.Err()`；否则等待。
- `ReleaseTurn()`：closed 后安全 no-op（不 panic、不阻塞），绝不向已关闭 channel 发送。
- `CloseLimiter()`（内部方法，**幂等**：第二次调用不重复广播、不 panic）唤醒所有等待者。
- Claude `runBatch` 对 Acquire error 显式处理：与现有 stopped 路径一致——不运行、不重复投递、记录日志；持批次阻塞在 Acquire 时 Close 按现有 stopped 语义丢弃该批次，不重排（零行为变化）。补两条测试：运行中 Claude 回合在 Close 后 release；Claude 持批次阻塞在 Acquire 时 Close。
- **关闭窗口并发 Send/Notify（minor 3）**：drain 后、runner 关闭前的窗口内，ACP 先 Acquire 后 Take 不会取信；Claude 先 Take 后 Acquire，拿到 `ErrMailClosed` 后按 stopped 语义丢弃该批次（既有行为：不重排、不误回复、不重复投递）。补「Close 期间并发 Send」测试。

**`Mail.Close` 顺序（评审 M-A' / BL-1）**：① **有界 drain**（复用 `DrainGrace` 2s；此时 limiter 仍 open，drain 起的回合可拿名额）；② 关闭 limiter（唤醒所有 `AcquireTurn` 等待者）；③ 按 `Runtimes()` 关闭 runner（Claude 优先，然后其他），**各 runner 并行关闭**；④ 有界等待：每个 runner 各自 ≤5s + SIGKILL 1s，总上限约 6s（不是 N×5s 串行）。第二次 Close 不重复投递（现有语义）。`Mail.Close` 的 drainErr 最终返回；5s+1s 后仍残留 → 返回 error，验收失败，不静默吞掉。`AcquireTurn`/`ReleaseTurn` 不得在 scheduler mutex 内调用。

**兼容 Runtime 合成（评审 M-3 / BL-B / minor 8）**：按方法拆分合成条件，按 Kind 合并两半：

- `RuntimeFor(queenID)` / `RuntimeForRef(ref)`：只要 claude-code 的 `Inboxes` 非 nil 就合成（Runner 可为 nil，notify 跳过）；`Inboxes` 为 nil 时返回 false。
- `Runtimes()`（供 `SetBaseURL`/`Close`）：只要 `Runner` 非 nil 就合成（Inboxes 可为 nil）。
- 合并规则：按 Kind 合并 registry 与兼容字段；registry 字段优先，缺失的一半用兼容字段补；同一 Kind 只出现一次（去重），避免双重 `NotifyAll`/`Close`。**两半都不存在时：`RuntimeFor` 返回 false，`Runtimes()` 跳过。**
- 现有适配器与测试的合法配置：
  - **Inboxes-only**（`fixtures_test.go` / `conversations_test.go`）：`mail.Send` 到 Claude、`QueenOf`、`DeliverReply` 必须成功；
  - **Inboxes+Runner**：`mail.Send` + `Notify` 成功；
  - **Registry 与兼容字段同时存在**：不双重 `NotifyAll`/`Close`。
- Phase 1 两条回归：Inboxes-only 投递；Inboxes+Runner 投递+唤醒。

**必须改完的 Claude 专属路由点（评审 B1）**：

| 调用点 | 现状 | 改造 |
| --- | --- | --- |
| `Mail.deliver`（`mail.go:391-412`） | `config.Claude(to)` 才走 inbox，否则 Hive deliverer | 若 `to` 是已配置 agent（含 `UnknownRunners` 中的 id）：走对应 runtime；runtime 缺失或 kind 未注册则报「can't take letters now」，**不得**回退到 Hive deliverer；否则走 Hive deliverer |
| `Mail.DeliverReply`（`mail.go:446-453`） | 任意 `IsConversationRef` 一律进 `m.claude` | `RuntimeForRef(replyTo)` 分发；失败写 `dropped: unreachable`，不回退 Hive |
| `Mail.QueenOf` / `CauseOf` / `SendFromConversation`（`mail.go:281-311`） | 只认 `config.Claude` | 经 `RuntimeFor` |
| `Mail.Correspondents`（`mail.go:229-263`） | Hive queens + Claude queens | Hive queens + **所有**已配置 agent |
| `Mail.NameOf` | Claude map | 全部 agent |
| `Config.Includes`（`config.go:446`） | Claude 专属 | **保留 Claude 不受 `queens` 限制的现有行为**，并把同一语义扩展到所有 agent；不得把 Claude 改成受 `queens` 门控 |
| `claudecode.Store` 的全部 `QueenIDOfRef`/ref 入口（`Find`/`CauseOf`/`TakePending`/`HasPending`/`SetCause`/`SetStarted`/`QueenOf`，`conversations.go:170-176,193,205,345,383,416-441`） | 任意 `IsConversationRef` | 只接受 `claude_code:` 前缀；`acp:` 一律返回 false/空 |
| `Mail.notifyClaude` | 只唤醒 Claude runner | 唤醒目标 runtime |
| `Mail.SetBaseURL`（`mail.go:145-157`） | 只 `claudeRunner.NotifyAll()` | 广播 `Runtimes()` |
| `Mail.Close`（`mail.go:198-200`） | 只关 Claude runner | 关全部 runner |
| `routes_queens_mail.go:52` | `QueenOf` 失败即 404 | 经通用 runtime |
| `session_tools_queen_mail.go:56,103` | `Includes` / `Correspondents` | 覆盖全部 agent |

**兼容层**（Phase 1 保留，Phase 6 删除）：保留 `claude` 与 `claudeRunner` 两个字段；`SetClaudeInboxes` / `SetClaudeRunner` 只设置各自字段，**不要**转调 `SetRuntime`（否则先设一半会清掉另一半）。

**端到端测试**：ACP→Hive、Hive→ACP、Claude→ACP、ACP→Claude 四条路径，以及 `dropped` 审计。

### 3.4 回合级接口（Phase 3 引入）

```go
type Runner interface {
    Kind() string
    Capabilities() Capabilities
    EnsureSession(ctx context.Context, spec SessionSpec) (SessionHandle, error)
    RunTurn(ctx context.Context, req TurnRequest, emit func(TurnEvent)) (TurnResult, error)
    ReadTranscript(ctx context.Context, sessionID string) ([]Entry, error)
    Close(ctx context.Context) error
}

type Capabilities struct {
    Streaming         bool     // 有事件流（Claude 当前为 false）
    Resume            bool     // 能续会话
    MCPInjection      bool     // 能注入 hive MCP
    PermissionPrompts bool     // 有协议内权限请求
    Transcript        bool     // dashboard 有转录
    AuthModes         []string // api_key | subscription | oauth | agent | none
}
```

`TurnRequest` 携带 `QueenID/SessionID/Ref/Prompt/Cwd/Env/MCPServers/Timeout`；`MCPServers` 由 Mail 生成（`hive` + URL/TOKEN/FROM 三元组），由适配器渲染成各自的配置形态。没有 MCP 的 provider 显式 `MCPInjection=false`，调度层降级：**能收信，但不能主动回信**，dashboard 与日志必须明示。

**ACP 版本纪律（已定：v1）**：

- 只实现 ACP **v1**：`session/prompt` 挂起到回合结束，响应携带 `stopReason`；能力声明用 `clientCapabilities` / `agentCapabilities` 布尔。
- 续会话优先级：`session/resume`（**仅当对端在 v1 握手中显式声明 `sessionCapabilities.resume`**）> `loadSession` + `session/load` > `session/new`。`session/resume` 的版本归属未定论（草案内部冲突、在线规范不可达）；Phase 3 前设证据门，若确认属 v2 则从 v1 剔除，只保留 load > new。
- **不实现 v2** 的 `state_update` idle / prompt 立即确认语义，也不做双版本兼容层。
- 配置显式写 `"protocol_version": 1`；`initialize` 握手时校验对端版本，不匹配即失败并给出明确错误——不允许静默混用（混用会表现为「永远等不到 `stopReason`」或协议版本不匹配）。
- 若对端只支持 v2，当前版本直接拒绝该 agent，并记录一条可诊断的失败文案。

### 3.5 统一事件（归一化）

```json
{"kind":"started","provider":"codex","session_id":"0199a2…"}
{"kind":"text","text":"…","final":false}
{"kind":"tool","name":"Bash","input":{…},"status":"running|ok|error"}
{"kind":"usage","input_tokens":24763,"output_tokens":122,"cost_usd":0.077}
{"kind":"done","text":"final answer","stop_reason":"end_turn|timeout|error","error":null}
```

Claude 适配器当前只产出 `done`（只有最终 JSON），这是**如实声明**，不是缺陷；后续要流式再补 `text/tool`。

### 3.6 存储契约

| kind | queen home 下的文件 | 说明 |
| --- | --- | --- |
| `claude-code` | `HIVE_HOME/claude_code/<id>/`：`conversations.json`、`inbox/<letter id>.json`、`inbox.jsonl`、`mcp/` | **不变**，保持与 Python 版互读 |
| `acp` | `HIVE_HOME/agents/acp/<id>/`：`conversations.json`、`inbox/<letter id>.json`、`inbox.jsonl`、`transcript/<conversation id>.jsonl`、可选 `replay/<conversation id>.jsonl` | 已定 Q2；MCP 在协议内，**不用** `mcp/` 文件；`replay/` 默认关闭 |
| 其他 | `HIVE_HOME/agents/<kind>/<id>/`：`conversations.json`、`inbox/<letter id>.json`、`inbox.jsonl`、`mcp/` | 同上 |

> 路径纪律：**inbox 索引文件在 queen home 根下** `<home>/inbox.jsonl`，信件正文在 `<home>/inbox/<letter id>.json`（现状 `conversations.go:88-95`）。不要写成 `inbox/inbox.jsonl`。

`conversations.json` 按 kind 区分（不混用）：

```json
// Claude（冻结，与 Python 互读）
{"conversations": {"<Claude session id>": {"peer": "queen_ava", "reply_to": "session_ava", "started": true}}}

// ACP
{"conversations": {"<conversation id>": {"peer": "queen_ava", "reply_to": "session_ava", "started": true, "provider_session_id": "…"}}}
```

转录：每个适配器自带 normalizer，统一输出 `Entry{At, Kind, Text, Tool, Error}`；没有转录的 provider 返回空切片，**不造条目**。

> ref 前缀与 kind 的映射是隐藏不变量：`claude-code` → `claude_code:`（冻结），`acp` → `acp:`；不要用 kind 字符串直接拼前缀。详见 §3.9.2。

### 3.7 HTTP

| 方法 | 路径 | 返回 |
| --- | --- | --- |
| GET | `/api/agent-queens` | 新信封 `{"agents":[{kind,id,name,title,auth,model,capabilities,conversations}]}`；`flags` 只在 conversation 与 Entry 级，不在 agent 对象上 |
| GET | `/api/agent-queens/{kind}/{id}/conversations/{conversation_id}` | 新 Entry（含 `flags?`）；ACP 用本地 conversation id |
| GET | `/api/claude-code-queens` | **legacy 投影**：`{"queens":[...]}` + 旧字段，**不带**新字段 |
| GET | `/api/claude-code-queens/{queen_id}/conversations/{session_id}` | **legacy 投影**：旧 Entry 字段，不带 `flags` |

> 路径裁决：`/api/agents` 已被 colony agent 路由（`DELETE /api/agents`、`PATCH /api/agents/metadata`）占用，因此新路由使用 **`/api/agent-queens`**；legacy `/api/claude-code-queens` 保持原样。

**投影规则（评审 M-C）**：

- 共享一个内部 core 读取数据；两个 handler 各自投影，**不是**「同一 handler 别名」。
- legacy 投影逐字段保持现有响应（`queens` 信封、旧字段、无 `kind`/`capabilities`/`flags`），golden 逐项锁定。
- 新路由用 `agents` 信封与新字段；新增只发生在 `/api/agent-queens`。

**flags 的产生与持久化（评审 M-C）**：

| flag | 来源 | 持久化 |
| --- | --- | --- |
| `interrupted` | 路由读 transcript 派生（某 turn 最后事件不是 `done`/`error`） | 否（派生） |
| `context_reset` | 适配器写会话记录 `flags.context_reset=true` + `flags_at`；下一条 `letter` 行也带 | `conversations.json` |
| `process_lost` | 运行时状态（进程崩溃）；API 读到即暴露；下一回合清除 | 内存（同时写 `conversations.json` 供重启后可见） |
| `mcp` | 最近一个回合 `done.flags.mcp` | transcript |

- Entry `flags` 用 `omitempty`；legacy 路由不返回 flags。
- conversation `flags` 是**对象**（可同时多个），不使用单值 `status`。

**ACP `conversations.json` 增加状态字段**：

```json
{"conversations": {"<conversation id>": {"peer":"…","reply_to":"…","started":true,"provider_session_id":"…","flags":{"context_reset":true,"process_lost":false},"flags_at":"2026-12-04T12:00:00+08:00"}}}
```

### 3.8 前端

- 新增 `frontend/src/api/agent-queens.ts`（`AgentQueen` 带 `kind`/`capabilities`）；`claudeCodeQueens.ts` 保留为 re-export，避免一次性大改。
- 新增 `pages/agent-queen.tsx`（由 `kind` 参数化，复用现有 `Entry` 渲染与 15s 轮询）；`pages/claude-code-queen.tsx` 保留，内部转调通用页。
- 路由：新增 `/agent-queens/:kind/:queenId`；`/claude-code/:queenId` 保留。
- `org-chart.tsx` 的 `ClaudeCodeCard` 泛化为 `AgentCard`，显示 kind 徽标；i18n 增加 kind 名称。

### 3.9 ACP 适配器不变量（v1）

> 「不变量」= 其他模块（Mail、dashboard、前端、审计、运维）依赖的契约；实现内部可以换。

#### 3.9.1 跨适配器不变量（与 Claude Code 共用）

| 契约 | 不变量 |
| --- | --- |
| 信件语义 | `Letter` / `Cause` / hop / depth / 审计 / 每日限额 / 全局并发上限 |
| 投递 | `DeliverReply` 路由；不可达写 `dropped` 审计 |
| token | HMAC 只对会话 ref 有效，不可跨会话复用 |
| API | 响应只增字段，不删不改旧字段 |
| 前端 | 只消费统一 `Entry{at,kind,text,tool,error,flags?}` |
| 安全 | env 白名单；临时配置 0600 且回合后删除 |

#### 3.9.2 配置不变量

| 项 | 不变量 | 说明 |
| --- | --- | --- |
| 配置路径 | `queen_mail.runners.acp.<id>` | 规范写法；`queen_mail.claude_code` 只服务 Claude |
| `kind` | `"acp"` | 决定适配器 |
| `protocol_version` | `1` | 只接受 1；其他值拒绝 |
| `command` | 程序 + 参数 | 经 `exec.LookPath` 解析；必须实现 ACP v1 over stdio |
| 通用字段 | `name` / `title` / `cwd` / `timeout_minutes` / `system_prompt` / `env` | 与 Claude 同义 |
| `permission` | `{default, allow_tools, allow_option_kinds}` | 无人值守权限策略；默认 `deny`（见 §3.10.6） |
| `max_sessions` / `idle_seconds` | `4` / `300` | 每 queen 并发会话进程上限与空闲关闭（见 §3.10.2） |
| 全局 | queen id 全局唯一、配置顺序保留、未知 kind 不展示 | 与 Q2/Q3/Q5 一致 |

**ref 前缀映射（隐藏不变量）**：

| kind | ref 前缀 | 存储根 |
| --- | --- | --- |
| `claude-code` | `claude_code:`（冻结，兼容 Python 与既有数据） | `HIVE_HOME/claude_code/<id>/` |
| `acp` | `acp:` | `HIVE_HOME/agents/acp/<id>/` |

#### 3.9.3 存储不变量

| 项 | 不变量 |
| --- | --- |
| 根目录 | `HIVE_HOME/agents/acp/<id>/` |
| 会话记录 | `conversations.json`：`{"conversations": {"<conversation id>": {"peer","reply_to","started","provider_session_id","flags","flags_at"}}}`；`flags` 为对象（`context_reset` / `process_lost`），可同时多个 |
| 收件箱 | `<home>/inbox.jsonl`（索引，按 hop 顺序）+ `<home>/inbox/<letter id>.json`（正文） |
| ref | `acp:<queen id>:<conversation id>`（conversation id 由 Hive mint，**不是** provider session id） |
| conversation id | Hive mint 的本地 id（`conv_<uuid>`），必须路径安全：单段、非空、无 `:` / `/` / `\` / NUL、≤128 字节；**每次读 `conversations.json` 后、拼接路径前都重新校验**，防被篡改的 JSON key 穿越 |
| provider session id | ACP agent 返回的 `sessionId`，**不透明串**，可含任意字符；只存 JSON、用于 `session/load`，**不进路径、不进 ref** |
| MCP | **不用** `mcp/` 文件；MCP 在 `session/new` 协议内注入 |
| 审计 | `queens/mail.jsonl` 新增可选字段 **`runner: "acp"`**；**不要复用 `kind`**（该字段已是信件类型 message/reply） |
| 转录 | **已定 Q7**：`transcript/<conversation id>.jsonl`，只追加，行格式 v1 冻结（见下），按 `seq` 可回放 |
| replay sidecar（可选） | `replay/<conversation id>.jsonl`；**脱敏后的**原始帧（递归 denylist：`env`/`headers`/`authorization`/`token`/`apiKey`/`_meta`；**key 归一化：小写并去掉 `_`/`-` 后匹配**（`access_token`/`x-api-key`/`api_key` 等变体命中），递归 map/array；值替换为 `«redacted»`）；内部诊断用、无配置入口；默认关闭；不进主 transcript、不占 `seq` |

**持久化与审计边界（适用于所有 kind，ACP 必须遵守）**：

| 文件 | 持久化 | 写入方式 | 含正文 | 审计/离线分析 |
| --- | --- | --- | --- | --- |
| `queens/mail.jsonl` | 是（逐行 `Sync`，代码不轮转） | **只追加** | **否**（仅元数据） | **是**：每跳一行，`id/at/kind/from/to/from_session/to_session/caused_by/depth/chars/dropped/runner`；`kind` 是信件类型（message/reply），provider kind 用新增的 `runner` 字段 |
| `queens/mail/letters/<id>.json` | 是 | 同 id 覆盖 | 是（完整 `Letter`） | 是 |
| `queens/mail/queue.jsonl` | 是 | 原子重写 | 否（只存 id） | 受限：只在投递前有意义 |
| `<home>/inbox.jsonl` | 是（重启可恢复） | 追加 + 取出时重写 | 否（只存 id） | **否**：队列状态，投递后删除 |
| `<home>/inbox/<id>.json` | 是 | 原子写（0600） | 是 | 仅在 pending 期间 |
| `<kind>/<id>/conversations.json` | 是 | 原子覆盖 | 否 | 结构性：`peer/reply_to/started`（ACP 另有 `provider_session_id`），无历史 |

结论：**审计与离线分析以 `queens/mail.jsonl` 为准**；`inbox.jsonl` 与 `conversations.json` 是恢复用状态，不是历史。正文不写审计日志（`auditRecord` 明确排除 `text`），只在会话与信件文件中落盘。

**`runner` 只进审计（评审 BL-1 / BL-A）**：`Letter` 结构体与 `inbox/<id>.json`、`mail/letters/<id>.json` 的 JSON **保持不变**；改为 `AppendAudit(letter, runner)` 新增第二参数，`auditRecord` 增加 `runner string \`json:"runner,omitempty"\``。

**统一取值 `runnerOf(letter)`**：

1. `From` 是已配置 agent（或在 `UnknownRunners`）→ 其 kind；
2. 否则 `To` 是已配置 agent（或在 `UnknownRunners`）→ 其 kind；
3. 否则 `"hive"`。

五条路径的确定值：

| 路径 | runner |
| --- | --- |
| Hive→Claude | `claude-code` |
| Claude→Hive | `claude-code` |
| Hive→Hive | `hive` |
| ACP→Hive | `acp` |
| Hive→ACP | `acp` |

**5 个 `AppendAudit` 调用点全部改用 `runnerOf`**：`Send`（`mail.go:377`）、`DeliverReply` 会话分支（`:451`）、`DeliverReply` Hive 分支（`:465`）、`Flush`（`:531`）、`logDropped`（`:663`）。`Store.AppendAudit` 签名（`store.go:86`）与 `store_test.go:67` 同步；§9 修改表加 `store.go`。

- 目标在队列期间被移除：仍调用同一个 `runnerOf(letter)`；From/To 都不在 `Agents`/`UnknownRunners` 时落到 `"hive"`。
- 双方都是 agent（Claude→ACP / ACP→Claude）时按 `From`（**sender-first**）取值；golden 补两条：Claude→ACP=`claude-code`、ACP→Claude=`acp`。
- 旧行缺失 → 空，解释为「旧数据/未知」，**不得**推断为 `claude-code`。
- golden 断言七条路径的 runner 值（§6.2）；Claude 的 `inbox/<id>.json` 与 `mail/letters/<id>.json` 逐字节不变。

**可回放对话历史（Q7 已定，行格式 v1 冻结）**：

- 路径：`HIVE_HOME/agents/acp/<id>/transcript/<conversation id>.jsonl`
- 只追加、不重写；一行一个事件；UTF-8；`\n` 分隔。
- 行格式：

```json
{
  "v": 1,
  "seq": 42,
  "at": "2026-12-04T12:00:00+08:00",
  "turn": "hop_0123456789ab",
  "kind": "letter|text|thinking|tool_call|tool_result|permission|plan|done|error|usage",
  "text": "…",
  "tool": "Bash",
  "call_id": "call_123",
  "status": "running|ok|error",
  "error": false,
  "stop_reason": "end_turn",
  "truncated": false,
  "option_id": "allow_1",
  "decision": "allowed|denied|cancelled",
  "flags": {"interrupted": false, "context_reset": false, "process_lost": false, "mcp": "on|off"},
  "meta": {}
}
```

| 字段 | 语义 |
| --- | --- |
| `v` | 行格式版本；当前恒为 `1` |
| `seq` | 会话内单调递增；启动时扫描文件取最大值续写 |
| `at` | 本地时间，秒级 + 时区偏移（与 `Stamp` 一致） |
| `turn` | 触发本回合的 letter/hop id；`session/load` 的重放事件**不落盘**，因此不出现 |
| `kind` | 统一事件类型；`letter/text/thinking/tool_call/tool_result/done/error` 映射 dashboard `Entry`，`permission/plan/usage` 供回放与审计 |
| `call_id` | 把 `tool_call` 与 `tool_result` 配对 |
| `status` | 工具/权限状态（`running/ok/error`） |
| `stop_reason` | `done` 行的 ACP v1 `stopReason` |
| `option_id` / `decision` | `permission` 行：选中的选项与决定（`allowed/denied/cancelled`） |
| `flags` | 状态标记：`interrupted` / `context_reset` / `process_lost` / `mcp`（`on/off`） |
| `meta` | 非敏感诊断字段；不得含 token、API key、完整 env |

**回放语义**：按 `seq` 顺序重放，即可还原「收到什么信 → 她说什么 → 调什么工具 → 返回什么 → 权限如何决定 → 回合如何结束」；不依赖 agent 在线，也不依赖 provider 的会话文件。

**写入纪律**：

- 每个事件一次追加写；在 `letter` / `done` / `error` 边界 `Sync`。
- 崩溃最多丢失当前回合尾部；重启后把未闭合的回合在重放中标为 `interrupted`。
- 同一会话单写者（与现有 worker 语义一致），`seq` 由启动扫描续写。

**大小与隐私**：

- `tool_call` 输入截断到 600 字符、`tool_result` 截断到 2000 字符（与 Claude transcript 一致），超出标 `truncated: true`；`text` 不截断。
- 不写 `HIVE_QUEEN_MAIL_TOKEN`、API key、完整 env。
- v1 不做自动轮转；与 `mail.jsonl` 一样由外部归档（后续再加保留策略）。

#### 3.9.4 交互协议不变量（ACP v1）

| 项 | 不变量 |
| --- | --- |
| 传输 | JSON-RPC 2.0 over stdio；NDJSON（每条消息一行） |
| 版本 | 只 v1；`initialize {protocolVersion: 1}`；v2-only 对端拒绝 |
| 会话 | `session/new {cwd, mcpServers}` → `sessionId`（存为 `provider_session_id`）；`systemPrompt` 仅在证据门确认该 adapter 接受后才附加（§3.10.3）；续会话优先级 **`session/resume`（仅当 v1 握手显式声明 `sessionCapabilities.resume`）> `session/load`（`loadSession` + `{sessionId,cwd,mcpServers}`）> `session/new`**；ref 用本地 `conversation id`；resume 版本归属待证据门确认 |
| 回合 | `session/prompt` 挂起到结束，响应 `stopReason`；`session/update*` 通知；超时/停止用 `session/cancel` |
| 客户端方法 | 只声明真正实现的能力：`fs/read_text_file` / `fs/write_text_file`（唯一根 = `cwd`；拒绝 `..`、绝对路径越界、symlink/hardlink 逃逸；v1 不支持 `additionalDirectories`）；**不声明** `terminal` / `elicitation`；**不调用 `authenticate`**；判据：`session/new` 返回认证错误 → needs-auth 失败文案（列出 `authMethods`）；`authMethods` 非空本身不拒绝（agent 可能用 env 凭据）；未知 agent→client 请求回 `-32601` |
| MCP | `mcpServers: [{name:"hive", command: <os.Executable() 解析结果，失败回退 "hive">, args:["queen-mail-mcp"], env:[{name,value}]}]`；env 名 `HIVE_QUEEN_MAIL_URL` / `TOKEN` / `FROM`；空地址时发 `mcpServers: []` |
| 权限 | `session/request_permission` → 策略（§3.10.6），回执 `selected` / `cancelled` |
| 文本 | 信件 `[Name(id)]: text`；回复格式与 Claude 一致 |
| 失败/并发 | 七类失败文案（§3.10.7）、超时杀进程树、同会话串行、**Mail 级全局并发上限**（跨 kind 共享） |
| 安全边界 | ACP agent 是用户配置的任意可执行程序，不是 OS 沙箱；MCP token 作为 `session/new` 的 env 交给 agent，需在文档明示威胁模型 |

#### 3.9.5 非不变量（实现自由）

- `agentCapabilities` 的具体取值（`loadSession`、`promptCapabilities`、`mcpCapabilities` 等）；
- `session/update` 的子类型集合（`tool_call_update`、`plan`、`available_commands_update` 等可忽略）；
- 权限选项集合（`optionId` 由 agent 定义）；
- `authMethods` 的具体集合与凭据来源（agent 自管理；Hive **不调用** `authenticate`，认证失败按 needs-auth 文案处理）；
- `provider session id` 的具体格式（不透明串，不参与路径与 ref）；
- 进程内事件缓冲的实现（不得改变已落盘 `transcript` 的行格式与 `seq` 顺序）。

#### 3.9.6 相关决策（已关闭）

| 编号 | 决策 |
| --- | --- |
| Q7 | **已定**：ACP 转录持久化到 `transcript/<conversation id>.jsonl`，行格式 v1 冻结，按 `seq` 回放；崩溃后未闭合回合标 `interrupted` |
| Q8 | **已定（随 §3.10.1 修订）**：路径安全约束针对 Hive mint 的 `conversation id`；provider session id 为不透明串，不校验、不进路径与 ref |

### 3.10 ACP 运行时模型（阻塞项关闭）

#### 3.10.1 会话身份：本地 conversation id + provider session id

- 首封信入队时，Hive mint 一个本地 `conversation id`（`conv_<uuid>`）：
  - ref = `acp:<queen id>:<conversation id>`
  - 路径 = `transcript/<conversation id>.jsonl`
  - `conversations.json` 的 key = `conversation id`
- `session/new` 成功后，把 agent 返回的 `sessionId` 写入同一条记录的 `provider_session_id`，并置 `started=true`。
- 后续回合：若 `started && provider_session_id != ""`，按**证据门确认的优先级**尝试：若证据门确认 `session/resume` 属 v1 且对端在握手中声明，则 resume > load > new；否则 `session/load`（`loadSession`）> `session/new`。都没有则新开会话并标 `context_reset`。
- 原因：ACP 的 `sessionId` 由 agent 在 `session/new` 之后才返回；信件入队时必须已有稳定的 ref 与路径。Claude 的 session id 是 Hive 自己 mint 的（`conversations.go:229`），所以 Claude 的 schema 不需要改。
- **provider session id 是不透明串**：可含任意字符，JSON 转义存储，只用于 `session/load`；不进路径、不进 ref、不参与路径安全校验。Q8 的路径约束因此落在 Hive mint 的 `conversation id` 上。

**ACP 会话记录**：

```json
{
  "conversations": {
    "conv_7f3a9c2e-…": {
      "peer": "queen_ava",
      "reply_to": "session_ava",
      "started": true,
      "provider_session_id": "0199a2c4-…"
    }
  }
}
```

#### 3.10.2 进程生命周期

- **每会话一个 ACP 进程**（评审 M4 修正：原「每 queen 长驻」会让一个回合超时杀掉同 queen 其他会话的进行中回合）。
- 首回合懒启动；空闲 300s 关闭（`idle_seconds`）；每 queen 同时最多 4 个会话进程（`max_sessions`）。
- **调度（评审 M-B / M-2 / M-A）**：每 queen 维护 `pending` 与 `running` 两个 ref 集合。`Notify(queenID)` 只入 `pending`，且对 **pending 与 running 都去重**（运行中的 ref 不重复入队）。调度器在 `max_sessions` 名额内启动会话 worker；worker 结束前先查 `HasPending(ref)`：还有信则留在 running 继续下一回合，否则移出 running、释放名额并**主动唤醒下一个**。第 5 个会话在名额满时排队，名额释放后自动开跑；不依赖下一封信或 300s idle。同一 ref 永远只有一个 worker（同会话串行）。
- **丢唤醒防护**：上述所有状态转换（`Notify` 入队/去重、`HasPending` 检查、移出 running、释放名额、唤醒下一个）必须在**同一个 scheduler mutex** 的临界区内完成；`HasPending=false` 与移出 running 之间不得释放锁。或对 running ref 保留 `new_letter` 标志，worker 结束前消费。补「最后一封信恰在 worker 结束时到达」测试。
- `max_sessions` 限制**进程数**；`queen_mail.max_parallel_turns` 限制**同时运行的回合数**（Mail 级全局信号量，跨 kind 共享）；二者叠加。
- **取得名额的顺序（评审 minor 1 / 6）**：**ACP** 先 `AcquireTurn`，再 `TakePending`；`AcquireTurn` 返回错误、ctx 取消或 stopped 时**不取信**，信件留在 inbox。**Claude 保持现有先 `TakePending` 后取名额的顺序**，不改变其关闭批次行为（零行为变化）。补「名额耗尽时关闭」测试（ACP）。
- 同一会话的回合串行（沿用现有 worker 语义）；不同会话可并发，但每个回合开始前都要拿全局名额。
- JSON-RPC 响应按请求 id 关联；`session/update` 按 `sessionId` 路由到对应回合。
- 握手超时独立于回合超时：`initialize` 15s；`session/new` / `session/load` / `session/resume` **180s**；超时即失败，不占用默认 30 分钟的回合时钟。180s 是为了容纳 Hermes 在 `session/new` 里拉取模型目录的慢网络（实测 30s 会误杀健康会话；冷启动超过 90s 的观测见 2026-12-05 独立验收）。
- 回合超时：`session/cancel` → 宽限 5s → 仍未收到 `session/prompt` 响应则杀**该会话**的进程树 → 回合标记 timeout；其他会话不受影响。下一回合重启并按 §3.10.4 续会话或降级。
- 进程崩溃：该会话标 `process_lost`；下一回合重启并按 §3.10.4 处理。
- **Close（评审 M-1 / M-A'）**：
  1. 先取消每个 ACP worker 的 ctx（`AcquireTurn` 在 `ctx.Done()` 或 limiter closed 时返回错误），唤醒阻塞在全局名额上的 worker；
  2. 在 scheduler mutex 内置 `closed=true`、清空 pending、快照 running，释放锁；
  3. 释放锁后 `session/cancel`、杀进程组、**有界等待**（每个 runner ≤5s）；超时即返回，不挂到回合默认 30 分钟；5s 到期仍未退出 → 再 SIGKILL 进程树并最多等 1s；仍残留则记录 PID 与错误，验收判失败（不允许静默通过）；
  4. 锁序固定：scheduler mutex → process map → Mail 锁，禁止反向；**`AcquireTurn`/`ReleaseTurn` 绝不在 scheduler mutex 内调用**；
  5. `Mail.Close` 顺序：先**有界 drain**（`DrainGrace` 2s，limiter 仍 open）→ 关闭 limiter（唤醒等待者）→ 按「Claude 优先 → 其他」关闭 runner → 有界等待；第二次 Close 不重复投递。
- **清空 pending 不丢信**：pending 只是内存队列，信件仍在 `<home>/inbox`；重启后 `NotifyAll`/`PendingRefs` 重新入队。补「Close 后重启恢复」测试。
- 补测试：「所有名额被 Claude 占满时关闭 ACP」「worker 阻塞在 AcquireTurn 时 Close」，断言有界返回、无子进程残留。
- 资源上限：`max_sessions`（默认 4）与 `idle_seconds`（默认 300）可配置；不允许无上限的进程/会话数。

#### 3.10.3 身份与系统提示注入

- **v1 默认只走 prompt 前缀**：在每次 `session/prompt` 文本前注入 Hive 身份说明 + `config.system_prompt`；transcript `meta.identity="prompt_prefix"`。这是保底、可验证的路径。
- **不做盲探测**：不向 `session/new` 发送未经验证的 `systemPrompt` 字段（agent 可能静默忽略或 `-32602` 失败）。只有当 Phase 3 证据门抓到某个 adapter 的 `session/new` schema **明确接受** `systemPrompt` 时，才为该 adapter 打开 `supportsSystemPrompt` 开关；启用后用它承载同样的说明，并记 `meta.identity="system_prompt"`。
- 内容与 Claude 的 `claudeSystemNote` 一致：你是谁、信以 `[Name(id)]: text` 到达、回合结束的文本回到写信人、可用 `list_queens` / `message_queen`。
- 文本拼接沿用 `Said` 的 `]:` 转义规则，防止伪造成他人消息。
- 待办：Hermes 的 `session/new` schema 抓取结果回填本文；在线规范恢复后再核对。

#### 3.10.4 续会话与重放

- 续会话优先级（**以证据门结论为准**）：resume 仅在「v1 握手显式声明且证据门确认」时先试；否则 `session/load`（需 `loadSession`）> `session/new`。`session/load` / `session/resume` 必须带 `{sessionId, cwd, mcpServers}`，且 `cwd`/`mcpServers` 用**当前** BaseURL/token 重建（重启后旧 token 已失效，`TokenFor` 的 secret 每进程随机）。resume 的参数 schema 也需在证据门中一并抓取（草案有「quiet reconnect」说法，未验证）。
- `session/load`/`resume` 期间收到的 `session/update` 是**历史重放**：**不写主 transcript**；确需保留原始帧时写独立 sidecar `HIVE_HOME/agents/acp/<id>/replay/<conversation id>.jsonl`（行格式 `{v,at,direction,method,params}`；`direction` 取 `in|out`（out=client→agent，in=agent→client），`method` 含双向请求与通知；**写前脱敏**：递归 denylist `env`/`headers`/`authorization`/`token`/`apiKey`/`_meta` 的值一律替换为 `«redacted»`；key 归一化：小写并去掉 `_`/`-` 后匹配 denylist（`Authorization`/`Headers`/`APIKey`/`access_token`/`x-api-key`/`api_key` 等变体命中），并递归遍历 map/array；**内部诊断用、无配置入口**；默认关闭；保留策略同 transcript），绝不进主 transcript、不占 `seq`。测试：含 `mcpServers` env、`Headers: {Authorization: ...}`、`access_token`、`X-Api-Key`（含大写键与嵌套数组）的帧落 sidecar 后，文件中不得出现 token/Authorization/APIKey。否则每次重启都会重复历史。验收：连续重启 3 次，transcript 行不重复且续会话成功。
- 续会话不可用或失败：
  - `session/new`（同一 `cwd` 与当前 `mcpServers`）→ 记录新的 `provider_session_id`，`started=true`；
  - **不失败这封信**：无历史上下文照常回答；日志记 `context_reset`；transcript 下一条 `letter` 的 `flags.context_reset=true`；dashboard 显示「上下文已重置」。
- `session/new` 本身失败：写信人收到 `(Her reply failed: ACP session couldn't start: <err>)`；该批次按 Claude 的失败语义消费，不无限重试。

#### 3.10.5 MCP 注入与降级

- `command` 用与 Claude 相同的解析：优先 `os.Executable()`，失败回退 `"hive"`（`claudeMCPCommand` 等价）；解析失败时显式降级 `mcp=off`，不假装注入成功。
- `BaseURL` 为空：发 `mcpServers: []`（不省略字段，避免对端 schema 校验失败），回合照常运行，日志告警一次。
- 结果：queen 能收信、能靠最终文本回信，但本回合不能主动 `list_queens` / `message_queen`；transcript 的 `flags.mcp="off"`，dashboard 可见。
- 与 Claude 的 `claudeMCPConfig` 空地址行为一致。

#### 3.10.6 权限策略

配置：

```json
"permission": {
  "default": "deny",
  "allow_tools": ["read_file", "list_directory"],
  "allow_option_kinds": ["allow_once"]
}
```

规则（按顺序）：

1. `default == "allow"` → 只在 `allow_option_kinds` **显式列出**的选项里选第一个；默认集合仅 `["allow_once"]`，`allow_always` 只有显式列入才可被选中；
2. 请求的 `toolCall.title` / `toolCall.kind` 与 `allow_tools` **精确匹配**（v1 不支持通配），且存在 `kind` 在 `allow_option_kinds` 中的选项 → 选它；
3. 否则选 `kind` 以 `reject` 开头的选项；没有则回 `cancelled`。

- 选择顺序固定为 agent 提供的顺序，不按字符串排序。
- 每次决定写 transcript `kind:"permission"`，含 `tool`、`option_id`、`decision`（`allowed`/`denied`/`cancelled`）。
- 默认 `deny`，不做静默升级。
- 命名：本方案的 `permission.default/allow_tools/allow_option_kinds` 取代草案 `acp-queen-spec.html` 的 `permission_policy/allowed_tools`。

#### 3.10.7 失败文案与 stopReason

| 情况 | 写信人读到的内容 |
| --- | --- |
| initialize / spawn 失败 | `(Her reply failed: ACP agent couldn't start: <err>)` |
| 需要认证但未配置 | `(Her reply failed: ACP agent needs authentication: <methods>)` |
| 协议版本不匹配 | `(Her reply failed: ACP agent speaks protocol v<N>, Hive requires v1)` |
| `session/new` 失败 | `(Her reply failed: ACP session couldn't start: <err>)` |
| 超时 | `(Her reply failed: her turn ran out of time after <N> min)` |
| 协议/agent 报错 | `(Her reply failed: ACP agent ended with <error>)` |
| 配置里已没有她 | 不回答（日志告警），信留在收件箱（与 Claude 一致） |

**最终回复文本的选择（评审 M6）**：

- 取本回合所有 `agent_message_chunk` 按序拼接；若发生过 `tool_call`，优先取**最后一条 `tool_call` 之后**的文本；为空则按失败处理。
- 拼接结果写入 `done.text`，`DeliverReply` 用它；不要用事件流里的瞬时快照。

`stopReason` 映射：

| stopReason | 处理 |
| --- | --- |
| `end_turn` | 原文回给写信人 |
| `max_tokens` / `max_turn_requests` | 回原文，并追加 `(Her reply stopped early: <stopReason>)` |
| `refusal` | `(Her reply failed: the ACP agent refused: <最后文本或 stopReason>)` |
| `cancelled`（Hive 主动 cancel：超时/关闭） | 按 timeout/停止文案处理，不写成「agent cancelled」 |
| `cancelled`（agent 自己取消） | `(Her reply failed: her turn was cancelled)` |
| 未知值 | 回原文，日志告警 |

#### 3.10.8 配置优先级与顺序

- 重复 id：`runners` **优先于** legacy `claude_code`（新写法覆盖旧写法），告警一次。
- 跨 kind 顺序：`runners` 中的 kind 按 JSON 源顺序；kind 内条目按源顺序；legacy `claude_code` 追加在 `runners."claude-code"` 之后（若无该 kind 则新建）。
- 未知 kind：原始条目存入 `Config.UnknownRunners`，启动告警一次，不列出、不注册；保留以便未来版本读取。
- 全局 id 唯一：按上述确定性顺序先到先得，**不依赖 Go map 迭代顺序**。
- 实现约束：解析必须用 `orderedKeysAtPath` / `orderedObjectKeys` 保序（已有工具）。

#### 3.10.9 env 白名单

- 基础白名单与 Claude 的 `claudeEnvInherited` 相同（路径、locale、temp、代理、用户信息）。
- agent 专属变量只来自 `config.env`；不继承 Hive 的任何 provider key、`HIVE_CREDENTIAL_KEY`、token。
- **校验范围**：key 格式（`[A-Za-z_][A-Za-z0-9_]*`）与非字符串丢弃**只作用于 `runners` 新 kind**；legacy `claude_code` 保持现有 `envMap` 容错，避免改变 Claude 行为（评审 M11）。
- `config.env` 的值不得写入新 kind 的日志或 transcript；`String()` 按 Kind 分支：非 Claude kind 的 `Env` 整体脱敏，Claude legacy 保持现状（全局 Env 脱敏另立项）。
- 适配器自己的配置目录变量（如 `CODEX_HOME`）只能由适配器声明，不能靠继承。

#### 3.10.10 回放细节

- 文本合并：`agent_message_chunk` 在一个 **text group** 内缓冲；**每个 `tool_call` 开始前 flush 当前 group**，`done`/`error` 前 flush，每 8 KiB 强制 flush。这样「她说什么 → 调什么工具 → 她说什么」的顺序不会被跨工具合并打乱。`agent_thought_chunk` 同理合并为 `thinking`。
- 工具事件：`tool_call` 记开始，`tool_call_update` 记状态变化；`call_id` 配对调用与结果，最终状态落在 `tool_result` 行。
- **不做 prompt 级自动重试**（评审 B3）：ACP v1 无幂等键，无法区分「未执行」与「已执行但响应丢失」；重试会重复工具副作用（包括 `message_queen` 发信）。未确认的 prompt 按失败回合处理（失败文案 + 批次消费），与 Claude 不重试 turn 的语义一致。未来若需要重试，单独立 schema v2 并默认关闭。
- 历史重放：`session/load` / `session/resume` 期间的 `session/update` 不落 transcript（见 §3.10.4）。
- 孤儿会话：`session/new` 返回 id 但落盘失败时，尽力 `session/cancel`（v1 可能无 close）；记日志，不复用该 id。
- `interrupted`：启动时扫描 transcript；若某 `turn` 的最后事件不是 `done`/`error`，读取时标记 `interrupted`（不改写文件）。
- 标记：`context_reset` / `process_lost` / `mcp` 写入对应行 `flags`；dashboard 通过 `/api/agent-queens` 与 Entry `flags` 读取（§3.7）。
- 保留：v1 不自动轮转；由外部归档。

#### 3.10.11 其他约定

- API：ACP 的 `auth` 为 `"agent"`（agent 自管理）或 `""`；`model` 为 `null`（除非配置提供展示值）；`kind`/`capabilities` 始终返回。
- `cwd` 默认：`HIVE_HOME/agents/acp/<id>/workspace`。
- 运行时依赖：`claude-acp` / `codex-acp` / `hermes` 是用户安装的可执行程序，**不是 Go module 依赖**。CI 用假 ACP agent（Go 测试二进制，NDJSON JSON-RPC v1）；真实 agent 的 smoke 测试按环境变量开关。
- ref 解析：`IsConversationRef` 识别稳定前缀集合（`claude_code:`、`acp:`），不依赖当前配置；**审计/离线解析**在 kind 移除后仍可读，但 dashboard 转录仍要求 queen 在配置中（与 Claude 现状 `claude_code_queens.go:48-57` 一致，不额外承诺）。
- 威胁模型：ACP agent 是用户配置的**任意可执行程序**，不是 OS 沙箱；其可访问范围等于 Hive 进程权限。MCP token 作为 `session/new` 的 env 交给 agent，只对单会话 ref 有效；它绑定的是 **Hive 进程的 secret 与 ref**——Hive 重启后旧 token 失效（agent 进程退出本身不使其失效）。不得把 Hive 的其他密钥传给 agent。

---

## 4. 分阶段实施

> 每个 Phase 是一个可独立评审、独立回滚的 PR 序列。前一个 Phase 的验收未过，不进入下一个。

### Phase 0：基线固化（约 0.5 天）

**做什么**
- 跑全量测试并记录基线：
  - `go test ./internal/queenmail/... ./internal/claudecode/... ./internal/server/...`
  - 前端：`npm test -- claude-code-queen org-chart`
- 新增 golden 断言：把当前 Claude 的 argv、env 白名单结果、MCP JSON、六类失败文案、`mail.jsonl` 既有行格式固化成测试（防止 Phase 1 漂移）。

**验收**
- 基线全绿；golden 文件入库。
- 记录当前 `claude --version` 与一条真实回合的输入/输出（证据留档）。

**回滚**：不需要（只加测试）。

### Phase 1：接口泛化（约 1-2 天）

**改动文件**
1. `internal/queenmail/config.go`：`AgentQueen`（含 `ProtocolVersion` / `Permission` / `KindConfig`）；`Config.Agents` + `agentOrder` + `UnknownRunners`；legacy `claude_code` 解析归一；**按 kind 分派归一化**；`ClaudeQueens()` / `Claude(id)` 投影。
2. `internal/queenmail/claude_side.go` → `agent_side.go`：`AgentInboxes` / `AgentRunner`（加 `Running`）/ `Runtime` 注册表；`RuntimeFor` / `RuntimeForRef` / `Runtimes`。
3. `internal/queenmail/mail.go`：改完 §3.3 表中全部路由点（`deliver`、`DeliverReply`、`QueenOf`/`CauseOf`/`SendFromConversation`、`Correspondents`、`NameOf`、`notifyClaude`、`SetBaseURL`/`Close` 广播）；`New` 的归一化改为按 kind 分派；新增 **`AcquireTurn` / `ReleaseTurn`**（全局信号量）；保留 `claude`/`claudeRunner` 字段做兼容包装。
4. `internal/queenmail/ref.go`：kind → ref 前缀映射（`claude-code` → `claude_code:` 冻结；`acp` → `acp:`）；稳定前缀集合不依赖当前配置。
5. `internal/claudecode/claude_runner.go:96-103`：`NotifyAll` 走投影；实现 `Kind()` / `Running(ref)`；把自带的 `limit chan`（`:47,63-64,72,176-186`）改为 `mail.AcquireTurn/ReleaseTurn`，确保 Claude 与 ACP 共享全局上限。
6. `internal/claudecode/conversations.go`：`Find` / `CauseOf` / `TakePending` / `HasPending` / `SetCause` / `SetStarted` / `QueenOf` 等全部 ref 入口只接受 `claude_code:` 前缀。
7. `internal/server/adapters_qmail.go:107-127`：改用 `SetRuntime` 注册；保留部分注册能力。
8. `internal/cli/session_tools_queen_mail.go:56,103`：`Includes` / `Correspondents` 覆盖全部 agent。
9. `internal/server/routes_queens_mail.go:52`：`QueenOf` 走通用 runtime，不再只认 Claude。
10. 更新配置相关测试与 fixture（`internal/queenmail/mail_test.go`、`internal/claudecode/fixtures_test.go`）。

**验收**
- 现有测试全绿（尤其 `Test*Claude*` 全部）。
- 旧 `queen_mail.claude_code` 与新 `runners."claude-code"` 产出同一 `Config`（表驱动对比）。
- golden 断言零变化。
- `grep -rn "ClaudeCode" --include='*.go'` 的剩余项都是兼容包装。

**回滚**：单 PR revert，无存储/配置迁移。

### Phase 2：配置泛化（约 1 天）

**做什么**
- 新增 `runners` 解析、未知 kind 告警、跨 kind id 去重。
- 配置文档：`docs/claude-code-queen-runner.md` §1 增加新写法；`hive_docs/12-configuration-and-limits.md` 同步。
- 校验：`command` 字符串/列表、未知 `auth`、`timeout_minutes` 非正数、`env` 非字符串值、重复 id、`protocol_version`、`permission`。**新校验只作用于 `runners` 新 kind**；legacy `claude_code` 保持现有容错。

**验收**
- 表驱动配置测试覆盖上述边界，行为与现有容错口径一致。
- 旧配置零改动可启动（回归）。

**回滚**：单 PR revert（新键只是额外解析，不写回文件）。

### Phase 3：ACP v1 client + 第一个 ACP queen（约 5-7 天）

**为什么优先 ACP v1**
- 一次实现、多 agent 接入：Claude（`claude-acp`）、Codex（`codex-acp`）、Gemini（原生）、OpenCode / Hermes（原生）共用一套 client；
- MCP 注入在协议内（`session/new.mcpServers`），不用为每家写配置文件，也不为「无 MCP」的 provider 另案；
- 权限请求协议化（`session/request_permission`），无人值守策略统一；
- 版本已定 v1（见 §3.4），避免 v1/v2 混用。

**新增**
- `internal/acp/`：
  - `client.go`：JSON-RPC 2.0 over stdio，**NDJSON 分帧**（每条消息一行 `\n`；JSON 编码会转义文本内换行；用 `bufio.Reader` 循环按行组帧并设单行上限，不假设一次 `Read` 就是一条消息）；
  - `process.go`：**每会话一个进程**的生命周期（懒启动、idle 300s、崩溃检测、重启、`Close` 杀进程组）；
  - `scheduler.go`：每 queen FIFO pending-refs 队列 + `max_sessions` 名额调度与唤醒；
  - `session.go`：本地 `conversation id` ↔ `provider_session_id` 的映射；续会话按证据门结论（resume 条件化；否则 load > new）；续会话降级与重放不落盘（§3.10.4）；
  - `permission.go`：`session/request_permission` 策略（§3.10.6）；
  - `runner.go`：回合编排、超时/取消升级、`stopReason` 映射（§3.10.7）；
  - `conversations.go`：复用 `agentstore`；
  - `transcript.go`：`session/update` → `Entry` 归一 + 可回放落盘（§3.10.10）；
  - `entry.go`：`ACPMessage` / `ACPPermissionPolicy` 等配置解码。
- 方法面（v1）：
  1. `initialize {protocolVersion: 1, clientCapabilities, clientInfo}` → 校验 `agentCapabilities`；只声明真正实现的能力（`fs` 读写；不声明 `terminal` / `elicitation`）；**不调用 `authenticate`**（`session/new` 返回认证错误则 needs-auth 文案）；未知 agent→client 请求回 `-32601`；
  2. 首回合 `session/new {cwd, mcpServers: [{name:"hive", command:<os.Executable() 解析>, args:["queen-mail-mcp"], env:[{name,value}]}]}` → 写 `provider_session_id`、`started=true`；空地址发 `mcpServers: []`；
  3. `session/prompt {sessionId, prompt:[{type:"text", text:"<Hive 身份说明 + system_prompt>\n\n[Name(id)]: …"}]}`（§3.10.3，默认路径）；仅当证据门确认该 adapter 的 `session/new` 接受 `systemPrompt` 时才启用对应开关；
  4. `session/update*` 通知：`agent_message_chunk` → `text`；`tool_call` / `tool_call_update` → `tool`；`plan` 保留（是否 v1 待证据门核对）；`state` 属 v2，v1 不处理；
  5. 权限：`session/request_permission` → 策略（§3.10.6），回执 `selected` 或 `cancelled`；
  6. 续会话按**证据门结论**：resume 仅在「v1 声明且证据门通过」时先试；否则 `session/load {sessionId,cwd,mcpServers}` > `session/new`；`session/cancel` 用于超时/停止；重放期间的 update 不落 transcript。
- 首批接入：
  - **Hermes**（原生 `hermes acp`）作为第一个真实 ACP queen；
  - **Claude**（`claude-acp`）作为第二验证——**不替换**现有原生 Claude 适配器，仅证明同一 client 可接多 agent。
- 环境：每 queen 独立 `HIVE_HOME/agents/acp/<id>/config`；基础白名单同 Claude，`config.env` 显式追加，绝不传 Hive 密钥（§3.10.9）。
- 权限：默认 `deny`；按 `allow_tools` / `allow_option_kinds` 放行（§3.10.6）。

**证据门（Phase 3 开工前，M-D / M-F）**
- 对 Hermes 跑一次 `initialize`，记录 `protocolVersion`、`agentCapabilities`、`sessionCapabilities`（尤其 `resume` / `loadSession`）；确认 `session/resume` 是否可在 v1 握手下使用，并抓取 `session/load` / `session/resume` 的**实际参数 schema**（`sessionId`/`cwd`/`mcpServers`，以及草案提到的「quiet reconnect」是否适用）。若不能，v1 验收只保留 `load > new`，并回填 Q1。
- 抓取 `session/new` 的实际 schema，确认是否接受 `systemPrompt`；只有明确接受才打开该适配器开关，否则只用 prompt 前缀。
- 证据（原始握手 JSON）留档；未取证前不把 resume/systemPrompt 写进必过验收。

**验收（必须真实握手 + 真实回合，不能只用假 agent）**
- 邮件路由（评审 B1）：ACP→Hive、Hive→ACP、Claude→ACP、ACP→Claude 四条路径全部可达；不可达时写 `dropped` 审计。
- 会话身份：首封信即有 `acp:<queen>:<conversation id>` ref；`session/new` 后 `provider_session_id` 落盘；第二封信按**证据门确认的优先级**走通：resume 仅在「v1 握手声明且证据门通过」时作为必过项；否则 `load > new` 为必过项。
- 连续重启 3 次：续会话成功，`transcript` 行不重复（重放事件不落盘）。
- 续会话降级：`Resume=false` 或 load/resume 失败时新开会话、标 `context_reset`，不失败这封信。
- 身份注入：按 `meta.identity` 记录的方式（prompt 前缀或 `systemPrompt`）注入 Hive 身份说明；queen 能正确回信。
- `mcpServers` 注入生效：queen 真能调 `list_queens` / `message_queen`；`BaseURL` 为空时发 `[]` 并显示 `mcp=off`。
- 权限请求：白名单放行、非白名单拒绝、无 reject 选项回 `cancelled`；`allow_always` 未被自动选中。
- `stopReason`：`end_turn` / `max_tokens` / `refusal` / `cancelled` 映射符合 §3.10.7；Hive 主动 cancel 映射为 timeout/停止。
- 失败文案：七类可达（spawn / 认证 / 版本不匹配 / session 失败 / 超时 / agent 报错 / 配置移除）。
- 客户端方法：`fs` 唯一根 = `cwd`，拒绝 `..`/绝对越界与 symlink/hardlink 逃逸，v1 不支持 `additionalDirectories`；未知 agent→client 请求回 `-32601`；不声明 `terminal`/`elicitation`。
- 安全：env 白名单、token 只对会话有效、临时配置 0600 且回合后删除；agent 不是沙箱的威胁模型已写入文档。
- 并发：同会话串行、全局上限跨 kind 生效；一个会话超时只杀自己的进程，不影响其他会话；`Close` 后无子进程残留。
- 回放：`transcript` 按 `seq` 可重放；`interrupted` / `context_reset` / `process_lost` / `mcp` 通过 `flags` 可见。
- 证据：留一条真实 ACP 握手的请求/响应/`session/update`/最终文本/用量记录。

**风险**
- ACP 适配器质量参差 → 首接 Hermes 原生实现降低风险；`claude-acp` 只做第二验证。
- 帧解析错误会导致挂起 → NDJSON 按行组帧 + 单行上限 + 超时兜底；单测覆盖分帧边界（半行、超长行、连续消息）。
- 进程状态泄漏 → 每会话独立进程；idle 300s + 每 queen 最多 4 个；崩溃/超时后重启并重放会话映射；`Close` 幂等且无子进程残留。
- v1 生态迁移 → 只锁 v1，遇到 v2-only agent 明确拒绝，不混用。

**回滚**：移除 `internal/acp` 与注册即可；Claude 原生路径不受影响。

### Phase 4：API / 前端泛化（约 2 天）

**做什么**
- 后端：`/api/agent-queens` 与 transcript 路由；旧路由别名；响应加 `kind`/`capabilities`。
- 前端：`agentsApi`、`agent-queen` 页面、`AgentCard`、`/agent-queens/:kind/:queenId` 路由；旧路径保留。

**验收**
- 现有前端测试 `claude-code-queen.test.tsx`、`org-chart` 全绿。
- 新增多 kind 渲染测试；手动跑通两个 kind 的列表/会话/转录。
- 旧书签、旧 transcript 链接仍可用。

**回滚**：新路由是增量；删除新路由不影响旧路由。

### Phase 5：原生适配器（fallback）与收口（可选，约 2-3 天）

**做什么**
- 可选实现 `internal/codex/` 原生适配器，仅作为 `codex-acp` 不可用时的 fallback：需要沙箱细粒度、稳定流式事件、或版本锁定的场景。
- **原生 Claude 适配器永久保留为第一路径**，不迁移到 `claude-acp`；`claude-acp` 只作为独立的第二个 ACP queen（不同 id），用于验证 ACP client 的通用性。
- 收口：ACP 与原生 fallback 路径产出同一套统一事件与审计字段，dashboard 不需要感知差异。

**验收**
- 同一类事件/审计字段在 ACP 与原生 fallback 路径下可对齐（除 provider 原始字段）。
- **Claude 原生路径的行为与 Phase 0 基线逐字一致**（不变式）。
- Codex 的 ACP / 原生 fallback 切换只需改配置，不改代码。
- 原生 Codex 的失败文案可达；超时、并发、进程树用例通过。

**回滚**：删除 fallback 实现；ACP 路径不受影响。

### Phase 6：清理（约 1 天）

- 删除 Phase 1 的兼容包装（`SetClaudeInboxes` 等）与重复类型。
- 更新文档索引与 `STATUS.md` / `REMAINING_MODULES.md`（如适用）。
- 验收：`grep -rn "ClaudeCode" internal/` 只剩历史存储目录名与迁移注释。

---

## 5. 兼容与迁移

### 5.1 配置

```json
{
  "queen_mail": {
    "enabled": true,
    "runners": {
      "claude-code": {
        "queen_claude": {"name": "Claude", "api_key": "sk-ant-...", "permission_mode": "acceptEdits"}
      },
      "acp": {
        "queen_hermes": {
          "name": "Hermes",
          "command": ["hermes", "acp"],
          "protocol_version": 1,
          "max_sessions": 4,
          "idle_seconds": 300,
          "permission": {"default": "deny", "allow_tools": ["read_file"], "allow_option_kinds": ["allow_once"]}
        },
        "queen_claude_acp": {"name": "Claude (ACP)", "command": ["npx", "@agentclientprotocol/claude-agent-acp"], "protocol_version": 1}
      }
    },
    "claude_code": {
      "queen_legacy": {"name": "Legacy", "api_key": "sk-ant-..."}
    }
  }
}
```

- 两种写法可同时存在；重复 id 时 `runners` 覆盖 legacy `claude_code`，告警一次（§3.10.8）。
- 跨 kind 顺序按 JSON 源顺序；未知 kind 存入 `Config.UnknownRunners`，告警一次，不注册、不展示。
- ACP 的 `permission` 块见 §3.10.6；`max_sessions` / `idle_seconds` 见 §3.10.2。
- ACP 的 `auth` 为 `"agent"`（agent 自管理）；凭据通过 agent 自己的配置或 `env` 提供，Hive 不读取、不校验、**不调用 `authenticate`**。
- 示例中的 `npx @agentclientprotocol/claude-agent-acp` 是**用户自装**的运行时（需要 Node）；Hive 不引入 Node 依赖，Go module 也不新增依赖。

### 5.2 API

- 旧路由保留为 **legacy 投影**（`queens` 信封、旧字段、**无新字段**），至少保留一个大版本；不是「同一 handler alias」。
- 新路由 `/api/agent-queens` 才带 `kind` / `capabilities` / `flags`；新字段只增不改，删除字段单独评审。

### 5.3 存储 / 互操作

- Claude 的 `HIVE_HOME/claude_code/<id>/` 不变，Python 版仍可互读。
- 新 kind 使用独立目录，避免与旧数据混淆。
- ACP 的 `conversations.json` 以本地 `conversation id` 为 key，并新增 `provider_session_id` 字段（§3.10.1）；不与 Claude 的「key = provider session id」schema 混用。
- ACP 转录路径使用 `conversation id`，不使用 provider session id。
- 审计日志新增可选 **`runner`** 字段（provider kind 或 `hive`）；**不要复用 `kind`**（该字段已是信件类型 message/reply）。缺失表示旧数据/无 agent 信息，**不推断** `claude-code`。`runner` 只通过 `AppendAudit(letter, runner)` 写审计，不进 `Letter`/inbox/letters。Phase 0 用 golden 锁定既有 `mail.jsonl` 行的逐字节格式。

### 5.4 行为与文案

- **冻结契约**：现有 Claude Code queen 的全部对外行为（CLI、env、MCP、存储、API、文案、并发/超时、审计）属于冻结契约，只允许内部重构。
- Claude 六类失败文案逐字不变（Phase 0 golden 锁定）。
- 新 provider 使用自己的文案，**不套用 Claude 的**（否则排查时会误导）。
- 能力降级必须在日志与 dashboard 明示。

---

## 6. 测试计划

### 6.1 现有测试（必须全绿）

- `internal/claudecode/claude_runner_test.go`（回合、并发、超时、进程树、失败语义）
- `internal/claudecode/conversations_test.go`（会话、收件箱、续跑）
- `internal/queenmail/mail_test.go`、`store_test.go`、`config_test.go`
- `internal/server/...`（路由与 dashboard）
- `frontend/src/pages/claude-code-queen.test.tsx`
- `internal/claudecode/claude_runner_real_test.go`（真实 Claude 回合，按环境开关）

### 6.2 新增测试

| 层 | 测试 | 覆盖 |
| --- | --- | --- |
| 配置 | 表驱动 | `runners` / 旧 `claude_code` 归一；`runners` 覆盖重复 id；未知 kind；跨 kind 顺序；command 字符串/列表；非法 auth/timeout/env；新校验只作用于 `runners` |
| 邮件路由 | 端到端 | ACP→Hive、Hive→ACP、Claude→ACP、ACP→Claude；不可达写 `dropped` |
| 接口 | 注册表 | 多 runtime 路由到正确 queen；未注册 kind 的信件等待而非误投；`Close`/`SetBaseURL` 广播全部 runtime |
| 会话身份 | ACP 专项 | 首封信即有 `conversation id` ref；`session/new` 写 `provider_session_id`；续会话按证据门结论（resume 仅当 v1 声明且通过，否则 load > new）；失败降级且不失败信 |
| 进程 | ACP 专项 | 每会话一个进程；idle 300s / 每 queen 最多 4；崩溃检测与重启；超时 cancel → 宽限 → 杀进程树；`Close` 无子进程残留 |
| 调度 | ACP 专项 | 5 个会话、`max_sessions=4`：第 5 个在名额释放后自动开跑；回合进行中 `Notify` 不重复起 worker；同会话两封信串行；Close 后重启由磁盘 `<home>/inbox` 驱动 `PendingRefs` 重新入队（不依赖内存 pending） |
| 关闭 | 全局 | 名额被 Claude 占满时关闭 ACP、worker 阻塞在 `AcquireTurn` 时 Close：均有界返回、无子进程残留 |
| 并发 | 全局 | Claude + ACP 同时排队，总并发不超过 `max_parallel_turns`（共享 `AcquireTurn`） |
| 身份注入 | ACP 专项 | 默认 prompt 前缀；仅证据门确认后启用 `systemPrompt`；`meta.identity` 记录；`]:` 转义 |
| 权限 | ACP 专项 | 默认 deny；`allow_tools` / `allow_option_kinds`；无 reject 选项回 `cancelled`；`allow_always` 不自动选 |
| stopReason | ACP 专项 | `end_turn` / `max_tokens` / `refusal` / `cancelled` 的回复映射；最终文本取最后 tool_call 之后 |
| MCP 降级 | ACP 专项 | `BaseURL` 为空发 `mcpServers: []`，回合仍运行且状态可见 |
| 适配器 | 每 provider 一套 | 首轮/续轮、lost/taken、超时、失败文案、MCP 注入、env 白名单 |
| 存储 | 兼容 | 旧 `conversations.json` 可读；新 kind 目录隔离；kind 移除后旧 ref 仍可解析；conversation id 读取后重校验；`flags`/`flags_at` 可持久化 |
| 审计 | golden | 既有 `mail.jsonl` 行逐字节不变；七条路径断言 `runner` 值（Hive→Claude=`claude-code`、Claude→Hive=`claude-code`、Hive→Hive=`hive`、ACP→Hive=`acp`、Hive→ACP=`acp`、Claude→ACP=`claude-code`、ACP→Claude=`acp`）；`Flush` 重试后与首次 Send 一致（sender-first）；Claude letters/inbox 逐字节不变 |
| 回放 | `transcript` | 按 `seq` 重放；`tool_call`/`tool_result` 配对；截断标 `truncated`；`interrupted` 由路由派生；load 重放不落盘；连续重启 3 次不重复 |
| API | golden | legacy 路由：`queens` 信封 + 旧字段逐项不变、**无新字段**；`/api/agent-queens`：`agents` 信封 + `kind`/`capabilities`/`flags` |
| 前端 | 组件 | 两个 kind 的列表/会话/转录渲染；旧路由可用 |

### 6.3 验收矩阵（每接一个 provider 都要过）

| 能力 | 判定 |
| --- | --- |
| 首轮 / 续轮 | `conversation id` 与 `provider_session_id` 落盘；第二封信按**证据门确认的优先级**（resume 仅当 v1 声明且证据门通过，否则 load > new）；失败降级且不失败信；连续重启 3 次不重复 |
| 会话校正（仅 Claude） | 记录丢失/被占用时各重试一次；ACP 无对应错误，不适用 |
| 身份注入 | 按 `meta.identity` 的方式（prompt 前缀或 `systemPrompt`）注入 Hive 身份说明 + `system_prompt`；queen 能正确回信 |
| MCP | 能调 `list_queens` / `message_queen`；`BaseURL` 为空时发 `mcpServers: []` 并显示 `mcp=off`；或显式声明不可注入 |
| 失败语义 | spawn / 认证 / 版本不匹配 / session 失败 / 超时 / agent 报错 / 配置移除，七类可达 |
| stopReason | `end_turn` / `max_tokens` / `refusal` / `cancelled` 映射符合 §3.10.7 |
| 安全 | env 白名单；token 只对会话有效；临时配置 0600 且回合后删除 |
| 并发 | 同会话串行；全局上限生效；超时先 `session/cancel`，宽限后杀进程树；**Claude 保持 take→acquire，关闭批次行为不变**；Close 顺序 **drain → limiter → runner（Claude 优先）**，有界返回、唤醒等待名额的 worker、无子进程残留；`TestCloseDrainsQueuedLettersBeforeStoppingTheRunner` 保持不变 |
| 观测 | 统一事件可回放；ACP 历史严格按 `transcript` 行格式落盘；dashboard 转录归一（无转录返回空） |
| 回放 | 按 `seq` 重放能还原信件/输出/工具/权限/结束原因；重启后历史不丢；不依赖 agent 在线 |
| 证据 | 一条真实回合的落盘记录（请求/事件/最终文本/用量） |

### 6.4 证据要求

- 每个 provider 的完成判定**只认运行结果**：真实二进制、真实回合、落盘记录。
- 独立检查者按 §6.3 逐项跑，默认不通过；实现者自评不算证据。
- 假 CLI 只用于确定性单测（参数/事件映射），不能替代真实回合验收。

---

## 7. 风险与开放问题

### 7.1 风险

| 风险 | 概率 | 影响 | 缓解 |
| --- | --- | --- | --- |
| 原生 Codex（fallback）JSONL schema 版本漂移 | 中 | 中 | 启动记录 `codex --version`；未知事件降级为最终文本 |
| ACP 适配器质量参差（`claude-acp` / `codex-acp` / `pi-acp`） | 中 | 中 | 首接 Hermes 原生 ACP；每个适配器按 §6.3 独立验收，不合格不进生产 |
| ACP 版本漂移（v1/v2 混用） | 中 | 高 | **已定 v1**；配置写 `protocol_version: 1`；握手不匹配即失败，不静默混用 |
| pi 无 MCP（只能收信不能回信） | 高 | 中 | 显式 `MCPInjection=false` + dashboard 提示；或先做 pi 扩展 |
| Windows 进程树语义差异 | 中 | 中 | 沿用现有 `PLAT-*` 口径；超时用例在 CI 上标记 |
| 环境变量泄漏 | 低 | 高 | 每 kind 白名单 + `TestHerRunsGetNoneOfHivesSecrets` 扩展 |
| 抽象过度（为不存在的需求写接口） | 中 | 中 | 第二个实现出现前不建 `agentruntime` 包；Phase 1 只做接口改名 |
| 依赖审批 | 低 | 中 | 全部用标准库；新增依赖单独提批准 |

### 7.2 决策（全部关闭）

| 编号 | 问题 | 决策（2026-12-04） |
| --- | --- | --- |
| Q1 | ACP 锁 v1 还是 v2？ | **已定：v1**。只实现 v1 的 prompt 语义；`session/resume` 仅在 v1 握手显式声明时使用，证据门未过前不写入 v1 必过验收；v2-only agent 明确拒绝 |
| Q2 | 新 kind 的存储根：`agents/` 还是 `runners/`？ | **已定：`agents/`**（与“外部 agent”语义一致）；Claude 保持 `claude_code/`，保证 Python 互读 |
| Q3 | 未注册 kind 是否在 dashboard 展示为 `unavailable`？ | **已定：不展示**，只告警；避免用户以为“配了就能用” |
| Q4 | 第二个 provider 选 Codex 还是直接 ACP？ | **已定：ACP v1 优先**（Phase 3）；原生 Codex 降为 fallback（Phase 5，可选）；**Claude 原生适配器不迁移** |
| Q5 | queen id 是否允许跨 kind 重复？ | **已定：不允许**；按确定性源顺序先到先得，`runners` 优先于 legacy，告警 |
| Q6 | 是否把 `kind` 做成 per-queen 的 `command` 覆盖（shim 兼容）？ | **已定：分离**；`kind` 只决定适配器，`command` 保留 shim 能力 |
| Q7 | ACP 转录是否持久化？ | **已定：持久化并支持回放**；`transcript/<conversation id>.jsonl`，行格式 v1 冻结，按 `seq` 重放 |
| Q8 | 不安全的 session id 如何处理？ | **已定（随 §3.10.1 修订）**：路径安全约束只针对 Hive mint 的 `conversation id`；provider session id 是不透明串，不校验、不进路径与 ref |
| Q9 | ACP 进程模型？ | **已定（评审 M4）**：每会话一个进程，idle 300s、每 queen 最多 4；不用每 queen 长驻 |
| Q10 | 审计里的 provider 字段叫什么？ | **已定（评审 B2）**：新增 `runner`；`kind` 保持为信件类型 |
| Q11 | prompt 失败是否自动重试？ | **已定（评审 B3）**：不自动重试；未确认按失败回合处理，避免重复工具副作用 |

---

## 8. 工作量粗估

| Phase | 内容 | 人日 |
| --- | --- | --- |
| 0 | 基线（含 golden / 审计格式） | 0.5 |
| 1 | 接口泛化 + Mail 路由点改造 | 2-3 |
| 2 | 配置泛化 | 1 |
| 3 | ACP v1 client + 运行时模型 + 第一个 ACP queen（真实握手） | 7-9 |
| 4 | API / 前端 | 2 |
| 5 | 原生适配器（fallback，可选） | 2-3 |
| 6 | 清理 | 1 |
| **合计** | 不含原生 fallback | **13.5-16.5** |
| | 含原生 fallback | **15.5-19.5** |

估算不含评审与返工；真实回合调试通常占 ACP 阶段的一半。

---

## 9. 文件清单

### 新增

| 文件 | 作用 |
| --- | --- |
| `internal/queenmail/agent_side.go` | `AgentInboxes` / `AgentRunner` / `Runtime` 注册表 |
| `internal/queenmail/limiter.go` | 进程级全局回合信号量（`AcquireTurn`/`ReleaseTurn`/`CloseLimiter`，closed 后 release 安全 no-op），所有 runtime 共用 |
| `internal/agentstore/store.go` | 通用 conversations + inbox 存储（从 `claudecode` 抽出） |
| `internal/acp/client.go` | ACP v1 JSON-RPC client（stdio 帧解析、握手、请求/通知） |
| `internal/acp/process.go` | 每会话一个进程：懒启动、idle/上限、崩溃检测、重启、`Close` 杀进程组 |
| `internal/acp/runner.go` | 每 queen FIFO pending-refs 队列 + `max_sessions` 调度/唤醒 |
| `internal/acp/session.go` | 本地 `conversation id` ↔ `provider_session_id`；`session/new` / `session/load`；续会话降级 |
| `internal/acp/permission.go` | `session/request_permission` 策略与决定记录 |
| `internal/acp/runner.go` | ACP 回合编排、超时/取消升级、`stopReason` 映射 |
| `internal/acp/conversations.go` | ACP 会话记录（复用 `agentstore`） |
| `internal/acp/transcript.go` | `session/update` → 统一 `Entry`；只追加写入可回放 `transcript/<conversation id>.jsonl`（v1 行格式） |
| `internal/queenmail/config.go` | ACP queen 配置解码（`command` / `protocol_version` / `permission` / `max_sessions` / `idle_seconds`），含默认值 |
| `internal/codex/*`（可选，Phase 5） | 原生 Codex fallback 适配器 |
| `internal/server/routes_agent_queens.go` | `/api/agent-queens` 路由 |
| `internal/server/routesagents/routes_agents.go` | 多 kind dashboard 视图 |
| `frontend/src/api/agent-queens.ts` | 通用前端 API |
| `frontend/src/pages/agent-queen.tsx` | 通用页面 |
| `docs/agent-runner-implementation-plan.md` | 本文 |

### 修改

| 文件 | 改动 |
| --- | --- |
| `internal/queenmail/config.go` | `AgentQueen` / `Config.Agents` / `UnknownRunners` / legacy 归一 / 按 kind 分派 |
| `internal/queenmail/mail.go` | `SetRuntime` / `RuntimeFor` / `RuntimeForRef` / `Runtimes`；改完 §3.3 的全部路由点 |
| `internal/queenmail/ref.go` | kind → ref 前缀映射（`claude_code:` 冻结，新增 `acp:`）；稳定前缀集合 |
| `internal/queenmail/store.go` | `AppendAudit(letter, runner)` 签名；`auditRecord.runner`；`store_test.go` 同步 |
| `internal/claudecode/claude_runner.go` | 实现 `Kind()` / `Running(ref)`；`NotifyAll` 走投影；把 `limit` channel 改为 `mail.AcquireTurn/ReleaseTurn` |
| `internal/claudecode/conversations.go` | 改用 `agentstore`；`Find`/`CauseOf`/`TakePending`/`HasPending`/`SetCause`/`SetStarted`/`QueenOf` 等全部 ref 入口只认 `claude_code:` |
| `internal/cli/session_tools_queen_mail.go` | `Includes` / `Correspondents` 覆盖全部 agent |
| `internal/server/routes_queens_mail.go` | `QueenOf` 走通用 runtime |
| `internal/server/adapters_qmail.go` | 用 `SetRuntime` 接线；保留部分注册 |
| `internal/server/claude_code_queens.go` | 视图加 `kind`/`capabilities` |
| `internal/server/routes_queens_claude_code.go` | 保留为别名 |
| `internal/server/app.go` | 注册新路由 |
| `internal/cli/loader_queen_mail.go` | 多 runtime 构造 |
| `frontend/src/App.tsx` | 新增 `/agent-queens/:kind/:queenId` |
| `frontend/src/pages/org-chart.tsx` | `ClaudeCodeCard` → `AgentCard` |
| `frontend/src/i18n/*` | kind 名称与降级提示 |

---

## 附录 A：与现有文档的关系

| 文档 | 关系 |
| --- | --- |
| `docs/agent-runner-protocol.html` | 协议与能力矩阵的上位草案；本文是其落地计划 |
| `docs/acp-queen-spec.html` | ACP 路线的需求说明；对应本文 Phase 3（v1 已定） |
| `docs/claude-code-queen-runner.md` | 现有 Claude 适配器的事实源；Phase 0/1 的回归基线 |
| `docs/fake-claude-queen-contract.html` | 现有 `command` shim 的对外契约；本文保留该扩展口 |
| `docs/claude-code-queen-model.html` | 外部 queen 的关系边界；本文非目标引用 |

## 附录 B：一句话版本

> **现有 Claude Code queen 特性保持不变（最高优先级不变式）。** 在这个前提下，把 `queenmail` 的两个 Claude 接口改名泛化，配置从 `claude_code` 扩成 `runners.<kind>`，Claude 适配器原样实现第一个 kind；第二个实现走 **ACP v1**（Hermes 原生、`claude-acp` 验证），原生 Codex 仅作 fallback。旧配置、旧 API、旧存储、旧文案全部兼容。

## 附录 C：独立评审修复记录（2026-12-04）

独立评审结论：**不通过（4 blocker / 11 major / 10 minor）**。以下为修复落点。

### Blocker

| 编号 | 问题 | 修复落点 |
| --- | --- | --- |
| B1 | ACP queen 无法真正参与 queen mail（发信/回信/list_queens 全断） | §3.3 路由点表 + Phase 1 文件清单；`RuntimeFor`/`RuntimeForRef` 分发 |
| B2 | 审计新增 `kind` 与现有信件类型冲突 | 改用 `runner` 字段；§3.9.3、§5.3；Phase 0 锁 golden |
| B3 | prompt 重试幂等不可实现、`retry` 不在 schema | 删除自动重试；§3.10.10 明确按失败回合处理 |
| B4 | `session/load` 缺参数、历史重放重复落盘 | §3.10.4：带 `{sessionId,cwd,mcpServers}`；重放不落盘；3 次重启验收 |

### Major

| 编号 | 问题 | 修复落点 |
| --- | --- | --- |
| M1 | 权限规则可选到 `allow_always` | §3.10.6：只在 `allow_option_kinds` 内选，默认仅 `allow_once` |
| M2 | 配置模型缺 ACP 字段；Claude 归一化污染 ACP | §3.2：加 `ProtocolVersion`/`Permission`/`KindConfig`；按 kind 分派归一化 |
| M3 | 多 runtime 生命周期未接线 | §3.3：`Runtimes()`、广播 `NotifyAll`/`Close`、`Running(ref)` |
| M4 | 超时杀共享进程连带兄弟会话 | §3.10.2：改为**每会话一个进程** + idle/上限 |
| M5 | 客户端方法面缺失 | §3.9.4 + Phase 3：`authenticate`、workspace 内 `fs`、不声明 terminal/elicitation、未知回 `-32601` |
| M6 | 最终回复文本选择未定义 | §3.10.7：最后 `tool_call` 之后的文本优先 |
| M7 | 降级/异常标记无 API 契约 | §3.7 + transcript `flags` |
| M8 | 忽略 `session/resume` | §3.10.1/§3.10.4/§3.9.4：resume > load > new（第三轮已改为证据门条件化，见附录 E M-1） |
| M9 | 「v1 无 system prompt」未验证 | §3.10.3：默认 prompt 前缀；仅证据门确认 schema 后按 adapter 开关启用 `systemPrompt`；记录 `meta.identity` |
| M10 | MCP 命令硬编码 "hive" | §3.9.4/§3.10.5：复用 `os.Executable()` 解析；失败降级 `mcp=off` |
| M11 | env 校验会改变 legacy Claude 行为 | §3.10.9/Phase 2：新校验只作用于 `runners`；Claude 保持原样 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | 统一为七类失败文案并引用 §3.10.7 |
| 2 | inbox 路径统一为 `<home>/inbox.jsonl` + `inbox/<id>.json` |
| 3 | `conversations.json` 按 kind 区分 schema |
| 4 | §3.2 删除「Q3 开放」表述；补 `UnknownRunners` |
| 5 | 兼容包装保留两个字段，不做半量 `SetRuntime` |
| 6 | `Capabilities.AuthModes` 加 `agent` |
| 7 | `process_lost` 写入 `flags`，仅用于可见性/诊断；续会话只看 `started && provider_session_id` |
| 8 | 空地址发 `mcpServers: []` 而非省略 |
| 9 | transcript 增加 `option_id` / `decision` |
| 10 | 旧 ref 可读范围收窄为审计/离线解析 |
| 11 | 读 `conversations.json` 后、拼路径前重校验 conversation id |
| 12 | 每 queen `max_sessions=4`、`idle_seconds=300` |
| 13 | 握手独立超时（initialize 15s / session 30s） |
| 14 | `max_parallel_turns` 改为 Mail 级全局信号量 |
| 15 | 声明本方案 permission 键名取代草案 `permission_policy` |
| 16 | 补威胁模型（agent 不是沙箱；token 经 env 交给 agent） |

### 验证边界（未验证项）

- `agentclientprotocol.com` 不可达：ACP 细节以仓库草案 `acp-client-design.html` / `acp-queen-spec.html` / `agent-runner-protocol.html` 为准；在线条款标注「未验证」。
- Python 源码不在本 worktree：Python 互读未做代码验证，仅按文档声明。
- Hermes / `claude-acp` 的实际 `agentCapabilities`（尤其 `resume` / `loadSession` / `systemPrompt`）需在 Phase 3 抓取并回填本文。

## 附录 D：第二轮独立复审修复记录（2026-12-04）

第二轮结论：**不通过（0 blocker / 6 major / 10 minor）**；B1-B4 已确认关闭。以下为剩余项的修复落点。

### Major

| 编号 | 问题 | 修复落点 |
| --- | --- | --- |
| M-A | 全局并发上限只有文字，无接口/文件落点 | §3.3 `AcquireTurn`/`ReleaseTurn`；Phase 1 改 `claude_runner.go` 的 per-runner channel；新增 `internal/queenmail/limiter.go` |
| M-B | `max_sessions` 无 FIFO/唤醒契约；字段缺失 | §3.10.2 每 queen FIFO pending-refs + 主动唤醒；`AgentQueen` 加 `MaxSessions`/`IdleSeconds`；新增 `internal/acp/runner.go` 中的调度段（落地时未单独建文件） |
| M-C | 旧 API「同一 handler 别名」与旧信封冲突；flags 产出层矛盾 | §3.7 改为**两个投影**（legacy `queens` 信封 + 旧字段；新 `agents` 信封 + 新字段）；flags 明确派生/持久化 |
| M-D | `session/resume` 版本归属未定论却写入验收 | §3.4/§3.9.4/Phase 3 证据门：仅在 v1 握手声明时使用；未证实则 load > new；Q1 同步 |
| M-E | `authenticate` 三处表述冲突、不可执行 | 定为 **Hive 不调用 authenticate**；需要认证返回 needs-auth 文案；§3.9.4/§3.9.5/§5.1/Phase 3 统一 |
| M-F | `systemPrompt` 能力探测无机制 | §3.10.3：v1 默认只走 prompt 前缀；仅证据门确认 schema 后按 adapter 开关启用；不盲发未知字段 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | `runner` 只走 `AppendAudit(letter, runner)`，不进 `Letter`/inbox/letters；五种路径 golden（第三轮 BL-1 进一步收紧） |
| 2 | `AgentQueen` 加 `MaxSessions/IdleSeconds`；`KindConfig` 明确为原始 entry；decoder 必须设 `Kind` |
| 3 | §6.3 MCP 行改为发 `mcpServers: []` |
| 4 | Phase 3 方法面删除 v2 `state`；`plan` 待证据门核对 |
| 5 | 附录 C minor 7 改为「仅用于可见性/诊断」 |
| 6 | `interrupted` 由路由派生；`context_reset/process_lost` 持久化到 `conversations.json` |
| 7 | `Config.Includes` 保留 Claude 不受 `queens` 限制，并扩展到所有 agent |
| 8 | `deliver` 对 `UnknownRunners` id 明确报错；`DeliverReply` 失败写 `dropped: unreachable` |
| 9 | Store 守卫覆盖 `SetCause`/`SetStarted`/`QueenOf` 等全部 ref 入口 |
| 10 | `allow_tools` 精确匹配；conversation 用 `flags` 对象；`String()` 脱敏 `KindConfig`；修正 token 失效表述；注明 npx 为用户自装；修正「信件等待」笔误；会话校正限定 Claude |

## 附录 E：第三轮独立复审修复记录（2026-12-04）

第三轮结论：**不通过（1 blocker / 3 major / 10 minor）**；M-A、M-B、M-C、M-E、M-F 已确认关闭。以下为剩余项修复。

### Blocker

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| BL-1 | `Letter.Runner` 落盘会改 Claude inbox/letters 字节，且「缺失=claude-code」会误标 Hive-only hop | §3.9.3：`runner` **只走** `AppendAudit(letter, runner)`，`Letter`/inbox/letters JSON 不变；Hive-only hop 用 `"hive"`；缺失解释为旧数据/未知，不推断；五种路径 golden |

### Major

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| M-1 | 证据门与 Phase 3 必过验收互相矛盾（resume） | Phase 3/§6.3 验收改为「按证据门确认的优先级；resume 仅在 v1 声明且证据门通过时必过，否则 load > new」；§3.10.1/§3.10.4 同步 |
| M-2 | 调度器只对队列去重，未对运行中 ref 去重 | §3.10.2：维护 `pending` + `running` 两个集合，`Notify` 对二者去重；worker 结束前查 `HasPending(ref)`；同 ref 永远单 worker；补两条测试 |
| M-3 | `Runtimes()` 未定义兼容字段，广播可能漏 Claude | §3.3：`Runtimes()` = 注册表 + 由 `claude`/`claudeRunner` 合成的 Claude Runtime；`SetBaseURL`/`Close` 用同一列表；Phase 1 加 legacy-only 回归测试 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | `AcquireTurn` 移到 `TakePending` 之前；取名额失败/关闭时不取信；补「名额耗尽时关闭」测试 |
| 2 | ACP 归一化与 `entry.go` 显式补 `MaxSessions=4` / `IdleSeconds=300` 默认值 |
| 3 | 同步 Phase 1 与 §9 的文件清单（`claude_runner` 的 limit、Store 全部 ref 入口） |
| 4 | 删除 `replay:true` 备选；重放不写主 transcript，确需保留写 sidecar `replay/<conversation id>.jsonl` |
| 5 | `/api/agent-queens` 的 agent 对象不带 `flags`；flags 只在 conversation/Entry 级 |
| 6 | 身份注入验收统一为「按 `meta.identity` 的方式（prefix/systemPrompt）」 |
| 7 | needs-auth 判据定为「`session/new` 返回认证错误」；`authMethods` 非空本身不拒绝 |
| 8 | `fs` 根集：唯一根 = `cwd`，拒绝越界与 symlink/hardlink 逃逸；v1 不支持 `additionalDirectories` |
| 9 | 证据门一并抓取 `session/load`/`session/resume` 的实际参数 schema（含 quiet reconnect 说法） |
| 10 | 非 Claude kind 的 `Env` 也脱敏；Claude legacy 保持现状 |

## 附录 F：第四轮独立复审修复记录（2026-12-04）

第四轮结论：**不通过（2 blocker / 1 major / 8 minor）**。以下为修复落点。

### Blocker

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| BL-A | `runner` 取值规则不覆盖反向路径；漏了 `Flush` 调用点，五种路径 golden 写不出 | §3.9.3 定义统一 `runnerOf(letter)`：`From` agent → 其 kind；否则 `To` agent → 其 kind；否则 `hive`。5 个 `AppendAudit` 调用点全部列出（Send / DeliverReply 两分支 / Flush / logDropped）；`Store.AppendAudit` 与 `store_test.go:67` 同步；§9 加 `store.go`；golden 断言五条期望值 |
| BL-B | `RuntimeFor`/`RuntimeForRef` 未合成 Claude 兼容 Runtime，既有 Claude 投递与测试会断 | §3.3：三个查找方法都纳入兼容合成；注册表优先、兼容字段兜底、同时存在去重；半注册 nil 守卫；Phase 1 加 legacy-only `mail.Send` 回归 |

### Major

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| M-A | worker 结束 `HasPending` 与 `Notify` 非同一临界区，存在丢唤醒 | §3.10.2：所有状态转换（Notify 入队/去重、HasPending、移出 running、释放名额、唤醒）在**同一 scheduler mutex** 内完成；或 running ref 保留 `new_letter` 标志；补「最后一封恰在 worker 结束时到达」测试 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | §6.3 身份注入改为「按 `meta.identity`（prefix/systemPrompt）」 |
| 2 | §3.10.9 与 §3.2 统一：`String()` 按 Kind 分支，非 Claude `Env` 脱敏 |
| 3 | §9 `entry.go` 补 `max_sessions`/`idle_seconds`；§9 修改表补 `store.go` |
| 4 | sidecar 定义路径 `agents/acp/<id>/replay/<conversation id>.jsonl`、行格式、默认关闭、无 token/env、保留策略；进 §3.9.3 存储表 |
| 5 | Phase 3 步骤 6 与 `session.go` 改为「按证据门结论」 |
| 6 | 取得名额顺序限定 **ACP**；Claude 保持 take→acquire 不变（零行为变化） |
| 7 | `Runtimes()`/`RuntimeFor` 半注册 nil 守卫与去重（§3.3） |
| 8 | §6.3 fs 验收对齐 §3.9.4（唯一根 cwd、拒绝 symlink/..、无 additionalDirectories） |
| 9 | `Flush` 的 runner 取值按 `runnerOf`；目标被移除时按 From 判定，From 也是 Hive → `hive` |
| 10 | §6.2 审计 golden 断言五条路径的 runner 值 |

## 附录 G：第五轮独立复审修复记录（2026-12-04）

第五轮结论：**不通过（1 blocker / 2 major / 6 minor）**。以下为修复落点。

### Blocker

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| BL-B | 合成条件要求 `Runner` 非 nil，Inboxes-only 的既有 Claude 投递会断 | §3.3 按方法拆分：`RuntimeFor`/`RuntimeForRef` 只要 `Inboxes` 非 nil 就合成（Runner 可 nil）；`Runtimes()` 只要 `Runner` 非 nil 就合成；按 Kind 合并两半、registry 优先、去重；Phase 1 两条回归（Inboxes-only 投递；Inboxes+Runner 投递+唤醒） |

### Major

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| M-1 | `Close` 未纳入 scheduler mutex/`closed`，可能与 Notify 竞态或死锁 | §3.10.2：scheduler 同锁持有 `closed`；Notify/启动/唤醒锁内检查；Close 锁内置 closed、清空 pending、快照 running，释放锁后 cancel/kill/wait；锁序 scheduler→process map→Mail；补两条测试 |
| M-2 | sidecar「原始帧」与「不含 token/env」冲突（`mcpServers[].env` 含 token） | §3.9.3/§3.10.4：sidecar 写**脱敏后**的帧，`params.mcpServers[].env` 值替换为 `«redacted»`，token/`_meta` 敏感键过滤；补「文件中无 token」测试 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | §9 修改表补 `internal/queenmail/store.go`（`AppendAudit` 签名） |
| 2 | §3.9.3 审计字段枚举补 `runner` |
| 3 | 删除重复的「目标被移除」判定，统一调用 `runnerOf` |
| 4 | `runnerOf` 明确 sender-first；golden 补 Claude→ACP / ACP→Claude 两条期望值 |
| 5 | §3.6 ACP 存储表补可选 `replay/` |
| 6 | §6.2 审计 golden 补 `Flush` 路径（与首次 Send 一致） |
| 7 | §6.3 并发验收明确 Claude 保持 take→acquire、关闭批次行为不变 |
| 8 | `Runtimes()` 合并规则：按 Kind 合并 registry 与兼容字段，registry 优先、缺失的一半用兼容补 |

## 附录 H：第六轮独立复审修复记录（2026-12-04）

第六轮结论：**不通过（0 blocker / 1 major / 5 minor）**。以下为修复落点。

### Major

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| M-A' | `Close` 的 `closed` 不能解除阻塞在 `AcquireTurn` 的 worker；runner 关闭顺序未定，可能挂到回合超时或死锁 | §3.10.2：Close 先取消 worker ctx（`AcquireTurn` 响应 ctx/limiter closed），再锁内置 closed/清 pending/快照 running，释放锁后 cancel/kill/**有界等待 ≤5s**；`AcquireTurn`/`ReleaseTurn` 绝不在 scheduler mutex 内；`Mail.Close` 先关全局 limiter 唤醒等待者，再按 Claude 优先关闭 runner，最后 drain；补两条测试 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | sidecar 脱敏改为**递归 denylist**：`env`/`headers`/`authorization`/`token`/`apiKey`/`_meta`；补含 `headers` 的帧测试 |
| 2 | sidecar 明确为**内部诊断用、无配置入口**（不提供 `replay_frames`） |
| 3 | Close 清空 pending 不丢信：信件仍在 `<home>/inbox`，重启后 `NotifyAll`/`PendingRefs` 重新入队；补重启恢复测试 |
| 4 | sidecar schema 定义 `direction` 取 `in` / `out`（out=client→agent，in=agent→client），`method` 含双向请求与通知 |
| 5 | 合并规则补「两半都不存在：`RuntimeFor` 返回 false、`Runtimes()` 跳过」 |

## 附录 I：第七轮独立复审修复记录（2026-12-04）

第七轮结论：**不通过（1 blocker / 1 major / 5 minor）**。以下为修复落点。

### Blocker

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| BL-1 | `Mail.Close` 顺序（limiter→runners→drain）反转了现有「drain 先于停 runner」，会打红 `TestCloseDrainsQueuedLettersBeforeStoppingTheRunner` | §3.3/§3.10.2 改为 **有界 drain（`DrainGrace` 2s，limiter 仍 open）→ 关闭 limiter → 关闭 runner（Claude 优先）→ 有界等待**；第二次 Close 不重复投递；现有测试不改 |

### Major

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| M-1 | limiter 关闭后的 `ReleaseTurn`/Claude `AcquireTurn` 错误路径未定义，可能 panic 或丢批次 | §3.3：limiter 用 mutex/cond 或带 `closed` 的 permit 池，不用 `close(ch)`；`AcquireTurn` closed → `ErrMailClosed`，ctx 取消 → `ctx.Err()`；`ReleaseTurn` closed 后安全 no-op；`CloseLimiter()` 唤醒等待者；Claude `runBatch` 对 Acquire error 与现有 stopped 路径一致（不运行、不重复投递、记录）；补运行中 release 与持批次阻塞两条测试 |

### Minor

| # | 修复 |
| --- | --- |
| 1 | sidecar denylist key 大小写不敏感（EqualFold）+ 递归 map/array；测试含 `Headers: {Authorization: ...}` 与大写键 |
| 2 | 5s 有界等待到期仍未退出 → 再 SIGKILL 并最多等 1s；仍残留则记录 PID/错误，验收判失败 |
| 3 | 有界 drain 明确复用 `DrainGrace` 2s；第二次 Close 不重复投递 |
| 4 | §3.3 接口与 §9 `limiter.go` 补 `CloseLimiter()` |
| 5 | §6.2 调度测试明确重启由磁盘 `<home>/inbox` 驱动，不依赖内存 pending |

## 附录 J：第八轮独立复审结论（通过）

**结论：通过（0 blocker / 0 major / 5 minor）。** 审阅确认 BL-1 与 M-1 已按原样落实，未发现新的 blocker/major；可以进入 Phase 0/1。

复审同时给出 5 条实现前收紧建议，已按建议落文档（不改变通过结论）：

| # | 收紧项 | 落点 |
| --- | --- | --- |
| 1 | sidecar denylist 覆盖命名变体：key 小写、去掉 `_`/`-` 后匹配；补 `access_token`/`X-Api-Key` 测试 | §3.9.3、§3.10.4 |
| 2 | limiter 命名统一为 `CloseLimiter()`，明确幂等（第二次 Close 不重复广播、不 panic） | §3.3 |
| 3 | 关闭窗口内并发 `Send`/`Notify` 的批次语义：Claude take→acquire 拿到 `ErrMailClosed` 后按 stopped 语义丢弃，不重排/不误回复/不重复投递；补测试 | §3.3 |
| 4 | `Mail.Close` 的 drainErr 最终返回；5s+SIGKILL 后仍残留 → 返回 error，验收失败 | §3.3 |
| 5 | 各 runner **并行**关闭，各自 ≤5s + SIGKILL 1s（总上限约 6s），不是 N×5s 串行 | §3.3 |

### 复审验证边界（沿用）

- `agentclientprotocol.com` 不可达：ACP 细节以仓库草案为准，在线条款标注「未验证」。
- Python 源码不在本 worktree：Python 互读未做代码验证。
- Hermes / `claude-acp` 的实际 `agentCapabilities`（resume/loadSession/systemPrompt）需在 Phase 3 证据门抓取并回填。

### 下一步

进入 Phase 0（基线 + golden），然后 Phase 1（接口泛化 + Mail 路由点改造，Claude 零行为变化）。

## 附录 K：Phase 3 证据门与真实回合（2026-12-04）

### 环境

- `hermes acp`：`hermes-agent 0.21.5`（本机 `/Users/mac/.local/bin/hermes`）。
- 在线 `agentclientprotocol.com` 仍不可达；以下证据来自真实握手与仓库草案对照。

### `initialize` 结果（原始响应摘录）

```json
{"protocolVersion":1,
 "agentCapabilities":{
   "loadSession":true,
   "promptCapabilities":{"image":true},
   "sessionCapabilities":{"fork":{},"list":{},"resume":{}}},
 "agentInfo":{"name":"hermes-agent","version":"0.21.5"},
 "authMethods":[{"id":"custom",...},{"id":"hermes-setup",...}]}
```

结论：

- Hermes 在 **v1** 握手内声明 `sessionCapabilities.resume`，因此 `session/resume` 可按 §3.10.4 的优先级使用；不再仅依赖 `loadSession`。
- `resume`/`fork`/`list` 的值是**对象**（`{}`），不是布尔；实现已改为 raw + presence 判定（`HasResume()`），否则会把合法 Hermes 响应解析失败。
- `systemPrompt` 未探测；当前实现默认走 prompt 前缀（§3.10.3），真实回合验证了该路径可用。

### 真实回合

- 配置：`runners.acp.queen_acp = {command:["hermes","acp"], timeout_minutes:3}`，`BaseURL` 为空（不注入 MCP）。
- 流程：信件 → `session/new` → `session/prompt` → `session/update(agent_message_chunk)` → `stopReason:end_turn` → 回信。
- 结果：**通过**，Hermes 回复 `"pong."`，耗时约 21s；transcript 记录 letter/text/done，回信到达 Hive 会话。
- 测试：`HIVE_ACP_REAL=1 go test ./internal/acp -run TestHermesRealTurn -v`（opt-in，不在默认 CI 跑）。

### 真实 MCP 工具调用（2026-12-05 补充）

- 启动本地 queen-mail HTTP surface（httptest），`session/new.mcpServers` 指向构建出的 `hive` 二进制。
- Hermes 调用 `list_queens` → HTTP `GET /api/queen-mail/queens` 命中 → 回复「One queen: queen_ava (Ava…)」。
- 测试：`HIVE_ACP_REAL=1 go test ./internal/acp -run TestHermesCallsListQueensOverMCP`（32s）。
- 结论：ACP 协议内的 MCP 注入、`hive queen-mail-mcp` 子进程、token/URL/FROM 三元组与 HTTP 回连全部真实可用。

### 产品启动 smoke（2026-12-05 补充）

- 临时 `HIVE_HOME` + `configuration.json`（`runners.acp.queen_hermes`）启动真实 `hive serve`。
- `GET /api/agent-queens` 返回：
  `{"kind":"acp","id":"queen_hermes","name":"Hermes","capabilities":{"streaming":true,"resume":true,"mcp":true,"transcript":true},"conversations":[]}`。
- 说明配置加载、ACP store/runner 接线、dashboard API 均已打通。

### 整链路真实回合（2026-12-05）

- 真实 `hive serve` + `configuration.json`：Hive queen `queen_ava`（真实 LLM，经本机 Anthropic 网关）+ ACP queen `queen_hermes`（`hermes acp`）。
- 流程：
  1. Ava 的会话收到初始提示，**自主调用 `message_queen`** 发给 `queen_hermes`；
  2. Hermes 收到后回复「pong — I'm here. What do you need?」；
  3. 回信进入 Ava 的会话，Ava 读完又写了一封跟进信；
  4. Hermes 回「Copy that. Standing by.」。
- 审计 `queens/mail.jsonl`：4 跳（message → reply → message → reply），depth 1→4，`from`/`to`/`from_session`/`to_session`/`caused_by` 链完整。
- 持久化：`agents/acp/queen_hermes/conversations.json`（`provider_session_id`、`started:true`）与 `transcript/<conv>.jsonl`（17 条：letter/thinking/text/done）。
- Dashboard：`GET /api/agent-queens` 显示该会话（`letters:2`、`last_at`），transcript 路由返回 17 条。
- 结论：**Hive queen ↔ ACP queen 的真实双向信件链路可用**，不只是单回合。

### 仍未验证

- `systemPrompt` 字段是否被 Hermes 接受（未发该字段；默认前缀已够用；整链路已证明前缀方式可用）。
- 真实进程重启后的 `session/resume`（fake agent 已覆盖；Hermes 能力已确认）。
- `claude-acp` / `codex-acp` 适配器（未接）。
- 前端浏览器级联调（组件测试通过，未连真实 serve 做浏览器操作）。

## 附录 L：实施进度（2026-12-04）

工作树：`gohive-claude-code-queen`；未提交（等待用户指示）。

### 已完成

| Phase | 内容 | 验证 |
| --- | --- | --- |
| 0 | `claude_contract_golden_test.go`：完整 argv（首轮/续轮）、env、MCP 清理、审计字段顺序 | `go test ./internal/claudecode` ✅ |
| 1 | `AgentQueen`/`Config.Agents`、`AgentInboxes`/`AgentRunner`/`Runtime` 注册表、全局 limiter、`ref` 前缀表、Mail 全部路由点、Claude 共享 limiter、Store 前缀守卫 | `go test ./internal/queenmail ./internal/claudecode ./internal/server` ✅ |
| 2 | `queen_mail.runners.<kind>.<id>` 解析；ACP 条目（command/env/permission/默认值）；`runners` 覆盖 legacy；未知 kind 保留 | `go test ./internal/queenmail` ✅ |
| 3 | `internal/acp`：NDJSON JSON-RPC client、process 生命周期、会话 new/resume/load、权限策略、FS 沙箱、transcript v1、runner 调度 | fake agent 测试 ✅；Hermes 真实回合 ✅；配置驱动回合 ✅；真实 MCP `list_queens` ✅（附录 K） |
| 4（后端） | `/api/agent-queens` + transcript 路由；legacy `/api/claude-code-queens` 原样保留 | `go test ./internal/server` ✅ |
| 4（前端） | `api/agent-queens.ts`、`pages/agent-queen.tsx`、`AgentCard`、`/agent-queens/:kind/:queenId`；legacy 页面保留 | `npx tsc --noEmit` ✅；`vitest` 目标用例 ✅（新页 2 + legacy 4） |

### 与计划的实现差异

- 新 API 路径为 `/api/agent-queens`（`/api/agents` 已被 colony agent 路由占用）。
- Hermes 的 `sessionCapabilities.resume` 是对象（`{}`），实现按 presence 判定；真实回合已证明 v1 resume 可用。
- ACP 会话进程按会话缓存并 idle 关闭；真实回合只验证了 `BaseURL` 为空（不注入 MCP）的路径。

### Go 全量测试

- `go build ./...` ✅ clean。
- `go test ./...`：仅 `internal/envcontract` 失败，原因是本 worktree 缺 `core/framework/*.py`（该测试按路径读上游 Python 源）；与本方案改动无关，其余包全部 ok。

### 前端全量测试说明

- 已执行 `npm ci`（锁定版本，未改依赖）。
- `npx vitest run` 全量：332 passed / 4-9 failed，失败全部是 `ChatPanel.*` 在并行负载下超过 5s 超时；单独运行 `ChatPanel.order.test.tsx` 通过（1.4s），与本方案改动无关。
- 本方案相关用例：`agent-queen.test.tsx`（2）、`claude-code-queen.test.tsx`（4）全部通过。

### 尚未完成

- Phase 3 的 MCP 注入真实调用（`list_queens`/`message_queen`）未在有服务地址的环境跑。
- Phase 5 原生 Codex fallback、Phase 6 兼容层清理。
