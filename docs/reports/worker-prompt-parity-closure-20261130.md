# Worker/colony system prompt 动态装配收口报告（INV-PROMPT-02）

- 日期：2026-11-30
- 车道：`lane/prompt-p2`（worktree `/Users/mac/hive/.wt/lane-prompt-p2`，base `4b0bc6705`）
- 范围：worker/colony 通用 agent-loop system prompt 装配；queen DM / colony-bound queen chat 的 static prompt 路径不改
- 判定：**aligned（scoped）**，本项 true-gap 0

## 0. 结论

`f9601b410` 已把 `runWorker` 的 system prompt 改走 `agentloop.BuildSystemPromptPartsForContext`；本车道补上“真实 LLM system message 全段顺序”测试、Python 参考顺序测试和登记收口。

worker 的 `AgentContext` 现在按上游顺序拼入：

```text
identity
→ binding
→ accounts
→ skills_catalog
→ protocols
→ memory
→ focus（spec.system_prompt）
→ report_schema_instruction
→ narrative（dynamic suffix，空则不追加）
```

`attachWorkerSkillSurface` 是 `skills_catalog` 的生产消费者：它写入 `ctx.SkillsCatalogPrompt` 和 `DynamicSkillsCatalogProvider`；`ReloadSkills` 刷新 memo 后，在飞 worker 的下一次模型调用读到新 catalog。`runWorker` 建/恢复会话时调用同一个 builder，agent loop 在每次模型调用前经 `DynamicSystemPromptProvider` 重建，只有文本变化才替换，保持静态前缀缓存稳定。

| 段 | Python 参考 | Go 生产锚点 | 证据 |
|---|---|---|---|
| identity | `core/framework/agent_loop/prompting.py:135-136` | `internal/agentloop/prompting.go:141-143`；`AgentContext.IdentityPrompt` `internal/agentloop/types.go:131` | `TestWorkerPromptAssemblesAllContextPartsInUpstreamOrder` |
| binding | `prompting.py:137-138`、`build_binding_prompt` | `prompting.go:144-146`、`:42-50`；`BuildWorker` 从 input_data 绑 `ColonyBindingProvider` `internal/colony/runtime.go:509-516` | 同上 |
| accounts | `prompting.py:139-140` | `prompting.go:147-149`；`buildContext` `internal/colony/decision_runtime.go:77` | 同上 |
| skills_catalog | `prompting.py:141-142`、`augment_catalog_for_tools` | `prompting.go:150-152`、`skills.AugmentCatalogForTools` `internal/skills/tool_gating.go:84`；生产者 `internal/colony/skills_surface.go:179-193` | 同上 + `TestWorkerPromptPicksUpCatalogReloadMidRun` |
| protocols | `prompting.py:143-144` | `prompting.go:153-155`；`decision_runtime.go:81` | 同上 |
| memory | `prompting.py:145-146` | `prompting.go:156-158` | 同上 |
| focus | `prompting.py:147-148` | `prompting.go:159-161` | 同上 |
| report_schema | `prompting.py:149-150`、`build_structured_output_instruction` | `prompting.go:162-164`、`:53-68` | 同上 |
| narrative suffix | `prompting.py:154-175` | `prompting.go:168-175`；`JoinSystemPromptParts` `:182-190` | `TestJoinSystemPromptPartsMatchesUpstreamAssembly` |
| 每轮刷新 | `core/framework/agent_loop/agent_loop.py:2016-2054`（6b3） | `internal/agentloop/loop.go:707-710`、`:923-935`；worker hook `internal/colony/runtime.go:521-535` | `TestExecuteTurnRefreshesSystemPromptFromProvider` |
| goal 位置 | `agent_loop.py::_build_initial_message` | `internal/colony/goal_outcome.go::workerSeedUserMessage`（首条 user message，非 system） | 全段顺序测试同时断言 system 不含 goal block |

Python 参考侧的 section 顺序/分隔符由 `core/tests/test_agent_loop_prompting_cache.py::test_static_prompt_section_order_matches_worker_contract` 冻结；Go 侧的真实 LLM 请求由 `internal/colony/worker_prompt_test.go::TestWorkerPromptAssemblesAllContextPartsInUpstreamOrder` 捕获并断言同一顺序。

## 1. 命令与原始结果

以下命令均在 `/Users/mac/hive/.wt/lane-prompt-p2` 执行，Go 命令的 cwd 为 `go_hive/go-hive`。

### 1.1 worker 真实 LLM 消息

```bash
go test ./internal/colony -run 'TestWorkerPrompt' -count=1 -v
```

```text
=== RUN   TestWorkerPromptCarriesBaseCatalogAndProtocolsToTheLLM
--- PASS: TestWorkerPromptCarriesBaseCatalogAndProtocolsToTheLLM (0.17s)
=== RUN   TestWorkerPromptAssemblesAllContextPartsInUpstreamOrder
--- PASS: TestWorkerPromptAssemblesAllContextPartsInUpstreamOrder (0.10s)
=== RUN   TestWorkerPromptPicksUpCatalogReloadMidRun
--- PASS: TestWorkerPromptPicksUpCatalogReloadMidRun (0.17s)
=== RUN   TestWorkerPromptWithAbsentCatalogReachesTheLLMUnchanged
--- PASS: TestWorkerPromptWithAbsentCatalogReachesTheLLMUnchanged (0.10s)
PASS
ok  	github.com/shark2202/go_hive/go-hive/internal/colony	3.975s
```

### 1.2 loop 每轮刷新

```bash
go test ./internal/agentloop -run 'TestExecuteTurn|TestJoinSystemPromptParts' -count=1 -v
```

```text
--- PASS: TestExecuteTurnRefreshesSystemPromptFromProvider (0.00s)
--- PASS: TestExecuteTurnLeavesSystemPromptAloneWithoutProvider (0.00s)
--- PASS: TestExecuteTurnKeepsSystemPromptWhenProviderPanics (0.00s)
--- PASS: TestJoinSystemPromptPartsMatchesUpstreamAssembly (0.00s)
PASS
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	1.773s
```

### 1.3 queen static prompt 回归

```bash
go test ./internal/server -run 'TestQueenStaticPrompt' -count=1 -v
```

```text
--- PASS: TestQueenStaticPromptGoldenUnaffectedByLoopPromptRefresh (0.00s)
--- PASS: TestQueenStaticPromptMatchesPythonReference (0.01s)
--- PASS: TestQueenStaticPromptUsesThePhaseBase (0.00s)
--- PASS: TestQueenStaticPromptDefaultsToIndependentPhase (0.01s)
--- PASS: TestQueenStaticPromptRendersConnectedCredentials (0.00s)
PASS
ok  	github.com/shark2202/go_hive/go-hive/internal/server	0.508s
```

### 1.4 Python 参考 section 顺序

```bash
uv run --no-project python -m pytest core/tests/test_agent_loop_prompting_cache.py -q
```

```text
....                                                                     [100%]
4 passed in 0.43s
```

### 1.5 四包整跑

```bash
go test ./internal/agentloop ./internal/colony ./internal/server ./internal/skills -count=1
```

```text
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	9.679s
ok  	github.com/shark2202/go_hive/go-hive/internal/colony	33.390s
ok  	github.com/shark2202/go_hive/go-hive/internal/server	40.036s
ok  	github.com/shark2202/go_hive/go-hive/internal/skills	5.016s
```

该命令在修复无关的 server 测试同步问题后连续执行 4 次（`four-package-2.log` … `four-package-5.log`），均为 `exit=0`。修复前的两次整跑分别出现 `internal/colony` 包级 FAIL（`tail` 截断了测试名，未能复现）与 `internal/server::TestChatRuntimeReviewSoulSedimentStagesProposal`（`SaveProposal` 的临时文件被 `os.ReadDir` 当成就绪信号）；后者已改为轮询 `soul.PendingProposal`，见单独 commit。

### 1.6 parity 注解门禁

```bash
bash scripts/check_parity.sh
```

```text
TOTAL                                       7032       7032        0

check_parity: OK — 7032 个测试全部带有 parity 注解或豁免说明。
```

```bash
bash scripts/check_parity_targets.sh
```

```text
test parity refs: 5427 checked, 0 missing files, 0 missing tests, 1425 shorthand/prose
prod parity refs: 2550 checked, 0 missing files, 0 missing symbols, 146 shorthand/prose
parity refs checked: 7977  missing: 0
check_parity_targets: OK
```

## 2. 例外与残余

- queen DM / colony-bound queen chat 走 `chatQueenStaticPrompt` 是有意 bypass；`TestQueenStaticPromptGoldenUnaffectedByLoopPromptRefresh` 固定其 golden 不被通用 builder 重建。
- fork 出的 worker 的 `identity_prompt` / `memory_prompt` 为空（`worker_definition.go` 写空串），与 Python `_build_worker` 不设置这两个上下文字段的行为一致；builder 已消费这两个字段，非空时按序拼入。
- catalog 正文逐字由 `INV-PROMPT-01` 的 catalog golden 覆盖；本项只断言 section 存在与顺序。
- 不宣称其他 AgentLoop 使用者（如自定义 embedding）自动刷新：Go 的刷新钩子显式 opt-in，worker 生命周期已接线。
