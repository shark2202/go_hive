# go_hive 验收清单矩阵（2026-12-02）

> 参考：Python Hive（`hive 1.0.15`）；目标：go_hive。产品代码点：`244c1543a`；最新全量 CI：**wave-173 rc=0**（7,113 tests）。
> 口径：**只有契约 check + 当前产品代码的真实 E2E 同时通过，才可写“对齐”；登记差异、未验证、外部阻塞都不算 PASS。** 细粒度数据以生成物为准，本文是三张验收清单的汇总入口。
> 交付进度看板（独立统计）：`acceptance-progress.html`，由 `scripts/gen_acceptance_progress.py` 从本页生成，`--check` 防漂移；JSON 见 `acceptance-progress.json`。

状态码：
- **A（已对齐）**：当前契约与实测均通过，无未解释差异。
- **P（部分对齐）**：主路径通过，但存在已登记差异或未覆盖面。
- **R（已登记差异）**：差异已定位/有 owner/证据，但尚未消除。
- **U（未验证）**：没有当前代码点的可重放证据。
- **B（外部阻塞）**：依赖外部主机/权限，当前不能验证。

## 1. 功能点清单矩阵

> 细粒度函数级证据：`docs/function-parity-matrix.json`（3,501 Python functions/methods，2,034 matched，58.1% coverage；这是 AST 匹配率，不是验收通过率）。模块级：`contracts/module-inventory.json`（273 = 242 ported / 21 partial / 10 out_of_scope，true_gap 0）。

| ID | 功能点 | Python 参考 | Go 实现/证据 | 状态 | 剩余 |
|---|---|---|---|---|---|
| F-01 | 会话 REST：create/list/detail/stats/history | `routes_sessions.py` | `internal/server/routes_session_detail.go`、`session_stats.go`；api_parity 176/176、写矩阵 148 probes/147 PASS+1 gap、stats 非空、flow PASS | A（主路径） | 无未登记会话端点差异 |
| F-02 | Chat turn / SSE | `agent_loop.py`、`routes_sessions.py` | `internal/server/chat_*`、`eventbus`；reasoning 事件已补；api_parity flow PASS；SSE golden 已有界跑 | P | Go per-turn lifecycle 扩展已登记；stop 尾 1 条 Python-only `loop_state_changed`、keepalive 注释文本/相位差异已记录 |
| F-03 | Queen profile/overlay/prompt/soul | `agents/queen/**`、`prompts/**` | `internal/queen`、prompt freeze；INV-PROMPT-01/02 aligned | A | 无冻结文本差异 |
| F-04 | Colony/worker 装配与生命周期 | `host/colony_runtime.py`、`worker*` | `internal/colony`、`internal/server`；phase 25 条 disposition（7/17/1），port_ungated=0、missing=0 | P | 17 条 phase `go_extension` 是可见性差异；worker 工具目录仍不齐 |
| F-05 | Tasks / tracker | `framework/tasks/**`、`tracker/**` | `internal/tasks`、`internal/tracker`；C12 ported + P2 residual | P | P2 tracker/storage 残余；未做全量 API 双跑 |
| F-06 | Memory / notes / recall | `queen/memory_log.py`、`memory*` | `internal/queen`、`internal/memory`；记忆 notes 已移植 | P | 云同步/长尾未验证；176 端点矩阵未覆盖全部 memory 路由 |
| F-07 | Playbooks / triggers | `playbook*`、`triggers*` | `internal/playbook`、`internal/triggers`；pipeline reachability 已登记 | P | phase 17 中包含 playbook/trigger 可见性差异 |
| F-08 | Skills 扫描/安装/作用域 | `skills/**` | `internal/skills`；INV-SKILL-01 aligned；skills/scopes 已修 | A | 无当前未解释差异 |
| F-09 | Tools / MCP | `agent_loop/tools`、`loader/mcp*` | `internal/tools`、`internal/toolregistry`；api_parity 176/176；live tool-surface 53/53 shared desc、53/53 normalized schema、0 true gaps（7 representation-only） | P/R | `csv_sql` upstream-disabled/out-of-scope；MCP 长尾仍 partial |
| F-10 | Channels / Queen Mail | `framework/server/channels.py`、queen mail | `internal/channels`；section-name entry point 自动发现已实现 | P | 子进程边界、configured-only state；mail MCP 面单独登记 |
| F-11 | Browser Bridge | browser bridge Python | `internal/browserbridge`；22/22 tool surface sha 历史证据 | P | 行为层非逐字残差（R01–R20 已登记） |
| F-12 | Credentials / provider | `credentials/**`、provider clients | `internal/credentials`、`internal/llm`；G2 凭据互读通过 | P | Aden 云端 token/真实第三方 OAuth 未验证 |
| F-13 | Config / env | `configuration.json`、`config.py` | `contracts/config-keys.json`、`env-vars.json`；config 131 aligned/4 go_only/1 partial/1 unread；env 70 aligned/4 parse_differs/6 py-only；4 项已机器校验 | P | 4 env parse（均 machine-checked kind）、4 MCP Go-only、1 unread、1 go_partial；Unicode Nd 数字解析已对齐 |
| F-14 | Storage / migration | `host/storage*`、collections | G2 recheck at `c46f5ebe8`：v1 50/50、v2 99/99、semantic 0；rollback/upgrade exit 0、archive 13/13；storage residual `986f530bf`/`2b977f8e7`；current-latest migration `454060563`：41/41 API、inventory 8423→8425 semantic 0；rich current home `de6e43373`：8 sessions/2 colonies/1 worker/3 tasks/2 creds、76/76 API、0 semantic changes | A（数据级，macOS） | SC-02/03/04 accepted（text-level/security-posture）；SC-05/07 fixed；SC-06 closed；Windows/Linux 未实机 |
| F-15 | CLI | `cli/**` | `internal/cli`；INV-CLI-01 aligned；C11 CLI 外观 0 漂移 | A | 无当前未解释差异 |
| F-16 | HTTP API 路由面 | Python 222 routes | Go 226，有效缺失 0；5 扩展 + 1 alias 已登记 | P | HTTP invariant 仍 partial（形状/WS/错误长尾） |
| F-17 | UI/frontend | Hive React app | `frontend/`；event extensions 已接；Orca 真模型 UI E2E（21 screenshots，chat/stream/task/colony/worker，0 console error/5xx；worker tokens 已修 `b1e6fa5ea`/`747c49171`/`cfd2c87dd`）；ui-residual `244c1543a`：234→2 console entries、218→0 queen-dm logs、45→1 handled 404 idle、92→1 task request；EN dates、1440/390 真实截图，0 console error/warning | P | 空会话仍有 2 次 one-shot 404（page-load + Action Plan mount，间隔 67.5s，非轮询）；worker detail 未复测；390 仅 52px icon rail，非完整移动端；无像素基线 |
| F-18 | Release / install / upgrade | release scripts | slot 18 `ok/compat=ok`；G2 archive 13/13 | P/B | G3 Windows 实机、Actions release 阻塞 |

## 2. 业务线清单矩阵

> 业务线是“用户从头到尾要完成的事”，不是源码包。当前没有单独的机器生成业务线矩阵；本表是人工验收汇总，证据指向对应功能点/产品面。

| ID | 业务线 | 端到端场景 | 状态 | 关键证据 | 阻塞/剩余 |
|---|---|---|---|---|---|
| B-01 | DM / Queen 对话 | 建会话→发消息→流式回复→历史/统计 | P | api_parity 176/176 + 写矩阵 148 probes/147 PASS+1 gap + flow PASS；真模型 UI chat/stream/task PASS；stats/SSE 修复；SSE golden 已有界跑 | Go lifecycle 事件登记；stop 尾 1 条 Python-only `loop_state_changed`；SSE keepalive 文本/相位差异已记录 |
| B-02 | Colony 编排 | 建 colony→绑定 queen→worker 分派→汇报 | P | phase disposition 完成；真模型 UI 从 DM 创建 colony、worker 完成并汇报 PASS | 17 个 phase go_extension；worker 工具目录不齐 |
| B-03 | Worker 执行 | spawn→工具调用→task/report→回收 | P | C12 worker 模块 ported；G2 worker sidecar 双跑；真模型 worker_1 完成（38539 tokens/真实 report）；HTTP `tokens_used` 修复 `b1e6fa5ea`；stop/forced-stop `747c49171`；overseer-stop `cfd2c87dd` | 工具目录/凭据门控差异；failed seed path 无 loop 计数（0 准确）；force-stop 无 result.json by design；历史缺字段保持 null |
| B-04 | 知识与记忆 | notes 注入→recall→reflection→历史 | P | memory notes/recall 已移植（历史 lane） | 云同步/长尾未验证 |
| B-05 | 自动化 | triggers/playbooks/timer→执行 | P | pipeline reachability 登记；triggers phase 测试 | phase 可见性差异；全链 E2E 未全覆盖 |
| B-06 | 工具与 MCP | 搜索工具→MCP server→调用→结果 | P/R | tool audit 0 true gaps（53/53 desc、53/53 normalized schema）；MCP partial | `csv_sql` upstream-disabled；7 representation-only；MCP 长尾 |
| B-07 | Channels / Mail | 配置 channel→收消息→queen 回复→mail | P | section-name discovery 已实现；channels tests | 子进程边界；真实第三方渠道未验证 |
| B-08 | Browser / Desktop | 启动 bridge→tab/context→截图/动作 | P | browser 22/22 tool surface sha；bridge 13/13 | 行为层 R01–R20 残差；真实页面回归未全跑 |
| B-09 | 管理与运维 | 配置/健康/日志/凭据管理 | P | health/resources 预采样与采样态 shape 均已对齐（数值按设计不逐值比较）；config/env 契约 | config MCP Go-only；日志/指标长尾 |
| B-10 | 迁移与升级 | 旧 HIVE_HOME→Go→Python 回滚→升级 | A（数据级） | G2 recheck v1/v2 + rollback/upgrade | Windows/Linux、真实凭据未验证 |
| B-11 | 安装与发布 | slot 构建→archive→install.sh→版本 | P | slot 18 `ok/compat=ok`；archive 13/13 | G3 Windows/Actions release 阻塞 |

## 3. 产品面清单矩阵

> 机器可读底稿：`docs/alignment-surface-inventory.html`、`docs/appearance-master-matrix.html`（24 维外观）、`contracts/invariants.json`（12 条 invariant：4 aligned / 8 partial）、`docs/function-parity-matrix.json`、`docs/package-parity.json`。

| ID | 产品面 | 契约/证据 | 状态 | 残差 |
|---|---|---|---|---|
| S-01 | HTTP API | `contracts/api-routes.json`（Python 222/Go 226，缺口 0）；api_parity 176/176（契约 GET 91/91；路由覆盖 222 分类）；写矩阵 148 probes（100 mutating calls，81/131 routes） | P | HTTP invariant partial；5 Go 扩展 + 1 alias 已登记 |
| S-02 | WS/SSE | `contracts/sse-frames/*`、event taxonomy registry；flow PASS；SSE golden `sse-golden-20261202`（113/148 raw，111/110 core） | P | 4 个 Go lifecycle 扩展已登记；stop 尾 1 条 Python-only `loop_state_changed`；keepalive `: keepalive` vs `: heartbeat`、相位差异；9 条已声明值异常 |
| S-03 | CLI | `docs/appearance-master-matrix.html`、C11；INV-CLI-01 aligned | A | 无当前未解释差异 |
| S-04 | Tool definitions | `contracts/tool-definitions.json`（59 reference/103 go-only）；live audit 53 shared / 53 desc / 53 normalized schema / 0 true gaps | P | 7 条 representation-only；`csv_sql` upstream-disabled |
| S-05 | Skills | `INV-SKILL-01` aligned；skills/scopes 已修 | A | 无当前未解释差异 |
| S-06 | Prompts | `INV-PROMPT-01/02` aligned；prompt freeze | A | 无冻结文本差异 |
| S-07 | Config | `contracts/config-keys.json` 137 keys；INV-CONFIG-01 partial | P | 4 go_only MCP、1 unread、1 go_partial |
| S-08 | Env | `contracts/env-vars.json` 90/127；INV-ENV-01 partial；4 项 machine-checked | P | 4 parse_differs（machine-checked）、6 Python-only、43 literal/go-only；Unicode Nd 数字解析已对齐 |
| S-09 | Storage | `contracts/storage-fields.json`；G2 recheck；storage residual `986f530bf`/`2b977f8e7`；current-latest migration `454060563`：41/41 API、inventory 8423→8425 semantic 0；rich current home `de6e43373`：8 sessions/2 colonies/1 worker/3 tasks/2 creds、76/76 API、0 semantic changes | P/A | SC-02/03/04 accepted（text-level/security-posture）；SC-05/07 fixed；SC-06 closed；Windows/Linux 未实机 |
| S-10 | UI/frontend | frontend/；Orca 真模型 UI E2E 21 screenshots，0 console/5xx/asset failures；1154 requests；ui-residual `244c1543a`：task 404 轮询移除（92→1 idle）、日志 234→2、EN 日期 `Dec 3, 1:03 AM`、390 52px rail，0 console error/warning | P | 2 次 one-shot 空列表 404 仍在；worker detail 未复测；非完整移动端；无像素回归基线 |
| S-11 | Errors/formats | `docs/formats-parity.md`、error shape 契约 | P | 长尾错误文案未全量重放 |
| S-12 | Auth/credentials | `contracts/*`、G2 credentials；Aden/第三方未验证 | P | 真实 OAuth/provider token 未验证 |
| S-13 | Assets/release | slot 18；archive verify；release scripts | P | G3 Windows/Actions 阻塞 |
| S-14 | MCP | `contracts/mcp*`、INV-MCP-01 partial；2 条 csv_sql 相关 gap | P/R | queen/colony 的 `csv_sql`（DuckDB）仍登记；真实第三方 MCP server 未全面验证 |
| S-15 | Observability/logging | health/resources 预采样与采样态 shape 均已对齐；日志面未全量双跑 | P | 采样后 0 字段/类型差异；数值因采样时刻/进程树/bridge 端点不同不做逐值断言；日志/指标未全量双跑 |
| S-16 | 文档/账本 | 本页 + `alignment-gaps` + matrices | A（账本自洽） | 文档不等于实现；见各面证据 |

## 4. 验收判定

- **不能把“门禁绿”当成“完全一致”**：wave-173 只证明账本/契约/测试自洽；api_parity 为 **176 条探针 / 222 条契约路由（176/176 PASS、flow PASS、契约 GET 91/91、路由覆盖 222 分类）**，且 2 条读取缺口（queen/colony 的 `csv_sql`）已登记；真实模型 UI E2E 已补 chat/stream/task/colony/worker 证据。
- **不能把“已登记”当成“已对齐”**：4 env parse、4 MCP 配置键、17 phase go_extension、4 lifecycle SSE 事件、5 Go-only 路由都是已登记差异。
- **不能把 CFG/DFG 当成全库证明**：当前仅 `GET /api/sessions/{id}` 一组有界 Python↔Go 证据（`docs/e2e-assets/cfg-dfg-20261202/REPORT.md`）；全库/过程间/动态派发未证明。
- **不能把 G2 当成无条件无损**：G2 是 macOS arm64 + 合成 fixture + 假凭据的数据级复验；Windows/Linux、真实第三方 token 未验证。
- **当前结论**：主路径基本对齐 + 差异逐条登记 + 多面未验证；距离“完全一致/无损无痛迁移”仍有明确清单。
