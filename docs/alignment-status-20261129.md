# go_hive ↔ Hive 对齐状态报告（2026-11-29）

> 快照：HEAD `115a52186` · 日期：2026-11-29
> 口径：以生成物（`consistency-matrix.json`、`contracts/*.json`）为准；本次复算了证据链、coverage registry、一致性矩阵与 full `make ci`，**未重跑** e2e / 真实网络。工作区仍有与本报告无关的未提交文件；full CI 的代码点是 `115a52186`。
> 性质：状态报告，不是等价证明。生成物与本文冲突时，以生成物为准。
>
> **核验记录（2026-11-29，HEAD `115a52186`）**：`gen_coverage_registry.py --check`、`make -C go_hive/go-hive consistency-matrix-check`、`verify_consistency_evidence.py --codegraph --check` 均通过；full `make ci` **RC=0**，7,027 tests，staticcheck 369 / new 0，deadcode 440 / new 0，gosec 774 / new 0，compat 13/13，arch 106 packages / 312 edges，C12 239/24/10/0。当前 coverage 为 65/11、emitter missing 11、frontend missing 2。`tools_config_changed`、`worker_colony_loaded` 已修复；`credentials_required` 经复核为参考侧不可达，不能伪造 emitter。

---

## 0. 结论

**尚未整体对齐，但差距是可枚举、可判定的。**

- 对外硬不变量 **12 条中只有 2 条 `aligned`**（CLI、静态提示词），**8 条 `partial`**，**2 条 `not_frozen`**。
- 默认可观察路径大体对齐：HTTP 有效缺失 0、CLI 74/74、内置 Skill 逐字节一致、MCP 默认裸名一致、SSE 帧 42/42、迁移 v1/v2/v3 通过。
- 剩余缺口集中在四类：**事件 emitter（11）**、**env 解析（6）**、**configuration 的 mcp 4 键**、**工具 live 面与存储生命周期 F1–F8**。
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
| SSE / WS 事件 | 事件名 77/77；ported 65、partial 11；emitter missing 11；frontend missing 2 | **partial** |
| 工具定义 | Python 59 / Go 149；shared 46；Python-only 13；Go-only 103 | **partial** |
| env | Python 90 / Go 127；common 84；Python-only 6；Go-only 43；parse 差异 6 | **partial** |
| configuration.json | 137 键 / 22 sections；aligned 131、go_only 4、go_partial 1、unread 1 | **partial** |
| 存储 / 生命周期 | storage-verbatim v1 20/20、v2 59/59、colony-fork 32/32、probes 14/14；G2 v1-rich 50/50、v2-rich 99/99；F1–F8 未收口 | **partial** |
| C12 模块账本 | 273 = 239 ported / 24 partial / 10 out_of_scope | **partial** |
| Prompt / Skill 扫描面 | 动态装配与扫描规则无机器契约 | **not_frozen** |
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

- **2 个事件无前端 handler**：`execution_resurrected`、`tool_call_replay_detected`。
- **逐个分类结果**：
  - **synthetic SSE（2）**：`session_snapshot`、`trigger_available`。Go 在 `chat_routes.go` 直接构造并投递帧，不是 bus `Publish`；应修 coverage 检测口径，不应算产品缺口。
  - **graph-era / out_of_scope（3）**：`execution_resurrected`、`stream_started`、`stream_stopped`。Python 生产点只在 `execution_manager.py` 的图执行器；Go 没有 graph host，登记为范围外。
  - **参考侧无生产者（5）**：`goal_achieved`、`state_conflict`、`missed_triggers`、`task_list_reset`、`task_list_reattach_mismatch`。全仓只有 `event_bus.py` 常量或 `routes_events.py` replay allowlist，没有实际 `Publish`；登记为 no-producer，不伪造 emitter。
  - **参考侧不可达（1）**：`credentials_required`。Python 只有 `run_worker` 的 `_preflight_credentials` 外层 `except CredentialError` 会发布，但该 helper 内部 catch 所有异常并只处理 TimeoutError，生产不可达；Go 也没有 `run_worker` preflight。不能为它硬造 emitter。
  - **已修复（2）**：`tools_config_changed`、`worker_colony_loaded`。已各增加生产发布与测试，coverage 已转为 `ported`。
- `phase_gates.port_ungated = 24`：24 个 phase 工具未经过闸门；`phase_gates.missing = 1`。
- 不能按“事件常量存在”算对齐；必须同时有 emitter 与消费方。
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
- **口径警告**：`tool-definitions.json` 的 `statistics` 仍记录 round-1 快照 `description_different=25 / schema_different=30`；同一文件的 `live_recheck` 才是当前值（48/48、40→48/48）。`INV-TOOL-01.current` 已于 2026-11-29 改用 `live_recheck`，不再引用旧 25/30 作为当前验收数。
- 证据：`go_hive/contracts/tool-definitions.json`、`go_hive/docs/tool-contract-diff.md`、`go_hive/docs/tool-contract-recheck.json`。

### 3.4 环境变量

Python 90 / Go 127；common 84；aligned 68。差异分三类：

**(a) Python-only 6 个**（GCU 平台，无 Go 读取点）：

`HIVE_GCU_MEMTRACE`、`HIVE_GCU_MEMTRACE_FILE`、`HIVE_GCU_MEMTRACE_FRAMES`、`HIVE_GCU_MEMTRACE_INTERVAL_S`、`HIVE_GCU_MEMTRACE_TOP`、`HIVE_GCU_SCREENSHOT_CONCURRENCY`

**(b) Go-only 43 个**，例如：`HIVE_AST_ANALYZE`、`HIVE_HTTP_TOOLS`、`HIVE_BROWSERBRIDGE_HTTP`、`HIVE_MCP2CLI`、`HIVE_PYTHON`、`HIVE_CONTINUE_NUDGE_*`、`HIVE_LLM_STREAM_*`、浏览器与验证脚本开关等。必须逐项登记为扩展，不能整体算对齐。

**(c) 6 个真实解析差异**：

| 变量 | Python | Go | 可观察后果 |
|---|---|---|---|
| `HIVE_BRIDGE_PORT` | `int()` | string | 非数字输入的失败方式不同 |
| `HIVE_DESKTOP_MODE` | 任意非空字符串为真（`"0"` 也 True） | 仅 `"1"` 为真 | 设为 `0` 时两侧行为相反 |
| `HIVE_MAX_ITER` | string | int | 非法值处理不同 |
| `HIVE_SPLIT_WORKER_EVENTS` | bool deny-list（0/false/no/off） | string switch | 大小写/未知值处理不同 |
| `HIVE_STORAGE_PATH` | string | helper/string | 空值/空白处理可能不同 |
| `HIVE_PAST_RECALL_TIMEOUT` | 默认 `"3"`、float | 默认 `""`/`"3"`、float+string | 缺省与非法值路径不同 |

- 证据：`go_hive/contracts/env-vars.json`、`go_hive/docs/env-config-contract-diff.md`。

### 3.5 configuration.json

- 137 键 / 22 sections；aligned 131、go_only 4、go_partial 1、unread 1。
- **go_only 4**：`mcp.enabled`、`mcp.namespace`、`mcp.timeout_seconds`、`mcp.servers`。
- **go_partial 1**：`channels.<name>.enabled`。
- **unread 1**：`created_at`（不得算读取成功）。
- 边界规则 9 条，证据：`go_hive/contracts/config-keys.json`。

### 3.6 存储与生命周期

- 已通过：storage-verbatim v1 **20/20**、v2 **59/59**、colony-fork **32/32**、probes **14/14**；G2 v1-rich **50/50**、v2-rich **99/99**；凭据双向互读 PASS。
- **未收口 F1–F8 生命周期差异**：
  - F1 内置 skill 临时目录
  - F2 queen profile 非原子写
  - F3/F4 启动/会话预建目录
  - F5/F6 attached credentials、`.play.json`、`runs.jsonl` 单向
  - F7/F8 见 `INV-STORE-02` 登记
  - **P0-G2-1 待拍板**
- 不得在收口前称“整个存储生命周期等价”。
- 证据：`go_hive/docs/storage-compat.html`、`go_hive/docs/g2-lossless-replacement.html`。

### 3.7 C12 模块账本

273 个上游单元 = **239 ported / 24 partial / 10 out_of_scope**。

**24 个 partial：16 个实质 + 8 个 `__init__.py`/surface（无排期缺口）**：

| 模块 | 差异 |
|---|---|
| `agent_loop/agent_loop.py` | Go loop 自述 subset：`judge_pipeline` 隐式判官、部分 reminder/持久化分支未覆盖 |
| `agent_loop/internals/judge_pipeline.py` | Level 0/1 短路 + 隐式 output-key 判官未移植；Go 仅 criteria 判官 |
| `agents/queen/agent.py` | colony 相位 loop 变体（50/10）未移植；`queen_goal` 无 Goal 对象 |
| `agents/queen/config.py` | 有效行为（模型回退）已在 pipeline 移植；数据类属 dead surface |
| `host/execution_manager.py` | 图执行主循环、checkpoint、node_worker 未移植（图时代） |
| `credentials/setup.py` | 交互式 setup CLI 未移植 |
| `credentials/validation.py` | `build_setup_session_from_error` / `_status_to_missing` 未移植；spawn preflight 未接线 |
| `orchestrator/conversation_judge.py` | 协议不同：ACTION/CONFIDENCE 文本 vs JSON passes/explanation |
| `orchestrator/goal.py` | Python 两份逐字定义，Go 只有一份 |
| `orchestrator/node.py` | 节点图模型不移植 |
| `schemas/goal.py` | `weight=0` 丢失、context 键序、id 校验 |
| `tasks/tools/register.py` | 分散在 3 个 Go 文件 |
| `host/isolation.py` | 三值校验与缓冲语义只服务图宿主 |
| `tools/queen_lifecycle/context.py` | Python 管道 dataclass 在 Go 无对应物；行为由方法接收者承载 |
| `utils/text.py` | `humanizeSlug` 无 Go 引用 |
| `cloud_sync_hooks.py` | 上游本身空转（S2 平台差） |

其余 8 个 `__init__.py` 多为 re-export 面，`note` 明确“无排期缺口”。

**out_of_scope 10 个**：9 个图时代（`agent_host.py`、`shared_state.py`、`checkpoint_config.py`、`context.py`、`edge.py`、`node_worker.py`、`orchestrator.py`、`safe_eval.py`、`validator.py`）；`preload_validation.py` 是图 loader 半边，凭据校验半边另走 `credentials/validation.py`，不算本项已移植。

- 证据：`contracts/module-inventory.json`。

### 3.8 Prompt / Skill 扫描面（not_frozen）

- **INV-PROMPT-02**：worker/colony 通用 system prompt 动态装配未对齐。Python 走 `build_system_prompt_parts_for_context` 并每轮刷新；Go 通用 worker 只拿 `system_prompt + goal`，`skills_catalog` 无消费者，protocols/identity/memory 未拼。queen DM / colony-bound queen chat 的 static prompt 是已对位路径，不属于本缺口。
- **INV-SKILL-01**：skill 扫描根、优先级、深度/目录预算、跳过规则没有机器契约。代码实际 9 个扫描根、6 类 scope、last-wins、depth 4 / 2000 dirs、8 个跳过目录名、不读 `.gitignore`；文档中的 “five directories / .gitignore” 已与代码漂移。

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
| env（6） | `HIVE_SPLIT_WORKER_EVENTS` 只差 trim；`HIVE_MAX_ITER` 差 zero/negative/padded；`HIVE_BRIDGE_PORT` Python 自身 9229/14829 不一致且 invalid 抛错；`HIVE_DESKTOP_MODE` Python `bool()` vs Go `== "1"`；`HIVE_STORAGE_PATH` 是路径解析不是 parser；`HIVE_PAST_RECALL_TIMEOUT` Python invalid 抛错 vs Go fallback | 前两项可做行为对齐；bridge/recall 登记为有意可靠性差异；desktop/storage 需按上游生产路径决定，不能整体改 helper |
| configuration（6） | 4 个 `mcp.*` 是 Go-only 扩展；`channels.<name>.enabled` 是 go_partial；`created_at` unread | 不删扩展；逐项写入支持口径，`unread` 不按“读取成功”计 |
| tools（13+7） | 13 个 Python-only 含生命周期/动作分组；7 个工具未进 live 捕获 | 先按 API/模型可见面做 1:1 归类；Go-only 集成目录单独登记 |
| storage F1–F8 | F1–F8 与 P0-G2-1 仍是生命周期差异，不是数据级差异 | 逐条收口或拍板；未收口前不能宣称整个 `HIVE_HOME` 等价 |
| C12（24+10） | `orchestrator` 缺失是 graph-era；`host` 22/83、`agent_loop` 3/12 是 registry 锚点/语义残余 | 重跑锚点审计；graph-era 走 out_of_scope 登记，普通模块补实现/测试 |
| prompt / skill | worker 动态装配、skill 扫描规则均 not_frozen | 先建契约和可复算测试，不把候选规则计入验收 |
| integration（866） | `tools/src/aden_tools` 未计算 | 先补 module surface 统计，再谈 parity |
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
| **P1** | 工具 live 缺口（13 python-only、7 未捕获） | 每个工具有可用性判定与证据 |
| **P1** | 存储生命周期 F1–F8 + P0-G2-1 | 逐条收口或拍板登记 |
| **P1** | ~~`INV-TOOL-01` 与矩阵数字去旧快照~~ **已完成 2026-11-29** | `gen_invariants.py --check` PASS；`current` 已切到 `live_recheck` |
| **P2** | 系统化双侧行为差分（tool/route/CLI/场景） | 差分套件覆盖全量，diff 0 或登记 |
| **P2** | Prompt 动态装配、Skill 扫描面契约化（2 条 not_frozen） | 形成硬不变量并有可复算证据 |
| **P3** | 跨侧组件图/架构图结构 diff | 两侧生成器 + `--check` + 结构 diff |

---

## 7. 复算命令与证据

本次实际执行：

```bash
make -C go_hive/go-hive consistency-matrix-check
# consistency-matrix: OK (25 packages / C12 {'out_of_scope': 10, 'partial': 24, 'ported': 239})
# consistency-evidence: OK — 321 entries ({'ok': 321}), 34 rows, 0 dangling refs

uv run --no-project python3 go_hive/scripts/verify_consistency_evidence.py --check
# consistency-evidence: OK — 321 entries ({'ok': 321}), 34 rows, 0 dangling refs
```

主要证据文件：

| 文件 | 内容 |
|---|---|
| `go_hive/docs/consistency-matrix.json` | 静态 / 契约 / 行为三轴矩阵，34 行、321 条证据 |
| `go_hive/docs/consistency-evidence-report.md` | 证据复算报告（status OK） |
| `go_hive/contracts/invariants.json` | 12 条对外不变量 |
| `go_hive/contracts/api-routes.json` | 222/226 路由对照 |
| `go_hive/contracts/tool-definitions.json` | 59/149 工具对照 + live recheck |
| `go_hive/contracts/env-vars.json` | 90/127 env 对照 |
| `go_hive/contracts/config-keys.json` | 137 键 / 22 sections |
| `contracts/module-inventory.json` | 273 条 C12 账本 |
| `go_hive/docs/coverage-registry.json` | 77 事件、phase gates、known gaps |
| `go_hive/docs/alignment-differences.md` | 历史叙事与登记例外（数字需以生成物为准） |

---

## 8. 本报告不证明什么

- 不证明行为等价：full `make ci` / `parity` 已在 `115a52186` 通过，但 e2e、真实第三方网络与 behavior 轴执行重放仍未在本轮完成；behavior 轴本身不重放执行。
- 不证明 AST 或图同构：AST 只作覆盖证据；架构图目前只有 Go 单侧生成。
- 不证明未登记差异不存在：报告只覆盖已生成、已登记的面；反向审计（Go 对外面 → Python 对应）仍需单独执行。
- 不替代独立验证：所有 `aligned` 结论以其 evidence 的 producer 可复算为准。
