# SSE history public projection — 2026-12-04

## 目标

关闭公共 `/api/sessions/{session_id}/events/history` 对 4 个 Go-only per-turn lifecycle 帧的暴露：

- `execution_started`
- `execution_completed`
- `node_loop_started`
- `node_loop_completed`

内部 `events.jsonl` 和 event bus 保持不变；公共 SSE/replay 与 history 使用同一个投影谓词。

## 实现

- `internal/server/routeseventshistory/routes_events_history.go`
  - 在反向扫描和页选择阶段过滤隐藏帧。
  - `total` 只统计可见事件；cursor 页仍返回 `total = -1`。
  - `start_index` / `seq` 使用可见事件集合的 1-based 位置。
  - 当没有更早的可见事件时，`start_offset` 归零，避免隐藏帧前缀产生 phantom page。
- `internal/server/chat_routes.go`
  - SSE/replay 复用 `routeseventshistory.IsGoOnlyChatTurnLifecycle`，两个公共边不再各自维护谓词。
- 新增测试：交错隐藏帧、边界、全隐藏日志、cursor 连续性、隐藏前缀、窗口扩大。

## 验证

```bash
cd /Users/mac/hive/go_hive/go-hive
go test -count=1 -timeout 180s ./internal/server/... 
```

结果：PASS。

完整门禁：

```bash
env -u HIVE_HOME make ci
```

结果：**rc=0**，C1–C14 全 PASS，7,104 tests，consistency evidence 322/322，coverage registry 141 rows / 11 known gaps。

提交：

```text
e7f0a9f64 fix(sse): hide Go-only per-turn lifecycle frames in events history
f3a596ebf fix(sse): avoid phantom history page from hidden prefix
19f2cdaa0 docs(sse): refresh coverage after history projection test
```

## 剩余项

- stop 尾 `loop_state_changed`
- keepalive 发送相位
- 9 条值级异常
- 每回合 `execution_failed` / `execution_paused` 的公共暴露
