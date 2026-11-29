# C12 残余处置：33 = 23 partial + 10 out_of_scope

- 日期：2026-11-30
- 车道：`lane/c12-residuals`（worktree `/Users/mac/hive/.wt/lane-c12-residuals`，base `0c5dcfa39`）
- 范围：`contracts/module-inventory.json` 当前账本 273 = **240 ported / 23 partial / 10 out_of_scope / 0 unported**
- 2026-11-30 追记：`conversation_judge` Level 2b 已由 `lane/conversation-judge` 实现，`conversation_judge.py` 从 partial/true_gap 转为 ported，true_gap 归零。
- 目标：每条 partial/out_of_scope 只留一个处置 verdict，并带 Python + Go 双锚点；不再有未说明的泛化 `partial`

## 0. 判定口径

| verdict | 含义 | 默认动作 |
|---|---|---|
| `graph_era` | 只服务 Python 图执行宿主（Go 不实现该层） | 关闭，不排期 |
| `surface_reexport` | 仅 Python 包 `__init__`/re-export 面，Go 以包导出顶替 | 关闭，不排期 |
| `dead` | 死代码、重复定义或无独立行为的 plumbing，行为由其它文件承担 | 关闭；可另行清理 |
| `reference_no_op` | 参考侧本身无生产行为（no-op/逐字重复/schema-only） | 关闭，Go 无工作可做 |
| `call_chain` | Go 有对应物，但剩余分支/协议未接线或存在有界差异 | 决定：接受差异并登记，或立 bounded 实现项 |
| `true_gap` | 有明确 Python 生产行为、Go 无等价实现 | 立实现项（本 lane 不实现） |

## 1. 结论（33/33 已分类）

- 33 条残余全部有唯一 verdict：`call_chain` 4、`surface_reexport` 7、`dead` 4、`graph_era` 15、`reference_no_op` 3、`true_gap` 0。
- `partial` 23 = graph_era 5 + surface_reexport 7 + dead 4 + call_chain 4 + reference_no_op 3。
- `out_of_scope` 10 = graph_era 10。
- `true_gap` 已归零：`core/framework/orchestrator/conversation_judge.py` 的 Level 2b 协议已由 `internal/agentloop/conversation_judge.go` 实现（commit `3f6c05597`）。
- 本 lane 只做分类/登记/报告；未实现任何产品功能，未改 Makefile、依赖或门禁基线。

## 2. 逐条处置

### call_chain（有对应物，剩余分支/协议未接线或有界差异） — 4

| 模块 | status | Python anchor | Go anchor | 理由 / 处置 |
|---|---|---|---|---|
| `core/framework/agent_loop/agent_loop.py` | partial | `core/framework/agent_loop/agent_loop.py:722` | `go_hive/go-hive/internal/agentloop/loop.go:84` | Go loop.go 自述只覆盖 AgentLoop 的 subset（非后台、非 preflight 的 _execute_tool 路径）；preflight/reminder/持久化分支仍在 Python 侧。 |
| `core/framework/agent_loop/internals/judge_pipeline.py` | partial | `core/framework/agent_loop/internals/judge_pipeline.py:104` | `go_hive/go-hive/internal/agentloop/judge.go:218` | Level 2 implicit output-key gate 已移植到 judge.go implicitOutputKeyVerdict；Level 2b 已由 `internal/agentloop/conversation_judge.go` 实现（2026-11-30），剩余仅是 Level 2 implicit gate 的其余分支。 |
| `core/framework/agents/queen/agent.py` | partial | `core/framework/agents/queen/agent.py:31` | `go_hive/go-hive/internal/agentloop/loop_config.go:304` | colony 相位 loop 配置已移植为 ColonyQueenLoopConfig；残余是 queen_goal 的 Goal/GoalContext 面在 Go DM queen 无对应对象与 goal_context 注入。 |
| `core/framework/utils/text.py` | partial | `core/framework/utils/text.py:6` | `go_hive/go-hive/internal/server/routes_colonies.go:498` | humanize_slug 行为已移植为 humanizeSlug；仅因 C12 跨文件调用规则不命中（唯一引用在定义文件内）保留 partial，无行为缺口。 |

### surface_reexport（仅包 re-export/__init__ 面） — 7

| 模块 | status | Python anchor | Go anchor | 理由 / 处置 |
|---|---|---|---|---|
| `core/framework/__init__.py` | partial | `core/framework/__init__.py:31` | `go_hive/go-hive/internal/agentloop/loop.go:85` | 顶层包只有 _EXPORTS 惰性 re-export；Go 以 agentloop/colony/agents 包的静态导出顶替，无独立行为单元可移植。 |
| `core/framework/agent_loop/__init__.py` | partial | `core/framework/agent_loop/__init__.py:8` | `go_hive/go-hive/internal/agentloop/types.go:99` | 包初始化只做类型 re-export + __getattr__；Go 对应 agentloop 包的 AgentSpec/AgentContext/LoopConfig 导出。 |
| `core/framework/agents/queen/__init__.py` | partial | `core/framework/agents/queen/__init__.py:3` | `go_hive/go-hive/internal/queen/identity.go:85` | 仅 re-export agent.py/config.py 的名字；Go 以 queen/identity.go 与 colony/worker_definition.go 导出顶替。 |
| `core/framework/credentials/__init__.py` | partial | `core/framework/credentials/__init__.py:43` | `go_hive/go-hive/internal/credentials/store.go:19` | 整包 re-export；Go 以 internal/credentials 包的 CredentialStore/Models/Provider/Storage 导出顶替。 |
| `core/framework/host/__init__.py` | partial | `core/framework/host/__init__.py:31` | `go_hive/go-hive/internal/eventbus/bus.go:72` | 仅 _EXPORTS 懒 re-export；Go 以 colony/runtime.go、eventbus/bus.go、colony/worker.go 导出顶替。 |
| `core/framework/llm/__init__.py` | partial | `core/framework/llm/__init__.py:3` | `go_hive/go-hive/internal/llm/provider.go:40` | provider/stream 事件 re-export；Go 以 internal/llm 的 Provider/stream_events/anthropic/mock 导出顶替。 |
| `core/framework/orchestrator/__init__.py` | partial | `core/framework/orchestrator/__init__.py:7` | `go_hive/go-hive/internal/schemas/goal.go:171` | 仅 __getattr__ re-export 图类型与 Goal；图类型属 graph_era，Goal 由 schemas/goal.go 承载。 |

### dead（死代码/重复定义/无独立行为 plumbing） — 4

| 模块 | status | Python anchor | Go anchor | 理由 / 处置 |
|---|---|---|---|---|
| `core/framework/agents/__init__.py` | partial | `core/framework/agents/__init__.py:8` | `go_hive/go-hive/internal/queen/static_prompt.go:99` | list_framework_agents 全库无调用方；Go 不扫目录枚举，框架 agent 面由 queen/static_prompt 与 colony worker 定义承载。 |
| `core/framework/agents/queen/config.py` | partial | `core/framework/agents/queen/config.py:25` | `go_hive/go-hive/internal/pipeline/stage_llm_provider.go:15` | 有效行为（模型回退）已在 stage_llm_provider.go 移植；RuntimeConfig/AgentMetadata 仅包内 re-export，无运行时调用方。 |
| `core/framework/tasks/tools/register.py` | partial | `core/framework/tasks/tools/register.py:37` | `go_hive/go-hive/internal/tasks/register.go:10` | Go RegisterTaskTools helper 无生产调用方；同一注册行为由 toolcatalog/tasktools.go、colony/worker_task_tools.go、colony/overseer_tools.go 三处 bindings 承担。 |
| `core/framework/tools/queen_lifecycle/context.py` | partial | `core/framework/tools/queen_lifecycle/context.py:18` | `go_hive/go-hive/internal/server/queen_lifecycle_tools.go:68` | Python 工具共享 dataclass 无独立行为；Go 用 QueenLifecycleBinding 方法接收者直取会话状态与 meta。 |

### graph_era（只服务 Go 不实现的 Python 图宿主） — 15

| 模块 | status | Python anchor | Go anchor | 理由 / 处置 |
|---|---|---|---|---|
| `core/framework/credentials/setup.py` | partial | `core/framework/credentials/setup.py:628` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | load_agent_nodes 已移植并接 check-agent；CredentialSetupSession 仅由 graph loader 的 preload_validation 调用，run_credential_setup_cli 无生产调用方——残余只服务图宿主/死导出。 |
| `core/framework/credentials/validation.py` | partial | `core/framework/credentials/validation.py:576` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | ValidateAgentCredentials/ComputeUnavailableTools 已移植；build_setup_session_from_error/_status_to_missing 仅被 graph loader preload_validation 调用，ComputeUnavailableTools 的唯一 Python 调用方是 graph legacy queen 工具。 |
| `core/framework/host/agent_host.py` | out_of_scope | `core/framework/host/agent_host.py:73` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | AgentHost 是图 host 组合根，构造 GraphSpec 并跑图；Go 组合根 host.go 直接组合 colony runtime，不是图 host 移植。 |
| `core/framework/host/execution_manager.py` | partial | `core/framework/host/execution_manager.py:137` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | 只移植了 chat_turn_emitter 的事件片段；图执行主循环、checkpoint、node_worker 仍只在 Python 图宿主。 |
| `core/framework/host/isolation.py` | partial | `core/framework/host/isolation.py:6` | `go_hive/go-hive/internal/schemas/agent_config.go:290` | Go 只保留 IsolationLevel 字符串字段；三值枚举校验与图宿主缓冲语义只服务 Python 图执行面。 |
| `core/framework/host/shared_state.py` | out_of_scope | `core/framework/host/shared_state.py:23` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | SharedBufferManager 是图宿主 execution teardown 的 stub；Go 无图宿主。 |
| `core/framework/loader/preload_validation.py` | out_of_scope | `core/framework/loader/preload_validation.py:38` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | validate_graph_structure 只服务图 loader 的 GraphSpec 预检；Go loader 停在构造 AgentLoader/GraphSpec 之前。 |
| `core/framework/orchestrator/checkpoint_config.py` | out_of_scope | `core/framework/orchestrator/checkpoint_config.py:9` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | CheckpointConfig 只被图 host/orchestrator 使用；Go 无 CheckpointConfig（grep 0 命中）。 |
| `core/framework/orchestrator/context.py` | out_of_scope | `core/framework/orchestrator/context.py:40` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | GraphContext 只在图引擎内使用；Go loop 用 AgentContext，无图级缓冲。 |
| `core/framework/orchestrator/edge.py` | out_of_scope | `core/framework/orchestrator/edge.py:50` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | GraphSpec/NodeSpec/Edge 与 safe_eval 接线是图引擎面；Go colony 取 AgentSpec+Goal。 |
| `core/framework/orchestrator/node.py` | partial | `core/framework/orchestrator/node.py:85` | `go_hive/go-hive/internal/agentloop/message.go:355` | find_json_object 已移植到 message.go；NodeSpec/NodeContext/节点语义只属图引擎，Go 用 AgentContext/AgentSpec。 |
| `core/framework/orchestrator/node_worker.py` | out_of_scope | `core/framework/orchestrator/node_worker.py:111` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | NodeWorker 唯一调用方是图引擎 orchestrator.py:1230；Go 无节点级 worker 执行器。 |
| `core/framework/orchestrator/orchestrator.py` | out_of_scope | `core/framework/orchestrator/orchestrator.py:115` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | Orchestrator 图执行引擎只被 graph host 引用；w201 已删除无生产导入方的 Go 孤岛 internal/orchestrator。 |
| `core/framework/orchestrator/safe_eval.py` | out_of_scope | `core/framework/orchestrator/safe_eval.py:318` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | safe_eval 唯一调用方是图引擎 edge.py:33；Go 无图执行器。 |
| `core/framework/orchestrator/validator.py` | out_of_scope | `core/framework/orchestrator/validator.py:27` | `go_hive/go-hive/internal/agents/agent_spec.go:9` | OutputValidator 只由图引擎 orchestrator.py:32 调用；Go 无图执行器。 |

### reference_no_op（参考侧本身无生产行为） — 3

| 模块 | status | Python anchor | Go anchor | 理由 / 处置 |
|---|---|---|---|---|
| `core/framework/cloud_sync_hooks.py` | partial | `core/framework/cloud_sync_hooks.py:20` | `go_hive/go-hive/internal/server/routes_queens.go:84` | 本检出无 core/framework/cloud_sync.py，schedule_push 的 import 异常被吞后直接 return；Go SchedulePush 留 nil seam 同样空转，无可观察行为差异。 |
| `core/framework/orchestrator/goal.py` | partial | `core/framework/orchestrator/goal.py:49` | `go_hive/go-hive/internal/schemas/goal.go:54` | 与 schemas/goal.py 逐字重复的 Goal 定义；Go 只有一份 schemas/goal.go，无独立行为可移植。 |
| `core/framework/schemas/goal.py` | partial | `core/framework/schemas/goal.py:31` | `go_hive/go-hive/internal/schemas/goal.go:192` | weight=0/context 键序/id 校验已对齐（weightSet、OrderedMap、requireFields）；唯一差异是 Go 在 worker 完成时执行 metric 的 Parity-exempt 扩展（goal_eval.go:141），无 Python 行为缺失。 |

### true_gap（有明确 Python 生产行为、Go 无等价实现） — 0

原唯一项 `core/framework/orchestrator/conversation_judge.py` 已于 2026-11-30 由 `lane/conversation-judge` 实现，状态改为 ported；不再计入 residual。

## 3. 本轮修正的过期依据

锚点审计发现 6 条旧 basis/note 与当前树不符，已随 residual 一并修正（status 计数不变）：

| 模块 | 旧说法 | 当前树证据 |
|---|---|---|
| `agent_loop/agent_loop.py` | note 称隐式判官未覆盖 | `go_hive/go-hive/internal/agentloop/judge.go:218 implicitOutputKeyVerdict` 已实现 Level 2 隐式 gate |
| `agent_loop/internals/judge_pipeline.py` | basis 称缺 Level 2 implicit judge | 同上；剩余差异改为 Level 2b `conversation_judge.py` 协议 |
| `agents/queen/agent.py` | note 称 colony 相位 loop 变体未移植 | `go_hive/go-hive/internal/agentloop/loop_config.go:304 ColonyQueenLoopConfig`，caller `internal/colony/overseer_loop_config.go:19` |
| `schemas/goal.py` | 旧 note 列 weight=0/context 键序/id 校验三处差异 | `goal.go:54 EffectiveWeight`（weightSet）、`OrderedMap.Keys()`、`goal.go:296 requireFields` 已对齐；唯一差异是 `goal_eval.go:141` 的 Parity-exempt Go 扩展 |
| `credentials/setup.py` | note 称交互式 setup CLI 未移植（像产品缺口） | `CredentialSetupSession` 仅被 graph loader `preload_validation.py:91-93` 调用；`run_credential_setup_cli` 无生产调用方 |
| `credentials/validation.py` | note 称 spawn preflight 尚未接线 | `build_setup_session_from_error` 仅 graph loader 调用；`ComputeUnavailableTools` 唯一 Python caller 是 graph legacy queen 工具；非图 spawn 已由 colony credential filter 承担 |

## 4. 数据与校验

- `contracts/module-inventory.json`：33 条 partial/out_of_scope 各带 `residual{kind,python_anchor,go_anchor,reason}`；顶层新增 `residual_vocabulary` / `residual_rules`。
- `scripts/check_module_inventory.py`：`--check` 现在拒绝缺 residual、非法 kind、锚点越界/指向注释、reason 过短；`--self-test` 新增“删除 residual 必须 FAIL”探针。
- `scripts/gen_module_inventory.py`：新增 `RESIDUAL` 表，重建账本时携带 33 条处置（与 `CURATED` 同一模式）。
- `scripts/check_c12_residuals.py`：从账本复算 33 条 verdict/锚点，与生成器 `RESIDUAL` 表逐条比对，并与本报告机器标记、逐条清单对账。

## 5. 命令与原始结果

```text
== check_module_inventory --check ==
module-inventory: total=273 registered=273 unregistered=0 ported=240 partial=23 out_of_scope=10 unported=0 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0)
verdict=PASS
rc=0

== check_module_inventory --self-test ==
[self-test] baseline registry: PASS (module-inventory: total=273 registered=273 unregistered=0 ported=240 partial=23 out_of_scope=10 unported=0 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0))
[self-test] injected unregistered core/framework/utils/zz_module_inventory_probe.py: PASS -- rejected
[self-test] probe cleanup: PASS -- clean tree again
[self-test] deleted registry entry core/framework/orchestrator/goal.py: PASS -- reported unregistered
[self-test] invalid status 'probably-ported': PASS -- rejected
[self-test] broken Go anchor on ported entry: PASS -- rejected
[self-test] same-name-but-unwired Go file promoted to ported: PASS -- rejected
[self-test] python anchor on a document line: PASS -- rejected
[self-test] residual dropped from core/framework/__init__.py: PASS -- rejected
self-test: PASS (8 probes, tree restored)
rc=0

== check_c12_residuals ==
c12-residuals: total=273 partial=23 out_of_scope=10 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0)
verdict=PASS
rc=0

== gen_consistency_matrix --check ==
consistency-matrix: OK (25 packages / C12 {'out_of_scope': 10, 'partial': 23, 'ported': 240})
rc=0

== verify_consistency_evidence --check ==
consistency-evidence: OK — 322 entries ({'ok': 322}), 34 rows, 0 dangling refs
rc=0

== verify_consistency_evidence --codegraph --check ==
consistency-evidence: OK — 322 entries ({'ok': 322}), 34 rows, 0 dangling refs
  codegraph: 13 symbols checked, 13 ok
rc=0

== make -C go_hive/go-hive module-inventory-check ==
module-inventory: total=273 registered=273 unregistered=0 ported=240 partial=23 out_of_scope=10 unported=0 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0)
verdict=PASS
rc=0
```

## 6. 阻塞与边界

- 按任务约束未跑 full `make ci`；只跑 C12 门禁、自检与 targeted consistency checks。
- `go_hive/scripts/gen_package_parity.py --check` 在 C12 lane 起始时曾因 `integration-surface` 快照漂移失败；合并 integration lane 后已重生成并在主树复跑 **OK**（866/866 anchors），不是当前阻塞。
- `scripts/gen_module_inventory.py` 全量重建当前不幂等（试跑得到 226 ported / 37 partial，而账本是 240/23），原因是 `go_hive/go-hive/hive/` 导出门面的同名文件被跨包 basename 启发式抢占；本 lane 未改这条启发式，账本继续按 `CURATED`/`RESIDUAL` 人工维护，重建修复另立 lane。
- `true_gap` 已归零：`orchestrator/conversation_judge.py` 由 `lane/conversation-judge` 实现（commit `3f6c05597`），状态改为 ported。

```text
== gen_package_parity --check (historical: before integration merge) ==
integration scope: machine_check.surface.missing_anchors must be 0; go_hive/docs/integration-surface.json digest does not match the live scan; run go_hive/scripts/gen_integration_surface.py; go_hive/docs/integration-surface.json tool count does not match the live scan
rc=1

== merged tree after integration + conversation-judge ==
gen_integration_surface.py --check: OK (866/866 anchors, 0 missing)
gen_package_parity.py: open_gaps=0; full CI wave-101 package parity: PASS

== gen_module_inventory --dry-run (non-idempotence probe) ==
files=273 ported=226 partial=37 out_of_scope=10 unported=0
  server           ported=41  partial=0   out_of_scope=0   unported=0
  agent_loop       ported=24  partial=5   out_of_scope=0   unported=0
  host             ported=16  partial=5   out_of_scope=2   unported=0
  credentials      ported=19  partial=3   out_of_scope=0   unported=0
  agents           ported=13  partial=6   out_of_scope=0   unported=0
rc=0
```

<!-- c12-residuals: {"call_chain": 4, "surface_reexport": 7, "dead": 4, "graph_era": 15, "reference_no_op": 3, "true_gap": 0} -->
