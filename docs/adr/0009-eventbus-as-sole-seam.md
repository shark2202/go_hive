# ADR-0009 事件总线是跨层唯一接缝（零内部依赖）

- 状态：Accepted
- 日期：2026-12-18

## Context

Worker 的产出要回到 Queen、要推给前端 SSE、要写入运行日志；如果每对生产者/消费者都直连，
`agentloop` 就得认识 `colony` 和 `server`，依赖方向会从「只向下」变成网状，
单元测试也会被迫构造整条链。

## Decision

所有跨层通知走 `internal/eventbus`，且该包**不 import 任何其它内部包**（纯叶子）。
生产方只发布事件，消费方按 `stream` / `node` / `execution` / `colony` 四个维度过滤订阅。
`agentloop` 因此不需要认识 `colony` 或 `server`；需要观测进度的宿主实现
`LoopObserver` 等小接口，把事件投到自己的总线上。

## Consequences

收益：依赖图保持单向，`agentloop` 可在没有 colony 的场景下独立测试；新增消费者不改生产方。
事件总线成为全系统最稳定的契约面。

代价：事件契约变更影响面广；事件是「发出去就不管」的，可靠性要靠历史缓冲与日志文件，
而不是调用方确认；调试跨层问题时需要同时看事件流与代码路径。

## Evidence

- `internal/eventbus/`（`bus.go` 无内部 import）
- `internal/agentloop/types.go`（`LoopObserver` 等观测接口）
- `internal/colony/runtime_publish.go`
- `internal/server/chat_stream.go`
