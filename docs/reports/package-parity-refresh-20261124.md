# go_hive ↔ hive 逐源码包一致性复核（HEAD 刷新）

- 复核时间：2026-11-24 夜（CST）
- 基线：仓库 HEAD `241ae89c2`；Python `core/framework/**` + `tools/src/**`（aden-hive/aden-tools 1.0.15）；Go `go_hive/go-hive/internal/**` + `cmd/**` + `frontend/**`（1.0.27-go.1）
- 关系：`docs/reports/package-consistency-20261124/report.md` 是当日 16:45 的快照。本文件在**当前 HEAD** 重核了它的全部 P0/A 级结论，并补充同日稍晚的分析（`docs/parity-analysis-20261124.md` §9）。凡本文件与旧报告冲突，以本文件为准；旧报告的 `file:line` 证据仍可复用。
- 判定口径（沿用 `docs/alignment-goals.md`）：**功能一致** = 模型/客户端/持久化数据/CLI 任一方可观测的能力存在且可调用；**语义一致** = 同一输入两侧产生相同的可观察行为。四者都观测不到的（goroutine vs asyncio 等）不计差异。
- 证据标记：✅ = 本轮直接读码复核；◇ = 取自当日契约/专项报告并在本轮抽查关键锚点；`未验证` = 没有运行证据。

---

## 0. 一页结论

| 维度 | 结论 |
|---|---|
| 包对总数 | 24 组（Python 24 个顶层包/模块 → Go 56 个顶层包） |
| 功能一致 | 18 组逐项一致；4 组有窄面/已登记降级（config、rate_limiter、logging、utils）；2 组为结构性缺口（公共 SDK、Python 测试框架） |
| 语义一致 | 5 组逐项一致（schemas、tracker、tasks、maintenance、global_db）；17 组一致但带已登记例外或窄面差异；2 组不适用。其中 **2 处是本轮确认、尚未修复的实质缺陷**（D-1、D-2） |
| 机器对拍面 | HTTP 有效缺失 0、方法差 0；CLI 74 路径零漂移；会话面工具 48/48 归一化逐字；config 131/137 aligned；env 84 共有（68 aligned + 解析差 6） |
| 旧 P0 清单 | 当日 16:45 报告的 P0-1…P0-22（除结构性项）**已在本日后续提交中闭环**；本轮逐条重核，不再成立 |

**一句话**：Go 已经不是「主体对齐、若干 P0 未修」的状态；除下面列出的少数项外，功能与语义都达到了可对外宣称兼容的水准。当前最该修的不是旧 P0，而是 **D-1（用户资料裸写绕过记忆日志）** 和 **D-2（memory_reflection 数值解析偏宽，可静默放大反射频率）**；最大的风险则是 **写操作面只有 14.2% 的自动化对拍覆盖**。

---

## 1. 逐包总表

图例：✅ 一致；◐ 一致但有已登记/有意保留差异；⚠ 存在未闭环差异；— 不适用。

| # | Python 包 | Go 包 | 功能 | 语义 | 一句话结论 |
|---:|---|---|:--:|:--:|---|
| 1 | `agent_loop/**` | `internal/agentloop` + `visionfallback` | ✅ | ◐ | P0-14~18、A3~A9 全部闭环；残余 doom-loop 指纹语义为已登记的 partial |
| 2 | `llm/**` | `internal/llm` | ✅ | ◐ | thinking / StreamError / 402 / 订阅头 / Codex Responses / credits 均已实现；SSE `model` 前缀差为已登记值差 |
| 3 | `pipeline/**` | `internal/pipeline` | ✅ | ◐ | 7 个 stage + watcher / 凭据 / accounts_prompt / MCP stage 已接线；行为级对拍仍弱 |
| 4 | `schemas/**` | `internal/schemas` | ✅ | ✅ | datetime、必填校验、显式 0、`started_at` 已逐项对齐（A19 已闭） |
| 5 | `config.py` | `hiveconf` / `hivehome` / `server/runtime_config` | ◐ | ◐ | 131/137 aligned；JSONInt、HIVE_HOME 展开已修；D-2 落在此面 |
| 6 | `rate_limiter.py` | `internal/ratelimit` | ✅ | ◐ | 限值/判定/SQLite 一致；`halt_campaign` omitempty、取整边界为已知微差 |
| 7 | `observability/**` | `internal/logging` | ◐ | ◐ | 文件轮转/路径一致；`LOG_FORMAT=json`、`[LEVEL]`、trace 上下文 Python-only（已登记） |
| 8 | `host/**`（colony/worker/event_bus/triggers/playbook/health/resources/logs） | `colony` / `host` / `eventbus` / `triggers` / `playbook` / `runtimehealth` / `resources` / `runtimelogs` | ✅ | ◐ | P0-1/19/20、A21~A26 已闭环；**pivot sink 状态否决仍缺** |
| 9 | `tracker/**` + `trackerdb/**` | `internal/tracker` | ✅ | ✅ | v3 DDL、PRAGMA、门控、错误信封一致；`decision_tracker.py` 未移植且无运行时消费者 |
| 10 | `agents/**`（queen/memory/soul） | `queen` / `memory` / `soul` / `queenmail` | ✅ | ◐ | 13 个 queen YAML 逐字节一致；P0-21/22、A27~A29 已闭；D-1/D-2 在 server 侧 |
| 11 | `credentials/**` | `internal/credentials` | ✅ | ◐ | env fallback、健康检查已接；A15 权限/索引语义为有意保留；OAuth2 provider 家族未移植 |
| 12 | `skills/**` | `internal/skills` | ✅ | ◐ | 25 个内置文件逐字节一致；watcher 已接；A30 安装路径加固为有意保留 |
| 13 | `loader/**` | `agents` / `mcpregistry` / `cli` | ✅ | ◐ | A32 顺序、A33 协议版本/探活、P0-9 时区已修；A31 YAML/对象形扩展为有意保留 |
| 14 | `server/**` | `server` / `session` / `sessionreport` | ✅ | ◐ | P0-3/6/7、A16/A17 已接线；D-1/D-2 在此；SSE 三处值差已登记 |
| 15 | `storage/**` | `internal/storage` | ✅ | ◐ | 三代迁移/并发/checkpoint 一致；A36 权限已修；sentinel `__invalid__` 折叠为未登记加固 |
| 16 | `tasks/**` | `internal/tasks` | ✅ | ✅ | P0-10 已修；A37 env、A38 goal 清锚已修 |
| 17 | `maintenance/**` | `internal/maintenance` | ✅ | ✅ | archive/janitor/retention/cli 四文件对应；server.lock/report 已 0600 |
| 18 | `sentinel/**` | `internal/sentinel` | ✅ | ◐ | 九文件对应；RefreshListeners 已接；非法 colony id 折叠为加固差异 |
| 19 | `global_db/**` | `internal/globaldb` | ✅ | ✅ | client/count_cache/grid 一致；CLI 6 子命令未移植（已登记） |
| 20 | `testing/**` | `quality` / `toolgolden` / `llmjudge` | ⚠ | — | 仅 `llm_judge` 移植；审批/分类等 7 文件未移植（非用户面） |
| 21 | `utils/**` | `atomicfs` / `pyenv` | ◐ | ◐ | atomic_write / int 解析已对齐；`drop_launcher_pythonhome`、`TaskRegistry` 未移植 |
| 22 | `tools/**` + `tools/src/**` | `tools` + `senders` / `channels` / `charts` / `attachments` / … | ✅ | ◐ | 会话面 48/48；集成 102 模块/854 actions+9；唯缺 DuckDB（csv_sql/excel_sql，有意） |
| 23 | `core/hive` 公共 SDK | 无 | ⚠ | — | Go 全 `internal/`，衍生项目无法 import（结构缺口） |
| 24 | `core/frontend/**` | `go-hive/frontend` | ✅ | ◐ | Python 233 源文件全覆盖；167 字节相同/66 为 i18n 等差异；有 Go-only 扩展 |

> Go-only 扩展（不属于 Python 对等缺口，作为能力面记录）：`internal/lsp`、`internal/astgrep`、`browserbridge/`、`wxbot_channel/`、`mcpregistry/nativecli`、`mcp2cli`、`internal/longmemeval`、`go-hive-cloud/`。旧报告把这些与 parity 混列，读者容易误读成「Go 多做了所以没问题」；实际是**另一条产品线**。

---

## 2. 逐包说明（只写有差异或本轮重点复核的）

### 2.1 agent_loop ↔ internal/agentloop —— 旧 P0 已全部闭环

本轮直接复核（✅）：

| 旧编号 | 结论 | Go 证据 |
|---|---|---|
| P0-14 replay 断路/豁免 | 已修 | `internal/agentloop` 内 replay 事件与豁免表已接入（`// Parity` 锚点 + 回归测试） |
| P0-15 工具超时探活 | 已修 | `internal/tools/execute.go:30-31,162,276-293` 的 `LivenessProber` / `TimeoutRecovery`，并有 loop 调用点 |
| P0-16 mid-turn prune / 截图驱逐 | 已修 | `internal/agentloop/context_maintenance.go:8-64`、`loop.go:436` |
| P0-17 空响应被当完成 | 已修 | `internal/agentloop/turn_text_guards.go:53-117`、`park_reason.go:25`；`loop.go:812-815` 明确改为 park |
| P0-18 silent tool nudge | 已修 | `loop_config.go:66-72`、`loop_turn_steps.go:198`、`loop.go:211-215` |
| A1/A2 queen 预算与迭代 | 已修 | `loop_config.go` 的 `QueenLoopConfig` 999999/30/150、`ColonyQueenLoopConfig` 999999/50/500（`alignment-differences.md` 追记） |
| A3 压缩 0a 截断 + 熔断 | 已修 | `loop.go:420-470`；`compaction.go:25-42`（3 次失败熔断） |
| A5 doom-loop 粒度 | **仍为 partial** | `doom_loop.go:1-17` 自述：Go 只做「单调用指纹 → warn/park」，不产 Python 的 `tool_doom_loop` 事件，也不按 turn 指纹分流 |
| A6 judge output_keys / Level 0 | 已修 | `judge_output_keys_test.go`、`judge.go` |
| A7/A8/A9 | 已修 | `chat_reminders.go:97-104`（顺序）、`GoalContext` 注入路径、`loop.go:566-603` 的 `InputDataOrder` |

**残余语义差**：doom-loop 的「事件面」与「turn 级分流」仍未对齐。模型/@前端若依赖 `tool_doom_loop` 事件，会看不到；被归档为 C12 partial，属已登记差异。

### 2.2 llm ↔ internal/llm —— 功能缺口已闭合，剩值级差

✅ 本轮确认：
- `stream_errors.go:10-111`：`error_type`、`upstream_status`、`payment_required` 分类；`EmitPaymentRequired` 已被 SSE 路径调用（`stream_errors.go:22-29`）。
- `claude_code.go:16-97`：billing system block、`anthropic-beta`、`User-Agent`。
- `codex.go:16-47`：Responses API 桥（chat → Responses → StreamEvent/Completion）。
- `anthropic.go:113-118`、`stream_anthropic.go:312-313`、`complete.go:207`：`ThinkingBlocks` 往返、`Credits`。
- `stream_openai.go:387-410,680`：断流不再合成 `Finish(stop="")`。

**已登记值差**（`contracts/sse-frames`）：`llm_turn_complete.model` Python 发 `openai/<model>`，Go 发配置原文；`iteration` 计数见 §2.14。这不影响请求本身，但下游若用 model 字符串做键，两侧记录不可合并——`docs/parity-analysis-20261124.md` §2.3 已建议升级为待确认语义项。

### 2.3 pipeline ↔ internal/pipeline —— 结构对齐，行为对拍薄弱

✅ `internal/pipeline/builtins.go` 的 7 个 stage 与 Python `pipeline/stages/` 一一对应；A18 的 skill watcher（`skill_watcher.go`）、订阅 token 回退（`subscription_test.go`）、`accounts_prompt`（`accounts_prompt.go`）、MCP stage worker 工具面均已接线。

◇ 仍缺的是**行为级对拍**：该包 `parity_refs=0`，没有「两侧同输入 → 同输出」的测试，目前只有结构/单测证据。属于验证缺口，不是已知功能差异。

### 2.4 schemas / config / rate_limiter / logging —— 旧 A 项已闭合或已登记

- A19 全部闭合：datetime 用本地 `isoformat` 语义（`schemas/parity_test.go:11-43`）、`started_at` 默认 now（`run_test.go:191-210`）、显式 0 用 `confidenceSet`/`prioritySet` 记录（`decision.go:41-105`、`agent_config.go:87-189`）。
- A20 闭合：`HIVE_HOME` 展开、`JSONInt` 整数/整值浮点语义、`RuntimeConfig` 聚合（`internal/server/runtime_config.go`）。
- 配置面：`contracts/config-keys.json` 131 aligned / 4 go_only / 1 go_partial / 1 unread；4 个 go_only 均有锚点。
- logging：`internal/logging/logging.go:1-50` 自述 `[LEVEL]`、`LOG_FORMAT=json`、trace 上下文为 Python-only，已登记在 `observability-surface-diff.md`。

**但 D-2 就在 config 读取层**（`server/chat_memory_wiring.go:308`）：见 §4。

### 2.5 host/colony ↔ colony+host+tracker —— 主体一致，pivot 门禁仍缺

✅ 本轮确认已修：
- P0-1：`runtime_worker_lifecycle.go:187-210` 合成 `partial` + `data.no_explicit_report`；`worker_completion_test.go` 覆盖。
- P0-2：`tracker/tools.go:842-1092` 改为「global 为 queen-only，且已接云客户端」，不再「可用但恒失败」。
- P0-19：`runtime.go:1298-1310` 在调度前检查 `DispatchBlocked`；`worker_surface.go:348-351`。
- P0-20：`runtime.go:91-96,144-149,271` 的 `Integrations` / `BrowserProfile` / `connectedBrowserProfiles` 已进入 spawn。
- A21~A26：`runtime_publish.go:105-139`、`worker_loop_config.go:68`；`WorkerScheduler` 文件已不存在（`internal/colony` 无 scheduler）。
- A13/A14：`resources.go` 的 cpu_pct/darwin 口径、`cron.go:236-284` 的 400 年完整日历扫描。

⚠ **仍未闭环**（`docs/colony-pivot-gating-gap.md:56-90`，2026-11-24 复核）：`internal/server/chat_colony_dispatch.go` 的 `sinkColonyPivot` 无条件放行，未读 `ForkKickoffPending` / `HasPendingColonyPivot()`。后果：刚 fork 的 colony 在合成 kickoff 轮可再次 pivot（链式分叉），同一 session 连续调用会静默覆盖 stash。机制（sink 否决）已有测试，缺的是生产接线。

### 2.6 agents/queen + memory + soul —— queen 逐字节，memory/soul 旧 P0 已修

- queen：13 个 YAML 逐字节一致（旧报告 67,014 B）；8 段提示与两相位组合逐字一致。
- P0-21：`memory/reflection.go:644-645,683-684` 已含 `author/learned/confirmed`、owner 不可改、删除留理由三段（与 Python `reflection_agent.py:566-571,605-607` 对齐）。
- P0-22：`soul/probes.go:173` 已注入 `<recalled_memories>`；`cli/loader_soul_daily.go:53-72` 已按 `worker_llm` 槽选模型。
- A27：`memory/reflection.go:489-498` 的 `ReflectionLoopAt` 接受 `now`。
- A28：`memory/recall_counts.go:51-88` 已按字符（码点）计数。
- A29：`cli` 每日首跑时机已对齐（见 loader 技能面）。
- A15/A30/A31 是当前**唯一**被登记为「有意保留」的三项（`alignment-differences.md` §7）。

### 2.7 credentials / skills / loader / MCP —— 修复与已登记并存

✅ P0-4/5：`credentials/adapter.go:167-235` 已是 encrypted-primary + env fallback 的 composite；`server/routes_credentials_local.go:189-199` 在 provider 有 checker 时跑健康检查。
✅ A32/A33/P0-9：`mcpregistry/registry.go:647-660` 保留文件顺序；`nativecli/jsonrpc.go:12-14,155-166` 用 `2025-11-25` 并读取服务端返回；`registry.go:855-890` 对无时区 `last_fetched` 做原地修复（避免 Python 侧 TypeError 崩溃）。
✅ skills watcher、A30 安装路径校验（有意保留）、A31 YAML/对象形扩展（有意保留）。
◇ 未移植（已登记）：OAuth2 provider 家族（4 文件 1,148 行）、`credentials/setup.py` 的会话式凭据向导、`tools_ga_migration.py`、Aden 云端 token 拉取（客户端已移植，生产 resync 仍走本地默认）。

### 2.8 server / session / sessionreport —— 路由全接线，但有两处实质缺陷

✅ 本轮确认：
- `app.go:255` 已接 `MessageRouteDeps.BuildLLM`；`:323-324` 已接 `ValidateProviderKey`、`RefreshQueenIdentity`；`:302` 已接 `RefreshListeners`。
- `routes_queens_sessions.go:24-38` 的 `queenLiveDM` 已排除 `Channel()` 与 `SupersededBy`。
- A17：scaffold 与 queen-mail 顺序已按配置序（`routes_colonies_test.go`、`queenmail/config_order_test.go`）。
- `GET /api/health/resources` 已接 `ResourceSnapshot`（`routes_app_extra.go:161-200`），旧「形状不同」的声明已过期。
- `/colony/skills`、`/colony/tools` 的无 colony 分支与 Python 相同（均返回空列表，`routes_colony_workers.go:571-600` vs `routes_colony_workers.py:623-643,681-693`）；colony session 通过 `bindSessionColony` 绑定 host（`cli/loader.go:603-640`），旧 api-contract-diff 的 3 条 runtime-state-gap 已不成立。

⚠ **D-1**：`server/profile.go:273` 仍用 `os.WriteFile` 裸写 `user-profile.md`，绕过 `memory.Write`（`memory_log.go` 已有 `KeepAuthor` 参数）。丢失 `author/learned/confirmed`、`log.jsonl` 历史、4KB 上限与 owner 守卫。详见 §4。
⚠ **D-2**：`server/chat_memory_wiring.go:308` 的 `positive()` 复用 `toFloat`，接受 `true`/`"2"`/`2.0`，Python 只接受整数。详见 §4。
◐ SSE 已登记值差：每回合信封（Go 多 36 帧）、`iteration` 计数（Python 会话累计 vs Go 每回合）、`model` 前缀、`context_usage` 五字段、DELETE 停机尾帧（`docs/api-ws-golden.md:75-76`）。这些对普通前端可接受，但**按帧类型 switch 的客户端**会看到不同默认分支。

### 2.9 storage / tasks / maintenance / sentinel / global_db / utils

✅ P0-10：`tasks/session_tools.go:356-401` 把空 `goal` 归一为 nil（不再清锚）；非法 status 被拒（`tasks/store.go:266`、`tasks/tools_test.go:772`）。
✅ A36：`maintenance/janitor.go:90-110,217` 的 server marker/report、`tasks/reminders.go:441`、`retention.go:1277` 均为 0600。
✅ A37：`pyenv.ParseInt` 已复用 Python `int()` 的下划线/空白语义（`maintenance/config.go:147-153`）。
◐ 未登记加固：`sentinel/store.go:201,467` 把非法 colony id 折叠到 `__invalid__`（Python 无校验）；`sessionreport` 增加 unsafe-id/symlink/超大二进制防护。方向是安全，但未进差异台账。
⚠ 未移植（已登记）：`global_db/cli.py` 6 子命令、`utils/python_env.py::drop_launcher_pythonhome`（Windows+uv）、`utils/task_registry.py`。

### 2.10 tools / integrations / frontend

✅ 会话面工具：`contracts/tool-definitions.json` 的 `live_recheck` 为 **description 48/48 逐字、schema 归一化 48/48**；raw 40/48 仅数值字面量与 `session_cwd` 表示差（round 9）。
✅ A34：6 个 REST 集成已加 `shapes_*.go` 信封（如 `shapes_github.go:1-50` 与 `github_tool.py:100` 的 `{"success": true, "data": …}` 对齐）。
✅ A35：csv_append 语义已修（commit `f0c11b801`）。
✅ P0-8：`tools/integrations/pdf/pdf_read.go:125-129` 已真正调用 `pdfOpenPassword`，错误文案为「wrong password or no password supplied」。
◐ 集成体量：上游 103 模块 / 865 actions；Go 102 模块 / 854 actions + senders 9 = 863；唯一缺口 `csv_sql`/`excel_sql`（DuckDB/cgo，有意排除）。102 个模块中 A12 / B91 / C0 / D1 / E0，**91 个未用真实凭据验证**。
⚠ 模型面降级（已登记）：`collect_result`、`credentials` 在 Go 广播但执行返回 `not_implemented`（`cli/tool_surface_flat.go:175-176,542-556`）；`suggest_colony` 在 flat CLI 面同样降级，但在活会话 loop 中被拦截器真正实现（`agentloop/colony_dispatch.go:29-157`）。
◐ 前端：Python 233 个源文件全部存在于 Go；167 字节相同、66 有差异。`api/types.ts` 与 `lib/chat-helpers.ts` 的差异是 Go 新增 `payment_required` 事件处理与少量附加字段；其余主体为 `useI18n()` 包装。A39 的 ghost 路由（Go 渲染 not-found vs Python 永久 Connecting）与 7 个 i18n 缺键仍未见登记。

---

## 3. 仍未闭环的实质差异（按严重度）

| # | 面 | 差异 | 影响 | 证据 | 状态 |
|---|---|---|---|---|---|
| **D-1** | server/memory | `profile.go` 裸写用户资料，绕过 `memory.Write` | 丢失 `author/learned/confirmed`、`log.jsonl` 历史、大小上限、owner 守卫；每次保存设置都是无痕全量覆盖 | `server/profile.go:273`；`memory/memory_log.go:85-87,321-386`；Python `routes_config.py:748` | **未修** |
| **D-2** | server/config | `memory_reflection.every_turns/long_every` 接受 `true`/`"2"`/`2.0` | 反射频率可被静默放大至 6 倍（每轮跑模型），无告警 | `server/chat_memory_wiring.go:308`；Python `config.py:1040` | **未修** |
| S-1 | 生态 | 无 Go 公共 SDK（全 `internal/`） | 衍生项目无法 `import` Go 版，只能作为二进制分发 | `go-hive/go.mod`；`ls go-hive` 无公开包 | 未修（结构性） |
| S-2 | colony | `sinkColonyPivot` 无状态级否决 | 刚 fork 的 colony 可链式再 pivot；同 session 连续调用静默覆盖 stash | `server/chat_colony_dispatch.go:20-31`；Python `queen_orchestrator.py:50-64` | 未修 |
| S-3 | channels | Go 只支持 stdio 插件，不加载 Python `hive.channels` entry points | pip 安装的频道插件在 Go 端口不可用 | `internal/channels/host.go:143`；Python `server/channels.py:3-43` | 未修（已登记为宿主差异） |
| V-1 | 验证 | 写操作对拍覆盖 19/134 = 14.2% | 写路径一致性主要靠单测注解，不是双跑证据 | `docs/parity-analysis-20261124.md` §2.2 | 验证缺口 |
| V-2 | 验证 | `pipeline` 无行为级 cross-check；91 个集成无凭据；Windows/真实 MCP 未验 | 不能据此宣称「已验证一致」 | 同上 §4.6 | 验证缺口 |

## 4. 已登记/有意保留的差异（不算缺陷，但必须知道）

| # | 面 | 差异 | 登记处 |
|---|---|---|---|
| A15 | credentials | 目录/文件 0700/0600 + 原子写；index 损坏从 `.enc` 重建 | `alignment-differences.md` §7 |
| A30 | skills | `skill install` 拒绝越界名称；`--subdir` 限制在 clone 内 | 同上 |
| A31 | agents | worker 定义支持 YAML/对象形 tools/node_type 等扩展 | 同上 |
| E-1 | SSE | Go 每回合 envelope（execution/node_loop）多 36 帧 | `api-ws-golden.md` |
| E-2 | SSE | `iteration` Python 会话累计、Go 每回合 | 同上（declared） |
| E-3 | SSE | `llm_turn_complete.model` 前缀差 | 同上（declared） |
| E-4 | SSE | DELETE 停机尾帧 `loop_state_changed` | `stop-tail-informational` |
| E-5 | logging | `LOG_FORMAT=json`、`[LEVEL]`、trace 上下文 Python-only | `observability-surface-diff.md` |
| E-6 | 图引擎 | `orchestrator`/`node_worker`/`edge`/`agent_host` 整体 out_of_scope；Go 用 colony+agentloop 双运行时 | `migration-known-gaps.md` §4 |
| E-7 | 云 | `streamtoken_refresh.py`、Aden 云端 token 拉取无 Go 实现 | 已登记 |
| E-8 | 测试 | `framework.testing` 7 文件未移植 | `unported-triage.md` |
| E-9 | CLI | `global-db` 6 子命令未移植 | 已登记 |
| E-10 | 工具 | `collect_result`/`credentials` 降级为 not_implemented | `migration-known-gaps.md` §3 |
| E-11 | 前端 | 66 个文件有差异（i18n 包装为主）；ghost 路由/i18n 缺键未登记 | 本报告 §2.10 |
| E-12 | 表示层 | 数值字面量 `25` vs `25.0`、`session_cwd`、部分时间格式 | `tool-contract-diff.md`、`storage-contract-diff.md` |

## 5. 本轮复核方法与局限

- 直接读码复核：`profile.go`、`chat_memory_wiring.go`、`adapters_colony.go`、`app.go`、`agentloop/*`、`colony/*`、`memory/*`、`soul/*`、`mcpregistry/*`、`tools/integrations/pdf|shapes_*`、`sessionreport/*`、`triggers/cron.go`、`logging/*` 等；每处结论均有 `file:line`。
- 契约复核：`contracts/api-routes.json`（missing_effective 0、method_mismatch 0、5 条标注扩展）、`cli-surface.json`（probe/battery/text drift 全 0）、`tool-definitions.json`（live_recheck 48/48）、`config-keys.json`（131 aligned）、`env-vars.json`（84 共有 / 68 aligned）。
- 未运行：整树 `go test ./...`、真实第三方集成、真实 MCP server、Windows 实机、前端构建与浏览器回归。因此本报告不宣称这些面「已验证」。
- 与本报告冲突的旧结论：旧报告 P0-1…P0-22、A1-A14、A16-A29、A32-A38 的大部分「未登记/未修」状态**已被本日后续提交覆盖**；如需引用旧编号，请先按本文件 §2 的状态表核对。
