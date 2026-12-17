# ADR-0006 韧性防线分层：停顿/死循环/预算/压缩断路器

- 状态：Accepted
- 日期：2026-12-18

## Context

长会话里模型会以多种方式「卡住」：反复调用同一个工具、重复输出近似文本、返回空回复、
流式传输中途沉默、上下文溢出。这些失败模式的观测信号不同，单一超时检测抓不全：
只看超时会漏掉「有输出但无进展」，只看文本相似度会误伤合法轮询。

## Decision

分层次设置独立防线，各自有阈值与解除条件：

| 防线 | 触发信号 | 处置 |
| --- | --- | --- |
| 死循环（逐调用） | 相同工具+参数连续出现 | 警告 3 次 → 升级 → park 5 次 |
| 死循环（回合级批形） | 整批工具调用形状重复 | 与逐调用检测互补，命中则清空回合窗口 |
| 响应文本停顿 | 字符二元组 Jaccard ≥ 0.85 且连续 3 次 | 结束回合 |
| 空响应 | 连续无文本、无工具、无输出 | 达到阈值 park `empty_responses` |
| 流停顿 | TTFT 超时 / 事件间空闲超时 | 注入 continue-nudge，重跑同一轮 |
| 工具预算 | 软检查点 / 硬上限 | 软提醒 → 宽限轮只许终止型工具 |
| 压缩断路器 | 连续压缩失败 | 超过阈值后跳过摘要器，等后续成功再恢复 |
| 花费上限 | 会话累计成本 | 回合开始前拒绝调用模型 |

豁免表（`ReplayExemptTools`）把轮询、幂等读、状态查询类工具排除在死循环判定之外，
避免健康的长任务被误判。

## Consequences

收益：不同失败模式有针对性处置；误报有豁免机制；所有防线都在同一处观测点（`ExecuteTurn`）。

代价：阈值多、交互复杂（例如死循环警告后要清空回合窗口以免重复报告），调参需要靠真实
运行数据；新增防线要理解既有防线的顺序。

## Evidence

- `internal/agentloop/loop.go`（`ExecuteTurn` 主循环）
- `internal/agentloop/doom_loop.go` / `doom_loop_window.go`
- `internal/agentloop/stall_detector.go`
- `internal/agentloop/stream_stall_recovery.go`
- `internal/agentloop/compaction.go`
