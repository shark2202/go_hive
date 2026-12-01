# go_hive ↔ Hive 未对齐项登记（2026-12-02）

> 代码点：`300f61f37`（2026-12-02 02:20；stats + SSE + env + event-taxonomy + config 已合并，CI wave-154 rc=0）
> 性质：未对齐项登记，不是等价证明。数字以生成物为准：`contracts/invariants.json`、`contracts/module-inventory.json`、`docs/coverage-registry.json`、`contracts/{api-routes,tool-definitions,env-vars,config-keys}.json`、`docs/consistency-matrix.json`。
> 结论：**不是完全对齐**。数据迁移在 G2 验收矩阵内通过；CLI/API 主路径基本对齐；静态结构、行为等价、CFG/DFG 未成立或未证明。G1/G2 于 2026-11-23 验收，G3 两项外部未完成。

## P1 — 真实可观察差异（需要修/查）

| ID | 差异 | 当前证据 | owner | 验收 |
|---|---|---|---|---|
| P1-STATS | `GET /api/sessions/{id}/stats`：Python 非空 stats，Go `{}` | **已修** `cb6012bc8`：colony-less queen session 渲染 ColonyRuntime baseline；api parity 中 `stats 都非空` 已过。剩余差异是 event_bus.events_by_type 多 3 个 Go-only 生命周期事件，归入 P1-EVENTTAX | lane/stats-colony | 已合并；stats 非空回归测试 PASS |
| P1-SSE | SSE 事件集合不同：Python 有 `client_reasoning`/`llm_reasoning_delta`，Go 未观测到；Go 有 `execution_started`/`execution_completed`/`node_loop_completed` | **已修** `18421e287`：chat 流式适配器转发 reasoning 事件；真实 parity 运行 Python-only SSE 类型 = **0**。剩余是 Go-only 生命周期帧，归入 P1-EVENTTAX | lane/sse-reasoning | 已合并；mock reasoning_content SSE 测试 PASS |
| P1-EVENTTAX | Go-only 生命周期事件：`execution_started`、`execution_completed`、`node_loop_started`、`node_loop_completed` | **已修并合并** `213f3e6c8`（main `7b4d0e9d8`）：Python 常驻 queen loop 与 Go 每轮有界 loop 的节奏差异，四类均为 `required-go-extension`。逐条证据（Python 等价、Go emitter、前端/服务端 consumer）登记在 `contracts/event-taxonomy/extensions.json`；`api_parity` 只接受已登记额外事件（未登记仍 FAIL，登记为每轮必发但未出现也 FAIL），`compat-check` C14 离线校验事件表与 `path:symbol` 锚点；stats 的 `events_by_type` 同样按登记表扣除。 | lane/event-taxonomy-1202 | `api_parity --skip-restart --sse-seconds 10` → `endpoints 18/18 PASS`、`flow PASS`；registry Go/frontend/pytest 测试 PASS；`sse_frames_canonical --check` PASS |
| P1-CHANNELS | `channels.<name>.enabled` 为 `go_partial` | Go 需显式 `command`/`entry_point`；Python 自动绑定同名已安装 `hive.channels` entry point；仅写 section 名时 Go 报 failed | 待派 | 自动发现语义对齐或登记为永久差异 |
| P1-PHASE | `phase_gates.port_ungated = 24`，`missing = 1` | `docs/coverage-registry.json`；工具按阶段可见性/门控语义不完全一致 | 待派 | 24 条逐条门控或登记；missing 1 补证 |
| P1-ENV | 5 个 env `parse_differs` + 1 个 default+parse；6 个 Python-only | **部分修** `a8586cce8`：`HIVE_STORAGE_PATH` 改为 Python 的 raw `os.environ` 语义（去 trim、去 `~` 展开），`HIVE_SPLIT_WORKER_EVENTS` 复核 aligned；contract `parse_differs` 5→4、`aligned` 69→70。剩余 4 个均已登记：`HIVE_MAX_ITER`、`HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`、`HIVE_PAST_RECALL_TIMEOUT`（各有 reason/测试）。Python-only 6 个全为 `HIVE_GCU_MEMTRACE*`，无 Go 行为 | 已合并 `8f5887f5b` | 每变量双侧差分用例 diff 0 或登记；`docs/env-parse-differential-20261202.md` |
| P1-CONFIG | 4 个 Go-only MCP 键、1 个 unread、1 个 go_partial | **已登记并合并**（lane/config-mcp / main `300f61f37`）：`mcp.enabled`、`mcp.namespace`、`mcp.timeout_seconds`、`mcp.servers` 保留为 `go_only` Go 扩展——Python 运行时只从 installed registry / `mcp_registry.json` / `mcp_servers.json` 装载 MCP，从不读 configuration.json 的 `mcp` 块；逐键 Go reader anchor、Python 对应机制 anchor、reason 与生效测试已写入 `contracts/config-support-ledger.json`，并由 `internal/envcontract` 强制校验（每个 `go_only` 必须有 `go_extension` 台账项，且 anchor/测试可解析）。`created_at` 维持 `unread`：安装器写入、两侧运行时都不读；Go 配置写入保留该键（`TestConfigWritesPreserveChannelsAndCreatedAt`）。`channels.<name>.enabled` 归 P1-CHANNELS，本车道未改 | lane/config-mcp | 保留/移植/登记逐项决定完成；契约同步（`config-keys.json` + `config-support-ledger.json` + `env-config-contract-diff.md`）|
| P1-API | Go 多 5 条路由 + 1 条 alias | `POST /api/mcp/reload`、`GET/DELETE /api/sessions/{id}/reminders`、`POST /api/skills/reload`、`DELETE /api/sessions/{first}/{second}`；alias 服务 `DELETE /api/sessions/history/{id}` | 已登记 | 有效缺失 0；扩展保持登记 |

## P2 — 结构性/账本残余（已登记，但不是 ported）

| ID | 残余 | 数量/分类 |
|---|---|---|
| P2-C12 | C12 模块 partial / residual | 273 = 242 ported / 21 partial / 10 out_of_scope；residual 31 = graph_era 15 / surface_reexport 7 / dead 6 / reference_no_op 3；**true_gap 0** |
| P2-EVT | 事件 emitter 缺失 | 11 条，**product 0**：`credentials_required`(reference_unreachable)、`execution_resurrected`、`goal_achieved`、`missed_triggers`、`session_snapshot`、`state_conflict`、`stream_started`、`stream_stopped`、`task_list_reattach_mismatch`、`task_list_reset`、`trigger_available` |
| P2-FE | 前端 handler 缺失 | 2 条，**product 0**：`execution_resurrected`(out_of_scope)、`tool_call_replay_detected`(frontend_noop) |
| P2-STORE | 存储格式/权限/未跑残余 | SC-02 JSON 排版、SC-03 时间戳渲染、SC-04 权限宽严（Go 更严）、SC-05 `provider_id` null vs `""`、SC-06 部分 sidecar 未 API 级双跑、SC-07 Go scaffold 附加目录 |
| P2-STRUCT | 包级结构 | 25 个 Python 包仅 `llm` 判 aligned；`orchestrator` missing；6 struct_only；16 partial 类；package-parity `--check` 当前 rc=1（integration-surface digest/count stale） |

## P3 — 未验证面（不能据此宣称一致）

| ID | 未验证面 | 说明 |
|---|---|---|
| P3-CFG | CFG/DFG | `contracts/` 无图产物、无判定标准；架构图仅 Go 单侧。 |
| P3-BEHAV | 行为等价 | `api_parity` 仅 18/222 端点；SSE 帧级 golden 未跑；P0 34 条差分用例多未执行 unit/e2e；一致性矩阵 behavior 轴不重放执行。 |
| P3-INTEG | 集成面 | 91 个第三方集成无凭据；真实第三方 MCP server 未全面验证。 |
| P3-MIGRATE | 迁移范围 | G2 代码点 `42f2b932`（11-23）；11-30 lane 树复跑 v1/v2/rollback；当前 HEAD 未正式 G2 再验收；fake fixture 凭据；Windows 未实机。 |
| P3-G3 | G3 外部 | `windows-real`、`actions-release` 未完成（截止 2026-12-18，只提前不延后）。 |

## 判定口径

- 「已登记」不等于「已对齐」；它只表示差异被看见并有 owner/验收条件。
- 「门禁绿」不等于「行为等价」；`make ci` / parity / C12 PASS 只证明账本与契约门禁自洽。
- 「G1/G2 验收」不等于「所有用户无条件无损迁移」；验收有代码点、fixture 与外部依赖边界。
