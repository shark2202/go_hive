# Worker 通用 system prompt 装配差异（Python hive ↔ go_hive）

> **状态更新（2026-11-30）**：本文记录的 wiring gap 已由 `f9601b410` 修复，并在 `lane/prompt-p2` 车道按 `INV-PROMPT-02` 收口。当前判定、生产锚点与复算证据见 `reports/worker-prompt-parity-closure-20261130.md`；以下 §0–§9 保留为修复前快照。

> 结论文档。**未改动任何代码。** 所有判定附 `file:line`。
> 基线：Python `core/framework` v1.0.15 ↔ Go `go_hive/go-hive` HEAD（2026-11-26）。
> 相关文档：`docs/prompt-parity.md`、`docs/claude-code-queen-runner.md`。

---

## 0. TL;DR

| 项 | Python hive | go_hive | 结论 |
|---|---|---|---|
| worker 的 system prompt 如何产生 | `AgentLoop` 每次建/恢复会话时调用 `build_system_prompt_parts_for_context(ctx)` | `conv.SystemPrompt()` 在创建时一次性写入，只含 `system_prompt` + goal | **不一致** |
| `skills_catalog_prompt` | 拼进 system prompt | 字段已解析、`ctx.SkillsCatalogPrompt` 已赋值，但无消费者 | **实质缺失** |
| `protocols_prompt` | 有则拼进 system prompt | 无消费者 | 缺失（当前版本常为空） |
| `identity_prompt` / `memory_prompt` | 有则拼 | 无消费者 | 缺失（fork 出的 worker 通常为空） |
| binding / accounts / report-schema 指令 | 拼进 system prompt | 未拼 | 缺失（部分可能被工具 schema 补偿，未验证） |
| 每轮动态刷新 | 有（catalog/memory/phase 变化时重建） | 无 | 缺失 |
| queen DM / colony-bound queen chat | 走 `get_static_prompt` | 走 `chatQueenStaticPrompt`（有意 bypass） | **已对位，不属于本缺口** |

一句话：**通用 worker/colony 路径的提示词装配器在 Go 里存在但没有接线；worker 实际只拿到 `system_prompt + goal`。**

---

## 1. 上游事实（Python）

### 1.1 调用链

```text
ExecutionManager
  → Orchestrator(skills_catalog_prompt=..., protocols_prompt=...)
      → node context（identity_prompt / skills_catalog_prompt / ...）
          → AgentLoop
              → build_system_prompt_parts_for_context(ctx)
```

证据：

- `core/framework/host/execution_manager.py:728-729` 把 `skills_catalog_prompt`、`protocols_prompt` 传给 `Orchestrator`。
- `core/framework/orchestrator/orchestrator.py:1002-1011` 把它们放进 node 上下文（含 `identity_prompt`）。
- `core/framework/orchestrator/prompting.py:282-292` 把 identity / skills catalog 等段拼成 node 的 system prompt。

### 1.2 AgentLoop 自己重建

- 新建 / 恢复会话时：

  `core/framework/agent_loop/agent_loop.py:1469-1472`、`:1500-1509`

  ```python
  _static, _suffix = build_system_prompt_parts_for_context(ctx)
  conversation.update_system_prompt(_static, dynamic_suffix=_suffix)
  ```

- 每轮动态刷新（catalog / memory / phase 变化）：

  `core/framework/agent_loop/agent_loop.py:2019-2050`

### 1.3 拼装顺序

`core/framework/agent_loop/prompting.py:125-152`：

```text
identity
→ binding
→ accounts
→ skills_catalog
→ protocols
→ memory
→ focus（= agent_spec.system_prompt）
→ report_schema_instruction
```

动态后缀只有 narrative（`prompting.py:154-175`）；无 wall-clock 时间戳（有意，避免缓存失效）。

---

## 2. go_hive 事实（Go）

### 2.1 装配器存在，但没有生产调用者

- `internal/agentloop/prompting.go:139-196` 逐字对位 `build_system_prompt_static` / `build_system_prompt` / `build_system_prompt_for_context`。
- 全仓库检索：`BuildSystemPromptForContext` / `BuildPromptSpec` 在非测试代码中**没有调用者**（仅 `prompting.go` 自身与测试）。

### 2.2 循环实际发送什么

- `internal/agentloop/loop.go:942`：

  ```go
  request := llm.CompletionRequest{
      Messages: ...,
      System:   conv.SystemPrompt(),
      ...
  }
  ```

  即一个既有的 system 字符串；循环不重建。

### 2.3 worker 的 system prompt 怎么来的

- `internal/colony/runtime_worker_lifecycle.go:191-203`：新建 conversation 时 `SystemPrompt: r.workerSystemPrompt(worker, spec)`，随后把 task 作为第一条 user message。
- `internal/colony/goal_outcome.go:34-51`：

  ```go
  base := systemPromptFor(spec)          // = *AgentSpec.SystemPrompt
  goalContext := worker.Context.GoalContext
  ...
  return base + "\n\n" + goalContext
  ```

- `AgentSpec.SystemPrompt` 来自 `worker.json` 的 `system_prompt`（`internal/agents/agent_spec.go:447-455`），而这个字段在 fork 时由 `BuildSystemPrompt(task)` 生成（`internal/colony/worker_definition.go:113-115`、`:180-190`）。

### 2.4 其余段为什么没进去

- `internal/colony/skills_surface.go:180-194` 确实设置了 `ctx.SkillsCatalogPrompt` 和 `DynamicSkillsCatalogProvider`，但唯一的消费者是 `prompting.go` 的通用 builder；没有调用 → 不生效。
- worker 的 reminder hub 没有注册 `SkillsCatalogReminderSource`：`internal/colony/worker_reminders.go:305-340` 只注册 task / tracker / stream-stall / idle。
- 只有 server 的 chat 路径注册了 skills catalog reminder：`internal/server/chat_reminders.go:219`。
- `internal/server/chat_queen_static.go:8-22` 明确说明 queen 路径**有意**绕过通用 builder，并把 catalog/工具清单作为 `<system-reminder>` 注入；这是已对位的设计，不属于本缺口。

### 2.5 本机样本

`go_hive/.hive_go/colonies/qq/worker.json`：

```text
identity_prompt      ""（空）
memory_prompt        ""（空）
protocols_prompt     ""（空）
skills_catalog_prompt 非空（187 个 skill dirs）
system_prompt        "You are a focused worker agent ..."
```

因此样本上最确定的实质差异就是 **skills_catalog_prompt**；identity/memory/protocols 即使接线也不会贡献内容。

---

## 3. 逐段差异

| 段 | Python worker | Go worker | 影响 |
|---|---|---|---|
| focus（`system_prompt`） | ✅ | ✅ | 一致 |
| goal context | 由上层/初始消息处理（未逐字核对） | Go 手动拼到 system | 位置可能不同，需核对 |
| identity | 有则拼 | ❌ | 对 fork worker 通常为空 |
| memory | 有则拼（含 dynamic provider） | ❌ | 对 worker 通常为空 |
| **skills catalog** | ✅ | ❌ | **实质差异：worker 无法发现未点名的技能** |
| protocols | 有则拼（当前版本常空） | ❌ | 可能不显性 |
| binding（tracker DB） | ✅ | ❌ | worker 仍可用 tracker 工具（自动绑定），但少了提示 |
| accounts | ✅ | ❌ | 影响凭证相关提示 |
| report schema 指令 | ✅（`<structured_output>`） | ❌ | 工具 schema 可能部分补偿，未验证 |
| 每轮动态刷新 | ✅ | ❌ | skill 热更新 / memory 变化不会反映 |
| 缓存拆分（static / dynamic） | ✅ | 仅单一字符串 | 修复时需保持缓存稳定 |

---

## 4. 为什么这是缺口，而不是有意分叉

1. `docs/prompt-parity.md:112`（P-03）写着：

   > queen chat 会话改走 `chatQueenStaticPrompt`……**worker/colony 路径的预激保留（上游同款）**

   这假设通用 builder 仍被 worker 路径使用；但代码里没有调用者。
2. `internal/agentloop/prompting.go` 是逐字移植且带测试，说明意图是使用它，而不是放弃。
3. 注释层面也把它当作 worker/colony 的装配器（`skills_surface.go` 的注释明确说“mirroring upstream's start_overseer context（skills_catalog_prompt + skill_dirs + dynamic provider）”）。

结论：**接线缺失（wiring gap），不是设计选择。**

---

## 5. 验证方法

### 5.1 单元级

构造一个 worker 上下文，`ctx.SkillsCatalogPrompt = "## Skills ... unique-marker"`，断言首次 LLM 请求的 `System` 包含 `unique-marker`。

当前会失败，因为 `conv.SystemPrompt()` 只包含 `workerSystemPrompt`。

### 5.2 端到端对拍（建议）

同一 colony / 同一 task，在 Python 与 Go 各跑一个 worker，抓首次 LLM 请求：

- Python：`System` 含 skills catalog / protocols / report schema 段；
- Go：`System` 只含 worker prompt + goal。

可用现有 `docs/prompt-parity.md` 的抓包脚本扩展一个 worker 剧本。

---

## 6. 修复方案

### 方案 A（推荐，贴近上游）：在 AgentLoop 层接线

在 Go 的 `AgentLoop` 新建 / 恢复 conversation 时：

```go
static, suffix := agentloop.BuildSystemPromptPartsForContext(ctx, agentloop.PromptOverrides{})
conv.UpdateSystemPrompt(static, &suffix)
```

并在每轮开始前按上游条件刷新（`DynamicPromptProvider` / `DynamicMemoryProvider` / `DynamicSkillsCatalogProvider` 非空时）。

注意：

- 若 `ctx.DynamicPromptProvider != nil`（queen chat），**不要覆盖**——它已经自带完整静态提示词。
- 用 static / dynamic 两段式，保持缓存前缀稳定。
- 避免 worker 路径双重注入（`workerSystemPrompt` 与 builder 二选一，或把 goal context 合并进 focus）。

### 方案 B（最小改动）：只在 `runWorker` 拼装

在 `internal/colony/runtime_worker_lifecycle.go` 创建 conversation 前：

```go
static, suffix := agentloop.BuildSystemPromptPartsForContext(worker.Context, agentloop.PromptOverrides{})
SystemPrompt: static
```

优点：改动面小，只影响 worker；缺点：没有动态刷新，其他 AgentLoop 使用者仍不一致。

### 测试

- 新增 `TestWorkerSystemPromptIncludesSkillsCatalog`（Go）。
- 保留现有 queen chat golden 测试，确保 `chatQueenStaticPrompt` 不被回归。
- 若走方案 A，补“动态 provider 变化后 system prompt 更新”的测试。

---

## 7. 未确认项

- 上游 `goal_context` 的准确位置（`build_prompt_spec` 不读 `goal_context`；可能在初始消息或 focus 中）。Go 把它拼进 system prompt，需逐字核对。
- Go worker 的 report schema 是否通过 `report_to_parent` 工具 schema / task 文本获得部分补偿。
- 当前 Python build 的 `protocols_prompt` 是否为空（`prompt-parity.md` 说当前版本为空）；为空则该项差异不显性。
- worker 运行中 `ReloadSkills` 后，Python 的动态刷新是否真的会更新 system prompt（代码路径看起来会，但未实测 Go 对拍）。

---

## 8. 证据索引

| 侧 | 位置 | 说明 |
|---|---|---|
| Py | `core/framework/agent_loop/agent_loop.py:1469-1509` | 新建/恢复时重建 system prompt |
| Py | `core/framework/agent_loop/agent_loop.py:2019-2050` | 每轮动态刷新 |
| Py | `core/framework/agent_loop/prompting.py:125-152` | 静态段顺序 |
| Py | `core/framework/host/execution_manager.py:728-729` | worker 执行传入 catalog/protocols |
| Py | `core/framework/orchestrator/orchestrator.py:1002-1011` | node 上下文带 identity/catalog |
| Py | `core/framework/orchestrator/prompting.py:282-292` | 拼装 identity / catalog |
| Go | `internal/agentloop/prompting.go:139-196` | 逐字对位的装配器（无生产调用者） |
| Go | `internal/agentloop/loop.go:942` | 请求只发 `conv.SystemPrompt()` |
| Go | `internal/colony/goal_outcome.go:34-51` | `workerSystemPrompt` = system_prompt + goal |
| Go | `internal/colony/runtime_worker_lifecycle.go:191-203` | worker conversation 创建 |
| Go | `internal/colony/skills_surface.go:180-194` | 设置 `ctx.SkillsCatalogPrompt`（无消费者） |
| Go | `internal/colony/worker_reminders.go:305-340` | worker reminder hub 未注册 skills catalog |
| Go | `internal/server/chat_reminders.go:219` | 只有 chat 注册 skills catalog reminder |
| Go | `internal/server/chat_queen_static.go:8-22` | queen chat 有意 bypass 通用 builder |
| Doc | `docs/prompt-parity.md:112`、P-03 | 假设 worker/colony 仍走通用 builder |

---

## 9. 结论

**是真实的不一致，且属于未登记的 wiring gap。**

- 影响面：worker / colony 通用 agent loop（不是 queen DM，也不是 colony-bound queen chat）。
- 最确定的实质缺失：**skills catalog**；其次是 binding / accounts / report-schema 指令与动态刷新。
- 风险：不会崩溃，但 worker 的"发现技能、遵守协议、按回执契约输出"能力弱于 Python 版，属于静默的质量/parity 缺口。
- 建议：先补测试证明缺口，再按方案 A 接线，并用 static/dynamic 两段式保护 prompt cache；queen chat 的 bypass 保持不变。
