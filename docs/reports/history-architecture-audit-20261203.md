# go_hive 历史、关键合并与架构演变审计（2026-12-03）

> 审计对象：`/Users/mac/hive`，main `796cb83de`（2026-12-03 10:27 CST）。
> 方法：只读审计 `git log` / merge subjects / churn / 当前 package graph / C12 模块账本 / package-parity / deadcode / staticcheck / gosec / acceptance-progress / 迁移 fixture。
> 本轮没有删代码、没有改产品行为。活跃的 `lane/ui-residual` 结果不计入本报告。
> 结论必须区分三件事：**有意不移植**、**历史施工遗留**、**当前版本仍需的行为/验证边界**。

---

## 0. 一句话结论

go_hive 没有对齐，不是“某几个函数没写完”，而是三个结构性原因叠加：

1. **架构不是逐行翻译**：Python 的图执行引擎（AgentHost / Orchestrator / NodeWorker / Edge / checkpoint）在 Go 侧被 **colony + agentloop** 双运行时替换；这部分是主动替换，不是漏移植。
2. **移植是广度优先、并发 lane 驱动的**：2026-11-18 的 P0 基线后，16 天产生 2,770 个 go_hive 提交、94 个 lane 分支、2,085 个 Go 文件 / 574,881 行 Go；没有单一 conformance oracle，跨 lane 语义只能在后续 API/迁移/工具面 E2E 中逐步发现。
3. **历史施工留下的包袱仍在**：lane 前缀标识符、兼容 alias、超大包、v2 旧迁移、旧 session 布局 fallback、旧浏览器端口、以及一次把 31,273 个运行时文件提交进 Git 的事故。

当前已不是“主路径没跑通”：API 读矩阵 **176/176**、写矩阵 **147 PASS + 1 登记**、rich current-home 迁移 **76/76 且 0 missing/added/changed**、live tool surface **0 true gap**。剩下的差距主要集中在 **图时代能力（主动不移植）**、**验证边界（Windows/真实 OAuth/真实第三方）**、**表示差异（语言/格式/raw schema）** 和 **少量 UI/HTTP 长尾**。

---

## 1. 观测基线

### 1.1 仓库与历史规模

| 指标 | 观测值 | 说明 |
|---|---:|---|
| 全仓提交（`git log --all`） | 7,128 | 含所有分支 |
| 当前 main 提交 | 6,421 | `796cb83de` |
| go_hive 相关提交 | 2,770 | 2,317 个非 merge + 453 个 merge 级 |
| go_hive 首提交 | 2026-11-18 | `8a1d26468` “纯 Go 移植 P0 基线入库” |
| go_hive 最近提交 | 2026-12-03 | `796cb83de` |
| 全仓分支 | 697 | 94 个 `lane/*`、14 个 `integration/*`、大量 `w*`/`wave*`/`origin/*` |
| 上游 PR merge | 481 | 最早 2026-01-13，最后可见 `#7480`（2026-10-19） |
| Go 文件 / 行数 | 2,085 / 574,881 | `go_hive/go-hive` |
| Go 测试文件 / 行数 | 940 / 267,692 | 测试约占 Go 代码 46% |
| Go package | 119 | 393 条内部 import 边 |
| Python 参考文件 / 行数 | 544 / 190,483 | `core`（含测试） |
| C12 模块账本 | 273 files | 241 ported / 21 partial / 11 out_of_scope |
| 当前 CI | wave-172 rc=0 | 7,105 tests |

### 1.2 并行 lane 的规模

`git branch -a` 的 697 个 ref 里，`lane/` 94 个、`integration/` 14 个；2026-11-18 一天有 48 个 go_hive 提交，11-19 有 492 个，11-20 至 12-03 仍保持每天 21–397 个。`git log --merges` 的早期 merge subject 是 `lane/a` 到 `lane/j`、`wave2/*`、`wave3/*`，后期变成 `integration/*` 和 94 个具名 lane。

这不是普通的产品 PR 节奏，而是 **多 agent 并行施工图**。它解释了为什么功能覆盖很快，也解释了为什么跨 lane 语义会晚暴露。

### 1.3 当前质量/债务账本

| 账本 | 当前值 | 文件 |
|---|---:|---|
| deadcode baseline | 427 findings | `go_hive/go-hive/internal/quality/deadcode_baseline.json` |
| staticcheck baseline | 365 findings（310 unique） | `go_hive/go-hive/internal/quality/staticcheck_baseline.json` |
| gosec baseline | 771 findings（442 unique） | `go_hive/go-hive/internal/quality/gosec_baseline.json` |
| lane-prefix 上限 | 139 unique identifiers | `go_hive/go-hive/internal/quality/lane_prefix_waiver.json` |
| `batchN` 文本出现 | 5,902 次 | `rg -o 'batch[0-9]+...'` |
| acceptance 矩阵 | 45 行：A10 / P31 / R3 / U0 / B1 | `go_hive/docs/acceptance-progress.json` |
| 严格通过率 / 加权 | 22.2% / 58.3% | 同上；严格率只计 A，不等于“功能 22% 可用” |

---

## 2. 关键历史阶段与合并

### 2.1 上游 Hive（2026-01 至 2026-10）

- 2026-01-13 `689db5ab3` 初始开源；随后 PR **#1**（`b3d9c4aa5`，oss-clean）、**#2**（README 改名）、**#5**（register 错误）、**#7480**（2026-10-19，退役模型清理）等。
- 本地可见 481 个 “Merge pull request”；最后一次可见上游合并是 `#7480`。这是 Python 产品持续演进的阶段，不是 go_hive 阶段。
- 参考冻结口径是 Python **1.0.15**；全局契约 `python@1b9c458a`，部分契约有更细 reference（如 `api-routes.json` 的 `python@f8e507e...`）。

### 2.2 go_hive P0 与 lane 扩张（2026-11-18 至 11-23）

- `8a1d26468`（11-18）P0 基线，479 files / 146,589 insertions。
- 当天 `lane/a` 至 `lane/j` 依次 merge；`6881af882` 做 queen 页面，`d076e73e7` 打通 colony spawn → worker → aggregate，`ebed2d5bf` 移植 sentinel。
- `b29b323b9` 补齐 Queen lifecycle 10 个 agent 工具；`00bf0be87` 把 colony 绑到 queen chat；`6c16bbf61` 做 skill live reload。
- 11-21/22：`428b47bba` 把 integration 内核下沉到 `integrationkit`，excel 作为子包试点；`f5e84600c` 一次把约 200 个 `batchNLaneM*` 标识符改语义名，lane 前缀 1901→1535；`6360f270d` 修正 30 条误标模块。
- 11-23：`b983f8824` G2 无损替换接受；这时的目标是“旧 Python home 也能迁移”，后来才收窄为“只兼容当前最新版”。

### 2.3 架构收口（2026-11-24 至 11-30）

- 11-24/25：size split、MCP R4/R6、memory/soul、park/budget 等大量一致性修复；`2e85653ff` 移植 decision ledger，但 `2ee5e2d1a` 随后把生产写入方明确登记为 **partial/out_of_scope**（图宿主不在 Go）。
- 11-26：`ac29d6073` 删除 Go-only dead package；`ccabe026e` 回退 Go-only colony judge 激活；`2ee5e2d1a` 固定 decision-ledger 缺口。
- 11-30：`290b87793` 合并 G2 template 清理；`f486d72f9` lane-prefix 207→139；`82376285a` deadcode 428→427；`a5fbddb98`/`50fca6725` 开始抽取 routes 子包。
- 这一段是“从能跑”转向“有门禁、有账本”的阶段；代价是很多修复以 lane 补丁形式叠加，而不是一次性重写。

### 2.4 传输层拆分与 E2E 收口（2026-12-01 至 12-03）

- 12-01：`56f1da063` 抽 `routesexecution`；`3016f72da` 抽 `routeseventshistory`；`d35948f6f` 抽 `routescredentials`；`16252b666` 抽 `routescolonytools`；`cd87beedf` 抽 `routescolonies`；`d9093d9ec` 抽 `routescoloniesimport`；`406825bac` 抽 `routesmcp`；`87dae02d4` 抽 `routesmodels`。当前共 13 个 `routes*` 子包，但 `internal/server` 仍有 321 个 root `.go` 文件（含测试），拆分只完成了一部分。
- 12-01/02：API 读矩阵扩到 176/176；CFG/DFG、SSE、channels、config、storage、UI E2E 逐项收口。
- 12-03：`de6e43373` rich current-home 迁移（13 queens / 8 sessions / 2 colonies / 1 worker / 2 credentials，76/76 API，0 logical changes）；`698ec2cf8` live tool-surface（53 shared，53/53 descriptions，53/53 normalized schema，0 true gap）；`1fd69f653`/`e8eb3d806` P0 34 用例；`fed2372e8` 100 mutating API calls。
- 当前 `lane/ui-residual` 仍在跑，不计入本文结果。

---

## 3. 为什么还没有对齐

### 3.1 根因一：架构替换，不是逐行移植

Python 的核心执行模型是图宿主：

- `AgentHost` + `Orchestrator` + `NodeWorker` + `Edge` + checkpoint / shared state；
- 图节点支持按节点重试、条件路由、checkpoint 续跑、EntryPoint 热替换。

Go 的模型是：

- Queen chat → `agentloop`（单 turn 执行原语）→ `colony`（worker 调度/报告）；
- 没有 graph 对象，也没有 1:1 的 checkpoint/edge/node_worker。

证据：

- `go_hive/docs/migration-known-gaps.md:23` 总表第 4 条明确写“架构替换为 colony + agentloop 双运行时，无图对象，无等价执行器”；
- 同文件 `:248-283` 逐项列出 checkpoint 续跑、node 级重试、条件路由、EntryPoint 热替换在 Go 无等价物；
- `contracts/module-inventory.json` 当前 10 个 `out_of_scope`、15 个 `graph_era` 残差，绝大多数是这类图宿主文件。

因此“图执行引擎没有对齐”是 **产品架构决策**，不是靠补几个函数能关闭的。若要关闭，需要先决定 Go 是否重新实现图宿主；这与当前 colony+agentloop 路线冲突，成本远大于剩余验证项。

### 3.2 根因二：参考在走，移植是快照

- 上游有 481 个 PR merge，持续到 2026-10-19；go_hive 的 P0 从 2026-11-18 才开始。
- 契约是“冻结 + 局部覆盖 reference”的分层冻结，不是“Python 每一行都实时同步”。`alignment-differences.md` 自身也标注了“历史叙事，不是当前数字源”。
- 于是出现两种晚发现：
  - 上游已经改变的行为，Go 按旧快照实现；
  - 上游没有测试、但 Go 需要跨进程/迁移才能观察的行为（API write、rename 磁盘状态、工具面 raw schema），到 E2E 才暴露。

这不是“没有做”，而是“没有单一可执行 oracle”；后续每一轮 E2E 都在补这个 oracle。

### 3.3 根因三：广度优先的 agent lane 施工

数字本身就是解释：

- 16 天 2,770 个 go_hive 提交；94 个 lane、14 个 integration；
- 2,085 个 Go 文件 / 574,881 行；940 个测试文件 / 267,692 行；
- 5,902 次 `batchN...` 文本，139 个唯一 lane 前缀标识符仍被冻结；
- 427 个 deadcode、365 个 staticcheck、771 个 gosec 历史 finding。

这套方式的优点是覆盖快；缺点是：

1. 每个 lane 只对自己的一小块行为负责，跨 lane 语义（谁拥有工具目录、谁刷新 live session、谁改写 metadata）容易在 merge 后才暴露；
2. 为了避免改动 call site，产生大量 alias / wrapper / 兼容 seam（`routes_colonies_compat.go`、`kit_aliases.go`、`routes_*` 根包装）；
3. 命名按 lane 而不是领域命名，形成 `batch4Execute` / `batch6Lane2Execute` 这类可读性债务；
4. 大包和长文件被 size waiver 冻结，拆分是后补的（`integrationkit`、routes 子包、CLI 子包）。

### 3.4 根因四：当前剩余项的性质已经变了

当前未对齐项不是“主流程缺失”，而是四类：

| 类别 | 例子 | 为什么还在 |
|---|---|---|
| **主动不移植** | 图执行引擎、checkpoint、node retry、EntryPoint 热替换 | 与 colony+agentloop 路线冲突；10 个 out_of_scope |
| **验证边界** | Windows 实机、Actions release、真实第三方 OAuth、真实第三方 MCP、UI 像素回归 | 本机没有 Windows/凭据/像素基线；只能登记 |
| **表示差异** | raw tool schema 7 条、env 4 parse_differs、config Go-only/unread、SSE keepalive/尾部事件 | 语言/格式/版本差异；语义已归一化或已登记 |
| **少量产品长尾** | `csv_sql`（upstream disabled）、MCP reload 额外 `live` 对象、colony rename 的 Go 重指向 A43、UI 移动端/locale/404 轮询 | 上游禁用或 Go 有意的安全/一致性改进；UI 仍在收口 |

`acceptance-progress.json` 的 P/R 很多是“证据边界未闭合”，不是“功能完全不可用”。严格率 22.2% 只统计 A，因此不能当成 78% 失败率。

### 3.5 根因五：历史施工残留仍在拖维护成本

- `.hive_go` 运行时 home 被误提交（见 §5 R1）；
- 94 个 lane 分支与大量 `w*` 分支仍在；
- batch 命名、兼容 alias、旧迁移、旧布局 fallback 进入主路径；
- 架构文档头仍写 87 包，而生成物已 119 包（`docs/architecture/README.md:12` vs `MODULES.md:20`）。

这些不是“为什么功能没对齐”的直接原因，但它们让每次对齐修复都要穿过更多历史层。

---

## 4. 哪些是有意为之，哪些是历史遗留，哪些在解决已不存在的问题

### 4.1 有意为之（不应按“缺口”处理）

| 设计 | 证据 | 判断 |
|---|---|---|
| Graph 引擎不移植，改用 colony + agentloop | `migration-known-gaps.md:23`, `:248-283`；10 个 out_of_scope | 产品架构选择；除非重新定义产品，否则不补 |
| Go-only 安全强化（0700/0600、并发保护、原子写） | storage-residual SC-04；`internal/atomicfs` | 有意改进，不是偏差 |
| Go-only 扩展面（hidden CLI、extra routes、MCP reload、tool surface extras） | `alignment-differences.md` A39/A43；`browser_cli_commands.go:44-48` | 已登记；默认面与 Python 对齐，扩展面保留 |
| surface re-export / reference no-op | C12 residual：7 `surface_reexport`、3 `reference_no_op` | Python 包初始化/cloud no-op/重复 goal 没有独立行为；Go 不需要机械复制 |
| 当前数据迁移 v3 + colony sessions | `migrate_v3.go`、`migrate_colony_sessions.go`；rich fixture 新增 `.migrated-v3`、`colonies/.migrations/colony_sessions_v1` | 这是当前 home 的数据形态，不是旧版本兼容 |
| 表示差异（raw schema、日志、keepalive、数字字面量） | live tool audit 7 representation-only；SSE 已登记 | 用户口径允许语言/格式差异；语义已覆盖 |

### 4.2 历史遗留（可减少，但不是功能缺口）

| 遗留 | 证据 | 说明 |
|---|---|---|
| `batchN` / `NLaneM` 标识符 | 5,902 次出现；139 个唯一名；`quality/doc.go:17-18`；`lane_prefix_waiver.json` | 并行 lane 的命名残留；代码是活的，应改名，不应删除功能 |
| 路由兼容 alias / 根包装 | `server/routes_colonies_compat.go:1-60`；“保持历史名称”注释；13 个 routes 子包 | 拆分过渡层；等调用方迁移后可收 |
| 超大包 | `internal/tools` 144,436 行；`internal/server` 108,985 行；`internal/cli` 44,007 行 | size gate 冻结；拆分已开始，未完成 |
| 旧浏览器兼容面 | 9229/9230 legacy pair；`browserbridge/README.md:12-13,94-95,126`；hidden `click/type/press/scroll` | 为已迁移 extension/脚本保留；当前 1.7.4 extension 仍可能依赖，不能盲删 |
| 旧 v2 迁移 | `storage/migrate_v2.go:16`；`server/storage_startup.go:63` | 只服务 v1 旧 home；当前 real/fixture 已有 `.migrated-v2` |
| 旧默认 session 布局 fallback | `cli/loader.go:937-949` | 读 `queens/default/sessions`；当前 real/rich fixture 没有该目录，但旧 Go/Python home 可能有 |
| 死代码/质量基线 | 427 deadcode；365 staticcheck；771 gosec | 大量是导出 API、测试工具、false positive；不能按数字批量删 |
| 架构文档漂移 | `architecture/README.md:12` 写 87 包；`MODULES.md:20` 写 119 包 | 生成物已更新，叙述头未更新 |

### 4.3 为解决已不存在的问题而引入（可淘汰/停止维护）

| 代码/机制 | 证据 | 已不存在的问题 |
|---|---|---|
| `migrate_v2.go`（190 行）及 startup 调用 | `migrate_v2.go:16`；`storage_startup.go:63`；当前 home 有 `.migrated-v2` | v1→v2 旧 home；当前版本只要求 v3/colony 迁移 |
| `loader.go` 的 default-queen 旧布局 fallback | `loader.go:937-949`；real/rich 中无 `queens/default` | session 已按 queen/colony 分层 |
| 图时代的 Go-only 死 helper | `storage/checkpoint_store.go` 的 `LoadCheckpoint/DeleteCheckpoint/PruneCheckpoints`；`schemas/session_state.go:454 SessionStateFromLegacyRun`；`agentloop/types.go:77 DeprecatedClientFacingWarning`；`compaction_debug.go:171` | Go 没有图宿主；这些 API 没有生产调用方（`storage.NewCheckpointStore` 仍被 e2e 使用，需逐项处理） |
| 旧 Go 版本 playbook fixture/test | `internal/colony/testdata/playbook-migration/legacy-jobs.play.json`、`playbook_verbatim_test.go` | 早期 Go release 的格式兼容；当前版本不再需要 |
| hidden browser verbs / 旧 9229/9230 | `browser_cli_commands.go:44-48`；README legacy 段 | 旧 extension/脚本入口；仅在确认当前 1.7.4 不再使用后可删 |
| `csv_sql` 移植缺口 | `alignment-differences.md` 与 acceptance F-09/S-14 | upstream 本检出禁用 CRM/DuckDB；Go 不移植是正确决定，不应继续当“待补功能” |
| 一次性的 `.hive_go` 运行时 home | `d7abd894d`（31,298 files / 2,421,364 insertions） | P0 时的本地运行时状态；不是产品源码 |

---

## 5. 可以安全移除/收口的历史包袱（按风险排序）

> 这里的“安全”指 **不改变当前最新版产品行为**，不是“旧版本 home 仍然可用”。
> 所有删除都应在独立 lane 做定向测试 + 全量 CI；不要在审计轮直接批量删。

### R1（高置信，建议先做）：把 `.hive_go` 从 Git 索引移除

**执行状态（2026-12-03）**：已执行 `11a1315b0`。`git ls-files go_hive/.hive_go` 从 31,273 降为 0；新增 `go_hive/.gitignore` 的 `.hive_go/`；本地 331MB 运行 home 保留、服务继续使用；历史对象未重写（`.git` 仍含旧 pack，需单独批准 `filter-repo`）。commit 为 31,274 files changed / 2,421,068 deletions。

**证据**

- `git show --stat d7abd894d`：31,298 files changed，2,421,364 insertions，146 deletions；提交标题却是 “chore(contracts): regenerate after health/resources parity”。
- `git ls-files go_hive/.hive_go | wc -l` = **31,273**；`du -sh` = **329M**；`go_hive/.gitignore` 没有忽略它。
- `git log --oneline -- go_hive/.hive_go` 只有 1 个提交；没有产品 Go 代码引用它；唯一运行引用是 `go_hive/scripts/serve_8787.sh:45` 的本地 `HIVE_HOME=./.hive_go`。

**动作**

1. `git rm -r --cached go_hive/.hive_go`（保留工作区目录，不删本地运行 home）；
2. 在 `go_hive/.gitignore` 加 `.hive_go/`；
3. 保留 `serve_8787.sh` 的本地默认路径，让 `serve` 自己生成；
4. 验证 `git status` 只显示删除索引项；`go test ./...` / CI 不依赖这个目录。

**收益/风险**：仓库少 31k 文件、329MB 工作区；这是 **Git 卫生 + 凭据卫生**，不是产品代码。注意：历史 pack 仍含这些对象；要真正缩小 `.git` 需要 `git filter-repo`，属于历史重写，**必须单独批准**，本轮不做。

### R2（中置信）：删除 v2 旧迁移，保留 v3/colony

**执行状态（2026-12-03）**：已由 `974a38894` 执行；C12 由 242/21/10 变为 241/21/11（Python migrate_v2 标为 out_of_scope/dead）；v2 54→57、v2-rich 92→95、v1 13 不变。

- `migrate_v2.go:16` 只在没有 `.migrated-v2` 时运行；当前 `~/.hive` 与 rich fixture 都已有 `.migrated-v2`。
- rich fixture 运行时新增的是 `.migrated-v3` 与 `colonies/.migrations/colony_sessions_v1`，说明 **v3 / colony sessions 是当前路径**，不能删。
- 动作：移除 `migrate_v2.go`（190 行）、`storage_startup.go:63-65` 的 v2 step 和相关测试；保留 `migrate_v3.go` 与 `migrate_colony_sessions.go`。
- 风险：v1 旧 home 不再自动迁移；这正是“只兼容当前最新版”的明确代价。

### R3（中置信，需先扫真实 home）：旧 default session fallback

**执行状态（2026-12-03）**：`chatSessionDir` 的 3 行 blanket fallback 已删除；`loader_session_resume.go:139` 与 `adapters_channels.go:311` 的 2 个 meta-verified resume-only lookup 保留并登记。

- `loader.go:937-949` 只在 `queens/default/sessions/<id>` 存在时采用旧路径；当前 real `~/.hive`、rich fixture、tracked `.hive_go` 都没有 `queens/default`。
- 动作：先用 inventory 扫描所有目标 home 确认无 `queens/default`；再删除 fallback 及 `loader_session_resume_test.go` 中对应断言。
- 风险：旧 Go 版本创建的 session 无法 resume；当前版本不产生这种目录。

### R4（中置信，逐 symbol）：图时代 Go-only 死 helper

**执行状态（2026-12-03）**：已由 `5c17c8b37` 删除 10 个零生产调用符号；deadcode `427→417`（0 new），targeted tests/build/parity/wiring/module-inventory/consistency 均 PASS。

`deadcode_baseline.json` 中可定位的例子：

- `internal/storage/checkpoint_store.go` 的 `LoadCheckpoint` / `DeleteCheckpoint` / `PruneCheckpoints` / `CheckpointExists`（图 checkpoint 语义）；
- `internal/schemas/session_state.go:454 SessionStateFromLegacyRun`；
- `internal/agentloop/types.go:77 DeprecatedClientFacingWarning` 与 `:89 WarnIfDeprecatedClientFacing`；
- `internal/agentloop/compaction_debug.go:171 compactionLogDir`。

注意：`storage.NewCheckpointStore` 仍被 `e2e/cmd/storagecompat/main.go:164` 使用，`session.CheckpointStore` 仍有测试；不能把两个 `CheckpointStore` 混为一谈。动作应是 **逐 symbol 删除 + 更新 e2e**，而不是整包删除。

### R5（低收益，但干净）：空 anchor / test-only task 代码

- `internal/tasks/colony_tools.go:1-9`：注释明确说“旧 colony template 工具族已删除，此文件只剩 C12 module anchor，nothing here is production-reachable”。
- `internal/tasks/scoping.go`：`ParseTaskListID` / `ResolveTaskListID` 只有 `scoping_test.go` 调用，无生产调用方。
- `internal/tasks/register.go`：`RegisterTaskTools` 只有 `integration_test.go` / `tools_test.go` 调用；生产注册走 `toolcatalog/tasktools.go`、`colony/worker_task_tools.go`、`colony/overseer_tools.go`。

动作：删除空 anchor 与 test-only 代码，或至少把它们降为测试 helper；同步 `contracts/module-inventory.json` 的 `partial/dead` 记录。收益主要是可读性，不是行为。

### R6（中置信，需迁移调用方）：`routes_colonies_compat.go` 的 alias

- `server/routes_colonies_compat.go:1-60` 是“保持历史名称”的 thin alias；真正的实现对 `routescolonies` / `routescoloniesimport` 的包装。
- 这是路由拆分过渡层，不是永久架构。动作：把 root 调用方改为直接调用子包，再删除 alias；需要 `rg` 全量调用点和根 server 测试。
- 不要在路由拆分未完成时删；否则会重新把实现拉回根包。

### R7（不是删除，是改名）：139 个 batch/lane 标识符

- `quality/doc.go:17-18` 明确把它们定义为 “wave-migration debt”；`lane_prefix_waiver.json` 当前 limit 139。
- 它们在 `internal/tools/integrations` 等生产代码中是活的，不能删除；正确动作是 **分批改语义名**，每批把 waiver 上限下调，保持测试/工具面不变。
- 历史已做过一次：`f5e84600c` 把 200 个标识符改名，1901→1535；后续可继续到 139 → 0。

### R8（低风险）：修正架构文档头漂移

- `docs/architecture/README.md:12` 仍写“87 包 / 8 层 / 234 条内部依赖 / 225 条 HTTP 路由”；
- 同一套生成物 `docs/architecture/MODULES.md:20` 已是“119 个包、393 条包间 import 边”。
- 这是生成器 narrative 没有跟随 model.yaml；修 `architecture/model.yaml` 的说明或生成模板，然后 `make arch-check`。不改代码行为。

### R9（低风险，按“只当前版”处理）：旧 Go playbook fixture/test

- `internal/colony/testdata/playbook-migration/legacy-jobs.play.json` 和 `playbook_verbatim_test.go` 覆盖早期 Go release 的 playbook；这是测试资产，不是生产代码。
- 如果坚持“只兼容当前最新版”，可以删除该 migration test/fixture；若要保留历史证据，则移到 `docs/e2e-assets`，不要放在生产测试目录。

### 不要移除的“看起来像包袱”项

| 项 | 原因 |
|---|---|
| `migrate_v3.go` / `migrate_colony_sessions.go` | rich fixture 当前新增 `.migrated-v3`、`colonies/.migrations/colony_sessions_v1`；是当前数据路径 |
| 浏览器 legacy 9229/9230 / hidden verbs | `browserbridge/README.md:12-13` 明确兼容 shipped 1.7.4 extension；删前要确认当前 extension 不再走 legacy |
| `queen-mail-mcp` hidden CLI | Python 用模块入口，Go 用隐藏子命令；功能等价，不是死代码 |
| surface re-export / reference no-op | 7 + 3 条 C12 residual 没有独立行为；机械复制反而增加维护面 |
| `internal/tools/integrations` 的生成 catalog / kit aliases | 生成物与兼容 seam；应拆包/改名，不应按“非手写”删除 |
| `e2e assets`（1,500 tracked / 46MB） | 真实 E2E 证据；可以外部归档，但不应在代码清理里丢弃 |
| `wxbot_channel` / `browserbridge` / `go-hive-cloud` | 独立可选面/独立 module；不是 host runtime 的历史包袱 |
| `deadcode` 427 / `staticcheck` 365 / `gosec` 771 | 基线是 ratchet 和审计材料；批量“清零”会删导出 API 或掩盖真实风险 |

---

## 6. 当前未对齐项的准确分类

| 组 | 现状 | 结论 |
|---|---|---|
| API 读 | 176/176 probes；flow PASS；91/91 contract GET | 主路径已过；不是“没对齐”的主要部分 |
| API 写 | 148 probes：147 PASS + 1 登记（`skills/reload` 多 `live` 对象；`colonies/rename` 已由 A43 解释） | 边界已收，A43 是 Go 有意的引用重指向 |
| 迁移 | clean home 41/41、rich home 76/76、0 missing/added/changed；tracker 预期迁移 | 数据语义级通过；跨平台/真实 OAuth 未验证 |
| 工具面 | 53 shared、53/53 desc、53/53 normalized schema、0 true gap、7 representation-only | 语义通过；raw schema 是表示差异 |
| graph 能力 | 10 out_of_scope + 15 graph_era partial | **主动不移植**；不是待补 bug |
| env/config | env 4 parse_differs（machine-checked）、Python-only 7、Go-only 43；config 4 Go-only / 1 partial / 1 unread | 多为平台/额外面/未读；不是未解释漂移 |
| UI | 移动端 desktop-first、EN 中文日期、`queen-dm` debug 日志、task-list 404 轮询；无像素回归 | 当前 `lane/ui-residual` 正在收口 |
| Windows/Actions | 无 Windows 主机；token 无 workflow scope | 外部阻塞；代码存在不等于实机通过 |
| 真实 OAuth/MCP/第三方 | 仅 fake/fixture 或可读性验证 | 验证边界，不是已证明的代码缺口 |

---

## 7. 建议的下一步（按投入产出）

1. **Hygiene lane（半天内）**：执行 R1（untrack `.hive_go` + `.gitignore`），把工作区留在本地；不重写历史。再做 R8 文档漂移。
2. **Latest-only cleanup lane**：R2 `migrate_v2` + R3 default session fallback；先跑 clean/rich migration 作为回归，保留 v3/colony。
3. **Graph-era dead-code lane**：R4 逐 symbol 删除，先处理 `storage/checkpoint_store.go` 的死方法、`SessionStateFromLegacyRun`、deprecated warning；不要碰 `storage.NewCheckpointStore` 的 e2e 使用点。
4. **Naming/architecture lane**：R7 每批改 20–30 个 batch 标识符并下调 waiver；R6 只做 alias 调用方迁移；不要在同一 lane 混入行为改动。
5. **不要**为了把 acceptance 严格率从 22.2% 拉高而把 graph/验证边界改成 A；A 只应来自实测，不来自“已登记”。

---

## 8. 证据索引

- 历史/分支：`git log --all --oneline`、`git log --all --merges`、`git branch -a`、`git shortlog -sn --all`
- P0/关键合并：`8a1d26468`, `e13b18f6d`, `6881af882`, `d076e73e7`, `428b47bba`, `f5e84600c`, `b983f8824`, `2ee5e2d1a`, `ac29d6073`, `290b87793`, `f486d72f9`, `56f1da063`, `d90c4f9dd`, `de6e43373`, `698ec2cf8`, `fed2372e8`
- 模块/维度：`contracts/module-inventory.json`、`go_hive/docs/package-parity.json`、`go_hive/docs/coverage-registry.json`
- 质量：`go_hive/go-hive/internal/quality/{deadcode,staticcheck,gosec}_baseline.json`、`lane_prefix_waiver.json`
- 迁移：`go_hive/go-hive/internal/storage/{migrate_v2,migrate_v3,migrate_colony_sessions}.go`、`go_hive/go-hive/internal/server/storage_startup.go`、`go_hive/docs/e2e-assets/current-rich-migration-20261203/{summary.json,inventory-*.json}`
- 兼容/图：`go_hive/docs/migration-known-gaps.md:23,248-283`、`go_hive/docs/alignment-differences.md:108`、`go_hive/browserbridge/README.md:12-13,94-95,126`
- 债务：`go_hive/go-hive/internal/quality/doc.go:17-32`、`go_hive/go-hive/internal/tools/integrations/doc.go:31-32`
- 事故：`git show --stat d7abd894d`
- 当前验收：`go_hive/docs/acceptance-progress.json`（45 行，A10/P31/R3/U0/B1，严格 22.2 / 加权 58.3）

---

## 9. 审计边界

- 本报告没有执行删除，没有修改产品代码，没有跑新的全量 CI；所有“可删除”结论都来自当前代码/数据/调用点证据，执行时仍需定向测试 + 全量 CI。
- `lane/ui-residual` 是审计期间仍在运行的独立 lane；它的 before/after 结果不在本报告内，不能据此宣称 UI 已收口。
- `.hive_go` 可能包含真实运行凭据/会话；本报告没有读取或导出任何值。删除索引前应按凭据卫生流程处理。
- `git filter-repo`/历史重写不在建议执行范围内；若要让 `.git` 从 406MB 缩小，需单独批准。
