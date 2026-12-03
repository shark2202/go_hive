# go_hive ↔ Hive 对齐状态报告（2026-11-29）

> 快照：HEAD `115a52186` · 日期：2026-11-29
> **2026-11-30 13:35 合并后追记**：G2 死代码清理与 C12 收口已合并并通过 full CI。当前 **full CI wave-110 @ `15a97f68e` RC=0**（7,046 tests、parity refs 7,979/0、staticcheck 369 new0、deadcode 433 new0、gosec 774 new0、compat 13/13、C12 242/21/10/0（31 条残余：graph_era 15 / surface_reexport 7 / dead 6 / call_chain 0 / reference_no_op 3 / true_gap 0）、arch 314 edges、consistency 322/34/0）。G2 Go dead code 已删除，Python 参考按 scope 保留；当前 HEAD 是 docs-only。
> **2026-11-30 lane/events-frontend-consumers 追记**：两个无前端 handler 的事件已按产物分类 —— `tool_call_replay_detected` = `frontend_noop`、`execution_resurrected` = `out_of_scope`，product 前端缺口 0；分类由 `gen_coverage_registry.py` 机器校验（noop 必须不在默认 SSE 面，out_of_scope 必须无 Go emitter）。事件口径不变：77 个事件、65 ported / 11 partial / 1 const_only、emitter missing 11（product 0）。
> 口径：以生成物（`consistency-matrix.json`、`contracts/*.json`）为准；本次复算了证据链、coverage registry、一致性矩阵与 full `make ci`，**未重跑** e2e / 真实网络。工作区仍有与本报告无关的未提交文件；full CI 的代码点是 `115a52186`。
> 性质：状态报告，不是等价证明。生成物与本文冲突时，以生成物为准。
>
> **核验记录（2026-11-29，HEAD `115a52186`，历史快照）**：`gen_coverage_registry.py --check`、`make -C go_hive/go-hive consistency-matrix-check`、`verify_consistency_evidence.py --codegraph --check` 均通过；full `make ci` **RC=0**，7,027 tests，staticcheck 369 / new 0，deadcode 440 / new 0，gosec 774 / new 0，compat 13/13，arch 106 packages / 312 edges，C12 239/24/10/0。C12 后续已更新为 242/21/10/0、residual 31、true_gap 0（见 3.7）；当前 coverage 为 65/11、emitter missing 11、frontend missing 2。`tools_config_changed`、`worker_colony_loaded` 已修复；`credentials_required` 经复核为参考侧不可达，不能伪造 emitter。

---

## 0. 结论

**尚未整体对齐，但差距是可枚举、可判定的。**

- 对外硬不变量 **12 条中 3 条 `aligned`**（CLI、静态提示词、skill 扫描契约），**8 条 `partial`**，**1 条 `not_frozen`**（worker prompt 动态装配）。
- 默认可观察路径大体对齐：HTTP 有效缺失 0、CLI 74/74、内置 Skill 逐字节一致、MCP 默认裸名一致、SSE 帧 42/42、迁移 v1/v2/v3 通过。
- 剩余缺口集中在三类：**事件 emitter（11）**、**env 解析（6）**、**configuration 的 mcp 4 键**、**工具 live 面**；存储生命周期 F1–F8 已于 2026-11-30 逐条收口。
- **行为等价尚未成立**：一致性矩阵自述 behavior 轴 “execution is not re-run by this generator”，只有少量概念流场景有双侧实跑。
- **证据链本身是干净的**：321/321 证据 OK、34 行、0 悬空引用，`consistency-matrix-check` 通过。这只证明“账本自洽”，不证明“实现等价”。

---

## 1. 判定口径

沿用 `alignment-goals.md` 的判定线：

> 模型 / 客户端 / 持久化数据 / CLI 任一方可观测的差异 → 必须逐字一致或显式登记；四者都观测不到的 → 内部实现自由。

状态含义（`contracts/invariants.json`）：

| 状态 | 含义 |
|---|---|
| `aligned` | 当前证据支持在声明范围内一致 |
| `partial` | 存在可观察差异或未验证项，明细见 `current` / `evidence` |
| `not_frozen` | 规则尚未形成契约，**不得计入验收** |
| `unverified` | 有定义但缺少可复算证据 |

**不采用的判据**：AST 覆盖率、代码行数接近、图“看起来一样”。AST 只作为移植覆盖与导航证据。

---

## 2. 总表

| 面 | 当前实测 | 判定 |
|---|---|---|
| HTTP API | Python 222 / Go 226；有效缺失 **0**；method mismatch **0**；1 条由 alias 服务；Go 扩展 5 条 | 基本对齐（带登记扩展） |
| CLI | 74/74 路径；probe drift 0；text diff 0 | **aligned** |
| 内置 Skill | 25 文件逐字节一致（229,354 B） | **aligned** |
| SSE / WS 事件 | 事件名 77/77；ported 65、partial 11；emitter missing 11（全部有分类，product 0）；frontend missing 2（frontend_noop 1 / out_of_scope 1，product 0） | **partial** |
| 工具定义 | Python 59 / Go 149；shared 46；Python-only 13；Go-only 103 | **partial** |
| env | Python 90 / Go 126；common 83；Python-only 7；Go-only 43；parse 差异 4 | **partial** |
| configuration.json | 137 键 / 22 sections；aligned 131、go_only 4、go_partial 1、unread 1 | **partial** |
| 存储 / 生命周期 | storage-verbatim v1 20/20、v2 59/59、colony-fork 32/32、probes 14/14（2026-11-30 lane 树复跑）；G2 v1-rich 50/50、v2-rich 99/99；F1–F8 已收口 | **partial**（SC-02..07 残余） |
| C12 模块账本 | 273 = 241 ported / 21 partial / 11 out_of_scope | **partial** |
| Prompt / Skill 扫描面 | worker 动态装配 not_frozen；skill 扫描规则已由 `contracts/skill-discovery.json` 冻结 | **partial** |
| MCP | 默认裸名、握手、tools/list/call、schema 透传已双跑；第三方 server 未全面验证 | **partial** |

---

## 3. 逐面差异

### 3.1 HTTP API

- 参考 222 条，Go 226 条；有效缺失 **0**，方法不匹配 **0**。
- Python `DELETE /api/sessions/history/{session_id}` 由 Go 兼容别名 `DELETE /api/sessions/{first}/{second}` 服务。
- Go 扩展 5 条（均已登记）：
  - `POST /api/mcp/reload`
  - `GET /api/sessions/{id}/reminders`
  - `DELETE /api/sessions/{id}/reminders`
  - `POST /api/skills/reload`
  - `DELETE /api/sessions/{first}/{second}`（兼容别名）
- 证据：`go_hive/contracts/api-routes.json`、`go_hive/docs/api-contract-diff.md`。

### 3.2 事件面（WS / SSE）

- 事件类型 77/77 存在；ported 65、partial 11。
- **11 个事件只有 Go 常量、没有生产 emitter**：

  `credentials_required`、`execution_resurrected`、`goal_achieved`、`missed_triggers`、`session_snapshot`、`state_conflict`、`stream_started`、`stream_stopped`、`task_list_reattach_mismatch`、`task_list_reset`、`trigger_available`

- **2 个事件无前端 handler，已逐个分类，product 前端缺口 0**：
  - `tool_call_replay_detected` = **frontend_noop**。参考前端 `core/frontend` 同样没有消费方；该事件不在 Python `DEFAULT_EVENT_TYPES` 也不在 Go `defaultSessionEventTypes`（两侧各 49 条、集合一致），默认 `/sessions/{id}/events` 订阅既不在 live 过滤里放行、也不在 `sessionEventsReplayTypes` 里回放。loop 的产品行为（warn 后仍然执行）通过既有 `tool_call_completed` 链路随工具结果到达前端（`terminal_*` / `chart_*` pill 还会展示结果文本）；为它单独加 toast/pill 没有上游依据，属于产品发明，因此登记为 noop 而不是硬造 UI。
  - `execution_resurrected` = **out_of_scope**。graph-era 事件，唯一生产点是 Python graph 执行器（`execution_manager.py`），Go 没有 graph host、也没有 emitter，同样不在默认 SSE 面；不伪造 emitter。
  - 分类由 `gen_coverage_registry.py` 机器校验：`frontend_noop` 必须不在默认 SSE 面，`out_of_scope` 必须没有 Go emitter；任一条不成立（例如事件后来进了默认面）即 generation 失败，需重新复核。
- **逐个分类结果**：
  - **synthetic SSE（2）**：`session_snapshot`、`trigger_available`。Go 在 `chat_routes.go` 直接构造并投递帧，不是 bus `Publish`；应修 coverage 检测口径，不应算产品缺口。
  - **graph-era / out_of_scope（3）**：`execution_resurrected`、`stream_started`、`stream_stopped`。Python 生产点只在 `execution_manager.py` 的图执行器；Go 没有 graph host，登记为范围外。
  - **参考侧无生产者（5）**：`goal_achieved`、`state_conflict`、`missed_triggers`、`task_list_reset`、`task_list_reattach_mismatch`。全仓只有 `event_bus.py` 常量或 `routes_events.py` replay allowlist，没有实际 `Publish`；登记为 no-producer，不伪造 emitter。
  - **参考侧不可达（1）**：`credentials_required`。Python 只有 `run_worker` 的 `_preflight_credentials` 外层 `except CredentialError` 会发布，但该 helper 内部 catch 所有异常并只处理 TimeoutError，生产不可达；Go 也没有 `run_worker` preflight。不能为它硬造 emitter。
  - **已修复（2）**：`tools_config_changed`、`worker_colony_loaded`。已各增加生产发布与测试，coverage 已转为 `ported`。
- `phase_gates.port_ungated = 24`：24 个 phase 工具未经过闸门；`phase_gates.missing = 1`。
- 不能按“事件常量存在”算对齐；必须同时有 emitter 与消费方。消费方缺口同样按 `frontend_noop` / `out_of_scope` / `true_gap` 分类，只有 `true_gap` 计产品缺口；`frontend_noop` 仅限默认 SSE 面不投递、且参考前端也无消费方的事件。
- 证据：`go_hive/docs/coverage-registry.json`、`go_hive/docs/sse-payload-parity.md`。

### 3.3 工具定义

- 参考 59 个工具，Go 侧 149 个（含 action 分组与集成目录）；shared 46、Python-only 13、Go-only 103。
- **Python-only 13**：

  `collect_result`、`credentials`、`csv_sql`、`get_playbook_status`、`get_worker_status`、`inject_message`、`list_playbook_runs`、`run_worker`、`search_tools`、`sentinel_setup`、`stop_playbook`、`stop_worker`、`suggest_colony`

- **Go-only 103**：主要是 `go:catalogue` 的集成工具目录（airtable、github、slack 等），属于工具分层差异，不等于默认模型可见面多出 103 个。
- **live recheck（48 个在场工具）**：
  - description **48/48 逐字一致**；
  - input schema 原始 **40/48**，归一化后 **48/48**；
  - 8 条 raw 残差仅为表示差：数值字面 4 条（`attach_file`、`pdf_read`、`terminal_job_logs`、`terminal_pty_run`）+ 参考层 `session_cwd` 4 条（`edit_file`、`read_file`、`terminal_job_start`、`terminal_pty_open`）。
  - 7 个工具不在 section C 的 live 捕获中：`ask_user`、`collect_result`、`credentials`、`csv_sql`、`search_tools`、`sentinel_setup`、`suggest_colony`；需按运行时层单独核对。
  - **2026-11-30 lane-tools-p0 归类**：13 个 Python-only 全部有唯一判定 —— 7 个 lifecycle = **ported**（registry 定义 + 相位门，`colony/playbook_tools.go`、`server/queen_lifecycle_tools.go`、`colony/queen_tools.go`）；6 个 standalone（`ask_user`、`collect_result`、`credentials`、`search_tools`、`sentinel_setup`、`suggest_colony`）= **ported**（flat 默认面定义 + loop/chat runtime/catalogue 执行）；`csv_sql` = **out_of_scope**（upstream 默认 disabled，DuckDB/cgo 未移植）。section C 的 `live_missing` 7 是 registry 口径，不是模型可见缺口；model-visible **true gap = 0**。证据：`docs/tool-p0-classification.md`、`docs/tool-p0-classification.json`、`docs/tool-contract-diff.md §20`。
- **口径警告**：`tool-definitions.json` 的 `statistics` 仍记录 round-1 快照 `description_different=25 / schema_different=30`；同一文件的 `live_recheck` 才是当前值（48/48、40→48/48）。`INV-TOOL-01.current` 已于 2026-11-29 改用 `live_recheck`，不再引用旧 25/30 作为当前验收数。
- 证据：`go_hive/contracts/tool-definitions.json`、`go_hive/docs/tool-contract-diff.md`、`go_hive/docs/tool-contract-recheck.json`。

### 3.4 环境变量

Python 90 / Go 126；common 83；aligned 69。差异分三类：

**(a) Python-only 7 个**（GCU 平台，无 Go 读取点）：

`HIVE_GCU_MEMTRACE`、`HIVE_GCU_MEMTRACE_FILE`、`HIVE_GCU_MEMTRACE_FRAMES`、`HIVE_GCU_MEMTRACE_INTERVAL_S`、`HIVE_GCU_MEMTRACE_TOP`、`HIVE_GCU_SCREENSHOT_CONCURRENCY`

**(b) Go-only 43 个**，例如：`HIVE_AST_ANALYZE`、`HIVE_HTTP_TOOLS`、`HIVE_BROWSERBRIDGE_HTTP`、`HIVE_MCP2CLI`、`HIVE_PYTHON`、`HIVE_CONTINUE_NUDGE_*`、`HIVE_LLM_STREAM_*`、浏览器与验证脚本开关等。必须逐项登记为扩展，不能整体算对齐。

**(c) 4 个真实解析差异**：

| 变量 | Python | Go | 可观察后果 |
|---|---|---|---|
| `HIVE_BRIDGE_PORT` | `int()` | string | 非数字输入的失败方式不同 |
| `HIVE_DESKTOP_MODE` | 任意非空字符串为真（`"0"` 也 True） | 仅 `"1"` 为真 | 设为 `0` 时两侧行为相反 |
| `HIVE_MAX_ITER` | string | int | 非法值处理不同 |
| `HIVE_PAST_RECALL_TIMEOUT` | 空/坏值抛 `ValueError` | 3s fallback | 非法值回退不同（已登记） |
| `HIVE_SPLIT_WORKER_EVENTS` | bool deny-list（0/false/no/off） | string switch | 大小写/未知值处理不同 |
| `HIVE_STORAGE_PATH` | string | helper/string | 空值/空白处理可能不同 |
| `HIVE_PAST_RECALL_TIMEOUT` | 默认 `"3"`、float | 默认 `""`/`"3"`、float+string | 缺省与非法值路径不同 |

**P0 处置（2026-11-30）**：`HIVE_SPLIT_WORKER_EVENTS` 已在 Go 生产代码对齐（去掉 trim，只接受大小写不敏感的 `1/true/yes`）；`HIVE_MAX_ITER` 的 padded/sign 解析已对齐，零值与非 ASCII 数字保留为登记差异；`HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`、`HIVE_STORAGE_PATH`、`HIVE_PAST_RECALL_TIMEOUT` 以双侧锚点 + 理由登记。逐项 reference/Go 锚点、理由与测试见 `go_hive/contracts/env-vars.json` 的 `p0_residuals` 与 `go_hive/docs/env-config-contract-diff.md` §1.3。

- 证据：`go_hive/contracts/env-vars.json`、`go_hive/docs/env-config-contract-diff.md`。

### 3.5 configuration.json

- 137 键 / 22 sections；aligned 131、go_only 4、go_partial 1、unread 1。
- **go_only 4**：`mcp.enabled`、`mcp.namespace`、`mcp.timeout_seconds`、`mcp.servers`。
- **go_partial 1**：`channels.<name>.enabled`。
- **unread 1**：`created_at`（不得算读取成功）。
- 边界规则 9 条，证据：`go_hive/contracts/config-keys.json`。
- **P0 分类（2026-11-30）**：上述 4 个 `mcp.*` 固定为 `go_only` / 支持台账 `go_extension`（Go 扩展，不删除）；`channels.<name>.enabled` 固定为 `go_partial` / `partial`（Go 以子进程承载渠道，进程边界差异见 `docs/configuration.md`）；`created_at` 固定为 `unread` / `unread`，任何情况下不计入 `aligned` 或读取成功。`check_env_config_contract.py --check` 会拒绝这三类分类漂移。

### 3.6 存储与生命周期

- 已通过（2026-11-30 在 lane 树复跑）：storage-verbatim v1 **20/20**、v2 **59/59**、colony-fork **32/32**、probes **14/14**；G2 v1-rich **50/50**、v2-rich **99/99**；凭据双向互读 PASS；真实 Go `serve` 启动迁移（v1/v2）、二次启动幂等、只读 home 失败注入均 PASS；SC-06 进程内 sidecar 28/28 API 检查 PASS；2026-12-02 `lane/storage-sc06` 再以真实 Python/Go `hive serve` 同一临时 home 双跑 **34/34**、0 字段/文件/SQLite 差异，并修复 colony session 目录（`e2e-assets/storage-sc06-api/`）。
- **F1–F8 已逐条收口（2026-11-30）**：F1/F2/F5/F6（`.play.py` 镜像）/F7/F8 为 **fixed**；F3 启动引导文件集合不同为 **intentional-reliability-difference**；F4（`session.Store.Create` 预建 helper）与 `runs.jsonl`（Python graph 运行时写、Go 只读）为 **reference-no-op**。无 **true-gap**。逐条锚点、命令与原始结果见 `go_hive/docs/reports/storage-lifecycle-closure-20261130.md`。
- **P0-G2-1**：已按 2026-11-23 决策 A 关闭（保持 Go `$HIVE_HOME/exports` 基准，登记 Python CWD 差异）；本节不重开 G2 验收记录。
- 残余：SC-02/03/04/05/07 仍按 storage-compat 登记（排版/时间戳/权限/空值/scaffold 附加目录）；SC-06 已闭环，不并入 F1–F8。
- 证据：`go_hive/docs/storage-compat.html`、`go_hive/docs/reports/storage-lifecycle-closure-20261130.md`、`go_hive/docs/g2-lossless-replacement.html`。

### 3.7 C12 模块账本

273 个上游单元 = **241 ported / 21 partial / 11 out_of_scope / 0 unported**（`contracts/module-inventory.json`，C12 `--check` PASS）。

**32 条残余已全部给出唯一处置**（每条账本 entry 带 `residual{kind,python_anchor,go_anchor,reason}`；逐条锚点见 `go_hive/docs/reports/c12-residual-disposition-20261130.md`）：

- 32 条残余全部有唯一 verdict：`call_chain` 0、`surface_reexport` 7、`dead` 7、`graph_era` 15、`reference_no_op` 3、`true_gap` 0。

| verdict | 数量 | 含义 | 动作 |
|---|---:|---|---|
| `graph_era` | 15 | 只服务 Python 图执行宿主（Go 不实现） | 关闭；10 条 out_of_scope + 5 条 partial 的图侧残余 |
| `surface_reexport` | 7 | 仅包 `__init__`/re-export 面 | 关闭，无排期缺口 |
| `dead` | 6 | 死代码/重复定义/无独立行为 plumbing | 关闭；可另行清理 |
| `call_chain` | 0 | Go 有对应物，剩余分支/协议未接线或有界差异 | 无 |
| `reference_no_op` | 3 | 参考侧本身 no-op/逐字重复/schema-only | 关闭，Go 无工作可做 |
| `true_gap` | 0 | 无 | 无 |

**21 个 partial 逐条 verdict**：

| 模块 | verdict | 一句话依据 |
|---|---|---|
| `tasks/scoping.py` | `dead` | G2 删除唯一非测试 caller 后，scoping helpers 仅测试可达；无 live 行为缺失，但不能声称 ported |
| `tasks/tools/colony_tools.py` | `dead` | 未注册 Go colony_template_* 死代码已删除；Python 参考按 scope 保留，C12 为 dead residual |
| `agents/queen/config.py` | `dead` | 模型回退已移植；RuntimeConfig/AgentMetadata 无运行时调用方 |
| `cloud_sync_hooks.py` | `reference_no_op` | 本检出无 `framework.cloud_sync`，import 异常吞掉即 return；Go nil seam 同为空转 |
| `credentials/setup.py` | `graph_era` | `load_agent_nodes` 已接 check-agent；交互式 session 仅 graph loader 可达，`run_credential_setup_cli` 无 caller |
| `credentials/validation.py` | `graph_era` | 核心校验已移植；setup-session 仅 graph loader；`compute_unavailable_tools` 唯一 caller 是 graph legacy queen 工具 |
| `host/execution_manager.py` | `graph_era` | 仅 chat turn emitter 片段；图执行主循环/checkpoint/node_worker 未移植 |
| `host/isolation.py` | `graph_era` | 仅保留 IsolationLevel 字符串字段；三值校验/缓冲语义属图宿主 |
| `orchestrator/goal.py` | `reference_no_op` | 与 `schemas/goal.py` 逐字重复；Go 只有一份 `schemas/goal.go` |
| `orchestrator/node.py` | `graph_era` | `find_json_object` 已移植；NodeSpec/NodeContext/节点语义属图模型 |
| `schemas/goal.py` | `reference_no_op` | weight=0/context 键序/id 校验已对齐；仅 Go metric 执行的 Parity-exempt 扩展 |
| `tasks/tools/register.py` | `dead` | Go `RegisterTaskTools` 无 caller；注册行为由 3 个 Go bindings 承担 |
| `tools/queen_lifecycle/context.py` | `dead` | Python dataclass 无独立行为；Go 用 `QueenLifecycleBinding` 方法接收者 |
| `agents/__init__.py` | `dead` | `list_framework_agents` 全库无 caller；Go 不扫目录枚举 |
| `agents/queen/__init__.py` | `surface_reexport` | 纯 re-export；Go queen/colony 包导出顶替 |
| `credentials/__init__.py` | `surface_reexport` | 纯 re-export；Go credentials 包导出顶替 |
| `host/__init__.py` | `surface_reexport` | 纯 `_EXPORTS` re-export；Go colony/eventbus 包导出顶替 |
| `llm/__init__.py` | `surface_reexport` | provider/stream re-export；Go llm 包导出顶替 |
| `orchestrator/__init__.py` | `surface_reexport` | 图类型 re-export（graph_era 家族）+ Goal 由 `schemas/goal.go` 承载 |
| `__init__.py`（root） | `surface_reexport` | 顶层 `_EXPORTS` 惰性 re-export；Go 静态包导出顶替 |
| `agent_loop/__init__.py` | `surface_reexport` | 类型 re-export；Go agentloop 包导出顶替 |

**10 个 out_of_scope 全部为 `graph_era`**：`agent_host.py`、`shared_state.py`、`preload_validation.py`、`checkpoint_config.py`、`context.py`、`edge.py`、`node_worker.py`、`orchestrator.py`、`safe_eval.py`、`validator.py`；Go 锚点统一为 `go_hive/go-hive/internal/agents/agent_spec.go:9`（loader 自述停在构造 AgentLoader/GraphSpec 之前）。

- 证据：`contracts/module-inventory.json`（32/32 条 residual）；`go_hive/docs/reports/c12-residual-disposition-20261130.md`；`scripts/check_c12_residuals.py`。

### 3.8 Prompt / Skill 扫描面

- **INV-PROMPT-02（已收口，2026-11-30）**：worker/colony 通用 system prompt 动态装配已按上游 `build_system_prompt_parts_for_context` 对位：`runWorker` 建/恢复会话时组装 identity/binding/accounts/skills_catalog/protocols/memory/focus/report_schema，每次模型调用前经 `DynamicSystemPromptProvider` 刷新（catalog reload 可到达在飞 worker）。证据：`docs/reports/worker-prompt-parity-closure-20261130.md`、`internal/colony/worker_prompt_test.go`、`internal/agentloop/prompt_refresh_test.go`。queen DM / colony-bound queen chat 的 static prompt 仍是已对位的 bypass 路径，未改动。
- **INV-SKILL-01（已冻结，2026-11-25）**：`contracts/skill-discovery.json` 冻结 6 类 scope / 9 个扫描根 / 优先级 / depth 4 / 2000 dirs / 8 个跳过目录名 / last-wins；Go `internal/skills/skill_discovery_contract_test.go` 与 Python `core/tests/test_skill_discovery_contract.py` 双侧对位。代码不读 `.gitignore`（已作为 no-op 口径写入 08 §2.5）；内置 skill 的 `location` 路径形态差异（Python 包目录 vs Go `$HIVE_HOME/cache/skills/bundled-<id>`）保留登记，不属于扫描规则缺口。

### 3.9 MCP

- 默认路径已对齐：裸名注册、握手、`tools/list`/`call`、description/schema 透传、first-wins、启停语义。
- 已登记 Go 扩展：`POST /api/mcp/reload`、`configuration.json` 的 `mcp.timeout_seconds`、可选 `mcp.namespace` 前缀模式、native mcp2cli、注册表 0700/0600。
- R1/R2（namespace 折叠不可逆、长名前缀）保留登记；R4/R5/R6 已闭合。
- 未全面验证：真实第三方 MCP server、部分 content/channel 边角。
- 证据：`go_hive/docs/reports/mcp-parity-20261125.md`、`go_hive/docs/mcp-namespace-residuals.md`。

### 3.10 差异逐项处置

| 类别 | 逐项确认 | 当前处置 |
|---|---|---|
| 事件（11） | synthetic SSE 2：`session_snapshot`、`trigger_available`；graph-era 3：`execution_resurrected`、`stream_started`、`stream_stopped`；参考侧无生产者 5：`goal_achieved`、`state_conflict`、`missed_triggers`、`task_list_reset`、`task_list_reattach_mismatch`；参考侧不可达 1：`credentials_required` | 2 个真实缺口已修复（`tools_config_changed`、`worker_colony_loaded`）；2 个 synthetic 修检测口径；3 个 graph-era 登记 out_of_scope；5 个 no-producer 登记；`credentials_required` 登记为参考侧不可达，不伪造 emitter |
| env（6） | `HIVE_SPLIT_WORKER_EVENTS` 只差 trim；`HIVE_MAX_ITER` 差 zero/negative/padded；`HIVE_BRIDGE_PORT` Python 自身 9229/14829 不一致且 invalid 抛错；`HIVE_DESKTOP_MODE` Python `bool()` vs Go `== "1"`；`HIVE_STORAGE_PATH` 是路径解析不是 parser；`HIVE_PAST_RECALL_TIMEOUT` Python invalid 抛错 vs Go fallback | **已收口**：SPLIT 在 Go 生产代码对齐；MAX_ITER 的 padded/sign 对齐，零值/非 ASCII 数字登记；BRIDGE/DESKTOP/STORAGE/RECALL 以双侧锚点 + 理由登记。逐项见 `contracts/env-vars.json` 的 `p0_residuals` 与 `docs/env-config-contract-diff.md` §1.3 |
| configuration（6） | 4 个 `mcp.*` 是 Go-only 扩展；`channels.<name>.enabled` 是 go_partial；`created_at` unread | **已逐项固定**：mcp 4 键 = `go_only`/`go_extension`（保留，不删除）；channels = `go_partial`/`partial`；created_at = `unread`，不计为读取成功；`check_env_config_contract.py --check` 拒绝分类漂移 |
| tools（13+7） | 13 个 Python-only 含生命周期/动作分组；7 个工具未进 live 捕获 | 已按模型可见面 1:1 归类：13 ported + `csv_sql` out_of_scope，true gap 0；Go-only 集成目录单独登记（`docs/tool-p0-classification.md`、§20） |
| storage F1–F8 | F1–F8 已逐条判定：fixed ×6、intentional ×1（F3 启动引导文件）、reference-no-op ×2（F4 helper、runs.jsonl）；P0-G2-1 已按决策 A 关闭 | 已收口；逐条锚点见 `go_hive/docs/reports/storage-lifecycle-closure-20261130.md`；不宣称整棵 `HIVE_HOME` 逐字节等价 |
| C12（21+11） | 32 条残余全部逐条分类：`graph_era` 15（含 10 条 out_of_scope）、`surface_reexport` 7、`dead` 7、`call_chain` 0、`reference_no_op` 3、`true_gap` 0；无未分类 `partial` | 账本每条带 `residual{kind,python_anchor,go_anchor,reason}`；`check_module_inventory.py --check` PASS（residual=32）；逐条锚点与命令见 `docs/reports/c12-residual-disposition-20261130.md` |
| prompt / skill | worker 动态装配已收口（INV-PROMPT-02 aligned）；skill 扫描规则已按 `contracts/skill-discovery.json` 冻结 | worker 装配 + 每轮刷新有真实 LLM 消息测试，queen static 路径 golden 不变；skill 扫描新增 scope 必须同改契约与两侧测试 |
| integration（866） | 866 个 MCP tool 已按源码枚举（866/866 个 `file:line` 锚点；865 provider tools + 1 manifest sentinel） | surface 已计算：`docs/integration-surface.json`、`gen_integration_surface.py --check`；逐 provider Python↔Go 行为等价仍未建立，不列入 ported/unported |
| API（5 extra） | 5 条 Go 额外路由已登记，1 条 DELETE 由 alias 服务 | 保留支持口径，不按缺失处理 |

---

## 4. 已对齐项（避免只看缺口）

- HTTP 有效缺失 0、方法不匹配 0。
- CLI 74/74 路径逐字一致。
- 内置 Skill 25 文件逐字节一致。
- SSE 帧 42/42 逐帧一致（剔除 Go 独有每回合信封后）。
- MCP 默认裸名路径一致（13 个冻结用例）。
- 工具 live 面 description 48/48、归一化 schema 48/48。
- 迁移 v1/v2/v3 每 slot 57 项 PASS；Go 写 → 旧二进制读回无写入。
- judge J2、memory notes 1.0.15 全族、崩溃恢复 7/7、SSE 53/53（订阅投递，不等于帧级 42/42）、并发 50/50 已有实跑证据。
- coverage registry 的 11 条 known gaps 全部 `fixed`、`open = 0`。
- 测试映射：7,630 条 parity refs、0 missing；当前树 7,027 个 Go 测试中 11 个无 parity ref（最近 full CI 为 115a 的 7,027）。

---

## 5. 台账口径漂移（本次已处理）

`alignment-differences.md` 是历史叙事，多个数字停留在 2026-11-23 快照，与当前生成契约不一致：

| 指标 | `alignment-differences.md` | 生成契约 |
|---|---|---|
| API Go 路由 | 225 | **226** |
| env Go 变量 | 125 / go-only 41 | **127 / go-only 43** |
| configuration | aligned 128 / go_only 4 / go_partial 4 / unread 1 | **131 / 4 / 1 / 1** |
| 工具描述差异 | live 48/48 一致 | manifest 25 条（round-1 旧快照） |

处理结果：

1. **已修** `INV-TOOL-01.current`：改用 `statistics.live_recheck` 的 48/59、48/48、40/48，旧 manifest 25/30 只保留为历史统计口径。
2. `alignment-differences.md` 仍保留历史叙事；引用其数字时必须注明快照日期，当前事实以 `go_hive/docs/consistency-matrix.json` + `contracts/*.json` 为准。
3. 本报告的 mcp 键数已由错误的 5 修正为 **4**（`mcp.enabled`、`mcp.namespace`、`mcp.timeout_seconds`、`mcp.servers`）；另有 `channels.<name>.enabled` go_partial 与 `created_at` unread，不并入这 4 键。

---

## 6. 优先级建议

| 优先级 | 事项 | 验收 |
|---|---|---|
| **P0** | 11 个事件的 emitter 或逐条登记为“无副作用常量” | `events.emitter_missing` 归零或全部带例外 |
| **P0** | 6 个 env 解析差异 | 每个变量有双侧差分用例，归一化输出 diff 0 |
| **P0** | configuration mcp 4 键 + channels go_partial + created_at unread | 逐项决定保留/移植/登记 |
| **P1** | ~~工具 live 缺口（13 python-only、7 未捕获）~~ **已完成 2026-11-30** | 13 ported + `csv_sql` out_of_scope，true model-visible gap 0；`docs/tool-p0-classification.md` |
| **P1** | ~~存储生命周期 F1–F8 + P0-G2-1~~ **已完成 2026-11-30** | F1–F8 逐条判定 + 回归；P0-G2-1 决策 A 保持 |
| **P1** | ~~`INV-TOOL-01` 与矩阵数字去旧快照~~ **已完成 2026-11-29** | `gen_invariants.py --check` PASS；`current` 已切到 `live_recheck` |
| **P2** | 系统化双侧行为差分（tool/route/CLI/场景） | 差分套件覆盖全量，diff 0 或登记 |
| **P2** | 集成面逐 provider Python↔Go parity（`tools/src/aden_tools` 866 个 MCP tool） | surface 已固定：`integration-surface.json` 逐 tool 锚点 + `--check`；需另立逐 provider 等价矩阵后才可给出 ported/unported |
| **P2** | ~~Prompt 动态装配（INV-PROMPT-02）~~ **已完成 2026-11-30** | worker/colony 装配、每轮刷新、catalog 消费者、queen static 回归均有测试；`gen_invariants.py --check` PASS |
| **P3** | 跨侧组件图/架构图结构 diff | 两侧生成器 + `--check` + 结构 diff |

---

## 7. 复算命令与证据

本次实际执行：

```bash
make -C go_hive/go-hive consistency-matrix-check
# consistency-matrix: OK (25 packages / C12 {'out_of_scope': 10, 'partial': 21, 'ported': 242})
# consistency-evidence: OK — 322 entries ({'ok': 322}), 34 rows, 0 dangling refs

uv run --no-project python3 go_hive/scripts/verify_consistency_evidence.py --check
# consistency-evidence: OK — 322 entries ({'ok': 322}), 34 rows, 0 dangling refs
```

主要证据文件：

| 文件 | 内容 |
|---|---|
| `go_hive/docs/consistency-matrix.json` | 静态 / 契约 / 行为三轴矩阵，34 行、321 条证据 |
| `go_hive/docs/consistency-evidence-report.md` | 证据复算报告（status OK） |
| `go_hive/contracts/invariants.json` | 12 条对外不变量 |
| `go_hive/contracts/api-routes.json` | 222/226 路由对照 |
| `go_hive/contracts/tool-definitions.json` | 59/149 工具对照 + live recheck |
| `go_hive/contracts/env-vars.json` | 90/126 env 对照 |
| `go_hive/contracts/config-keys.json` | 137 键 / 22 sections |
| `contracts/module-inventory.json` | 273 条 C12 账本 |
| `go_hive/docs/coverage-registry.json` | 77 事件、phase gates、known gaps |
| `go_hive/docs/integration-coverage.json` | 集成面范围 + surface 清单指针（866 tool / 锚点状态） |
| `go_hive/docs/integration-surface.json` | `tools/src/aden_tools` 逐 MCP tool 名单与 `file:line` 锚点（生成器：`gen_integration_surface.py`） |
| `go_hive/docs/alignment-differences.md` | 历史叙事与登记例外（数字需以生成物为准） |

---

## 8. 本报告不证明什么

- 不证明行为等价：full `make ci` / `parity` 已在 `115a52186` 通过，但 e2e、真实第三方网络与 behavior 轴执行重放仍未在本轮完成；behavior 轴本身不重放执行。
- 不证明 AST 或图同构：AST 只作覆盖证据；架构图目前只有 Go 单侧生成。
- 不证明未登记差异不存在：报告只覆盖已生成、已登记的面；反向审计（Go 对外面 → Python 对应）仍需单独执行。
- 不替代独立验证：所有 `aligned` 结论以其 evidence 的 producer 可复算为准。
