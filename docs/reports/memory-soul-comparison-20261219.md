# FreeHand 与 go_hive 的 memory / soul 层对比

日期为 2026-12-19。目标是区分会话历史、跨会话记忆、固定身份和可演化自我笔记，判断 go_hive 集成 FreeHand 时哪些能力保留在宿主层。

## 结论

FreeHand 内置的是会话历史与文件式指令入口，没有发现与 go_hive 同等的长期 memory / soul 生命周期。它可以通过 bash、skills 和外部 MCP 读写记忆文件，但这是扩展能力，不是内置的自动提炼、召回、审阅和版本治理。

go_hive 已将这些职责分层：conversation 保存当前执行历史，memory 保存可跨会话使用的事实和经验，queen profile 定义基础身份，soul 保存从经历形成的自我笔记。固定身份在冲突时优先于 soul。

因此，接入 FreeHand 不应替换 go_hive 的 memory / soul。更合理的是保持宿主治理，向执行器传递当前任务所需的身份与记忆，并明确哪些输出可以成为新的记忆候选。

## 四层概念

| 层 | 回答的问题 | FreeHand | go_hive |
|---|---|---|---|
| 当前上下文 | 我们刚做了什么，接下来做什么 | transcript、滚动摘要、归档 | conversation、compaction、事件与结果引用 |
| 长期 memory | 用户偏好、环境、反馈、长期事实是什么 | AGENTS.md、skills 或模型自行维护文件；没有同等内置闭环 | 分 scope 的 Markdown 笔记、来源、反思、索引和召回 |
| 固定 identity | 我是谁，承担什么职责 | 系统提示与用户/项目指令 | queen profile / identity |
| 演化 soul | 经历让我形成什么看法、关系和承诺 | 未发现对应独立子系统 | 版本化分区、自我笔记、编辑提案、审阅、probe、历史与回滚 |

“摘要”不能代替“长期记忆”，“人格描述”也不能代替 soul 的演化治理。

## FreeHand 的实际机制

### 指令文件在首轮进入会话

context_block 加入环境、`FREEHAND_HOME/AGENTS.md`、项目根到 cwd 的 AGENTS.md 或 CLAUDE.md、skills 索引，以及 MCP 服务名。项目未获信任时，不加载其指令和技能。

Web Controller 在 fresh session 的首条用户消息前拼入这个 context；它不是每轮从长期记忆数据库重新检索。恢复已有会话也不能等同于重新生成所有初始指令。

来源：[context_block](/Users/mac/FreeHand/src/freehand/session.py:1060)、[用户指令](/Users/mac/FreeHand/src/freehand/session.py:1000)、[首轮注入](/Users/mac/FreeHand/src/freehand/control.py:685)。

### Skills 是按需知识入口，不是自动经验沉淀

搜索目录包括用户 skills，以及受信任项目的 `.agents/skills` 和 `.freehand/skills`。相同名称由后面的项目级定义覆盖前面的用户级定义。context 先给名称、说明和路径，由模型决定读取正文。

`disable-model-invocation` 控制是否出现在模型初始技能目录中，但技能仍可保留在用户斜杠菜单。`/init` 是让模型编写 AGENTS.md 的预设提示，不是定时反思或身份学习器。

来源：[skills](/Users/mac/FreeHand/src/freehand/session.py:1028)、[斜杠命令](/Users/mac/FreeHand/src/freehand/usercommands.py:1)。

### 没有发现同等的长期记忆控制面

在当前 Python 源码中，没有发现独立 soul schema、跨会话笔记调度器、memory-to-soul 提案、前后对照 probe 或对应版本决策协议。会话与文件能保存信息，不代表已有这些生命周期。

Copilot 适配还显式关闭 SDK memory、cross-session store 和 embedding retrieval，避免 SDK 在 FreeHand 的上下文之外再引入一套隐式记忆。

来源：[Copilot options](/Users/mac/FreeHand/src/freehand/copilot_bridge.py:169)。

这不限制模型通过 shell 写 MEMORY.md，或通过外部 MCP 使用记忆服务。只是这些内容何时更新、如何去重、谁能覆盖、何时遗忘，需要扩展者另行设计。

## go_hive memory 的实际闭环

### 数据、作用域与写入归属

memory 是 Markdown 文件加 frontmatter。除了 name、type、description，还包含 author、learned、confirmed 等来源和日期字段。类型包含 profile、preference、environment、feedback。

目录函数提供 global、colony、queen 三种 scope。已核查的普通聊天运行时实际连接 global 与当前 queen，不能据此声称每个 worker 默认都有独立长期记忆。每 scope 的接口限制为最多 200 个文件、单文件 4096 字节。

来源：[数据与目录](/Users/mac/workspace/go_hive/go-hive/internal/memory/memory.go:12)、[聊天接线](/Users/mac/workspace/go_hive/go-hive/internal/server/chat_memory_wiring.go:290)。

memory 写入接口保护 owner 写入的文件，reflection/queen 不能直接改写或退休这些笔记。写入有进程级 mutex、单文件原子替换与 before/after 日志。这是接口层治理，不应表述为 shell 无法绕过的文件系统权限边界，也不是笔记和日志的跨文件事务。

来源：[来源与写入保护](/Users/mac/workspace/go_hive/go-hive/internal/memory/memory_log.go:197)、[写入与日志](/Users/mac/workspace/go_hive/go-hive/internal/memory/memory_log.go:298)。

### 反思把经历变为跨会话笔记

反思模型通过 list/read/write/delete memory tools 提炼长期有效的信息。默认调度每六次 queen turn_done / ask_user 做短反思，每四次反思再做长反思，compaction 事件触发长反思，shutdown 可安排最后一次短反思。

这些是调度条件，不意味着每次都会产生新笔记。需要 home/scope、session 调度配置和可用的 memory LLM；模型不可用、没有可沉淀内容或已有任务运行时，结果不同。默认 memory model 使用 worker 槽，缺少时可回退会话模型。

来源：[反思工具](/Users/mac/workspace/go_hive/go-hive/internal/memory/reflection.go:254)、[调度](/Users/mac/workspace/go_hive/go-hive/internal/memory/reflection.go:955)、[模型选择](/Users/mac/workspace/go_hive/go-hive/internal/server/chat_memory_llm.go:76)。

### 默认召回不是向量 RAG

| 模式 | 行为 |
|---|---|
| index，默认 | 注入笔记名称、类型、说明和路径，让 queen 自主读正文 |
| wait | 用 LLM 为当前消息选笔记，主回答等待，默认最多等待 10 秒 |
| background | 主回答开始后再完成选择并注入 |

LLM 选择器接收 query 与文件 manifest，默认最多选五个笔记，并有 pinned/profile fallback。另有 regex 跨会话历史搜索与可重建的 turn 索引。这些实现不是默认 embedding 语义检索。

压缩后，wait reminder 会重置去重状态，使后续用户消息可以重新注入相同的召回结果，不会立即用空 query 强行重跑。

来源：[召回模式与默认值](/Users/mac/workspace/go_hive/go-hive/internal/memory/recall_config.go:14)、[选择器](/Users/mac/workspace/go_hive/go-hive/internal/memory/recall.go:29)、[reminder 接线](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/memory_reminders.go:84)、[历史搜索](/Users/mac/workspace/go_hive/go-hive/internal/memory/search.go:1)。

这一点与 FreeHand 的按需读取理念相近。go_hive 增加的是跨会话生命周期和治理，不必为了“更像 memory 系统”再引入向量库。

## go_hive soul 的实际闭环

### Soul 是可演化笔记，固定身份仍优先

Soul 保存 Version、UpdatedAt 和 Sections，条目保存 Text 与 Date。默认分区为 now、people、threads、views、changes，分别描述当前关注、关系、承诺、看法和变化。now 默认有 14 天时效配置。

基础 identity 与 soul 的默认优先级明确为 identity 优先。原生聊天的静态 prompt 顺序为 identity、soul、base prompt。Soul 更新在后续 prompt 更新边界生效，而不是改写模型权重。

来源：[Soul 数据](/Users/mac/workspace/go_hive/go-hive/internal/soul/soul.go:10)、[分区与优先级](/Users/mac/workspace/go_hive/go-hive/internal/soul/config.go:38)、[prompt 注入](/Users/mac/workspace/go_hive/go-hive/internal/server/chat_runtime_colony.go:177)。

### 不配置就不启用，配置后默认 review

必须存在 `soul.queens[queenID]` 配置，且没有 disabled。缺少配置时不注入、不沉淀。配置后的默认模式是 review，默认每日四点调度，每次最多五个编辑，bootstrap 最多三十个。

因此不能把“代码包含 soul”写成“所有 queen 默认每天自动改变人格”。

来源：[启用条件与默认值](/Users/mac/workspace/go_hive/go-hive/internal/soul/config.go:154)、[daily runner](/Users/mac/workspace/go_hive/go-hive/internal/cli/loader_soul_daily.go:24)。

### 经历到自我笔记有两条路径

```mermaid
flowchart TD
  Events[会话经历] --> Reflect[Soul Reflect]
  Events --> MemoryReflect[Memory 反思]
  MemoryReflect --> Notes[Queen 长期笔记]
  Notes --> Sediment[Soul Sediment]
  Reflect --> Proposal[编辑提案及证据]
  Sediment --> Decision{配置模式}
  Decision -->|review| Proposal
  Proposal --> Probe[可选 before / after probe]
  Proposal --> Review[接受全部、部分或驳回]
  Review --> Version[新 Soul 版本]
  Decision -->|auto 沉淀| Version
  Reflect -->|auto 且非 bootstrap| Version
  Version --> Prompt[Identity 之后的 Soul prompt]
```

Reflect 从所选会话生成编辑提案，保存 BaseVersion、Sources、Evidence、Edits 与 Status。Review 模式等待用户决定接受哪些编辑。Auto 模式的普通反思可自动接受；bootstrap 即使 auto 也仍需审阅。

Sediment 从当前 queen memory scope 的持久结论沉淀，不是直接把所有 global memory 当成 queen 自我认识。Review 生成提案，auto 可以直接版本写入；已有 pending proposal 可阻塞后续沉淀。

来源：[Reflect 决策](/Users/mac/workspace/go_hive/go-hive/internal/soul/reflection.go:1140)、[Memory 到 Soul](/Users/mac/workspace/go_hive/go-hive/internal/server/chat_memory_wiring.go:247)、[Sediment](/Users/mac/workspace/go_hive/go-hive/internal/soul/sediment.go:299)。

Probe 用同一问题分别测试提案前后 prompt，并可附相关 memory，结果写回提案。它提供对照材料，不应当作提案必然正确的证明。

来源：[Probe](/Users/mac/workspace/go_hive/go-hive/internal/soul/probes.go:197)。

### 版本治理存在，但不是完整事务或严格 CAS

Soul 保存历史版本、当前文件与日志，回滚产生新版本。Decide 支持接受指定编辑和驳回。

但 BaseVersion 字段存在，不等于每次接受都采用严格版本 compare-and-swap。当前决定过程主要依靠编辑的旧文本匹配识别失效。历史、当前文件、日志也是分次写入，不能声称整个版本提交具有跨文件事务回滚。

来源：[保存与回滚](/Users/mac/workspace/go_hive/go-hive/internal/soul/store.go:161)、[Decide](/Users/mac/workspace/go_hive/go-hive/internal/soul/store.go:325)。

## FreeHand 接入后，哪些能力不会自动继承

已核查的 go_hive ACP runner 用 `identityNote(queen) + batchPrompt(batch)` 构造 session/prompt。identityNote 附加配置中的 queen.SystemPrompt，但这条 runner 路径没有直接调用原生 memory reminder 或 soul.PromptFor。

所以，“go_hive 原生 queen 有 memory/soul”和“外部 FreeHand ACP 会话已接收同样内容”是两个不同事实。若上游已经把这些内容填入 SystemPrompt、信件或通过 MCP 暴露，外部 agent 才能使用；不能默认继承原生 AgentLoop 的所有 hook。

来源：[ACP prompt](/Users/mac/workspace/go_hive/go-hive/internal/acp/runner.go:260)、[identityNote](/Users/mac/workspace/go_hive/go-hive/internal/acp/runner.go:635)。

建议宿主明确构造三种输入：

1. **稳定身份**。固定角色与已接受 soul，带版本或来源说明。
2. **任务相关记忆**。限定 scope 的少量笔记或索引，避免全局、其他 queen 和临时猜测混入。
3. **任务执行结果**。产物和证据返回宿主，先成为记忆候选，再进入反思或 soul 提案。

不建议让 FreeHand 与原生 queen 同时直接改共享 memory 或 soul 文件。FreeHand 可以负责观察和提出候选，go_hive 保持写入归属、owner 保护、审阅与版本决策。

## 取舍建议

| 目标 | 更合适的选择 |
|---|---|
| 单人编码助手，偏好少量静态规则 | FreeHand 的 AGENTS.md 与 skills 足够直接 |
| 多角色需要跨会话记住不同用户事实 | 保留 go_hive 的 scope、来源与召回 |
| 需要角色长期演化但可审阅 | 保留 soul proposal、probe、版本与回滚 |
| 降低注入成本 | 借鉴按需索引，不把所有长期笔记全文放进每轮 prompt |
| 降低记忆污染 | 区分事实、身份与演化笔记，候选先审阅，不把摘要自动升级为长期事实 |

## 验证范围

本次实跑均为离线测试，没有读取用户实际 memory / soul 数据或请求真实模型。

```text
FreeHand:
.venv/bin/python -m pytest -q tests/test_trust.py tests/test_skill_disable_model_invocation.py
17 passed

go_hive memory:
go test ./internal/memory -run 'Recall|Reflection|Memory|Notes' -count=1
通过

go_hive soul:
go test ./internal/soul -count=1
通过

go_hive server 接线:
go test ./internal/server -run 'TestChatRuntime(SoulRidesSystemPrompt|EmptySoulAddsNothing|PicksUpSoulConfigAtNextTurnBoundary|InjectsPastConversationExcerpts)$' -count=1
通过
```

另检查了原生聊天 memory 召回和 soul prompt 的 server 接线测试。源码核查不等于证明外部 ACP 已继承全部能力，相关边界见上节。

采用 **Prove It Works** 原则，分别核查模块、实际接线、默认启用条件与离线行为。采用 **Guard the Context Window** 原则，分开调研 memory 和 soul 后合并。
