---
name: hive-framework-layout-and-sizing
description: Python hive core/framework 的测试位置与各包行数快照——测试集中在 core/tests（约 172 个），包内基本没有测试（host 一个都没有）
type: environment
author: reflection
learned: 2026-11-27
confirmed: 2026-11-27
---

用于报告篇幅预算与"这一包值不值得细写"的判断。

## 测试不在包目录里
- Python hive 的测试集中在 `/Users/mac/hive/core/tests/`（2026-11 约 172 个测试文件），**不在各包目录内**。
- 包内基本没有测试：`host` 包内一个测试文件都没有（不要声称里面有 `test_event_bus.py` 之类）。
- 所以"每包测试数"这类统计必须先定位真实目录，否则整张表都是错的。

## 行数快照（`/Users/mac/hive/core/framework`，2026-11）
- `server` ≈ 26,985 行 / 42 文件，其中约 24 个是同构路由表 → 逐条罗列没有信息增量，写路由密度分布、中间件装配顺序、SSE 通道边界即可。
- `tools` ≈ 7,213 行。
- `orchestrator` ≈ 5,751 行。
- `sentinel` 最小（报告里按 1,000 字下限处理）。

数值会随时间漂移，只当作量级与优先级参考，引用前重新统计。
