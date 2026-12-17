# ADR-0010 注释治理：棘轮只减不增 + 功能性注释豁免

- 状态：Accepted
- 日期：2026-12-18

## Context

本仓库注释占 Go 代码的 9.3%（约 5.7 万行 / 61.5 万行）。一次全量审计（`tools/cmd/commentaudit`
基于 `go/ast`）给出的分布是：

| 类别 | 行数 | 处置 |
| --- | ---: | --- |
| `// Parity:` 上游契约 | 12,028 | **必须保留**，`check_parity.sh` 强制 |
| 编译器/检查器指令 | 84 | **必须保留**，删除会破坏构建或检查 |
| 包文档 `// Package` | 1,619 | **必须保留**，`package_doc_test.go` 要求不减少 |
| 决策记录 | 25,116 | 逐步迁往 `docs/adr/` |
| 叙述性说明 | 19,786 | 逐步收敛 |
| 纯重述 | ~900（高置信 78） | 直接删除 |
| 过期 | 经核验基本为 0 | — |

结论：**不能一刀切删除**。约 13,731 行（24%）是功能性注释，删除会破坏构建、CI 门禁
与项目的核心可审计性；剩余部分也大多承载上游语义，盲目删除是在摧毁移植项目的价值。

## Decision

1. 采用**棘轮**而非禁令：`internal/quality/comment_ratchet_test.go` 按文件记录注释行数与
   组数（基线 `comment_baseline.json`），任何文件的计数变大即失败；新增文件预算为零。
2. 更新基线只允许**降低**：`UPDATE_COMMENT_BASELINE=1` 时若检出某文件计数变大，直接拒绝写回。
3. 例外（不计入棘轮或不受约束）：带标准生成标记的 `*_gen.go`。
4. 「为什么」类内容迁往 `docs/adr/`，代码里不再新增叙述性注释。

## Consequences

收益：注释总量单调下降且不会反弹；不需要一次性完成迁移（本 PR 只删除高置信重述并建立机制）；
功能性注释被明确保护，避免治理动作误伤门禁。

代价：写注释变成需要额外步骤的事（要么写 ADR，要么先删掉等量注释）；基线文件有 2,049 条
文件记录，重算会产生较大 diff；棘轮只约束数量不约束质量，需要配合 ADR 与 review。

## Evidence

- `internal/quality/comment_ratchet_test.go`
- `internal/quality/comment_baseline.json`
- `go-hive/tools/cmd/commentaudit/main.go`
- `go-hive/Makefile`（`comment-ratchet` / `comment-baseline`）
