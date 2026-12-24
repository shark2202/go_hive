# FreeHand 与 go_hive 上下文压缩算法对比

日期为 2026-12-19。本报告比较 `/Users/mac/FreeHand` 的 Python runtime 与当前 go_hive 本地实现，侧重正常调用路径，而非仅列出可选接口。没有修改算法。

## 核心判断

FreeHand 采用“模型主动管理历史，窗口边缘使用滚动摘要”的策略。go_hive 采用“主动分层回收，先可恢复裁剪，再调用 LLM 摘要”的策略。

两者都不是无损压缩。最需要区分的是可从文件恢复的工具正文移除，以及只能依靠摘要延续的语义压缩。

| 项目 | FreeHand | go_hive |
|---|---|---|
| 默认态度 | 常规自动摘要关闭，模型可自行编辑 transcript | 正常循环主动检查并维护上下文 |
| 默认触发 | 已知窗口时超过 `W − 16384`；未知窗口时依赖 API 溢出兜底 | 正常默认 LoopConfig 为 `max(0, W − 8000 − 0.4W)` |
| 免费回收 | 模型自行编辑历史，不存在与 go_hive 相同的多级工具回收流水线 | 旧截图清理、超大用户消息截断、工具结果 microcompact 和 prune |
| 原文尾部 | 至少约 20000 estimated tokens，再沿合法边界扩大 | 普通主路径默认最近 2 条消息，另保留 client 原文 |
| 摘要结构 | 旧摘要与新增历史滚动更新，必要时另摘要当前任务前半段 | 全历史格式化摘要；过长则按消息数递归二分，左右并行，结果拼接 |
| 大输入处理 | 没有通用递归切块；摘要请求放不下时可失败并保留历史 | 输入超限或摘要 API 报 context-too-large 时递归拆分 |
| 验收 | 摘要必须完成、无工具调用、无拒绝，且估算后确实更短 | 错误与空摘要被拒绝；非空摘要写入后再检查总预算 |
| 原历史 | 摘要替换前保存完整 archive，另有 last-good 恢复机制 | Compact 对 conversation store 删除旧 parts，再写保留原文和摘要 |
| 防反复失败 | 溢出恢复每次连续失败链只压缩重试一次 | 连续 LLM 失败 3 次熔断；免费回收继续执行 |

## 触发条件不能只看 0.8 常量

定义 W 为上下文窗口，T 为当前 token 计数或估算。

FreeHand 的配置解析为：

```text
普通自动摘要关闭：
  若 W 已知，limit = max(1, W − reserve_tokens)
  若 W 未知，不主动按窗口触发

自动摘要开启：
  limit = min(threshold_tokens, max(1, W − reserve_tokens))
  未配置 threshold_tokens 时使用窗口减 reserve
  W 未知时只使用显式 threshold_tokens

T > limit 时尝试摘要
API 报上下文溢出时，绕过阈值尝试一次强制摘要
```

默认 reserve_tokens 为 16384，keep_recent_tokens 为 20000，context_window 在 runtime 默认配置中为 None。因此不能无条件声称 FreeHand 总会在某个窗口比例提前压缩。

来源：[FreeHand threshold](/Users/mac/FreeHand/src/freehand/runtime/compaction.py:98)、[调用门禁](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1435)、[runtime 配置](/Users/mac/FreeHand/src/freehand/runtime/agent.py:222)。

go_hive 的正常默认 LoopConfig 为：

```text
fixed_buffer = 8000
ratio_buffer = 0.4
limit = max(0, W − fixed_buffer − ratio_buffer × W)
T >= limit 时进入回收流水线
```

只有没有启用混合 buffer 的 Conversation 才使用 `T >= 0.8W`。正常循环会把 live loop 配置重新应用到 conversation，恢复旧会话也不会简单沿用旧窗口设置。

来源：[默认配置](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/loop_config.go:206)、[应用配置](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/context_limits.go:14)、[NeedsCompaction](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/conversation.go:729)。

**配置计算示例，不是性能测量。** 假设双方都已知 W=180000，且无其他覆盖：

| 条件 | 数值 |
|---|---:|
| FreeHand 默认窗口边缘摘要阈值 | 163616，约 90.9% |
| go_hive 正常默认回收阈值 | 100000，约 55.6% |
| go_hive 工具批次内 prune 阈值 | 108000，即 60% |
| go_hive legacy 0.8 回收阈值 | 144000，仅适用未启用混合 buffer 的路径 |

这些阈值说明 go_hive 更早进入回收，但不意味着它每次都会调用摘要模型。免费回收足够时会立即结束。

## FreeHand 的滚动摘要算法

### 按 token 尾部与工具闭合边界切分

prepare 从后往前累计估算 token，找到最近约 20000 tokens 的起点，再选择不晚于该起点的合法切分边界。边界不能拆开工具调用与返回，也不能拆开 Responses 中同一 assistant 输出的 reasoning、文本和调用组。如果仍有未闭合工具调用，则本次不压缩。

这不是“保留最近 N 条”。一轮很长时会保留完整合法分组，因此实际保留量可以大于 20000。

若开头已有压缩摘要，它被抽出作为 previous summary。若切分落在同一用户任务中间，还会把任务早期消息单独摘要，帮助保留尾部理解当前任务。

来源：[prepare](/Users/mac/FreeHand/src/freehand/runtime/compaction.py:175)。

### 摘要通常是一到两个顺序请求

```text
previous_summary + 较早历史 -> 新滚动摘要
若当前任务被切开：当前任务前半段 -> 任务前缀摘要
replacement = [摘要消息] + [原生格式的最近历史]
```

摘要请求不带工具，不继续主任务。消息格式转换只用于摘要输入，保留的最近消息不会转换后再转回来。历史 reasoning 不进入摘要文本；单条工具结果进入摘要前最多保留前 2000 个字符。

摘要输出上限来自 max_output_tokens，未设置时使用 16384；窗口已知时，再扣除摘要请求输入估计和 1024 tokens 余量。剩余输出预算不足 256 时放弃。

来源：[serialize](/Users/mac/FreeHand/src/freehand/runtime/compaction.py:210)、[摘要执行](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1455)。

### 校验后才提交新历史

摘要必须是 completed、非空、没有工具调用和 refusal。替换后估算长度必须严格小于原历史。摘要过程中如果 transcript 被外部编辑，以编辑后的历史为准，旧摘要不落地。

通过后先归档原 items，再写入替换结果。摘要成本计入预算，必要时会使后续主请求因预算耗尽而停止。API 溢出触发的摘要恢复有界，不能连续无限压缩重试。

来源：[结果校验与 archive](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1480)、[溢出恢复](/Users/mac/FreeHand/src/freehand/runtime/agent.py:1857)。

## go_hive 的分层回收算法

### 工具批次后的维护

每批工具执行后，默认仅保留最新两张截图的图像内容，旧消息文字仍保留。占用达到窗口的 60% 后，尝试裁剪可从 spillover 恢复的旧工具结果。

保护量 P 和最低回收量 M 为：

```text
P = max(2000, W / 12)
M = max(1000, P / 3)
```

错误结果、技能内容、当前 phase 的工具结果、短结果，以及没有可恢复路径的结果不在这一路径里直接裁剪。可回收总量不足 M 时不修改。

来源：[批次维护](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/context_maintenance.go:51)、[PruneOldToolResults](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/conversation.go:787)。

### 超阈值后的 cheapest-first 流水线

```text
截断超大历史用户消息
  -> Microcompact
  -> 若预算恢复则退出
  -> token-budget Prune
  -> 若预算恢复则退出
  -> LLM 摘要
  -> 写入替换历史，再检查预算
```

超过 100000 字节的普通用户历史消息保留头尾各 4000 字节及提示；system reminder 和 skill 消息不走这类截断。该函数没有单独保存被截去的中段，不能称为无损。

Microcompact 使用工具白名单，要求结果成功、非技能、至少 100 字节、有 spillover 路径。最新六个符合条件的结果保留，其他结果被替换为磁盘文件引用。这个“六个”不是所有消息或所有工具调用的六个。

来源：[回收顺序](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction_run.go:98)、[截断与 microcompact](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction.go:92)。

### LLM 递归摘要按消息数二分

摘要输入先格式化：工具结果最多保留前 500 字节；带工具调用的 assistant 文本最多 200 字节，只记录调用名；图像变成文字标记。

若格式化长度超过 `max(20000, 4W/3)`，或者摘要 API 报上下文过长，按消息数量对半切分。左右两半并行递归摘要，默认递归深度上限为 10。

**递归结果直接拼接，没有最后一次全局 reduce。** 因此每个叶子摘要的长度上限，不是拼接后总摘要的长度上限。

普通模式单个摘要请求的输出预算先取 `min(8192, max(1024, W/8))`，再受目标长度约束。顶层还会附加最近最多 30 条工具调用记录，除非摘要已有对应标题。

来源：[输入格式化](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction.go:249)、[LLM 摘要与并行拆分](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/llm_compact.go:26)。

### 默认保留策略要看调用参数

普通主路径调用 `Compact(summary, CompactOptions{})`：

- 默认保留最后两条消息，不是两轮或两万 tokens。
- 如果保留尾部从工具结果开始，会向后移动切分点，避免孤立返回。
- 旧历史中标为 IsClientInput 的用户消息会另行保留。
- 当前主路径未传 MaxVerbatimClient，因此不能声称默认只保留 40 条 client 消息。
- phase-graduated 是可选能力，普通主路径没有启用。启用时才会尝试保留最新两个 phase。
- 输出键对应的保护值可加在摘要前。摘要生成的普通主路径传 AgentSpec，没有传实时 Accumulator。

来源：[普通调用](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction_run.go:126)、[Compact 与 phase 切分](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/conversation.go:924)。

## 两个容易被忽略的算法差异

### Token 估算口径不一致

FreeHand 退回估计时使用约 Unicode 字符数/4，并计入 prompt、工具和 items；图片是固定估算。在常规压缩开启且请求指纹匹配时，可用最近真实 API token 数加新增内容估计。

go_hive 优先使用最近 API 输入 token 数；没有该值时，conversation 路径约为消息文本及字符串工具参数的 UTF-8 字节数/3，加每图 2000。该局部估算不单独加 system prompt 和全工具 schema。

因此同一中文内容、图像或较大的工具目录，在两套实现中可能产生不同估计。不能把“55.6% 对 90.9%”当作完全统一的实际服务端占用率。

来源：[FreeHand estimate/context_tokens](/Users/mac/FreeHand/src/freehand/runtime/compaction.py:116)、[go_hive 估算](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/conversation.go:687)。

### “摘要不足就不改历史”只在 FreeHand 有明确长度验收

FreeHand 在提交前拒绝没有缩短的摘要，并有原历史 archive。

go_hive 当前源码先调用 Compact 写入非空摘要，之后再检查是否仍超预算。若仍超出，只记录警告，没有回滚到压缩前历史。日志中的 “conversation left intact” 不能解释为“旧历史一定保留”。此外，当前 Compact 在 store 中先删除旧 parts 再逐次写入，函数自身没有提供事务回滚。

这两点是源码可见的恢复边界，本次没有额外构造持久层写入失败故障。独立事件日志或其他快照能否完整补回，需要另行验证。

连续摘要调用失败三次会打开熔断，但“得到非空摘要后仍超预算”并不自动等于一次 LLM failure，因此不应假定这种情况必然被三次失败熔断覆盖。

来源：[写入后检查](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/compaction_run.go:126)、[持久化替换](/Users/mac/workspace/go_hive/go-hive/internal/agentloop/conversation.go:996)。

## 对 go_hive 的建议

保留免费回收和可恢复文件引用。优先借鉴 FreeHand 的三个约束，而不是直接将默认阈值调到 90%。

1. 在替换前验证摘要确实缩短，并预估“摘要、保留尾部、client 原文、工具历史、保护值”的最终总预算。
2. 历史替换采用可恢复提交，例如先写新版本再切换引用，保留旧版本。不要仅依赖日志里的“未改变”描述。
3. 将最近尾部从固定消息数量改为可配置 token 预算，同时保护完整工具分组。已有 phase 与 client 保护仍需纳入总预算。

如果输入极长，go_hive 的递归拆分比 FreeHand 的一到两次摘要更能容纳输入；但应给最终拼接摘要增加总预算检查。FreeHand 的工具配对切分与原生尾部保留，则更有利于保持最近执行上下文。

这些是实现取舍，不是性能排名。本次没有测量任务成功率、压缩比、延迟或费用。

## 本次验证

```text
FreeHand 原 Python 模式：
RUST_ANYTHING_MODE=old .venv/bin/python -m pytest -q tests/test_compaction.py
49 passed

FreeHand 当前默认混合模式：
.venv/bin/python -m pytest -q tests/test_compaction.py
49 passed

go_hive：
go test ./internal/agentloop -run 'Compaction|Compact|Prune' -count=1
通过
```

两次 49 项是同一组用例在不同运行模式下的结果，不是 98 个不同测试。均使用离线假模型，没有调用真实模型 API。

采用 **Prove It Works** 原则，区分默认调用路径与可选参数，并用压缩专项测试核对行为。采用 **Guard the Context Window** 原则，分别核查两套算法后合并结论。
