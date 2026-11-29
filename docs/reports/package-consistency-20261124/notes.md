# 逐包一致性审计 · 主控独立核查笔记（2026-11-24）

> **已被 `report.md` 取代。** 本文是主控在分包代理返回前的独立核查快照；其中 A1-A4 等已确认登记于 `limits-surface.md` / `tool-output-contract.md`，最终结论与完整差异表以 `report.md` 为准。

基线：HEAD `fa2c1475`；Python aden-hive 1.0.15；Go 1.0.27-go.1（upstream 1.0.15）。

## 已独立确认的差异（代码证据）

### N1. 公开 SDK 面缺失（结构性）

- Python `core/hive/__init__.py` 以 50 个延迟导出构成衍生项目公开 API：AgentLoop、LoopConfig、AgentContext、AgentSpec、LLMProvider/Tool/ToolResult、EventBus、ColonyRuntime、Worker、AgentLoader、DecisionTracker、SSEResponse、ChannelHost、TurnContextHost 等。
- Go `go-hive/go.mod` 模块 `github.com/shark2202/go_hive/go-hive` 下只有 `cmd/`、`frontend/`、`internal/`；所有实现位于 `internal/`，外部模块无法 import。
- 影响：`docs/building-on-hive.md` 所述“衍生项目依赖发布包”的路径在 Go 侧不存在；Go 只能作为二进制分发。
- 结论：功能缺口（生态面），非运行行为差异。

### N2. Queen 工具调用预算语义偏差

- Python `core/framework/agents/queen/agent.py:20-27`：`queen_loop_config = { tool_call_budget: 30, tool_call_hard_multiple: 5 }` → 软检查点 30/60/90/120，硬停 >150。
- Python `core/framework/agents/queen/agent.py:29-36`：colony 阶段 `queen_colony_loop_config = { tool_call_budget: 50, tool_call_hard_multiple: 10 }` → 硬停 >500；`queen_orchestrator.py:1509` 按 `effective_phase == "colony"` 选择。
- Python `core/framework/server/queen_orchestrator.py:1627-1628`：`tool_call_budget=lc.get(...,30)`、`tool_call_hard_multiple=lc.get(...,5)`。
- Go `internal/agentloop/loop_config.go:155-157`：`ToolCallBudget:30, ToolCallHardLimit:50, ToolCallHardMultiple:5`；`loop_guards.go:19-26` 明确 `ToolCallHardLimit` 覆盖倍数规则；`loop.go:723` 在 `toolCallCount > hardLimit` 即硬停。
- 影响：独立 queen 每 turn-loop 工具调用上限 Go=50，Python=150；colony 阶段 Go 无 50/10 配置，仍为 30/50，Python=500。复杂queen任务的工具调用会被提前截断。
- 备注：Go 代码注释自称对齐“Queen 30/50 软检查点”，但与上游 30×5 不符，且未登记到 alignment-differences。

### N3. Queen 每回合迭代上限语义偏差（代码已自述）

- Python `queen_orchestrator.py:1616-1621`：`max_iterations` 默认 999_999（`HIVE_MAX_ITER` 可覆盖）。
- Go `internal/server/chat_memory_wiring.go:44-67` 的 `chatLoopConfig` 从 `DefaultLoopConfig` 起（`MaxIterations:50`），仅 `HIVE_MAX_ITER` 覆盖；per-turn loop 上限 50。
- Go `internal/server/session_start_events.go:142-162` 在开场事件里仍宣称 999999，注释承认“per-turn loop 50 vs persistent queen 999999”。
- 影响：Go 单回合最多 50 次循环迭代，Python 实质无上限；长任务/多轮工具后仍未被 judge 接受的回合可能在 Go 被截断（除非 judge 逐回合 ACCEPT）。

### N4. `~/.hive` 路径改写缺失

- Python `core/framework/config.py:56-84` 提供 `resolve_hive_paths_in_text/_deep`，并在 `framework/llm/litellm.py:2254-2269` 的 `_tool_to_openai_format` 深度改写工具描述/参数 schema 中的字面 `~/.hive` 为当前 `HIVE_HOME`（桌面模式 HIVE_HOME 不在 `~/.hive`）。
- Go `internal/llm/provider.go:702-730` 的 `ToolToOpenAIFormat` 原样输出 description/parameters，无路径改写；全仓 `grep` 未找到等价函数。
- 影响：桌面模式下若工具描述/参数含 `~/.hive`，模型看到的路径与实际 HIVE_HOME 不一致；Go 当前内置工具描述基本不含该字面量，风险面主要在移植的 aden-tools 描述与自定义工具（未验证）。

### N5. Python 内部包确认为“无运行时消费者”

- `framework/tracker/decision_tracker.py`、`host/stream_runtime.py`：仅 ExecutionManager/GraphExecutor 旧路径与 `queen_orchestrator` 构造使用；`agent_loop` 只读 `ctx.runtime_logger`，不读 `ctx.runtime`（`grep ctx.runtime` 仅命中 `runtime_logger`）。Go 有 `internal/schemas/{decision,run}.go` 但无 tracker 写入。
- 判定：移植缺口存在，但对当前 queen/worker loop 无可观测行为影响（低风险）。
- `framework/utils/python_env.py::drop_launcher_pythonhome`（Windows uv PYTHONHOME 泄漏保护）在 Go 无对应逻辑；Go `internal/pyenv` 是环境变量解析，不是同一功能。影响面仅 Windows + uv 启动的 MCP 子进程。

### N6. 路由装配现状（独立核对 app.go）

- `internal/server/app.go:186-332` 已接线：config、session、agent、chat、credential、soul、soul probe、local credential、runtime logs、channel、prompt、memory、message、MCP、maintenance、event、app extra、browser panel、model、task、reminder、colony worker、worker、sentinel、execution、colony、colony tools、queen、queen tools、skills、queen mail、claude-code queen。
- 结论：`INTEGRATION_MAP.md` 的“未接线 21 个”已过时。仍需核对路径冲突与 seam 返回值（见 server 组）。

### N7. 压缩流水线阶段缺失（部分已登记）

- Python `core/framework/agent_loop/internals/compaction.py::compact`（332 起）顺序：0a `truncate_oversized_user_messages` → 0 `microcompact` → 1 `prune_old_tool_results(protect_tokens=max(2000, ctx//12), min_prune=max(1000, protect//3))` → 2 `llm_compact` + `conversation.compact(keep_recent=2)`；并带连续失败熔断 `MAX_CONSECUTIVE_FAILURES`（`_failure_counts`）。
- Go `internal/agentloop/loop.go:370-416` 的 `compactConversationIfNeeded`：只做 `LlmCompact` + `conv.Compact`；`TruncateOversizedUserMessages`（`compaction.go:71`）与 `PruneOldToolResults`（`conversation.go:788`）无生产调用点（仅测试）；无熔断。
- Go `conversation.go:247` 在 `add_tool_result` 内做 `Microcompact`，与上游主动 microcompact 路径一致；`Compact` 默认 `keep_recent=2` 对齐。
- 影响：超出窗口时的“先截断超大用户消息、再剪旧工具结果”两阶段缺失，压缩可能不足或构造超大摘要请求；连续 LLM 压缩失败会每回合重试。docs/alignment-differences §5 已部分登记（microcompact/prune 形态），但“超长用户消息截断”与熔断未登记。

### N8. 云模式专属能力缺口（OSS 构建无影响）

- Python `core/framework/server/streamtoken_refresh.py`（约 420 行）：`HIVE_CLOUD_BASE` 存在时，后台每 tick 读取凭据库中的 `hive` streamToken，调用 `POST /user/refresh-stream-token-from-stream` 续期（24h TTL），避免桌面端离线后云 LLM 调用 401；在 `server/app.py:1069-1072` 注册为 startup 任务。
- Go 全仓无对应实现（仅 `internal/llm/catalog.go`、`globaldb`、`sentinel` 读取 `HIVE_CLOUD_BASE`）。
- Python `cloud_sync_hooks.schedule_push` 被 routes_queens/routes_skills/routes_queen_tools/routes_memories 调用；但本 checkout 无 `framework/cloud_sync` 模块，运行时为 no-op。Go 侧有 `SchedulePush` seam（`routes_memories_extra.go:22-78`、`routes_queens.go:52`、`routes_queens_tools.go:50`），`app.go` 未注入 → 同样 no-op。OSS 口径一致。
- 影响：云托管（HIVE_CLOUD_BASE）部署下 Go 侧 streamToken 不会自动续期；文档把 `streamtoken_refresh.py` 标为 out_of_scope，未在 alignment-differences 登记。

### N9. 工具结果外置/预览语义差异（未登记）

- Python `core/framework/agent_loop/internals/tool_result_handler.py:238-330`：
  - 配置 `spillover_dir` 时，**每个非 error 工具结果都落盘**（小结果也写，仅不向模型展示 trailer）；
  - 超过 `max_tool_result_chars` 时用 `extract_json_metadata` 生成“Data structure: …”元数据 + `build_json_preview`（数组截断、深度限制）生成结构化预览，再拼 header；
  - 预览上限 5000 字符。
- Go `internal/agentloop/tool_result_spillover.go:72-114`：
  - 仅在 `len(Content) > limit` 时落盘，小结果不落盘；
  - 预览 = 原内容前 5000 **runes** + `…`，无 JSON 元数据/结构化数组截断；header 与 Python 基本相同（含 grep 提示与 SAMPLE 警告）。
- 影响：大盘 JSON 结果时模型看不到“数组长度/键结构”元数据，易误判数据规模；磁盘审计面也没有小结果副本。`tool_result_handler.py::build_json_preview/extract_json_metadata` 在 Go 无对应实现。

## 已独立确认的一致面（抽样）

- EventType：Python `event_bus.py:102` 枚举与 Go `internal/eventbus/event_type.go` 各 77 个，名称集合完全一致（脚本比对 py-only=∅、go-only=∅）。
- 内置 Skill：`core/framework/skills/_default_skills` + `_preset_skills` 与 Go `internal/skills/_default_skills` + `_preset_skills` 共 25 个文件，`diff -rq` 无差异（逐字节）。
- Queen 静态提示：Go `internal/queen/static_prompt_test.go` 的 golden 由 `scripts/gen_queen_prompt_sections.py` 从上游渲染，含段序断言，属强证据（未重新生成）。
- 工具输入 coercion：Python `tool_input_coercer.py` ↔ Go `internal/tools/coerce.go` + `agentloop/tool_coercion_wire.go`，整数/浮点/布尔/字符串/数组修复路径齐全。
- 凭据 resolve：`resolve.py` ↔ `resolve.go`，默认 key 优先级 value→api_key→access_token→首个非 `_` 键、alias 刷新、SecretNotFound 文案一致。
- 工具结果 spill 文件名/计数器恢复、Judge J2 重试/fail-open、会话磁盘布局（meta/state/events/conversations）、croniter 兼容 cron 解析、EventLog append-only：抽读一致。

## 待汇总（子代理结果）

（占位）
