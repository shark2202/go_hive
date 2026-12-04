# SSE public projection — 2026-12-04

## 目标

关闭 Go chat 会话在公共 session SSE/replay 上暴露的 4 个 Go-only per-turn lifecycle 帧：

- `execution_started`
- `execution_completed`
- `node_loop_started`
- `node_loop_completed`

上游的 queen persistent loop 只在会话开始时发布一次 `node_loop_started`；`execution_*` 来自 graph ExecutionManager。Go chat runtime 的每回合 execution/node-loop 帧继续保留在内部 bus、snapshot 和 `events.jsonl`，供内部消费者使用。

## 实现

- `go_hive/go-hive/internal/server/chat_routes.go`
  - 增加 `isGoOnlyChatTurnLifecycle` 边界。
  - 同时过滤 live subscription 与 replay。
- `go_hive/go-hive/internal/server/chat_turn_emitter.go`
  - 注明内部 emission 仍然必需，防止后续误删。
- `go_hive/go-hive/internal/server/chat_session_projection_test.go`
  - live、replay、boundary 三组测试。
- 两个既有 SSE 测试把终止帧从 `execution_completed` 改为上游可见的 `client_input_requested`。

## 验证

```bash
cd /Users/mac/hive/go_hive/go-hive
go test -count=1 -timeout 180s ./internal/server ./internal/eventbus
```

结果：

```text
ok  github.com/shark2202/go_hive/go-hive/internal/server  25.276s
ok  github.com/shark2202/go_hive/go-hive/internal/eventbus  0.895s
```

完整门禁：

```bash
env -u HIVE_HOME make ci
```

结果：**rc=0**，C1–C14 全 PASS；C12 `true_gap 0`；OpenAPI 226 operations / 181 paths；consistency evidence 322/322 OK。

代码提交：

```text
972d3d054 fix(sse): project Go-only per-turn lifecycle frames out of public feed
```

## 剩余项

本 lane 只关闭公共 SSE/replay 的 4 帧：

- stop 尾 `loop_state_changed`
- keepalive 发送相位
- 9 条值级异常
- 每回合 `execution_failed` / `execution_paused` 的公共暴露
- `/events/history` 仍返回 `events.jsonl` 中的内部 per-turn 帧，未做公共投影

因此不能把整个 SSE 维度标记为完全对齐。
