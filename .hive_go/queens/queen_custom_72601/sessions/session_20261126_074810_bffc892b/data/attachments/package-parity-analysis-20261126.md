# go_hive ↔ hive 逐包一致性分析

**日期**：2026-11-26
**范围**：`/Users/mac/hive/core/framework`（Python，24 包 / 891 模块 / 14.5 万行）↔ `/Users/mac/hive/go_hive/go-hive/internal`（Go，231 包 / 25 万行）
**性质**：只读分析，未改动任何仓库文件

---

## 0. 结论先行

**整体功能覆盖是高的**：2314 个 Python 公开符号里，84% 能在 Go 侧找到对应实现（694 个有显式 `// Parity:` 注解，1250 个同名实现无注解，370 个两边都查不到）。

**但「覆盖率高」不等于「语义一致」**，这轮查出的关键事实有三条：

1. **`docs/package-parity.json` 的 `open_gaps: 0` 是模块级计数得出的，会掩盖符号级缺口。** 24 个维度里 16 个是 `partial`，语义维度基本没测。
2. **`internal/orchestrator` 是 3410 行死代码**（`go list` 确认零依赖方），且它的 `DataBuffer` 已在 `internal/server` 有一份活的重复实现。
3. **`testing` 包的 7 个「unported」模块在 Python 侧同样是死功能**：docstring 承诺的 `test-run`/`test-debug`/`test-list` 三个 CLI 子命令在 `__main__.py` 里从未注册。

---

## 1. 方法与可信度

### 做法
1. 用 Python `ast` 抽 Python 包的 class/def 签名 → 3774 条
2. 用正则抽 Go 包导出 type/func/method 签名 → 12938 条
3. 两侧符号名做「去下划线 + 小写」归一化后匹配（`get_api_key` ↔ `GetAPIKey`）
4. 叠加仓库已有的 5401 条 `// Parity: <py 路径>::<符号>` 显式注解
5. 对每个判为缺口的包，逐条回源码核实

### 这个指标会误报，已实测确认
名称匹配对 Go 的惯用改写很敏感。本轮亲手排除的假阳性：

| 曾判为缺口 | 实际 | 证据 |
|---|---|---|
| MCP 的 7 个 `*Error` 类 | 已用 `Code*` 常量建模 | `internal/mcpregistry/errors.go`：`CodeInstallFailed`/`CodeAuthMissing`/`CodeConnectTimeout`/`CodeProtocolMismatch`/`CodeVersionConflict`/`CodeHealthFailed`/`CodeToolNotFound` |
| `SkillsManager.start_watching` | 已移植，改轮询 | `internal/skills/watcher.go:3` 注释直指 `manager.py::start_watching` |
| `build_draft` / `validate_files` | 已移植 | `BuildSkillDraft`（`skill_writer.go`）、`ValidateStrict`（`validator.go:20`） |
| `RecentLogs` | 已移植，换包 | `server.RuntimeLogBuffer`（`routes_runtime_logs.go`） |
| `pause_timers` | 已移植，改名 | `pauseTriggerTimers()`（`queen_lifecycle_workers.go:177`），响应回传 `timers_paused` |

**所以下表里每一行的「MISS」都是待核实线索，不是结论。** 真正能当结论的只有第 3 节那五个我逐条查完的包。

---

## 2. 逐包覆盖表

`pub` = 公开符号数，`ann` = 有显式 Parity 注解，`same` = 无注解但同名实现存在，`MISS` = 两者皆无

| 包 | pub | ann | same | MISS | 覆盖率 |
|---|---:|---:|---:|---:|---:|
| testing | 25 | 2 | 3 | 20 | **20.0%** |
| orchestrator | 120 | 12 | 32 | 76 | **36.7%** |
| observability | 12 | 3 | 4 | 5 | **58.3%** |
| loader | 110 | 27 | 47 | 36 | **67.3%** |
| host | 344 | 54 | 186 | 104 | **69.8%** |
| tools | 49 | 16 | 19 | 14 | 71.4% |
| server | 365 | 238 | 81 | 46 | 87.4% |
| agents | 140 | 62 | 64 | 14 | 90.0% |
| trackerdb | 12 | 2 | 9 | 1 | 91.7% |
| agent_loop | 265 | 109 | 135 | 21 | 92.1% |
| schemas | 59 | 5 | 50 | 4 | 93.2% |
| credentials | 261 | 40 | 207 | 14 | 94.6% |
| sentinel | 65 | 9 | 53 | 3 | 95.4% |
| skills | 120 | 23 | 92 | 5 | 95.8% |
| storage | 55 | 3 | 50 | 2 | 96.4% |
| tasks | 67 | 5 | 60 | 2 | 97.0% |
| pipeline | 36 | 17 | 18 | 1 | 97.2% |
| maintenance | 55 | 33 | 21 | 1 | 98.2% |
| llm | 76 | 13 | 62 | 1 | 98.7% |
| debugger / global_db / tracker / utils | 78 | 23 | 55 | 0 | 100% |
| **合计** | **2314** | **694** | **1250** | **370** | **84.0%** |

---

## 3. 五个 GAP 包的逐条核实

### 3.1 `orchestrator` 36.7% —— 结论：3410 行死代码，应删

Python 侧 5751 行 / 13 模块，Go 侧只有 `buffer.go`(247) + `safe_eval.go`(2734) + `validator.go`(429)。

**图引擎本体未移植**（`orchestrator.py` 1740、`node_worker.py` 812、`node.py` 675、`edge.py` 564、`prompting.py` 473、`context.py` 350、`conversation_judge.py` 201）——这是**有意的架构分歧**：Go 用 colony + agentloop 双运行时替代了 Python 的图编排，不是欠账。

**但留下的三个文件是死的**：

- `go list` 确认 `internal/orchestrator` 零依赖方
- `safe_eval` 在 Python 侧只被 `orchestrator/edge.py`（图引擎的条件边）调用 → 图引擎不存在，它就没有消费者，自洽
- `OutputValidator` / `_contains_code_indicators` 同样只被图引擎用 → 同上
- `buffer.go` 的 `DataBuffer` 与 `internal/server` 里活的 `RuntimeLogBuffer` 是同一套语义的重复实现

**处置建议**：整体删除 `internal/orchestrator`（含 1031 行测试）。除非有人打算补图引擎，否则这 3410 行的维护成本是纯亏。

### 3.2 `testing` 20.0% —— 结论：不是 Go 欠账，是 Python 死功能

9 个模块里只有 `llm_judge.py` 被移植（`internal/llmjudge`），其余 7 个未移植。

**但 Python 侧同样没接上**：

- `core/framework/__main__.py` 里**没有** `test-run` / `test-debug` / `test-list` 任何子命令
- 全仓（除自身与 `.wt/` 副本）唯一的外部引用是 `skills/cli.py:1144` 的 `from framework.testing.llm_judge import LLMJudge`
- 其余引用全部来自 `core/tests/test_testing_framework.py`（它自己的单测）
- docstring 里写的 5 个 agent 工具（`generate_success_tests`/`generate_constraint_tests`/`run_tests`/`debug_test`/`list_tests`）没有任何注册点

**处置建议**：`docs/package-parity.json` 把它记成 `unported: 7` 在字面上没错，但语义上是「两侧都是死的」。要么补接线（Python 侧先接），要么连 Python 侧一起删。当前状态最糟：文档承诺了一个不存在的 CLI。

### 3.3 `observability` 58.3% —— 结论：功能一致，包边界不同

Python `logging.py`(409 行) 的 9 个公开符号，Go `internal/logging`(187 行) 一个都不叫同名。逐条查完：

| Python | Go 对应 | 判定 |
|---|---|---|
| `RecentLogs`（内存环形缓冲） | `server.RuntimeLogBuffer` | 已移植，换包 |
| `strip_ansi_codes` | `routes_runtime_logs.go` 里的 `ansiEscapePattern` | 已移植，换名 |
| `StructuredFormatter` / `HumanReadableFormatter` | Go `slog` + `RotatingFile` | 换实现栈，功能等价 |
| `configure_logging` | `RotatingFile` / `OpenServerLog` | 已移植 |
| `set/get/clear_trace_context` | 只有 `runtimelogs` 里的局部 `traceContext()` 辅助 | **待确认** |

**唯二没坐实的**：trace context 的跨 goroutine 传播（Python 用 `contextvars` 注入 `trace_id`/`execution_id`/`agent_id` 到每条日志），以及 `RecentLogs` 的容量/淘汰语义是否与 Go 的 `RuntimeLogBuffer` 一致。这两点建议补测。

### 3.4 `host` 69.8% —— 结论：基本一致，缺一个只读倒计时 API

`AgentHost`(13272 行) + `ColonyRuntime` 在 Go 被拆成 `colony`(26564 行) / `session` / `triggers` / `playbook` 四个包，**方法名天然对不上**，所以这 104 个 MISS 大部分是结构差异不是缺口。逐个核对语义：

| Python | Go | 判定 |
|---|---|---|
| `wait_for_worker` | `WaitForWorkerReports()` | 一致 |
| `send_to_worker` | `InjectInput()` | 一致 |
| `stop_all_workers` | `StopAllLiveWorkers()` / `StopWorkers()` | 一致 |
| `pause_timers` / `resume_timers` | `pauseTriggerTimers()`（`queen_lifecycle_workers.go:177`） | 一致，响应回传 `timers_paused` |
| `get_goal_progress` | `Goal()` / `GetStats()` / `BatchRemaining()` | 一致 |
| `get_active_streams` | `StreamID()` / `SubscribeToEvents()` | 一致 |
| `get_entry_points` / `register_entry_point` | 无 | **图引擎词汇，属 out_of_scope** |
| `get_timer_next_fire_in` | 无（`NextFireIn` 全仓查无） | **真缺口：缺一个只读倒计时** |

**处置建议**：`get_timer_next_fire_in` 是唯一坐实的缺口，语义是「距下一个定时器触发的秒数」，前端做倒计时显示用。补一个只读 getter 即可，成本低。

### 3.5 `loader` 67.3% —— 结论：一致，纯命名风格差异

| 缺口类别 | 实际 |
|---|---|
| 7 个 `MCP*Error` 类 | `internal/mcpregistry/errors.go` 用 `Code*` 常量 + `Error` 结构体，还多了 What/Why/Fix |
| 14 个 `cmd_mcp_*` 函数 | Go 用 `commandSpec` 结构体（`mcpregistry/cli.go`），不是函数式 |
| `build_browser_tools` | `tools/integrations/browser_tools.go` |
| preload 校验 | `tools/mcp_bootstrap.go` |
| `get_kimi_code_token` / `get_antigravity_token` | **待确认** |

**处置建议**：无需改动。若是要消掉 `docs/package-parity.json` 里的 partial 标记，补注解比改代码合适。

---

## 4. 与仓库自有账本的差异

`docs/package-parity.json` 现状：`open_gaps: 0`、`c12: {ported 231, partial 27, out_of_scope 8, unported 7}`、`unwired_packages: ["orchestrator"]`、24 个维度里 `aligned 7 / partial 16 / out_of_scope 1`。

**我的独立扫描能复现的部分**（说明账本没造假）：

- `testing` 的 unported=7 → 我算 20% 覆盖率，一致
- `orchestrator` 的 unwired → 我用 `go list` 二次确认零依赖，一致
- `observability` 的「已移植」→ 功能确实在，只是换了包

**账本低估的部分**：

1. **符号级 vs 模块级**：`observability` 记 `ported:1, partial:0, unported:0`（看着全绿），实际公开符号只有 58% 能对上。模块计数会吞掉这类差异。
2. **16/24 维度是 partial**，`open_gaps: 0` 这个字段会让人误以为语义层面也清账了。
3. **`testing` 的双向死功能**没有记，只记成 Go 侧 unported，掩盖了 Python 侧 docstring 说谎这个事实。

---


## 5. Go 独有包的合理性判定

45 个 Go 包在顶层对不上 Python 包。按「有无 Python 概念来源」+「有无生产消费者」两维度判定，结论：**45 个全部合理新增，0 可疑，0 应删**。

判定依据（生产代码引用方数量，`grep -rl` 排除自身与 `_test.go`）：

| 类别 | 包 | 判定 |
|---|---|---|
| **Python 概念被压平为子包**（Python 侧在包内，Go 提为顶层包） | `agentloop`(64) `globaldb`(6) `llmjudge`(2) `logging`(2) `playbook`(3) `queenmail`(8) `runtimelogs`(7) `session`(15) `triggers`(7) `visionfallback`(2) `streamtoken`(1) `channels`(4) `claudecode`(2) `memory`(17) `queen`(18) `soul`(11) `charts`(1) `senders`(2) `mcpregistry`(6) `hiveconf`(9) `cli`(4) `sessionreport`(1) `colony`(25) | 合理新增 |
| **Go 独有基础设施**（Python 无此概念，Go 生态需要） | `hivehome`(150) `eventbus`(54) `atomicfs`(45) `pyenv`(11) `version`(4) `ratelimit`(4) `hiveclock`(4) `attachments`(3) `runtimehealth`(2) `resources`(2) `platform`(2) `longmemeval`(2) `arghelp`(2) | 合理新增 |
| **Go 独有工具实现**（Python 侧对应的是外部 CLI，不是包） | `astgrep`(3267 行, 1) `lsp`(8408 行, 1) | 合理新增 |
| **纯测试包（CI 静态门禁）** | `quality`(1067 行) `envcontract`(405 行) `toolgolden`(469 行) | 合理新增 |

### 值得单独说的三个

**`quality` / `envcontract` 零生产引用不是死码。** 这两个包只有 `doc.go`（包文档）+ `*_test.go`，设计上就是「让门禁以 `go test` 形式跑」的静态检查包，零生产引用是**要求**而不是缺陷。`envcontract/doc.go:6` 明确写着「deliberately contains no production code」。我一开始按引用数判它们「应删」，回查包内容后推翻了这个判断。

**`toolgolden` 只被 `_test.go` 引用**，同样合法：Go 里只被测试导入的包只编进测试二进制，不进产物。

**`astgrep`（3267 行）和 `lsp`（8408 行）是 Go 侧真正的新增能力**，Python 侧没有对应实现（`grep ast_grep core/framework` 无结果）。这两块是 Go 版超出 Python 版的部分，值得单独确认它们是否是产品级特性（而非实验代码）——目前各有 1 个消费者（`tools/builtin/ast_grep.go`、`tools/builtin/lsp.go`），接线是通的。

### 唯一的「应删」不在这一节

`internal/orchestrator`（3410 行）是死码，但它**有** Python 对应物，所以不在「Go 独有」里，见 3.1 节。

---

## 6. 报告可信度自查

下表是本次分析中**被我亲手推翻**的初步判断，列出来是因为它们代表同类误判的边界：

| 初步判断 | 回查后 | 为什么会错 |
|---|---|---|
| MCP 的 7 个错误类没移植 | 已用 `Code*` 常量建模 | Go 不用 class 层次 |
| `skills` 缺热重载 | `watcher.go` 就是它，改轮询 | 命名完全不同 |
| `observability` 缺 `RecentLogs` | 在 `internal/server` 里 | 换了包 |
| `quality` / `envcontract` 应删 | 纯测试门禁包 | 只看引用数不看包内容 |
| `host` 的大面积 MISS | 多是图引擎词汇（out_of_scope） | 架构拆分后名字对不上 |

**换句话说：第 2 节那张覆盖率表里低于 85% 的包，除了 3.1~3.5 逐条查过的，其余都不能直接当缺口用。** 真正的语义一致性需要按包做，这轮做了 5 个，剩下 19 个是第 7 节列出的未完成项。

## 7. 建议的处置优先级

| 优先级 | 事项 | 成本 | 理由 |
|---|---|---|---|
| P0 | 删 `internal/orchestrator`（3410 行 + 1031 行测试） | 低 | 零依赖死码，`go list` 已证 |
| P1 | `testing` 包定性：补接线或两侧同删 | 中 | 当前是「文档承诺不存在的 CLI」，最坏状态 |
| P1 | 补 `get_timer_next_fire_in` 只读 getter | 低 | 唯一坐实的 host 缺口 |
| P2 | 补 trace context 跨 goroutine 传播的验证 | 中 | 影响日志可关联性 |
| P2 | `docs/package-parity.json` 增加符号级维度 | 中 | 防止模块计数继续掩盖差异 |
| P3 | 消 partial 标记时可补注解而非改代码 | 低 | 多数 partial 是命名风格 |

---

## 8. 未完成的核实

以下是我这轮**没有**坐实、需要你决定是否继续的：

- `loader` 的 `get_kimi_code_token` / `get_antigravity_token`（provider 专属 token 获取，14 个 credentials 缺口里的一部分）
- `tools` 的 14 个 MISS（`QueenPhaseState` 之外的部分）
- `server` 的 46 个 MISS（364 行公开面里，涉及 81 个 unnamed 路由）
- 24 个维度的 `partial` 状态逐维度实测（这轮只做了包级，没做维度级）

---

*本报告为只读分析产物，未修改仓库任何文件。*
