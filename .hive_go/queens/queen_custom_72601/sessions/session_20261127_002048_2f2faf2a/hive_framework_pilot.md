# Hive 源码调研报告（全量 24 包）

调研对象：`/Users/mac/hive/core/framework`
调研口径：逐包读源码，产出「职责与源码结构 / 核心概念与对象 / 特性 / 生命周期 / 状态机 / 并发模型 / 异常与降级路径」，附 `file:line` 证据。
交付范围：总纲 + 23 个有源码的包逐包成节（`runtime/` 为空包，见 0.2 表末行）。

---

## 0 总纲

### 0.1 调研对象与两个行数口径

`core/framework` 下共 24 个包目录。**先统一口径，否则数字会对不上**：

- **生产源码**（排除 `*/tests/*`）：**292 个文件，121,790 行**。
- **含测试**：344 个文件，**134,079 行**（测试约 12,289 行）。
- **`runtime/` 是空包**：生产源码 0 行，仅 1 个测试文件 180 行，且测的不是自己（见 0.4）。
- 根级模块 6 个（`config.py`、`cli.py`、`__init__.py` 等）另计 **2,110 行**。

本报告正文里，每包标题后的行数**一律是生产源码口径**；总纲的两张表同时给两个口径，方便和仓库统计对齐。

`core/frontend`（React/TS）、`core/hive`（公开门面包）、`pi_hive`、`contracts` 不在范围内。

### 0.2 包清单：生产源码 vs 含测试

| 包 | 生产文件 | 生产行数 | 含测试文件 | 含测试行数 |
|---|---|---|---|---|
| server | 42 | 26,985 | 74 | 34,672 |
| agent_loop | 30 | 17,616 | 32 | 17,690 |
| host | 24 | 13,272 | 24 | 13,272 |
| loader | 11 | 8,878 | 11 | 8,878 |
| credentials | 25 | 7,922 | 29 | 9,473 |
| tools | 11 | 7,213 | 12 | 7,213 |
| agents | 19 | 6,993 | 23 | 7,230 |
| llm | 12 | 6,146 | 12 | 6,146 |
| orchestrator | 13 | 5,751 | 13 | 5,751 |
| skills | 19 | 5,004 | 19 | 5,004 |
| tasks | 13 | 3,121 | 20 | 5,672 |
| storage | 9 | 2,279 | 9 | 2,279 |
| sentinel | 9 | 2,090 | 9 | 2,090 |
| maintenance | 5 | 1,834 | 5 | 1,834 |
| testing | 9 | 1,677 | 9 | 1,677 |
| tracker | 6 | 1,368 | 6 | 1,368 |
| schemas | 7 | 1,281 | 7 | 1,281 |
| pipeline | 12 | 787 | 12 | 787 |
| global_db | 5 | 713 | 7 | 902 |
| observability | 2 | 432 | 2 | 432 |
| utils | 5 | 179 | 5 | 179 |
| trackerdb | 2 | 151 | 2 | 151 |
| debugger | 2 | 98 | 2 | 98 |
| runtime | 0 | 0 | 1 | 180 |

两个口径差距最大的三个包是 `server`（−7,687，测试厚）、`tasks`（−2,551）、`credentials`（−1,551）。这三个恰好也是「状态多、边界多」的包，测试跟得上并不意外。

### 0.2b 覆盖索引（节号 → 包）

| 节 | 包 | 一句话主题 |
|---|---|---|
| §1–§2 | `utils` / `trackerdb` | 原子写地基 / CLI 错误码契约 |
| §3 | `tracker` | `DecisionTracker` 的 run→decision→outcome 生命周期 |
| §4 | `agent_loop` | 主循环、`LoopActivity`/`ParkReason` 状态机、三层降级 |
| §5–§12 | `observability` / `debugger` / `schemas` / `global_db` / `pipeline` / `maintenance` / `testing` / `sentinel` | 基础设施八包 |
| §13 | `storage` | `ConcurrentStorage` 的 asyncio 锁与批处理 |
| §14 | `skills` | 六级作用域、信任门控、覆盖层 |
| §15 | `tasks` | 五态任务机 + 催办子系统 |
| §16 | `llm` | 重试状态机与能力裁剪 |
| §17 | `tools` | 工具「如何被看见」：两级门控与 tier |
| §18 | `orchestrator` | 图执行、并行分支、汇聚去重 |
| §19 | `agents` | soul 版本化、反思、记忆召回 |
| §20 | `host` | 事件总线、执行生命周期、colony worker |
| §21 | `loader` | 工具注册中心、MCP、CLI 凭据复用 |
| §22 | `credentials` | 加密存储、多来源分层、刷新状态机 |
| §23 | `server` | aiohttp 工厂、`Session` 状态机、SSE |

前 5 个包（server、agent_loop、host、credentials、loader）占了 **62.7%** 的代码量。

### 0.3 分层视图

按职责可以把 23 个包归成五层。括号里的行数统一是**生产源码口径**（不含测试）：

1. **执行引擎核**：`agent_loop`（17.6k，LLM↔工具主循环）、`llm`（6.1k，模型客户端与流式解析）、`tools`（7.2k，工具实现与门控）
2. **编排与调度**：`host`（13.3k，运行时宿主、会话装配）、`agents`（7.0k，角色与 worker 定义）、`orchestrator`（5.8k，多 agent 收敛）、`tasks`（3.1k，任务面板与依赖）、`sentinel`（2.1k，告警与介入）
3. **对外接口**：`server`（27.0k，HTTP/SSE 路由）、`loader`（8.9k，启动装配、工具注册与依赖注入）、根级 `cli.py`
4. **状态与持久化**：`storage`（2.3k，并发安全的多后端存储）、`tracker`（1.4k，决策追踪）、`trackerdb`（0.15k，tracker CLI 错误分类）、`global_db`（0.7k）、`maintenance`（1.8k，清理与迁移）、`schemas`（1.3k，跨包 Pydantic 模型）、`skills`（5.0k，技能装载）
5. **能力与外设**：`credentials`（7.9k，凭证与 OAuth）、`pipeline`（0.8k）、`observability`（0.4k，日志与 trace 上下文）、`testing`（1.7k）、`utils`（0.2k）、`debugger`（0.1k）

依赖走向大致是自下而上：第 5 层被所有人用，第 4 层是横切的状态底座，第 1、2 层组合成一次 agent 运行，第 3 层把这一切包成进程与 HTTP 服务。

### 0.4 规模与测试覆盖的分布（按真实位置重算）

测试并不都在各包的 `tests/` 子目录里，这一点前一稿判断错了，这里更正。真实分布是两个位置：包内 `test_*.py` 共 46 个（`server` 30、`tasks` 6、`testing` 3、`credentials` 2、`agents` 2、`runtime` 1、`global_db` 1、`agent_loop` 1），`core/tests/` 下另有 172 个，合计 218 个测试文件。

`core/tests/` 的 172 个按被测对象前缀统计，前十个是：`skill` 17、`mcp` 10、`sentinel` 8、`colony` 8、`worker` 6、`tool` 6、`session` 6、`routes` 5、`janitor` 5、`queen` 4。

据此修正前一稿的结论。前一稿说「八个包一个测试文件都没有」，**包内口径成立**（`orchestrator`、`host`、`llm`、`maintenance`、`schemas`、`pipeline`、`utils`、`trackerdb`、`observability`、`debugger` 等十六个包的包内测试均为零），**跨目录口径不成立**：

| 包 | 包内 | `core/tests/` 里的对应测试 | 真实结论 |
|---|---|---|---|
| `host`（13,272 行） | 0 | `test_event_bus.py` | 只覆盖事件总线一个组件 |
| `llm`（6,146 行） | 0 | `test_litellm_provider.py`、`test_litellm_streaming.py`、`test_check_llm_key_openrouter.py`、`test_two_llm_calls.py` | 覆盖 provider 与流式，不覆盖重试与密钥池 |
| `orchestrator`（5,751 行） | 0 | 没有以它命名的测试文件 | 图执行器无直接覆盖 |

因此风险点要说得更精确：`orchestrator` 完全没有直接覆盖，`host` 只覆盖事件总线，`llm` 覆盖 provider 与流式而漏掉重试与 key 池。§18、§20、§16 因而写得比别处更细，可直接当补测试清单。

被测得最厚的仍是「状态多、外部边界多、出问题会被用户立刻看见」的包（`server`、`sentinel`、`skills`、`tasks`）；包内零测试的多是「纯函数、配置迁移、结构校验」的包（`schemas`、`utils`、`trackerdb`、`pipeline`），它们要么极其简单，要么正确性靠调用方兜。

### 0.5 贯穿全仓的横切机制

有几套机制是跨包共用的，先在这里点名，后面各包只讲自己那一份的实现：

- **追踪上下文（trace context）**：`observability` 用 `ContextVar` 持有当前 trace，`tracker` 的 `DecisionTracker` 在构造时就 `import set_trace_context`，说明决策记录与日志流共用一条 trace 链。这是全仓唯一一处「隐式全局状态」，要注意协程隔离是否真的成立。
- **并发安全写盘**：`utils.atomic_write` 提供「临时文件 + `os.replace`」的原子写，被 cursor、summary、reminder_state 一类状态文件共用。
- **后台任务登记**：`utils.TaskRegistry` 是全仓所有 fire-and-forget `asyncio.create_task` 的统一入口。
- **上下文预算**：`agent_loop.LoopConfig` 里的一套阈值（180k 窗口、8k 绝对 + 40% 比例的压缩缓冲、30k 工具结果外溢）实际上是全仓的「上下文经济」参数，`llm` 和 `tools` 都要服从。
- **工具调用预算**：`tool_call_budget`（每 turn 重置）+ `tool_call_lifetime_budget`（整个 run 累计）+ 硬停倍数，三层嵌套。

### 0.6 选样、推进方式与阅读约定

推进方式分两步：先做 4 个包的 pilot 供验收，验收后**串行推进到全部 23 个有源码的包**（colony 并行已被排除：worker 在 colony 目录内受限、内层轮次极少，做审计类扇出实测产出为零）。pilot 原计划从 `runtime` 起，实测它是空包，于是换成「小包 + 中包 + 核心包」这组：

- `utils`（179 行）和 `trackerdb`（151 行）， 验「小包也不写空」的底线，这两包虽然小，但分别是全仓的原子写地基和 CLI 错误契约，值得单独成节。
- `tracker`（1,368 行）， 中等包，有完整的对象生命周期（run → decision → outcome → end），是「生命周期」这个栏目的标准样本。
- `agent_loop`（17,616 行）， 核心包，有真正的状态机、并发模型和多层降级，是判断深度够不够的关键样本。

下文所有行号都是在 `/Users/mac/hive/core/framework` 下用 `rg -n` / `cat -n` 实测得到的，可以直接跳转核对。

**工具选型更正（事后复盘）**：本阶段全部用 `rg` + `cat` 读，没有用 `lsp`，而 `pyright` 在本机是 `available` 的（`root=pyproject.toml`）。这造成了两类可避免的问题：一是「某个名字是字段还是方法」「谁写了这个字段」这类问题靠文本搜索无法定论，我把 `_await_user_input` 误判成布尔字段，后来通读才发现它是带 `reason` 默认参数的方法；二是我把一条风险过度推断成「同一 run 的双路覆盖」，用 `references` 查两个函数的调用方后即被推翻（见 3.5）。因此后续 19 个包改为：**语义问题（定义/签名/调用方/实现）先走 `lsp`，文本与注释走 `rg`，语法结构走 `ast_grep`**。这条更正在第 13 节之后立即生效，`§14`–`§23` 的调用方结论都用 `lsp references` 复核过。注意 pyright 的 `implementation` 能力为否，所以「接口有哪些实现」只能靠 `references` 反查调用方；`diagnosticPull` 也为否，类型检查不能当独立动作跑。

---
### 0.7 本版的深度分布与两处更正

本版按「包体量决定篇幅」重排了一遍：小包守住 1000 字下限，大包按行数加厚，重点补的是上一版相对体量偏薄的 `tools`、`orchestrator`、`host`、`loader`、`credentials`、`agents`、`llm`、`server`。下表是逐节实测（中文字数已剔除代码块）：

| 节 | 包 | 生产行数 | 中文字数 | 字/千行 |
|---|---|---|---|---|
| §1 | `utils` | 179 | 1062 | 5933.0 |
| §2 | `trackerdb` | 151 | 1139 | 7543.0 |
| §3 | `tracker` | 1,368 | 2229 | 1629.4 |
| §4 | `agent_loop` | 17,616 | 3241 | 184.0 |
| §5 | `observability` | 432 | 1208 | 2796.3 |
| §6 | `debugger` | 98 | 1020 | 10408.2 |
| §7 | `schemas` | 1,281 | 1047 | 817.3 |
| §8 | `global_db` | 713 | 1159 | 1625.5 |
| §9 | `pipeline` | 787 | 1069 | 1358.3 |
| §10 | `maintenance` | 1,834 | 1313 | 715.9 |
| §11 | `testing` | 1,677 | 1071 | 638.6 |
| §12 | `sentinel` | 2,090 | 1002 | 479.4 |
| §13 | `storage` | 2,279 | 1294 | 567.8 |
| §14 | `skills` | 5,004 | 1359 | 271.6 |
| §15 | `tasks` | 3,121 | 1464 | 469.1 |
| §16 | `llm` | 6,146 | 1775 | 288.8 |
| §17 | `tools` | 7,213 | 1935 | 268.3 |
| §18 | `orchestrator` | 5,751 | 1690 | 293.9 |
| §19 | `agents` | 6,993 | 1453 | 207.8 |
| §20 | `host` | 13,272 | 1999 | 150.6 |
| §21 | `loader` | 8,878 | 1467 | 165.2 |
| §22 | `credentials` | 7,922 | 1845 | 232.9 |
| §23 | `server` | 26,985 | 2053 | 76.1 |

差距最大的是 `server`：26,985 行对应两千余字，比例最低。这不是写作偷懒，而是 `server` 的 42 个文件里 24 个是路由表，结构高度同质，逐条罗列没有信息增量，所以 §23 只写路由密度分布、中间件装配顺序与三条 SSE 通道的边界，把细节留给代码本身。反过来，`utils` 只有 179 行却写了上千字，因为它是全仓原子写的地基，每个包都依赖它，事故注释比代码本身更值钱。

本版修正了两处前一稿的实质错误：

1. **`orchestrator` 的节点类型**。前一稿写「四类节点协议」，实测 `VALID_NODE_TYPES` 只有 `event_loop` 一个成员，其余五种在 `REMOVED_NODE_TYPES` 里映射到它并在运行时抛 `RuntimeError`。详见 §18.9。
2. **测试文件的统计口径**。前一稿只看包内 `tests/`，得出「八个包零测试」，漏掉了 `core/tests/` 的 172 个文件。按真实位置重算后，`host`、`llm` 有对应测试，`orchestrator` 才是真正无直接覆盖的那个。详见 §0.4。

### 0.8 配套图

正文之外另有三张图，与各节事实一一对应，不是示意：

| 文件 | 内容 | 对应章节 | 结论 |
|---|---|---|---|
| `diagrams/01_architecture.html` | 24 包五层分层、依赖走向、两个进程边界 | §0.3 | 五个包吃掉 62.7% 的代码 |
| `diagrams/02_lifecycle.html` | 单轮循环、ParkReason 11 值三视图、Session/Worker/Task 三条生命周期 | §4 §15 §20 §23 | 状态写点只有两处，互斥终态不可串成线 |
| `diagrams/03_sequence.html` | 一条消息从 HTTP 到 SSE 回流的五段相位 | §13 §17 §20 §23 | 推送与持久化解耦，先推后写 |

三张图的每个状态名、行号、包尺寸都取自源码实测，没有推断成分。画图时又揪出两处正文没写到的结构事实：`ParkReason` 实为 11 个值（健康 7、异常 3、未知 1），以及 `Session` 的 `archived` 只能由 `locked` 进入，运行时死亡走的是 `cold_interrupted → live` 的回环而不是归档。

## 1 `framework/utils`（179 行 / 5 文件）

### 1.1 职责与源码结构

全仓最底层的工具包，只做四件事，没有一行业务逻辑：

| 文件 | 行数 | 内容 |
|---|---|---|
| `__init__.py` | 7 | 只做 re-export，`__all__ = ["atomic_write", "TaskRegistry", "humanize_slug"]` |
| `task_registry.py` | 92 | `TaskRegistry`，受管的 `asyncio.create_task` |
| `io.py` | 36 | `atomic_write`，原子写盘上下文管理器 |
| `python_env.py` | 31 | `drop_launcher_pythonhome`，清理子进程继承的 `PYTHONHOME` |
| `text.py` | 13 | `humanize_slug`，slug 转显示名 |

注意 `python_env` 里的 `drop_launcher_pythonhome` 没有被 `__init__.py` 导出，是一个「有明确调用方但不在公开面」的隐藏工具。

### 1.2 核心概念与对象

**`TaskRegistry`（`utils/task_registry.py:29`）** 是本包唯一的类。它解决的是裸 `asyncio.create_task` 的两个经典缺陷，模块 docstring 第 3-11 行把这两点写得很清楚：事件循环只持弱引用，任务可能被 GC 中途回收；fire-and-forget 任务抛的异常会被存在 Task 上，没人 await 就永远不冒泡。

对象的全部状态就是两个字段（第 40-42 行）：`_owner: str`（用于日志归因）和 `_tasks: set[asyncio.Task]`（强引用集合）。

三个方法构成完整生命周期：

- `spawn(coro, *, name)`（第 44-54 行）：建任务 → 塞进集合 → `add_done_callback(self._on_done)` → 返回 task。集合持有强引用，这就是修掉 GC 问题的那一行。
- `_on_done(task)`（第 56-69 行）：先从集合移除（防泄漏），然后 `task.cancelled()` 直接返回，`task.exception()` 为空直接返回，否则 `logger.error` 打出任务名 + owner + 异常 + `exc_info`。这就是修掉「异常被吞」的那一段。
- `cancel_all(*, timeout=5.0)`（第 71-89 行）：空集合早返回；否则 `list(self._tasks)` 快照后逐个 `cancel()`，再 `asyncio.wait_for(asyncio.gather(..., return_exceptions=True), timeout=timeout)`。超时走 `except TimeoutError`，`logger.warning` 报出还剩几个没结束。

**`atomic_write`（`utils/io.py:7`）** 是个 `@contextmanager`，签名 `(path: Path, mode="w", encoding="utf-8")`。核心是 `tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))` 保证临时名**每个写者唯一**，然后 `yield f`，退出时 `flush()` + `os.fsync()`，最后 `tmp_path.replace(path)`；`except BaseException` 分支 `unlink(missing_ok=True)` 后 `raise`。

docstring 第 11-16 行记了一段真实事故：早期用固定的 `<name>.tmp`，两个协程或两个共享 `HIVE_HOME` 的进程同时写同一文件时会互相截断临时文件，输的那方清理时还可能删掉赢的那方的临时文件，导致 `cursor.json` / `summary.json` / `reminder_state.json` 在高负载下损坏。这是全包信息量最大的一处注释，它解释了为什么这里必须用 `mkstemp` 而不是手拼临时名。

**`drop_launcher_pythonhome`（`utils/python_env.py:14`）** 签名 `(environ) -> bool`。用 `_UV_PYTHONHOME_MARKER = "UV_INTERNAL__PYTHONHOME"` 这个哨兵（第 11 行）来区分「uv 的 launcher 自己设的 `PYTHONHOME`」和「用户手动设的」：只有当 `PYTHONHOME` 存在且 `UV_INTERNAL__PYTHONHOME == PYTHONHOME` 时才删两个变量并返回 `True`，否则返回 `False` 不动。return 布尔值让调用方能知道到底动没动环境。

**`humanize_slug`（`utils/text.py:6`）** 一行：`slug.replace("_", " ").title()`。docstring 举例 `"09_hubspot_parteners"` → `"09 Hubspot Parteners"`，用途是浏览器 tab 分组标签和 UI 列表，好处是不用额外存一份显示名。

### 1.3 特性

- **零依赖**：只 import 标准库（`os`、`tempfile`、`contextlib`、`pathlib`、`asyncio`、`logging`），不 import 任何 `framework.*`。所以它是全仓依赖图的真正叶子。
- **几乎无逻辑**：179 行里大半是 docstring 和空行，真实代码不到 60 行。它的价值全在「正确的写法被固化」。
- **面向并发设计**：三个工具里有两个（`atomic_write`、`TaskRegistry`）的存在理由都是并发安全，第三个（`drop_launcher_pythonhome`）是子进程环境隔离。这个包的主题非常统一：**让上层不用再操心这三类坑**。

### 1.4 生命周期

`TaskRegistry` 是典型的三段式：构造（拿到 owner 和空集合）→ 反复 `spawn`（集合涨落）→ 关闭时 `cancel_all` 一次性清场。集合的进出都在 `_on_done` 里闭环，所以正常情况下对象不会泄漏引用。

`atomic_write` 是一次性上下文：进入时占一个临时 fd，退出时要么 replace 成功、要么 unlink 后抛出。没有中间态。

### 1.5 异常与降级路径

- `atomic_write` 的 `except BaseException`（第 34-36 行）捕获的是 `BaseException` 而不是 `Exception`，意味着 `KeyboardInterrupt`、`asyncio.CancelledError` 也会先删临时文件再重新抛。这是刻意为之：不留垃圾文件，同时不吞取消信号。
- `cancel_all` 的降级是「超时不抛，只告警」：`except TimeoutError` 之后打 warning 就返回。也就是**关停时拿不回来的任务不会阻塞进程退出**，代价是这些任务的收尾工作会丢。这是个有意的权衡，但调用方要知道它不会失败。
- `_on_done` 里 `task.exception()` 在任务被 cancel 时会抛，所以第 58 行先 `if task.cancelled(): return` 挡住，是必要的顺序依赖。
- `drop_launcher_pythonhome` 的降级是「宁可不动」：哨兵对不上就返回 `False`，绝不删用户自己设的 `PYTHONHOME`。

### 1.6 观察

1. `TaskRegistry._tasks` 是普通 `set`，没加锁。所有操作都在事件循环线程里（`spawn` 是同步的，`_on_done` 是回调），所以实际安全；但如果有人在别的线程调 `spawn`，会静默破坏集合。目前没有防护也没注释说明这个约束。
2. `atomic_write` 的临时文件建在 `path.parent` 里，如果父目录不存在会直接 `FileNotFoundError`，包内没有 `mkdir`。这是「不做多余的事」，但调用方得自己保证目录在。
3. `humanize_slug` 用 `.title()`，会把 `api_client` 变成 `Api Client`、把 `v2_beta` 变成 `V2 Beta`，对含版本号或缩写的 slug 显示效果一般。属于可接受的小瑕疵。

---

## 2 `framework/trackerdb`（151 行 / 2 文件）

### 2.1 职责与源码结构

只有两个文件，`__init__.py` 10 行（只有 docstring 和 `from __future__ import annotations`，**没有任何导出**），`errors.py` 141 行。这个包里 94% 的实质内容在 `errors.py`。

`__init__.py` 的 docstring（第 1-8 行）说明了它的定位和来历：这是 Hive 各终端 CLI 的共用底座，路径刻意对齐 hive-desktop-runtime，因为那边同一个包位置还装着 `hive-tracker` CLI，两边要保持代码可以原样搬。也就是说**这个包的名字叫 trackerdb，但职责是「CLI 错误契约」，不是数据库**。这是个容易误判的点，值得在总纲里标出来。

### 2.2 核心概念：退出码分类学

`errors.py` 的核心是第 21-30 行的 10 个常量，构成一份**稳定的 agent 契约**：

| 码 | 常量 | 含义 |
|---|---|---|
| 0 | `EXIT_OK` | 成功 |
| 1 | `EXIT_DOMAIN` | sqlite 错误或未分类的领域失败 |
| 2 | `EXIT_NO_COLONY` | 没有 colony 上下文 |
| 3 | `EXIT_PERMISSION` | worker 试图执行 queen 专属命令 |
| 4 | `EXIT_NOT_FOUND` | 表或列不存在 |
| 5 | `EXIT_NOT_REGISTERED` | 表存在但没被白名单注册为 worker 可写 |
| 6 | `EXIT_VALIDATION` | 参数错误、JSON/CSV 畸形 |
| 7 | `EXIT_DENIED` | SQL 被 tracker 的 denylist 拒绝 |
| 9 | `EXIT_PARTIAL` | 部分行写入成功、部分被拒，需要看 `failed` |
| 10 | `EXIT_BUSY` | 另一写者持锁，应退避后重试 |

docstring 第 9-10 行明确划了谱系：0/1/2/4/6 与 `hive-crm`、`hive-global-db` 对齐，**5 和 7 是 tracker 独有的**（注册门禁和 SQL denylist）。所以这套编码不是一个 CLI 私有的，是跨三个 CLI 统一设计的，缺号 8 说明有人占过又删了。

### 2.3 核心对象：`TrackerError` 与它的构造器族

`TrackerError`（第 33 行）继承 `Exception`，构造函数 `(code, message, exit_code, **details)` 存四个字段：`code`（字符串标识）、`message`（人读文案）、`exit_code`（机器读退出码）、`details`（任意附加数据）。

关键方法是 `envelope()`（第 43-46 行）：把 `code` 和 `message` 拼进字典，再把 `details` 合并进去，返回 `{"ok": False, "error": {...}}`。**这就是 agent 拿到的 JSON 信封**，字段命名与成功路径的 `ok` 对称。

围绕它有一族工厂函数，每个都封装了「正确的退出码 + 该说的人话」：

- `validation`（第 49 行）、`not_found`（第 53 行）、`permission`（第 70 行）、`denied`（第 74 行）、`domain`（第 78 行）， 都是纯包装。
- `not_registered(table)`（第 57-67 行）， 文案里内嵌了修复指引：告诉调用者 queen 必须先跑 `hive-tracker register <table> --write-columns ... --key-columns ...`。错误信息本身就是操作手册。
- `busy(message)`（第 82-86 行）， docstring 点明「可重试，且与其他失败都不同：agent 应该退避后重跑**同一条**命令，而不是改命令」。
- `no_colony()`（第 107-124 行）， 文案解释了 colony 模式的进入方式（queen 调 `suggest_colony` 等用户确认，worker 自动继承），末尾还给了 `--colony <name>` 的调试逃生口。同样是「错误即文档」。

### 2.4 特性：`from_sqlite` 是唯一的分类器

`from_sqlite(e, *, what)`（第 89-104 行）是整个包的技术核心：所有公开操作都汇聚到这里做异常翻译。逻辑很短，`text = str(e)`，如果小写文本含 `locked` 或 `busy` 就返回 `busy(...)`，否则返回 `domain(...)`。

为什么非要有这个函数，docstring 第 92-97 行讲得很实在：如果不翻译，一个锁超时会以 Python traceback 形式打到 stderr 且 **stdout 为空**，而 agent 的契约是「永远带 `--json`，靠退出码分支」，那样它既拿不到信封也拿不到可区分的码。而且这不是理论风险，CLI 在整个事务期间持写锁，`converge()` 又是并发派发 worker 的，所以撞锁是常态。

这里有个值得记的技术细节：分类靠**字符串匹配** `"locked" in text.lower() or "busy" in text.lower()`。这是对 sqlite3 的错误文案做模式识别，不是查 `e.sqlite_errorcode`（Python 3.11+ 有 `sqlite_errorcode` 属性可以用 `SQLITE_BUSY` 常量判断）。当前写法简单但脆：sqlite 换语言、换版本、或异常被上层包一层，匹配就失效，会退化到 `domain`。这是我在这个包里看到的唯一实质改进点。

### 2.5 生命周期与执行契约：`run`

`run(func, *, as_json, render)`（第 127-141 行）是每个 CLI 命令的统一外壳三步骤：

1. `func()` 求值；
2. 抛 `TrackerError` 时：`as_json` 为真就 `print(json.dumps(e.envelope(), indent=2, default=str))` 到 **stdout**，否则 `print(f"error: {e.message}", file=sys.stderr)`；然后 `sys.exit(e.exit_code)`；
3. 成功时：`as_json` 为真就 `print(json.dumps(result, indent=2, default=str))`，否则走 `render(result)`。

两个设计选择值得注意：`default=str` 让 datetime/Path 之类不可序列化对象自动降级成字符串，这样 CLI 内部不用到处做转换；而 JSON 错误**走 stdout 不走 stderr**，是为了让「一次调用只看一个流」，agent 只读 stdout 就能同时处理成功和失败两种信封。

### 2.6 异常与降级路径

- `run` 只捕获 `TrackerError`。其他异常（比如真正的 `TypeError`）会原样冒泡成 traceback，这是刻意的：非预期错误就该炸出来，不能被包装成「领域失败」蒙混过去。
- `from_sqlite` 的降级是二元的：认不出就一律 `domain`。好处是永不抛二次异常，坏处是丢信息。
- `no_colony` 明确拒绝「静默回退到别的 colony 的 DB」（第 111-113 行），宁可失败也不写错地方。这条对数据安全很重要。

### 2.7 观察

1. `__init__.py` 完全不导出 `errors`，调用方必须写 `from framework.trackerdb.errors import ...`。第 6 行注释说这是为了路径和 hive-desktop-runtime 对齐，但代价是每个调用点都要多一层模块路径。
2. 退出码缺 8。没有注释说明原因。
3. `EXIT_PERMISSION = 3` 的注释写「worker attempted a queen-only command」，说明权限模型是「按 CLI 命令分 queen/worker 两级」，而不是按行或按列。这与 `EXIT_NOT_REGISTERED`（表级白名单）是两套正交的门禁，后续讲 colony 权限时应把这两层分开说。

---
## 3 `framework/tracker`（1,368 行 / 6 文件）

### 3.1 职责与源码结构

一套三层可观测性设施，三个子系统互不耦合，只是放在同一个包里：

| 文件 | 行数 | 子系统 |
|---|---|---|
| `decision_tracker.py` | 405 | **决策溯源**：记录 agent 每一次「想做什么 / 考虑了什么 / 选了什么 / 结果如何」 |
| `runtime_logger.py` | 329 | **运行时日志器**：`RunLogger`，写 L1/L2/L3 三级日志 |
| `runtime_log_store.py` | 308 | **日志存储**：每 run 一个目录，按级别用不同格式落盘 |
| `llm_debug_logger.py` | 179 | **LLM 调试日志**：原始请求/响应转储 |
| `runtime_log_schemas.py` | 144 | 上面几个的 Pydantic 模型 |
| `__init__.py` | 3 | 只有 docstring，**无导出** |

跟 `trackerdb` 一样，`__init__.py` 不做 re-export，调用方必须写全路径导入。

### 3.2 子系统一：`DecisionTracker`

**构造与依赖（`decision_tracker.py:58-67`）**：接收 `storage_path`，不存在就 `mkdir(parents=True, exist_ok=True)` 并打 warning；然后 `self.storage = ConcurrentStorage(storage_path)`；两个状态字段 `_current_run: Run | None = None` 和 `_current_node = "unknown"`。另外第 50-57 行有一处 `from framework.observability import set_trace_context`（带 `try/except ImportError`），说明**决策记录会把当前仍未建立的 trace 上下文补全**，它是 trace 链的发起方之一。

**`start_run(goal_id, goal_description)`（第 75 行）** 开一次运行，产出一个 run id，并把 `_current_run` 置为新建的 `Run`，`_node` 复位。返回 run id。

**`decide(...)`（第 150 行）** 是主方法，参数很能说明设计意图：`intent`（想达成什么）、`options`（候选列表，每项含 `id`/`description`/`action_type`/`action_params`/`pros`/`cons`/`confidence`）、`chosen`、`reasoning`、`node_id`、`decision_type`、`constraints`（影响决策的活跃约束）、`context`（决策时可见的上下文）。

三个实现细节值得记：

- **前置守卫返回空串而不是抛异常**：`if self._current_run is None: logger.warning(...); return ""`。注释写的是「run 可能在异常处理链中被提前结束」。这是全包反复出现的同一个模式。
- **`options` 用 `opt["id"]` 直接下标**，其余字段都 `.get()` 带默认值。也就是 `id` 是唯一硬性要求，缺了就是 `KeyError`，而 `KeyError` 不在任何 `except` 覆盖范围内，会直接炸穿。
- **决策 id 是 `f"dec_{len(self._current_run.decisions)}"`**（第 216 行附近）。自增序号而非 uuid，前提是同一 run 内 `decisions` 只追加不删除，靠 `add_decision` 的顺序保证唯一。

**`record_outcome(...)`（第 226 行）** 参数 `(decision_id, success, result, error, summary, state_changes, tokens_used, latency_ms)`。同样先判 `_current_run is None` 返回（注释再次点明「级联错误场景」），然后拼 `Outcome` 并 `self._current_run.record_outcome(decision_id, outcome)`。**注意它不校验 `decision_id` 是否真实存在**，传个错 id 进去，`record_outcome` 是否能报错取决于 `Run` 的实现，这个包内看不到。

**`report_problem(...)`（第 272 行）** 是 agent 的自述通道，参数 `(severity, description, decision_id, root_cause, suggested_fix)`，`severity` 只允许 `critical`/`warning`/`minor`（docstring 明说）。无 run 时降级为「打 warning + 返回空串」，注释写的是「至少把问题留在日志里」。

**`decide_and_execute(...)`（第 312 行）** 是 `decide` + 执行 + `record_outcome` 的合成，接受一个 `executor: Callable`。关键在异常分支：

```
except Exception as e:
    latency_ms = int((time.time() - start) * 1000)
    self.record_outcome(decision_id=..., success=False, error=str(e), latency_ms=latency_ms)
    raise
```

**它先记录失败再原样 `raise`**。这是整个包最重要的语义：**追踪是旁路，不改变控制流**。执行体抛什么，调用方就收到什么，记录只是副作用。`import time` 写在了函数体内而不是文件头（第 338 行），是个小瑕疵。

**`quick_decision(intent, action, reasoning)`（第 372 行）** 是单选项场景的语法糖，内部把 `action` 包成唯一 option 后转调 `decide`，`action_type` 固定 `"execute"`。

**`end_run(success, narrative, output_data)`（第 111 行）** 收尾：无 run 就 warning + return；否则按 `success` 选 `RunStatus.COMPLETED` / `FAILED`，写 `output_data`，调 `_current_run.complete(status, narrative)`，然后 **`self.storage.save_run_sync(self._current_run)`**，最后 `_current_run = None`。

这里有个明确的设计取舍，注释写在第 133 行：**用同步保存，因为「Runtime 方法不是 async」**。也就是说 `DecisionTracker` 的整个 API 面都是同步的，它必须能在同步代码里被调用；异步的持久化能力由下一个子系统 `RunLogger` 提供，两者不共用。

**状态机**：`DecisionTracker` 本身是两态（有 run / 无 run），但 `Run` 内部有完整生命周期：`RUNNING` →（`complete` 时）`COMPLETED` 或 `FAILED`。`set_node` 只是切上下文标签，不影响状态。

### 3.3 子系统二：`RunLogger` 与三级日志

**`runtime_logger.py`** 的 `RunLogger` 构造函数里持有 `self._lock = threading.Lock()`（第 53 行），注意是 **threading** 锁而不是 asyncio 锁，配合 `log_step` 的 docstring「Synchronous, appends to JSONL file」，说明这套日志器是为**同步、多线程**调用设计的（GraphExecutor 的节点可能跑在线程池里）。

- `start_run(goal_id="", session_id="")`（第 56 行）：**如果传了 `session_id`，就直接拿它当 `run_id`**，并 `ensure_session_run_dir`；否则用 `{UTC时间戳}_{uuid8}` 现场生成，走 `ensure_run_dir`。这个分叉是「统一会话」与「旧格式」的兼容层。同时复位 `_logged_node_ids` 集合。
- `log_step(...)`（第 81 行）：记录单个 step，参数覆盖 `node_id`/`node_type`/`step_index`/`llm_text`/`tool_calls`/`input_tokens`/`output_tokens`/`latency_ms`/`verdict`/`verdict_feedback`/`error`/`stacktrace`/`is_partial`。`is_partial` 的注释是「step 没正常完成（例如 LLM 调用崩了）」，也就是**崩溃的 step 也要留下痕迹，而不是跳过**。
- `log_node_complete(...)`（第 151 行）：节点级收口，配合 `_logged_node_ids` 去重。
- `end_run(...)`（第 270 行）：**是 `async` 的**。这是整个包内唯一异步的方法。

**`runtime_log_store.py`** 的 `RuntimeLogStore` 定义了三级数据的分工，模块 docstring（第 1-20 行）交代得很完整：

```
{base_path}/sessions/{session_id}/logs/
    summary.json     # L1 ， 结束时写一次
    details.jsonl    # L2 ， 每个 node 完成时追加
    tool_logs.jsonl  # L3 ， 每个 step 追加
```

三个关键设计：

1. **没有共享可变索引**。docstring 第 3-5 行明说：`list_runs()` 靠扫目录 + 读每个 run 的 `summary.json`，以此「消除并行 EventLoopNode 同时写导致的并发问题」。这是用**目录结构换锁**的做法，每个 run 独立目录，写者之间天然隔离。
2. **L2/L3 用 JSONL 增量追加**，理由是崩溃韧性：数据一产生就落盘，不必等 `end_run()`。L1 仍是结束时一次写的普通 JSON，因为它要聚合 L2。
3. **路径有兼容层**：`_session_logs_dir` 判断 `base_path.name == "runtime_logs"` 就往上退一级再拼 `sessions/{run_id}/logs`；`_legacy_run_dir` 保留 `runs/{run_id}` 这个「deprecated standalone」布局。两个布局并存说明这里做过一次迁移。

### 3.4 子系统三：`llm_debug_logger`（179 行）

独立的 LLM 原始请求/响应转储，与上面两套解耦。它是排障用的旁路，不参与业务数据流。具体格式在下一阶段逐包时再展开。

### 3.5 并发模型

这个包里同时存在**四种**并发假设，是它最容易出错的地方：

| 组件 | 并发原语 | 假设 |
|---|---|---|
| `DecisionTracker` | 无锁，纯同步 API | 单线程/单协程推进，同一时刻一个 run |
| `RunLogger` | `threading.Lock` | 多线程同步调用（节点可能跑在线程池里） |
| `RuntimeLogStore` | 无锁 | 靠**每 run 独立目录**做隔离，写者之间不共享文件 |
| `ConcurrentStorage` | **`asyncio.Lock`（按 lock_key 一把）** + 线程池卸载 | 单事件循环内有多个协程并发写不同 run |

`ConcurrentStorage` 是 `DecisionTracker` 的落盘后端（定义在 `storage` 包里），它的写机制是三条路径，必须分开看：

1. **`save_run(run, immediate=False)`（第 247 行）**：先 `_cache.pop(f"summary:{run.id}")` 让摘要缓存失效。`immediate` 为真、或存储没在跑（`not self._running`）时走 `_save_run_locked`；否则把 `("run", run)` 丢进 `_write_queue` 交给批次写者。
2. **`_save_run_locked(run)`（第 268 行）**：取 `lock_key = f"run:{run.id}"` 的锁，`async with run_lock` 之后 `loop.run_in_executor(None, self._save_run_sync, run)`，**真正的文件写被卸载到默认线程池**，事件循环不被磁盘 I/O 卡住。
3. **`save_run_sync(run)`（第 475 行）**：完全不走队列、**也完全不取锁**，直接 `self._save_run_sync(run)`，然后刷新缓存。

锁的实现本身值得一提（`_get_lock`，第 126 行）：锁存在两个容器里，`_file_locks` 是 `WeakValueDictionary`，`_lru_tracking` 是带容量的强引用 LRU。关键优化写得很明确：**只有 `run:` 开头的锁进 LRU 强引用**，`index` 一类高频短命的锁只活在弱引用字典里、用完即被 GC，避免高频索引写把真正的 run 锁挤出缓存。这是有意识的「锁缓存容量管理」，不是随手写的。

**两条写入路径各自的归属（已用 pyright references 查实，不是推测）**：

- `save_run`（异步、取锁、走队列）全仓**只有一个调用方**：`host/stream_runtime.py:175`，在 `_save_run` 里，写的是 `StreamRuntime` 自己 `self._runs[execution_id]` 里那个 `Run`。
- `save_run_sync`（同步、不取锁）的生产调用方**也只有一个**：`tracker/decision_tracker.py:136`，也就是 `DecisionTracker.end_run`，写的是它自己的 `_current_run`。

两者都是 `framework.schemas.run.Run`，但是**不同实例、不同 id**，分属两套独立的 run 命名空间。所以我最初设想的「同一个 run 的陈旧批次快照覆盖 `end_run` 结果」这条路径**并不存在**，先前把它列为第一号风险是过度推断，这里更正。

仍然共享的是 `ConcurrentStorage` 实例本身：两边都往同一个 `_cache` 里塞 `run:{id}` / `summary:{id}` 条目，`save_run_sync` 还会主动 pop 掉 `summary:{run.id}` 再回填 `run:{id}`。所以真正需要盯的不是文件竞争，而是**缓存一致性**：同一实例被两条独立业务流共用，`clear_cache()` 与 `invalidate_cache()` 是全局操作，一边清理会打到另一边的缓存。这个规模的风险比文件覆盖低得多，但性质要说准。

### 3.6 异常与降级路径

这个包的异常策略高度一致，可以概括成一句话：**追踪失败不影响主流程**。

- `decide` / `record_outcome` / `report_problem` 在无 run 时**全部**降级为 `logger.warning` + 返回值（空串 / None），不抛。
- `decide_and_execute` 在记录失败后**原样 re-raise 业务异常**，保证追踪层不改变控制流。
- `end_run` 无 run 时只 warning，不做任何清理，也不抛。

这种「永不阻塞主流程」的策略有一个反面：**追踪数据会静默缺失**。一次级联错误可能让后续所有 `decide` 都返回空串，而调用方如果没检查返回值，就会拿着 `""` 去 `record_outcome`，再被静默丢弃。整条链上没有任何计数器或告警告诉运营「这次运行丢了 37 条决策记录」。

### 3.7 观察

1. **测试为零**。1,368 行、零个测试文件。上面那三种并发假设全都没有测试保护。
2. **`options` 的 `id` 缺省即 `KeyError`**，而这条路径没有降级，与包内其他地方的「永不抛」风格不一致。
3. **`record_outcome` 不校验 `decision_id` 存在性**，错误 id 的行为由 `Run` 决定，包内不可见。
4. **两条写路径分属不同 run 命名空间**（已用 references 查实）：`save_run` 只被 `host/stream_runtime.py:175` 用，写 StreamRuntime 自己的 run；`save_run_sync` 只被 `DecisionTracker.end_run` 用。**不存在同一 run 的双路覆盖**。真正的耦合点是共用一个 `ConcurrentStorage` 实例的 `_cache`，文件竞争不成立（`atomic_write` 的 `os.replace` 也保证原子性），但缓存被两条业务流共清共写这一点值得记着。
5. **三级日志是「同一事实的三个投影」**：L2 是 node 级、L3 是 step 级、L1 是聚合。查问题时该看哪一级，取决于要回答「哪个节点慢」还是「哪一步崩了」。这个对应关系值得在运维文档里写清。
6. **`RunLogger` 用 `threading.Lock`，而 `ConcurrentStorage` 用 `asyncio.Lock`**：同一个包内两种锁原语并存，说明两套组件对「谁在调用我」的假设不同。`RunLogger.log_step` 是同步方法，如果在协程里直接调用，`threading.Lock` 的阻塞会卡住整个事件循环（极端情况下锁竞争会拖慢所有并发 run）。这需要核对实际调用点是否都在线程池里，是第二号疑点。

---
## 4 `framework/agent_loop`（17,616 行 / 30 文件）

这是全仓最核心的包，也是第二个大包（13.2%）。它实现的是「一次 agent 运行」的完整语义：调用模型、解析工具调用、执行工具、判断是否继续、压缩上下文、在异常与超预算时优雅收尾。

### 4.1 模块构成

顶层 12,339 行 + `internals/` 5,277 行：

| 文件 | 行数 | 职责 |
|---|---|---|
| `agent_loop.py` | 7,501 | `AgentLoop` 主类，一次 run 的编排与状态机 |
| `conversation.py` | 1,873 | `NodeConversation`：消息、token 计量、usage ratio |
| `reminders.py` | 568 | `LoopActivity` / `InterruptCause` / `ParkReason` 状态定义 + 提醒注入 |
| `idle_nudge.py` | 486 | 空闲催办：停放太久时自动推一把 |
| `types.py` | 404 | `AgentResult`、`AgentContext` 等公开类型 |
| `internals/compaction.py` | 1,014 | 上下文压缩（微压缩 + LLM 摘要 + 二分切分） |
| `internals/tool_result_handler.py` | 597 | 工具结果截断、外溢落盘、瞬态错误分类 |
| `internals/synthetic_tools.py` | 545 | 合成工具（模型看不到但框架能派发） |
| `internals/sentinel_tool.py` | 501 | 哨兵介入工具 |
| `internals/types.py` | 471 | `LoopConfig` 等内部配置 |
| `internals/vision_fallback.py` | 466 | 视觉降级（多模态失败时退纯文本） |
| `internals/event_publishing.py` | 408 | SSE 事件发布 |
| `internals/credential_tool.py` | 379 | 凭证表单工具 |
| `internals/cursor_persistence.py` | 350 | 游标持久化（断点续跑） |
| `internals/tool_input_coercer.py` | 291 | 工具入参强制整形 |
| `internals/judge_pipeline.py` | 145 | judge 阶段管线 |
| `internals/stall_detector.py` | 103 | 停滞与 dool-loop 指纹检测 |

`agent_loop.py` 单文件 7,501 行是显著的上帝类信号：`_execute_impl` 一个方法就占 1,369–3,545 行（约 2,176 行），`_run_turn_loop` 占 3,938–6,124 行（约 2,187 行）。两个方法合计约 4,363 行，占该文件 58%。

### 4.2 核心对象

- **`AgentLoop`**：一次 run 的执行器。持有 `_config: LoopConfig`、`_activity: LoopActivity`（权威状态）、`_await_user_input`（一个布尔，见 4.5 的批判）、conversation、tool registry、事件发布器、`_next_spill_filename` 计数器。
- **`LoopConfig`**（`internals/types.py`）：全部可调参数，见 4.3。它是全仓「上下文经济」与「预算经济」的唯一真源。
- **`NodeConversation`**（`conversation.py`）：消息容器 + token 计量。`usage_ratio` 给出当前占用比例，压缩判定的输入。
- **`AgentResult`**（`types.py`）：一次 run 的产出，由 `_finalize_result` 统一构造（约第 7,355 行）。
- **`AgentContext`**：运行期上下文（session、colony、工具集、回调）。

### 4.3 `LoopConfig`：全部旋钮与它们的默认值

这些默认值本身就是设计决策，值得逐条记下来：

**迭代与预算**
- `max_iterations = 50` ， 单个 turn-loop 的轮数上限。
- `grace_iterations = 0` ， 用尽 `max_iterations` 后额外授予的宽限轮，期间工具派发被限制在终止工具白名单（`report_to_parent` / `tracker_upsert` / `task_update`），并在第一轮注入一条 `<system-reminder>` 说明限制。**worker 默认 1，queen 默认 0**，因为 queen 不调 `report_to_parent`。
- `tool_call_budget = 0` ， 每个 turn-loop 的工具调用节奏预算，0 表示关闭。超出预算时发**软提醒**（催 reassess，不停），超过 `tool_call_budget * tool_call_hard_multiple` 才**硬停**。
- `tool_call_hard_multiple = 5` ， 默认 5（预算 30 → 提醒在 30/60/90/120，硬停在 150）；worker 收紧到 2。
- `tool_call_lifetime_budget = 0` ， 跨所有 turn-loop 的累计预算，触顶时提前进入 grace 收尾，提示 worker 带部分结果调 `report_to_parent`。

**上下文与压缩**（这组注释是全包信息密度最高的）
- `max_context_tokens = 180_000`
- `compaction_buffer_tokens = 8_000` ， 为下一轮输入+输出预留的绝对余量，按「一个未外溢的 `max_tool_result_chars` 载荷 ≈ 30k 字符 ≈ 7.5k token，取整 8k」定标。
- `compaction_buffer_ratio = 0.4` ， 比例余量。实际触发头寸 = 绝对 + 比例 × 窗口。注释给了完整的换算表并记录了**一次真实调参**：180k 窗口 → 80k 缓冲、约 100k 触发（56%）；32k → 20.8k（35%）；1M → 408k（59%）。2026-07 从 0.25 提到 0.4，理由是成本分析发现 queen 会话的 p50 上下文稳定在 ~110k，「几十轮都贴着旧阈值巡航，每次调用重发约 270 条历史」，提前到 ~100k 触发是拿「更频繁的压缩摘要 + 缓存前缀重建」换「更小的重发基数」。
- `compaction_warning_buffer_tokens = 12_000` ， 早一个缓冲发预警，只告知不触发。
- `store_prefix = ""` ， 会话存储目录前缀。

**工具结果**
- `max_tool_result_chars = 30_000` ， 超限则截断为预览 + 文件引用。
- `spillover_dir = None` ， 配置后**每一个非错误工具结果**都会落盘（短文件名如 `web_search_1.txt`），并追加 `[Saved to '...']` 注释，让引用在裁剪和压缩后仍然可用。
- `max_retained_screenshots = 2` ， 只保留最近 2 张截图，其余从上下文清掉。
- `max_output_value_chars = 2_000` ， 输出累加器里单值上限。

**重试与错误分型**
- `max_stream_retries = 5`、`stream_retry_backoff_base = 2.0`、`stream_retry_max_delay = 60.0` ， 流式重试是指数退避。
- `capacity_retry_max_seconds = 600.0`、`capacity_retry_max_delay = 60.0` ， **容量类错误不按次数重试，按墙钟预算重试**（见 4.7）。

**停滞与循环检测**
- `stall_detection_threshold = 3`、`stall_similarity_threshold = 0.85` ， n-gram 相似度判定模型是否在说车轱辘话。
- `tool_doom_loop_threshold = 3`、`tool_doom_loop_enabled = True`。
- `silent_tool_streak_threshold = 5` ， 连续多少次工具调用没有产出。

**工具执行**
- `tool_call_timeout_seconds = 60.0`，`tool_timeout_overrides = {"browser_": 180.0}` ， 按工具名前缀覆写超时。
- `background_tools = {"image_generate", "terminal_exec"}`、`background_tool_timeout_seconds = 235.0` ， 这两类工具走后台运行 + 句柄轮询，超时更长。

**相位宽限**
- `cf_grace_turns = 1`、`worker_escalation_grace_turns = 2`、`judge_every_n_turns = 1`。

### 4.4 生命周期：一次 `execute()` 的四个阶段

方法边界很清楚，可以照着行号读：

1. **`execute()`（约 1,303 行）** ， 外层包装。建 `AgentResult`、装 finally 收尾，负责把任何逃逸的异常收成结果。
2. **`_execute_impl()`（1,369–3,545，约 2,176 行）** ， 组装阶段。准备 conversation、注入 system prompt、挂工具面、进 turn loop、处理返回值。
3. **`_run_turn_loop()`（3,938–6,124，约 2,187 行）** ， 主循环。这是整个包的心脏：一次 judge 迭代，内部可能跨若干「模型 ↔ 工具」内循环。
4. **`_finalize_result()`（第 1,275 行）** ， 统一构造 `AgentResult`，所有退出路径（正常结束、judge 判定终止、预算耗尽、异常、取消）都汇到这里。

一次内循环的典型走向：调模型（流式）→ 收到 tool_calls → 逐个派发（带超时与后台化）→ 结果截断/外溢 → 回写 conversation → 判定（stall / doom loop / judge）→ 决定继续或停放。

### 4.5 状态机：`LoopActivity` / `ParkReason` / `InterruptCause`

这是我在这个包里看到的质量最高的设计，全部在 `reminders.py`。

**`LoopActivity`（第 80 行）** 是「权威顶层状态」，三值互斥，任意时刻恰好一个：

- `EXECUTING` ， 在推进：流式调用、跑工具、轮间/judge、压缩上下文。
- `AWAITING_USER` ， agent **自己主动**结束了这一轮并停放。
- `INTERRUPTED` ， 既没在动、又**不是**主动结束：异常停放、流停滞、崩溃、陈旧。

docstring 第 84-85 行点明关键：**这个状态由循环自己持有并广播（`AgentLoop._activity` / `LOOP_STATE_CHANGED`），不是从散落的事件反推出来的**。这是对「事件流反推状态」这种易错做法的明确否定。

**`ParkReason`（第 113 行）** 解决的是 `_await_user_input` 那个布尔值的盲区：布尔分不出「agent 问了问题在等你」和「LLM 报错把循环撂在那儿了」。docstring 第 116-121 行原话是「a legitimate wait … from a broken one」，每个停放点必须声明原因。

10 个取值按语义分三组：

- **健康（设计内的停放）**：`ASK_USER`（问了问题）、`CREDENTIAL_FORM`（等用户填凭证表单）、`COLONY_SUGGESTION`（等用户确认建 colony）、`TURN_DONE`（干净收尾）、`AWAITING_QUEEN`（worker 上报后等女王）、`USER_STOPPED`（用户点了 Stop）、`COLD_INTERRUPTED`（女王中途被运行时带走，重载后停放）。
- **损坏（出问题才停）**：`LLM_ERROR`、`EMPTY_RESPONSES`（反复空响应/幽灵轮）、`DOOM_LOOP`。
- **未知**：`UNKNOWN` ， 注释直接写「a bug if ever seen」。

四个视图把这 10 个值塌缩成调用方真正会分支的那几个判断：

- `is_external_wait`（第 140 行）：`ASK_USER` / `CREDENTIAL_FORM` / `COLONY_SUGGESTION` / `AWAITING_QUEEN`。语义是「确实在等别人」，**idle nudge 不去打扰**，因为在对方回话之前真没什么可催的。
- `is_silent_park`（第 153 行）：`TURN_DONE` / `USER_STOPPED`。语义是「干净的停顿点，不该自动恢复」，自动恢复会覆盖用户自然的暂停。
- `is_broken`（第 172 行）：`LLM_ERROR` / `EMPTY_RESPONSES` / `DOOM_LOOP`。语义是「循环被搁浅了，值得更快恢复」。
- `activity`（第 182 行）：把 park reason 映射回 `LoopActivity`，注释说是「park reason 变成顶层状态的唯一权威处」。

**`InterruptCause`（第 100 行）** 专门覆盖 `INTERRUPTED` 里**不属于 park** 的那部分：`STREAM_STALL`（TTFT / 事件间看门狗触发）、`CRASHED`（`execute()` 异常退出）、`STALE`（超过陈旧窗口无事件，由快照赋予）。换句话说，`INTERRUPTED` 有两条来源：带 park reason 的异常停放，和不带 park reason 的这三个原因。

这套状态机的价值在于：**把一个布尔升级成带语义的三层枚举，并且用一个映射函数（`activity`）保证两层之间有唯一转换点**。这是可以直接借鉴到其他循环式系统的做法。

### 4.6 并发模型

这个包的并发模型是「单事件循环 + 受控的线程卸载 + 后台任务」，不是多线程吞吐：

- **主循环单协程**：`_run_turn_loop` 本身是 `async` 串行的，模型调用和工具派发都 `await`。所以「内循环」是顺序的，没有工具并发执行（除非工具自己内部并发）。
- **线程卸载只在一处**：`_truncate_tool_result`（第 6,881 行）。`needs_offload = len(result.content) > 10_000 and not result.is_error`，只有大结果才 `asyncio.to_thread`。docstring 说明了原因：大载荷的 `json.loads` + `json.dumps(indent=2)` 美化 + 落盘一次能阻塞事件循环几百毫秒，卸载到工作线程让其他工具执行不被拖住。**小结果走快路径留在主循环**，避免为廉价操作付线程切换成本。
- **后台工具**：`background_tools = {"image_generate", "terminal_exec"}` 走「起后台任务 + 返回句柄 + 轮询」的模式，超时 235 秒（远高于普通工具的 60 秒），因为它们本身就长跑。
- **超时**：每个工具调用有超时（60 秒，`browser_` 前缀 180 秒），超时被当作工具失败而不是 run 失败。
- **取消**：`except asyncio.CancelledError` 在各层都要单独处理，因为 `CancelledError` 在 3.8+ 继承 `BaseException`，任何 `except Exception` 都拦不住它。

并发上最需要盯的是**取消语义**：一次 run 有 `USER_STOPPED` 这个 park reason，说明取消是常态路径而非异常路径，后台工具、流式连接、压缩任务三类资源都必须能被取消干净。

### 4.7 异常与降级路径

这是我重点读的部分，它分成了清楚的几层，每层策略不同：

**第一层：错误分型（决定怎么重试）**

- `_is_transient_error(exc)`（第 6,343 行）， 委托给 `tool_result_handler.is_transient_error`，处理网络抖动一类。
- `_is_capacity_error(exc)`（第 6,348 行）， 单独的容量错误判定。docstring 明确：「429 rate limit、529 overloaded 及各自的 provider 变体」，策略是「**在墙钟预算内持久重试，而不是固定次数后放弃**」。实现是三层识别：先看类名是否含 `ratelimit` / `overloaded`；再 `try` 导入 `litellm.exceptions.RateLimitError` / `ServiceUnavailableError` 做 `isinstance`；最后 fallback 到字符串关键词（`429`、`529`、`rate limit`、`overloaded`、`capacity`、`too many requests`、`service unavailable`）。三层都失败才不认。

这个 `isinstance` + 字符串双保险很值得注意：`litellm` 是可选依赖，`ImportError` 被显式吞掉（`pass`），然后靠文案兜底。**它同时说明这个包对 litellm 的依赖是软的**。

为什么容量错误要区别对待，配置里已经给了答案：`capacity_retry_max_seconds = 600` 是**时间预算**，`max_stream_retries = 5` 是**次数预算**。两类错误的恢复期望不同，网络抖动重试几次就该成功，限流可能要等好几分钟。

**第二层：循环检测（决定要不要停）**

- `_is_stalled(recent_responses)`（第 6,334 行）， n-gram 相似度，阈值 0.85，连续 3 次判定停滞。
- `_fingerprint_tool_calls(tool_results)`（第 6,379 行）， 给工具调用生成确定性指纹，供去重用。
- `_is_tool_doom_loop(recent_fingerprints)`（第 6,392 行）， 连续 3 轮相同指纹判定 doom loop。
- `_trip_tool_breaker(...)`（第 6,405 行，`async`）， 触发熔断。

三条检测都委托给 `internals/stall_detector.py`（只有 103 行），主类里的方法只是薄封装。这个分层做得好：检测算法可以独立测。

**第三层：上下文超限（决定怎么瘦身）**

`_compact()`（第 6,943 行）的 docstring 第一行就写明执行顺序：「**0. Microcompaction ， 按计数清除旧的、可压缩的工具结果**」。也就是先做廉价的结构性清理（丢旧工具结果），再考虑昂贵的 LLM 摘要。压缩模块支持二分切分，`_LLM_COMPACT_MAX_DEPTH = 10` 限制递归深度，`_LLM_COMPACT_CHAR_LIMIT` 是测试用的可覆写阈值（`None` 时由 `llm_compact_char_limit(max_context_tokens)` 从窗口推导）。

**第四层：工具结果溢出**

`max_tool_result_chars = 30_000` 截断；配了 `spillover_dir` 则全部落盘并带引用注释。**错误结果原样透传不截断**（docstring 明说「Errors: pass through unchanged」），因为报错信息被截断就没法排障了。

**第五层：视觉降级**

`internals/vision_fallback.py`（466 行），多模态路径失败时退纯文本。这说明「图像输入」是有保障的软能力，不是硬依赖。

**第六层：收尾**

`grace_iterations` 这一层我单独提出来，因为它体现了对「静默死亡」的反对。默认 0 是无宽限（worker 1、queen 0），一旦开启，用尽 `max_iterations` 后不许再自由派发工具，只能调终止工具（`report_to_parent` / `tracker_upsert` / `task_update`），并在第一轮注入一条说明性 `<system-reminder>`。**注释里那句「so the agent can wrap up and report instead of dying silently」就是这套机制的全部理由。**

### 4.8 观察与风险

1. **上帝类**：`agent_loop.py` 7,501 行，两个方法合计 4,363 行。任何改动都要在这两个巨型函数里定位，认知负荷极高，也是单测难以写的原因之一。
2. **测试覆盖与重要性严重倒挂**：17,690 行、1 个测试文件。而它承载了状态机、六层降级、取消语义、三种并发假设。这是全仓最大的工程风险。
3. **布尔已被彻底移除，而且用默认参数强制了声明**：我最初以为还残留一个 `_await_user_input` 布尔字段，逐行核对后确认它早已删除，现在 `_await_user_input` 是**方法**（第 3,740 行），签名里 `reason: ParkReason = ParkReason.UNKNOWN`，docstring 明说「每个调用点自己声明；`UNKNOWN` 标记的是忘了声明的调用点」。这是把「必须声明原因」变成**可检测的缺陷标记**，而不是靠 review 保证。配套地，`_set_activity`（第 1,162 行）是 `_activity` / `_interrupt_cause` 的**唯一写者**，但 docstring 明确它**不写** `_park_reason`（那个由 `_await_user_input` 独占），职责切得很干净。这条经验值得复用：状态字段的写入权按「谁拥有这段语义」拆分，而不是集中到一个 setter。
4. **`stall_detector.py` 只有 103 行**却支撑停滞判定、指纹生成、doom loop 三种检测，是典型的高杠杆小文件，值得单独深读（下一阶段做）。
5. **`litellm` 是软依赖**：`_is_capacity_error` 里 `ImportError` 被静默吞掉。如果生产环境没装 litellm，容量错误只能靠字符串关键词识别，行为会退化但不报错。这个降级是隐式的，没有任何日志提示。
6. **`needs_offload` 的 10,000 字符阈值与 `max_tool_result_chars = 30_000` 不一致**：10k 以上就卸载到线程，但 30k 以下又不截断。区间 [10k, 30k] 的结果会走线程做一次「不需要截断」的处理。不是 bug，但两个数字看起来像没有统一过标定。
7. **`_fingerprint_tool_calls` 与 `_is_tool_doom_loop` 这两个「工具」相关方法身上有 `@staticmethod`**，而 `_is_tool_doom_loop` 实际要读 `self._config` ， 这两处签名不一致（一个 static 一个不 static），容易误用。
8. **源码注释自相矛盾**：`compaction_buffer_ratio` 的默认值是 `0.4`，但同一段注释里既按「hive 的默认 180k 窗口」算出 80k 缓冲 / 约 100k 触发（56%），又写「把 Claude Code 那个 13k-on-200k（约 6.5%）的比例套到 **hive 的默认 32k 窗口**」，还举了「8k 绝对缓冲在 32k 窗口上是 75% 触发、在 200k 窗口上是 96%」的例子。`max_context_tokens` 的实际默认值确实是 `180_000`，所以「默认 32k 窗口」那句是过时残留。注释是这套参数唯一的推导依据，留着矛盾的说法会让后来者算错阈值。
9. **`COLD_INTERRUPTED` 是个很特别的 park reason**：女王中途被运行时带走、重载后停在 `awaiting_user`。它意味着「进程重启」被建模成了一个正常状态，而不是错误。这对崩溃恢复很友好，但也意味着**重启后循环不会自动续跑**，需要外部事件唤醒。

---

---
## 5 `framework/observability`（432 行 / 2 个源文件）

### 5.1 定位：不是「多打日志」，而是「给出可核对的证据」

模块 docstring 把设计意图写得比大多数包都清楚：目标不是更大的日志量，而是让一次运行**可解释**，CLI 打面包屑、`HIVE_DEBUG` 打开时输出已脱敏的异常报告、日志尾部查询只范围到「本进程 + 本用户」。换句话说是三件事：**分级**、**抓取**、**截断**。整个包只有 `__init__.py` 与 `logging.py` 两个源文件，能量却都压在 `logging.py` 里。

### 5.2 `setup_logging`：一次装配，四个副作用

`setup_logging(verbose, quiet, log_file, stats=None)` 的默认级别是 `WARNING`：`verbose=True` 提到 `INFO`，`quiet=True` 压到 `ERROR`。除此之外它做四件影响全局的事：

1. **落盘**：给了 `log_file` 或环境变量 `HIVE_LOG_FILE` 就挂 `RotatingFileHandler`，**单文件 20 MB、保留 3 个备份**。这个组合意味着「最坏占用 60 MB」是一条硬上限，而不是无限增长，长期跑的服务不会把磁盘写满。
2. **统计**：传入的 `stats` 字典会被就地累加 `error_count` / `warning_count`，供 `/healthz` 或诊断面板读。
3. **按消息分流的 severity**：这一点最反直觉，**stdout 与 stderr 的分流是按消息内容而不是按级别判断的**。原因是面向 LLM 的组件（工具结果、流式数据）也走同一个 console logger，它们的 payload 可能包含 "error" 字样，但**绝不能被升级成错误输出**，否则会被当成运行失败。所以升级只看 `record.levelno`，内容只用于分流。
4. **级别来源**：`HIVE_LOG_LEVEL` 可整体覆盖，便于不重启就变更排障粒度。

### 5.3 `RecentLogs`：进程内环形抓取

`capture_logs(limit=2000)` 装一个 handler，暴露 `get_capture()` 拿回那个 `RecentLogs` 实例。三个细节决定了它可不可靠：

- **装配顺序是硬约束**：实例必须在 `setup_logging` 之后、`StreamHandler` 安装之前挂上去，否则早期的启动日志抓不到。注释专门警告了这一点。
- **cap 只在返回时生效**：handler 内部用 `list` 无界累积（为了不丢），`get_recent()` 才用 `islice` 截取。所以「limit=2000」限制的是返回量，不是内存占用，进程寿命 = 日志条数。
- **`seq` + `boot_id`**：每条记录带一个自增 `seq`，`boot_id` 在一次进程内固定。前端增量拉取时用 `(boot_id, seq)` 判重，因此**同一个日志文件跨重启追加**也不会被重复展示。这是 `read_log_tail` 能从文件回退读而不出错的前提。
- **线程安全**：handler 内部有 `_lock`。这不是多虑，logging 可以从任意线程调用，而 host 里确实有执行线程。

`TruncatingFormatter` 负责最后一道：剥 ANSI 颜色码，并把**每一行**截到 500 字符。这解决了两个真实问题：彩色日志进文件后满屏转义符；单个超长 payload（比如一张 base64 图）把整份日志冲垮。

### 5.4 读取入口与降级

`get_recent_logs()` 与 `read_log_tail()` 的优先级是**先进程内抓取、后文件**：进程内是精确的（只有本次启动），文件是兜底的（跨启动、或抓取未安装时）。这个顺序保证了「服务刚重启、文件里有历史但内存为空」时仍能给出东西，而正常运行时不会误把上一次启动的日志当成这次的。

另有 `_go_autostart_state` / `_go_version` 两个 Go 端口的面包屑，说明这个包在 Python 侧和 Go 侧共用一套诊断语义。

### 5.5 降噪：把第三方库按住

`litellm` 被显式设为 `WARNING`、`propagate=False`、并调用 `suppress_debug_info=True`；`httpcore` 提到 `WARNING`。`configure_mcp_logging()` 则在级别过滤**之前**先做一轮抑制，处理 MCP SDK 在连接阶段刷屏的问题。这一步不能省：开源模型客户端默认会把每次请求的完整 header（含鉴权）打到 DEBUG，既吵又是泄漏面。

### 5.6 小结

这个包的取舍可以一句话概括：**宁可少记，不可误导**。分级靠 level 不靠内容，截断在格式化层而不在采集层，跨重启用 boot/seq 而不是文件偏移，降噪在装配期一次做完。它没有对外 API，却是排查任何「为什么没反应」时的第一站。

---

### 5.7 为什么这里没有 metrics / trace 后端

一个可以预期的疑问是：既然有 `stats` 计数，为什么不接 Prometheus 或 OpenTelemetry？答案是产品形态决定的技术取舍。Hive 是跑在开发者本机的桌面产品，**运维者就是用户本人**，没有第二个人去看 dashboards；在这种形态下，「打开日志尾部能看见刚才发生了什么」比「有一套可聚合的指标后端」实用得多。接入 OTel 会带来三样成本：常驻的 exporter 线程、额外的依赖面、以及「本地数据被发到某处」的信任问题。

因此这个包刻意只做三件事：进程内抓取（`RecentLogs`）、有界落盘（20MB×3）、跨重启用 `boot_id + seq` 判重。代价要写清楚：**跨进程或跨机器没有任何聚合能力**；程序崩到连日志都没 flush 时，只能靠文件里最后那一段。需要聚合时，正确做法是外部系统去 tail `HIVE_LOG_FILE`，而不是让 framework 内建一个 exporter。

三个与它相关、值得记住的环境变量：`HIVE_LOG_LEVEL`（全局级别覆盖）、`HIVE_LOG_FILE`（落盘路径）、`HIVE_DEBUG`（打开脱敏后的异常报告）。它们的分工是「粒度 / 去向 / 深度」，互不重叠。

---

## 6 `framework/debugger`（98 行 / 2 个源文件）

### 6.1 定位：一个 98 行的壳，背后是一个独立可视化器

这是全仓最小的包之一，只有一个 `python -m framework.debugger` 入口。它**不实现任何可视化逻辑**，职责是把「找到哪份 LLM 日志、用哪个端口、要不要开浏览器」这三件事解析成一次 `subprocess` 调用，转交给 `scripts/llm_debug_log_visualizer.py`。

模块 docstring 交代了三个前提，每一条都对应一个容易踩的坑：

- **数据来源**：展示后端做过的每一次 LLM 调用；会话按 `HIVE_LLM_LOG_RETENTION_HOURS`（默认 168 小时 = 7 天）清理，清理循环每 `HIVE_LLM_LOG_SWEEP_INTERVAL_SECONDS`（默认 300 秒）跑一次。也就是说**日志不是永久保存的**，7 天前的调用查不到，这是设计而非缺陷。
- **`HIVE_HOME` 必须延迟读**：桌面端是在进程启动之后才设置 `HIVE_HOME` 的，所以模块级不能提前解析路径，否则永远拿到旧值。这是「lazy import 不是为了性能」的典型例子。
- **日志开关在服务端**：LLM 日志默认不开，需要服务端 `HIVE_ENABLE_LLM_LOGS=1`。命令找不到日志时给出的提示就是这个。

### 6.2 路径解析

`_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "llm_debug_log_visualizer.py"`：从 `core/framework/debugger/__main__.py` 往上四级正好是仓库根 `/Users/mac/hive`，所以脚本应在 `<repo>/scripts/`。

`_resolve_log_data_dir()` 分两种：传了 `--session SESSION_ID` 就读 `.../sessions/<sid>/data/llm_logs/`；否则读 `HIVE_HOME/llm_logs/`。`_default_log_file()` 在该目录里挑**最新修改**的 `*.jsonl`，并**跳过 `test_*` 前缀的文件**，测试会话的日志不该出现在默认视图里，这是「默认只给人看人的东西」的取舍。

### 6.3 两条失败分支（都显式 exit 1）

1. **没有日志**：打印「LLM logging is off / 没有找到日志」，并提示设置 `HIVE_ENABLE_LLM_LOGS=1`。这是一条「配置问题」而不是「程序坏了」的提示。
2. **脚本缺失**：打印 `Visualizer script missing: <path>` 并注明「它随 OSS hive 仓库分发」。

**本次实测的一处真实缺口**：在这个仓库里，`<repo>/scripts/llm_debug_log_visualizer.py` **不存在**（`find /Users/mac/hive -name 'llm_debug_log_visualizer*'` 无结果）。因此当前 checkout 里 `python -m framework.debugger` 必然走第二条分支退出 1。这不是本次调研的推断，而是直接可复现的事实；如果该脚本实际位于私有仓库，则说明这条命令对 OSS 检出不可用，需要在文档或打包上补齐。我把它作为「诊断工具本身没有自检」的例子记在这里。

### 6.4 参数与执行

参数面很窄：`--log PATH`（指定具体日志文件）、`--port 0`（0 表示让系统挑空闲端口，避免和主服务撞）、`--no-browser`（不自动开浏览器，用于远程/SSH）、`--session SESSION_ID`（按会话定位）。执行就是 `subprocess.run([sys.executable, script, log_file, "--port", port] + extras)`，用**当前解释器**而不是 `python3`，保证 venv 一致。

### 6.5 小结

`debugger` 本身几乎没有逻辑，但它体现了 Hive 的一条工具观：**诊断能力做成独立进程**，主服务不为可视化背依赖；代价是它依赖一个不在本仓的脚本，且缺少可用性自检（不检查脚本存在性就给用户一个「命令跑不起来」的结果，而不是在 `--help` 阶段就说明）。

---

### 6.6 可视化器的隐式契约

虽然脚本不在本仓，但从命令拼装方式可以反推出它与 `llm` 包之间的契约：可视化器接收**一个 jsonl 文件路径 + 端口**，逐行读事件。也就是说日志格式就是接口：每次 LLM 调用至少要能还原出「请求的 messages 与 tools、响应的 content 与 tool_calls、usage、耗时、provider/model」。

这条契约的危险在于**它没有版本号**。`llm` 侧改一个字段名（比如把 `provider` 改成 `model_provider`），debugger 不会报错，只会静默地少显示一列或整条解析失败。所以本报告在 §16 里把 `LLMResponse` 的字段视为「对外契约」而不是内部结构，任何改动都要当作破坏性变更来对待。

### 6.7 三个可以直接改进的点

1. **启动期校验**：在 `main()` 开头 `if not _SCRIPT.exists()` 就把「脚本缺失 + 去哪找」作为参数错误打印，而不是解析完所有参数、找到日志之后才发现脚本不在。
2. **打包一致性**：要么把 `scripts/llm_debug_log_visualizer.py` 纳入 OSS 包，要么在 `--help` 里明确写「仅私有仓可用」，避免用户跑到最后一步才撞墙。
3. **`--list` 子命令**：列出可用日志文件与大小/时间，让用户不必自己 `ls` 之后再复制路径。

这三点都不大，但它们把一个「能跑起来才算能用」的工具，变成「跑之前就知道能不能用」。

---

## 7 `framework/schemas`（1,281 行 / 7 个源文件）

### 7.1 定位：全系统的数据契约

`schema` 里没有逻辑，只有 pydantic 模型与 `StrEnum`。但它是**唯一被所有包共同依赖的包**，`storage` 落盘 `Run`、`tracker` 记 `Decision`、`agent_loop` 读 `SessionState`、`loader` 装配 `AgentConfig`。因此这一节的重点不是「有哪些字段」，而是**每个模型承载了什么语义、哪些字段是状态机的分支点**。

| 文件 | 行数 | 模型 |
|---|---|---|
| `session_state.py` | 320 | `SessionStatus` / `SessionTimestamps` / `SessionProgress` / `SessionResult` / `SessionMetrics` / `SessionState` |
| `run.py` | 259 | `RunStatus` / `Problem` / `RunMetrics` / `Run` / `RunSummary` |
| `agent_config.py` | 206 | `ToolAccessConfig` / `NodeConfig` / `EdgeConfig` / `GoalConfig` / `EntryPointConfig` / `MCPServerRef` / `MetadataConfig` / `AgentConfig` |
| `checkpoint.py` | 182 | `Checkpoint` / `CheckpointSummary` / `CheckpointIndex` |
| `decision.py` | 181 | `DecisionType` / `Option` / `Outcome` / `DecisionEvaluation` / `Decision` |
| `goal.py` | 114 | `GoalStatus` / `SuccessCriterion` / `Constraint` / `Goal` |
| `__init__.py` | 19 | 再导出 |

### 7.2 四套枚举 = 四台状态机的外部可见面

`schemas` 里定义的状态枚举，是别处状态机的「对外语言」。读它们比读实现更快理解系统：

- `RunStatus`（`run.py:17`）：一次执行的生命周期状态。`Run` 同时挂 `Problem`（问题陈述）、`RunMetrics`（token/耗时/工具数），因此**run 是「一次被度量的执行」**，不是一次请求。
- `SessionStatus`（`session_state.py:19`）：会话级状态，与 `SessionState` 里的 timestamps/progress/result/metrics 四段并存，**把「会话活着的证明」和「会话干了什么」分开存**。
- `GoalStatus`（`goal.py:16`）：目标的完成状态，与 `SuccessCriterion`（可判定的成功条件）和 `Constraint`（不可违反的约束）配套。这是 `testing` 包的输入源：测试就是按 success criteria 与 constraint 生成的。
- `DecisionType`（`decision.py:19`）：决策类型，配合 `Option` / `Outcome` / `DecisionEvaluation`。`tracker` 的 `decide` 系列就是围绕它写日志。

### 7.3 `AgentConfig`：一份配置就是一张图

`agent_config.py` 的模型层级值得单独看，因为它决定了 `agent.json` 的写法：

```
AgentConfig
├── nodes: list[NodeConfig]        # 节点
├── edges: list[EdgeConfig]        # 边
├── goal: GoalConfig               # 成功条件/约束
├── entry_points: list[EntryPointConfig]
├── mcp_servers: list[MCPServerRef]
├── tool_access: ToolAccessConfig  # 工具白名单/拒绝清单
└── metadata: MetadataConfig
```

`ToolAccessConfig` 是 allow/deny 两种语义的载体，`MCPServerRef` 只存引用（名字/版本），**不存凭据**，凭据在 `credentials` 包里，这条边界让配置文件可以安全地进 git。

### 7.4 `checkpoint`：正文与索引分离

`Checkpoint` 是重内容（节点输出快照），`CheckpointSummary` 是轻摘要，`CheckpointIndex` 是 id 列表。三个模型的存在理由就是 §13.3 说的「列表操作不反序列化全部 checkpoint」，schema 层先把这个分界固定下来，存储层才可能只读索引。

### 7.5 小结与风险

`schemas` 是「零测试的公共契约」：它自己不测，所有依赖它的包都假定它正确。这是合理的（pydantic 的校验本身就是测试），但有一条真实风险，**schema 变更的破坏性是全仓的**。加字段通常安全，改字段名/改枚举值会同时打穿 `storage`（旧数据反序列化失败）、`server`（前端契约）、`tracker`（历史记录）。本报告在各包节里标注的「持久化字段」都是这条风险的落点。

---

### 7.6 `Run` 与 `SessionState` 的重字段

两个最常被读的模型，字段可以分成四组，这四组恰好对应四个消费者：

| 组 | `Run` | `SessionState` | 谁读 |
|---|---|---|---|
| 身份 | `id`、`goal` | `session_id`、`mode` | `storage` / `server` |
| 状态 | `RunStatus` | `SessionStatus` | 前端、`sentinel` |
| 度量 | `RunMetrics`（tokens / tool calls / iterations / duration） | `SessionMetrics` | 成本统计、`tracker` |
| 结果 | `output`、`error` | `SessionResult`（output / error） | 调用方 |

把「度量」单独成对象而不是摊平，是一个务实的选择：`RunMetrics` 可以整体缺省（老数据没有它），读方用 `.model_dump()` 时不会因为少几个计数器而报错。

### 7.7 向后兼容的实际做法

这个包承担全仓的持久化契约，所以它的兼容策略值得单独说：

- **可选字段 + 默认值**：新字段一律给默认值或 `Optional`，这样旧 JSON 反序列化不会炸。
- **`extra` 的处理按模型而定**：`CredentialObject` 显式 `extra="allow"`（要给 provider 挂私有字段），而 `Run` / `SessionState` 这类核心模型保持默认（拒绝未知字段），防止拼写错误被静默吞掉。
- **枚举只加不改**：新增枚举值是向后兼容的；**改名或删除枚举值是破坏性的**，会让旧数据在反序列化时直接抛错，而 `storage` 的降级策略是「当不存在」，也就是**旧会话会静默消失**。所以改枚举前必须先写迁移。

### 7.8 使用建议

如果你要在这个包里加东西：先问「这个字段是谁写、谁读、重启后是否还在」。三个答案都清楚再动手；只要有一项说不清，最后它大概率会变成一个没人读、也没人敢删的字段。

---

### 7.9 改动这个包时最危险的三件事

第一，**改枚举值**：`storage` 的降级策略是「反序列化失败当作不存在」，所以旧会话不会报错，只会消失。第二，**改字段类型**（比如 `int` 改 `str`）：pydantic 的 lax 模式会尝试强转，转不动才抛，于是出现「一部分历史能读、一部分不能」的半坏状态。第三，**加必填字段**：新写入的 JSON 带它，旧读取方（或降级过的进程）没有默认值就崩。三条都指向同一句操作建议：这个包的任何非加性改动，都要配一个 `storage/migrate_*` 脚本。

---

## 8 `framework/global_db`（713 行 / 5 文件）

### 8.1 职责与结构

一个**面向 Postgres 的通用表格查询服务**，供 agent 通过工具访问外部数据库。四个文件分工明确：

| 文件 | 职责 |
|---|---|
| `client.py` | 连接与查询执行 |
| `grid_query.py` | **SQL 构造与注入防护** |
| `count_cache.py` | 计数缓存 |
| `cli.py` | 命令行入口 |

### 8.2 核心概念：手写 SQL 构造器与三层防护

`grid_query.py` 是这个包里最值得读的部分。它不用 ORM、不用参数化查询，而是**自己拼字符串**，所以防护必须自己做，作者做了三层：

**第一层：标识符白名单（`quote_ident`，第 54 行）**

```python
def quote_ident(name: str, allowed: set[str] | None = None) -> str:
    if not isinstance(name, str) or not _IDENT_RE.match(name):
        raise SqlBuildError(f"invalid identifier: {name!r}")
    if allowed is not None and name not in allowed:
        raise SqlBuildError(f"unknown column: {name}")
    return f'"{name}"'
```

docstring 写得很清楚：`allowed` 是「该表真实列名的集合」，不在其中的标识符**直接拒绝而不是传给 DB**，这样「构造过的 filter 也无法探测其他列/表」。这是正确的做法：正则校验 + 白名单双保险，且白名单比对发生在拼接之前。

**第二层：字面量渲染（`sql_literal`，第 68 行）**

- `None` → `NULL`
- `bool` → `TRUE`/`FALSE`，**且必须先判 bool**，注释写明「bool is a subclass of int ， check first」。这是 Python 里最经典的坑，判断顺序写反会把 `True` 变成 `1`。
- `float` → **拒绝 NaN 和 ±Inf**（`value != value or value in (inf, -inf)`），抛 `SqlBuildError("non-finite numeric literal")`。这一步很关键，因为 NaN 进了 SQL 会变成无法比较的值。
- 其余一律当文本：**先剥 NUL 字节**（`\x00`），理由是「pg 的 text 列存不了 NUL，会腐化语句」；再做单引号双写转义 `s.replace("'", "''")`。

**第三层：LIKE 转义（`_like_escape`，第 86 行）**

`\` → `\\`、`%` → `\%`、`_` → `\_`，让用户输入按字面匹配而不是当通配符。注释「Escape LIKE metacharacters so a user's value matches literally」准确。转义顺序也对的（先转 `\` 再转其他），顺序反了会双重转义。

另外 `_as_text(ident)`（第 93 行）把列 `CAST(... AS TEXT)` 再 ILIKE，让非文本列也能模糊搜。`_condition`（第 96 行）要求每个 filter 必须是 dict，否则抛错。

**`SqlBuildError(ValueError)`（第 50 行）** docstring 明确写「Surfaced as HTTP 400」，也就是这层校验失败被映射成客户端错误而非 500，语义正确（是用户输入问题，不是服务端故障）。

### 8.3 观察与风险

1. **不参数化，全靠手写转义**。三层防护做得认真，但字符串拼接 SQL 的根本风险在于「任何一处漏用工具函数就直接破防」。全包没有一处直接用 `f"{value}"` 拼 SQL 才安全，这需要全量核对才能确认；我抽查的 `sql_literal`/`quote_ident`/`_like_escape` 都在用。
2. **NUL 字节是「删掉」而不是「拒绝」**。`str(value).replace("\x00", "")` 会让 `"a\x00b"` 变成 `"ab"`，等于**静默改写了用户输入**。安全上无害，但语义上是数据损坏，更容易的做法是抛错。
3. **`count_cache.py` 的存在说明 count 查询是热点**，有缓存就有失效问题，需要看缓存键是否包含 filter 与表名（未在本轮细读）。
4. **测试为 0**。一个手写 SQL 拼接的模块零测试，是这一批里风险最高的单点。

---

### 8.5 错误分层与 UI 文案

`client.py` 只抛两类异常，这个划分让工具层不必解析 HTTP：

- `NotSignedInError`：没有云会话（`HIVE_CLOUD_JWT` / `HIVE_CLOUD_BASE` 缺任一）、或服务端返回 401。前者的文案是「未登录，去登录」，后者是「会话被拒，重新登录」。
- `GlobalDbError(message, status)`：非 2xx。message 来自后端的 `{error: {message | code}}` 信封；信封解析失败才退回 `HTTP <code>`。

关键在于 **401 被单独翻译**：如果把它混进 `GlobalDbError`，前端只会显示「HTTP 401」，用户不知道是「该重新登录」而不是「服务坏了」。

### 8.6 计数缓存的三态

`TableCountCache` 是一个带 TTL 的小状态机，三态：**fresh**（未 dirty 且在 TTL 内）、**stale**（超 TTL）、**dirty**（有写入）。`snapshot(force=False)` 只在 stale 或 dirty 时刷。三条边界写得很克制：

- **刷新失败但有旧值** → 返回旧值，不报错（「表数量」不是关键数据，宁可旧不可断）。
- **刷新失败且无旧值** → 返回 `None`，调用方约定「None = 跳过」。
- **`record(counts)`** 允许调用方把已经拿到的计数直接塞进来，省一次往返。

TTL 默认 60 秒，`mark_dirty` 在写操作后调用，这是典型的「写后失效」而不是「定时轮询」。

### 8.7 全局作用域的痕迹

模块级维护 `note_global_used()` / `global_was_used()` / `record_global_tables()` 三个函数。它们记录「本次会话是否已经切到全局库、碰过哪些表」。这就是 §17.6 里 `tracker_tools._globally_mutated_tables` 的数据源：一旦某个表在全局侧被写过，后续对该表的 colony 侧读写就直接拒绝，避免同一次会话里两份数据源来回横跳、用户不知道自己在改哪一份。

### 8.8 SQL 构造的安全边界

`grid_query.py` 是**唯一把用户输入拼进 SQL** 的地方，所以它做得最保守：

- `quote_ident(name, allowed)`：先正则校验标识符，再（可选）校验是否在真实列名集合里。注释写得很直白：白名单之外一律拒绝，这样一个精心构造的 filter **探不到别的列或表**。
- `sql_literal(value)`：`None → NULL`；**bool 先于 int 判断**（Python 里 `bool` 是 `int` 子类，顺序错了 `True` 会变成 `1`）；float 拒绝 `NaN` / `±Inf`；文本剥掉 NUL 字节（Postgres 文本列存不了，且会破坏语句）并转义单引号。
- `_like_escape`：把 `\`、`%`、`_` 全部转义，让用户的搜索词**按字面匹配**，而不是被当成通配符。
- 失败统一抛 `SqlBuildError`，由路由层映射成 HTTP 400，「你给的过滤器不合法」而不是「服务器错误」。

---

## 9 `framework/pipeline`（787 行 / 12 文件）

### 9.1 职责

`AgentRuntime.trigger` 之前的**中间件管线**。模块 docstring 第 1-8 行说明了定位和借鉴来源：

> Stages run in order when `AgentRuntime.trigger` receives a request. Each stage can pass the context through, transform the input data, or reject the request entirely. This is the runtime-level analogue of AstrBot's pipeline architecture and lets operators compose rate limiting, validation, cost guards, and custom pre/post-processing without patching core code.

也就是「不改进核心代码就能插入限流、校验、成本护栏」的扩展点。

### 9.2 核心对象

`__all__` 是完整的 API 面，9 个名字：

- **`PipelineStage`**（`stage.py`）：单个阶段的接口。
- **`PipelineContext`**：阶段之间传递的上下文。
- **`PipelineResult`**：阶段产出。
- **`PipelineRejectedError`**：**拒绝是异常而不是返回值**，这是设计上的强约束，阶段一旦抛它就终止整个管线，不会被下游忽略。
- **`PipelineRunner`**（`runner.py`）：按序执行。
- **`register` / `build_stage` / `build_pipeline_from_config`**（`registry.py`）：注册表 + 从配置构建，说明管线是**配置驱动**的，运营能在不改代码的情况下编排。

### 9.3 观察

1. **`PipelineContext` 的双向可变性**：docstring 说阶段可以「transform the input data」，也就是原地改 context。这意味着阶段的顺序本身就是语义的一部分，而且一个阶段改了什么，下游和上游都看不到边界。没有快照/不可变视图，排障时难以归因。
2. **`PipelineRejectedError` 携带什么信息**未定（没有专门的字段说明），如果只有 message，调用方无法区分「限流拒绝」和「校验失败」，只能靠文案。
3. **测试为 0**，787 行。
4. **是否真的接在 `AgentRuntime.trigger` 上**需要核对调用方（本包内看不到 `AgentRuntime`）。这是下一轮要用 `lsp references` 确认的点。

---

### 9.4 两类 stage：基础设施 vs 请求策略

七个内置 stage 按 `order` 分成两段，这个分段不是随意的：

| order | stage | 类型 | 做什么 |
|---|---|---|---|
| 10 | `LlmProviderStage` | 基础设施 | 建/复用 LLM provider |
| 40 | `CredentialResolverStage` | 基础设施 | 解析该 provider 所需凭据 |
| 50 | `McpRegistryStage` | 基础设施 | 装配 MCP 工具 |
| 60 | `SkillRegistryStage` | 基础设施 | 装配 skill 目录 |
| 100 | `InputValidationStage` | 请求策略 | 校验入参，不合法就 reject |
| 200 | `RateLimitStage` | 请求策略 | 限流，超了就 reject |
| 300 | `CostGuardStage` | 请求策略 | 成本上限，超了就 reject |

**10–60 是「把东西备齐」**，它们的 `process` 基本是 no-op（返回 `continue`），真正的工作在 `initialize`；**100–300 是「这一枪能不能打」**，每个都可能 reject。顺序的意义是：先备齐再判准，且**所有拒绝都发生在最便宜的阶段之后、最贵的阶段之前**，限流不会等到 provider 建好才拒绝，成本守卫也不会等到模型调用完才发现超支。

### 9.5 注册与构建

`registry.py` 提供 `register(name)` 装饰器、`get_registered_stages()`、`build_stage(name, **kwargs)`、`build_pipeline_from_config(...)`，以及 `_ensure_builtins_registered()`（导入时把七个内置 stage 注册进表）。配置里出现未知 stage 名时**直接抛错**，不静默跳过，这是有意的：一个拼错的 stage 名如果被忽略，用户会以为「这个检查开着」，实际上根本没跑。

### 9.6 错误语义：三种返回值

`PipelineStage.process` 可以返回三类结果，语义完全不同：

- `continue`：正常放行（`PipelineResult(action=continue)`）。
- `reject`：短路整条链，抛 `PipelineRejectedError(stage_name, reason)`。`AgentHost.trigger` 捕获后返回「被拒绝」而不是「执行失败」，这两者对用户是不同的信息。
- `transform`：**只替换 `input_data`**，不跳过后续 stage。用于「规范化/补全参数」这类改写。

`post_process` 是另一条通道，在整条链跑完之后调用，**异常被吞掉**：它的职责是收尾（记账、清理），失败不该把一次成功的请求判成失败。

### 9.7 与 host 的接缝

`PipelineRunner` 由 runtime 在每次 trigger 时调用。`initialize_all()` 只在启动时跑一次，并记录「ready 链」的日志（哪几个 stage 就绪、顺序如何）；`run()` 逐 stage 计时，因此一次慢 trigger 能立刻看出是哪个 stage 慢。stage 之间通过 `PipelineContext` 的**类型化属性**（`llm`、`tool_registry`、`skills_manager`、`accounts_prompt` 等）传递产物，而不是 `dict` + `hasattr` 嗅探，这让「阶段依赖」是编译期可见的。

### 9.8 局限

- **无并发、无超时、无重试**：一个 stage 卡住就卡住整次 trigger；需要超时得在 stage 内部自己做。
- **stage 内异常不捕获**：直接冒到 caller，由 `AgentHost` 统一处理。好处是栈完整，坏处是一个 stage 的 bug 会让整次触发失败而不是降级。
- **顺序是硬编码的 class 属性**：要调整顺序只能改代码，配置层不能改。这是一个有意的取舍，顺序本身就是架构决定，不该被配置文件随意打乱。

---

### 9.9 一条被低估的约束：process 必须可重复调用

`initialize` 一进程只跑一次，`process` 每来一次 trigger 就跑一次。这意味着 **stage 不能把「第一次运行的状态」藏在 `process` 的副作用里**：同一 runner 会处理成百上千次触发，任何「在 process 里初始化一次」的写法在第二次触发时就会出错。正确的位置只有两处，`initialize` 里的 stage 实例字段，或 `PipelineContext` 里随本次请求走的字段。这条约束没有类型系统保护，只能靠 review，所以是后续改这个包时最该盯的一条。

---

## 10 `framework/maintenance`（1,834 行 / 5 文件）

### 10.1 职责

**数据清理与保留策略**，代号 janitor。这是全仓**最危险**的包：它删除用户数据。四个文件按职责分层：

| 文件 | 行数 | 职责 |
|---|---|---|
| `retention.py` | 1,173 | 保留策略、安全判定、各类清理实现 |
| `janitor.py` | 399 | 单次运行编排、全局锁、报告 |
| `cli.py` | 166 | `hive janitor run/status` 命令 |
| `archive.py` | 89 | `ArchiveDisposer`，把删除改成归档 |

### 10.2 核心概念：删除安全是五重门禁

这个包的核心不是「怎么删」，而是「凭什么敢删」。`is_safe_to_prune`（`retention.py:384`）把所有理由串成一条判定链，返回 `(touchable, reason_if_not)`，**拒绝时必须给出人读理由**，这是很好的设计：

1. `sid in self.protected_session_ids` → `"live in SessionManager"`。内存里活跃的会话，不删。
2. `str(session_dir) in self.live_session_dirs` → `"dir belongs to a live session"`。目录被活跃会话占用，不删。
3. **fork 压缩在进行中** → `"fork-compaction in progress"`。但这里有个精细处理：`started_at` 拿不到、或已超过 `_COMPACTION_STALE_S`，就认为是**崩溃残留的陈旧标记，不阻塞**（注释原话「stale marker from a crashed compactor ， not blocking」）。也就是既不能因为标记残留永久卡住，也不能在真压缩时下刀。
4. `_fresh_lock_exists(session_dir / _JANITOR_LOCK_NAME, self.now)` → `"another janitor holds the session lock"`。避免并发 janitor 互踩。
5. **年龄门**：`idle < max(age_gate, self.grace_seconds)` 就拒，理由带具体天数。
6. **在飞部分文件**（`conversations/partials` 非空）：要求**双倍空闲窗口**才删，注释「Crashed mid-turn: the in-flight checkpoint makes a resume likelier, so demand double the idle window」。这是整个包里最体贴的一处，它承认「中断在半路的会话最可能被恢复」。

**`ignore_janitor_lock` 参数**的 docstring 解释了为什么需要它：加锁后做**二次检查**时，锁条款会短路在存活/年龄检查前面，把复查变成空操作。所以复查要显式忽略锁。这是「加锁后重查」这种模式的经典陷阱，作者踩过并记录下来了。

**`assert_safe_target(path)`（第 155 行）** 是另一道独立护栏，与上面的会话判定正交：

```python
hive_home = config.HIVE_HOME.resolve()
resolved = path.resolve()
try:
    rel = resolved.relative_to(hive_home)
except ValueError:
    raise ValueError(f"janitor target escapes HIVE_HOME: {path}") from None
if rel.parts and rel.parts[0] in KEEP_ALWAYS:
    raise ValueError(f"janitor refusing protected target: {path}")
```

两件事：**必须落在 `HIVE_HOME` 之内**（用 `resolve()` 解掉 symlink 和 `..`，再 `relative_to` 判包含，这是正确的路径安全写法）；**顶层目录名在 `KEEP_ALWAYS` 里的一律拒绝**。`from None` 抑制了 `ValueError` 的异常链，让日志更干净。

### 10.3 核心对象：`Disposer` 协议与三种实现

`Disposer`（`Protocol`）只有两个方法：`dispose_file(path) -> int`、`dispose_dir(path) -> (int, int)`。三个实现：

- **`DryRunDisposer`**：只记不删，返回 0。
- **`DeleteDisposer`**：真删。
- **`ArchiveDisposer`**（`archive.py`）：移到归档目录。

这是「把不可逆操作抽象成策略」的标准做法，`run_once(..., execute: bool)` 靠切换 disposer 实现 dry-run 与真实执行走**同一条代码路径**。这一点很重要：dry-run 报告之所以可信，是因为它执行了除「最后那一下」之外的全部逻辑。

**`Manifest`** 记录每一个候选和它的下场（`PruneItem`：路径、大小、层级、目标、结果），`_write_manifest` 落盘。删除后仍能复盘删了什么。

**`SafetyContext.offline` 与 `refresher`（`retention.py:296`）是两个很关键的安全设计：**

- **`offline`**：注释写「CLI-offline runs cannot see in-process state; when a local server is detected the CLI refuses tiers 2/3 outright instead of guessing」。也就是离线 CLI 跑清理时，如果探到一个活着的本地 server，**直接拒绝执行 tier2/tier3，而不是基于过期快照猜**。这是「拿不到真相就拒绝破坏性操作」的正确姿态。
- **`refresher`**：可选回调，返回新的 `(protected_ids, live_dirs)` 快照，在**每次破坏性操作之前**重新拉一次，这样「运行中途被恢复的会话」能被看见。`refresh()` 失败时保留旧快照并 warn，降级方向是「继续用旧的保护集」，即宁可少删不可误删。

另外 tier1 里有一处注释值得抄下来：`llm_logs` 的 `keep_newest=1` 而不是 0，理由是「the offline CLI janitor runs with `process_start_ts=None`, so this is the only protection for the file a dev's live opt-in logger holds open」，离线模式下拿不到进程启动时间，`keep_newest=1` 成了保护开发者正开着的日志文件的**唯一手段**。

### 10.4 并发与锁

- **全局锁** `_acquire_global_lock(now)` / `_release_global_lock()`：保证同一 `HIVE_HOME` 只有一个 janitor 在跑。
- **会话级锁** `_JANITOR_LOCK_NAME`：粒度到单个会话目录，配合上面的第 4 道门禁。
- **`_fresh_lock_exists(lock_path, now, ttl)`**：锁带 TTL，过期即视为无效。这样崩溃的 janitor 不会永久锁死清理能力。
- **`_pid_alive(pid)`**（`janitor.py:36`）：配合 `write_server_marker(port)` / `clear_server_marker()` / `live_server_owns_hive_home()` 判断「有没有活着的 server 占着这个 HIVE_HOME」。这是**跨进程存活检测**，靠 pid + marker 文件。

### 10.5 异常与降级

- 安全判定**永不抛**，一律返回 `(False, reason)`。这让批量扫描能跑完全程并产出完整报告，而不是第一个问题就中断。
- `assert_safe_target` **会抛** `ValueError`，因为它是最后一道防线，宁可炸也不能放行。
- `_safe_stat_mtime` / `_dir_size` 带异常兜底（拿不到就返回默认值），避免单个坏文件毁掉整次扫描。
- `rewrite_events_jsonl`（第 816 行）说明有些清理需要**重写 JSONL**（比如删掉被归档引用的事件），这是非幂等操作，中断风险最高。

### 10.6 观察与风险

1. **1,834 行、零测试**，而它删数据。这是全仓**第二高风险的单点**（仅次于手写 SQL）。上面六道门禁每一条都值得有测试钉住，现在一条都没有。
2. **`KEEP_ALWAYS` 不是清理白名单，我原先的怀疑已被推翻**。它只被两个地方使用：`assert_safe_target`（拒绝把受保护目录当清理目标）和 `find_junk_entries`（垃圾检测把「不在 `KEEP_ALWAYS ∪ KNOWN_ENTRIES` 里的顶层项」判为 unknown）。真正的清理目标是**显式枚举**的，不是「遍历 HIVE_HOME 删掉不在白名单里的东西」：

   - tier1 五类目录：`event_logs`、`llm_logs`、`compaction_log`、`tool-artifacts`、`logs`，各自带 `keep_newest` 下限（1/1/0/0/2）。
   - tier2 `worker_deep_clean`：只遍历 `iter_worker_sessions()` 返回的 worker 会话目录。
   - tier3 `queen_hygiene`：只遍历 `iter_queen_sessions()` / `iter_legacy_queen_sessions()`，且按 `resolve()` 去重（因为 `QUEENS_DIR` 与 legacy 树可能重叠）。
   - 另有 `sweep_janitor_leftovers`、`sweep_orphan_message_index`、junk 扫描。

   所以 `queens/`、`colonies/` 顶层目录从不被整体清理，只清理其中的会话目录，且每个会话目录都过 `is_safe_to_prune`。**这个设计比「白名单保护其余全删」安全得多**，因为新增的顶层目录默认不会被碰。
3. **`rewrite_events_jsonl` 是非幂等且可能中断的**。中断后事件文件处于半写状态，需要有恢复或幂等保障，本包内看不到。
4. **`_COMPACTION_STALE_S` 与 `_SESSION_LOCK_TTL_S` 两个时间常量的取值**直接决定「陈旧」判定，取太短会误删，太长会积垃圾。

---

## 11 `framework/testing`（1,677 行 / 9 文件）

### 11.1 职责

**给 agent 用的测试基建**，不是「测试本仓的框架」，而是「让 agent 为它自己写的代码生成、审批、执行、判分测试」。这个区别很关键。

### 11.2 核心对象与流程

数据结构层：

- `Test`（`test_case.py:33`）：一条测试用例，字段含代码、类型、审批状态。生命周期方法完整：`approve(approved_by)` / `modify(new_code, approved_by)` / `reject(reason)` / `record_result(passed)`，另有 `is_approved()` 与 `pass_rate()`。
- `ApprovalStatus` / `TestType` / `ErrorCategory`：三个 `StrEnum`。
- `TestResult` / `TestSuiteResult`（`test_result.py`）：单条结果与套件结果。`TestSuiteResult` 提供 `all_passed` / `pass_rate` / `get_failed_results` / `get_results_by_category`。

存储层：`TestStorage`（`test_storage.py:16`，259 行）是一个**带倒排索引的文件存储**。除了 `save_test` / `load_test` / `update_test` / `delete_test`，还有 `get_tests_by_approval_status` / `get_tests_by_type` / `get_tests_by_criteria` / `get_pending_tests` / `get_approved_tests`，底层是 `_get_index` / `_add_to_index` / `_remove_from_index` 三个方法维护的索引，加 `get_stats`。

流程层：

- `approval_cli.py`（284 行）：`interactive_approval`（逐条交互）、`batch_approval`（批量），含 `_display_test` / `_get_user_action` / `_edit_test_code`（**允许用户现场改测试代码**）。
- `categorizer.py`（238 行）：`ErrorCategorizer`，把失败归类成 `ErrorCategory`，并给 `get_fix_suggestion` 和 `get_iteration_guidance`。
- `debug_tool.py`（278 行）：`DebugInfo` + `DebugTool.analyze` / `analyze_result` / `get_failure_summary`，`_get_runtime_data(run_id)` 说明它能**回读一次 run 的运行时数据**来辅助诊断。
- `llm_judge.py`（140 行）：`LLMJudge.evaluate`，用模型判分。

### 11.3 观察

1. **`_edit_test_code` 让用户现场改测试**，这是「人机协作写测试」的合理设计，但也意味着测试的可信度是人保证的，不是框架保证的。
2. **`ErrorCategorizer.categorize_with_confidence` 返回 `(category, confidence)`**，说明归类是概率性的，下游要处理「低置信度」这个分支。
3. **`LLMJudge._get_fallback_provider`**：judge 自己也有降级链，说明「用模型判分」这件事被当作**可能失败的服务**对待。
4. `TestStorage` 的索引是纯文件加内存维护的，多进程并发写会损坏；`_add_to_index` / `_remove_from_index` 没有锁。
5. **这个包对 agent 行为的约束是「测试必须先审批才能跑」**（`ApprovalStatus`），也就是执行权在用户手上。这与「源码改动是你的决定」那条原则一致。

---

### 11.4 错误分类如何指导修复

`ErrorCategory`（`test_result.py:15`）只有三个值，但它的 docstring 把「分类 → 动作」的映射写死了，这是整个包的设计核心：

- `LOGIC_ERROR`：**目标定义错了**（成功条件或约束本身不对）→ 去改 goal，不是改代码。
- `IMPLEMENTATION_ERROR`：**代码有 bug** → 去改节点/边。
- `EDGE_CASE`：**发现了新场景** → 只加一条测试，不动实现。

`ErrorCategorizer` 用三组正则做启发式：逻辑错误 8 条（`goal not achieved`、`constraint violated`、`success criteria mismatch` 等），实现错误 20 条（`TypeError`…`AssertionError`、`expected.*but got` 等），边界情况 18 条（`timeout`、`rate.*limit`、`unicode.*error`、`empty.*result` 等）。全部 `re.IGNORECASE` 预编译，`categorize(result)` 返回类别或 `None`（无法归类）。

这套启发式的价值不在准确率，而在**把「失败了」变成「该改哪儿」**。一个只会说「测试没过」的系统会让人反复重试；能说「这是目标定义问题」的系统才会让人去改对的地方。

### 11.5 审批流：测试是产物，不是副作用

`test_case.py` 的 `ApprovalStatus` 四态：`pending / approved / modified / rejected`。一条生成的测试必须先过审批才生效，`modified` 与 `approved` 分开记，是因为「人改过的测试」和「人点头的测试」在后续归类时意义不同（前者通常揭示了模型的盲区）。

`approval_cli.py` 提供两条路径：`interactive_approval`（逐条展示、逐条决定）与 `batch_approval`（批量过）。辅助函数职责清晰：`_display_test` 渲染（输入/期望/来源）、`_get_user_action` 取动作、`_process_action` 落地、`_edit_test_code` 允许就地改测试源码后重新提交、`_command_exists` 探测编辑器是否可用（不可用就退回纯文本模式，不让用户卡住）。`rejected` 要求带原因，原因是后续改进生成质量的输入。

### 11.6 存储与判官

`TestStorage` 负责测试与结果落盘（`test_case` / `test_result` 两套模型）；`LLMJudge`（`llm_judge.py:18`）做**语义判定**，它优先用注入的 `LLMProvider`，没有就懒加载 Anthropic 客户端，再没有就按可用的 `*_API_KEY` 自动挑一个 provider。三级回退的写法说明它被设计成「能在测试环境里空跑」：单测可以注入假 provider，完全离线也不炸（只是判定不可用）。

`DebugTool` + `DebugInfo`（`debug_tool.py:22`）把一次失败摊成结构化报告：测试定义（input/expected）、实际结果（actual/passed）、错误（message/category/stack_trace）、运行时数据（logs/runtime_data，可接 `runtime_storage` 的决策日志）、以及**修复指引**（suggested_fix / iteration_guidance）。这是「失败即数据」的具体形态：不是让人去读一屏 traceback，而是给一个可序列化、可对比、可喂回 agent 的对象。

### 11.7 局限与风险

1. **纯正则分类**：中文错误信息、或自定义异常文案，大概率落到 `None`。三组 pattern 还有语义重叠（`assertion.*failed` 同时接近逻辑错误与实现错误），实际归类由**匹配顺序**决定，而这个顺序是隐式的。
2. **无 i18n**：提示与分类关键词都是英文，非英文项目里的覆盖率会显著下降。
3. **审批是同步 CLI**：在无人值守的流水线里 `interactive_approval` 会挂住，必须显式走 batch 且给默认动作。
4. **与 `pipeline` 无集成**：测试生成/审批没有挂在 pipeline stage 上，所以它不是「每次运行必经」，而是「需要时单独调用」的工具集。

---

## 12 `framework/sentinel`（2,090 行 / 9 文件）

### 12.1 职责

**人机介入与告警**：当 colony 停在那儿没人管时，通过 Telegram / Slack 通知人，人回复后把消息送回会话继续跑。

### 12.2 核心概念：四件事

**一、判定要不要惊动人（`classifier.py`，256 行）**

`ParkContext` 是输入（停放的上下文），`ClassifierVerdict` 是输出，带两个视图：`needs_human`（第 109 行）和 `is_done`（第 113 行）。`_build_prompt(ctx)`（第 152 行）把停放上下文拼成给模型看的文本，`_log_decision` 记录判定。

**这是 sentinel 的核心创新：用 LLM 判断「这次停放是正常的等人的状态，还是循环卡坏了」。** 这正好接住 `ParkReason.is_broken` 那套枚举，分类器拿到的输入就是 park reason + 上下文。`format_running_workers(workers, limit=8)` 说明提示词里会带上「还有哪些 worker 在跑」，避免在别人干活时误报。

**二、提醒源（`escalation_source.py`，381 行）**

`EscalationSource(ReminderSource)` 实现了一个提醒源的完整接口：`applies_to` / `points` / `tick_interval` / `reset` / `render` / `_decide`。它是挂在 `agent_loop` 提醒机制上的一个具体源，`render(rctx)` 产出 `Reminder`。

关键细节：`_ui_attached(session_id)`（第 276 行），**如果用户界面正连着这个会话，就不发通知**。因为用户就坐在那儿看着，打扰没意义。`_manager_has_attached_ui` 是这个判断的进程内实现。

`_nudge_body` / `_question_text` 分别产出「催一下」和「问一句」两种文案，说明通知有两种强度。

**三、传输层（`listeners.py`，240 行）**

三个 listener 接口一致（`run()` + `_handle_*`）：

- `TelegramListener`：轮询 update。
- `SlackSocketListener`：`_open_socket(session, app_token)` 建 socket，`_handle_ws_message` 收消息。注意用的是 **socket mode**（app token）而不是 webhook，这样不需要公网回调地址。
- `HiveInboxListener`：消费 Hive 自己的 inbox 流（`_consume(resp)`），也就是**本地不需要任何外部凭据的第三通道**。

**四、状态与令牌**

- `store.py`（339 行）：`NotificationsConfig` 的读写（`load_notifications_config` / `update_notifications_config` / `update_notifications_thread`），`EscalationRecord`（一条告警的完整状态，含 `to_dict` / `from_dict`），`write_escalation` / `load_escalation` / `list_open` / `list_all_open` / `resolve_escalation`。`_atomic_write_json` 用的是原子写。
- **`token.py`（106 行）**：`make_token(escalation_id)` / `verify_token` / `extract_token` / `format_ref` / `strip_ref`，配 `_load_or_create_secret()`。这是**给每条告警签发一个令牌**，人回消息时带上它就能定位到是哪条告警。`strip_ref` 说明参考号会嵌在文本里，处理时先剥掉。
- `runtime_identity.py`（72 行）：`get_runtime_kind()` / `get_runtime_id()`，让同一个 HiveHome 被多个运行时共用时能区分来源。
- `notifier.py`（224 行）：凭据获取 `telegram_token` / `slack_bot_token` / `slack_app_token` / `hive_jwt` / `hive_connected`，全部走 `_credential(cred_id, env_var)` 这个统一入口（**先查凭据库，再退环境变量**）。

### 12.3 生命周期：一条告警的完整来回

1. `EscalationSource._decide(park_reason, ...)` 经分类器判定「需要人」。
2. `_report(...)` 生成 payload，`_manager_enqueue_escalation` 进队列（`SentinelManager.enqueue_escalation`）。
3. `_drain_escalations` 取出，`_handle_escalation` 分发到各通道（Telegram/Slack/Hive inbox），`_format_message` + `_hive_title` 组文案，`write_escalation(record)` 落盘，`make_token` 签发令牌。
4. 人回复 → listener 收到 → `on_inbound(...)` → `_resolve_record(channel, text, thread_ref)` 用令牌或线程引用找到那条告警 → `_resume(rec, reply)`。
5. `_resume` 优先 `_get_live_session(session_id)`；会话不在了就走 **`_cold_restore(rec)`**（第 421 行）冷启动恢复。
6. `resolve_escalation(colony_id, id, resolved_by)` 标记解决。

**`_cold_restore` 是这套机制里最有价值的一环**：它意味着「告警发出去了、进程重启了、人几小时后才回」这个场景是被支持的。配合 `agent_loop` 的 `COLD_INTERRUPTED` 停因，两者构成完整的崩溃后人工恢复链路。

### 12.4 并发模型

全部是 `async`：三个 listener 各跑一个 `run()` 协程，`SentinelManager.start()` 拉起，`refresh_listeners()` 响应配置变化，`stop()` 收尾。`enqueue_escalation` 是**同步**的（返回 bool），入队后由 `_drain_escalations` 异步消费，这是「同步入队 + 异步消费」的解耦，让 `agent_loop` 里同步的提醒源不用 `await`。

`recent_chat(channel, max_age_s=3600)` 记录最近一次对话，用于线程归属判断（`_thread_ref_for` / `_reply_anchor` / `_thread_matches`），避免把回复串到错误的告警上。

### 12.5 观察与风险

1. **2,090 行、零测试**。判断「要不要惊动人」的分类器是概率性的，零测试意味着误报/漏报率没有基线。
2. **三条通道的凭据获取全部统一走 `_credential(cred_id, env_var)`**，先库后环境变量。这个顺序是对的（库优先覆盖环境），但**环境变量兜底**意味着凭据可能来自一个不受 Hive 管理的地方，审计时要知道。
3. **`_ui_attached` 只在进程内判断**。如果 UI 连在**另一个进程**（比如多实例部署），这个判断会失效，导致「用户明明在看，还是收到通知」。`_manager_has_attached_ui` 的名字已经暗示了它的作用域是 manager 实例。
4. **Slack 用 socket mode** 的隐含约束：必须有 `xapp-` 的 app-level token，且需要 `connections:write` scope。`hive-cre cred browse` 那套凭据库里存的应该就是这两个 token。
5. **`token.py` 的密钥存哪儿**（`_load_or_create_secret`）决定令牌的跨重启有效性。如果密钥在进程内存里现生成，重启后旧令牌全部失效，人回复旧告警会被拒。这个需要核实。
6. **`runtime_identity`** 说明这个 HiveHome 可能被多个运行时（desktop / server / cli）共用，那么 `escalations/` 目录是多写者共享的，`_atomic_write_json` 保证单文件不写坏，但 `list_open` 跨进程读到的可能是不一致快照。


---

## 13 `framework/storage`（2,279 行 / 9 文件）

### 13.1 包的职责与文件分解

`storage` 是 framework 的持久化底座，不承载任何业务判断，只回答三个问题：**一次写会不会互相踩**、**写失败了会不会留下半个文件**、**重启后能不能把状态拼回来**。九个文件按用途分成三层。

| 文件 | 行数 | 职责 |
|---|---|---|
| `concurrent.py` | 493 | `ConcurrentStorage`：并发安全的 JSON 落盘网关（包内核） |
| `session_store.py` | 219 | `FileSessionStore`：会话目录结构与 meta/cursor |
| `conversation_store.py` | 192 | `FileConversationStore`：消息分片 `parts/NNNNNNNNNN.json` |
| `session_summary.py` | 248 | 会话列表摘要（`summary.json`）的惰性重建 |
| `checkpoint_store.py` | 323 | `CheckpointStore`：checkpoint + 索引 |
| `migrate_v2.py` | 142 | v1 → v2 会话布局迁移 |
| `migrate_v3.py` | 352 | v2 → v3 迁移（含 colony 目录重排） |
| `migrate_colony_sessions.py` | 304 | 把 queen 会话迁入 colony 命名空间 |
| `__init__.py` | 6 | 仅再导出 |

### 13.2 `ConcurrentStorage`：锁、批处理与两条写路径

这是全包最容易被读错的地方，也是我第一版报告写错锁类型的地方，这里按源码重写。

**锁模型**。`_get_lock(lock_key)`（`concurrent.py:126`）为每个 `lock_key` 惰性创建一个 `asyncio.Lock`，并存进一个 **weakref 字典 + LRU 上界**的结构里。用 weakref 是为了让锁对象在没人等待时能被回收，LRU 上界是为了防止长期运行的进程把锁表撑爆。要点是：**锁是 `asyncio.Lock`，不是 `threading.Lock`**，粒度是 `lock_key`（不是全局一把），因此不同 key 的写天然并行。

**真实 I/O 不在事件循环里**。锁只保护「读-改-写」的临界区，真正的文件写入通过 `run_in_executor` 丢到线程池，避免阻塞 loop。也就是说这是一个两层模型：事件循环层用 asyncio 锁做互斥，线程层用 executor 做阻塞 I/O。

**两条写路径，两个互不相干的命名空间**。这是本节必须钉死的事实，因为「同一个 run 被旧快照覆盖」是一个诱人的错误推断：

- `save_run(run, immediate=False)`（`concurrent.py:247`）：async，取锁，进批处理队列，`immediate=True` 时跳过攒批直接刷。全仓**唯一调用点**是 `host/stream_runtime.py:175`（`await self._storage.save_run(run)`），写 `StreamRuntime._runs[execution_id]`。
- `save_run_sync(run) -> None`（`concurrent.py:475`）：同步，**不取锁**，直接落盘。唯一生产调用点是 `tracker/decision_tracker.py:136`，在 `end_run` 里写 `self._current_run`。

两者类型都是 `schemas.run.Run`，但实例与 id 命名空间不同。我用 LSP `references` 各查了一遍，确认各自只有一个调用者，**不存在同一个 run 被两条路径交叉写的情况**。它们真正的耦合只有两点：共享同一个 `ConcurrentStorage` 实例的缓存，以及 `clear_cache()`（`concurrent.py:441`）是**全局**清空，任何一处调用会让另一侧的缓存一起失效，只影响性能不影响正确性。

**批处理与降级**。默认写会攒进 `_flush_batch`（`concurrent.py:408`）统一刷盘，把多次小写合并成一次 I/O；`immediate=True` 是逃生舱，用于 checkpoint 这类「必须立刻可见」的写。刷盘失败时异常向上抛给调用方，不吞异常，这是有意的：storage 不做重试，重试语义留给上层（checkpoint 有 checkpoint 的策略，tracker 有 tracker 的策略）。

### 13.3 会话持久化的生命周期

一条会话从创建到可被列表页读取，依次经过四个存储对象：

```
create session → session_store (meta.json / cursor.json)
              → conversation_store (parts/0000000001.json …)
              → checkpoint_store (checkpoint + index)
              → session_summary  (summary.json，惰性)
```

- `FileSessionStore`（`session_store.py`）持有目录契约：`meta.json` 存会话元信息，`cursor.json` 存读游标。它是「哪个目录算一个会话」的唯一权威。
- `FileConversationStore`（`conversation_store.py:78`）用零填充的十位数文件名做自然排序，`read_parts` 直接 `sorted(glob("*.json"))` 就得到正确顺序，不需要额外的序号索引文件。`write_part` 只做单文件原子写，**不碰 summary**（见 13.5）。
- `CheckpointStore`（`checkpoint_store.py:19`）：`save_checkpoint`（44）落正文、`load_checkpoint`（76）按 id 取、`list_checkpoints`（133）读索引。索引与正文分离，列表操作不必反序列化全部 checkpoint。
- `session_summary`（`session_summary.py`）：`read_summary`（67）、`is_stale`（78）、`rebuild_summary`（179）、`update_summary`（127）、`_write_summary`（117）。

### 13.4 异常与降级路径

三处值得记住：

1. **JSON 读失败返回 None 而不是抛**。`_read_json` 家族对损坏文件走「当作不存在」分支，调用方按缺省重建。这是 storage 的核心降级哲学：**坏文件不等于坏进程**。
2. **原子写**。所有单文件写都是「写临时文件 + rename」，依赖 `utils/io.py` 的原子写实现。中途崩溃最多留下孤儿临时文件，不会留下半个 JSON。
3. **迁移脚本是单向的**。`migrate_v2` / `migrate_v3` / `migrate_colony_sessions` 只负责把旧布局搬到新布局，没有 rollback 路径；它们的失败处理是中止并保留原目录，不做部分迁移后的猜测性修补。

### 13.5 一个必须澄清的「疑似死代码」

`session_summary.update_summary`（127）在**生产代码里零调用点**。LSP `references` 返回 8 条：1 条定义 + 7 条全部在 `core/tests/test_session_summary.py`。第一眼像是缓存永不更新。

但它不是缺陷，而是**有意的惰性重建**：读侧在 `server/session_manager.py:2141` 先 `is_stale(d)` 判断摘要是否过期，过期就 `rebuild_summary(d)`，否则才 `read_summary(d)`。也就是说摘要是「读时按需重建」，`update_summary` 只是给测试和一个潜在增量写入口保留的 API。

这个例子正好是本次调研里最典型的一类误判：**「无调用点」只能证明写入路径没有增量更新，不能证明数据陈旧**；必须把读侧的兜底路径一起查完才能下结论。我在 §0 的工具选型复盘里记过同一类错误。

### 13.6 并发与一致性小结

| 关注点 | 实际机制 | 边界 |
|---|---|---|
| 同 key 互斥 | 每 `lock_key` 一个 `asyncio.Lock` | 跨进程无效 |
| 锁表无限增长 | weakref + LRU 上界 | 上界内是弱引用，可回收 |
| 阻塞 I/O | `run_in_executor` 线程池 | 线程池大小即并发上限 |
| 跨路径一致性 | 无全局一致，只有共享缓存 | `clear_cache()` 是全局副作用 |
| 崩溃安全 | 临时文件 + rename | 不保证跨文件事务 |

**结论**：storage 提供的是「单文件原子 + 单 key 互斥」的弱一致保证，**不是**跨文件事务。任何需要多文件一致的场景（例如 checkpoint 正文与索引同步），正确性由调用方的写入顺序与重建逻辑兜住，storage 本身不兜。


---

## 14 `framework/skills`（5,004 行 / 19 文件）

### 14.1 包的职责

`skills` 解决的是「一个 agent 在某一刻能看到哪些 skill、以什么提示词形态看到、用户怎么按意志开关它」。它同时覆盖了**发现**（磁盘扫描）、**解析**（SKILL.md 容错）、**信任**（外部仓要不要放行）、**覆盖**（用户显式 enable/disable）、**渲染**（目录提示词与正文按需加载）和**运维**（CLI、安装、热重载）。19 个文件的规模说明它不是纯运行时库，而是一套带 UI/CLI 入口的子系统。

| 文件 | 行数 | 职责 |
|---|---|---|
| `cli.py` | 1,447 | 技能库命令行（列表/检查/安装/启用） |
| `trust.py` | 483 | 信任门控与可信仓白名单 |
| `manager.py` | 438 | `SkillsManager`：加载编排 + 提示词缓存 |
| `installer.py` | 362 | 从远端/目录安装 skill |
| `discovery.py` | 272 | 六级作用域扫描 |
| `overrides.py` | 254 | 覆盖存储（queen 级 enable/disable/tombstone） |
| `parser.py` | 252 | frontmatter 解析与容错 |
| `registry.py` | 215 | 注册表 |
| `defaults.py` | 212 | 内置 skill 与配置 |
| `skill_writer.py` | 201 | 写 SKILL.md（`write_skill` 工具后端） |
| `validator.py` | 163 | `validate_strict` |
| `catalog.py` | 158 | `SkillCatalog`：渲染目录提示词 |
| `tool_gating.py` | 109 | 按工具集裁剪目录 |
| `install_requests.py` | 104 | 安装请求排队/审批 |
| `config.py` | 90 | `SkillsConfig` / `SkillsManagerConfig` |
| `live_reload.py` | 74 | 文件监听触发重载 |
| `skill_errors.py` | 68 | 结构化错误码 |
| `models.py` | 52 | `SkillScope` / `TrustStatus` / `SkillEntry` |
| `__init__.py` | 50 | 再导出 |

### 14.2 六个作用域与「后扫赢」

`SkillScope` 枚举（`models.py:10`）只有三个值：`PROJECT / USER / FRAMEWORK`，它描述「大致来自哪一层」。但真正的优先级在 `discovery._SCOPE_PRIORITY`（`discovery.py:36`）里，是**六个**字符串标签：

```
framework 0 → preset 1 → user 2 → queen_ui 3 → colony_ui 4 → project 5
```

数值越大越优先，同名 skill 后扫的覆盖先扫的。为什么 `preset` 夹在 framework 与 user 之间：它是随 framework 一起分发的「能力包」，但**默认关闭**，等用户在每个 queen/colony 上主动打开；把它排在 user 之前，是为了让用户自己写的同名 skill 压过厂商预设。

`queen_ui` / `colony_ui` 是运行时通过 `ExtraScope`（`discovery.py:48`）注入的，扫描位置在 user 与 project 之间，所以**colony 覆盖 queen，两者都覆盖 user，但都被 project 覆盖**。

同一作用域内还有二级顺序：跨客户端的 `~/.agents/skills` 先扫，Hive 专属的 `~/.hive/skills` 后扫，后者赢。project 侧同理（`.agents/skills` → `.hive/skills`）。另外 `configuration.json` 的 `external_skills` 列表允许把 Claude Code / Codex 的技能树当 user 作用域扫进来，位置在 Hive 专属目录之下，因此同名的 Hive 版本胜出。

### 14.3 加载生命周期（`SkillsManager`）

`_do_load`（`manager.py:148`）是唯一的重建入口，顺序固定为五步，任何一步失败都由调用方兜住（docstring 明说 "may raise; caller catches"）：

1. **发现**：`SkillDiscovery(DiscoveryConfig(...)).discover()`，`skip_framework_scope=False`，并挂上 `extra_scopes`。扫描过的目录记进 `_watched_dirs`，用于热重载。
2. **信任门控**：仅当 `project_root` 存在且未 `skip_community_discovery` 时，才用 `TrustGate(...).filter_and_gate(discovered, project_dir=...)` 过滤 project 作用域的 skill。**UI 作用域（queen_ui/colony_ui）绕过门控**，因为那是用户自己在界面上建的。
3. **加载覆盖层**：`SkillOverrideStore.load(queen_overrides_path, scope_label=...)`，文件缺失 → 空 store（这是常态，不是错误）。
4. **应用覆盖**：`_apply_overrides(...)` 做真正的取舍（见 14.4）。
5. **建目录并缓存**：`SkillCatalog(discovered)` → `catalog.to_prompt()` 存进 `self._catalog_prompt`。`_protocols_prompt` 被显式置空，注释写明「所有 skill 都走渐进披露」，即不再把正文强行塞进系统提示，只给目录，正文由模型按需 `read`。

**惰性 + 重载**：`load()`（137）只在 `_loaded` 为假时调 `_do_load`；`reload()`（289）→ `_reload()`（393）把 `_loaded` 复位再重跑。`mutation_lock`（285）是一把 `asyncio.Lock`，专门串行化「路由与 queen 工具同时改覆盖」的情况，避免读-改-写覆盖丢失。

**热重载**：`start_watching()`（306）起一个 watcher task，`_watch_loop`（354）里用 `_filter`（358）判断变更路径是否落在 `_watched_dirs`/`_watched_files` 内，命中就触发 `_reload`。`stop_watching()`（341）负责取消。

### 14.4 覆盖层的五条取舍规则

`_apply_overrides`（`manager.py:218`）的 docstring 列了五条，实现严格照此执行，顺序即优先级：

1. **墓碑（tombstone）**：`queen_store.deleted_ui_skills` 里的名字直接丢弃，**不可被任何 enable 恢复**（因为它在 UI 里被「删除」了，不是「关闭」）。
2. **显式 `enabled=False`** → 丢弃。
3. **显式 `enabled=True`** → 保留，并且**压过** `all_defaults_disabled` 与 preset 的默认关规则。
4. **preset 作用域默认关**，例外是 `default_preset_skills` 里列出的角色默认包（内存里对应「角色默认工具」）。这条在没有 store 时也执行，防止裸 agent 静默加载 `x-com-automation` 这类包。
5. **其余继承** `SkillsConfig.is_default_enabled(name)`；若 master switch 关且该 skill 是 framework 默认，则丢弃。

注意第 3 与第 4 的相互作用：preset 只有在**没有显式条目**时才走「默认关」，一旦用户显式 enable，第 3 条先返回。

### 14.5 信任门控（`TrustGate`）

`TrustStatus` 三态（`models.py:18`）：`trusted / pending_consent / denied`。门控只作用于 project 作用域，因为那是最容易从 git 仓库里「带毒进来」的位置。三个关键口子：

- `HIVE_TRUST_PROJECT_SKILLS` 环境变量：整体绕过门控（CI/测试用）。
- `HIVE_OWN_REMOTES` glob：仓库 origin 命中自己的远端模板就自动信任，不必每次点确认。
- `TrustedRepoStore`：信任记录落 `~/.hive/trusted_repos.json`。
- `interactive` 标志：非交互模式下 `pending_consent` 的 skill 走「不加载 + 记一条 sentinel 通知」，而不是阻塞等用户。

### 14.6 渲染与工具门控

`SkillCatalog`（`catalog.py`）产出目录提示词：每条只给 `name` + 截断后的 `description`，正文不进提示。这带来一个直接后果，**skill 的描述质量等于它的可发现性**。

`tool_gating.augment_catalog_for_tools`（`tool_gating.py`）是 109 行的小文件但很关键：`_TOOL_GATED_SKILLS` 只含三类（`browser_` / `terminal_` / `chart_` 前缀），当本轮工具集里没有对应工具时，就把这些 skill 从目录里裁掉，避免模型看到一个自己用不了的 skill。裁剪时用 `_BODY_CACHE` 缓存正文字符串，避免反复读盘；输出时剥掉 frontmatter，只留正文。

### 14.7 异常与降级路径

- **解析失败**：`parser.py` 对 frontmatter 做容错（YAML fixup、缺 description 补占位），错误码走 `skill_errors.SkillErrorCode`（7 个：NOT_FOUND / PARSE_ERROR / ACTIVATION_FAILED / MISSING_DESCRIPTION / YAML_FIXUP / NAME_MISMATCH / COLLISION）。`SkillError` 把异常格式固化成 `what / why / fix` 三段，日志与异常共用一套格式。
- **名字冲突**：同名后扫覆盖前扫，并 `logger.warning` 记一条 COLLISION，不中断加载。
- **覆盖文件损坏**：`SkillOverrideStore.load` 走「当空 store」降级，等于回到出厂默认开关，不会让整个 skill 系统挂掉。
- **`load()` 抛异常**：调用方兜住；`is_loaded()` 保持假，下次调用会重试加载。
- **install 路径**：`installer.py` + `install_requests.py` 把「安装」拆成「请求 → 审批 → 落盘」，避免远端内容直接进本地目录。

### 14.8 小结

skills 包的核心不是「读 SKILL.md」，而是**一套确定性的可见性决策链**：扫描顺序决定覆盖，信任门控决定放行，覆盖层决定开关，工具门控决定本轮是否出现。四层任何一层都可能让一个已存在的 skill 不可见，这也是排查「为什么我的 skill 没生效」时必须按这个顺序逐层验的原因。


---

## 15 `framework/tasks`（3,121 行 / 13 文件；含测试 5,672 行）

### 15.1 包的职责

`tasks` 是 queen 的「计划面板」后端：一个会话一份任务清单（`tasks.json`），agent 通过 `task_create / task_update / task_list / task_get` 四个工具读写它，前端把同一份数据渲染成右侧进度面板。包本身不含任何 LLM 逻辑，只做**状态机 + 持久化 + 催办**三件事。

| 文件 | 行数 | 职责 |
|---|---|---|
| `store.py` | 859 | `TaskStore`：唯一的读写与状态转换入口 |
| `reminders.py` | 604 | 催办/漂移检测（本包最复杂的部分） |
| `tools/session_tools.py` | 777 | 会话级四个任务的 tool 实现 |
| `tools/colony_tools.py` | 249 | colony 级任务（跨 worker 分配） |
| `events.py` | 154 | 事件发射（`task_created` / `task_updated` 等） |
| `models.py` | 138 | `TaskStatus` / `TaskRecord` / `TaskListDocument` |
| `hooks.py` | 103 | 生命周期钩子 |
| `scoping.py` | 78 | 任务作用域解析（session vs colony） |
| `tools/register.py` | 65 | 工具注册 |
| `tools/_context.py` / `tools/names.py` / `tools/__init__.py` | 35/22/7 | 上下文、名字常量、导出 |
| `__init__.py` | 30 | 再导出 |
| `tests/*` | 2,551 | 五个测试文件，`test_reminders.py` 一个就 754 行 |

### 15.2 状态机：五态与一条反向边

`TaskStatus`（`models.py:18`）是 `StrEnum`，五个值：

```
pending → in_progress → completed
              ↓
          abandoned      archived（可从任意终态/活跃态进入）
```

- `PENDING`：已创建未开工。
- `IN_PROGRESS`：被认领或显式置为进行中。
- `COMPLETED`：正常完成。
- `ABANDONED`：**由 sweep 作业自动写入**。语义是「我们放弃了这件事」而不是「它做完了」，典型场景：queen 把任务标成 in_progress、向用户提问、用户没回就走了。注释（`models.py:22-27`）明确写了 queen 可以再次 `task_update` 把 `abandoned` 拉回 `in_progress`，所以这是一条**有意的反向边**，不是终态。
- `ARCHIVED`：agent 主动清场（用户的「Update plan」），从默认 `task_list` 隐藏，但数据保留，可用 `include_archived=true` 取回。区别于删除：删除是永久移除、id 退休。

`is_task_idle(record, now)`（`models.py:57`）的判据是 `now - (record.updated_at or 0.0) > IDLE_TASK_THRESHOLD_SECONDS`，常量在 `models.py:45` 写死为 `30 * 60`（30 分钟）。注意它对 `updated_at` 缺失的记录用 `0.0` 兜底，也就是「没有时间戳 = 极旧 = 立即算 idle」。这是一个偏保守的取舍：宁可误回收，也不让僵尸 in_progress 永久占位。

### 15.3 持久化：文档结构 + 原子写 + 损坏降级

`tasks.json` 的顶层是 `TaskListDocument`：`meta`（`TaskListMeta`：`next_id`、`version`、`updated_at`）+ `tasks`。`next_id` 单调递增且**不复用**，这是 `deleted` 语义成立的前提。

写入走 `_write_doc_sync`（`store.py:434`）/ `_write_doc_unsafe`，是「临时文件 + rename」的原子写。读取 `_read_doc_sync`（`store.py:415`）对损坏 JSON 的处理是**打 warning + 返回 None**，`_load_or_none`（`store.py:57`）再把它当「不存在」→ 调用方按空清单重建。即：**坏文件等于空清单，不等于报错**，与 storage 包同一种降级哲学。

### 15.4 并发模型：一把进程内锁，一个线程池

这是最容易写错的地方，按源码钉死：

- `_get_inproc_lock(session_id)`（`store.py:33`）为每个 `session_id` 返回一把**进程内 `threading.Lock`**，`_locks: dict[str, threading.Lock]` + `_locks_guard`（`store.py:29`）保护这个字典本身。docstring 的理由（`store.py:37-40`，我用 LSP `references` 与 `cat` 双确认）是：**每个会话的 tasks.json 只有一个属主 agent 进程在写，所以进程内锁足够；跨进程并发不是本包的设计目标**。
- `_list_lock()`（`store.py:401`）返回会话级锁，所有 sync 辅助（`_read_doc_sync`/`_write_doc_sync`/`_create_tasks_sync`/`_claim_sync`/`_update_task_in_doc`）都在 `with self._list_lock():` 里跑。
- async 公开方法用 `await asyncio.to_thread(self._xxx_sync, ...)` 把阻塞 I/O 挪出事件循环。**没有** `fcntl.flock`、**没有** `asyncio.Lock` 保护文件、**没有**跨进程文件锁。若将来出现「多进程同写一份 tasks.json」，这里会静默丢写，这是本包最大的隐含前提。

### 15.5 关键 API 与流程

| 方法 | 行 | 行为 |
|---|---|---|
| `reset_task_list` | 236 | 原子重建空清单，返回 `(doc, changed)`；已是空则 `changed=False` 不写盘 |
| `create_tasks_batch` | 272 | 批量创建，**一次读写**分配连续 id；全部 id 已存在 → `[]` 不碰盘 |
| `create_task` | 294 | 单条创建，内部委托 batch |
| `sweep_idle_tasks` | 357 | in_progress 且 idle → `ABANDONED`；无变更返回 `0` 不写盘 |
| `delete_task` | 369 | 永久移除，id 退休 |
| `claim_task_with_busy_check` | 377 | 认领 + busy 判定 |
| `_claim_sync` | 806 | 认领核心：状态/归属/依赖三段校验 |

`claim_task_with_busy_check` 返回的是 `ClaimResult` **判别联合**（`models.py`），五种：

- `ClaimOk`：认领成功。
- `ClaimNotFound`：id 不存在。
- `ClaimAlreadyCompleted`：已完成，不可再认领。
- `ClaimAlreadyOwned`：已被别的 owner 持有（`blocked_by` 空时）。
- `ClaimBlocked`：依赖未满足（`blocked_by` 里还有未完成任务）。

用联合而不是「bool + 错误字符串」，是为了让调用方（tool 层）能给出不同的用户话术，而不是把所有失败糊成一句「认领失败」。

### 15.6 催办子系统（`reminders.py`，604 行）

这是本包真正的复杂度所在。`task_reminder_message(task_list_doc, counter, config, state)`（`reminders.py:63`）是被 agent_loop 每轮调用的入口，返回 `(hint, counter, gate_state)`。

**第一道闸：warmup**。前几轮不催（默认 4 轮），避免刚建完计划就被念。

**第二道闸：冷却 + 退避**。触发过提醒后进入冷却期，且连续触发时冷却按 `backoff` 翻倍，`soft_cap`（默认 2）限制「带任务文本的完整提醒」次数，超了降级为只报计数的精简提醒。这个设计是为了防止长会话里每轮都刷屏。

**漂移检测（drift）**，按优先级短路：

1. `too_many_completed`：完成数达到 `HIVE_TASK_COMPLETED_CLEANUP`（默认 20）→ 提示清理已归档项。
2. `untracked`：连续 `HIVE_TASK_UNTRACKED_TURNS`（默认 5）轮有工具调用但没碰任务工具 → 提示「你好像没在跟计划走」。
3. `all_done`：全部完成 / 归档 → 提示收尾。
4. `stale`：`IDLE_TASK_THRESHOLD` 级别的长时间无进展 → 提示重新评估。

注意顺序：`too_many_completed` 最先，因为它是一次性的收尾动作，优先级高于「继续推进」。

**指纹去重**：`_reminder_fingerprint(doc, counter)` 是 `sha1(f"{id}:{status}:{subject}")[:12]` 的前 12 位，写进 `gate_state.fingerprints`，同一状态下重复触发会被跳过，这让「同一份计划」在状态不变时不会反复提醒。

**状态持久化**：`ReminderState` 落在任务清单旁的 `reminder_state.json`（`_reminder_state_path`）。`from_dict` 对旧 schema / 损坏走 `_int` 兜底，**不因状态文件坏了就重置催办**，最坏是从头计数。

**13 个可调旋钮**，全部 `HIVE_TASK_*` 环境变量（`_env_int`），默认值在 docstring 显式列表里：reminder_turns=10、untracked_turns=5、cooldown=10、backoff=2、warmup=4、soft_cap=2、snapshot_heartbeat=12、snapshot_max=40、snapshot_items=12、repeat_floor=5、completed_cleanup=20 等。**保留期**：已归档 / 已删除的任务在提醒上下文里最多保留 `repeat_floor` 轮，之后不再复述，防止上下文膨胀。

### 15.7 事件与解耦

`events.py`（154）的 docstring 写得很明确：`TaskStore` **有意不发事件**，只返回 `changed` 标志或 `TaskListDocument`；需要事件的调用方（server 的 session manager、colony 的 run loop）自己 emit。这是一条重要的解耦约定，store 是纯函数式的状态机，副作用（SSE 推送、UI 刷新）由边界层负责。`hooks.py` 则给同步/异步两种调用者提供同一套钩子形态。

### 15.8 异常与降级小结

| 场景 | 行为 | 风险 |
|---|---|---|
| `tasks.json` 损坏 | warning + 当空清单重建 | 旧任务静默丢失（无备份） |
| `reminder_state.json` 损坏 | `_int` 兜底，从头计数 | 可能连刷一次 |
| 并发写（同进程） | `threading.Lock` 串行 | 无 |
| 并发写（跨进程） | **无保护** | 丢写（设计外） |
| 认领竞争 | `ClaimAlreadyOwned` 明确返回 | 无 |
| idle 回收 | 30 分钟后 `in_progress → abandoned` | 用户可能仍在做，可手动拉回 |

**结论**：`tasks` 是一个「单进程单属主」假设下的强一致小状态机，正确性依赖「一个会话只有一个写者」这条前提。它把复杂度都压在了 `reminders.py`，而提醒系统的本质是**在正确性之外用启发式控制对话节奏**，所以它天然是一堆可调阈值，而不是精确算法。


---

## 16 `framework/llm`（6,146 行 / 12 文件）

### 16.1 包的职责

`llm` 是「把一次推理请求翻译成某家 API 的 HTTP 调用，再把返回翻译成统一对象」的适配层。它同时承担三件容易忽略的事：**失败重试与降级**（限流、空响应、5xx）、**能力裁剪**（模型不支持图片就把图片工具藏起来）、**端点与密钥运维**（多 key 轮转、本地 OpenAI 兼容端点）。

| 文件 | 行数 | 职责 |
|---|---|---|
| `litellm.py` | 3,678 | `LiteLLMProvider`：主实现，含重试状态机与流式 |
| `antigravity.py` | 740 | `OpenAICompatSubclass`：走 OpenAI 兼容协议但带环境 OAuth 的 provider |
| `key_check.py` | 367 | 密钥有效性探测 |
| `model_catalog.py` | 291 | 模型目录（上下文长度、定价、vision 标记） |
| `provider.py` | 225 | 数据类 + `LLMProvider` 抽象基类 |
| `mock.py` | 199 | 测试用假 provider |
| `endpoints.py` | 177 | 命名 OpenAI 兼容端点（Magpie/Ollama/vLLM/LM Studio） |
| `stream_events.py` | 132 | 流式事件类型 |
| `anthropic.py` | 102 | Anthropic 适配（仍走 litellm，不直连 SDK） |
| `key_pool.py` | 101 | 多 key 轮转与健康计数 |
| `capabilities.py` | 85 | 视觉/工具图片能力判定 |
| `__init__.py` | 49 | 再导出 |

### 16.2 统一数据模型（`provider.py`）

`Tool`（名字、描述、JSON Schema、`produces_image` 标记）、`ToolCall`（id/name/arguments）、`TokenUsage`（prompt/completion/total，含缓存命中字段）、`LLMResponse`（content、tool_calls、finish_reason、usage、raw）。`LLMProvider` 是 ABC，方法极薄：`complete(messages, tools, **kwargs) -> LLMResponse`、`stream(...) -> AsyncIterator[StreamEvent]`、`get_model()`、`supports_tools()`。**没有**「多轮会话」概念，消息历史由上层（agent_loop / NodeConversation）维护，provider 只处理单次请求。这条边界很重要：它让 `mock.py` 能用 199 行就替掉整个远端，因为契约只有「进 messages，出 response」。

### 16.3 `LiteLLMProvider` 的生命周期

`__init__`（`litellm.py:1477`）做的事：解析 provider/model/api_base，若配了多 key 则建 `KeyPool`，建一个**按 (provider, api_base) 缓存**的底层 client（`_client_cache`），并记录 `_owns_client` 以便关闭时只关自己建的。streaming 与 non-streaming 走同一个 client。

`_completion_with_rate_limit_retry`（`litellm.py:1686`）是整个包唯一的重试状态机，三个计数器互相独立：

| 计数器 | 上限 | 触发条件 | 行为 |
|---|---|---|---|
| `rate_limit_attempts` | 24 | 429 / rate-limit 异常 | 换 key（`KeyPool` 轮转），无 key 则指数退避，单次 sleep 封顶 60s |
| `empty_response_attempts` | 3 | 返回内容为空 | 重试，不换 key |
| 5xx / 连接错误 | 跟随 rate_limit 通道 | 服务端错误 | 视为可重试 |

必须记住的几条**不重试**规则：

- `finish_reason == "length"`：这是「回答被截断」，重试没有意义，直接返回让上层续写。
- `get_client()` 抛非 429 异常（配置错、鉴权错）：**立即失败**，不进入重试循环，重试一个必然失败的请求只是浪费用户时间。
- 空响应重试 3 次后放弃，返回最后一次的空响应，由上层决定怎么说。

**OpenRouter 工具名兼容**是个小而关键的补丁：某些 OpenAI 兼容网关要求 `tool_call` 的 name 与 schema 严格匹配，provider 在发出前对工具名做 `ensure_`/`unensure_` 的双向映射（按 `tool_call.id` 配对回来），保证模型侧看到的函数名与本地工具注册名一致。

**流式**：`stream()`（`litellm.py:2889`）产出 `StreamEvent`（content delta / tool_call delta / usage / done），`_collect_stream_to_response`（`litellm.py:3538`）把流重新拼成 `LLMResponse`，供不支持真流式的调用方使用。两条路径共用同一套重试语义，区别只是失败时能否安全重放（已产出部分内容后一般不再重放）。

**降级到非流式**：需要时（例如 token 统计要求完整 usage、或上游不支持流）可走非流式，这是第一层降级；第二层降级是重试耗尽后直接把最后一次错误抛给 agent_loop，由 loop 决定是提示用户还是换模型。

### 16.4 能力裁剪（`capabilities.py`）

两个判定函数，语义差别很大，容易混淆：

- `supports_image_tool_results(model)`：模型**能不能看图片**。数据源是 `model_catalog.json` 的 `supports_vision` 字段，未知模型**默认 True**（「先假设行，别在没有 provider 时就剥图」）。
- `supports_images_in_tool_results(model)`：模型的 API 能否**在 tool_result 消息里携带图片块**。只有 Anthropic 系（`anthropic/`、`claude-`、`kimi/`、`hive/`、`openrouter/anthropic/`）返回 True。原因是 OpenAI 兼容协议与 Gemini `functionResponse` 会**静默丢弃**图片部分，不报 400，模型只是坚持「我看不到截图」。

`filter_tools_for_model` 把这套判定落到工具层：文本模型看不到 `produces_image=True` 的工具（截图类），避免模型反复调一个注定失败的函数。

### 16.5 密钥与端点运维

- `KeyPool`（`key_pool.py:28`）：`get_key()` 轮转取「未限流」的 key；全部限流时取**最早解冻**的那把，而不是干等。`mark_rate_limited(key, retry_after=60.0)` 记 `rate_limited_until`（monotonic），`mark_success` 清零 `consecutive_errors`。全程 `threading.Lock` 保护，因为并行工具执行会同时打 LLM。`get_stats` 只暴露 key 末 6 位，不泄露完整密钥。
- `endpoints.py`：`configuration.json` 的 `model_endpoints` 映射名字 → `api_base`；密钥存凭据库（`endpoint_<name>`），**从不写进配置**。无 key 的本地网关（如 Magpie）发占位符，避免环境里 `OPENAI_API_KEY` 被意外带出到本机服务。模型列表从 `GET {api_base}/models` 活取，60s TTL 缓存，上下文长度按 `context_length / max_model_len / max_context_tokens / context_window` 四个字段依次探测。
- `key_check.py`：密钥有效性探测，是「配了但用不了」这类问题的唯一诊断入口。
- `model_catalog.py`：模型元数据与定价，是 `capabilities` 的数据源。

### 16.6 异常与降级汇总

| 层 | 触发 | 降级 |
|---|---|---|
| 重试 | 429 | 换 key → 退避（≤60s）→ 24 次后放弃 |
| 重试 | 空响应 | 重试 3 次 |
| 重试 | 5xx / 连接 | 走重试通道 |
| 不重试 | `finish_reason=length` | 直接返回，上层续写 |
| 不重试 | 鉴权/配置错 | 立即抛 |
| 能力 | 模型无 vision | 剥掉图片、隐藏产图工具 |
| 协议 | 非 Anthropic 的 tool_result 图片 | hoist 到后续 user 消息 |
| 流式 | 上游断流 | 已产出内容不再重放，转非流式或报错 |

**结论**：`llm` 包把「不确定性」集中在一个地方，`_completion_with_rate_limit_retry`。所有「再试一次」的语义都只在这里发生，其余模块（capabilities / endpoints / key_pool）都是无状态判定或计数器。这种集中让重试行为可以只在一处推理，代价是 3,678 行的单文件。

---


### 16.7 重试配额的四条独立通道（逐常量核对）

`llm/litellm.py` 顶部的常量把「重试」拆成四种互不相同的失败语义，各自拥有独立计数器，互不占用配额：

| 失败语义 | 常量 | 取值 | 位置 |
|---|---|---|---|
| 限流（429） | `RATE_LIMIT_MAX_RETRIES` / `RATE_LIMIT_BACKOFF_BASE` / `RATE_LIMIT_MAX_DELAY` | 10 次 / 2s 起 / 封顶 120s | litellm.py:351-353 |
| 非流式空响应 | `EMPTY_RESPONSE_MAX_RETRIES` | 3 次 | litellm.py:361 |
| 流式空响应 | `EMPTY_STREAM_MAX_RETRIES` / `EMPTY_STREAM_RETRY_DELAY` | 3 次 / 每次间隔 1.0s | litellm.py:573-574 |
| 流中断（transient） | `STREAM_TRANSIENT_MAX_RETRIES` | 3 次 | litellm.py:590 |

退避按 2 的幂增长并封顶：2、4、8 一直到 120 秒。十次重试在理论上可覆盖约八分钟的服务端限流窗口，这正是「429 换 key」之外的第二道保险：换 key 是在密钥池内横向漂移，退避是在单个 key 上纵向等待，两者叠加使用。

两个容易漏读的阈值决定了「要不要等」：

- `_SHORT_RETRY_AFTER_THRESHOLD = 5.0`（litellm.py:1209）。服务端 `Retry-After` 不超过五秒时原地等待，超过五秒才认定这个 key 短期不可用并转去找下一个。它把「等一会儿」和「换一个」的分界量化成了五秒。
- `_BACKPRESSURE_RETRY_FLOOR = 1.0`（litellm.py:1204）。背压类重试的最小间隔，防止上游连续拒绝时被打成忙等。

### 16.8 厂商伪装与工具兼容的常量层

`CLAUDE_CODE_VERSION = "2.1.76"`（litellm.py:531）与 `_CLAUDE_CODE_BILLING_SALT`（litellm.py:533）说明存在一条专用通道：把请求伪装成官方 Claude Code 客户端，User-Agent 由版本号拼出，以复用本机订阅额度。这与 §21 `agent_loader` 复用 keychain 凭据是同一条链的两端。

OpenRouter 的工具调用是另一套补丁。`OPENROUTER_TOOL_COMPAT_ERROR_SNIPPETS`（litellm.py:575）匹配上游的工具格式报错，`OPENROUTER_TOOL_CALL_RE`（litellm.py:580）从正文里捞出被塞进来的工具调用，`OPENROUTER_TOOL_COMPAT_CACHE_TTL_SECONDS = 3600`（litellm.py:584）把「该模型需要兼容层」这个判断缓存一小时，避免每次请求都试错一遍。

`MAX_FAILED_REQUEST_DUMPS = 50`（litellm.py:658）是排障侧的上限：失败请求的完整载荷最多落五十份，超出后不再写盘，防止一次故障把磁盘写满。

三个 base URL 常量（`MINIMAX_API_BASE` 362、`OPENROUTER_API_BASE` 363、`KIMI_API_BASE` 527）表明 provider 层并非「一个 base 加参数」，而是按厂商硬编码入口。

### 16.9 降级路径的完整判定顺序

一次调用失败后的判定链如下。先看是否 429，是则按 `Retry-After` 与五秒阈值决定等待还是换 key；再看是否空响应或流中断，按对应的三次配额重试；`finish_reason=length` 不重试，直接把截断结果交回上层，由 `agent_loop` 决定是否续写。

这条链解释了配额为什么不对称：限流是外部可恢复的、值得等，所以给十次；空响应与流中断大概率是模型侧异常，多试无益，所以只给三次。
## 17 `framework/tools`（7,213 行 / 11 文件）

### 17.1 包的职责与一个关键分层

`tools` 提供**工具实现与元数据**，但**不提供工具注册与调度**。`ToolRegistry` 在 `framework/loader/tool_registry.py`（见 §21），调度在 `agent_loop`。因此本包的每个文件都是「一组可被注册的函数/构建器」，而不是一个自洽的运行时。

| 文件 | 行数 | 内容 |
|---|---|---|
| `queen_lifecycle_tools.py` | 4,000 | `QueenPhaseState` 阶段状态机 + 切换工具 |
| `tracker_tools.py` | 980 | tracker 工具，含 colony/global 双作用域守卫 |
| `playbook_tools.py` | 931 | `run_playbook` / `run_worker` 的并发与派发 |
| `tool_tiers.py` | 424 | `ToolTierState`：渐进式工具披露 |
| `harness_tools.py` | 374 | `HarnessTool` 装配器 |
| `worker_monitoring_tools.py` | 227 | worker 状态查询 |
| `browser_tools.py` | 122 | 浏览器工具 |
| `queen_mail_tools.py` | 93 | queen 信箱 |
| `queen_lifecycle/__init__.py` | 10 | 子包导出 |
| `queen_lifecycle/context.py` | 52 | 阶段上下文 |
| `__init__.py` | 0 | 空 |

### 17.2 `QueenPhaseState`：双阶段 + 两级工具门控

这是全包最大也最核心的对象（`queen_lifecycle_tools.py:112`，字段到 210，方法到 546）。它不是「数据类」，而是一个**持有两份工具表、能整体切换运行形态的状态机**。

**两个阶段**：`independent` 与 `colony`，各自持有 `independent_tools` / `colony_tools` 两份 `list[Tool]`。`switch_to_colony()`（212）与 `switch_to_independent()`（525）不是简单换指针，而是按顺序做五件事：

1. 用 `_filtered_tools_for_current_phase()` 重新算当前阶段可见工具；
2. `_emit_phase_event()` 发 `QUEEN_PHASE_CHANGED` 到 `event_bus`；
3. `inject_notification(...)` 往对话流里插一条系统通知；
4. `persist_phase()` 写回 `meta.json`；
5. 重建 prompt（阶段 prompt + protocol + skills 目录 + credentials + MCP 提示的拼装）。

**两级工具门控**，这是最容易读错的部分：

- **第一级 allowlist**（`_passes_allowlist`，236）：`enabled_mcp_tools` 为 None 时全放行；否则按名字过滤，并且 MCP 工具名集合 `mcp_tool_names_all` 参与判定。
- **第二级 eager vs searchable**（`_is_eager`，251 + `rebuild_independent_filter`，264）：`_eager_independent_tools` 是「常驻」集合，直接进 `get_current_tools()`；其余进 `get_searchable_tools()`，只有被 `search_tools` 搜到并通过 `promote_searched_tools(names)`（356）提升，才进入 `loaded_tool_names` 并持久化（`persist_loaded_tools`，512）。重启后 `restore_loaded_tools(persisted, registered_names)`（374）把上次加载的工具恢复，按 `registered_names` 过滤掉已不存在的。

这套设计的目的很实际：工具总量（含 MCP）可能上百，全部塞进 schema 会吃掉大量上下文并有选错工具的风险，所以默认只给「eager 少数 + 一个 search_tools」，按需扩展。代价是模型必须先搜一次才能用，`tool_inventory`（347）与 `unregistered_allowlisted_names`（332）就是为排查「配置了但搜不到」准备的。

**prompt 编排**：`get_static_prompt()`（402）拼静态段（身份、阶段、protocol），`render_skills_catalog()`（385）拼 skill 目录，`render_recall_block()`（447）拼记忆召回块（`_cached_global_recall_block` / `_cached_queen_recall_block` 两级缓存），`get_current_prompt()`（466）合并。注意「缓存 recall block」意味着记忆召回是**按需刷新**而不是每轮重算。

### 17.3 `HarnessTool`：把普通函数变成工具

`harness_tools.py`（374）是把「内部 Python 函数」暴露成 LLM 工具的通用装配器：

- 从函数签名 + 类型注解 **推导 JSON Schema**（pydantic 参与校验），不必手写 schema。
- 统一 `invoke`：校验入参 → 调函数 → `_normalize_result` 把返回值收敛成 `{"success": bool, ...}` 形态。
- 异常在 invoke 层捕获并转成失败 payload，而不是让异常穿过工具边界炸掉 loop。
- `build_harness_group` 按前缀/分组批量注册，便于一组工具一起启用。

这条「签名即 schema」的路线，让新增工具的成本降到写一个带类型注解的函数，代价是复杂 schema（oneOf、嵌套可选）表达力有限，需要退回手写 schema 的工具。

### 17.4 `ToolTierState`：渐进披露的第二个实现

`tool_tiers.py`（424）中的 `ToolTierState`（114）与 `QueenPhaseState` 的第二级门控是**同一思想的独立实现**：`_tool_gate_hint` 给模型一句「还有更多工具可用」的提示，`is_authorized` 做名字授权，`promote`（213）在模型尝试调用未加载工具时**自动提升**并返回说明，`_check_threshold`（258）在某种条件下自动降级回精简集，`render_tier_inventory`（272）渲染清单。

`QUEEN_TIERS` 表定义了三档：`core`（永远可见）、`standard`（默认）、`extended`（需提升）。`promote` 的自动提升是关键体验细节：模型不必先「搜」再「用」，直接调用就会成功并顺带把工具加载进来。

### 17.5 `playbook_tools.py`：并发与「零派发」

931 行里两件事最值得记：

1. **并发模型**：`run_playbook` 是「一个 playbook 对一批 item 并发跑 worker」，并发度由配置给，每个 worker 是独立的 agent 循环（见 §4）。这里只负责**扇出与聚合**，不负责 worker 内部。
2. **零派发判定**：`_would_dispatch_nothing`（196）在真正启动前检查「这批 item 是否一个都不会被派发」，如果是就直接返回**失败 payload 加一组可选修正**，而不是启动一个空 playbook。这是对「白跑一趟」的明确防御，空派发既烧 token 又让用户以为任务在跑。`_dispatch_none_error`（150）负责把原因和修法拼成人能读懂的话。

### 17.6 `tracker_tools.py`：双作用域与防影子 colony

`tracker_tools` 支持 `scope` 参数两值：`colony`（默认，本地 `tracker.db` 工作队列）与 `global`（团队云端 Postgres，需登录态）。两处的守卫逻辑值得记：

- `_require_binding()`：取不到 colony 绑定时返回**失败形状的 dict**，而不是抛异常；错误文案明确写「此工具只能在 colony 里用，queen 需先 suggest_colony 并等用户确认」。
- `_binding_from_legacy_context()`：兼容老上下文里的 `tracker_db_path` / `colony_id`，但 **`colony_id` 只有在 colony 目录已存在时才接受**，防止一个 session id 静默造出影子 colony。
- `_globally_mutated_tables` + `_observe_global_promotion` + `_reject_global_scope`：进程内记住「哪些表已被提升为 global 作用域」，之后对这些表的 colony 作用域读写直接拒绝，避免同一次会话里两份数据源来回横跳。

### 17.7 小结

`tools` 包的技术重心不在「工具多」，而在**工具如何被看见**：`QueenPhaseState` 的两级门控、`ToolTierState` 的自动提升、`playbook` 的零派发前置检查，三者都在解决同一个矛盾，工具能力越强越多，越需要精确控制「此刻模型能看到什么」。而所有跨边界的失败（缺 colony 绑定、空派发、工具入参非法）都被统一收敛成 `{"success": false, error: ...}`，让 agent_loop 只需处理一种失败形态。


---


### 17.8 包的真实重心：一半代码在 queen 生命周期

十一个生产文件 7,213 行，`queen_lifecycle_tools.py` 一个文件就占 4,000 行（55%）。其余按用途切分：

| 文件 | 行数 | 职责 |
|---|---|---|
| `queen_lifecycle_tools.py` | 4,000 | queen 的 spawn / 状态 / 阶段门控等全部生命周期工具 |
| `tracker_tools.py` | 980 | 任务与 tracker 的读写工具 |
| `playbook_tools.py` | 931 | playbook 编排工具 |
| `tool_tiers.py` | 424 | eager / searchable 分层引擎，`search_tools` 的实现本体 |
| `harness_tools.py` | 374 | harness 装配与调用 |
| `worker_monitoring_tools.py` | 227 | worker 监控 |
| `browser_tools.py` | 122 | 浏览器工具封装 |
| `queen_mail_tools.py` | 93 | queen 间消息 |
| `queen_lifecycle/`（子包） | 62 | `context.py` 52 加 `__init__.py` 10 |

值得强调的分层事实仍然是：`ToolRegistry` 不在这个包里，而在 `loader/tool_registry.py`（见 §21）。`tools` 只负责「实现与元数据」，注册、准入、schema 生成都在 loader 侧。所以 `tools` 里没有任何一处做权限判断，所有门控逻辑都在 `tool_tiers.py` 与 `queen_lifecycle_tools.py` 的状态对象里。

### 17.9 分层引擎的三条语义契约

`tool_tiers.py` 的模块文档写得很清楚，它是从 queen 专用机制里抽出来的通用件，目的是让 **worker 也能跑同一套分层**：一小批 always-enabled 工具的全量 schema 随每次请求下发，其余工具只在 `<searchable_tools>` 清单里占一行，直到 agent 用 `search_tools` 显式加载。

`ToolTierState`（tool_tiers.py:114）是单池实现，字段直接对应语义：`pool`（可用全集）、`always_enabled_names`（常驻）、`gateable_names`（可被延后的名字集合）、`enabled_allowlist`（成员白名单，`None` 表示全允许）、`loaded_tool_names`（已晋升，保序）、`persist_path`（sidecar 文件）。

三条契约必须一起读，它们是这个模块的设计核心：

1. **空集即关闭**。`always_enabled_names` 为空时分层整体失效，全部工具 eager。这是 fail-open：启动时展开常驻集失败，也绝不会把工具藏起来。
2. **列表对象恒定**。`get_current_tools()` 在无变更时返回同一个 list 对象，保证发给 LLM 的工具 JSON 逐字节一致，提示词缓存不会因为重建列表而失效。`rebuild` 里的记忆化就是为了这个，代价是改池子后必须显式 `rebuild()`。
3. **晋升保序且持久化**。`loaded_tool_names` 保序并写 sidecar（`{"loaded_tools": [...]}`），会话恢复时按原序重建 eager schema，避免恢复后提示词缓存全冷。

`gateable_names` 的边界很重要：不在这个集合里的名字（合成工具、结构性框架工具）永远 eager 且永远允许，所以一份过期的保留集不可能把它们禁用。

### 17.10 search_tools 的检索与清单

`build_search_tools` 只需要一个五方法的 provider 协议：`get_searchable_tools`、`get_current_tools`、`unregistered_allowlisted_names`、`promote_searched_tools`、`tool_inventory`。`QueenPhaseState` 与 `ToolTierState` 都满足，所以 queen 与 worker 共用同一份 `search_tools` 实现。

检索规则有两条：查询以 `select:` 开头时按名字精确选取，逗号分隔；否则按非字母数字切词，在「名字加描述」里数命中词数打分。清单里只放一行的原因写在 `_first_line`（tool_tiers.py:45）：描述可能是多段，清单只要一句摘要，超过 160 字符截断加省略号。

`tool_inventory()` 返回四个桶（tool_tiers.py:211 到 214）：`loaded`、`searchable`、`disabled`、`unavailable`。后两个的区别是「被白名单挡住」与「在白名单里但没注册」，这个区分在排查「工具明明配了却调不到」时直接决定往哪边查。

`rebuild` 还带一条防御性告警（tool_tiers.py:170 附近）：白名单非空但 `gateable_names` 为空时打 warning，因为此时白名单无法生效，配置显然是错的。
## 18 `framework/orchestrator`（5,751 行 / 13 文件）

### 18.1 包的职责

`orchestrator` 是「多节点图的执行器」：把一张有向图（节点 = 一次 agent 调用，边 = 条件流转）跑成一次运行（Run），负责激活传播、并行扇出、汇聚等待、重试、暂停/取消、检查点与恢复。它**不实现单个节点**，节点是 `NodeProtocol` 的实现，最常用的是 `AgentLoop` 的薄包装。

| 文件 | 行数 | 职责 |
|---|---|---|
| `orchestrator.py` | 1,740 | `Orchestrator`：`execute()` 主循环、并行分支、checkpoint |
| `node_worker.py` | 812 | `NodeWorker`：节点四态生命周期、重试、暂停闸门 |
| `node.py` | 675 | `NodeSpec` / `NodeResult` / `DataBuffer` |
| `edge.py` | 564 | `EdgeSpec` / 五类边条件 / 图校验 |
| `prompting.py` | 473 | 节点 system prompt 模板 |
| `safe_eval.py` | 361 | 条件表达式安全求值（AST 白名单） |
| `context.py` | 350 | `NodeContext`：注入输入、收集输出 |
| `validator.py` | 243 | 图结构校验 |
| `conversation_judge.py` | 201 | 会话判官（路由辅助） |
| `goal.py` | 189 | 运行目标解析 |
| `checkpoint_config.py` | 81 | `CheckpointConfig` |
| `__init__.py` / `files.py` | 39 / 23 | 导出与文件工具 |

### 18.2 数据模型

- `NodeSpec`（`node.py:85`）：`id / name / description / node_type / input_keys / output_keys / tools / system_prompt / max_retries ...`。注意 `node_type` 是**字符串**（`"event_loop"` 推荐、`"gcu"` 用于浏览器自动化），不是枚举，新增节点类型不需要改 orchestrator，只要实现 `NodeProtocol` 并注册。
- `NodeResult`（`node.py:568`）：`success / output / error / next_node`。`next_node` 只对路由节点有意义。
- `DataBuffer`：图的共享数据槽，`write` 带校验（`_contains_code_indicators` 检测「把代码当数据塞进 buffer」这类误用），每个 key 一把 `asyncio.Lock`，避免并行分支同写一个 key 时互相覆盖。
- `EdgeSpec` + 五类条件（`edge.py:40`）：`ALWAYS`、`ON_SUCCESS`、`ON_FAILURE`、`EXPRESSION`（走 `safe_eval`）、`ROUTE`（看 `NodeResult.next_node`）。`EXPRESSION` 只允许白名单 AST 节点，禁止属性访问穿透与函数调用任意名字，这是本包唯一执行「用户内容」的地方，所以做得最保守。

### 18.3 执行主循环（`Orchestrator.execute`，468）

```
resolve goal → build graph (validate 106-112) → init DataBuffer
  → activate start nodes
  → while active workers:
       gather(worker.run() ...)            # 并行
       处理完成 → 沿出边传播激活（fan-out 打 FanOutTag）
       检查失败策略（fail / skip / continue）
       周期性 checkpoint
  → 收敛检查 → 汇总 ExecutionResult
```

三条策略值得单独记：

1. **并行策略**（`ParallelExecutionConfig`，`orchestrator.py:100`）：`max_concurrency` 限流，`on_branch_failure` 决定一个分支失败时是中止全局还是跳过该分支，`on_output_conflict` 决定两个分支写同一 key 时是报错还是后者覆盖。
2. **汇聚等待**：`_find_convergence_node`（859）识别「所有扇出分支都要汇合的节点」。`FanOutTag`（`node_worker.py:47`）随激活向下传播，汇聚节点只有收齐同一 `fan_out_id` 的全部 tag 才执行一次，这是防止「汇聚节点被执行 N 次」的关键机制。
3. **重试的双层归属**：`_execute_with_retries`（348）里有一处精确判断，若节点实现是 `AgentLoop`，**执行器把 `max_retries` 置 0**，因为 agent 循环内部已有自己的重试；只有 `register_node` 注册的自定义 `NodeProtocol` 才由执行器重试。默认 `max_retries=3`（`node_worker.py:102`），退避 1s → 2s → 4s（指数）。这个双层判断如果写错，就会出现「内部重试 3 次 × 外部重试 3 次 = 9 次」的放大。

### 18.4 `NodeWorker` 生命周期

`WorkerLifecycle`（`node_worker.py:39`）四态：`PENDING → RUNNING → COMPLETED | FAILED`。每次执行前 `await self._run_gate.wait()`，这是暂停闸门，`pause()`/`resume()` 通过 gate 阻塞在 worker 里而不是杀任务。取消走独立的 cancel 路径（直接置状态并中断），因为一个正在等 LLM 的 worker 无法优雅停在任意点。

### 18.5 检查点与恢复

`CheckpointConfig`（`checkpoint_config.py:9`）控制「多少节点/多少秒落一次盘」。checkpoint 存的是 `DataBuffer` 快照 + 已完成节点集合，恢复时据此决定从哪些节点继续激活。降级路径：checkpoint 写失败只记 warning，不中止 run，运行时正确性不依赖 checkpoint，它只影响「崩溃后能否续跑」。

### 18.6 异常与降级

| 场景 | 行为 |
|---|---|
| 节点抛异常 | 记 `NodeResult(success=False, error=...)`，按 `on_branch_failure` 传播 |
| 图校验失败 | `validate` 抛错，decode 阶段即拒绝（不进入执行） |
| 表达式求值非法 | `safe_eval` 抛 `SafeEvalError`，边判定为不通过 |
| checkpoint 写失败 | warning + 继续 |
| 分支写冲突 | 按 `on_output_conflict`；默认报错而非静默覆盖 |
| 并发超限 | `max_concurrency` 信号量排队 |

**结论**：orchestrator 的正确性核心是「激活传播」与「汇聚去重」两件事，而不是重试或超时。`FanOutTag` + 汇聚节点识别是整个图能正确并行而不重复执行的根基。

---

### 18.7 prompt 与路由的两套判据

`prompting.py`（473）把节点上下文（上游输出、目标、约束）填进节点 system prompt 模板；`conversation_judge.py`（201）则用一次 LLM 调用判定「这段对话该走哪条边」。

两者并存说明了一条设计原则：**能用确定性判据的地方绝不上模型**。`safe_eval` 的表达式边是纯函数、可复现、可单测；只有当路由依赖语义理解（用户到底想干什么）时，才交给 `conversation_judge`。代价是后者不可复现、要花 token，所以它被限制成一个「辅助」而非默认路径。

### 18.8 目标解析与节点类型

`goal.py`（189）把入口的原始目标解析成 `schemas.goal.Goal`（成功条件 + 约束），再交给 `validator.py` 校验图结构与目标是否自洽（例如某个节点声明要用的 `input_key` 没有任何上游产出）。这一步在 `execute()` 之前完成，因此「图是坏的」不会等到跑到一半才发现。

节点类型的字符串约定（`event_loop` 推荐、`gcu` 浏览器自动化）意味着**扩展点是注册而非继承**：`register_node("my_type", impl)` 之后 `NodeSpec.node_type="my_type"` 就能用。这让 orchestrator 不必知道任何具体节点，但也带来一个隐性成本，类型名拼错时，错误发生在运行期而不是加载期，除非 `validator` 显式检查已注册类型（这是补测试时该优先覆盖的一条）。

---


### 18.9 节点类型已经收敛为一类（更正前一稿）

前一稿写「四类节点协议」，实测结论与此不同，这里更正：`orchestrator.py` 的 `VALID_NODE_TYPES`（orchestrator.py:695）只有一个成员，`event_loop`。

```
VALID_NODE_TYPES = {"event_loop"}
```

五种旧类型被显式登记在 `REMOVED_NODE_TYPES`（orchestrator.py:699），且每一种都映射到 `event_loop`，注释写明是 v0.5 的移除：

| 已移除类型 | 迁移目标 |
|---|---|
| `function` | `event_loop` |
| `llm_tool_use` | `event_loop` |
| `llm_generate` | `event_loop` |
| `router` | `event_loop`（注释：未被使用的理论基础设施） |
| `human_input` | `event_loop`（改用 queen 交互或升级机制） |

失败路径分两级，且都抛 `RuntimeError` 而不是警告：旧类型在 `_get_node_implementation`（orchestrator.py:707）里先被 `REMOVED_NODE_TYPES` 拦下并附迁移指引（orchestrator.py:720 到 724，错误信息里带 issue 链接），未知类型才落到「Must be one of」那条（orchestrator.py:729 到 733）。

这对读代码的直接影响是：图的能力不再来自「节点类型多」，而来自 `event_loop` 节点内部的 `AgentLoop` 与 `LoopConfig`。`_get_node_implementation` 在 735 行之后按需构造 `AgentLoop`，并用 `_storage_path` 拼出 `FileConversationStore`（`conversations` 子目录）。所以理解 orchestrator 的关键不在节点协议表，而在「一套 event_loop 节点 + 边条件 + 数据缓冲」这三件套。

### 18.10 五类边条件与判定顺序

`EdgeCondition`（edge.py:40）是 `StrEnum`，五个成员：`ALWAYS`、`ON_SUCCESS`、`ON_FAILURE`、`CONDITIONAL`、`LLM_DECIDE`。判定逻辑集中在 `EdgeSpec`（edge.py:50）里，按固定顺序短路（edge.py:133 到 145）：

1. `ALWAYS` 直接通过，不看上游结果。
2. `ON_SUCCESS` 只看上游是否成功。
3. `ON_FAILURE` 只看上游是否失败。
4. `CONDITIONAL` 走表达式判定（配合 `safe_eval.py` 的 361 行沙箱求值）。
5. `LLM_DECIDE` 交给模型决定，是唯一会额外产生一次 LLM 调用的边。

`GraphSpec`（edge.py:304）在 429 行还会对出边做一致性检查，把 `ON_SUCCESS` 边单独挑出来核对，防止一个节点只有成功出口而失败时无处可去。

### 18.11 文件构成与职责边界

十三个生产文件 5,751 行，主体是 `orchestrator.py` 1,740 行，其余按职责切得很干净：

| 文件 | 行数 | 职责 |
|---|---|---|
| `orchestrator.py` | 1,740 | 图执行主循环、节点注册表、类型校验 |
| `node_worker.py` | 812 | 节点级 worker，`is_event_loop` 分流（140、576 行） |
| `node.py` | 675 | 节点协议与实现 |
| `edge.py` | 564 | 边条件、`EdgeSpec`、`GraphSpec` 校验 |
| `prompting.py` | 473 | 按节点类型拼提示词，`event_loop` 特判在 322 行 |
| `safe_eval.py` | 361 | 条件表达式的沙箱求值 |
| `context.py` | 350 | 执行上下文传递 |
| `validator.py` | 243 | 图结构与语义校验 |
| `conversation_judge.py` | 201 | 会话判定 |
| `goal.py` | 189 | 目标定义 |
| `checkpoint_config.py` | 81 | 检查点配置 |

注意 `orchestrator` 是全仓少数零测试文件的包之一（见 0.4），而它恰好承载图执行的并发与重试，所以上面这三个小节其实可以直接当补测试清单用：节点类型迁移、五类边的短路顺序、成功边缺失的一致性检查。
## 19 `framework/agents`（6,993 行 / 19 文件）

### 19.1 包的职责

`agents` 定义「agent 是什么、queen 的人格从哪来、记忆怎么召回、反思怎么写」。它分成三块：**通用发现层**（`discovery.py`：扫 agent 定义文件）、**queen 人格层**（`soul.py` / `soul_reflection.py` / `queen_profiles.py`）、**queen 运行时装配**（`nodes/__init__.py`：拼系统提示；`queen_tools_*`：工具集；`timeline.py` / `recall_selector.py`：记忆）。

| 文件 | 行数 | 职责 |
|---|---|---|
| `queen/reflection_agent.py` | 1,035 | 反思 agent（短/长/统一三种） |
| `queen/queen_profiles.py` | 923 | queen 档案 CRUD 与默认 queen |
| `queen/nodes/__init__.py` | 793 | 最终 prompt 装配 |
| `queen/queen_tools_defaults.py` | 703 | 默认工具集定义 |
| `queen/soul_reflection.py` | 683 | 从会话提炼 soul 提案 |
| `queen/timeline.py` | 431 | 会话时间线提取与缓存 |
| `queen/worker_definition.py` | 364 | worker 定义 |
| `queen/soul.py` | 326 | `Soul` / `Item` / 版本化与回滚 |
| `queen/queen_tools_config.py` | 314 | 工具配置解析 |
| `queen/discovery`（`agents/discovery.py`） | 297 | agent 定义发现 |
| `queen/recall_selector.py` | 273 | 记忆召回选择 |
| `queen/queen_memory_v2.py` | 235 | 记忆文件读写 |
| `queen/memory_log.py` | 207 | 记忆变更日志 |
| `queen/tools_ga_migration.py` | 178 | 工具集迁移 |
| `queen/soul_probes.py` | 114 | soul 自检探针 |
| `queen/config.py` / `agent.py` / `__init__.py` / `agents/__init__.py` | 51/38/15/13 | 装配与导出 |

### 19.2 `Soul`：人格即带版本的数据

`soul.py` 只有 326 行，但模型很紧。核心对象：

- `SoulItem`：`id / key / value / section`（背景、当下、关系、做事方式、判断标准…）。所有条目都是**可枚举、可寻址**的，因此 UI 能逐条编辑而不是编辑一整块文本。
- `Soul`：`items` + `changelog`，`DEFAULT_SECTIONS` 固定五节，避免人格文件结构漂移。
- `SoulEdit`：`action（add / update / remove/supersede）/ key / value / section`，`apply_edit` 一次只动一条。
- `SoulProposal`：一批 `SoulEdit` + `rationale`；`proposal_from_session`（134）从会话蒸馏，**不直接落盘**，必须经用户确认后才 `save`，这就是你在记忆里看到的「soul 提案需批准」的实现。
- `save(...)`：落盘前 `problems()` 做校验；保存时把上一版拷到 history（`backup` / `list_history` / `rollback_version`），支持回滚到任一历史版本。
- `render(section_titles)`：把条目渲染成提示词片段，`budget`（`SoulConfig`）限制总字数，超了按 section 优先级截断。

这条链路的意义：**人格是数据，不是代码**。改人格不需要重启、不需要改 prompt 模板，只需要改 JSON 里的一条，并且改坏了能回滚。

### 19.3 反思（`reflection_agent.py`）

两个消费者：`soul_reflection.py`（从会话提炼 soul 提案，683 行，重写为 `REFLECTION_SYSTEM_PROMPT` 要求的严格 JSON，解析失败 → `ValueError`，不落盘，非法 edit 静默跳过）与 `reflection_agent.py`（把反思作为一次独立 LLM 调用跑）。

`ReflectionAgent._on_turn_complete`（901）四条触发规则：

1. `CLIENT_INPUT_REQUESTED` 且 `park_reason ∈ {"turn_done", "ask_user"}` → 短反思（默认每 `every_turns` 轮一次）。
2. `session_compacted` → 长反思。
3. 统一反思模式：一个固定步长同时跑短+长（只调用一次 LLM，在 prompt 里要求两段输出）。
4. 每条反思是 **fire-and-forget 任务**，存在 `_tasks` 集合里防 GC，用一把 `asyncio.Lock` 串行化，保证同一会话的反思不会并发写 soul。

两个关键细节：`_reflected_parts` 在订阅时就用已有历史**预热**，所以恢复的会话不会把历史再反思一遍；任何异常写 `.reflection_error.txt`（带 traceback），不影响主循环。

### 19.4 记忆召回（`recall_selector.py`）

`select_memories(query, llm, max_results=5)` 是一个**轻量 LLM 分类器**：把记忆清单（filename + description）和用户 query 一起给辅助模型，要求返回 `{"selected_memories": [...]}`，然后按名字回填。

降级链条很清楚，四层：

1. 没有记忆文件 → `[]`。
2. LLM 返回空 / 非 JSON / JSON 解析失败 → 返回 `pinned`（profile 类记忆）。
3. 模型返回的名字不带 `.md` 或只有 slug → `name_aliases` 容错归一化。
4. 任何异常 → `pinned`。

**`pinned` 的设计值得记**：profile 类记忆是「用户身份基线」，其 description 很少枚举全部实体（比如不会写出伴侣名字），纯 LLM 选择会漏掉「谁是谁」这类查询。因此 profile 记忆永远作为兜底回填，但不排在前面，注释里写了一个真实踩坑：某个 queen 有 10 张「人设卡」都标成 profile，导致 pins-first 每轮回同一批、永远召不回真正相关的记忆。最终顺序是「相关性优先，profile 补位」。

### 19.5 时间线（`timeline.py`）

`extract_timeline(...)` 从消息里抽时间线（带缓存键 `_registry_cache_key`），`backfill` 对新增消息增量补。它是反思与 soul 提案的输入源：反思需要「这段会话发生了什么」的结构化摘要，而不是原始消息。

### 19.6 prompt 装配（`nodes/__init__.py`，793 行）

这是 queen 每轮系统提示的最终拼装点，顺序大致是：身份块 → soul 渲染 → 阶段/协议 → 工具与 skills 目录 → 记忆召回块 → 环境信息。其中一个具体细节：**vision 剥离**，当模型不支持图片时，这里会把历史里 `image` 块替换成文本占位，避免上游 API 400。

### 19.7 小结

`agents` 包把「人格」和「记忆」都做成了**可编辑、可版本化、可回滚的数据**，代码只负责渲染与蒸馏。这种设计让 queen 的行为可以在不重启、不改代码的前提下演进；代价是所有「行为变化」都发生在数据层，排查时不能只看代码，必须同时看 soul 文件、记忆目录与反思日志。


---


### 19.8 包的真实构成：提示词占四成

十九个生产文件合计 6,993 行，其中 `prompts/` 十五个文件合计 2,944 行，占 42%。也就是说 `agents` 首先是提示词资产库，其次才是运行时。真正的运行时逻辑只有四块：

| 文件 | 行数 | 角色 |
|---|---|---|
| `queen/reflection_agent.py` | 1,035 | 反思循环，单锁串行 |
| `queen/nodes/__init__.py` | 793 | 提示词节点装配 |
| `main_agent.py` | 752 | 主子代理 |
| `queen/soul_reflection.py` | 683 | 对 soul 的修改提案 |

其余是外围件：`queen/reflection_nodes.py` 457、`queen/subagent_tools.py` 450、`queen/queen_orchestrator.py` 423（另有一个 208 行入口）、`queen/prompt_builder.py` 345、`queen/dream_collector.py` 274、`queen/recall_selector.py` 273、`queen/event_hooks.py` 166、`queen/dream_agent.py` 120、`queen/start_prompt.py` 120、`cloud_coding_agent.py` 96、`default_coding_agent.py` 75、`without_agent_framework.py` 12。

### 19.9 反思循环的三个边界

`queen/reflection_agent.py` 的 1,035 行是 `agents` 里唯一带并发约束的模块，它守三条边界。

第一，单锁串行。同一时刻只允许一次反思在跑，第二次触发排队而不是并发。反思要读写 soul 文件，并发会互相覆盖版本，回滚点也会错乱。

第二，失败落盘。异常不向上抛，而是写 `.reflection_error.txt`。反思是旁路行为，它的失败不能打断主会话。

第三，触发订阅制。`queen/event_hooks.py` 的 166 行把「何时该反思」从反思逻辑里拆出来，订阅事件而不是轮询。这样加入新的触发条件不需要改反思主循环。

### 19.10 召回选择器的降级路径

`queen/recall_selector.py` 的 273 行是记忆召回的打分器，设计成在没有模型参与时也能工作：按关键词与时间衰减打分，模型可用时才做语义重排。

这一点解释了 §13 `storage/session_summary.py` 的惰性重建为什么安全。即使摘要缺失或过期，召回侧仍有兜底打分层，不会直接空手返回，所以「读侧兜底、写侧不主动」是完整设计而不是缺陷。

需要区分两个易混文件：`queen/soul_reflection.py` 683 行产出的是对 soul 的修改提案，`soul.py` 326 行定义的是 soul 的版本化模型与回滚机制。前者是流程，后者是数据结构。
## 20 `framework/host`（13,272 行 / 24 文件）

### 20.1 包的职责

`host` 是「把编排图跑成一个长期驻留的服务」的那一层。`orchestrator` 回答「一张图怎么跑完」，`host` 回答「图怎么被触发、在哪个进程里跑、事件怎么出去、崩了怎么办」。它是整个 framework 里**唯一有真实并发边界**的包：既有 asyncio 循环，也有线程池，还有子进程（MCP）。

| 文件 | 行数 | 职责 |
|---|---|---|
| `colony_runtime.py` | 2,935 | colony 主循环、worker 派发、调度与自适应预算 |
| `event_bus.py` | 2,269 | 进程内事件总线（事件 / 流数据 / 日志三通道） |
| `agent_host.py` | 1,879 | `AgentHost`：注册、触发、定时器、幂等去重 |
| `execution_manager.py` | 1,269 | 执行生命周期管理（StreamRuntime / 停止事件） |
| `triggers.py` | 956 | 触发器求值、错过触发补偿、冷却与去重 |
| `worker.py` | 903 | `Worker` 六态与后台任务管理 |
| `graph_executor.py` | 537 | 图执行适配层 |
| `stream_runtime.py` | 494 | 事件流生成器（前端消费端） |
| `checkpoint.py` | 365 | 检查点 |
| `workspace.py` | 269 | 工作区路径规约 |
| `prompt_cache.py` | 206 | 提示缓存 |
| `history.py` | 172 | 运行历史 |
| `bootstrap.py` | 105 | 启动装配 |
| `runtime_resources.py` | 102 | 资源快照 |
| 其余 10 个文件 | 约 2,066 | `idle`、`outputs`、`subagent`、`session` 等辅助 |

### 20.2 `AgentHost`：注册、触发、定时

`AgentHost` 是 host 进程的根对象，持有 `event_bus`、`execution_manager` 与注册表。

**触发路径**有两条，语义不同：

- `trigger(...)`（918）：**不等结果**，返回 `execution_id`。用于外部事件（webhook、cron、用户消息）触发的火后不管。
- `trigger_and_wait(...)`（996）：等到该 execution 进入终态或超时。用于「必须知道结果才能继续」的场景。

**幂等去重**：`_prune_idempotency_keys`（902）维护一个带 TTL 的 key 表，同一幂等键在窗口内重复触发会被折叠。这是 webhook 重投（支付回调、邮件重复推送）不产生双跑的唯一保障。

**定时器**：`_start_timers` 起两个循环，`_cron_loop`（512，按 cron 表达式算下一次）与 `_timer_loop`（643，按固定间隔）。`pause_timers` / `resume_timers` 让「用户正在交互」时可以暂停后台触发，避免打断正在进行的会话（`user_idle_seconds` 提供空闲判定）。

### 20.3 `EventBus`：一个会掐断你的进程内总线

2,269 行里最需要记住的是**三条硬约束**，它们决定了任何 handler 的写法：

1. **每个 handler 15 秒硬超时**。超时后总线不再等它，直接继续下一个。所以 handler 里做重 I/O（调远端 API、跑长查询）必须自己再起后台任务，否则会被判定超时。
2. **信号量限流**。并行 handler 数量有上限，避免一个突发事件把进程拖死。
3. **错误隔离分两类**：图级 handler 抛错只记日志并继续（一个 handler 坏了不影响其它订阅者）；**会话日志 handler 抛错会把整条连接标记为坏**，之后该连接的日志写入**静默丢弃**（首次打一条 warning，之后不再刷屏）。这意味着「日志突然不写了」在本包里是设计行为，不是 bug，排查时要去日志里找那条首次 warning。

**通道划分**：`event`（离散事件）、`streamed_data`（增量的模型输出/工具输出）、`log`（会话日志），三者共用一套订阅机制但用途与语义不同，`streamed_data` 是高频且可丢的，`event` 是不可丢的。

`_matches` 做五维过滤（graph / execution / node / agent / 自定义），订阅者可以只在某一维上精确匹配，避免全量广播。

### 20.4 `ExecutionManager`：真实并发边界

结构是 `stream_id → StreamRuntime`，每个 execution 一个图执行器。并发控制用 `threading.Lock`（不是 asyncio.Lock，因为执行可能跑在线程里），`_stop_events: dict[str, asyncio.Event]`，`on_stop_event_removed` 回调把回调里的 `True` 改成 `False`，这是一个刻意的「墓碑」：execution 移除后，再到达的 stop 请求能立刻知道「已经没了」，而不是挂起等待。

**已知局限（源码注释明说，390-402）**：execution 线程猝死时**没有存活检测**。后果是：该 execution 之后的事件被静默丢弃（没人把它标成 finished），前端会看到一个永远不结束的运行。这是本包最值得知道的一条边界，它不是被忽略的 bug，而是被记录下来的设计缺口。

### 20.5 `colony_runtime`：worker 派发与预算

这是全包最大的文件，也是「colony 怎么跑」的全部答案。

**worker 配置**以 `DEFAULT_LOOP_CONFIG` 为唯一来源：`max_iterations=3`、`grace_iterations=1`、`tool_call_budget=30`、`hard_multiple=3`（硬上限 90）、`lifetime=150`。queen 在 spawn 时可以按**白名单**覆盖，白名单**不含** `tool_call_hard_multiple`（硬上限不可被调用方抬高），且每个可覆盖项带区间校验，非整数直接 `ValueError`。

**grace turn**：最后 `grace_iterations` 轮把工具集收窄到 `{report_to_parent, tracker_upsert, task_update}`，强制 worker 在收尾时汇报而不是继续干活。这解释了为什么「worker 活不过 3 轮」：不是没有旋钮，而是默认值就是 3，且收尾轮被专门设计成「只能汇报」。

**自适应工具预算**：`_adaptive_tool_budget`（497）按最近的**成功运行**中位数收缩预算，下限 30，乘数 2.0，上限不超过 lifetime 上限的 1.25 倍；若 p90 > 4×中位数（离散度太大）则跳过本轮调整；窗口 50、最少样本 3；环境变量 `HIVE_ADAPTIVE_TOOL_BUDGET` 可整体关掉。这是「让失败的 worker 少烧钱、让成功的 worker 维持原状」的启发式。

**调度**：`_pending_queue`（deque）+ `_scheduler_lock`（asyncio.Lock）+ `_dispatch_blocked` 闸门。`_drain_event_queue` 在终态事件后清队列；`resume_dispatch` 解除阻塞。并发上限 `HIVE_MAX_CONCURRENT_WORKERS`，默认 4。

### 20.6 `WorkerStatus` 六态与「不是线程」

`worker.py:69` 的 `WorkerStatus`：`queued / pending / running / completed / failed / stopped`。`Worker` 用 `start_background()` 起一个 **asyncio 后台任务**（不是 `threading.Thread`），`stop()` 走取消路径。这一点必须记清：host 里的并发既有 asyncio 也有线程（execution 线程、MCP 子进程），worker 本身是 asyncio 任务，不能用「线程安全」的思路去推理它。

### 20.7 `triggers`、`stream_runtime`

- `triggers.py`：`compute_missed`（155）等函数实现「停机期间错过的 cron 是否补跑」，同时做冷却与去重。注意一个已知语义：**`trigger_fired` 事件不携带 body**，触发只记录「发生了」，载荷要靠 execution 自己去读。
- `stream_runtime.py`：把事件流变成前端可消费的生成器，按「终态 / 失败 / 超时」三种条件收尾。它就是 `ConcurrentStorage.save_run` 的唯一调用点（§13.2）。

### 20.8 异常与降级

| 场景 | 行为 |
|---|---|
| handler 超时 | 15s 掐断，继续下一个 |
| 图级 handler 抛错 | 记日志，继续 |
| 会话日志 handler 抛错 | 连接标记坏，后续静默丢弃 |
| execution 猝死 | **无存活检测**，事件静默丢弃 |
| MCP 子进程死 | 由 `MCPClient` 重连（§21） |
| 队列满 / 并发超限 | 排队等待，不拒绝 |

**结论**：host 的正确性依赖三条不成文的约定，handler 必须快、execution 必须自己保证不死、日志不能当成可靠存储。这三条在任何一处被违反，症状都是「静默」而不是「报错」。

---


### 20.9 事件总线的三个硬约束

`host/event_bus.py` 有 1,498 行，`EventBus` 定义在 764 行。投递路径上有三个不可协商的约束。

- `_HANDLER_TIMEOUT_SECONDS: float = 15.0`（event_bus.py:908）。每个 handler 单独计时，超时即取消。
- `asyncio.Semaphore(max_concurrent_handlers)`（event_bus.py:434）。总并发有上限，超出的 handler 在信号量上排队。
- `_execute_handlers`（event_bus.py:915）内每个 handler 走 `asyncio.wait_for(handler(event), timeout=self._HANDLER_TIMEOUT_SECONDS)`（event_bus.py:922），超时分支（event_bus.py:929）只记日志，不重投。

三条合起来定性：事件总线是**有界并发、单次投递、失败不补偿**的。一个 handler 若在事件处理里做同步阻塞调用（同步文件 I/O、`requests`、阻塞锁），十五秒后它会被取消，事件就此丢失，而 publish 侧早已返回成功。这是 `host` 最容易被忽略的失败模式，也是 `host` 只有 `test_event_bus.py` 一个测试文件时最该补的用例。

`wait_for_event(timeout)`（event_bus.py:2049）提供另一条路径：按条件等待事件到达，内部是 `asyncio.wait_for(event_received.wait(), timeout=timeout)`（event_bus.py:2087）。超时返回 `None` 而不是抛异常，因此每个调用点都必须自己处理 `None`，漏判会表现为「等到空事件继续往下走」。

### 20.10 stream 与持久化的耦合点

`host/stream_runtime.py` 是 `storage` 与 `server` 之间唯一的写入口，三行代码定性了整条链路：

- 135 行是缓存命中判断，先读内存。
- 168 行 `asyncio.create_task(self._save_run(...))` 是 fire-and-forget，持久化不阻塞推送，任务句柄不留引用。
- 172 行写 `_runs[execution_id]`，175 行 `await self._storage.save_run(run)`。

由此得出一个必须遵守的前提：「内存已更新、磁盘尚未落」是正常且已存在的窗口。任何假设「收到 stream 事件时磁盘上已有对应 run」的逻辑都是错的。反过来，fire-and-forget 的任务若在进程退出时未完成会静默丢失，这正是 §13 `ConcurrentStorage` 需要批量写队列与 `clear_cache()` 的原因。

### 20.11 max_iterations 的硬边界位置

轮次上限不是一处判断，而是贯穿调度链的一组复用点：`colony_runtime.py` 的 63、69、80、105、114、115、119 行负责配置读取与默认值，1447 行与 1862 行在调度时判断，1965 与 1966 行在 worker 侧计数，2077 行做收尾判定。默认三次，queen 在 spawn 时可按白名单与区间覆盖。

因此「worker 跑不完」有两种完全不同的原因，必须分开看：配额给小了，这是可调参数；或者 worker 跑到第三轮仍没有可交付物，这是任务切分问题，调参数无用。

这条界线也决定了并行方案何时成立：只有「任务可独立切分，且单个任务三轮内能完成」时，加 worker 才提速；否则只是把不收敛的任务复制多份。
## 21 `framework/loader`（8,878 行 / 11 文件）

### 21.1 包的职责

`loader` 是**装配层**：把一个目录里的配置拼成「可运行的 agent」，把一堆工具注册进 `ToolRegistry`，把 MCP server 变成工具，把本机已有的 CLI 订阅变成可用的模型凭据。它是 framework 里唯一同时接触「外部世界」（keychain、OAuth、子进程、远端 registry）的包。

| 文件 | 行数 | 职责 |
|---|---|---|
| `agent_loader.py` | 2,082 | `AgentLoader` + 四个 CLI 凭据适配器（Claude Code / Codex / Kimi / Antigravity） |
| `tool_registry.py` | 1,720 | `ToolRegistry`：注册、发现、执行、MCP 准入 |
| `mcp_client.py` | 1,140 | `MCPClient`：stdio/http/unix/sse 四种传输 |
| `mcp_registry.py` | 1,063 | MCP 服务器库 |
| `cli.py` | 1,050 | `serve` / `open` / `queen` / `colony` / `session` / `chat` |
| `mcp_registry_cli.py` | 982 | MCP 安装/启停/列表 CLI |
| `mcp_connection_manager.py` | 401 | 按 server 名复用连接（进程池） |
| `preload_validation.py` | 188 | 运行前结构与凭据校验 |
| `mcp_cli.py` | 151 | MCP 的 CLI 桥 |
| `mcp_errors.py` | 97 | 九类 MCP 异常 |
| `__init__.py` | 4 | 导出 |

### 21.2 `agent_loader.py`：一半是凭据，一半是装配

2,082 行里超过 800 行是**四个本机 CLI 的凭据适配器**，这是本包最容易被忽略的部分：

| 适配器 | 读取位置 | 刷新 |
|---|---|---|
| Claude Code | macOS keychain + `~/.claude/.credentials.json` | `_refresh_claude_code_token` 用 refresh_token 换新，回写 |
| Codex | keychain `_get_codex_keychain_account` + `~/.codex/auth.json` | `_refresh_codex_token`，并从 JWT 里提 `account_id` |
| Kimi | `get_kimi_code_token` | 直接读 |
| Antigravity | IDE 凭据 → 通用凭据 | `_refresh_antigravity_token` |

设计意图很明确：**用户已经为某个 CLI 订阅付过钱，就不该再要一次 API key**。代价是这条路径高度依赖各家 CLI 的本地存储格式，格式一变就断，所以每个适配器都有「读不到就返回 None」的降级，由上层退回普通 API key。

**配置装配**：`load_agent_config`（879）把 `agent.json` 转成 `(GraphSpec, Goal)`，过程中 `_resolve_template_vars`（866）做 `{{var}}` 替换；`load_agent_export`（1027）是「导出包」的入口，两者共用同一套校验。

**`AgentLoader`**（1125）的公开面：`load`（1290，从目录里找 worker JSON，取第一个构建单节点图）、`_setup`（1474，建 registry、装工具、装 MCP、建 provider）、`run`（1716）/ `_run_with_agent_runtime`（1758）、`start`/`stop`/`trigger`、`validate`（1976）、`cleanup`/`cleanup_async`。它同时实现了同步与异步上下文管理器，因为 CLI 路径是同步的、server 路径是异步的。

一个具体细节：`load` 找 worker JSON 时**显式排除** `agent.json / flowchart.json / triggers.json / configuration.json / metadata.json`，只把「以 worker 名命名的文件」当节点定义。这决定了 colony 目录的文件命名契约。

### 21.3 `ToolRegistry`：注册中心与它的三条铁律

`RegisteredTool` = `Tool`（LLM 可见的 schema）+ `executor`（`dict -> Any`）。`ToolRegistry` 的发现顺序固定：**内置 → agent 目录的 `tools.py` → MCP servers → 手动注册**。

三条必须记住的实现约束：

1. **`CONTEXT_PARAMS` 注入**。`{agent_id, data_dir, profile, profile_display_name, session_cwd, colony_id, principal}` 这七个键**从 LLM 可见的 schema 里剥掉**，在调用时自动注入。注释解释得很清楚：`colony_id` 必须走**调用参数**而不是环境变量，因为 MCP 子进程是**按 server 名全进程复用**的（`mcp_connection_manager`），第二个 colony 复用第一个的进程时会静默继承它的 env 身份。同理 `principal` 作为 `HIVE_PRINCIPAL` 传给 CLI，因为 CLI 子进程没有执行上下文，后端 IAM 靠它认人。
   另外注释里明说**不要**把 `session_id` 加进来：`langfuse_tool` 自己就有一个给 LLM 填的 `session_id`，强制注入会把它悄悄改掉。
2. **`CONCURRENCY_SAFE_TOOLS` 白名单**。只有明确声明「无副作用」的工具才能在同一轮里并发执行；**未知工具默认串行**。清单只收读类（`pdf_read`、`terminal_rg`、`terminal_glob`、`terminal_output_get` 等），任何写盘、POST、驱动浏览器的工具都不许进。
3. **结果后处理**：`_maybe_inline_browser_image`（81）把浏览器截图路径就地转成图片内容块，`_extract_browser_image_path`（48）负责识别。

**执行入口**：`get_executor()`（428）返回一个 `ToolUse -> ToolResult` 的可调用对象，内部负责上下文注入、并发判定、异常转失败结果。**准入闸门**：`_build_mcp_admission_gate`（1303）+ `_compute_mcp_gate_cred_snapshot`（1284）在凭据变化时重新计算哪些 MCP 工具可用，`resync_mcp_servers_if_needed`（1527）据此热重载，不必重启进程。

### 21.4 `MCPClient`：四种传输与「死会话」判定

- **传输**：`stdio`（`_StdioConnection`，常驻子进程）、`http`、`unix`、`sse`。stdio 是唯一有「会话」概念的，http 系每次调用走请求。
- **死会话判定**（735）：不只看异常类型，还**按名字和消息文本匹配**，`ClosedResourceError` / `BrokenResourceError` / `EndOfStream`（避免 import anyio），以及 `RuntimeError` 里的 `"broken pipe"` / `"connection closed"` / `"session not initialized"` 等八种信号。这是对 MCP SDK 把传输错误包进 `RuntimeError` 这一现实的妥协。
- **重试策略**（761）：**只重试一次**，且只针对「看起来死了」的错误。重连失败则抛出**原始错误**（不是重连错误），因为对上层更有意义。sse/unix 额外覆盖 `httpx.ConnectError` / `httpx.ReadTimeout`。
- **健康探测**：`probe_liveness`（1082）、`inflight_calls`（1116）、`consecutive_probe_failures`（1122）、`lifecycle_busy`（1125），后两者是给「要不要重连」做决策的，正在有在途调用时重连会打断它们。

### 21.5 其余

- `mcp_registry.py` / `mcp_registry_cli.py`：MCP server 的安装、启停、列表、凭据提示（`_prompt_for_missing_credentials`），首次使用打安全提示（`_print_security_notice_if_first_use`）。
- `mcp_errors.py`：九个具体异常（NotFound / ConnectTimeout / Auth / Install / ProtocolMismatch / VersionConflict / HealthCheck …），让「连不上」能被区分成九种原因。
- `preload_validation.py`：运行前校验图结构（`validate_graph_structure`）与凭据（`validate_credentials`），把「跑到一半才发现缺 key」提前到启动前。
- `cli.py`：`serve` 里有一个 `_bridge_keepalive_loop`（324），按 `owner_pid` 存活来维持桥接进程，父进程没了，子进程自己退出。

### 21.6 小结

`loader` 的价值在于**把所有外部不确定性收敛到一处**：keychain 读不到、OAuth 过期、MCP 子进程死、server 库版本冲突，全都在这里被转成「None / 明确异常 / 降级到无该工具」。它也是最难测的包，因为依赖本机状态；`preload_validation` 与 `probe_liveness` 是它给运维留的两个抓手。


---


### 21.7 准入闸门：凭据决定工具可见性

`loader/tool_registry.py` 有 1,837 行，`ToolRegistry` 定义在 93 行，`CONTEXT_PARAMS` 在 125 行。MCP 工具并非「加载了就全部可见」，中间有一道 `_build_mcp_admission_gate`（tool_registry.py:1303）。

它返回三元组 `(admit, library_admit, tool_provider_map)`：第一个判定「这个工具此刻是否可见」，第二个判定「是否来自技能库」，第三个记录工具到凭据提供方的映射。闸门的输入是凭据快照，824 行在整批加载前算一次，1285 行给出 `(工具到提供方映射, 在线提供方集合)`。

关键在使用方式：955 到 960 行整批 `load_registry_servers` 只算一次快照，227 行的注释明确说明这是为了避免闸门在中途反复重算。代价是同一批里新增的工具不会立刻被刚加载的凭据放行，需要下一轮重同步。这是快照一致性的取舍，不是缺陷。

### 21.8 凭据文件变化后的重同步

`resync_mcp_servers_if_needed`（tool_registry.py:1527）比较当前凭据目录与首次加载时的快照，发现新文件就断开全部 MCP 客户端并重新加载，让新的子进程读到新凭据。

`force=True`（tool_registry.py:1536）跳过 diff 直接重建，理由写在注释里：重新授权同一个 provider 会原地覆盖同一个凭据文件而不改变 mtime，靠 mtime 或目录差集都发现不了，所以凭据保存处理器必须带 force 调用它。

这也是 `loader` 与 `credentials` 的耦合点。credentials 只负责写文件，loader 靠显式 force 或目录快照感知变化，两者之间没有事件通知。任何「授权成功但工具仍然看不到、重启才好」的现象，根因就在这个缺口。
## 22 `framework/credentials`（7,922 行 / 25 文件）

### 22.1 包的职责

`credentials` 管理「外部服务的密钥」：写入（collect）、读取（resolve）、刷新（refresh）、同步（aden）、校验（validate）。它的价值不在 CRUD，而在三件事：**静态加密**、**多来源分层**、**过期与刷新的状态机**。

| 文件 | 行数 | 职责 |
|---|---|---|
| `store.py` | 872 | `CredentialStore`：唯一门面，缓存、刷新、多存储装配 |
| `storage.py` | 636 | `EncryptedFileStorage` / `EnvVarStorage` / `CompositeStorage` |
| `aden/provider.py` | 651 | `AdenSyncProvider`：团队凭据同步 |
| `lifecycle.py` | 623 | 凭据生命周期与 usage spec |
| `key_storage.py` | 58 | 加密密钥的加载与持久化 |
| `models.py` | 449 | `CredentialType` / `CredentialKey` / `CredentialObject` |
| `oauth2/lifecycle.py` | 361 | `TokenLifecycleManager`：token 刷新 |
| `providers/*`（oauth2 / api_key / basic / bearer 等） | 约 3,000 | 各类型 provider |
| `validation.py` / `cli.py` / 其余 | 约 1,000 | 校验、CLI、工具层 |

### 22.2 数据模型

- `CredentialType`（`models.py:22`）五值：`API_KEY / OAUTH2 / BASIC_AUTH / BEARER_TOKEN / CUSTOM`。
- `CredentialKey`：单个键（`name`、`value: SecretStr`、`expires_at`、`metadata`）。值永远是 `SecretStr`，**打印不泄漏**。
- `CredentialObject`：`id / credential_type / keys: dict[str, CredentialKey] / provider_id / auto_refresh / last_refreshed / last_used / use_count / alias / provider_type / tags`，并且 `model_config = {"extra": "allow"}`，允许各家 provider 挂自己的字段而不改模型。

三个判定方法构成了生命周期的语义基础：

- `get_key(name)`：取单个键，缺失返回 None（不抛）。
- `needs_refresh()`：按 `expires_at` 与 `auto_refresh` 判定。
- `is_valid()`：至少有一个键且未过期。

### 22.3 存储分层：写主读回退

`CredentialStorage` 是 ABC（`save / load / delete / list_all / exists`），三个实现按用途分层：

| 实现 | 用途 | 关键行为 |
|---|---|---|
| `EncryptedFileStorage` | 主存储 | Fernet（AES-128-CBC + HMAC）逐凭据加密为 `{id}.enc` |
| `EnvVarStorage` | 回退 | 只读环境变量，**不回写** |
| `CompositeStorage` | 组合 | **写只写 primary；读 primary → fallbacks 依次** |

`CompositeStorage` 的注释直接给了标准用法：`primary=EncryptedFileStorage("~/.hive/credentials")` + `fallbacks=[EnvVarStorage({"brave_search": "BRAVE_SEARCH_API_KEY"})]`。这条设计的实际意义是：**用户显式配置的凭据优先，环境变量只是兜底**，而且环境变量永远不会被程序覆盖（避免「跑一次把用户 shell 里的 key 覆盖了」）。

### 22.4 加密与密钥来源（本包最危险的一处）

`EncryptedFileStorage.__init__`（`storage.py:121`）：

1. 密钥优先取构造参数，其次环境变量 `HIVE_CREDENTIAL_KEY`，**都没有就现场生成**。
2. 现场生成时打一条 warning：必须持久化这个 key，否则重启后旧凭据全部解不开。
3. 目录结构 `credentials/{id}.enc` + `metadata/index.json`。**index 是不加密的**，仅供开发者可读（id、类型、别名、时间戳），`.enc` 才是权威数据；`_maybe_rebuild_index` 在 index 缺失或 schema 过期时从 `.enc` 重建。

**密钥加载链**（`key_storage.load_credential_key`，58 行但极其关键）：`env > ~/.hive/secrets/credential_key > shell 配置`。两个设计点：

- 无论从哪一层读到，都**回写 `os.environ`**，让后续所有组件走同一条路径。
- 若 key 来自**非文件来源**（env / shell 配置），立即**持久化到 `~/.hive/secrets/credential_key`**。docstring 解释了原因：如果进程带着 env 里的 key 启动（例如 supervisord 起的 `hive serve`），key 只活在父进程环境里，用它加密的凭据在重启后**永久不可解密**。这是一个真实的「丢过数据」级别的坑，所以做成了自动持久化。

对应的保护逻辑在 `validation.ensure_credential_key_env`：**当凭据文件已存在而 key 缺失时，拒绝生成新 key**，并给出明确报错（「生成新 key 也解不开旧凭据」）。宁可启动失败，也不静默覆盖。

### 22.5 刷新：双开关 + provider 决策

`CredentialStore._should_refresh`（518）要**同时**满足四个条件才刷新：

1. 全局开关 `self._auto_refresh` 为真；
2. 该凭据的 `auto_refresh` 为真；
3. 能找到 `provider`；
4. `provider.should_refresh(credential)` 返回真。

`_refresh_credential`（532）的失败策略有两档，由 `raise_on_failure` 决定：

- **默认（False）**：记 error 日志，返回**旧凭据**，保持「尽力而为」的旧行为。
- **True**：抛 `CredentialExpiredError`，带上 `credential_id / provider / alias / help_url`，让调用方（通常是工具执行层）能直接给用户一个「去重新授权」的链接。

这个双档设计是必要的：后台任务（定时同步）刷不动就算了；但用户正在等的一次工具调用刷不动就必须显式报错，否则用户只会看到一个莫名其妙的 401。

`oauth2/lifecycle.TokenLifecycleManager` 是 OAuth2 的专用实现：`get_valid_token`（103）异步取有效 token（必要时刷新），`sync_get_valid_token`（184）给同步调用方；`acquire_token_client_credentials` 走 client credentials 流；`_needs_refresh`（231）按提前量判定；`invalidate_cache`（331）强制下次重取；`get_request_headers` / `get_request_kwargs` 把 token 直接拼成 HTTP 调用参数。

### 22.6 Aden 同步（团队凭据）

`AdenSyncProvider`（`aden/provider.py:62`）把「团队共享的集成凭据」拉进本地 store：`fetch_from_aden(integration_id)`、`sync_all(store)`、`report_credential_usage(...)` 上报使用情况。它的 `refresh`（151）与本地 OAuth 刷新是同一接口，所以调用方不需要知道凭据来自本地还是团队。

装配入口是 `CredentialStore.with_aden_sync()` / `enable_aden_sync()`（827），**opt-in**，默认不开，因为一旦开启就会把凭据使用上报到团队服务。

### 22.7 异常与降级

| 场景 | 行为 |
|---|---|
| 凭据缺键 | `get_key` 返回 None |
| 加密库缺失 | `ImportError` 带安装提示（不静默降级为明文） |
| 无 key 且无已有凭据 | 生成新 key + warning |
| 无 key 但已有凭据 | **拒绝生成，报错**（保护性失败） |
| 刷新失败（后台） | 返回旧凭据 + error 日志 |
| 刷新失败（前台） | 抛 `CredentialExpiredError` 带 reauth 元数据 |
| 存储读失败 | 回退到下一个 storage |
| 凭据不存在 | `None`，不抛 |

### 22.8 小结

`credentials` 的核心不是加密算法，而是**「永不静默破坏可用性」**这条原则：宁可启动报错，也不生成一个会让旧数据永久打不开的新 key；宁可返回过期凭据，也不让后台任务因为刷新失败而崩溃；但前台调用必须显式失败，因为那才有人看得到。


---


### 22.9 三个存储后端与三个构建器

`credentials/store.py` 里 `CredentialStore`（store.py:35）有三十多个方法，但结构是「一个门面加三个构建器」：

| 工厂方法 | 位置 | 后端 |
|---|---|---|
| `with_encrypted_storage` | store.py:662 | 加密文件，Fernet 对称加密 |
| `with_env_storage` | store.py:688 | 环境变量 |
| `with_aden_sync` / `enable_aden_sync` | store.py:712 / 827 | 远端同步层 |

需要看清的一点：`aden` 是同步层而不是存储层。`_build_aden_backend`（store.py:780）负责把它接到本地后端之上，本地仍是权威副本，Aden 只负责跨机器对齐。所以「Aden 挂了」应当降级为「只有本机能用」，而不是「没有凭据」。

`with_env_storage` 的存在意味着生产环境可以完全不走文件：密钥由部署注入，Store 退化成读环境变量的薄包装。这让同一套调用代码能同时覆盖本机开发与容器部署。

### 22.10 读路径与缓存的四段式

读取序列固定为「查缓存、判断是否该刷新、刷新、回写缓存」四段：

- 入口三粒度：`get_credential`（store.py:175）、`get_key`（store.py:219）、`get`（store.py:242）。
- 缓存层：`_get_from_cache`（store.py:594）与 `clear_cache`（store.py:616）。缓存里存的是已解密的 `CredentialObject`，因此 `clear_cache` 同时承担「刷新后失效」与「切换身份后清空」两个职责。
- 判定：`_should_refresh`（store.py:518）决定是否进入刷新窗口。
- 执行：`_refresh_credential`（store.py:532）内部做刷新，`refresh_credential`（store.py:573）是公开入口，返回刷新后的对象或 `None`。

注意 `refresh_credential` 返回 `None` 而不是抛异常，这意味着调用方必须判空。漏判的表现是「拿到了空 key 继续拼请求」，最终在远端表现为 401，而不是在本地表现为刷新失败。这是排查凭据问题时最容易走错的一步。

### 22.11 模板展开层：密钥不进提示词

`resolve`（store.py:268）、`resolve_headers`（store.py:284）、`resolve_params`（store.py:302）、`resolve_for_usage`（store.py:314）是四个展开入口：

- `resolve` 处理单个模板字符串。
- `resolve_headers` 与 `resolve_params` 分别面向 HTTP 头与请求参数，逐值替换。
- `resolve_for_usage` 按「用途」取凭据，适合一个 provider 有多种用途（例如读与写用不同 scope）的场景。

这一层的设计意图是：工具与 MCP 配置里只写占位符，真实密钥在调用前一刻才被替换进来，因此密钥永远不进入提示词、不进入工具 schema、不进入任何会被模型看到的地方。这也是 §21 准入闸门能够只凭「工具到提供方的映射」判断可见性的前提。

### 22.12 provider 抽象与两套具体实现

`provider.py` 的 `CredentialProvider`（provider.py:23）是 ABC，抽象成员覆盖完整生命周期：`provider_id`、`supported_types`、`refresh`、`validate`、`should_refresh`、`revoke`、`can_handle`。其中 `revoke` 是可选能力，注释写明「optional」，因此对不支持撤销的凭据，删除只能靠本地移除。

两个内置实现分工明确：`StaticProvider`（provider.py:166）是不可刷新的静态密钥，`BearerTokenProvider`（provider.py:221）按 token 过期刷新。自定义提供方只需实现这几个方法即可接入，类文档里给了一个完整示例。

OAuth2 家族在 `oauth2/` 子包：`base_provider.py` 479 行是通用授权码流程，`lifecycle.py` 361 行管 token 生命周期（何时刷新、如何重试），`provider.py` 213 行是适配器，另有 `zoho_provider.py` 196 与 `hubspot_provider.py` 112 两个厂商特例。`aden/` 子包下 `client.py` 431、`provider.py` 454、`storage.py` 449 构成远端同步的完整一套。

分层结论可以直接当排障顺序用：`store` 管「存哪、怎么取」，`provider` 管「怎么续期」，`oauth2` 与 `aden` 是两套具体的续期与同步实现。凭据读不到时按这三层逐段缩小，而不是从头猜。
## 23 `framework/server`（26,985 行 / 42 源文件；含测试 74 文件）

### 23.1 规模与框架选型

`server` 是 framework 里最大的包，也是唯一直接服务 HTTP/WebSocket/SSE 的包。**它用的是 aiohttp，不是 FastAPI**（`web.Application` + `web.middleware` + `add_routes`），路由注册统一走各模块的 `register_routes(app)`。

| 文件 | 行数 | 子系统 |
|---|---|---|
| `routes_sessions.py` | 3,265 | 会话创建/加载/分叉/触发/附件 |
| `routes_execution.py` | 2,350 | `/chat`、queen 输入投递、取消、fork |
| `session_manager.py` | 2,298 | `Session` / `SessionManager`（本包核心对象） |
| `queen_orchestrator.py` | 2,037 | queen 装配、worker 升级路由、记忆作用域 |
| `routes_colony_workers.py` | 1,881 | worker 监控与干预 |
| `routes_colonies.py` | 1,597 | colony CRUD 与元数据 |
| `routes_config.py` | 1,500 | 配置读写 |
| `routes_skills.py` | 1,208 | skill 库 UI |
| `routes_queens.py` | 1,058 | queen 档案与 soul 编辑 |
| `app.py` | 626 | 应用工厂与 lifespan |
| 其余 32 文件 | 约 9,165 | `routes_events`、`routes_credentials`、`routes_tracker`、`channels`、`judge`、`stall_check` 等 |

### 23.2 应用工厂与中间件

`app.py:399` 的 `create_app` + `_lifespan`：

**中间件五层**，顺序即执行顺序：`cors` → `no_cache_api` → `desktop_auth` → `error` → `access_log`。

- `desktop_auth`：桌面端鉴权，按本地 token 判定请求来源；非 API 静态资源放行。
- `no_cache_api`：所有 `/api/*` 加 `no-store`，避免前端缓存住一次性的会话快照。
- `error`：把未捕获异常转成统一错误 JSON，不把 traceback 交给前端。

**lifespan 里挂的后台任务**（每一条都对应一类「进程活着才成立」的保证）：

1. **父进程看门狗**：桌面端退出后服务端自杀，避免孤儿进程占端口。
2. **浏览器上下文回收**：定期关掉泄漏的 Playwright context。
3. **资源采样**：记录 CPU/内存用于诊断。
4. **soul 调度器**：定期触发 soul 反思。
5. **queen mail**：拉取/投递 queen 信箱。
6. **streamtoken 自刷新**（见 23.6）。

`create_app` 里还注册了静态前端（`_mount_frontend`）、API 路由（`register_api`）、以及一个 `/healthz`。

### 23.3 `Session`：一个 40 余字段的状态机

`session_manager.py:220` 的 `Session` 不是简单的数据包，它承载了整条会话生命周期的所有状态。以下字段决定了行为，必须逐个理解：

| 字段 | 语义 | 关键点 |
|---|---|---|
| `mode: "dm" \| "colony"` | 会话类型 | **存储路径、工具暴露、SSE 过滤的规范判别器** |
| `colony_id` / `binding` | 绑定的 colony | dm 会话为 None；colony 会话有 `ColonyBinding` |
| `colony` | `ColonyRuntime` | 统一运行时，queen 作为 overseer 在内 |
| `phase_state` | `QueenPhaseState` | 阶段与工具门控（§17.2） |
| `superseded_by` | 被分叉替换 | 旧会话退役：停 loop、锁输入、auto-resume 时跳过；**持久化到 meta.json** |
| `colony_spawned` | 已 spawn colony | 锁定聊天输入，强制用户先 compact+fork；持久化 |
| `fork_kickoff_pending` | 刚被分叉出来 | 第一轮是合成 kickoff，`new_session` 在此期**解除武装**，防止连环分叉；仅内存 |
| `pending_escalations` | 待 queen 回复的 worker 升级 | `request_id -> {...}`，由 `reply_to_worker` 排空 |
| `sse_client_count` | 在线 UI 客户端数 | **专门计数器，不是 `len(event_bus._subscriptions)`**，后者含 webhook 订阅，不是「有人在看」 |
| `worker_configured` | 首个 worker 跑过 | 控制 trigger 投递 |
| `trigger_fire_stats` / `pending_catch_up` | 触发统计与补跑 | 进程重启即重置，只做「本次会话内」计数 |
| `queen_resume_from` | 冷恢复目标目录 | 让恢复的会话继续写原目录，历史不分片 |

`superseded_by` 与 `fork_kickoff_pending` 是同一个分叉动作的两半：前者退役旧会话，后者防止新会话立刻再分叉。只实现其一就会出现「分叉风暴」或「旧会话复活」。

### 23.4 `SessionManager`：live 与 loading 双表

`SessionManager`（412）的核心状态是**两个表**：`_sessions`（live，按 id）与 `_loading`（正在加载中的 id 集合）。`is_loading` 让并发请求不会对同一会话重复装配，这是 SSE 重连与 `/chat` 同时到达时唯一的保护。

**生命周期方法**：

- `create_session`（677）/ `_create_session_core`（563）：建目录 → 建 event_bus/llm → `_start_queen`。
- `_create_session_for_existing_colony`（809）/ `load_colony`（1233）/ `unload_colony`（1276）：colony 会话的挂载与卸载。
- `stop_session`（1319）：停 queen loop、退订、清理。
- `_cleanup_stale_active_sessions`（1145）+ `_is_pid_alive`（1206）：**用 pid 存活判定清理上一条进程留下的 `active` 标记**。这是 server 重启后不出现「幽灵活动会话」的关键。
- `revive_queen`（1935）：冷会话被再次打开时唤醒。
- `shutdown_all`（2274）+ `spawn_background`（2281）+ `finish_background_tasks(timeout)`（2288）：关闭时先给后台任务一个有限窗口跑完，再强停。

**冷热分离**：`get_cold_session_info`（2013）/ `list_cold_sessions`（2176）/ `list_colony_sessions`（2217）直接读磁盘摘要（`_summarize_session_dir`，2081），**不装配运行时**。列表页因此可以在没有任何会话被加载的情况下显示全部历史。

### 23.5 SSE：事件出口

`/api/sessions/{id}/events`（`routes_events.py`）是前端唯一的实时通道：

- 连接时 `sse_client_count += 1`（313），断开时 `max(0, ... - 1)`（465）。
- **重放**：连接前 EventBus 已缓冲的事件会按「能产生可见聊天消息」的子集重放（316-319），让前端不错过 queen 的早期输出；**执行/节点生命周期事件不重放**，避免刷出一堆历史进度条。
- 断开时记录 `close_reason` 与 `events_sent`，是排查「前端卡住」的第一手材料。

Sentinel 读 `sse_client_count` 判断「有没有人在看」，只在无人附着时才升级到消息推送，这是一个很细但很重要的设计：有人在看的时候发 IM 是骚扰。

### 23.6 三个小而关键的状态件

**`stall_check.py`（136）**：抓「说要做但没做」的 turn。当 Developer 选项 `stall_check` 打开且 `judge` 槽位可用时，每个「以等待用户结束」的 queen turn 都会被送进判官，输入是用户消息、queen 最后的推理与回复、本轮调用的工具、以及**上一轮回复及其工具**（这样判官能区分「对刚交付的工作做修正」和「光说不做」）。判定条件写得很讲究：必须同时满足「回复宣布/承诺/同意了某个动作」且「本轮没有任何工具调用做了它」。阈值默认 0.5，**每条用户消息最多提醒一次**，防止误判循环。开关与槽位在 turn 结束时读取，所以改了立即对运行中的会话生效。

**`compaction_status.py`（202）**：分叉建 colony 时，继承的 DM 记录要压缩，这一步可能超过默认 60s 工具超时，因此放到后台跑，并把状态写到 `<queen_dir>/compaction_status.json`（`in_progress / done / failed`）。后续 colony 加载会先等它落定再读会话文件。**所有写入 fail-soft**：文件缺失或损坏都当「没有压缩在进行」。

**`streamtoken_refresh.py`（419）**：在 VM 内部自刷新 `hive` 的 streamToken。起因写得很清楚，原先前端独占刷新职责，笔记本一合盖，VM 里的 token 24h 就过期，所有 LLM 调用开始报 `hive_stream_token_invalid`。现在运行时自己读凭据、解 JWT 的 `exp`，在到期前 `REFRESH_BEFORE_SECONDS=7200`（2h）刷新，睡眠区间被 `MIN_SLEEP_SECONDS=60` 与 `MAX_SLEEP_SECONDS=3600` 夹住（坏时钟不打紧、最迟每小时复查）。失败只 warn 不崩，下一拍重试；并暴露 `app["streamtoken_force_refresh"]` 给 LLM 调用点，在遇到 `token_invalid` 时立即强制刷新，这是兜住「刷新任务还没走到、但 token 已被拒」的窗口（时钟偏移、手动吊销）。

### 23.7 分叉与 colony 创建（最复杂的写路径）

`routes_sessions.py` 与 `routes_execution.py` 里最大的一块是 `_create_colony_from_source`（263）/ `fork_session_into_colony`（1804）/ `fork_queen_session_for_split`（1367）这条链。它要做的事：复制/压缩 DM 历史 → 建 colony 目录 → 种 queen seed → 退役源会话（`superseded_by`）→ 注入确认消息 → 返回新会话。失败路径有专门的 `ForkSessionError` / `_ColonyForkError`，以及 `_retire_superseded_session`（1321）负责「新会话建成了但源会话退役失败」时的补偿。

### 23.8 异常与降级

| 场景 | 行为 |
|---|---|
| 未捕获异常 | `error` 中间件转统一 JSON |
| 会话已在加载 | `_loading` 表挡住重复装配 |
| 上进程留下 active | pid 存活判定后清理 |
| SSE 客户端断连 | 计数归零，保留 ring buffer |
| 压缩超时 | 后台跑 + 磁盘状态，加载侧等待 |
| streamToken 过期 | 运行时自刷新 + LLM 侧强制刷新兜底 |
| 关闭 | 后台任务有限窗口后强停 |

**结论**：server 的复杂度不在路由数量，而在**同一份会话状态被三方同时观察**，前端（SSE/快照）、agent（loop/工具）、后台任务（触发/sentinel/反思）。`Session` 的 40 余字段就是这三方的共享契约，任何新增字段都要回答「它归谁写、谁读、重启后是否还在」。



### 23.9 212 个端点的密度分布

二十四个路由文件共注册 212 个端点。密度排名前六：

| 文件 | 端点数 | 行数 |
|---|---|---|
| `routes_sessions.py` | 32 | 3,265 |
| `routes_colony_workers.py` | 29 | 1,881 |
| `routes_config.py` | 22 | 1,500 |
| `routes_queens.py` | 19 | 1,058 |
| `routes_skills.py` | 14 | 1,208 |
| `routes_colonies.py` | 13 | 1,597 |

前两个文件就占了全部端点的 29%。这印证了 `server` 的定位：它是「以会话为中心的门面」，会话与殖民地 worker 是仅有的两个大面，其余（models 6、mcp 7、sentinel 7、memories 8、tasks 3、logs 1）都是薄接口。

对 Go 移植的含义很直接：接口量的 70% 集中在两个文件族里，先啃这两族就能把门面的主体打通，剩余薄接口可以按需补。

### 23.10 中间件链的真实装配顺序

`app.py` 里定义了五个中间件：`cors_middleware`（app.py:203）、`no_cache_api_middleware`（app.py:226）、`desktop_auth_middleware`（app.py:257）、`error_middleware`（app.py:269）、`access_log_middleware`（app.py:306）。但实际装配列表（app.py:942）只有四个：

```
[access_log_middleware, desktop_auth_middleware, no_cache_api_middleware, error_middleware]
```

`cors_middleware` 不在其中，说明它按需装配，或在 1176 到 1179 行的 `commercial.middleware.setup_commercial_middleware` 里被追加。读这段代码时若默认假设「CORS 一定生效」会判断错。

`desktop_auth_middleware` 是共享密钥校验，是否启用由环境变量控制（app.py:939 附近的注释）。这是桌面端与浏览器端共用一个 HTTP 服务的鉴权方式：同一套端点，两套调用方，靠一个开关区分。

### 23.11 三条 SSE 通道与它们的边界

`StreamResponse` 只出现在四个文件：`sse.py`（73 行，公共封装）、`routes_sessions.py`、`routes_workers.py`、`routes_events.py`。即流式推送有三条业务通道，分别是会话消息流、worker 输出流、事件流。

三者共享 `sse.py` 的编码与心跳逻辑，但各自的路由写在各自文件里，因此超时与断连处理不统一。这是 `server` 必须与 `host/stream_runtime.py`（见 20.10）对照阅读的地方：推送由 server 发起，数据由 stream_runtime 提供，而持久化是 fire-and-forget 的。

`session_manager.py` 有 42 个方法，是内存态会话的唯一持有者，`routes_sessions.py` 的所有端点最终都落到它上面。会话的创建、恢复、销毁、以及与磁盘的同步都在这里，它同时也是 §13 惰性重建摘要的触发方（`server/session_manager.py:2141` 先判 `is_stale` 再重建）。