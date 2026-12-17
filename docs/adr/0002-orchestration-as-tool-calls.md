# ADR-0002 编排是运行时工具调用，不是 DAG

- 状态：Accepted
- 日期：2026-12-18

## Context

多 agent 编排有两种常见形态：显式图（节点、边、数据缓冲、拓扑调度）与隐式编排
（父 agent 在对话里直接派活，子 agent 的产出以消息形式回到父 agent 的上下文）。
图适合流程固定、需要静态校验的场景；对话内编排适合需求模糊、需要模型临场决定并行度的场景。

本系统的使用方式是「Queen 拿到一个目标，自己决定拆成几个 worker」。

## Decision

不做图。`ColonyRuntime` 只有「spawn N 个 worker → 让它们跑 → 收集结果」三件事，
没有节点、边、数据缓冲。Queen 调 `run_worker(tasks=[...])` 立即返回，worker 在后台跑，
完成后以 `SUBAGENT_REPORT` 事件回到 Queen 对话，表现为一个新回合。

worker 之间的协调不靠边，靠四块共享基底：Tracker（结果账本）、Task Plan（持久待办）、
Event Bus（事件回传）、Reminder Hub（定点注入上下文）。

## Consequences

收益：Queen 可以在运行时决定扇出宽度，不需要预先建模流程；新增一类任务不需要改图结构。

代价：没有静态可校验的流程定义，错误只能靠运行期反馈；并行度、预算、去重都要靠运行时
设施（`workerSlotGate`、`adaptiveBudget`、幂等缓存）来兜，而不是由调度器保证。

## Evidence

- `internal/colony/runtime.go`（`Spawn` / `SpawnBatch` / `WaitForWorkerReports`）
- `internal/colony/queen_tools.go`（`run_worker` 工具面）
- `internal/colony/worker_slots.go`（并发准入）
- `internal/colony/adaptive_budget.go`（自适应预算）
