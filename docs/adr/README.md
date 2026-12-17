# Architecture Decision Records

本目录记录 go_hive 中**不显而易见、且一旦推翻会波及多处代码**的决策。

## 为什么要有 ADR

这个仓库的注释密度很高，其中大量内容记录的是「为什么这样做」而不是「代码在做什么」。
那类内容适合 ADR，不适合内联注释：内联注释会随代码移动、随文件拆分而漂移，而决策本身
应该有一条稳定、可引用的地址。

配套的治理策略见 [ADR-0010](0010-comment-governance-ratchet.md)：注释只减不增
（`make comment-ratchet`），需要保留的「为什么」写进 ADR。

## 索引

| ADR | 决策 |
| --- | --- |
| [0001](0001-single-execution-primitive.md) | 全系统只有一个执行原语 `AgentLoop` |
| [0002](0002-orchestration-as-tool-calls.md) | 编排是运行时工具调用，不是 DAG |
| [0003](0003-disk-backed-state.md) | 状态在磁盘：每 part 一文件 + 原子写游标 |
| [0004](0004-parity-annotations-as-contract.md) | `// Parity:` 注解是可审计契约，由门禁强制 |
| [0005](0005-tool-tiering-eager-searchable.md) | 工具分层：eager schema + searchable 清单 |
| [0006](0006-layered-resilience-guards.md) | 韧性防线分层：停顿/死循环/预算/压缩断路器 |
| [0007](0007-no-cgo-pure-go-sqlite.md) | 禁用 cgo，纯 Go SQLite，离线六平台可复现 |
| [0008](0008-background-tools.md) | 长耗时工具后台化并返回 `bg_*` 句柄 |
| [0009](0009-eventbus-as-sole-seam.md) | 事件总线是跨层唯一接缝（零内部依赖） |
| [0010](0010-comment-governance-ratchet.md) | 注释治理：棘轮只减不增 + 功能性注释豁免 |

## 约定

- 编号递增，不复用；被推翻的决策保留原文并把状态改为 `Superseded by ADR-xxxx`。
- 每篇必须包含：Context（约束是什么）、Decision（决定了什么）、Consequences（代价与收益）。
- 只在决策不可从代码直接读出时才写 ADR；能从签名看出来的不要写。
