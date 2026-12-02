---
name: go-py-package-parity
description: 逐源码包对照 Python hive 与 Go go_hive 的功能/语义一致性，输出五档判定 + file:line 证据 + 证据强度，只读不改代码
---

# Go↔Python 逐包 parity 对照协议

只读分析。**禁止修改两侧任何源码**，禁止 `git checkout/stash/commit`，禁止在仓库里新建文件。需要临时脚本时写到 `/tmp/parity_scratch/`。

## 0. 两侧路径（绝对路径，别猜）

| 侧 | 根 | 例 |
|---|---|---|
| Python | `/Users/mac/hive/core/framework` | `core/framework/server/http_api.py` |
| Go | `/Users/mac/hive/go_hive/go-hive` | `go-hive/internal/server/routes_runtime_logs.go` |

Go module 名从 `go-hive/go.mod` 读；包路径一律写成 `go-hive/internal/xxx`，Python 写成 `core/framework/xxx`。

## 1. 三份现成的权威账本，先读它们再读代码

1. `go-hive/docs/package-parity.json` —— 机器账本，每包 `ported / partial / unported / out_of_scope`，顶层有 `open_gaps`、`unwired_packages`。
2. 源码内注解 `// Parity: <py_path>::<symbol>` —— 约 5401 条符号级对应，**这是最可靠的锚点**。用 `rg -n "Parity: .*<pkg>"` 反查。
3. `go-hive/docs/migration-known-gaps.md` 与 `API_PARITY_REPORT.md` —— 已知缺口，可以直接引用但要自己复核。

## 2. 判定流程（对每个 unit 都要走完）

**Step A — 定对应关系。** 
- 若 unit 是 `side='py'`：先在 Go 侧找同名/近名包（`ls go-hive/internal`），再 `rg -n "Parity: .*framework/<pkg>" go-hive`，再 `go list -deps` 反查谁 import 它。
- 若 unit 是 `side='go'`：先在 Python 侧找对应包，找不到就走「Go 独有包」判定：它是不是把某个 Python 包的职责拆出去了（例如 `agentloop` ⊂ `agent_loop`，`runtimelogs` ⊂ `observability`，`hivehome` ⊂ 路径工具），还是纯新增能力。把结论写进 `counterpart` 字段，格式 `py:xxx` 或 `none(理由)`。

**Step B — 功能维度。** 抽样两侧导出符号（Python: `rg "^(class|def) "`；Go: `rg "^func [A-Z]|^type [A-Z]"`），归一化键 = 去下划线 + 全小写，算覆盖率。**覆盖率只是线索，不是结论。**

**Step C — 语义维度。** 抽 3~8 个核心函数逐对比较：
- 参数与返回形状（Go 多返回值 / Python dict 或 dataclass）
- 错误契约（Python 异常类 ↔ Go `error` 值或 `Code*` 常量）
- 默认值与可选参数
- 边界条件（空输入、超时、并发、幂等）
- 并发语义（goroutine + mutex ↔ asyncio + lock）
写进 `semantic` 字段，一句话一条，用 `;` 分隔。

**Step D — 判定 + 证据。** 输出 `verdict`、`confidence`、`evidence_strength`、`evidence`。`evidence` 必须是 `path:line → path:line` 的真行号，**不许写「大致在」「应该」**。行号用 `rg -n` 拿到，不要用 `cat -n` 估。

## 3. 五档口径（严格照这个用，不要自造档位）

| 档位 | 什么时候用 |
|---|---|
| `功能一致` | 核心符号都有对应实现，且语义无明显偏差 |
| `部分一致` | 主体功能在，但有一块能力缺失或退化为更简单的实现 |
| `可接受差异` | 语言惯用法导致的不同（Go 用 error 常量替代异常类层次、轮询替代 watchfiles、多返回值替代 dict），**功能等价** |
| `可疑` | 有实现但接线可疑、行为偏离、或可能被绕过 |
| `应删` | 真死码：零生产引用 + 零测试引用 + 无设计要求 |

`confidence`: `high`（读过实现体 + 调用点）/ `medium`（读过实现体）/ `low`（仅符号或引用计数推断）。
`evidence_strength`: `A`（两侧实现体对照 + 调用点）/ `B`（一侧实现体 + 另一侧符号）/ `C`（仅符号计数）。

**`confidence='low'` 或 `verdict in ('可疑','应删')` 的，必须在 `notes` 里写明「未复核项」**，让上游知道这是待推翻的线索。

## 4. 五条硬性反假阳性检查（每条都要过一遍，否则不给 `可疑`/`应删`）

1. **改名不是缺失。** `start_watching` → `watcher.go`；`RecentLogs` → `internal/server.RuntimeLogBuffer`。先 rg 语义关键词全仓搜，再下结论。
2. **错误类 ≠ 错误常量。** Go 用 `Code*` 常量组保留异常类语义是惯用写法，判 `可接受差异`，不判缺口。
3. **零引用不等于死码。** 必须先看包内容：
   - 只有 `doc.go` + `*_test.go` → **纯测试门禁包**，零生产引用是设计要求，判 `可接受差异`。
   - 只被 `_test.go` 引用 → 测试支撑包，同上。
   - 生产与测试都零引用且有大量实现 → 才是 `应删` 候选。
4. **实现可能在别的包。** 一个 Python 模块的职责可能被拆到两个 Go 包，或反之。用 `rg -l "<symbol>" go-hive/internal` 全域搜，不要只看同名包。
5. **`go list` 才是硬证据。** 判「有没有消费者」用 `cd go-hive && go list -f '{{.ImportPath}} {{join .Imports " "}}' ./... | grep <pkg>`，不要只 `rg "internal/<pkg>"`（会被字符串和注释骗）。

## 5. 写回 tracker

对每个分到的 unit 立刻写一行（**做完一个写一个**，不要攒到最后）：

```
tracker_upsert(table="analysis_units", row={
  "unit_id": "<原样抄任务里给的>",
  "status": "done",
  "verdict": "功能一致|部分一致|可接受差异|可疑|应删",
  "confidence": "high|medium|low",
  "evidence_strength": "A|B|C",
  "counterpart": "py:xxx 或 go:xxx 或 none(理由)",
  "functional": "一句话：符号覆盖与缺口",
  "semantic": "参数/错误/默认值/边界/并发，用 ; 分隔",
  "evidence": "path:line → path:line; ...",
  "notes": "未复核项 / 反假阳性检查结果",
  "updated_at": "<ISO 时间>"
})
```

分片里若某 unit 已 `status='done'`，跳过，不要重写。

## 6. 收尾

分片全部写完后，用 `report_to_parent` 回报：`status=success`，`summary` 写成 `<n> 单元完成，其中 功能一致 x / 部分一致 y / 可接受差异 z / 可疑 a / 应删 b`，`data` 里给 `{unit_id: verdict}` 全映射。不要写长篇报告文件。
