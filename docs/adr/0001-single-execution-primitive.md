# ADR-0001 全系统只有一个执行原语 `AgentLoop`

- 状态：Accepted
- 日期：2026-12-18

## Context

系统里有三种角色：独立 Queen（长会话、近乎无限回合、大上下文）、Colony 里的 Worker
（3 个工作回合 + 1 个宽限回合、生命周期预算 200）、以及 SDK 用户自己构造的 agent。
如果每种角色写一套循环，那么压缩、停顿检测、工具预算、游标持久化、judge 验收这五件事
就要各实现一遍，且会在三个地方产生不一致的边界行为。

## Decision

只保留一个执行原语 `agentloop.AgentLoop`。角色差异只体现在 `LoopConfig` 上：

| 角色 | 迭代上限 | 工具预算（软/硬） | 宽限轮 |
| --- | --- | --- | --- |
| 通用 | 50 | 30 / 50 | 0 |
| Queen | 999,999 | 30 / 150 | 0 |
| Colony Queen | 999,999 | 50 / 500 | 0 |
| Worker | 3 + 1 | 30 / 90，生命周期 200 | 1 |

宽限轮内只允许 `report_to_parent` / `tracker_upsert` / `task_update` 三个终止型工具。

## Consequences

收益：上面五件事只实现一次，行为在三种角色间天然一致；新增角色只需给一份配置。

代价：`AgentContext` 承担了所有角色的可选能力，字段数超过 40 个，其中约 20 个是可空的
provider 回调，编译期无法约束「哪个角色该填哪些」。新增能力倾向于往这个结构体里加字段，
而不是新增抽象。公开 SDK（`hive/` 包）明确不导出这些高级 hook，正是这个代价的体现。

## Evidence

- `internal/agentloop/loop.go`（`AgentLoop`、`ExecuteTurn`）
- `internal/agentloop/loop_config.go`（`DefaultLoopConfig` / `QueenLoopConfig` / `ColonyQueenLoopConfig`）
- `internal/colony/worker_loop_config.go`（`BuildWorkerLoopConfig`）
- `internal/agentloop/types.go`（`AgentContext`）
