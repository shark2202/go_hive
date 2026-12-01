# `task_create(new_colony=true)` 门禁与 Go 侧 sink 缺口

范围：only 结论与证据，不含代码改动。仓库根 `go_hive`（Go）/ `hive`（Python）。

## 1. 它不是工具，是合成拦截

两侧都在 executor 之前拦下这次调用，payload 走 `TurnResult`：

- Go：`internal/agentloop/colony_dispatch.go:111-119` `interceptColonyDispatch`
- Python：`core/framework/agent_loop/agent_loop.py:5178` `elif tc.tool_name == "task_create" and tc.tool_input.get("new_colony") is True:`

因此「能否触发」要分三层看，三层全过才弹 Create Colony 弹窗。

## 2. 三层门禁

### 2.1 模型可见性（相位决定字段）

`internal/cli/session_tools_task_pivot.go:43-59`：`record.ColonyID == ""` → `enableTaskPivot`（`new_session`）；否则 → `enableColonyTaskPivot`（`new_colony`）。同一相位只暴露一个 pivot 字段。

### 2.2 运行时门禁（顺序）

`internal/agentloop/colony_dispatch.go:195-260` `interceptNewColonyPivot`：

| # | 条件 | 失败表现 |
|---|---|---|
| 1 | `agentCtx.StreamID == "queen"` | `ColonyPivotQueenOnlyError` |
| 2 | live phase 为空或 `colony` | `ColonyPivotPhaseErrorFormat`（带当前相位） |
| 3 | `goal` 非空 | `ColonyPivotGoalError` |
| 4 | `handoff` 非空 | `ColonyPivotHandoffError` |
| 5 | `tasks` 非空数组 | `ColonyPivotTasksError` |
| 6 | sink 不否决 | sink 返回的文本作 `ERROR: ...` |

参数类型：Go `:114` 断言 `.(bool)`，Python `is True` 身份比较 —— 传 `"true"` / `1` 两侧都不认（一致）。

### 2.3 host 侧兑现

- park 时挂 `pending_colony_pivot`：`internal/server/chat_colony_dispatch.go:35-42`
- accept 路由查 `HasPendingColonyPivot()`：`internal/server/routes_session_colony.go:218`
- colony 相位无 pending pivot → 409：`internal/cli/colonyfork/loader_fork.go:53-63`
- 源 queen executor 不在 / 正在初始化 → 503：`internal/cli/colonyfork/pivot_lean.go:161` `validateSiblingSourceQueen`
- 新建成功置 `ForkKickoffPending = true`：`colony_pivot_lean.go:134`

## 3. 为什么这么设计（代码注释给出的理由）

- **拦截而非执行器**：弹窗等用户可达数分钟，`tool_call_timeout_seconds` 为 60s，放执行器里会被 `asyncio.wait_for` 取消并向 queen 报工具超时。Python 注释记录现场：`agent_loop.py:5182-5194`，linkedin_4 session 20260519，queen 转而自己做越界工作。
- **queen-only**：worker 不产 colony。
- **colony-only**：DM 相位已有 `new_session` 与 `suggest_colony`，同相位不应有两个 pivot。
- **goal/handoff/tasks 必填**：新 colony 不继承任何东西；无 handoff 的新 queen 无从开始，`tasks` 是 `seedSiblingTaskPlan` 灌入的计划。

## 4. 缺口：Go 的 pivot sink 没有状态级否决

Python `core/framework/server/queen_orchestrator.py:50-64` 的 sink 有两个否决：

1. `session.fork_kickoff_pending` 为真 → 拒绝 pivot（防止 A→B→C 链式分叉，handoff 里的分歧检测可能在新 colony 的合成 kickoff 轮再次触发）
2. `session.pending_colony_pivot` 已存在 → 拒绝再开弹窗（一个 session 同时只允许一个）

Go 对应实现 `internal/server/chat_colony_dispatch.go:20-31` `sinkColonyPivot` 无条件 `return ""`，注释自陈「this runtime has no fork-kickoff guard to apply」。

但字段本身在 Go 是存在的，且被完整地设置与清除，只是**从未被读作否决条件**：

- 定义：`internal/server/session.go:82-87`
- 置 true：`internal/cli/colonyfork/pivot_lean.go:134`、`internal/server/session_fork_handoff.go:209`
- 置 false：`internal/server/chat_routes.go:98-99`、`internal/server/adapters_channels.go:143`
- 读作门禁：**无**

### 覆盖精确定位（避免误判为「机制坏了」）

机制本身是通的，且有用例：

- `internal/agentloop/colony_dispatch_test.go:340` `TestTaskCreateNewColonySinkVetoSkipsThePopup` —— 注入一个返回否决文本的 sink，断言弹窗不弹、`PendingColonyPivot` 为空、模型收到 `ERROR: ...`。**机制已测。**
- `internal/agentloop/colony_dispatch_test.go:199/249` —— 五道运行时门禁均已覆盖（`queen_only`、`colony_phase_only`、`goal`、`handoff`、`tasks`、`empty_tasks`）。

缺的是**生产侧接线**，不在机制：

- `sinkColonyPivot` 在全部 `*_test.go` 中零引用（`grep -rn "sinkColonyPivot" --include=*_test.go` 无输出）。
- `ForkKickoffPending` 的用例只覆盖「清除」（`internal/server/chat_routes_supersession_test.go:44` `TestChatClearsForkKickoffPending`、`:22` 被 superseded 时不得清除），无一条覆盖「被 fork 的 colony 上 pivot 应被否决」。

即：通道建好了，夹具证明通道能用，但真正插进去的那个函数返回恒空。

### 后果

- 刚 fork 出的 colony 在合成 kickoff 轮可再次 pivot → 链式分叉，Python 侧被明确挡住。
- 同 session 连续两次调用会静默覆盖 stash（`rememberPendingColonyPivot` 直接赋值），而不是告知模型「弹窗已开着等用户」，模型会以为自己成功了。

### 修复方向（未实施）

让 `sinkColonyPivot` 读 `r.deps.Session.ForkKickoffPending` 与 `HasPendingColonyPivot()`，按 Python 两段文案否决。两处状态均已在结构体内，不涉及跨包类型变更（`PivotPayloadSink` 当前是 `any`，`colonyPivotSinkVeto` 已支持 `func(map[string]any) string` 形状）。同时补一条 pinning test，锚点 `framework/server/queen_orchestrator.py::_make_pivot_payload_sink`。

## 5. 复现验证

```
go test ./internal/agentloop/ -run 'TestTaskCreateNewColony|TestSuggestColony' -v
go test ./internal/server/  -run 'ForkKickoff|Supersession'
```

实测结果（2026-11-24）：agentloop 10 个用例全 PASS；server 侧 PASS。说明缺口是**未被实现的行为**，不是实现错误 —— 现有断言全绿，因为它们从未断言过 Python 的那两条否决。

注意：用 `-run ColonyDispatch` 会得到 `[no tests to run]`，用例名里没有这个词干，不要据此判断用例通过。
