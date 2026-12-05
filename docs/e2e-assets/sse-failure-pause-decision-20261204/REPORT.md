# execution_failed / execution_paused 公共保留决策 — 2026-12-04

## 结论

**不把 `execution_failed` / `execution_paused` 加入 SSE/history 的公共投影。**

它们与已隐藏的 4 个 Go-only per-turn lifecycle 帧不属于同一类：

- `execution_failed` 携带 Go chat 失败文案，是当前公共 SSE/history 中该文案的唯一载体；隐藏会让失败从 UI 消失。
- `execution_paused` 当前没有 Go chat 生产者；一旦出现，其 reason 也是用户可见文本。

## 上游依据

- 上游 queen 直接运行 `AgentLoop`，没有 ExecutionManager：`core/framework/server/queen_orchestrator.py:1511-1514`, `:2014`
- 上游 `execution_failed` / `execution_paused` 只由 ExecutionManager 的 graph entry-point 流发布：`core/framework/host/execution_manager.py:822-848`, `:906-921`, `:954-955`
- 上游交互式 queen 失败路径发布可见错误 `client_output_delta` 并 park，而不是 `execution_failed`：`core/framework/agent_loop/agent_loop.py:2348-2363`
- Go chat 的 `execution_failed` 由 `chatTurnEmitter.executionFailed` 发布：`internal/server/chat_turn_emitter.go:444-455`；前端在 `frontend/src/lib/chat-helpers.ts:276-303` 渲染为 system bubble
- 事件注册表为 dashboard 路径登记了 `execution_failed`：`contracts/event-taxonomy/extensions.json`

## 证据

- 新测试：`TestFailureAndPauseFramesStayPublic`（live predicate）
- history boundary 增加 `execution_failed` / `execution_paused` 用例
- 完整 `make ci`：**rc=0**，7,106 tests，C1–C14 PASS，coverage 141 rows / 11 gaps

提交：

```text
86b37ac81 test(sse): pin failure/pause frames outside the public projection
```

## 后续条件

如果 Go chat runtime 以后发布上游同形的 visible-error `client_output_delta` 并记录 assistant error 消息，才能讨论把 `execution_failed` 投影出公共面；`execution_paused` 若出现 Go chat 生产者，同样需要重新判定。
