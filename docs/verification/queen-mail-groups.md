# Queen Mail 群组 第二轮独立验收

- 验收对象：Queen Mail 支持群组（gohive 扩展）。
- 仓库 / HEAD：`/Users/mac/hive/go_hive_wk/dev`（git worktree，分支 `dev`）
  - HEAD `aabac6a53a4cf539f208fce4d11f8d7edf0d8797`（2026-12-05 07:56:12 +0800，Merge branch 'gohive/claude-code-queen' into dev (ACP timeout fix)）
- Go 模块：`/Users/mac/hive/go_hive_wk/dev/go_hive/go-hive`
- Go 版本：`go1.26.11 darwin/arm64`
- 时间：2026-12-05 11:43:51 CST（2026-12-05T03:43:51Z）
- 验收员：全新独立 verifier（非实现者、非上一轮 verifier），从零重跑，不采信旧证据文件 / 实现者说明 / 提交信息。
- 判定原则：默认 FAIL；每条 PASS 必须有“实际运行的命令 + 退出码 + 关键输出”。只认运行结果；无覆盖 / 被跳过 / 无法执行一律 FAIL/UNVERIFIED。

## 验收开始时工作树状态

`git status --short`（非空，含本轮未提交修复）：

```
 M go_hive/docs/agent-runner-implementation-plan.md
 M go_hive/go-hive/internal/acp/runner.go
 M go_hive/go-hive/internal/acp/runner_test.go
 M go_hive/go-hive/internal/claudecode/claude_contract_golden_test.go
 M go_hive/go-hive/internal/queenmail/agents_test.go
 M go_hive/go-hive/internal/queenmail/config_test.go
 M go_hive/go-hive/internal/queenmail/mail_test.go
 M go_hive/go-hive/internal/server/agent_queens_test.go
?? go_hive/docs/verification/
```

`git diff --stat`（本轮改动，共 8 个文件，+432 / -31）：

```
 go_hive/docs/agent-runner-implementation-plan.md   |   4 +-
 go_hive/go-hive/internal/acp/runner.go             |  17 +-
 go_hive/go-hive/internal/acp/runner_test.go        | 301 +++++++++++++++++++--
 .../claudecode/claude_contract_golden_test.go      |   2 +
 go_hive/go-hive/internal/queenmail/agents_test.go  |  61 ++++-
 go_hive/go-hive/internal/queenmail/config_test.go  |  18 ++
 go_hive/go-hive/internal/queenmail/mail_test.go    |  59 +++-
 .../go-hive/internal/server/agent_queens_test.go   |   1 +
```

> 注意：`internal/queenmail/{config,mail,letter,store}.go`、`internal/server/{adapters_qmail,routes_queens_mail}.go`、`internal/cli/session_tools_queen_mail.go`（群组特性的产品实现）均**不在**本轮 diff 中；群组实现已存在于 HEAD 提交。本轮工作树改动为测试加强 + 一处范围外 ACP 实现改动（见 Q11）。

所有 Go 命令统一前缀：

```
cd /Users/mac/hive/go_hive_wk/dev/go_hive/go-hive && CGO_ENABLED=0 GOPROXY=off GOFLAGS=-mod=mod go test ... -count=1
```

## 判据与结果

| # | 判据 | 实际命令 | 退出码 | 关键输出 | 结果 | 理由 |
|---|---|---|---|---|---|---|
| Q1 | 配置解析：groups 读取；group_limit_mode 默认 per_send、非法回退；非法组名 / 非法成员（非字符串 / 空串）/ 非列表值容错 | `go test ./internal/queenmail -run 'Group\|group\|ConfigDropsInvalid' -v -count=1` | 0 | `TestConfigReadsGroupsAndLimitMode PASS`；`TestConfigGroupLimitModeDefaultsToPerSend PASS`；`TestConfigRejectsInvalidGroupNames PASS`；`TestConfigDropsInvalidGroupMembers PASS` | **PASS** | 已读测试体：`TestConfigDropsInvalidGroupMembers` 用 `[]any{"queen_ava", 7, "", "queen_ivy"}` 断言非字符串 `7` 与空串 `""` 被丢弃、结果仅 `[queen_ava queen_ivy]`，并断言值为非列表的 `not-a-list` 整组被丢弃。`TestConfigGroupLimitModeDefaultsToPerSend` 断言默认与非法 `nonsense` 均回退 `per_send`。实现 `parseGroups`/`validGroupName` 与断言一致。 |
| Q2 | 扇出与过滤：N 成员各一封、hop 不同、Group/batch 正确；跳过发送者；过滤未参加；空组 / 未知组报错且不投递；超 max_depth 拒绝且不投递 | 同上 queenmail 组测试 | 0 | `TestGroupSendDeliversToEveryMember PASS`；`TestGroupSendFansOutToEachMember PASS`；`TestGroupSendSkipsSender PASS`；`TestGroupSendFiltersUnknownMembers PASS`；`TestGroupSendUnknownGroup PASS`；`TestGroupSendEmptyGroup PASS`；`TestGroupSendRejectsAtMaxDepth PASS` | **PASS** | 已读测试体：`FansOut` 断言两封独立 ID、同一非空 batch、`Group=="research"`、`depth==1`；`SkipsSender` 断言收件人不含 sender；`FiltersUnknownMembers` 断言未参加者（zed）不收且只投 1 封。`UnknownGroup`/`EmptyGroup`/`RejectsAtMaxDepth` 均用具名 `fakeDeliverer` 断言 `injected()` 长度为 0 **且** `mail.queue.Len()==0`，即“不投递、不留队”。`fakeDeliverer.Deliver` 仅在成功时 append，语义可引用。 |
| Q3 | 限额：per_send 计 1；per_recipient 计 N 且超额整组拒绝、不做半发；失败信件留队；DailyCounts 按批次 | 同上 queenmail 组测试 | 0 | `TestGroupLimitPerSendChargesOnce PASS`；`TestGroupLimitPerRecipientChargesEachMember PASS`；`TestDailyCountsCountsGroupBatchOnceInPerSendMode PASS` | **PASS** | 已读测试体：per_send 测试 `DailyLimit=1`、2 成员仍成功，delivered=1、failed=1、`queue.Len()==1`（失败信件留队）。per_recipient 测试 `DailyLimit=1`、2 成员被整组拒绝，断言错误含 `1 letters today`、`injected()` 为空 **且** `queue.Len()==0`（无半发）。`DailyCounts` 测试断言 per_send=2、per_recipient=3（一个 batch 按 1 次计）。实现 `reserveN`/`DailyCounts` 按 `Batch` 去重一致。 |
| Q4 | 回复全组 + 默认点对点回复链 | queenmail 组测试 + `go test ./internal/server -run 'GroupLetter\|QueenMail' -v -count=1` | 0 / 0 | `TestGroupReplyAll PASS`；`TestQueenMailRepliesGoBackToTheWriterAndContinueTheChain PASS`（server 运行 ok 0.612s） | **PASS** | `GroupReplyAll` 断言 replier(ivy) 不收自己回复、其他成员(ava)收到。server 测试验证回复回到 writer 且延续链路。 |
| Q5 | 发现：排序、participant 过滤、排除调用者、去重、空组成员为空数组、无组返回 `[]`；CLI 工具与 server groups 路由 | queenmail 组测试；`go test ./internal/cli -run 'TestQueenMailToolsListGroupsAndSendToThem' -v -count=1`；server 过滤运行 | 0 / 0 / 0 | `TestGroupsListsSortedReachableMembers PASS`；`TestQueenMailToolsListGroupsAndSendToThem PASS`；`TestQueenMailRoutesWantTheTokenAndOneOfHerConversations PASS` | **PASS** | 已读测试体：`TestGroupsListsSortedReachableMembers` 断言按名排序(alpha/zeta)、非参加者过滤、调用者排除、重复折叠且保序；并显式断言“全被过滤的组”与“无组配置”时 `members`/返回值为**非 nil 空切片**（`members == nil` 判失败，`groups == nil` 判失败）。CLI 测试断言 list_queens 返回 groups 且成员过滤掉调用者与非参加者，并 `group:research` 扇出成功。server 路由测试对 `GET /api/queen-mail/queens` 响应体做 `reflect.DeepEqual`，期望含 `groups:[{name:research,members:[queen_ava]}]`。 |
| Q6 | 审计：逐收件人一条、带 group/batch | queenmail 组测试 | 0 | `TestGroupSendFansOutToEachMember PASS`；`TestAuditRoundTripKeepsGroupAndBatch PASS` | **PASS** | `FansOut` 读 `mail.Store().ReadAudit()`，断言恰好 2 条、每条 `Group=="research"` 且 `Batch` 等于投递 batch。`TestAuditRoundTripKeepsGroupAndBatch` 断言 `Letter`→`auditRecord`→`letterFromAudit` 后 Group/Batch 保留。 |
| Q7 | 兼容：单发 `{sent,to,depth}` 不变；三包全量测试 | `go test ./internal/queenmail ./internal/server ./internal/cli -count=1` | 0 | `ok internal/queenmail 1.041s`；`ok internal/server 29.365s`；`ok internal/cli 23.566s` | **PASS** | `sendOne` 返回 `{"sent":hop,"to":toQueen,"depth":depth}`；`mcp_stdio_test.go` 断言精确 JSON `{"sent":"hop_1","to":"queen_ivy","depth":1}`；server 路由 stub 亦用该形状。三个包全量通过，无回归。 |
| Q8 | HTTP 真实链路：group 信件经 routes → adapter → Mail.Send → deliverer 扇出到每个成员会话 | `go test ./internal/server -run 'GroupLetter|QueenMail' -v -count=1` | 0 | `TestGroupLetterFansOutThroughTheRoutesToEveryMember PASS`（ok 0.612s） | **PASS** | 测试写真实 `configuration.json`（含 groups），经 `RegisterQueenMailRoutes` + `NewQueenMailAdapter` POST `/api/queen-mail/letters`，断言 HTTP 200、`group=="research"`、`delivered` 含两成员，且每个成员节点各注入 1 封含正文与 `group:research` 提示的信。 |
| Q9 | 门禁：`make parity` 0 missing；群组测试文件带 `Parity-exempt` | `cd /Users/mac/hive/go_hive_wk/dev/go_hive/go-hive && make parity`；`grep -c "Parity-exempt: queen mail groups"` | 0 | `internal/queenmail 67 67 0`；`TOTAL 7159 7159 0`；`check_parity: OK — 7159 个测试全部带有 parity 注解或豁免说明。` | **PASS** | make parity 退出 0、missing 全 0。群组测试文件逐文件确认带 `Parity-exempt: queen mail groups`：config_test.go(4)、mail_test.go(13)、store_test.go(1)、letter_test.go(2)、server/adapters_qmail_group_test.go(2)、cli/session_tools_queen_mail_test.go(1)。总计 7159 个测试全部注解/豁免。 |
| Q10 | 代码卫生：特性文件 `gofmt -l` 无输出 | `gofmt -l <特性产品与测试文件>` | 0 | （无输出，gofmt_exit=0） | **PASS** | 对 config.go/mail.go/letter.go/store.go、对应测试、server/cli 群组文件运行 `gofmt -l`，无任何文件列出。 |
| Q11 | 变更审计：记录本轮 diff；确认无产品实现行为变化（只应测试/注释/文档），若有须指出并评估 | `git -C /Users/mac/hive/go_hive_wk/dev diff --stat`；核对 `git diff --name-only` | 0 | 8 文件 +432/-31；产品实现文件中仅 `internal/acp/runner.go`（+17/-7）；`queenmail/*.go` 等群组产品文件 **不在** diff | **PASS（附范围外发现）** | 群组特性的产品实现**无**本轮改动，改动集中在测试：新增/加强 `TestConfigDropsInvalidGroupMembers`、为 Unknown/Empty/AtMaxDepth 增加“不投递且 queue==0”断言、为 Groups 列表增加空组/无组的非 nil 空切片断言等，均为加强而非削弱。**范围外发现**：`internal/acp/runner.go` 存在产品实现改动——`sessionTimeout` 90s→180s，并把回合超时抽为 `var turnTimeout` 供测试替换；属上一轮 ACP runner 验收遗留，与 Queen Mail 群组无耦合，三包全量测试仍通过，不影响本特性结论。 |
| 附加 | 无测试被跳过 | `grep -rn "t.Skip\|SkipNow" <群组相关测试文件>` | 0 | `NO SKIPS` | **PASS** | 所有相关测试文件无 `t.Skip`/`SkipNow`；上述运行结果均为真实执行。 |

## 总体结论

**PASS**。Q1–Q11 全部实际运行并通过（Q11 附有一处范围外的 ACP 实现改动说明，与群组特性无关，不影响本特性结论）。本轮未提交修复确实补上了上一轮 Q1 的缺口（非法成员/空串/非列表容错现已由 `TestConfigDropsInvalidGroupMembers` 断言），并为空组/未知组/超深度/限额拒绝补上了“不投递且队列为 0”的可引用断言。

## 未覆盖项 / 说明

- Q11 工作树并非纯测试改动：`internal/acp/runner.go` 与 `docs/agent-runner-implementation-plan.md` 属 ACP runner 范围，不是 Queen Mail 群组特性；已记录并按“无耦合、全量测试通过”评估，不阻塞本特性。
- 无：其余判据均有直接运行证据与断言体核对。

## 完整命令输出关键行

1) 元信息

```
HEAD aabac6a53a4cf539f208fce4d11f8d7edf0d8797
go version go1.26.11 darwin/arm64
2026-12-05 11:43:51 CST / 2026-12-05T03:43:51Z
```

2) `/tmp/q_queenmail.txt`（EXIT=0）关键行：

```
--- PASS: TestConfigReadsGroupsAndLimitMode (0.00s)
--- PASS: TestConfigGroupLimitModeDefaultsToPerSend (0.00s)
--- PASS: TestConfigRejectsInvalidGroupNames (0.00s)
--- PASS: TestConfigDropsInvalidGroupMembers (0.00s)
--- PASS: TestAuditRoundTripKeepsGroupAndBatch (0.00s)
--- PASS: TestGroupSendDeliversToEveryMember (0.04s)
--- PASS: TestGroupSendSkipsSender (0.03s)
--- PASS: TestGroupSendFiltersUnknownMembers (0.02s)
--- PASS: TestGroupSendUnknownGroup (0.00s)
--- PASS: TestGroupSendEmptyGroup (0.00s)
--- PASS: TestGroupReplyAll (0.01s)
--- PASS: TestGroupLimitPerSendChargesOnce (0.01s)
--- PASS: TestGroupLimitPerRecipientChargesEachMember (0.00s)
--- PASS: TestGroupSendFansOutToEachMember (0.01s)
--- PASS: TestGroupSendRejectsAtMaxDepth (0.00s)
--- PASS: TestGroupsListsSortedReachableMembers (0.01s)
--- PASS: TestDailyCountsCountsGroupBatchOnceInPerSendMode (0.02s)
PASS
ok  github.com/shark2202/go_hive/go-hive/internal/queenmail  0.442s
```

3) `/tmp/q_server.txt`（EXIT=0）关键行：

```
--- PASS: TestGroupLetterFansOutThroughTheRoutesToEveryMember (0.05s)
--- PASS: TestQueenMailRoutesWantTheTokenAndOneOfHerConversations (0.00s)
--- PASS: TestQueenMailRepliesGoBackToTheWriterAndContinueTheChain (0.15s)
PASS
ok  github.com/shark2202/go_hive/go-hive/internal/server  0.612s
```

4) `/tmp/q_cli.txt`（EXIT=0）关键行：

```
--- PASS: TestQueenMailToolsListGroupsAndSendToThem (0.03s)
PASS
ok  github.com/shark2202/go_hive/go-hive/internal/cli  0.540s
```

5) `/tmp/q_full.txt`（EXIT=0）：

```
ok  github.com/shark2202/go_hive/go-hive/internal/queenmail  1.041s
ok  github.com/shark2202/go_hive/go-hive/internal/server      29.365s
ok  github.com/shark2202/go_hive/go-hive/internal/cli         23.566s
```

6) `/tmp/q_parity.txt`（EXIT=0）关键行：

```
internal/queenmail                            67         67        0
TOTAL                                       7159       7159        0
check_parity: OK — 7159 个测试全部带有 parity 注解或豁免说明。
```

7) gofmt（EXIT=0）：无输出。
