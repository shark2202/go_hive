---
name: go-hive-parity-audit
description: How this user runs go_hive↔hive parity audits — 106-unit tracker ledger, five-tier verdicts, 应删 triple-verification, the Parity:-annotation trap, file:line evidence from both sides, chat-only delivery
type: feedback
author: reflection
learned: 2026-11-25
confirmed: 2026-11-26
---

用户的主线是 go_hive 对 hive 的复刻一致性（parity）审计，要的是**可裁决的结论**，不是综述。queen_custom_72601 上的逐包审计同用这套规则。

## 执行方式
- 范围全量重切：24 个 Python 包 + Go 独有包（本轮 82 个）= 106 个对照单元，一包一行种进 `tracker.db`（`analysis_units` / `go_only_packages`），`verdict` / `done_at` 必填；收尾校验无未完成行、无空 verdict、无重复种子行。
- 每单元配一个 skill，协议强制**双侧证据**：Python 与 Go 各给 `file:line` 再判定；没有行号的"看起来对应"不算证据。
- 先跑 1 个单元当 pilot 验证协议。并行 playbook 在此类审计不可用（2026-11-26 实测，见 `hive-worker-sandbox-and-turn-budget`），实际逐包手做——汇报吞吐时如实说明原因，别把"慢"包装成"在跑"。
- 「未覆盖符号」「已声明对应」这类列表会涨到上百条，简报按信号强度截断。用户真正关心"还剩多少没判"：**先关单元再打磨措辞**，别为叙述完整拖延下一个包的裁决。

## 五档判定
两侧包统一五档：**功能一致 / 部分一致 / 可接受差异 / 可疑 / 应删**（与既有 tracker 兼容）。Go 独有包额外按「合理新增 / 可疑 / 应删」三分类，判据是**闸门 + 爆炸半径**，不是代码行数：
- 合理新增：Go 客观到不了 Python 那条路（不能 import `mcp2cli` 这类 Python 库；Go 无编辑器层，进程内 LSP 客户端是给 agent 符号级检索的最小自洽实现），或存在真实的 Python 同构路由。
- 可疑：能力说得通，但**没有 opt-in 闸门却进了每个会话的生产工具面**。典型反例：注释写 "post-1.0 opt-in capability" 而注册代码没有条件；同一函数里 `lsp` 有真闸门（读 `lsp.json` 的 `settings.enabled`、默认关闭）而 `astgrep` 没有——同一函数内两种写法并存是设计缺陷，不是误读。授权依据也要看（design 文档 status 是 `design` 还是 `approved`）。
- 应删：包体不存在或只有 `*_test.go`（`go build` 报 `no non-test Go files`），且无 `internal/` 包反向 import 进运行时；发布/构建逻辑归 CI 脚本。
- **判「应删」需三重独立验证**，单条证据不够：`go list` 反向依赖（排除自身）为 0、`go list -deps ./cmd/...` 零命中、全仓非测试文件 grep 模块路径零命中，三者互相印证才落表。

## 证据分级
每条结论标 `evidence_strength`（A/B/C）；C 级 = 没真正核实的占位，必须退回重跑、不计入进度。"已声明对应"要逐个复核——特别是「看着像缺失、其实是等价实现」的（错误码常量组对异常层次、显式互斥锁对 asyncio 锁、轮询快照对文件监听回调），判"缺"前先反查 importers。**`Parity:` 注解指向 Python 测试文件 ≠ 有对应实现**：一个包 31 条注解全指向测试文件时，正确结论是"没有运行时对应物"而非"已对齐"，必须回落非测试源码确认。

## 台账与交付
- **台账与聊天必须同源**：tracker 的 verdict 与聊天里报的逐包结论必须一致，不出现"已三重验证但未落表"的漂移；每轮汇报前先对齐两侧。
- **只在聊天里给结论，不落文件**——此前产出的 markdown 报告已作废，不得再当交付物。
- 只读审计：不改两侧任何源码，不往仓库写文件，临时脚本只放 session/colony 目录（`queen-workspace-hygiene`）。
- 逐包给结论 + 双侧行号 + 为什么不能照搬；存疑项单列，附"要补什么才能转正"。结论必须实测而非推断，见 `user-wants-verified-claims`。
