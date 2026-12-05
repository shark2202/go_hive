# go_hive ↔ Hive 对齐状态报告

- **日期：** 2026-12-05 13:00 CST
- **代码点：** `5e05d3c8d`
- **结论：** **主路径高度对齐，但不能宣称“功能完全一致、外观全部逐字一致”。**
- **性质：** 验收状态报告，不是等价性证明；所有数字以仓库生成物和实测证据为准。

## 1. 结论摘要

当前最准确的口径是：

> go_hive 已覆盖 Hive 的主路径，API 读写矩阵、CLI 主面、A43 colony rename 等已完成收口；但严格验收矩阵仍有部分项未完成，功能面仍有 `partial` / `out_of_scope` 项，Windows、真实 OAuth、第三方 MCP、Actions release 等外部验证未完成。

当前验收矩阵：

| 指标 | 数值 |
|---|---:|
| 总项 | 45 |
| A（严格通过） | 10 |
| P（部分/待验证） | 31 |
| R（已登记/接受差异） | 3 |
| U（未验证） | 0 |
| B（外部阻塞） | 1 |
| 严格率 | 22.2% |
| 加权率 | 58.3% |

`P` 不等于“功能缺失”：其中包含“已实现但未全量验证”“有意接受差异”“外部验证未完成”。

## 2. 分面记分卡

| 面 | 当前状态 | 已对齐/已完成 | 仍未完全一致 |
|---|---|---|---|
| **CLI** | 主面 aligned | 公开命令树、help、默认值和退出码主路径已对齐；C11 账本 74/74 路径 | 内部扩展需隐藏；长尾解析/错误路径仍按账本登记 |
| **API** | 主路径通过，整体 partial | 读矩阵 **176/176**；写矩阵 **175/175**；有效缺失 0 | 5 条 Go 额外路由 + 1 条 alias；非 GET 已探测 **99/131**，其余 **32** 条均有结构化 `external-blocked` / `not-safe` 分类；HTTP invariant 仍 partial |
| **WS/SSE** | 事件名对齐，整体 partial | 事件类型 **77/77**；reasoning、judge、context usage 等已收口；公共 session SSE/replay 与 `/events/history` 均已投影掉 4 个 Go-only per-turn lifecycle 帧（`19f2cdaa0`）；`execution_failed` / `execution_paused` 已判定保留 | stop tail 已对齐、9 条值级异常；keepalive 空闲相位已对齐 |
| **文件存储** | 数据级通过，跨平台 partial | clean/rich home 数据迁移、SQLite/API 双跑、C12 `true_gap 0`；macOS 数据级 A | v1 旧 home 有意不支持；2 处 resume-only `queens/default` 查找；Windows/Linux 未实机；SC 文本/权限差异按接受口径保留 |
| **配置文件** | partial | 模型槽位、主配置读写路径已对齐；键集合 **137 → 133**，aligned **131** | `go_only 0`（4 个 Go-only `mcp.*` 键已删除）；`go_partial 1`、`unread 1` |
| **环境变量** | partial | Unicode Nd 数字、`HIVE_STORAGE_PATH`、`HIVE_SPLIT_WORKER_EVENTS` 等已对齐；aligned 69 | Python 90 / Go 126，common 83；`parse_differs 4`、Python-only 7、Go-only 43 |
| **功能** | 主路径可用，不能称完全一致 | C12 **273 = 241 ported / 21 partial / 11 out_of_scope / 0 unported**，`true_gap 0` | 21 个 partial 仍含图时代/表示差异；11 个 out_of_scope 不是已移植功能 |
| **UI/外观** | 主视图可用，非完整一致性 | 1440/390 真实渲染；worker detail 复测 PASS；空会话 task probe 已确认与 `core/frontend` 同形 | 390px 仅为 52px icon rail，不是完整移动端；无像素回归基线 |
| **外部验证** | 未完成 | GitHub Actions CI 已真实跑通 | Windows 实机、真实 OAuth/provider token、第三方 MCP、Actions release 未完成 |

## 3. 已完成的重点收口

### A43 — Colony rename

- Go 已按上游 Python 的 **目录-only** 语义实现。
- 只重命名 `colonies/<old>` 和 `agents/<old>`；不修改 metadata/session/run/worker 自引用。
- 回归：`go_hive/go-hive/internal/server/routescolonies/colony_rename_parity_test.go`
- 决策：`go_hive/docs/colony-rename-repoint-decision.md`
- 差异账本已在 `alignment-differences.md` 标记关闭。

### API 读写矩阵

- 读：**176/176 PASS**
- 写：**175 probes / 175 PASS / 0 registered gap**
- 非 GET 合同路由：**99/131 probed**
- 剩余 32 条：**26 external-blocked + 6 not-safe**，每条在 `route-coverage.json` 中都有精确 `reason_code` 与 `block_class`
- 证据：`go_hive/docs/e2e-assets/api-write-full-20261203/REPORT.md`（`7bf03ee1d` 实测）
- 新增实测覆盖：女王会话 get/select/new、可启动 colony 的 load/unload、worker stop-all/unknown-stop、cancel-queen、resolve-missed、pending skill-install 批准、灵魂保存/回滚/建议接受、经本地 OpenAI-compatible stub 的模型槽位、`/bin/true` MCP health、Hive 通道测试发送、未知 provider key 校验、agent credential check（`verify=false`）
- 已登记 residual：DM 会话在 Go 是无 colony runtime，Python 有 unified `ColonyRuntime`；colony loaded 时上述 worker/cancel 路由一致，unload 后仍存在 fallback 差异（Go stop-all 返回 `No active colony`、unknown worker 503、cancel-queen 返回空 `workers`）。矩阵在 `matrix.json` 的 `dm_worker_fallback_observation` 中原样记录，不计 PASS；colony load 后 `queen_phase` 的 Python `independent` / Go `colony` 同样按 state 记录。

### C12 模块账本

- 273 项：**241 ported / 21 partial / 11 out_of_scope / 0 unported**
- `true_gap 0`，但 `partial` 和 `out_of_scope` 不能算作完全对齐。
- 证据：`contracts/module-inventory.json`、`go_hive/docs/reports/c12-residual-disposition-20261130.md`

### UI task probe 口径修正

经比对 `core/frontend/src/pages/queen-dm.tsx` 和 `TaskListPanel`：

- 页面加载后探测一次 task list；
- Action Plan 挂载时再探测一次；
- 2 次 one-shot 404 是 upstream 共同行为，不是 Go 差异。

因此已撤回此前的 Go-only 优化，并修正验收口径：

- `8bc457dec` — revert UI probe optimization
- `5cf17f339` — classify probes as upstream-parity behavior

## 4. 仍未完成/不能算完全一致的部分

### 4.1 真实行为差异

- SSE：公共 session SSE/replay 与 `/events/history` 已投影掉 Go per-turn lifecycle 帧，内部 bus/events.jsonl 保留；仍剩 9 条值级异常；keepalive 空闲相位已对齐；stop tail 已对齐。`execution_failed` / `execution_paused` 已判定保留：前者是 Go chat 失败文案的唯一公共载体，后者当前无 Go 生产者。
- 配置：4 个 Go-only `mcp.*` 键已删除；剩 1 个 go_partial、1 个 unread。
- 环境变量：4 个已登记 parse 差异、7 个 Python-only、43 个 Go-only。
- C12：21 个 partial / 11 个 out_of_scope。
- API：非 GET 已探测 99/131（其余 32 条为 26 external-blocked + 6 not-safe）；DM worker fallback 差异已登记。

### 4.2 有意接受差异

A15（凭证权限/原子写加固）、A30（skill 安装路径校验）、A31（YAML worker 扩展）、A39（前端 ghost/i18n 改进）、A40（pipeline API surface）、A41（Go HTTP 工具）、A42（Go AST 分析工具）仍按既有决策保留。

### 4.3 外部阻塞

- Windows 实机验证
- 真实 OAuth/provider token
- 真实第三方 MCP server
- GitHub Actions release（打 tag、上传制品）
- Linux 实机迁移（当前主要是 macOS）
- 非 GET 剩余 32 条：CRM/global-DB（14）、Telegram/Slack 校验（3）、Aden resync（1）、LLM/模型回合（8）、host reveal（3）、janitor（1）、live credential form（1）、Claude-Code queen-mail（1）。`route-coverage.json` 逐条记录 `reason_code` 与 `block_class`。

## 5. 验证与可复现

### 已执行

- 完整 `make ci`：**rc=0**，**7,108 tests**，C1–C14 全 PASS
- SSE stop tail：`ChatRuntime.emitStopTail` 在 `StopSession` 关闭路径补发最终 `loop_state_changed(executing)`；`TestEmitStopTailPublishesFinalLoopState` PASS；canonical golden **stop 18/18、113/113**（`docs/e2e-assets/sse-stop-tail-20261205/REPORT.md`）
- API routes / OpenAPI / consistency / coverage 生成物已刷新；C6、C13、consistency、coverage 均通过
- A43 后 `make ci-mirror`：**7,099 tests，rc=0**
- API 读矩阵：**176/176**
- API 写矩阵：**175/175**
- 非 GET 合同覆盖：**99/131 probed，32 条结构化分类，0 条未分类**
- 前端：**52 files / 334 passed / 7 skipped**
- A43 定向测试：`TestRenameLeavesSelfReferencesLikePython` 通过
- 桌面 1440 / 移动 390 真实浏览器渲染检查

### 证据入口

- `go_hive/docs/acceptance-progress.json`
- `go_hive/docs/acceptance-checklists-20261202.md`
- `go_hive/docs/alignment-gaps-20261202.md`
- `go_hive/docs/alignment-differences.md`
- `contracts/invariants.json`
- `contracts/module-inventory.json`
- `go_hive/docs/consistency-matrix.json`
- `go_hive/docs/function-parity-matrix.json`
- `go_hive/docs/e2e-assets/api-write-full-20261203/REPORT.md`
- `go_hive/docs/e2e-assets/github-ci-20261203/README.md`
- `go_hive/docs/e2e-assets/ui-residual-20261203/WORKER-DETAIL-RECHECK.md`

## 6. 完成定义（DoD）

只有在以下条件全部满足时，才可以对外说“go_hive 与 Hive 完全对齐”：

- [ ] 45 项验收矩阵全部达到 A，或每一项 P/R/B 都有明确接受决策和证据。
- [x] API 全部非 GET 路由有探测或明确不可测理由（99 probed，32 条 external-blocked / not-safe）。
- [ ] SSE 剩余事件/帧/相位差异全部修复或正式接受。
- [ ] env/config 的 `parse_differs`、`go_only`、`go_partial`、`unread` 全部关闭或正式接受。
- [ ] C12 的 partial/out_of_scope 有逐项终态，不仅 `true_gap 0`。
- [ ] Windows/Linux 实机迁移通过。
- [ ] 真实 OAuth、provider token、第三方 MCP 至少各有一组真实凭据/服务验证。
- [ ] UI 390px 布局和像素基线完成，或明确不纳入验收。
- [ ] GitHub Actions release 产物可下载并验证。

**当前未达到上述 DoD，因此本报告不将 go_hive 表述为“完全一致”。**

## 7. 最近相关提交

- `5e05d3c8d` — fix(sse): emit Python-compatible shutdown tail
- `a40a04d53` — docs(governance): 6h recheck at 2026-12-05 12:05
- `c5287f06e` — docs(consistency): refresh evidence after keepalive parity
- `c95a41b02` — docs(acceptance): refresh progress after keepalive parity
- `fb51e0936` — docs(report): record SSE keepalive parity
- `e6a0f8648` — fix(sse): reset keepalive idle phase after events
- `077305206` — docs(parity): sync current SSE projection metrics
- `352810732` — docs(report): record SSE public projection golden
- `e530a93ae` — docs(appearance): refresh SSE projection metrics
- `ecd06435a` — contracts(sse): refresh public projection golden
- `178b0f174` — docs(report): record API probe and lsp stabilization
- `95f0d8cfb` — fix(lsp): preserve cancellation during server start
- `1e79ff98e` — docs(api): refresh coverage manifests after matrix probes
- `917c72246` — test(cli): use late-write-safe temp dir for credential status
- `9e91508ab` — docs(api): refresh evidence for the formatted matrix run
- `4605cea33` — docs(api): record 99/131 non-GET probe coverage
- `15506c74a` — style(api): format the write matrix harness
- `71f22eecc` — test(api): execute 18 more non-GET route probes
- `86b37ac81` — test(sse): pin failure/pause frames outside the public projection
- `0f1591ce2` — docs(tools): note internal-only MCP namespace seam
- `b8ed4cc55` — docs(sse): record history projection closure
- `19f2cdaa0` — docs(sse): refresh coverage after history projection test
- `f3a596ebf` — fix(sse): avoid phantom history page from hidden prefix
- `e7f0a9f64` — fix(sse): hide Go-only per-turn lifecycle frames in events history
- `317891940` — fix(config): remove Go-only configuration.json mcp block
- `0d16568ea` — docs(report): record SSE public projection
- `a989cbece` — docs(sse): refresh contracts and projection evidence
- `972d3d054` — fix(sse): project Go-only per-turn lifecycle frames out of public feed
- `4a79fad2c` — docs(coverage): refresh registry after contract snapshots
- `944f3e6f3` — docs(consistency): refresh after API contract snapshot
- `cf929dfa2` — contracts: refresh API routes and OpenAPI snapshots
- `97fef587d` — docs(parity): mark A43 closed in difference ledger
- `5cf17f339` — docs(acceptance): classify task probes as upstream-parity behavior
- `8bc457dec` — revert(ui): keep upstream task-list probe behavior
- `cd6374286` — fix(parity): follow upstream directory-only colony rename (A43)
- `045af28b6` — chore(parity): refresh generated artifacts after A43 close
- `c771ab3d8` — docs(analysis): add Hive AST/CFG/PDG call and property graph report
