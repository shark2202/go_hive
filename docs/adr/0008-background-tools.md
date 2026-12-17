# ADR-0008 长耗时工具后台化并返回 `bg_*` 句柄

- 状态：Accepted
- 日期：2026-12-18

## Context

某些工具的单次调用合法地超过回合级超时：图像生成可能数分钟，`terminal_exec` 可能跑长任务。
若一并按普通工具处理，要么被迫把超时调大（拖慢所有工具的错误发现），要么让整轮对话
被一个慢调用阻塞，还会占用共享的 MCP 传输连接。

## Decision

标记为后台工具的名字（默认 `image_generate`、`terminal_exec`）在超过宽限窗口
（默认 5 秒）后转入后台，调用立即返回 `bg_*` 句柄；模型稍后用合成的
`collect_result` 工具取回真实结果。在宽限窗口内完成的快任务直接返回，不产生句柄，
因此常见快路径没有额外成本。

后台调用的真实超时（默认 235 秒）必须低于 MCP 单次调用结果上限（默认 240 秒），
该不变量由测试断言。

## Consequences

收益：慢工具不再阻塞回合与共享连接；超时可以按工具类型区分，而不是全局放大。

代价：模型必须理解「拿到句柄 → 稍后收集」的两段式协议，多一个工具概念；
句柄生命周期与回合解耦，需要注册表跟踪并防止泄漏。

## Evidence

- `internal/agentloop/background_tools.go`
- `internal/agentloop/loop_config.go`（`BackgroundTools` / `BackgroundToolTimeoutSeconds`）
- `internal/agentloop/synthetic_tools.go`（`collect_result`）
