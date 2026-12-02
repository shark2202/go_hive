# go_hive ↔ Hive 未对齐项登记（2026-12-02）

> 代码点：`6230d3389`（2026-12-02 09:30；stats + SSE + env + event-taxonomy + config + channels/phase 已合并，CI wave-155 rc=0）
> 性质：未对齐项登记，不是等价证明。数字以生成物为准：`contracts/invariants.json`、`contracts/module-inventory.json`、`docs/coverage-registry.json`、`docs/e2e-assets/cfg-dfg-20261202/cfg-dfg.json`、`contracts/{api-routes,tool-definitions,env-vars,config-keys}.json`、`docs/consistency-matrix.json`。
> 结论：**不是完全对齐**。数据迁移在 G2 验收矩阵内通过；CLI/API 主路径基本对齐；静态结构、行为等价未成立；CFG/DFG 仅有一组有界配对证据（P3-CFG），整体仍未证明。G1/G2 于 2026-11-23 验收，G3 两项外部未完成。

## P1 — 真实可观察差异（需要修/查）

| ID | 差异 | 当前证据 | owner | 验收 |
|---|---|---|---|---|
| P1-STATS | `GET /api/sessions/{id}/stats`：Python 非空 stats，Go `{}` | **已修** `cb6012bc8`：colony-less queen session 渲染 ColonyRuntime baseline；api parity 中 `stats 都非空` 已过。剩余差异是 event_bus.events_by_type 多 3 个 Go-only 生命周期事件，归入 P1-EVENTTAX | lane/stats-colony | 已合并；stats 非空回归测试 PASS |
| P1-SSE | SSE 事件集合不同：Python 有 `client_reasoning`/`llm_reasoning_delta`，Go 未观测到；Go 有 `execution_started`/`execution_completed`/`node_loop_completed` | **已修** `18421e287`：chat 流式适配器转发 reasoning 事件；真实 parity 运行 Python-only SSE 类型 = **0**。剩余是 Go-only 生命周期帧，归入 P1-EVENTTAX | lane/sse-reasoning | 已合并；mock reasoning_content SSE 测试 PASS |
| P1-EVENTTAX | Go-only 生命周期事件：`execution_started`、`execution_completed`、`node_loop_started`、`node_loop_completed` | **已修并合并** `213f3e6c8`（main `7b4d0e9d8`）：Python 常驻 queen loop 与 Go 每轮有界 loop 的节奏差异，四类均为 `required-go-extension`。逐条证据（Python 等价、Go emitter、前端/服务端 consumer）登记在 `contracts/event-taxonomy/extensions.json`；`api_parity` 只接受已登记额外事件（未登记仍 FAIL，登记为每轮必发但未出现也 FAIL），`compat-check` C14 离线校验事件表与 `path:symbol` 锚点；stats 的 `events_by_type` 同样按登记表扣除。 | lane/event-taxonomy-1202 | `api_parity --skip-restart --sse-seconds 10` → `endpoints 18/18 PASS`、`flow PASS`；registry Go/frontend/pytest 测试 PASS；`sse_frames_canonical --check` PASS |
| P1-CHANNELS | `channels.<name>.enabled` 为 `go_partial` | **已修并合并** `2cea3198f`（main `6230d3389`）：enabled 且无 `command`/`entry_point` 的 section 按 section 名惰性发现同名已安装 `hive.channels` entry point（bridge `--list`，按 interpreter/python_path/env 缓存）；纯 `command` 配置不启动 Python；显式 `entry_point` 优先；发现错误逐通道上报且不缓存。残余仅进程边界（JSON 往返、`subscribe`/`set_title` 拒绝记日志）与 configured-only states，已登记在 `contracts/config-support-ledger.json` | lane/channels | 自动发现语义对齐；10 条新增 targeted tests + `make parity`/`compat-check`/`consistency-matrix-check` PASS |
| P1-PHASE | `phase_gates.port_ungated = 24`，`missing = 1` | **已逐条处置并合并**（lane/phase-gates / main `6230d3389`）：25 个 phase 工具逐条 disposition 写入 `gen_coverage_registry.py` 的 `PHASE_GATE_DISPOSITIONS`（7 ported / 17 go_extension / 1 not_applicable，product 0），每条带 Go gate 源码锚点 + 可解析证明测试；生成器对未登记 phase 工具、失效锚点/测试、状态过期直接失败。Go 的真实模型是 eager 24-name 面 + colony binding + 两个显式闸门（`filterToolsForPhase`：`suggest_colony` 仅 independent；`colonyBoundQueenTool`/`toolsForTurn`：worker lifecycle 名不进 independent eager 面）；其余 17 条按 `docs/tool-flat-surface.md` §3 的 wider lazy layer 登记为 `go_extension`（independent 阶段经 `search_tools` 可加载、colony 阶段 eager，Python 独立阶段不暴露），其中 trigger 工具由 `TestChatRuntimeHidesColonyLifecycleToolsWithoutColony` 明确钉住、tracker 由 `TestSearchableManifestFilterKeepsDeferredToolsLoadable` 钉住。`crm_summary` 为 `not_applicable`：Python 仅在 `framework.crm` 可导入时 append，本树 `CRM_IN_THIS_BUILD=False`（`core/tests/test_queen_prompt_crm_gate.py`），Go 也无 CRM 构建；若 `core/framework/crm` 出现则 disposition 失效、生成器失败。`phase_gates.port_ungated=0`、`missing=0`；`gen_coverage_registry.py --check` 已接入 `go_hive/go-hive` 的 `ci`（`coverage-registry-check`），新 phase 工具未登记即红 | lane/phase-gates | `port_ungated`/`missing` 均 0；registry 25 条全部有 reason/test；`gen_coverage_registry.py --check` + 21 generator unittests PASS |
| P1-ENV | 5 个 env `parse_differs` + 1 个 default+parse；6 个 Python-only | **部分修** `a8586cce8`：`HIVE_STORAGE_PATH` 改为 Python 的 raw `os.environ` 语义（去 trim、去 `~` 展开），`HIVE_SPLIT_WORKER_EVENTS` 复核 aligned；contract `parse_differs` 5→4、`aligned` 69→70。剩余 4 个均已登记：`HIVE_MAX_ITER`、`HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`、`HIVE_PAST_RECALL_TIMEOUT`（各有 reason/测试）。**2026-12-02 lane/env-residual 复核**：`HIVE_MAX_ITER` 的 Python 读取被 profile 的 `max_iterations=999_999` 遮蔽、实际不生效（`limits-surface.md` §2.3 D2 实测），Go 的 cap 登记为有意扩展；`HIVE_PAST_RECALL_TIMEOUT` 两个 Go reader 统一为 `pyenv.Float` + `pyenv.DurationFromSeconds`，并补上 `float()` 的十六进制拒绝/带符号 nan。计数保持 `parse_differs 4` / `aligned 70`。Python-only 6 个全为 `HIVE_GCU_MEMTRACE*`，无 Go 行为 | 已合并 `8f5887f5b`；复核 lane/env-residual | 每变量双侧差分用例 diff 0 或登记；`docs/env-parse-differential-20261202.md` |
| P1-CONFIG | 4 个 Go-only MCP 键、1 个 unread、1 个 go_partial | **已登记并合并**（lane/config-mcp / main `300f61f37`）：`mcp.enabled`、`mcp.namespace`、`mcp.timeout_seconds`、`mcp.servers` 保留为 `go_only` Go 扩展——Python 运行时只从 installed registry / `mcp_registry.json` / `mcp_servers.json` 装载 MCP，从不读 configuration.json 的 `mcp` 块；逐键 Go reader anchor、Python 对应机制 anchor、reason 与生效测试已写入 `contracts/config-support-ledger.json`，并由 `internal/envcontract` 强制校验（每个 `go_only` 必须有 `go_extension` 台账项，且 anchor/测试可解析）。`created_at` 维持 `unread`：安装器写入、两侧运行时都不读；Go 配置写入保留该键（`TestConfigWritesPreserveChannelsAndCreatedAt`）。`channels.<name>.enabled` 归 P1-CHANNELS，本车道未改 | lane/config-mcp | 保留/移植/登记逐项决定完成；契约同步（`config-keys.json` + `config-support-ledger.json` + `env-config-contract-diff.md`）|
| P1-API | Go 多 5 条路由 + 1 条 alias | `POST /api/mcp/reload`、`GET/DELETE /api/sessions/{id}/reminders`、`POST /api/skills/reload`、`DELETE /api/sessions/{first}/{second}`；alias 服务 `DELETE /api/sessions/history/{id}` | 已登记 | 有效缺失 0；扩展保持登记 |

## P2 — 结构性/账本残余（已登记，但不是 ported）

| ID | 残余 | 数量/分类 |
|---|---|---|
| P2-C12 | C12 模块 partial / residual | 273 = 242 ported / 21 partial / 10 out_of_scope；residual 31 = graph_era 15 / surface_reexport 7 / dead 6 / reference_no_op 3；**true_gap 0** |
| P2-EVT | 事件 emitter 缺失 | 11 条，**product 0**：`credentials_required`(reference_unreachable)、`execution_resurrected`、`goal_achieved`、`missed_triggers`、`session_snapshot`、`state_conflict`、`stream_started`、`stream_stopped`、`task_list_reattach_mismatch`、`task_list_reset`、`trigger_available` |
| P2-FE | 前端 handler 缺失 | 2 条，**product 0**：`execution_resurrected`(out_of_scope)、`tool_call_replay_detected`(frontend_noop) |
| P2-STORE | 存储格式/权限/未跑残余 | SC-02 JSON 排版、SC-03 时间戳渲染、SC-04 权限宽严（Go 更严）、SC-05 `provider_id` null vs `""`、SC-07 Go scaffold 附加目录；**SC-06 已闭环**（真实 Python/Go serve API 双跑 34/34；修复 colony-bound session 目录；证据 `e2e-assets/storage-sc06-api/`，见 `docs/storage-contract-diff.md` §9.5） |
| P2-STRUCT | 包级结构 | 25 个 Python 包仅 `llm` 判 aligned；`orchestrator` missing；6 struct_only；16 partial 类；package-parity `--check` 在 baseline `300f61f37` 为 rc=1（integration-surface digest/count stale），lane/phase-gates 重建生成物后本树 `gen_package_parity.py --check` rc=0（其余结构结论不变） |

## P3 — 未验证面（不能据此宣称一致）

| ID | 未验证面 | 说明 |
|---|---|---|
| P3-CFG | CFG/DFG | **已补一组有界证据**（`lane/cfg-dfg`，baseline `ec2a78111`）：`GET /api/sessions/{id}` 的 Python `handle_get_live_session`（35 节点/41 边/40 def-use facts）↔ Go `handleGetLiveSession`+`buildEntryPoints`（57/65/66），附节点/边/顺序/DFG 差分。产物 `go_hive/docs/e2e-assets/cfg-dfg-20261202/cfg-dfg.json`、`REPORT.md`；生成器 `go_hive/scripts/cfg_dfg_python_extract.py`、`cfg_dfg_go_extract.go`、`cfg_dfg_evidence.py`，`--check` 可复现。**已证明（仅该配对）**：双侧可解析并产出显式分支/循环 CFG 与局部变量 reaching-def 事实；结构不同（入口序 LCS 12/26；投影区 12/28；映射变量计数 4/10 相等），差异可定位到 Go 的 helper 拆分、提升 getter 与 `remaining<0` clamp。**仍未证明**：全库/跨模块 CFG/DFG、过程间调用、动态派发/框架路由、行为等价；其余 handler 未覆盖。 |
| P3-BEHAV | 行为等价 | `api_parity` 扩展读取矩阵覆盖 **122/222** 路由的探针（122/122 PASS；原 90 端点与 flow PASS 保留；契约 GET 91/91 均有实测探针）；原 6 条登记读取缺口经**更严格值级/采样态探针**重新分类：browser status、missing-worker reap 404、colony skills 187/187 已升级为端点矩阵 PASS，**health/resources 采样态修复后本次实测一致**；**剩余 2 条**（queen tools 28/28 成员匹配但 `csv_sql` 描述不同、colony tools 52/53 的 `csv_sql`）仍登记；原 2 条 fresh-home unsupported 已转为真实 SSE 探针（unsupported 0）；SSE 帧级 golden 已有界跑（113/148 raw、111/110 core；0 unregistered extra/missing，1 条 Python-only stop tail，keepalive 文本/相位差异已记录）；api_write_matrix 46/46（23 次写调用、13 个 write path shape + 23 次读回）PASS；P0 34 条差分用例多未执行 unit/e2e；一致性矩阵 behavior 轴不重放执行。 |
| P3-INTEG | 集成面 | 91 个第三方集成无凭据；真实第三方 MCP server 未全面验证。 |
| P3-MIGRATE | 迁移范围 | G2 代码点 `42f2b932`（11-23）；11-30 lane 树复跑 v1/v2/rollback；**2026-12-02 在 `c46f5ebe8` 复跑 v1/v2 + rollback/upgrade：home-e2e GREEN（50/99，semantic 0），D0/DU 与 11-23 验收计数一致，archive 13/13；当前产品代码与 c46f 相同**；fake fixture 凭据；Windows/Linux 未实机。 |
| P3-G3 | G3 外部 | `windows-real`、`actions-release` 未完成（截止 2026-12-18，只提前不延后）。 |

## 判定口径

- 「已登记」不等于「已对齐」；它只表示差异被看见并有 owner/验收条件。
- 「门禁绿」不等于「行为等价」；`make ci` / parity / C12 PASS 只证明账本与契约门禁自洽。
- 「G1/G2 验收」不等于「所有用户无条件无损迁移」；验收有代码点、fixture 与外部依赖边界。
