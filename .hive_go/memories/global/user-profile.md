---
name: user-profile
description: Simplified-Chinese-speaking developer replicating Python hive into Go at /Users/mac/hive/go_hive, hands-on across Go backend and React/TS frontend; terse, evidence-first, keeps the decision on code changes
type: profile
author: reflection
learned: 2026-11-24
confirmed: 2026-11-25
---

## Communication
- Writes in Simplified Chinese; expects replies in Chinese.
- Terse and direct. Short pushback messages ("但是功能上没有对应的入口啊") mean "go verify", not "explain more".
- Comfortable with deep implementation detail (Go server internals, React/TS frontend, test names) and happy to read dense technical answers.

## Work context
- 当前主线：把 Python 版 hive（`/Users/mac/hive`，主体 `core/framework`）复刻成 Go 版 `/Users/mac/hive/go_hive`（Go module 根 `/Users/mac/hive/go_hive/go-hive`，module path `github.com/shark2202/go_hive/go-hive`）。
- 这条主线的产出是复刻一致性的**度量、审计与差距说明**，不是直接改代码；改不改由他拍板。
- 同时关注 queen/colony 会话生命周期：queen 会话 fork、compact-and-fork、superseded、`task_create(new_colony=true)` 派生兄弟殖民地。
- 大批量审计用 tracker 追踪表推进；并行 worker fan-out 已实测不可用（`hive-worker-sandbox-and-turn-budget`），改为逐包手做，方法见 `go-hive-parity-audit`。

## 工作方式
- 要诊断与选项，自己拍板改不改；源码/配置归他，live 数据/产物归我动手（见 `user-decision-rights`）。
- 不允许在他的仓库里留下临时文件（见 `queen-workspace-hygiene`）。
- 任何"已实现 / 已对齐"的断言必须端到端实测（见 `user-wants-verified-claims`）。

## 交付物形态
- 长任务中途主动汇报，给计数表 + 阻塞（见 `user-wants-proactive-progress-reports`）。
- 循环监控 / 资讯 watch 的写法（agent 判断、脚本只做台账、首跑静默）：见 `user-recurring-monitor-design`。
- 几万字中文深度报告（附件交付、篇幅按体量分配、正文内更正）：见 `user-deep-dive-report-production`。
