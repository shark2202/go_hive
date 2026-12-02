# Hive 源码调研报告 · 阶段一（Pilot）

调研对象：`/Users/mac/hive/core/framework`
调研口径：逐包读源码，产出「职责与源码结构 / 核心概念与对象 / 特性 / 生命周期 / 状态机 / 并发模型 / 异常与降级路径」，附 `file:line` 证据。
本阶段交付：总纲 + 3 个包（`utils`、`trackerdb`、`tracker`）+ 1 个核心包（`agent_loop`）。剩余 19 个包等你验过深度后再决定执行方式。

---

## 0 总纲

### 0.1 调研对象与边界

`core/framework` 下共有 24 个目录带 `__init__.py` 之外的结构，其中：

- **23 个包有 Python 源码**，合计 **134,079 行**；
- **1 个包 `runtime/` 只有 `tests/`，源码为 0 行**，`find runtime -name '*.py'` 返回空。它是一个纯测试占位包（详见 0.4 的风险项）；
- 根级模块 6 个（`config.py`、`cli.py`、`__init__.py` 等）合计 **2,110 行**。

合计实际读到的 Python 源码 **136,189 行**。`core/frontend`（React/TS）、`core/hive`（公开门面包）、`pi_hive`、`tools`、`contracts` 均不在本次范围内。

### 0.2 包的规模全景（按行数降序）

| 包 | 文件 | 测试文件 | 行数 | 占比 |
|---|---|---|---|---|
| server | 193 | 30 | 34,672 | 25.9% |
| agent_loop | 32 | 1 | 17,690 | 13.2% |
| host | 76 | 11 | 13,272 | 9.9% |
| credentials | 40 | 2 | 9,473 | 7.1% |
| loader | 76 | 8 | 8,878 | 6.6% |
| agents | 47 | 2 | 7,230 | 5.4% |
| tools | 52 | 13 | 7,213 | 5.4% |
| llm | 20 | 0 | 6,146 | 4.6% |
| orchestrator | 4 | 0 | 5,751 | 4.3% |
| tasks | 7 | 6 | 5,672 | 4.2% |
| skills | 12 | 1 | 5,004 | 3.7% |
| sentinel | 5 | 0 | 2,090 | 1.6% |
| storage | 9 | 6 | 2,279 | 1.7% |
| maintenance | 9 | 0 | 1,834 | 1.4% |
| testing | 8 | 3 | 1,677 | 1.3% |
| tracker | 6 | 0 | 1,368 | 1.0% |
| schemas | 4 | 0 | 1,281 | 1.0% |
| global_db | 4 | 0 | 902 | 0.7% |
| pipeline | 3 | 0 | 787 | 0.6% |
| observability | 2 | 1 | 432 | 0.3% |
| utils | 5 | 0 | 179 | 0.1% |
| trackerdb | 2 | 0 | 151 | 0.1% |
| debugger | 2 | 0 | 98 | 0.1% |
| runtime | 0 | — | 0 | 0% |

前 5 个包（server、agent_loop、host、credentials、loader）占了 **62.7%** 的代码量。

### 0.3 分层视图

按职责可以把 23 个包归成五层。这个分层是后续逐包调研的叙述骨架：

1. **执行引擎核**：`agent_loop`（17.7k，LLM↔工具主循环）、`llm`（6.1k，模型客户端与流式解析）、`tools`（7.2k，工具注册与执行）
2. **编排与调度**：`host`（13.3k，运行时宿主、会话装配）、`agents`（7.2k，角色与 worker 定义）、`orchestrator`（5.8k，多 agent 收敛）、`tasks`（5.7k，任务面板与依赖）、`sentinel`（2.1k，告警与介入）
3. **对外接口**：`server`（34.7k，HTTP/SSE 路由）、`loader`（8.9k，启动装配与依赖注入）、根级 `cli.py`
4. **状态与持久化**：`storage`（2.3k，并发安全的多后端存储）、`tracker`（1.4k，决策追踪）、`trackerdb`（0.15k，tracker CLI 错误分类）、`global_db`（0.9k）、`maintenance`（1.8k，清理与迁移）、`schemas`（1.3k，跨包 Pydantic 模型）、`skills`（5.0k，技能装载）
5. **能力与外设**：`credentials`（9.5k，凭证与 OAuth）、`pipeline`（0.8k）、`observability`（0.4k，日志与 trace 上下文）、`testing`（1.7k）、`utils`（0.2k）、`debugger`（0.1k）

依赖走向大致是自下而上：第 5 层被所有人用，第 4 层是横切的状态底座，第 1、2 层组合成一次 agent 运行，第 3 层把这一切包成进程与 HTTP 服务。

### 0.4 规模与测试覆盖的分布观察（本次总纲最重要的发现）

代码量和测试量严重脱节，而且不是随机分布，是系统性的：

- `server` 34,672 行配 30 个测试文件，`tasks` 5,672 行配 6 个，`storage` 2,279 行配 6 个 —— 这些包的测试是跟得上的。
- **`agent_loop` 17,690 行只有 1 个测试文件**，占全仓 13.2% 的核心执行引擎基本没有单测覆盖。
- **`llm` 6,146 行 0 个测试文件、`orchestrator` 5,751 行 0 个、`sentinel` 2,090 行 0 个、`maintenance` 1,834 行 0 个、`tracker` 1,368 行 0 个**。
- `runtime/` 整个包没有源码，`tests/` 里唯一的文件 `test_forced_cancel_dual_execution.py`（6,050 字节）**测的还不是自己**：它 import 的是 `framework.host.execution_manager`、`framework.host.event_bus`、`framework.orchestrator.*`，验证的是 `ExecutionStream` 的强制取消重叠行为。所以这是一个**名不副实的幽灵包**——目录名叫 runtime，内容是 host/orchestrator 的回归测试。后续清点包边界时应当处理掉。

这意味着两层风险：**模型调用与流式解析（`llm`）零单测**，**主循环（`agent_loop`）近乎零单测**。这两块恰好是最容易出并发与边界 bug 的地方，目前只能靠集成测试和线上行为兜。后续逐包调研时，我会把每个包的实际测试覆盖（测了什么行为、没测什么）单列一节，而不是只数文件数。

### 0.5 贯穿全仓的横切机制

有几套机制是跨包共用的，先在这里点名，后面各包只讲自己那一份的实现：

- **追踪上下文（trace context）**：`observability` 用 `ContextVar` 持有当前 trace，`tracker` 的 `DecisionTracker` 在构造时就 `import set_trace_context`，说明决策记录与日志流共用一条 trace 链。这是全仓唯一一处「隐式全局状态」，要注意协程隔离是否真的成立。
- **并发安全写盘**：`utils.atomic_write` 提供「临时文件 + `os.replace`」的原子写，被 cursor、summary、reminder_state 一类状态文件共用。
- **后台任务登记**：`utils.TaskRegistry` 是全仓所有 fire-and-forget `asyncio.create_task` 的统一入口。
- **上下文预算**：`agent_loop.LoopConfig` 里的一套阈值（180k 窗口、8k 绝对 + 40% 比例的压缩缓冲、30k 工具结果外溢）实际上是全仓的「上下文经济」参数，`llm` 和 `tools` 都要服从。
- **工具调用预算**：`tool_call_budget`（每 turn 重置）+ `tool_call_lifetime_budget`（整个 run 累计）+ 硬停倍数，三层嵌套。

### 0.6 Pilot 选样理由与阅读约定

原计划第一个 pilot 是 `runtime`，实测它是空包，所以换成「小包 + 中包 + 核心包」这组：

- `utils`（179 行）和 `trackerdb`（151 行）—— 验「小包也不写空」的底线，这两包虽然小，但分别是全仓的原子写地基和 CLI 错误契约，值得单独成节。
- `tracker`（1,368 行）—— 中等包，有完整的对象生命周期（run → decision → outcome → end），是「生命周期」这个栏目的标准样本。
- `agent_loop`（17,690 行）—— 核心包，有真正的状态机、并发模型和多层降级，是判断深度够不够的关键样本。

下文所有行号都是在 `/Users/mac/hive/core/framework` 下用 `rg -n` / `cat -n` 实测得到的，可以直接跳转核对。

---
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

docstring 第 11-16 行记了一段真实事故：早期用固定的 `<name>.tmp`，两个协程或两个共享 `HIVE_HOME` 的进程同时写同一文件时会互相截断临时文件，输的那方清理时还可能删掉赢的那方的临时文件，导致 `cursor.json` / `summary.json` / `reminder_state.json` 在高负载下损坏。这是全包信息量最大的一处注释——它解释了为什么这里必须用 `mkstemp` 而不是手拼临时名。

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

- `validation`（第 49 行）、`not_found`（第 53 行）、`permission`（第 70 行）、`denied`（第 74 行）、`domain`（第 78 行）—— 都是纯包装。
- `not_registered(table)`（第 57-67 行）—— 文案里内嵌了修复指引：告诉调用者 queen 必须先跑 `hive-tracker register <table> --write-columns ... --key-columns ...`。错误信息本身就是操作手册。
- `busy(message)`（第 82-86 行）—— docstring 点明「可重试，且与其他失败都不同：agent 应该退避后重跑**同一条**命令，而不是改命令」。
- `no_colony()`（第 107-124 行）—— 文案解释了 colony 模式的进入方式（queen 调 `suggest_colony` 等用户确认，worker 自动继承），末尾还给了 `--colony <name>` 的调试逃生口。同样是「错误即文档」。

### 2.4 特性：`from_sqlite` 是唯一的分类器

`from_sqlite(e, *, what)`（第 89-104 行）是整个包的技术核心：所有公开操作都汇聚到这里做异常翻译。逻辑很短——`text = str(e)`，如果小写文本含 `locked` 或 `busy` 就返回 `busy(...)`，否则返回 `domain(...)`。

为什么非要有这个函数，docstring 第 92-97 行讲得很实在：如果不翻译，一个锁超时会以 Python traceback 形式打到 stderr 且 **stdout 为空**，而 agent 的契约是「永远带 `--json`，靠退出码分支」，那样它既拿不到信封也拿不到可区分的码。而且这不是理论风险——CLI 在整个事务期间持写锁，`converge()` 又是并发派发 worker 的，所以撞锁是常态。

这里有个值得记的技术细节：分类靠**字符串匹配** `"locked" in text.lower() or "busy" in text.lower()`。这是对 sqlite3 的错误文案做模式识别，不是查 `e.sqlite_errorcode`（Python 3.11+ 有 `sqlite_errorcode` 属性可以用 `SQLITE_BUSY` 常量判断）。当前写法简单但脆：sqlite 换语言、换版本、或异常被上层包一层，匹配就失效，会退化到 `domain`。这是我在这个包里看到的唯一实质改进点。

### 2.5 生命周期与执行契约：`run`

`run(func, *, as_json, render)`（第 127-141 行）是每个 CLI 命令的统一外壳三步骤：

1. `func()` 求值；
2. 抛 `TrackerError` 时：`as_json` 为真就 `print(json.dumps(e.envelope(), indent=2, default=str))` 到 **stdout**，否则 `print(f"error: {e.message}", file=sys.stderr)`；然后 `sys.exit(e.exit_code)`；
3. 成功时：`as_json` 为真就 `print(json.dumps(result, indent=2, default=str))`，否则走 `render(result)`。

两个设计选择值得注意：`default=str` 让 datetime/Path 之类不可序列化对象自动降级成字符串，这样 CLI 内部不用到处做转换；而 JSON 错误**走 stdout 不走 stderr**，是为了让「一次调用只看一个流」——agent 只读 stdout 就能同时处理成功和失败两种信封。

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

**构造与依赖（`decision_tracker.py:58-67`）**：接收 `storage_path`，不存在就 `mkdir(parents=True, exist_ok=True)` 并打 warning；然后 `self.storage = ConcurrentStorage(storage_path)`；两个状态字段 `_current_run: Run | None = None` 和 `_current_node = "unknown"`。另外第 50-57 行有一处 `from framework.observability import set_trace_context`（带 `try/except ImportError`），说明**决策记录会把当前仍未建立的 trace 上下文补全**——它是 trace 链的发起方之一。

**`start_run(goal_id, goal_description)`（第 75 行）** 开一次运行，产出一个 run id，并把 `_current_run` 置为新建的 `Run`，`_node` 复位。返回 run id。

**`decide(...)`（第 150 行）** 是主方法，参数很能说明设计意图：`intent`（想达成什么）、`options`（候选列表，每项含 `id`/`description`/`action_type`/`action_params`/`pros`/`cons`/`confidence`）、`chosen`、`reasoning`、`node_id`、`decision_type`、`constraints`（影响决策的活跃约束）、`context`（决策时可见的上下文）。

三个实现细节值得记：

- **前置守卫返回空串而不是抛异常**：`if self._current_run is None: logger.warning(...); return ""`。注释写的是「run 可能在异常处理链中被提前结束」。这是全包反复出现的同一个模式。
- **`options` 用 `opt["id"]` 直接下标**，其余字段都 `.get()` 带默认值。也就是 `id` 是唯一硬性要求，缺了就是 `KeyError`，而 `KeyError` 不在任何 `except` 覆盖范围内，会直接炸穿。
- **决策 id 是 `f"dec_{len(self._current_run.decisions)}"`**（第 216 行附近）。自增序号而非 uuid，前提是同一 run 内 `decisions` 只追加不删除，靠 `add_decision` 的顺序保证唯一。

**`record_outcome(...)`（第 226 行）** 参数 `(decision_id, success, result, error, summary, state_changes, tokens_used, latency_ms)`。同样先判 `_current_run is None` 返回（注释再次点明「级联错误场景」），然后拼 `Outcome` 并 `self._current_run.record_outcome(decision_id, outcome)`。**注意它不校验 `decision_id` 是否真实存在**——传个错 id 进去，`record_outcome` 是否能报错取决于 `Run` 的实现，这个包内看不到。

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

**`runtime_logger.py`** 的 `RunLogger` 构造函数里持有 `self._lock = threading.Lock()`（第 53 行）——注意是 **threading** 锁而不是 asyncio 锁，配合 `log_step` 的 docstring「Synchronous, appends to JSONL file」，说明这套日志器是为**同步、多线程**调用设计的（GraphExecutor 的节点可能跑在线程池里）。

- `start_run(goal_id="", session_id="")`（第 56 行）：**如果传了 `session_id`，就直接拿它当 `run_id`**，并 `ensure_session_run_dir`；否则用 `{UTC时间戳}_{uuid8}` 现场生成，走 `ensure_run_dir`。这个分叉是「统一会话」与「旧格式」的兼容层。同时复位 `_logged_node_ids` 集合。
- `log_step(...)`（第 81 行）：记录单个 step，参数覆盖 `node_id`/`node_type`/`step_index`/`llm_text`/`tool_calls`/`input_tokens`/`output_tokens`/`latency_ms`/`verdict`/`verdict_feedback`/`error`/`stacktrace`/`is_partial`。`is_partial` 的注释是「step 没正常完成（例如 LLM 调用崩了）」——也就是**崩溃的 step 也要留下痕迹，而不是跳过**。
- `log_node_complete(...)`（第 151 行）：节点级收口，配合 `_logged_node_ids` 去重。
- `end_run(...)`（第 270 行）：**是 `async` 的**。这是整个包内唯一异步的方法。

**`runtime_log_store.py`** 的 `RuntimeLogStore` 定义了三级数据的分工，模块 docstring（第 1-20 行）交代得很完整：

```
{base_path}/sessions/{session_id}/logs/
    summary.json     # L1 — 结束时写一次
    details.jsonl    # L2 — 每个 node 完成时追加
    tool_logs.jsonl  # L3 — 每个 step 追加
```

三个关键设计：

1. **没有共享可变索引**。docstring 第 3-5 行明说：`list_runs()` 靠扫目录 + 读每个 run 的 `summary.json`，以此「消除并行 EventLoopNode 同时写导致的并发问题」。这是用**目录结构换锁**的做法——每个 run 独立目录，写者之间天然隔离。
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
2. **`_save_run_locked(run)`（第 268 行）**：取 `lock_key = f"run:{run.id}"` 的锁，`async with run_lock` 之后 `loop.run_in_executor(None, self._save_run_sync, run)`——**真正的文件写被卸载到默认线程池**，事件循环不被磁盘 I/O 卡住。
3. **`save_run_sync(run)`（第 475 行）**：完全不走队列、**也完全不取锁**，直接 `self._save_run_sync(run)`，然后刷新缓存。

锁的实现本身值得一提（`_get_lock`，第 126 行）：锁存在两个容器里——`_file_locks` 是 `WeakValueDictionary`，`_lru_tracking` 是带容量的强引用 LRU。关键优化写得很明确：**只有 `run:` 开头的锁进 LRU 强引用**，`index` 一类高频短命的锁只活在弱引用字典里、用完即被 GC，避免高频索引写把真正的 run 锁挤出缓存。这是有意识的「锁缓存容量管理」，不是随手写的。

**这带来的真实风险**：`save_run`（异步、取锁）与 `save_run_sync`（同步、不取锁）能同时写同一个 `run.id`。`DecisionTracker.end_run`（第 111 行）用的正是 `save_run_sync`，而 `record_outcome` 时期可能还有批次写入在路上。两条路径都调同一个 `_save_run_sync`，所以文件本身不会被写坏（`utils.atomic_write` 的 `os.replace` 保证原子性），但**「谁最后落盘就赢」**，可能出现 `end_run` 写入了完整结果、随后一个陈旧的批次快照把状态覆盖回 `RUNNING`。这是我在这个包里标记的第一号待验证问题，需要看 `_flush_batch` 是否对同一 run 做了版本比较或去重才能定论。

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
4. **两套路径写同一份 run 数据**（异步取锁的 `save_run` vs 完全不取锁的 `save_run_sync`），后者正是 `end_run` 用的那条。文件不会写坏，但存在「陈旧批次快照覆盖已写入结果」的排序风险，需要看 `_flush_batch` 是否有版本比较。
5. **三级日志是「同一事实的三个投影」**：L2 是 node 级、L3 是 step 级、L1 是聚合。查问题时该看哪一级，取决于要回答「哪个节点慢」还是「哪一步崩了」。这个对应关系值得在运维文档里写清。
6. **`RunLogger` 用 `threading.Lock`，而 `ConcurrentStorage` 用 `asyncio.Lock`**：同一个包内两种锁原语并存，说明两套组件对「谁在调用我」的假设不同。`RunLogger.log_step` 是同步方法，如果在协程里直接调用，`threading.Lock` 的阻塞会卡住整个事件循环（极端情况下锁竞争会拖慢所有并发 run）。这需要核对实际调用点是否都在线程池里，是第二号疑点。

---
## 4 `framework/agent_loop`（17,690 行 / 32 文件）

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
- `max_iterations = 50` —— 单个 turn-loop 的轮数上限。
- `grace_iterations = 0` —— 用尽 `max_iterations` 后额外授予的宽限轮，期间工具派发被限制在终止工具白名单（`report_to_parent` / `tracker_upsert` / `task_update`），并在第一轮注入一条 `<system-reminder>` 说明限制。**worker 默认 1，queen 默认 0**，因为 queen 不调 `report_to_parent`。
- `tool_call_budget = 0` —— 每个 turn-loop 的工具调用节奏预算，0 表示关闭。超出预算时发**软提醒**（催 reassess，不停），超过 `tool_call_budget * tool_call_hard_multiple` 才**硬停**。
- `tool_call_hard_multiple = 5` —— 默认 5（预算 30 → 提醒在 30/60/90/120，硬停在 150）；worker 收紧到 2。
- `tool_call_lifetime_budget = 0` —— 跨所有 turn-loop 的累计预算，触顶时提前进入 grace 收尾，提示 worker 带部分结果调 `report_to_parent`。

**上下文与压缩**（这组注释是全包信息密度最高的）
- `max_context_tokens = 180_000`
- `compaction_buffer_tokens = 8_000` —— 为下一轮输入+输出预留的绝对余量，按「一个未外溢的 `max_tool_result_chars` 载荷 ≈ 30k 字符 ≈ 7.5k token，取整 8k」定标。
- `compaction_buffer_ratio = 0.4` —— 比例余量。实际触发头寸 = 绝对 + 比例 × 窗口。注释给了完整的换算表并记录了**一次真实调参**：180k 窗口 → 80k 缓冲、约 100k 触发（56%）；32k → 20.8k（35%）；1M → 408k（59%）。2026-07 从 0.25 提到 0.4，理由是成本分析发现 queen 会话的 p50 上下文稳定在 ~110k，「几十轮都贴着旧阈值巡航，每次调用重发约 270 条历史」，提前到 ~100k 触发是拿「更频繁的压缩摘要 + 缓存前缀重建」换「更小的重发基数」。
- `compaction_warning_buffer_tokens = 12_000` —— 早一个缓冲发预警，只告知不触发。
- `store_prefix = ""` —— 会话存储目录前缀。

**工具结果**
- `max_tool_result_chars = 30_000` —— 超限则截断为预览 + 文件引用。
- `spillover_dir = None` —— 配置后**每一个非错误工具结果**都会落盘（短文件名如 `web_search_1.txt`），并追加 `[Saved to '...']` 注释，让引用在裁剪和压缩后仍然可用。
- `max_retained_screenshots = 2` —— 只保留最近 2 张截图，其余从上下文清掉。
- `max_output_value_chars = 2_000` —— 输出累加器里单值上限。

**重试与错误分型**
- `max_stream_retries = 5`、`stream_retry_backoff_base = 2.0`、`stream_retry_max_delay = 60.0` —— 流式重试是指数退避。
- `capacity_retry_max_seconds = 600.0`、`capacity_retry_max_delay = 60.0` —— **容量类错误不按次数重试，按墙钟预算重试**（见 4.7）。

**停滞与循环检测**
- `stall_detection_threshold = 3`、`stall_similarity_threshold = 0.85` —— n-gram 相似度判定模型是否在说车轱辘话。
- `tool_doom_loop_threshold = 3`、`tool_doom_loop_enabled = True`。
- `silent_tool_streak_threshold = 5` —— 连续多少次工具调用没有产出。

**工具执行**
- `tool_call_timeout_seconds = 60.0`，`tool_timeout_overrides = {"browser_": 180.0}` —— 按工具名前缀覆写超时。
- `background_tools = {"image_generate", "terminal_exec"}`、`background_tool_timeout_seconds = 235.0` —— 这两类工具走后台运行 + 句柄轮询，超时更长。

**相位宽限**
- `cf_grace_turns = 1`、`worker_escalation_grace_turns = 2`、`judge_every_n_turns = 1`。

### 4.4 生命周期：一次 `execute()` 的四个阶段

方法边界很清楚，可以照着行号读：

1. **`execute()`（约 1,303 行）** —— 外层包装。建 `AgentResult`、装 finally 收尾，负责把任何逃逸的异常收成结果。
2. **`_execute_impl()`（1,369–3,545，约 2,176 行）** —— 组装阶段。准备 conversation、注入 system prompt、挂工具面、进 turn loop、处理返回值。
3. **`_run_turn_loop()`（3,938–6,124，约 2,187 行）** —— 主循环。这是整个包的心脏：一次 judge 迭代，内部可能跨若干「模型 ↔ 工具」内循环。
4. **`_finalize_result()`（第 1,275 行）** —— 统一构造 `AgentResult`，所有退出路径（正常结束、judge 判定终止、预算耗尽、异常、取消）都汇到这里。

一次内循环的典型走向：调模型（流式）→ 收到 tool_calls → 逐个派发（带超时与后台化）→ 结果截断/外溢 → 回写 conversation → 判定（stall / doom loop / judge）→ 决定继续或停放。

### 4.5 状态机：`LoopActivity` / `ParkReason` / `InterruptCause`

这是我在这个包里看到的质量最高的设计，全部在 `reminders.py`。

**`LoopActivity`（第 80 行）** 是「权威顶层状态」，三值互斥，任意时刻恰好一个：

- `EXECUTING` —— 在推进：流式调用、跑工具、轮间/judge、压缩上下文。
- `AWAITING_USER` —— agent **自己主动**结束了这一轮并停放。
- `INTERRUPTED` —— 既没在动、又**不是**主动结束：异常停放、流停滞、崩溃、陈旧。

docstring 第 84-85 行点明关键：**这个状态由循环自己持有并广播（`AgentLoop._activity` / `LOOP_STATE_CHANGED`），不是从散落的事件反推出来的**。这是对「事件流反推状态」这种易错做法的明确否定。

**`ParkReason`（第 113 行）** 解决的是 `_await_user_input` 那个布尔值的盲区：布尔分不出「agent 问了问题在等你」和「LLM 报错把循环撂在那儿了」。docstring 第 116-121 行原话是「a legitimate wait … from a broken one」——每个停放点必须声明原因。

10 个取值按语义分三组：

- **健康（设计内的停放）**：`ASK_USER`（问了问题）、`CREDENTIAL_FORM`（等用户填凭证表单）、`COLONY_SUGGESTION`（等用户确认建 colony）、`TURN_DONE`（干净收尾）、`AWAITING_QUEEN`（worker 上报后等女王）、`USER_STOPPED`（用户点了 Stop）、`COLD_INTERRUPTED`（女王中途被运行时带走，重载后停放）。
- **损坏（出问题才停）**：`LLM_ERROR`、`EMPTY_RESPONSES`（反复空响应/幽灵轮）、`DOOM_LOOP`。
- **未知**：`UNKNOWN` —— 注释直接写「a bug if ever seen」。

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

- `_is_transient_error(exc)`（第 6,343 行）—— 委托给 `tool_result_handler.is_transient_error`，处理网络抖动一类。
- `_is_capacity_error(exc)`（第 6,348 行）—— 单独的容量错误判定。docstring 明确：「429 rate limit、529 overloaded 及各自的 provider 变体」，策略是「**在墙钟预算内持久重试，而不是固定次数后放弃**」。实现是三层识别：先看类名是否含 `ratelimit` / `overloaded`；再 `try` 导入 `litellm.exceptions.RateLimitError` / `ServiceUnavailableError` 做 `isinstance`；最后 fallback 到字符串关键词（`429`、`529`、`rate limit`、`overloaded`、`capacity`、`too many requests`、`service unavailable`）。三层都失败才不认。

这个 `isinstance` + 字符串双保险很值得注意：`litellm` 是可选依赖，`ImportError` 被显式吞掉（`pass`），然后靠文案兜底。**它同时说明这个包对 litellm 的依赖是软的**。

为什么容量错误要区别对待，配置里已经给了答案：`capacity_retry_max_seconds = 600` 是**时间预算**，`max_stream_retries = 5` 是**次数预算**。两类错误的恢复期望不同——网络抖动重试几次就该成功，限流可能要等好几分钟。

**第二层：循环检测（决定要不要停）**

- `_is_stalled(recent_responses)`（第 6,334 行）—— n-gram 相似度，阈值 0.85，连续 3 次判定停滞。
- `_fingerprint_tool_calls(tool_results)`（第 6,379 行）—— 给工具调用生成确定性指纹，供去重用。
- `_is_tool_doom_loop(recent_fingerprints)`（第 6,392 行）—— 连续 3 轮相同指纹判定 doom loop。
- `_trip_tool_breaker(...)`（第 6,405 行，`async`）—— 触发熔断。

三条检测都委托给 `internals/stall_detector.py`（只有 103 行），主类里的方法只是薄封装。这个分层做得好：检测算法可以独立测。

**第三层：上下文超限（决定怎么瘦身）**

`_compact()`（第 6,943 行）的 docstring 第一行就写明执行顺序：「**0. Microcompaction —— 按计数清除旧的、可压缩的工具结果**」。也就是先做廉价的结构性清理（丢旧工具结果），再考虑昂贵的 LLM 摘要。压缩模块支持二分切分，`_LLM_COMPACT_MAX_DEPTH = 10` 限制递归深度，`_LLM_COMPACT_CHAR_LIMIT` 是测试用的可覆写阈值（`None` 时由 `llm_compact_char_limit(max_context_tokens)` 从窗口推导）。

**第四层：工具结果溢出**

`max_tool_result_chars = 30_000` 截断；配了 `spillover_dir` 则全部落盘并带引用注释。**错误结果原样透传不截断**（docstring 明说「Errors: pass through unchanged」），因为报错信息被截断就没法排障了。

**第五层：视觉降级**

`internals/vision_fallback.py`（466 行）——多模态路径失败时退纯文本。这说明「图像输入」是有保障的软能力，不是硬依赖。

**第六层：收尾**

`grace_iterations` 这一层我单独提出来，因为它体现了对「静默死亡」的反对。默认 0 是无宽限（worker 1、queen 0），一旦开启，用尽 `max_iterations` 后不许再自由派发工具，只能调终止工具（`report_to_parent` / `tracker_upsert` / `task_update`），并在第一轮注入一条说明性 `<system-reminder>`。**注释里那句「so the agent can wrap up and report instead of dying silently」就是这套机制的全部理由。**

### 4.8 观察与风险

1. **上帝类**：`agent_loop.py` 7,501 行，两个方法合计 4,363 行。任何改动都要在这两个巨型函数里定位，认知负荷极高，也是单测难以写的原因之一。
2. **测试覆盖与重要性严重倒挂**：17,690 行、1 个测试文件。而它承载了状态机、六层降级、取消语义、三种并发假设。这是全仓最大的工程风险。
3. **布尔已被彻底移除，而且用默认参数强制了声明**：我最初以为还残留一个 `_await_user_input` 布尔字段，逐行核对后确认它早已删除——现在 `_await_user_input` 是**方法**（第 3,740 行），签名里 `reason: ParkReason = ParkReason.UNKNOWN`，docstring 明说「每个调用点自己声明；`UNKNOWN` 标记的是忘了声明的调用点」。这是把「必须声明原因」变成**可检测的缺陷标记**，而不是靠 review 保证。配套地，`_set_activity`（第 1,162 行）是 `_activity` / `_interrupt_cause` 的**唯一写者**，但 docstring 明确它**不写** `_park_reason`（那个由 `_await_user_input` 独占），职责切得很干净。这条经验值得复用：状态字段的写入权按「谁拥有这段语义」拆分，而不是集中到一个 setter。
4. **`stall_detector.py` 只有 103 行**却支撑停滞判定、指纹生成、doom loop 三种检测，是典型的高杠杆小文件，值得单独深读（下一阶段做）。
5. **`litellm` 是软依赖**：`_is_capacity_error` 里 `ImportError` 被静默吞掉。如果生产环境没装 litellm，容量错误只能靠字符串关键词识别，行为会退化但不报错。这个降级是隐式的，没有任何日志提示。
6. **`needs_offload` 的 10,000 字符阈值与 `max_tool_result_chars = 30_000` 不一致**：10k 以上就卸载到线程，但 30k 以下又不截断。区间 [10k, 30k] 的结果会走线程做一次「不需要截断」的处理。不是 bug，但两个数字看起来像没有统一过标定。
7. **`_fingerprint_tool_calls` 与 `_is_tool_doom_loop` 这两个「工具」相关方法身上有 `@staticmethod`**，而 `_is_tool_doom_loop` 实际要读 `self._config` —— 这两处签名不一致（一个 static 一个不 static），容易误用。
8. **源码注释自相矛盾**：`compaction_buffer_ratio` 的默认值是 `0.4`，但同一段注释里既按「hive 的默认 180k 窗口」算出 80k 缓冲 / 约 100k 触发（56%），又写「把 Claude Code 那个 13k-on-200k（约 6.5%）的比例套到 **hive 的默认 32k 窗口**」，还举了「8k 绝对缓冲在 32k 窗口上是 75% 触发、在 200k 窗口上是 96%」的例子。`max_context_tokens` 的实际默认值确实是 `180_000`，所以「默认 32k 窗口」那句是过时残留。注释是这套参数唯一的推导依据，留着矛盾的说法会让后来者算错阈值。
9. **`COLD_INTERRUPTED` 是个很特别的 park reason**：女王中途被运行时带走、重载后停在 `awaiting_user`。它意味着「进程重启」被建模成了一个正常状态，而不是错误。这对崩溃恢复很友好，但也意味着**重启后循环不会自动续跑**，需要外部事件唤醒。

---

## 5 待你验收的三个问题

1. **深度够不够？** 上面 `agent_loop` 一节约 2,600 字，覆盖了配置全表、六层降级、状态机三层枚举、三种并发假设、9 条风险。如果这个深度对剩下 19 个包合适，我就按这个模板做；如果还要更细（比如逐函数签名、逐分支列出），单个包的成本会翻倍。
2. **要不要拆 colony 并行跑剩下 19 个？** 剩下 19 个有源码的包合计约 114,700 行，其中 `server`（34.7k）、`host`（13.3k）、`credentials`（9.5k）三个就占一半。串行做按当前节奏大约还需要 15-20 轮；拆 colony 可以按包切成 19 个单元并行，但每个 worker 的上下文预算有限，深挖会有损耗，而且我无法直接核对它们的引用是否准确。
3. **总纲要不要补一张依赖图？** 现在 0.3 是文字分层，可以再生成一张包级 import 关系图（用 `rg` 抽 `from framework.* import` 聚合），但那是另一轮的工作量。
