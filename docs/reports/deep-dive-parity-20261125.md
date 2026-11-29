# 深度一致性审计：Server 会话 / LLM / Tools / Frontend / 事件面

- 复核时间：2026-11-25（HEAD `8cbe4d54f`）
- 范围：`server` 会话骨架、`llm` 流与重试、`tools` 集成响应与分页、`frontend` 非 i18n 差，以及跨切面的 SSE/Global 事件生产者覆盖。
- 方法：直接读码与对拍；引用两侧 `file:line`。未运行真实第三方集成、真实 MCP、Windows 实机、前端构建。
- 关系：本文补充 `docs/reports/package-parity-20261125.md` 的逐包矩阵，不替代它。

---

## 0. 结论摘要

| 面 | 判定 | 关键发现 |
|---|---|---|
| Server 会话骨架 | ✅ / ◐ | Stop、cold-resume cursor、DM fork、handoff/colony pivot 已对齐；仅 legacy v2 `_cleanup_stale_active_sessions` 无 Go 等价 |
| LLM 流 / 重试 | ✅ / ◐ | thinking、cache_control 拆块、断流不合成 Finish、重试常量均对齐；残余为已登记 SSE 值差 |
| Tools / Integrations | ✅ / ◐ | A34 信封已修；**GitHub 三个列表 Go 自动多页合并，Python 单页**（已登记但属同输入不同输出） |
| Frontend | ✅ / ◐ | 文件全覆盖；A39 已登记；Go 多 `PaymentRequiredCard`；逻辑差主要是 i18n 包装 |
| **事件生产者覆盖** | **⚠ 新发现** | Go 定义了事件、前端有 handler，但多个关键事件**没有 producer**（credentials、tools、skill、colony、trigger、compaction 等） |

一句话：**代码层四个面没有新的高严重度功能缺失；但“事件面”存在一类系统性 wiring 缺口，会让 SSE/多客户端 UI 停在旧状态。**

---

## 1. Server 会话骨架

### 1.1 已对齐

| 项 | Python | Go | 判定 |
|---|---|---|---|
| Stop / cancel queen | `routes_execution.py::handle_cancel_queen`、`agent_loop.py::cancel_current_turn/mark_user_stopped` | `chat_turn_cancel.go`：`MarkUserStopped`、`CancelCurrentTurn`，Stop 返回 `cancelled:true` | ✅ |
| Stop 后 cursor | `cursor_persistence.py` | `cursor_resume.go`：`user_stopped`/`tool_calls_used`/`recent_tool_fingerprints` 持久化与恢复 | ✅ |
| DM fork | `session_fork.py` | `session/fork.go`：`sourceOnlyMeta`、`notCarried`、`findCut`、`forked_from`、parked cursor、`MarkExtracted` | ✅ |
| handoff / colony pivot | `routes_execution.py:1423-1429` chat-channel 409 | `session_fork_handoff.go:126-138` 同文案同 409 | ✅ |
| 空会话清理 | `routes_queens.py` | `queenCleanupEmptySession` | ✅ |

### 1.2 残余

- **legacy `_cleanup_stale_active_sessions`**：Python `session_manager.py:1145` 在加载 legacy `agents/<name>/sessions` 时把残留 `active` 标为 `cancelled`（内存 + PID 两层保护）；Go 没有同名逻辑。当前 Go 主路径是 v3 `queens/`、`colonies/workers/`，该函数只服务 v2 旧布局；**建议标 N/A，或在 v2 迁移收尾时补一次清理**。
- SSE 值差：`iteration` 会话累计 vs 每回合、`model` 前缀、停机尾帧——已登记，不在本轮重复。

---

## 2. LLM 流 / 重试

| 项 | 判定 | 证据 |
|---|---|---|
| thinking / reasoning 往返 | ✅ | `stream_anthropic.go:422-463`、`codex.go:900-977`、`stream_events.go:57` |
| cache_control 静态前缀 | ✅ | `provider.go:181-218`：`system` 与 `system_dynamic_suffix` 拆块，仅静态块带 `cache_control` |
| 断流不合成 Finish | ✅ | `stream_openai.go:387-410,680` 的 `suppressFinish` |
| 重试常量 | ✅ | Go `RateLimitMaxRetries=10`、`EmptyResponseMaxRetries=3`；Python `RATE_LIMIT_MAX_RETRIES=10`、`EMPTY_*_MAX_RETRIES=3` |
| 402 / StreamError / 订阅头 / credits | ✅ | `stream_errors.go`、`claude_code.go`、`complete.go:207`、`codex.go` |
| `tool_call_replay_detected` 前端 | ◐（反向） | Go 有 emitter（`agentloop/replay.go`），前端无 handler；仅影响 Debug/UI 展示 |

**残余**：`llm_turn_complete.model` 前缀、`iteration` 计数、`context_usage` 值差——已登记，不改变请求本身，只影响 SSE 消费者。

---

## 3. Tools / Integrations

### 3.1 已对齐

- A34：六个 REST 模块的成功/错误信封已对齐（`shapes_github.go` 等）。
- 会话面工具 48/48 归一化逐字（`contracts/tool-definitions.json` live_recheck）。
- 集成体量：102 模块 / 854 actions + 9 senders；唯缺 DuckDB（`csv_sql`/`excel_sql`，有意排除）。

### 3.2 GitHub 分页语义分叉（已登记，但影响大）

| 侧 | 行为 |
|---|---|
| Python | `github_list_issues(page=1, limit=30)` 只请求并返回**一页**；`page` 由模型显式传（`github_tool.py:175-200`） |
| Go | `specs_providers.go:14,18,24` 给 `github_list_issues` / `github_list_pull_requests` / `github_list_stargazers` 配 `LinkHeader` 分页；`integrationkit/rest.go:76-155` 自动跟随 `rel=next`，**默认最多 10 页并合并** |

后果：同一 `limit=30` 调用，Go 可能返回最多 10 页、约 10× 条目；模型的上下文成本、分页语义（`page` 参数）和“下一页”推理都不同。`docs/integrations-evidence-audit.md:28` 已登记该扩展（理由是“模型可通过重复调用到达同样页”），但严格口径下这是**同输入不同输出**，建议在 package 矩阵/兼容政策里明确标为 semantic divergence，或增加显式 `auto_paginate` 开关。

### 3.3 其它

- Senders：本地 SMTP 子集一致；云池/ESP/OAuth/团队级配额缺失（`cloud-dependencies.md` 已登记）。
- 91 个集成无真实凭据验证——不能算“已验证一致”。

---

## 4. Frontend 非 i18n 差

| 项 | 判定 | 证据 |
|---|---|---|
| 文件面 | ✅ | Python 233 源文件全在 Go；Go 多 22 个（i18n、测试、`PaymentRequiredCard`、`ColonyNameField`） |
| A39 | 已登记 | ghost 路由 settled/not-found、`refresh(): Promise`、侧栏 loading、问候 fallback（`colony-chat.tsx`、`ColonyContext.tsx`、`Sidebar.tsx`、`home.tsx`） |
| `payment_required` | Go 扩展 | Go 新增 `PaymentRequiredCard.tsx` + `chat-helpers.ts` 处理；Python 前端无对应组件 |
| 其余逻辑 | 大体一致 | 主要是 `useI18n` 包装与 API 类型附加字段（`thread`/`createdAt`/`streamId`） |
| **运行时** | **受事件缺口影响** | 大量 SSE handler 依赖 Go 没有 producer 的事件（见 §5） |

---

## 5. 新发现：SSE / Global 事件生产者缺口

Go 的事件总线、global SSE（`routes_events.go`）、chat 事件白名单（`chat_routes.go`）都已具备；缺的是**生产端 wiring**。以下为已核实项：

| 事件 | Python producer | Go producer | 前端消费者 | 影响 |
|---|---|---|---|---|
| `credential_provider_connected` / `disconnected` | `routes_credentials._publish_credential_event` | **无**：`app.go:240-244` 未注入 `PublishCredentialEvent` | `AppLayout.tsx:79,108`、`QueensAuthorizationPromptContext`、`QueenDisconnectPromptContext` | OAuth 连接/断开后其他窗口不刷新；授权/断开提示可能停在旧状态 |
| `tools_config_changed` | `routes_queen_tools._publish_tools_config_changed` | **无**：`app.go:328-340` 未注入 `PublishToolsConfigChanged` | `ToolsEditor.tsx:551` | Tool Library 保存后订阅者不刷新 |
| `skill_install_requested` | `queen_lifecycle_tools.py:2398` | **无**：`skills/agent_tools.go::requestGlobalSkill` 只 `AddRequest` | `queen-dm.tsx:2144`、`colony-chat.tsx:1454` | 全局 skill 审批提示不即时出现（单页可能靠重新拉取掩盖） |
| `worker_colony_loaded` | `session_manager.py:1859` | **无** | `colony-chat.tsx:1506` | colony 面板不即时更新 |
| `trigger_available` | `session_manager.py:1897` | **无**（只发 `trigger_removed`/`trigger_fired`） | `colony-chat.tsx:1518` | 新触发器不即时出现 |
| `context_compaction_started` | `compaction.py:389` | **无**（只发 `context_compacted`） | `queen-dm.tsx:2203`、`DebugPanel.tsx:516` | “正在压缩”指示不出现 |
| `credentials_required` | `queen_lifecycle_tools.py:1467`（run_worker preflight） | **无 SSE**（只返回 JSON `credentials_required`） | `colony-chat.tsx:1419,2325` | SSE 路径的凭据弹窗不触发；REST 错误路径可能兜底，需 UI 验证 |
| `missed_triggers` | `host/triggers.py` | **无** | `colony-chat.tsx:2279` | missed-trigger 握手依赖事件，可能不弹 |
| `task_list_reset` | `routes_events.py` | **无**（只发 task_created/updated/deleted） | `use-sse.ts` | 任务面板 reset 不即时 |
| `tool_catalog_refreshed` | credentials route + sentinel tool | 仅 `cli/sentinel_setup_tool.go:123` 发；credentials route 不发 | `use-sse.ts` | 凭据变更后的 catalog 刷新不完整 |

### 5.1 不是缺口（避免误报）

| 事件 | 说明 |
|---|---|
| `crm_changed` | `routes_events.go:161` 的 HTTP 路由会 `PublishGlobal` |
| `session_snapshot` | `chat_routes.go:265` 合成首帧 |
| `payment_required` | `stream_errors.go` 发；Go 前端有 `PaymentRequiredCard` |
| `trigger_removed` / `trigger_fired` | `trigger_runtime.go:265` 等有 producer |
| `tool_call_replay_detected` | Go 有 producer；缺前端 handler（反向 UI 差） |

### 5.2 根因与影响

- 根因：`AppDeps` 没有把 `PublishCredentialEvent`、`PublishToolsConfigChanged` 注入；`write_skill(global)`、colony load、trigger load、compaction start、run_worker preflight、missed-trigger load 没有对应 `Publish`/`Emit`。
- 影响：单客户端在本地 REST 操作后通常重新拉取，掩盖问题；**多窗口、多客户端、SSE 驱动的实时 UI** 会停在旧状态。属于用户可见的语义差，不是“更严/更松”。

---

## 6. 建议（按性价比）

1. **接两个 seam**：在 `app.go` 给 `CredentialRouteDeps` 注入 `PublishCredentialEvent`、给 `QueenToolRouteDeps` 注入 `PublishToolsConfigChanged`，内部 `eventbus.PublishGlobal`。
2. **补 5 个 producer**：`skill_install_requested`、`worker_colony_loaded`、`trigger_available`、`context_compaction_started`、`credentials_required`（run_worker preflight），位置对齐 Python。
3. **GitHub 分页**：在兼容政策/矩阵中明确标为 semantic divergence；若要严格一致，改单页 + 暴露 `page`，或加显式 `auto_paginate` 开关。
4. **legacy stale cleanup**：标 N/A 或补到 v2 迁移路径。
5. **加测试**：对每个事件断言“Python 有 publish → Go 有对应 Emit/PublishGlobal”；覆盖 `use-sse` 关键事件。

---

## 7. 证据索引

| 主题 | 文件 |
|---|---|
| Stop / cancel | `internal/server/chat_turn_cancel.go`、`routes_execution.go:154-202` |
| cold-resume cursor | `internal/agentloop/cursor_resume.go`、`internal/server/chat_runtime.go` |
| DM fork | `internal/session/fork.go`、`core/framework/server/session_fork.py` |
| handoff gate | `internal/server/session_fork_handoff.go:126-138`、`core/framework/server/routes_execution.py:1423-1429` |
| LLM stream | `internal/llm/stream_openai.go`、`stream_anthropic.go`、`provider.go`、`stream_errors.go` |
| GitHub pagination | `internal/tools/integrations/specs_providers.go:6-24`、`internal/tools/integrationkit/rest.go:76-155`、`tools/src/aden_tools/tools/github_tool/github_tool.py:175-200` |
| 事件总线 / global SSE | `internal/eventbus/global.go`、`internal/server/routes_events.go`、`internal/server/chat_routes.go` |
| Credential seam | `internal/server/routes_credentials.go:54,343-346`、`app.go:240-244` |
| Tools seam | `internal/server/routes_queens_tools.go:43-45,618-619`、`app.go:328-340` |
| Skill request | `internal/skills/agent_tools.go:318-340`、`core/framework/tools/queen_lifecycle_tools.py:2398` |
| Frontend | `core/frontend/src` vs `go_hive/go-hive/frontend/src`；A39 文件见 `alignment-differences.md` §7.2 |

## 8. 验证边界

- 未运行真实第三方集成、真实 MCP、Windows 实机、前端构建。
- 事件缺口基于“Go 全仓无该事件的 Emit/PublishGlobal 生产调用”的静态判断；`credentials_required` 的 REST 兜底路径需在真实 UI 中确认。
- GitHub 分页基于声明式 `LinkHeader` 走查代码与现有测试；未对真实 GitHub 账号跑满 10 页。
