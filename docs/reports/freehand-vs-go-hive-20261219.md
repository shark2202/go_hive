# FreeHand 与 go_hive 深度对比

调研目标是判断 FreeHand 对 go_hive 的价值、接入边界和可借鉴机制。日期为 2026-12-19。

算法专项补充见 [上下文压缩算法对比](context-compaction-comparison-20261219.md)，包含实际默认阈值、伪代码、保留策略与恢复边界。

长期记忆与身份专项见 [memory / soul 层对比](memory-soul-comparison-20261219.md)，包含作用域、反思召回、身份演化及外部 ACP 接入边界。

## 结论

FreeHand 最适合成为 go_hive 管理的独立执行器。go_hive 保留任务分派、蜂群协作、会话归属和产品界面，FreeHand 负责一个工作目录内的模型执行循环。

值得借鉴的是减少每个执行器不必要的上下文、让模型看见执行成本、保持可恢复的会话契约，以及用具体能力测试约束集成。不能从“模型只看到 bash”推导出 go_hive 应删除结构化工具、调度或审批机制。

本地 Rust 版还不能替换 Python ACP 执行器。真实 ACP 初始化、正常 Web 启动和 Anthropic 执行均返回不支持。记录用例全部匹配，只能证明其覆盖的行为。

## 调研口径

- FreeHand 目录为 `/Users/mac/FreeHand`，Git HEAD 为 `f0e2395`，Python 包版本为 `0.1.5`。
- Git 工作区有九个已跟踪 Python 文件的未提交修改，`rust/` 整体未跟踪。本报告分别看待上游 Python 代码、本地 Python/Rust 混合运行和独立 Rust 二进制。
- go_hive 以当前本地工作区为依据，其中包括已提交的 UI 修复和未提交的 MCP Apps 实现。源码存在不等于已部署版本存在。
- 本次读取代码、文档和测试，运行离线验证，没有调用真实模型 API，没有读取用户凭据或既有会话内容，没有修改 FreeHand 源码。
- 已有 [2026-12-10 调研](freehand-research-20261210.html) 和 [提示词分析](freehand-prompt-bilingual-20261211.md)。本报告重点补充当前本地实现、Rust 状态及 go_hive 的取舍。
- 本报告的“已验证”指源码与本次离线检查。“判断”指基于这些事实提出的工程取舍。README 基准成绩没有在本次独立复现。

## 架构与职责边界

```mermaid
flowchart TB
  User[用户] --> Hive[go_hive 任务与蜂群管理]
  Hive --> Native[go_hive 原生 Agent Loop]
  Hive --> ACP[ACP Runner]
  ACP --> Freehand[FreeHand Python ACP]
  Freehand --> Loop[Agent 执行循环]
  CLI[FreeHand CLI / TUI] --> Loop
  Web[FreeHand Web Controller] --> Loop
  Electron[Electron 桌面壳] --> Web
  Loop --> Provider[Responses / Chat / Anthropic / Copilot]
  Loop --> Bash[bash 工具]
  Bash --> Files[文件与本地命令]
  Bash --> MCP[freehand mcp 命令桥]
  Loop <--> Session[transcript / meta / journal / outputs]
```

FreeHand 在模型接口上极简，在人机交互和恢复机制上并不简陋。CLI、Web 和 ACP 共用 Python runtime；Electron 启动或连接本地 Web 服务，并没有另一套 agent。Web 还包含文件、Git、终端、预览、草稿和工作区状态。

依据：[CLI 入口](/Users/mac/FreeHand/src/freehand/cli.py:17)、[Web Controller](/Users/mac/FreeHand/src/freehand/control.py:197)、[Electron 服务启动](/Users/mac/FreeHand/desktop/main.js:94)、[工作台边界](/Users/mac/FreeHand/docs/workbench.md:29)。

| 维度 | FreeHand 当前实现 | 对 go_hive 的含义 |
|---|---|---|
| 核心单位 | 一个可恢复的模型会话，执行工具后继续调用模型 | 适合承接一个明确任务，不能承担蜂群平台的全部职责 |
| 模型工具 | 一个 `bash` 工具，参数含命令、超时和自然语言描述 | 可给部分 worker 采用小工具面，不必全局统一为 bash |
| 协作 | runtime 顺序执行模型返回的工具调用，没有原生模型层子代理调度工具 | 蜂群协作仍由 go_hive 管理 |
| 上下文 | 模型能编辑磁盘 transcript；另有默认关闭、溢出兜底的摘要压缩 | 可研究模型主动裁剪，但要保持会话写入的唯一责任方 |
| 工具发现 | 首轮提供 MCP 服务名，模型通过命令按需查询工具 | go_hive 已有工具搜索与 MCP 目录，应比较实际注入量 |
| 执行记录 | 原生消息、元数据、journal、完整命令输出分别落盘 | 适合提供可恢复的 worker 状态与产物引用 |
| 接入 | ACP 提供文本、思考、工具事件、取消和恢复 | 用 ACP 接入比解析 TUI 或终端文本可靠 |
| 权限 | 命令直接使用进程身份，没有默认沙箱和逐命令审批 | ACP 权限界面不能替代 worker 的执行边界 |
| MCP Apps | 没有 Apps 资源读取与 UI 渲染链路 | Apps 应继续由 go_hive 宿主处理 |
| 部署 | Python 应用完整，本地独立 Rust 应用仍是功能子集 | 当前不能把 Rust 二进制直接改成 ACP runner 命令 |

## 执行循环里真正有价值的设计

### 模型自己管理上下文，但宿主仍负责合法性和恢复

系统提示明确告诉模型，`transcript.json` 可以被编辑，下一轮会采用编辑结果。每轮还提供上下文大小、token、成本和时间。运行时并非无条件相信磁盘内容，它维护 transcript hash、已保存长度与 last-good 副本，编辑后的历史只有被模型 API 接受后才升级为可靠恢复点。

依据：[系统提示](/Users/mac/FreeHand/src/freehand/prompt.md:5)、[保存与 last-good](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1016)。

**对 go_hive 的判断。** 可让 worker提出裁剪请求或维护自己的局部上下文，但不应让多个 queen、worker 与宿主同时直接改一个 transcript。go_hive 的跨角色任务关系和事件记录需要保留，不能跟随模型裁剪一起消失。候选实验应限制在单个 worker 会话，保留裁剪前归档并验证恢复。

### 只有 bash，不等于没有工程约束

工具在配置目录运行 `bash -lc`，输出合并写文件。超时或取消作用于整个进程组，大输出保留头尾和完整输出路径。运行时提供执行前 hook、执行后 hook 与环境过滤接口。

依据：[工具 schema](/Users/mac/FreeHand/src/freehand/runtime/agent.py:282)、[执行与取消](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1540)。

**对 go_hive 的判断。** 可借鉴的是“短结果加完整产物引用”和可中止的进程生命周期。不能认为把结构化工具换成 bash 就自动提高准确率。文件、命令、MCP 与浏览器操作的权限和错误类型会因此集中进 shell，宿主仍需知道实际执行了什么。

### 小系统提示并不等于首轮上下文恒定很小

首条消息还会加入环境、个人和项目 AGENTS.md、skills 目录以及 MCP 服务名。项目不受信任时不加载其指令和技能。Skills 先给名称、说明与路径，由模型按需读取。

依据：[context_block](/Users/mac/FreeHand/src/freehand/session.py:1060)、[skills 搜索与可见性](/Users/mac/FreeHand/src/freehand/session.py:1028)。

**对 go_hive 的判断。** 优化对象应是一次真实调用里注入的所有内容，而不只是 system prompt 的长度。固定规则、角色说明、工具 schema、历史摘要和技能说明需要合并核算。

### “没有自动压缩”不是当前实现事实

FreeHand 有独立摘要模块，默认关闭常规自动压缩，但接近模型窗口或发生溢出时仍有兜底路径。摘要未缩短历史、摘要过程中 transcript 已变化等情况会拒绝替换，旧历史归档保留。

依据：[摘要默认配置](/Users/mac/FreeHand/src/freehand/runtime/compaction.py:13)、[压缩执行](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1435)、[主循环边界处理](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1857)。

go_hive 已有工具结果 microcompaction，并会保留 spillover 文件引用。因此，不能把“引入压缩”和“长结果落盘”列为从零新增的能力。真正值得比较的是何时压缩、保留哪些内容、是否可恢复，以及模型是否知道当前预算。

依据：[go_hive microcompaction](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction.go:130)。

## 与 go_hive 的协议衔接

### Python ACP 是目前最清楚的接入边界

Python ACP 实现协议 v1 的 initialize、session/new、session/load、session/prompt 和 session/cancel。它把文本、思考和工具生命周期映射成 session/update；同会话并发 prompt 会被拒绝，恢复会重放历史。

停止原因也有明确映射，包括 end_turn、cancelled、refusal、max_turn_requests 与 max_tokens。客户端不读 stdout 时有有界队列与等待上限，避免永久阻塞。

依据：[ACP 事件](/Users/mac/FreeHand/src/freehand/acp.py:101)、[完成与取消](/Users/mac/FreeHand/src/freehand/acp.py:147)、[握手与路由](/Users/mac/FreeHand/src/freehand/acp.py:286)、[输出背压](/Users/mac/FreeHand/src/freehand/acp.py:378)。

go_hive 已有针对 FreeHand 的工具输出 content blocks 和 `failed` 状态的测试。因此双方已经存在具体兼容工作，不是仅理论上支持同一协议。

依据：[go_hive FreeHand 输出契约测试](/Users/mac/workspace/go_hive/go-hive/internal/acp/update_test.go:12)。

应继续固定以下集成契约：

1. 初始化读取 capabilities，不能假设所有 ACP 方法都支持。
2. 会话恢复同时验证 session ID 和工作目录。
3. 取消要最终收敛到终态，并验证命令后代不会残留。
4. 输出用 toolCallId 关联，不能只按文本顺序拼接。
5. 保留 stopReason 的差异，避免把预算耗尽、拒绝和正常完成统一显示为成功。
6. 对已输出内容的重试保留提示。FreeHand 明确告知，流式重试可能重复之前的部分文本。

依据：[重试事件](/Users/mac/FreeHand/src/freehand/acp.py:129)。

### MCP 命令桥与 MCP Apps 宿主是两种职责

FreeHand 的模型通过 bash 执行 `freehand mcp tools` 和 `freehand mcp call`。MCP 支持 stdio 与 Streamable HTTP，HTTP 的单次请求响应可以是 JSON 或 SSE；工具列表支持分页。

但 initialize 的客户端 capabilities 为空，主路径是工具发现与调用，没有 MCP Apps 的 ui:// 资源渲染，没有资源订阅业务处理，也没有 subscriptions/listen。不能把 HTTP SSE 传输视为完整事件订阅。

依据：[MCP 设计](/Users/mac/FreeHand/src/freehand/mcp.py:1)、[请求处理](/Users/mac/FreeHand/src/freehand/mcp.py:239)、[工具发现](/Users/mac/FreeHand/src/freehand/mcp.py:270)。

**对 go_hive 的判断。** 把模型执行放在 FreeHand，把 Apps UI 和用户交互放在 go_hive，是更明确的职责分工。若将来需要让 FreeHand worker 的 MCP 调用触发 Apps 展示，应单独定义事件与资源描述符的传递契约，不能假定 ACP 的普通工具文本更新已经携带完整 Apps 语义。

## 本地 Rust 迁移的真实完成度

本地存在两种 Rust 用法。

| 形态 | 本次观察 | 不能据此推导的结论 |
|---|---|---|
| Python 加载 Rust 函数 | `tool_specs.__module__` 实际为 `runtime_rs._native`；`Agent` 和 `Responses` 仍来自 Python | Python 应用已整体变为 Rust |
| 独立 Rust CLI | Responses/Chat 的 headless 工具循环、续会话和模型列表测试通过 | ACP、Web、TUI、所有 Provider 已经完成 |
| 记录回放报告 | 文件记录 340/340 匹配；本次未重跑这整组回放 | 全部产品能力已迁移，或已有完整等价证明 |

依据：[Python bridge](/Users/mac/FreeHand/src/freehand/runtime/agent.py:2023)、[回放报告](/Users/mac/FreeHand/rust/app-cases/replay-report.md:1)、[headless 测试](/Users/mac/FreeHand/rust/app/tests/agent.rs:44)。

本次在临时 FREEHAND_HOME 下对现有 Rust 二进制做了三个无模型请求的入口探针：

| 探针 | 退出码 | 实际结果 |
|---|---:|---|
| acp 输入 initialize JSON-RPC | 2 | 当前 Rust build 不支持 |
| web 指定合法端口启动 | 2 | 当前 Rust build 不支持 |
| --provider anthropic -p test | 2 | 仅支持 openai-responses 和 openai-chat |

这些结果与入口代码一致。ACP 分支只把关闭或持续无数据的 stdin 当成功，真正收到初始化数据就返回不支持；Web 分支只实现无效端口的错误行为。agent.rs 中虽然已有 Anthropic 构造与解析函数，但 run_task 的 Provider 门禁仍拒绝 Anthropic，该代码不能算可用入口。

依据：[Rust ACP](/Users/mac/FreeHand/rust/app/src/units/session.rs:757)、[Rust Web](/Users/mac/FreeHand/rust/app/src/units/session.rs:814)、[Provider 门禁](/Users/mac/FreeHand/rust/app/src/agent.rs:370)。

**对 go_hive 的判断。** 迁移完成门槛应包含真实 ACP 握手、创建会话、工具调用、取消、恢复和错误终态，而不只是 closed-stdin、帮助文本和错误参数的回放。独立 Rust CLI 的存在也不能证明打包器、桌面启动器和 go_hive runner 已改用它。

## 工程与安全边界

FreeHand Web 不是裸露的无认证 HTTP 服务。它只监听 loopback，检查 Host/Origin，使用 Bearer token，并为部分资源和事件流发放受限 ticket。Electron 禁用 renderer Node 集成，启用 contextIsolation 和 sandbox。

依据：[Web 请求边界](/Users/mac/FreeHand/src/freehand/server.py:782)、[监听地址](/Users/mac/FreeHand/src/freehand/server.py:1277)、[Electron renderer 配置](/Users/mac/FreeHand/desktop/main.js:221)。

但模型命令仍以进程用户运行。ACP 没有 requestPermission 执行链路，也不借用客户端文件和终端工具。项目 trust 控制是否加载仓库指令，不限制已启动进程可以访问什么。Unix 会话锁依赖 fcntl，不存在该模块时不提供同等锁定。

依据：[安全模型](/Users/mac/FreeHand/docs/security.md:28)、[ACP 信任边界](/Users/mac/FreeHand/docs/security.md:42)、[会话锁](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1686)。

对 go_hive，执行身份、独立工作目录、凭据范围和会话写入归属，应由平台显式决定。不能依赖 FreeHand 的“本地 Web”或 ACP 的“已连接客户端”来代替这些边界。

## 值得做的实验，以及已有能力

| 建议 | 已有基础 | 最小可验证实验 | 优先级 |
|---|---|---|---|
| 固定 FreeHand worker 的 ACP 契约 | go_hive 已有 ACP runner 和 FreeHand 输出测试 | 假 Provider 驱动完整初始化、执行、取消、恢复及错误终态 | 高 |
| 缩小单个 worker 的初始上下文 | go_hive 已有 search_tools 与 MCP 全目录 | 同一任务、同一模型，只改变实际注入的工具与说明，比较结果与 token | 高 |
| 给模型提供预算反馈 | go_hive 已有逐轮 token 事件 | 核对 worker 实际收到什么预算，再对比有无简明反馈的行为 | 中 |
| 研究模型主动管理局部历史 | go_hive 已有压缩与 spillover | 在独立 worker 上比较主动裁剪与现有策略，保持恢复和审计记录完整 | 中 |
| 将 Rust 替换门槛转为真实流程 | 本地已有回放、模型假服务和单元迁移 | 把 ACP 与 Web 正常入口补入门禁，再谈替换 | 高 |

go_hive 的现有工具搜索依据见 [MatchSearchableTools](/Users/mac/workspace/go_hive/go-hive/internal/tools/tiers.go:43)，现有 token 事件见 [workerEmitter](/Users/mac/workspace/go_hive/go-hive/internal/colony/worker_emitter.go:47)。这些能力需要核实端到端行为，不应重复建设。

还有两个比“照搬极简提示词”更值得追踪的已有边界。

- **预算检查依赖估算输入。** `CostGuardStage` 在没有 `estimated_cost` 时直接继续。因此后续应追踪实际调用是否持续产生估算，而不是因为已有 guard 就认定预算必定生效。本次只确认该分支，没有把它判为已复现故障。[预算检查](/Users/mac/workspace/go_hive/go-hive/internal/pipeline/stage_cost_guard.go:41)
- **多代理的执行上下文所有权。** worker 任务工具已有独立任务存储，但执行器使用进程级上下文，并通过全局 mutex 串行保护。可考虑将这部分上下文绑定到执行实例。它是 go_hive 自身的架构取舍，FreeHand 的单会话 transcript 机制不会自动解决它。本次没有做并发性能测量。[任务工具绑定](/Users/mac/workspace/go_hive/go-hive/internal/colony/worker_task_tools.go:29)

go_hive 的宿主状态还记录 progress、result、metrics、problems、decisions 和 run ID；FreeHand 的可编辑模型历史不能替代这些组织状态。[Session State](/Users/mac/workspace/go_hive/go-hive/internal/session/session.go:58)

不建议直接照搬的选择包括：全局只留 bash、删除多角色协作、允许多方任意编辑共享会话、把默认无审批当作平台权限设计，以及为追求纯 Rust 先移除仍在使用的正常入口。

## 验证结果与边界

本次实跑：

```text
.venv/bin/python -m pyflakes src tests .github/scripts
通过，无输出。

.venv/bin/python -m pytest -q tests/test_compaction.py tests/test_provider_conformance.py
207 passed

.venv/bin/python -m pytest -q tests/test_acp.py tests/test_acp_mcp.py \
  tests/test_mcp_pagination.py tests/test_mcp_sse_completion.py
38 passed

cargo test --manifest-path rust/app/Cargo.toml --offline --locked --test agent --test models
6 passed
```

上述共 251 项，均为针对性离线测试，不代表全仓库测试或跨平台 CI 已通过。当前默认 Python 环境会加载部分本地 Rust 函数，因此这些 Python 测试属于混合工作区结果，不能标成“纯上游 Python 基线”。未运行真实模型评测、GUI 全流程、完整 Rust app replay 或迁移性能基准。

README 的成绩依赖指定模型、基准和运行条件。本地 Harbor 适配器还固定了非流式请求、API-key 认证与计价参数。这些实验设置不能直接外推为 go_hive 生产任务的性能结论。

依据：[Harbor 配置](/Users/mac/FreeHand/src/freehand/integrations/harbor.py:76)、[基准运行说明](/Users/mac/FreeHand/docs/benchmarks.md:1)。

## 本次采用的原则

- **Guard the Context Window**。将运行时、协议和两项目对比分开核查，只合并带定位的结论。
- **Prove It Works**。对 Rust 的实际入口发送请求，区分文件中的“通过”记录、当前可达代码和本次实跑结果。

throughput checkpoint: n/a, read-only investigation
