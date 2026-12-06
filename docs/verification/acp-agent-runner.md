# ACP agent runner 独立验收（第二轮）

- 验收对象：go_hive「支持 ACP agent runner / 多 agent runner」特性（gohive 扩展）。
- 需求来源：
  - `go_hive/docs/acp-queen-spec.html`
  - `go_hive/docs/agent-runner-requirement-chain.html` §01（R1–R7）
  - `go_hive/docs/agent-runner-implementation-plan.md` §1.1（G1–G5）、附录 K/L
- 仓库 / HEAD：`/Users/mac/hive/go_hive_wk/dev`（git worktree，分支 `dev`）
  - HEAD `aabac6a53a4cf539f208fce4d11f8d7edf0d8797`（Merge branch 'gohive/claude-code-queen' into dev (ACP timeout fix)）
  - 工作树：8 个已修改文件（1 个产品文件 `internal/acp/runner.go`，其余为测试/文档）+ 未跟踪 `go_hive/docs/verification/`；`git diff --stat` = `8 files changed, 432 insertions(+), 31 deletions(-)`。
- Go 模块：`/Users/mac/hive/go_hive_wk/dev/go_hive/go-hive`（go1.26.11 darwin/arm64）
- 时间：2026-12-05 11:31–11:47 CST（2026-12-05T03:31Z–03:47Z）
- 验收员：全新独立 verifier（非实现者、非上一轮 verifier）。未修改任何产品代码/测试/配置/go.mod/go.sum，未 commit/stash/checkout；唯一写入为本文件。
- 判定原则：默认 FAIL。只有「实际运行的命令 + 退出码 + 关键输出」齐全的判据才可能 PASS；不采信上一轮证据、实现者说明、提交信息、测试名或附录自述。无覆盖/被跳过/无法执行记 FAIL 或 UNVERIFIED。
- 统一 Go 前缀：`cd /Users/mac/hive/go_hive_wk/dev/go_hive/go-hive && CGO_ENABLED=0 GOPROXY=off GOFLAGS=-mod=mod go test ... -count=1`
- 环境事实：本机 `hermes` v0.21.5+4536 已安装；`ANTHROPIC_*` 网关已配置（已消耗真实模型调用）。

## 判据与结果

| 判据 | 命令 | 退出码 | 关键输出摘要 | 结果 |
|---|---|---|---|---|
| **A1 配置/注册（G1/R1/R6）** | `go test ./internal/queenmail -run 'TestLegacyClaudeCodeBecomesAnAgent\|TestRefPrefixes\|TestASecondKind\|TestRuntimeFor\|TestTurnLimiter\|TestRunners\|TestUnknownRunner\|TestTwoAgentKinds\|TestQueenMailConfigReadsTheSection\|TestQueenMailConfigFallsBackOnInvalidValues' -v -count=1` | **0** | 12 条全 `--- PASS`。`TestRunnersSectionParsesACPAgent` 断言 `protocolVersion=1 / maxSessions=2 / idleSeconds=300`、permission `{default:allow, allow_tools:[read_file]}`、非法 env 名 `BAD-NAME` 被丢弃；`TestRunnersOverrideLegacyClaudeCode`（runners 覆盖 legacy）；`TestUnknownRunnerKindIsPreserved`（未知 kind 进 `UnknownRunners` 且不注册）；`TestRefPrefixesAreKindSpecificAndCompatible`（`claude_code:q:s` 与 `acp:q:s` 均可解析）；`TestLegacyClaudeCodeBecomesAnAgent`（legacy 归一 `KindClaudeCode`）。 | **PASS** |
| **A2 通用运行时 + Claude 零变化（G2/G5）** | `go test ./internal/acp ./internal/queenmail ./internal/claudecode ./internal/server -count=1`；`grep -rn internal/claudecode internal/queenmail/`；两条 golden：`go test ./internal/claudecode -run 'TestHerTurnCommandLineIsTheFrozenContract\|TestTheAuditLineKeepsItsFrozenShape' -v` | **0 / 0** | 四包全 `ok`（acp 9.741s、queenmail 4.889s、claudecode 21.949s、server 36.994s）。`grep internal/claudecode internal/queenmail/` → `NONE`；queenmail 外部 import 仅本仓库 `hivehome/queen/version`。两条 golden `--- PASS`：首轮完整 argv 与次轮 `--resume` 冻结；审计行字段顺序冻结。 | **PASS** |
| **A3 ACP 假 agent 确定性（G3）** | `go test ./internal/acp -v -count=1` | **0** | 15 条 `--- PASS`，仅 4 条真实 Hermes 用例 `SKIP`（未设 `HIVE_ACP_REAL`），无其他 skip。覆盖：握手/回合回信 `TestFakeACPAgentProcess`+`TestAnACPQueenRunsATurnAndReplies`（含 transcript `letter/text/done` 断言）、重启 `session/resume`（`TestHerSessionIsResumedAfterRestart`）、权限默认 deny（`TestPermissionDecisionDefaultsToDeny`）、FS 沙箱（`TestFSPathsStayInsideWorkspace`）、`session/new` 注入 hive MCP（`TestSessionNewReceivesTheHiveMCPServer`：断言 `"name":"hive"`、`queen-mail-mcp`、`HIVE_QUEEN_MAIL_URL/TOKEN/FROM`）。 | **PASS** |
| **A4 真实 ACP v1（G3）** | `HIVE_ACP_REAL=1 go test ./internal/acp -run 'TestHermes' -v -count=1 -timeout 20m` | **0**（首次即通过） | 4 条全 `--- PASS`：`TestHermesRealTurn`（`Hermes replied: "pong."`，10.66s）；`TestHermesConfiguredFromJSON`（配置驱动，`"pong."`，7.25s）；`TestHermesResumesAfterRunnerRestart`（14.44s，断言重启前后 `ProviderSessionID` 同一）；`TestHermesCallsListQueensOverMCP`（17.22s，`queen-mail HTTP paths: [/api/queen-mail/queens]`，`Hermes replied: "\n\nOnly one queen is listed: \`queen_ava\` (Ava)."`）。`ok ... 49.805s`。首次运行 exit 0，故未触发复跑条款。 | **PASS** |
| **A5 API/dashboard（G4/R5）** | `go test ./internal/server -run 'TestAgentQueenViewListsACPAndItsTranscript\|TestQueenMail' -v -count=1`；`cd frontend && npx vitest run src/pages/agent-queen.test.tsx`；`npx tsc --noEmit` | **0 / 0 / 0** | 后端 9 条全 `PASS`（含 `TestAgentQueenViewListsACPAndItsTranscript`：`kind=acp`、会话 `session_id/letters`、transcript 3 条、未知会话 404）。前端 vitest：`Test Files 1 passed / Tests 2 passed`；`tsc --noEmit` 无输出。路由实际注册：`GET /api/agent-queens`、`GET /api/agent-queens/{kind}/{queen_id}/conversations/{conversation_id}`；旧 `/api/claude-code-queens` 仍注册为兼容路由。 | **PASS** |
| **A6 ACP 失败/超时/权限（R4/FR-6）** | `go test ./internal/acp -run 'TestAnAgentThat\|TestACancelled\|TestANonZeroExit\|TestAnUnwritable\|TestATurnThatRunsOutOfTime\|TestTurnEnv\|TestIdentityNote' -v -count=1` | **0** | 9 条全 `--- PASS`。逐条文案：启动失败 `ACP agent couldn't start:`；回合失败 `ACP agent ended with`；拒绝 `the ACP agent refused`；取消 `her turn was cancelled`；非零退出 `ACP agent ended with`；转录不可写/会话启动失败 `ACP session couldn't start`；超时 `her turn ran out of time`。超时用例 `TestATurnThatRunsOutOfTimeTellsTheWriterAndCancels`（5.32s）把 `turnTimeout` 置为 300ms，并读取 fake agent 记录断言其中含 `session/cancel`；回复匹配固定前缀即“有界”。 | **PASS** |
| **A7 隔离/安全（R3/FR-4/FR-5）** | 上述 A6 命令含 `TestTurnEnvDropsHiveAndProviderSecrets`；`go test ./internal/server -run 'TestQueenMail'`；代码核对 `permission.go` 与 `session/new` | **0** | `TestTurnEnvDropsHiveAndProviderSecrets` `PASS`：断言 env 不含 `HIVE_CREDENTIAL_KEY/HIVE_QUEEN_MAIL_TOKEN/ANTHROPIC_API_KEY/ANTHROPIC_AUTH_TOKEN/OPENAI_API_KEY`，且 `CUSTOM_OK=yes`、`PATH=` 出现。权限默认 deny：策略 `deny` 时选 reject → `denied`，仅显式 `allow_once` 才允许（`TestPermissionDecisionDefaultsToDeny`）。“token 跨会话拒绝”：`TestQueenMailRoutesWantTheTokenAndOneOfHerConversations` 用 ref `claude_code:queen_claude:abc` 的 token 冒充 `from=claude_code:queen_claude:another` → `401`；`Authorizes` 为 `HMAC(secret, ref)` 逐 ref 校验。MCP 注入由 A3 的 `session/new` 用例覆盖（仅一个 `hive` server）。 | **PASS** |
| **A8 依赖约束（R7）** | `git diff --stat HEAD -- go_hive/go-hive/go.mod go_hive/go-hive/go.sum go_hive/go-hive/cmd`；`grep -rhoE '"github.com/[^"]+"' internal/acp/*.go internal/queenmail/*.go` | **0 / 0** | 依赖与 `cmd/` 零 diff（无输出）。`internal/acp` 非 stdlib import 仅 `internal/hivehome`、`internal/queenmail`；`internal/queenmail` 非 stdlib import 仅 `internal/hivehome/queen/version`。未新增常驻服务；ACP 是每会话按回合 spawn 的子进程。 | **PASS** |
| **A9 项目门禁** | `make parity`；`go test ./... -count=1` | **0 / 1（仅环境归因失败）** | `make parity`：`TOTAL 7159 7159 0`，`check_parity: OK — 7159 个测试全部带有 parity 注解或豁免说明`。`go test ./...`：100 个包 `ok`；唯一失败 `internal/envcontract TestSupportLedgerWiredEntriesResolve`，报 `core/framework/server/channels.py: no such file or directory`；已确认本 worktree 启用 sparse-checkout 且只含 `go_hive`（`git sparse-checkout list` → `go_hive`），`core/` 在 `/Users/mac/hive` 主 worktree 存在而此处不存在，属可证明的「worktree 缺 core/」，不计特性功能失败。核心 `internal/server` 全量 `ok 43.994s`。 | **PASS（唯一失败已归因为 worktree 缺 core/）** |
| **A10 需求覆盖矩阵** | 汇总 A1–A9 运行证据 + 代码/测试检索 | — | R1–R7、G1–G5 每条映射见下节；无未归因缺口。`claude-acp`/`codex-acp` 第二适配器未接入（`grep claude-acp\|codex-acp --include=*.go` 无结果），记为 optional-unverified，不据此判 G3 FAIL（G3 硬要求“至少一个 ACP v1 agent 跑通”，Hermes 已真实跑通）。 | **PASS** |
| **A11 变更审计** | `git diff --stat`；`git diff -- internal/acp/runner.go`；核对产品文件清单 | **0** | 产品代码改动仅 `internal/acp/runner.go`（+17/−…）：新增 `turnTimeout` 变量 seam（默认逻辑与原内联完全一致：`TimeoutMinutes` 分钟，`<=0` 回退 30 分钟），以及 `sessionTimeout` 90s→180s。其余 7 个为测试/文档。`internal/claudecode` 产品文件零改动（仅 golden 测试 +2 行 parity 注释），Claude argv/环境/MCP/文案不变。 | **PASS（附 1 条行为变化评估）** |
| **A12 代码卫生** | `gofmt -l internal/acp internal/queenmail internal/claudecode internal/server` | **0** | 无输出（`NO_UNFORMATTED`），特性文件全部已格式化。 | **PASS** |

## 需求覆盖矩阵

| 需求 | 实际证据 | 结果 |
|---|---|---|
| **R1** 第二类 queen 参与 queen mail | `TestASecondKindTakesPartInMail`、`TestAnACPQueenRunsATurnAndReplies`（fake）；真实 `TestHermesRealTurn` / `TestHermesConfiguredFromJSON` 收信→回合→回信 `pong.` | **PASS** |
| **R2** 跨 harness 互通（双向） | `TestTwoAgentKindsExchangeLetters` PASS：ACP→Claude、Claude→ACP 各投递 1 封，且 `QueenOf` 互相解析对方 ref。注：该测试断言路由与 ref 解析，`mail.jsonl` 的 `from_session/to_session` 由 `mail.go` 通用写入（`Letter`/审计结构带 `from_session`/`to_session`），本测试未逐字段断言审计行，属次级证据。 | **PASS**（附审计字段次级说明） |
| **R3** 隔离不降级 | 默认 deny（`TestPermissionDecisionDefaultsToDeny`）；仅一个 hive MCP（`TestSessionNewReceivesTheHiveMCPServer`）；env 白名单去密钥（`TestTurnEnvDropsHiveAndProviderSecrets`）；token 跨会话拒绝（`TestQueenMailRoutesWantTheTokenAndOneOfHerConversations` 401）；每 queen 独立 `agents/acp/<id>/` 由 ACP store 测试覆盖。 | **PASS** |
| **R4** 失败必回话 | A6 七条失败路径全 PASS：启动失败/回合失败/拒绝/取消/非零退出/转录不可写/超时（超时等待有界前缀，且 `session/cancel` 被记录后关闭会话）。 | **PASS** |
| **R5** 看板可读 | 后端 `TestAgentQueenViewListsACPAndItsTranscript` PASS（列表/会话/转录/未知会话 404）；前端 `agent-queen.test.tsx` 2 条 PASS + `tsc` 通过。无转录/未知会话返回空/404 而非造条目。 | **PASS** |
| **R6** 向后兼容 | legacy `claude_code` 归一、`runners` 覆盖 legacy、旧 ref 前缀 `claude_code:q:s` 解析（A1 12 条 PASS）；旧 `/api/claude-code-queens` 路由仍注册（server 全量通过）。 | **PASS** |
| **R7** 成本可控 | go.mod/go.sum/cmd 零 diff；ACP 每会话按回合 spawn 子进程，无新 daemon；新包无外部依赖。 | **PASS** |
| **G1** 配置层支持任意 agent 类型 | A1 配置测试 PASS（`runners.<kind>.<id>` 注册、legacy 归一、覆盖、未知 kind 保留、ACP 默认值）。 | **PASS** |
| **G2** 运行层不感知 provider | queenmail 不 import claudecode（grep NONE）；`Runtime/Inboxes/Runner` 通用接口测试 PASS。 | **PASS** |
| **G3** 至少一个 ACP v1 agent 跑通 | 真实 Hermes v1 握手/回合/回信/审计跑通：4 条真实用例首次全 PASS，含真实 MCP 回连与真实重启后 session 不变。`claude-acp`/`codex-acp` 第二适配器未接。 | **PASS**（第二适配器 optional-unverified） |
| **G4** dashboard/前端按 kind 展示 | `/api/agent-queens` 与旧路由别名均注册；后端测试 + 前端 vitest + tsc 全通过。 | **PASS** |
| **G5** Claude Code 行为零变化 | 两个 golden PASS（argv 逐字、审计字段顺序）；四包全量 PASS；`internal/claudecode` 产品文件零 diff；六类失败文案未改动。 | **PASS** |

## 总体结论

**PASS**

- A1–A8、A10–A12 全部 PASS；A9 的 `make parity` 为 0 missing，`go test ./...` 唯一失败为可证明的 worktree 缺 `core/`（sparse-checkout 仅 `go_hive`），不计特性功能失败。
- A4 真实 ACP v1 于首次组合运行即 exit 0，4 条用例全部通过，看到真实 Hermes 回复 `pong.`、真实 MCP HTTP 回连与重启后 `ProviderSessionID` 不变。
- A2/A5 的前端与 Claude 冻结契约均有实际运行证据（vitest/tsc/golden 全绿）。

## 未覆盖 / optional 项

- **optional-unverified**：`claude-acp` / `codex-acp` 第二 ACP 适配器接入（代码中无引用、无测试）；G3 硬要求已由 Hermes 满足，故不据此判 FAIL。
- 未做浏览器级真实 serve 联调（仅有后端路由测试 + 前端组件测试 + tsc）；风险低，不影响 A5 判定。
- R2 的 `mail.jsonl` `from_session/to_session` 逐字段审计断言未在该跨 kind 用例中直接出现（路由/ref 由实际测试覆盖，字段由通用审计结构承载），属次级证据。
- A9 §环境：`internal/envcontract` 在非稀疏 worktree（含 `core/`）应通过；本次未能在本 worktree 内复跑通过，仅完成归因。

## 变更审计要点（A11）

- 产品代码唯一改动：`internal/acp/runner.go`。
  - `turnTimeout` seam：默认值与改动前内联逻辑逐字一致（`TimeoutMinutes` 分钟，`<=0` → 30 分钟），仅为了测试可替换；默认行为不变。
  - `sessionTimeout`：90s → 180s（握手 `session/new/load/resume` 上界）。这是**产品行为变化**：只放宽会话建立的最坏等待上界，不改变成功路径语义；与 `docs/agent-runner-implementation-plan.md` 文档同步更新，评估为可接受（缓解 Hermes 冷启动/模型目录拉取慢导致的误杀）。
- 其余 7 个文件为测试/文档：`runner_test.go`（新增失败/超时/env/真实用例）、`agents_test.go`（跨 kind 与注解）、`config_test.go`/`mail_test.go`（group 相关测试，与 ACP 特性无直接关系）、`claude_contract_golden_test.go`（仅 +2 行 parity 注释）、`server/agent_queens_test.go`（+1 行 parity 注释）、`agent-runner-implementation-plan.md`（状态与 180s 说明）。
- `internal/claudecode` 产品文件零 diff：Claude 途径无行为变化。

## 附件：关键命令输出（节选，保留 FAIL/SKIP/真实 Hermes 行）

### 1. HEAD / 工作树

```
$ git rev-parse HEAD
aabac6a53a4cf539f208fce4d11f8d7edf0d8797
$ git status --short
 M go_hive/docs/agent-runner-implementation-plan.md
 M go_hive/go-hive/internal/acp/runner.go
 M go_hive/go-hive/internal/acp/runner_test.go
 M go_hive/go-hive/internal/claudecode/claude_contract_golden_test.go
 M go_hive/go-hive/internal/queenmail/agents_test.go
 M go_hive/go-hive/internal/queenmail/config_test.go
 M go_hive/go-hive/internal/queenmail/mail_test.go
 M go_hive/go-hive/internal/server/agent_queens_test.go
?? go_hive/docs/verification/
$ git diff --stat
 8 files changed, 432 insertions(+), 31 deletions(-)
```

### 2. 核心四包

```
$ go test ./internal/acp ./internal/queenmail ./internal/claudecode ./internal/server -count=1
ok  	.../internal/acp	9.741s
ok  	.../internal/queenmail	4.889s
ok  	.../internal/claudecode	21.949s
ok  	.../internal/server	36.994s
EXIT=0
```

### 3. ACP verbose（SKIP 行保留）

```
$ go test ./internal/acp -v -count=1
--- PASS: TestFakeACPAgentProcess (0.00s)
--- PASS: TestAnACPQueenRunsATurnAndReplies (0.06s)
--- PASS: TestHerSessionIsResumedAfterRestart (0.06s)
--- PASS: TestPermissionDecisionDefaultsToDeny (0.00s)
--- PASS: TestFSPathsStayInsideWorkspace (0.00s)
--- PASS: TestAnAgentThatCantStartTellsTheWriter (0.02s)
--- PASS: TestAnAgentThatFailsTheTurnTellsTheWriter (0.05s)
--- PASS: TestAnAgentThatRefusesTellsTheWriter (0.02s)
--- PASS: TestACancelledTurnTellsTheWriter (0.04s)
--- PASS: TestANonZeroExitTellsTheWriter (0.05s)
--- PASS: TestAnUnwritableTranscriptTellsTheWriter (0.03s)
--- PASS: TestATurnThatRunsOutOfTimeTellsTheWriterAndCancels (5.34s)
--- PASS: TestTurnEnvDropsHiveAndProviderSecrets (0.00s)
--- PASS: TestIdentityNoteCarriesNameAndSystemPrompt (0.00s)
--- SKIP: TestHermesRealTurn (0.00s)
--- SKIP: TestHermesConfiguredFromJSON (0.00s)
--- SKIP: TestHermesResumesAfterRunnerRestart (0.00s)
--- PASS: TestSessionNewReceivesTheHiveMCPServer (0.09s)
--- SKIP: TestHermesCallsListQueensOverMCP (0.00s)
PASS
EXIT=0   # 15 PASS / 4 SKIP（仅 opt-in 真实用例）
```

### 4. 真实 Hermes（A4，首次即通过）

```
$ HIVE_ACP_REAL=1 go test ./internal/acp -run 'TestHermes' -v -count=1 -timeout 20m
=== RUN   TestHermesRealTurn
    runner_test.go:497: Hermes replied: "pong."
--- PASS: TestHermesRealTurn (10.66s)
=== RUN   TestHermesConfiguredFromJSON
    runner_test.go:554: Hermes replied: "pong."
--- PASS: TestHermesConfiguredFromJSON (7.25s)
=== RUN   TestHermesResumesAfterRunnerRestart
--- PASS: TestHermesResumesAfterRunnerRestart (14.44s)
=== RUN   TestHermesCallsListQueensOverMCP
    runner_test.go:730: queen-mail HTTP paths: [/api/queen-mail/queens]
    runner_test.go:731: Hermes replied: "\n\nOnly one queen is listed: `queen_ava` (Ava)."
--- PASS: TestHermesCallsListQueensOverMCP (17.22s)
PASS
ok  	.../internal/acp	49.805s
EXIT=0
```

### 5. A6/A7 聚焦用例

```
$ go test ./internal/acp -run 'TestAnAgentThat|TestACancelled|TestANonZeroExit|TestAnUnwritable|TestATurnThatRunsOutOfTime|TestTurnEnv|TestIdentityNote' -v -count=1
--- PASS: TestAnAgentThatCantStartTellsTheWriter (0.02s)
--- PASS: TestAnAgentThatFailsTheTurnTellsTheWriter (0.02s)
--- PASS: TestAnAgentThatRefusesTellsTheWriter (0.02s)
--- PASS: TestACancelledTurnTellsTheWriter (0.02s)
--- PASS: TestANonZeroExitTellsTheWriter (0.02s)
--- PASS: TestAnUnwritableTranscriptTellsTheWriter (0.02s)
--- PASS: TestATurnThatRunsOutOfTimeTellsTheWriterAndCancels (5.32s)
--- PASS: TestTurnEnvDropsHiveAndProviderSecrets (0.00s)
--- PASS: TestIdentityNoteCarriesNameAndSystemPrompt (0.00s)
PASS
EXIT=0
```

### 6. A1 配置 / 跨 kind / 冻结契约

```
$ go test ./internal/queenmail -run '<A1 12 条>' -v -count=1
--- PASS: TestLegacyClaudeCodeBecomesAnAgent (0.00s)
--- PASS: TestRefPrefixesAreKindSpecificAndCompatible (0.00s)
--- PASS: TestASecondKindTakesPartInMail (0.03s)
--- PASS: TestRuntimeForSynthesizesInboxesOnlyClaude (0.00s)
--- PASS: TestTurnLimiterClosesSafely (0.00s)
--- PASS: TestRuntimeForRefRejectsUnknownPrefixes (0.01s)
--- PASS: TestRunnersSectionParsesACPAgent (0.00s)
--- PASS: TestRunnersOverrideLegacyClaudeCode (0.00s)
--- PASS: TestUnknownRunnerKindIsPreserved (0.00s)
--- PASS: TestTwoAgentKindsExchangeLetters (0.04s)
--- PASS: TestQueenMailConfigReadsTheSection (0.00s)
--- PASS: TestQueenMailConfigFallsBackOnInvalidValues (0.00s)
PASS
EXIT=0

$ go test ./internal/claudecode -run 'TestHerTurnCommandLineIsTheFrozenContract|TestTheAuditLineKeepsItsFrozenShape' -v -count=1
--- PASS: TestHerTurnCommandLineIsTheFrozenContract (0.69s)
--- PASS: TestTheAuditLineKeepsItsFrozenShape (0.23s)
EXIT=0
```

### 7. server 路由 / dashboard

```
$ go test ./internal/server -run 'TestAgentQueenViewListsACPAndItsTranscript|TestQueenMail' -v -count=1
--- PASS: TestQueenMailRoutesUseTheAdapterAndDeliverALetter (0.02s)
--- PASS: TestQueenMailRoutesRefusePosingAndUnknownConversations (0.00s)
--- PASS: TestQueenMailRoutesPassRefusalsThrough (0.00s)
--- PASS: TestQueenMailAdapterWakesAStoppedWritersSession (0.00s)
--- PASS: TestQueenMailRepliesGoBackToTheWriterAndContinueTheChain (0.07s)
--- PASS: TestAgentQueenViewListsACPAndItsTranscript (0.01s)
--- PASS: TestQueenMailRoutesWantTheTokenAndOneOfHerConversations (0.00s)
--- PASS: TestQueenMailQueensUnknownConversationIs404 (0.00s)
--- PASS: TestQueenMailLetterValidatesBodyAndRefusals (0.00s)
PASS
EXIT=0
```

### 8. 前端

```
$ cd frontend && npx vitest run src/pages/agent-queen.test.tsx
 ✓ src/pages/agent-queen.test.tsx (2 tests) 59ms
 Test Files  1 passed (1)
      Tests  2 passed (2)
VITEST_EXIT=0

$ npx tsc --noEmit
TSC_EXIT=0
```

### 9. make parity（0 missing）

```
$ make parity
TOTAL                                       7159       7159          0
check_parity: OK — 7159 个测试全部带有 parity 注解或豁免说明。
PARITY_EXIT=0
```

### 10. go test ./...（唯一失败 + 归因）

```
$ go test ./... -count=1
--- FAIL: TestSupportLedgerWiredEntriesResolve (0.58s)
    support_ledger_test.go:355: key channels.<name>.enabled anchor core/framework/server/channels.py: open
      /Users/mac/hive/go_hive_wk/dev/core/framework/server/channels.py: no such file or directory
FAIL	github.com/shark2202/go_hive/go-hive/internal/envcontract	4.008s
FAIL
EXIT=1
（其余 100 个包 ok；internal/server ok 43.994s）

$ git sparse-checkout list
go_hive
$ ls -d core
ls: core: No such file or directory        # worktree 稀疏检出仅 go_hive；core/ 在主 worktree /Users/mac/hive 存在
$ ls /Users/mac/hive/core/framework/server/channels.py
/Users/mac/hive/core/framework/server/channels.py
```

### 11. 依赖 / 常驻进程 / gofmt

```
$ git diff --stat HEAD -- go_hive/go-hive/go.mod go_hive/go-hive/go.sum go_hive/go-hive/cmd
（无输出）
$ grep -rhoE '"github.com/[^"]+"' internal/acp/*.go | sort -u
"github.com/shark2202/go_hive/go-hive/internal/hivehome"
"github.com/shark2202/go_hive/go-hive/internal/queenmail"
$ grep -rn 'internal/claudecode' internal/queenmail/
NONE
$ gofmt -l internal/acp internal/queenmail internal/claudecode internal/server
（无输出）
```
