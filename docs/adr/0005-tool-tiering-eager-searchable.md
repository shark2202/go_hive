# ADR-0005 工具分层：eager schema + searchable 清单

- 状态：Accepted
- 日期：2026-12-18

## Context

可用工具超过百个。如果把每个工具的完整 JSON Schema 都塞进 system prompt，prompt 会膨胀到
几十万字符，既挤掉对话预算，又让前缀缓存频繁失效（缓存命中要求前缀逐字节稳定）。

## Decision

只把一小批高频工具的完整 schema 放进上下文（Queen 13 个、Worker 9 个），其余工具以
一行清单出现在 `<searchable_tools>` 中，模型用 `search_tools` 按需加载完整定义。

eager 集合由类别表（`ToolCategories`）与 keep-set 定义；已实测为冷路径的工具被明确排除在
eager 层之外，并由不变量测试钉住，防止有人把它们「顺手」加回去。

## Consequences

收益：prompt 体积可控，前缀缓存稳定；工具总数量可以继续增长而 prompt 不变。

代价：模型多一次 `search_tools` 往返才能用冷工具；keep-set 成为需要持续调优的经验参数；
分层状态（哪些已加载）要跟随会话持久化。

## Evidence

- `internal/tools/tier_defaults.go`（类别表与 keep-set）
- `internal/tools/tiers.go`
- `internal/agentloop/search_tools.go`
- `internal/quality/`（keep-set 不变量测试）
