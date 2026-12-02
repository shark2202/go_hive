# hive/go_hive 一致性差异深度分析

> 分析对象：`/Users/mac/hive/go_hive`（Go 端口 `go-hive`）↔ 上游 Python 参考实现 `/Users/mac/hive/core`
> 分析时间：2026-11-24
> 代码基线：`099b5a7fe reports: slot 20261124-18 索引更新`（2026-11-24 18:41 +0800）
> Go 移植基线：`8a1d26468 chore(go_hive): 纯 Go 移植 P0 基线入库`（2026-11-18 20:17:52 +0800）
> 仓库拓扑：`/Users/mac/hive` 为唯一 git 根，`core/` 与 `go_hive/` 均为其子目录（**上游不是独立仓库**，见 §9.1）
> 端口版本：`hive 1.0.27-go.1`（`internal/version/version.go:3`）
> 上游版本：`1.0.15`（`core/pyproject.toml`）
> 性质：**只读分析**。本文不修改任何产品代码。

---

## 0. 结论摘要

这份仓库的一致性工程做得比一般移植项目认真得多——有 9 份机器台账、2 个注解门禁、1 个 CI 工作流、以及逐字级的提示词对拍。但它的一致性**不是一个数字，而是七个互不等价的维度**，成熟度相差三个数量级：

| 维度 | 实测状态 | 判定 |
| --- | --- | --- |
| 路由存在性 | 222 → 226，有效缺失 **0** | 强 |
| 首轮提示词 / system prompt | 21,584 / 21,584 字符，diff **0 字节** | 强（最可靠） |
| CLI 表面 | `hive` 47/47、`hive-browser` 27/27，drift **0** | 强 |
| 响应体逐字对拍 | 105 PASS + 2 DECLARED + 0 FAIL，但只覆盖 **87/226 路由（38.5%）** | 中，且偏读侧 |
| 配置 / 环境变量 | config 131/137 aligned；env 68 aligned / 43 literal_only | 中，需人工判读 |
| 工具定义面 | 静态 59 vs 149（跨层口径）；运行时归一化后残差 **0** | 中，口径混乱 |
| SSE 事件面 | `VERDICT: PASS`，但**丢弃 36 帧 Go 独有 envelope** 才成立 | 弱 |

五条最需要处理的问题：

1. **台账冻结点撕裂**：9 份台账冻结在**横跨 1168 个提交**的不同时刻。承载值级比对的三份（`api-responses/`、`sse-frames/`、`api-proto-check.json`）停在 `76992b904`（2026-11-21 20:13），落后 HEAD **883 个提交**。但这 883 个提交几乎全是 `reports:`／文档／交付留档——上游 `core/framework/` 自 2026-11-22 起**零变更**（§9.2）。**「落后」的是台账，不是实现**，因此这项属于可一次性关闭的纯收益工作，不构成风险。
2. **写操作面基本没有一致性验证**：134 条写路由里只有 19 条有响应级探针（**14.2%**），GET 侧是 95.7%。全部 POST/PUT/PATCH/DELETE 的正确性验证靠的是 Go 单测，而不是两侧对拍。
3. **冻结脚本不在任何门禁里**：`freeze_api_responses.py`、`freeze_env_config_contract.py`、`export_api_routes.py`、`api_parity.py`、`check_api_proto.py`、`gen_package_parity.py` 在 `Makefile` 与 `.github/workflows/go.yml` 中命中数**全为 0**。台账靠人记得手动刷，所以它必然漂移（上面第 1 条就是结果）。
4. **注解门禁 ≠ 一致性门禁**：`check_parity.sh` 实跑 6,289 个测试全部通过，但它只检查「注释块里有没有 `Parity:` 或 `Parity-exempt:` 字样」。其中 **1,992 个（31.7%）是自由文本豁免**，无机器校验；`check_parity_targets.sh` 只验证注解指向的 Python 文件与符号**存在**，不验证行为一致。

5. **已确认一处真实行为缺陷（不是台账问题）**：`internal/server/profile.go:273` 用裸 `os.WriteFile` 覆盖 `user-profile.md`，绕过了 `memory_log`——每次保存用户资料都抹掉 `author`/`learned`/`confirmed` 三个 frontmatter 字段，且不在 `log.jsonl` 留痕（§9.4）。Go 侧 `WriteOptions.KeepAuthor` 已存在、注释里还点名了「Settings 页的 identity 行」，所以这是**绕过而非能力缺失**；覆盖它的测试标着 `Parity-exempt`，门禁完全看不见。全仓同类裸写排查后，仅此一处。

一句话总结：**这个项目的强一致性是真实的（提示词、CLI、路由），弱一致性也是真实的（SSE、写操作面、台账时效），而门禁系统无法区分这两者。**

---

## 1. 一致性台账全景

### 1.1 九份比对台账及其冻结点

| 台账 | 冻结 commit | 冻结点日期 | 落后 HEAD | 版本标注 |
| --- | --- | --- | ---: | --- |
| `contracts/api-routes.json` | `bb1f7317a` | 11-24 17:46 | **13** | ref 1.0.15 / tgt 1.0.27-go.1 |
| `contracts/tool-definitions.json` | `504e3f33e` | 11-23 09:16 | 348 | — |
| `contracts/config-keys.json` | `826b1f39b` | 11-23 22:56 | 182 | ref 1.0.15 / tgt 1.0.27-go.1 |
| `contracts/env-vars.json` | `826b1f39b` | 11-23 22:56 | 182 | — |
| `contracts/api-responses/diff.json` | `76992b904` | 11-21 20:13 | **883** | 无版本标注，只有 commit |
| `contracts/sse-frames/diff.json` | `76992b904` | 11-21 20:13 | **883** | ref 1.0.14 / tgt 1.0.26-go.1 |
| `contracts/api-proto-check.json` | `76992b904` | 11-21 20:13 | **883** | 无 |
| `contracts/cli-surface.json` | `2bb0ec70c` | 11-21 22:47 | **861** | ref python / tgt go |
| `docs/package-parity.json` | `46dabdb56` | 11-24 01:44 | 136 | c12_baseline |

（`api-proto-check.json` 内部无 `generated_at` / 版本字段，只能靠 git 历史定位冻结点。）

> **口径修正（§9.1）**：上表已按 `git log -1 -- <file>` 的真实冻结点重算（HEAD `099b5a7fe`）。此前版本的 `api-routes.json`、`config-keys.json`、`env-vars.json`、`docs/package-parity.json` 四行 commit hash 与实测不符，已更正。「落后 N 个提交」在本文中**不代表行为漂移**——其中几乎全部是 `reports:`／文档／交付留档提交，上游 `core/framework/` 自 11-22 起零变更，详见 §9.2。

`contracts/` 下实有 **12 份 JSON**（另有 `api-responses/`、`sse-frames/` 两个目录式台账）。上表 9 份是**带两侧比对语义**的；其余 3 份（`builtin-skills.json`、`channel-plugin-protocol.json`、`queen-profile.schema.json`）是单侧契约/schema，不参与差异统计。`tool-capture-meta.json` 是采集元信息，随 `tool-definitions.json` 一起读。

冻结点撕裂有两个直接后果：

- **版本号对不上**：SSE 台账标的是 `ref 1.0.14 / tgt 1.0.26-go.1`，当前两侧已经是 `1.0.15 / 1.0.27-go.1`。台账里「已 PASS」的结论描述的不是当前代码。
- **台账之间互相矛盾**：SSE 台账把 `context_usage` 五个字段的差异归因为「prompt/tool 定义仍不同」，但 `docs/prompt-parity.md`（更新鲜）证明提示词已逐字一致、工具面归一化残差为 0。同一仓库里两份台账给出冲突解释，说明它们不是同一时刻的快照。

### 1.2 各份台账的质量分层

不是所有台账都同样可信，质量分层很明显。

**最好的一层——带理由、带证据、带自我怀疑：**

- **`api-routes.json`（唯一新鲜的）**，连「Go 扩展」和「兼容别名」都逐条标注了理由：

  ```json
  {"method":"DELETE","path":"/api/sessions/{first}/{second}","extension":true,
   "annotation":"Go compatibility alias: dispatches DELETE /api/sessions/history/{id}
                 and DELETE /api/sessions/{id}/colony"}
  ```

- **`env-vars.json`** 带 `status_basis` 和 `notes`，主动解释「为什么这个变量是 literal_only」：

  ```json
  {"name":"HIVE_AGENT_NAME","status":"literal_only",
   "status_basis":"name appears in production literals but no read site was found on either side",
   "notes":"injection, not a read: py sets it into each agent's MCP subprocess env ...;
            go sets it into the colony worker catalogue's MCP env ... Both sides write-only"}
  ```

  我抽查验证过：`HIVE_AGENT_NAME` 在 Go 侧确有 11 处非注释使用（`internal/cli/session_tools.go:52` 注入子进程 env）。**台账说的是实话。**

- **`tool-definitions.json` 的 `.recheck` 块自带口径变更记录**，明写第 9 轮把 12 条 queen-lifecycle 引用从 Tool Library 层 rebase 到了 Python runtime 层。把口径变更写进产物是正确做法。

**最差的一层——只给数字、不给比较前提：**

- `tool-definitions.json` 的 `statistics` 段（详见 §2.7）把跨层比较当成同层比较呈现，缺一句前提说明，直接导致误读。
- `package-parity.json` 的 `open_gaps: 0` 与 `struct_only: 6` 并存（详见 §2.8），把「未开缺口」记成了「已关闭」。

---

## 2. 逐维度实测差异

### 2.1 路由存在性 — 强

```
python_routes 222   go_routes 226
missing_in_go 1     missing_in_go_effective 0    served_by_alias 1
extra_in_go   5     method_mismatch 0
```

**唯一缺失的 1 条**：`DELETE /api/sessions/history/{session_id}`（`core/framework/server/routes_sessions.py:3207`），由 Go 的兼容别名 `DELETE /api/sessions/{first}/{second}` 承接（`internal/server/routes_sessions.go:80`）。有效缺失 0。

**5 条 Go 扩展**，全部有登记理由：

| 方法 | 路径 | 理由 |
| --- | --- | --- |
| POST | `/api/mcp/reload` | Python 只支持按服务器 reload |
| POST | `/api/skills/reload` | Python 只有按 queen reload |
| GET | `/api/sessions/{id}/reminders` | Go-only reminder hub |
| DELETE | `/api/sessions/{id}/reminders` | 同上 |
| DELETE | `/api/sessions/{first}/{second}` | 兼容别名 |

**独立复核（§8.3.3）用另一套扫描器重算了这一面，得到的「Go 独有 5 条」与上表路径完全相同**，Python 侧独有的 7 条全部是测试夹具路由。这一面的判定因此可以放心采用。但要注意上表最后一行 `DELETE /api/sessions/{first}/{second}` 是一个无约束通配路由，详见 §8.3.3 末段。

**这一面是可信的。** 3 天窗口内两侧各新增了 5–6 条路由（memories history/retired/restore、`config/memory` GET+PUT、Go 的 `DELETE .../colony`），台账已同步跟上，是全仓唯一跟得上代码的台账。

### 2.2 响应体逐字对拍 — 中，且严重偏读侧

`api-responses/diff.json`：**107 个探针，105 PASS / 2 DECLARED / 0 FAIL**。

两条 DECLARED 都是良性且理由充分：

| 端点 | 类型 | 差异 | 判定 |
| --- | --- | --- | --- |
| `GET /api/config/models` | `non-verbatim-numeric` | 3 个整数价格 Python 发 `5.0`、Go 发 `5` | 真良性，proto double 两种都接受 |
| `GET /api/browser/contexts` | `empty-state-divergence` | Python `{available:true, count:0}` vs Go `{available:false, reason}` | **真行为差异**，但已声明且是架构差异（Python 进程内 gcu registry vs Go 代 bridge） |

**但覆盖率是这一面真正的问题。** 按去重后的路由口径：

```
226 条路由中，至少被一个探针覆盖过的：87 条 = 38.5%
未覆盖：139 条 = 61.5%
```

按 HTTP 方法拆开，缺口分布极度不均：

| 方法 | 全量 | 已 probe | 覆盖率 |
| --- | ---: | ---: | ---: |
| GET | 92 | 88 | **95.7%** |
| POST | 85 | 12 | **14.1%** |
| PUT | 18 | 3 | 16.7% |
| PATCH | 11 | 2 | 18.2% |
| DELETE | 20 | 2 | **10.0%** |
| **写操作合计** | **134** | **19** | **14.2%** |

未覆盖的 139 条里包含**全部高危写面**：

- `POST /api/mcp/servers`（注册任意 MCP server——见 `docs/code-quality-review-20261124.md` P0-1）
- `POST /api/credentials`、`POST /api/credentials/local`、`POST /api/credentials/validate-key`
- `PUT /api/config/llm` 的多数变体、`PUT /api/config/profile`、`PUT /api/config/features`
- 全部 `POST/PUT/PATCH/DELETE /api/crm/grid/*`（9 条）
- 全部 `/api/colonies/import/*`（5 条）
- 全部 `/api/queen/{id}/soul/*` 提案与回滚（5 条）
- `POST /api/sessions/{id}/fork`、`compact-and-fork`、`cancel-queen`

**这是本轮最重要的单一发现**：不是「对拍失败了」，而是**对拍根本不去看这些地方**。写操作的一致性完全依赖 Go 侧单测的 parity 注解（见 §3.1），而注解质量不可机器验证。

偏读侧还有一层结构性原因值得记下：探针是**无状态 GET 抓取**，方法论上难以覆盖写操作——写操作要构造前置状态、要两侧使用等价但独立的 fixture、要比对副作用而不只是响应体。所以这不是偷懒，是**方法选择的上限**。要补这一面，需要的是「场景脚本对拍」（两侧各自跑同一串写操作，比对最终状态快照），不是加几个 GET 探针能解决的。

### 2.3 SSE 事件面 — 弱

`sse-frames/summary.txt` 的结论是 `VERDICT: PASS`，但读到明细会发现这个 PASS 有前提：

```
frames: reference=113  target=148  core: reference=111  target=110
dropped Go envelope=36
```

**transform 规则**（`sse-frames/diff.json::transforms`）：

```json
{"go_only_envelope_types":["execution_started","execution_completed",
  "execution_failed","execution_paused","node_loop_started","node_loop_completed"],
 "rule":"Drop Go-only envelope frames that appear after the first client_input_received"}
```

Go 侧实际发出 148 帧，Python 发 113 帧，**丢掉 36 帧 Go 独有 envelope 之后**才逐帧相等。作为工程决策可以接受（Go 有 execution/node_loop 的分层抽象，属扩展），但必须清楚：**「SSE 一致」这句话的准确含义是「在丢弃 9 类扩展帧之后一致」**。消费 SSE 的前端如果按帧类型做 switch，两侧的默认分支行为不同。

流级结果里还有一条真实 DIFF：

```
live     EQUAL 34/34      replay EQUAL 17/17      history EQUAL 42/42
stop     DIFF  18 vs 17   delete: reference=['loop_state_changed'] target=[]
```

归档为 `stop-tail-informational`（非必需断言），理由合理（Go 的有界回合已关闭）。

**9 条 declared 例外里，5 类是真正的值级差异，分两组根因：**

| 例外 | 类型 | reference | target | 根因 |
| --- | --- | --- | --- | --- |
| `loop-iteration-counter` | 结构性 | `['0','1','2','3']` | `['0','1']` | Python 会话累计；Go 每回合重置 |
| `turn-complete-iteration` | 结构性 | `['0','1','2','3']` | `['0','1']` | 同上 |
| `output-delta-iteration` | 结构性 | `['0','1','3']` | `['0','1']` | 同上 |
| `model-provider-prefix` | 值级 | `"openai/sse-parity-probe-model"` | `"sse-parity-probe-model"` | Python 走 litellm 归一化前缀；Go 发配置原文 |
| `context-usage-ratio` | 值级 | `['0.1754',...]` | `['0.1402',...]` | 台账归因为 prompt/tool 大小差异 |
| `context-usage-pct` | 值级 | `['18']` | `['14','19']` | 同上 |
| `context-usage-estimated-tokens` | 值级 | `['31573',...]` | `['25228',...]` | 同上 |
| `context-usage-message-count` | 值级 | `['1','3','5',...]` | `['0','3','5',...]` | 开场读数 Python 有 1 条种子消息，Go 为 0 |
| `context-usage-breakdown` | 值级 | 8 段 | 7 段 | system prompt 与 tool JSON 仍不同 |

三个判断：

1. **`iteration` 计数器语义差异应单独立项**。这不是格式化差异，是对「回合」这个概念的定义不同。如果前端或 SDK 依赖 `iteration` 做进度显示或断点续跑，两侧行为不可互换；而它被归档为 `intentional-structural` 后就不再有人看。
2. **`model-provider-prefix` 在真实场景下会造成问题**。Python 发 `openai/gpt-4o`，Go 发 `gpt-4o`。若下游按前缀路由/记账，两侧记录不可合并。
3. **`context_usage` 五字段的归因大概率已过期**。归因写的是「prompt/tool 定义仍不同」，但提示词已逐字一致（§2.5）、工具面归一化残差为 0（§2.7）。这份台账是 876 提交前的快照，五个字段现在可能已收敛，但没人重跑验证。**这是「台账过期」从抽象风险变成具体后果的实例。**

### 2.4 CLI 表面 — 强

```
hive:          paths_python 47  paths_go 47  shared 47
hive-browser:  paths_python 27  paths_go 27  shared 27
probe_drift_total 0    battery_drift_total 0    text_diff_total 0
defaults_literal_mismatch 0
```

`--help` 递归抓取 + 副作用退出码电池，两侧 74 个路径完全重合，零漂移。除提示词外最扎实的一面。唯一保留：台账冻结点落后 854 提交。

**方法论值得复用到别处**：它不只比对 `--help` 文本，还跑了一组带真实副作用、只验证退出码的「电池」命令。这能捕捉「帮助文本一致但实际行为不一致」——**这正是其他六个维度最缺的验证方式**。建议把同一思路套到 HTTP 写操作面（见 §2.2 的场景脚本对拍）。

### 2.5 提示词与首轮请求 — 强（最可靠的一面）

`docs/prompt-parity.md` 的结论是实测的，不是自述：

- **首轮 system prompt 整段逐字一致**：21,584 / 21,584 chars，`system-prompt.diff` **0 字节**
  - identity+soul 2,576 + queen 基础提示词 18,820 + credentials 184 + 2 个 `\n\n`
- **Skill catalog 渲染 golden 10/10 identical**，覆盖：相位过滤、description 截断（首句/NBSP/300/304 边界）、XML 转义、YAML colon 修复、symlink location、compact 回退（`<= 5000` 双阈值一致）、跨 scope 重名
  - live 抓包 catalog 段两侧各 **3,985 chars** 逐字一致
- **首轮 opening messages 逐字一致**：4,344 / 4,344 chars，`first-turn-messages.diff` **0 字节**
  - 内容 = 单一 `<system-reminder>`（searchable-tools manifest 307 chars + skills catalog 3,985 chars）
- **turn_context 注入一致**：45/45 chars，`user-turn-messages.diff` 0 字节；未配置时不注入

残余 3 项，都已被点名：

| 编号 | 残余 | 影响 |
| --- | --- | --- |
| P-06 | overseer catalog relay | 不影响首轮 |
| P-07 | credentials 段刷新时机 | 不影响首轮 |
| P-08 | colony 相位无 live 抓包 | **只有 golden，没有 live 对拍** |

**P-08 是这一面唯一的实质窟窿**：`independent` 相位有 live 双跑证据，`colony` 相位只有渲染 golden。而 colony 是主用法——**用非主路径的强证据给主路径背书**，这是这份台账最该补的地方。

另一个方法论细节值得记下：截断测试覆盖了 `300/304` 和 `<= 5000` 这种边界值，说明 author 是真读了 Python 实现的分支条件，而不是近似复刻。这类边界是 parity 最容易漏的地方。

### 2.6 配置 / 环境变量 — 中

**config（137 键 / 22 段）**：`aligned 131 / go_only 4 / go_partial 1 / unread 1`。

6 个非对齐键**全部有可辩护的理由**：

| 键 | 状态 | 说明 |
| --- | --- | --- |
| `channels.<name>.enabled` | `go_partial` | Go 按上游形状读并起 stdio 插件子进程；**Python 的 `hive.channels` entry-point 发现未实现**，纯 entry-point 频道不可用 |
| `mcp.enabled` | `go_only` | Python 从不读 `configuration.json` 的 `mcp` 块，只用 registry + `.mcp.json` |
| `mcp.namespace` | `go_only` | 空值时注册裸名（与 Python registry key 一致）；非空才启用 Go 独有的 `ns__server__tool` 前缀 |
| `mcp.timeout_seconds` | `go_only` | 优先级已从 file>env 反转为 env>file，由 `TestMCPCallResultTimeoutPrecedence` 钉住 |
| `mcp.servers` | `go_only` | 同时接受 list 与 map 两种形状 |
| `created_at`（top-level） | `unread` | 安装器写入，两侧运行时都不读；Go 每次写配置都会保留它 |

**`channels` 的 `go_partial` 是这一面唯一的真实功能缺口**：Python 靠 `hive.channels` entry-point 发现频道插件，Go 没有实现 entry-point 发现，只能靠配置里的 `command`/`args` 起 stdio 子进程。**用 pip 包方式安装的频道插件在 Go 端口上不可用。** 这不是配置解析问题，是插件发现机制缺失——属于能力缺口，不是行为差异。

**env（Python 90 / Go 125，common 84，python_only 6，go_only 41）**：

```
aligned 68 / literal_only 43 / go_only 8 / parse_differs 5 / python_only 6 / default_and_parse_differ 1
```

- `literal_only 43` 经抽查**不是缺口**，是两侧对称的写-不读注入变量。但它意味着**43 个变量的「对齐」是空对空**——两侧都不读，对齐没有意义。真实有效对齐的分母应是 `84 - 43 = 41`，`aligned 68` 这个数把「对称但无意义」和「有意义且对齐」混在一个桶里，读起来偏乐观。
- `parse_differs 5` + `default_and_parse_differ 1` 值得人工过一遍：同一环境变量两侧解析语义不同（类型/单位/默认值）。**这类差异最容易逃过测试**，因为两侧都能跑通，只是阈值不同。
- `go_only 8`（如 `HIVE_MCP2CLI`、`HIVE_CONTINUE_NUDGE_ENABLED`、`HIVE_LLM_STREAM_TTFT_TIMEOUT_SECONDS`）是扩展开关，`recommendations` 标注为 `keep go-only, document as extension`。合理，但**这类扩展变量越多，两侧可观测行为差异越多**，且它们不在 Python 的调优文档里，运维换端口时会踩空。
- `python_only 6` 需要确认是「Go 遗漏」还是「上游废弃」——台账未标注方向。这是唯一一组「可能真是缺口但没定论」的条目。

**这 5 条 `parse_differs` 已逐条读完，结论见 §8.3.2**：其中 2 条是台账分类器造成的假阳性（`HIVE_SPLIT_WORKER_EVENTS` 语义完全一致；`HIVE_DESKTOP_MODE` 的分歧落在 Python 自己的死代码上），3 条是真差异，但只有 `HIVE_MAX_ITER` 会在运维层面造成相反行为（`=0` 时 Python 立刻停、Go 变成无界）。另外发现 `env-vars.json` 的 `status` 列不是纯扫描产物，`freeze_env_config_contract.py` 内含两张手写判定表，读这份台账时要带着这个前提。

### 2.7 工具定义面 — 中，但口径混乱是主要问题

静态台账的数字看起来最刺眼：

```
python_tools 59    go_tools 149    shared 46    python_only 13    go_only 103
description_identical 21 / different 25
schema_identical 16 / different 30
type_mismatches 7 / optionality 6 / required 6
python_llm 24  →  go_llm 144
python_mcp_catalog 26  →  go_mcp_catalog 0
python_lifecycle 16    →  go_lifecycle 0
```

**但这组数字是跨层比较的产物，不能直接读成「Go 多了 103 个工具」。** 三条证据：

**① 真正的模型可见面是一致的。** `internal/cli/tool_surface_flat.go:249 flatSurfaceEagerOrder` 是硬编码的 24 个名字，注释写明「captured verbatim from a default queen_growth session (fake gateway, row 0)」，与 `python_llm=24` 逐一对应：

```
search_tools write_skill task_create task_update task_list task_get suggest_colony
pdf_read attach_file get_current_time image_generate get_account_info
terminal_exec terminal_job_logs terminal_job_manage terminal_rg terminal_glob
terminal_output_get search_messages browser_setup collect_result ask_user
credentials sentinel_setup
```

该文件头注释把这段历史写得很清楚：

```
// The Python reference (hive 1.0.14) advertises 24 flat tools in a default
// queen session's first LLM request; every tool has its own name and no
// grouped `action` switcher. The Go catalogue historically advertised 144
// names, 87 of them grouped integration modules (`airtable`, `slack`, ...),
// so the model-visible names could never line up with Python.
```

**也就是说 144 → 24 的收敛已经做过，且是硬编码对齐的。** 静态台账里的 `go_llm=144` 描述的是收敛**之前**的形态。

**② `go_llm=144` 里含 87 个 action 分组模块**（`go_action_grouped: 87`），Python 是 one-tool-per-action。这是**形态差异，不是数量差异**——同样一组能力，Go 用 `slack{action:...}` 表达，Python 展开成多个工具名。

**③ `mcp_catalog 26→0` 与 `lifecycle 16→0` 是投影口径问题。** `tool-definitions.json::statistics.live_recheck` 自己说明了：

```json
{"reference_tools":59, "live_present":48, "outside_session":4,
 "live_missing":["ask_user","collect_result","credentials","csv_sql",
                 "search_tools","sentinel_setup","suggest_colony"],
 "description_verbatim":48, "input_schema_normalized_verbatim":48,
 "normalized_residual":[], "gate_exit_code":0}
```

7 个 `live_missing` 全是**合成工具 / flat 独立工具**，它们的「不可见」是分层投影（由 loop 追加而非注册表枚举）：

| 工具 | Go 侧承载位置 |
| --- | --- |
| `collect_result` | `internal/agentloop/synthetic_tools.go:273` |
| `suggest_colony` | `internal/agentloop/synthetic_tools.go:305` |
| `ask_user` | `internal/agentloop/synthetic_tools.go` `BuildAskUserTool()` |
| `set_output` / `report_to_parent` | 同文件 `:354` / `:434` |
| `search_tools` | `internal/tools/tiers.go:414` `BuildSearchTools` |
| `credentials` | `internal/server/routes_credentials.go:396` |
| `sentinel_setup` | `internal/server/phase_tool_surface.go:38` |
| `csv_sql` | catalog-only 条目（无 DuckDB，行照旧广播） |

**归一化后残差为 0，48/48 description 逐字，48/48 schema 归一化逐字。**

**结论：静态层 25 处 description 差异、30 处 schema 差异，绝大部分是「拿 Python Tool Library 参考层去比 Go runtime 层」产生的假阳性。** 这是**报告口径缺陷**——`statistics` 段没标注「跨层比较」这个前提，任何只看 `statistics` 的人都会得出错误结论（我第一遍读的时候就得出了）。

残余真实问题只有 4 组：

| 工具 | 差异 | 性质 |
| --- | --- | --- |
| `attach_file` `pdf_read` `terminal_job_logs` `terminal_pty_run` | 数字字面量拼写（`25` vs `25.0`） | Go float64 序列化，纯表示层 |
| `edit_file` `read_file` `terminal_job_start` `terminal_pty_open` | Python 参考层多 `session_cwd` 上下文参数 | 参考层 artifact，非产品差异 |
| `type_mismatches 7` | 待逐条定性 | **本轮未分析，是已知空白** |
| `go_only 103` 里非分组的 16 个 | 需确认都是有意扩展 | 台账标为 `confirmed no upstream counterpart` |

**另一处必须理解的分层差异**：`flatSurfaceStandaloneTools` 的注释解释了 `sentinel_setup` 为什么「不可见」：

> `sentinel_setup` executes through the session catalogue's own route (internal/sentinel — it stays out of the live defs so the colony worker pool never sees it, as upstream gives the tool to the queen's ...

这是**有意的可见性分层**，不是遗漏。但它意味着「某工具在 Go 里存在」这句话必须加上「在哪个相位可见」才准确。单一口径的 `149 vs 59` 无法表达这个维度——这是台账需要加一层「相位」维度的理由。

**7 条 `type_mismatches` 已逐条定性，结论见 §8.3.1**：其中 6 条是台账测错了层——会话装配最后一步 `applyToolContractParity` 会用 `tool_contract_parity.json` 把 50 个同名工具的 description 与 parameters 逐字覆盖成 Python 原文，模型根本看不到 Go 的聚合层 schema。真实差异只有 1 条：`terminal_job_start.limits`（该工具在 overlay 清单里但 `apply_parameters=false`，Go 发出的 schema 比 Python 少了 nullable 与 default）。**这一面的台账口径不改，每轮都会重复报出 6 条噪音。**

### 2.8 包级 parity — 最弱的一份台账，且已过期

`docs/package-parity.json`（基线 `00eeecc8`，落后 854 提交）的自评：

```
包数 25（python 25 / go 56）
verdicts: aligned 1, dev_tool 1, partial_dim 9, partial_phase 5,
          partial_registry 2, struct_only 6, test_only 1
open_gaps 0, fixed_gaps 11
unwired_packages ["orchestrator"]
```

**25 个 Python 包里只有 1 个判定为 `aligned`**（`internal/llm` + `internal/visionfallback`）。

`struct_only` 6 组意味着「有结构、无维度级对齐证据」，包括体量很大的包：

| 包 | 体量 | `parity_refs` |
| --- | --- | --- |
| `internal/pipeline` | 12 文件 1,434 行 | **0** |
| `internal/credentials` | 28 文件 10,165 行 | 有结构无维度证据 |
| `internal/globaldb` / `internal/tracker` / `internal/maintenance` / `internal/atomicfs` | 各自若干 | 同上 |

**`open_gaps: 0` 与 `struct_only: 6` 并存——这不是矛盾，是「未开缺口」被算作「已关闭」。** 这是台账口径的陷阱：`struct_only` 的包不产生 gap，所以 `open_gaps` 归零，看起来比实际干净。**`internal/credentials` 是其中风险最高的**：10,165 行，承载 Fernet 加密与主密钥管理，是安全边界所在，而它与上游的一致性只有结构证据、没有维度证据。

`internal/orchestrator`（3 文件 3,410 行）标为 `unwired`，即**未接入主流程**。3,410 行未接入的代码本身是维护负担，也是一致性分析的空白区——它没法对拍，因为它不跑。

---

## 3. 门禁系统的真实拦截力

这是本次分析最需要说清楚的部分。仓库有 4 层门禁，实跑全部通过，但它们拦的东西**互不重叠**，且合起来仍留有明显缺口。

### 3.1 第一层：`check_parity.sh` — 检查「有没有写字」

实跑结果：

```
TOTAL   6289 tests   6289 annotated   0 missing
check_parity: OK — 6289 个测试全部带有 parity 注解或豁免说明。
```

实现（`scripts/check_parity.sh`，119 行）是一个 awk 状态机：读注释块，遇到 `^func Test` 时检查块内是否含 `Parity:` **或** `Parity-exempt:`。命中即算通过。

**判定逻辑本身是对的**（严格：非注释行切断注释块，防止注解漂移到下一个函数——这个细节做对了，不少项目在这里出错）。**但它验证的是「形式」不是「内容」**：

- `Parity-exempt:` 的正文完全自由。`1992 / 6289 = 31.7%` 的测试走这条路。
- 豁免理由关键词分布（统计全部 1992 条）：

| 理由关键词 | 条数 |
| --- | ---: |
| `no upstream` | 179 |
| `Go-only` | 147 |
| `has no Python` | 109 |
| `upstream ships no` | 58 |
| `Go-side contract` | 40 |
| `no Python counterpart` | 38 |
| `no Python test` | 30 |
| `Go 边界`（中文） | 25 |
| `structural` | 17 |
| 其他自由表述 | 剩余 |

**中英文混用**说明这里没有模板约束，也没有理由枚举——同一类豁免可以用十种说法写。

我抽查了最常见的豁免理由是否站得住：

- ✅ `framework/pipeline has no Python tests` —— **属实**。`core/framework/pipeline/` 存在（`registry.py`、`runner.py`、`stage.py`、`stages/`），但 `core/tests/` 下 grep `pipeline` 零命中。
- ⚠️ 但要注意：**「上游没测试」≠「不需要一致性验证」**。`internal/pipeline` 有 50 个 Go 测试验证 Go 自身行为，却没有一条验证与 Python 行为等价。对 `struct_only` 的包，一致性实际上是**未验证**，不是**已验证一致**。
- ⚠️ 25 条中文理由（`Go 边界`）粒度太粗——一条理由覆盖多个测试时会掩盖具体判断，人工复核成本高。

### 3.2 第二层：`check_parity_targets.sh` — 验证「指向存在」，不验证「行为相同」

这一层的语义必须说清：它解析 `// Parity: framework/xxx.py::symbol` 形式的注解，在 `PY_ROOT` 指向的 Python 参考树里确认**被引用的文件与符号真实存在**。

CI 里确实设了 `PY_ROOT`（`.github/workflows/go.yml:57` 有注释说明默认值），所以「PY_ROOT 未设导致软通过」这个风险已被缓解——**这是这套门禁做对的关键一步**，很多自愿性 parity 检查就毁在没设参考树路径上。

能证明与不能证明的边界：

| ✅ 能证明 | ❌ 不能证明 |
| --- | --- |
| 注解不是凭空写的 | 两边行为一致 |
| 上游重构/改名后注解会失效（会红） | 上游改了**行为**但保留符号名（不会红） |
| 注解指向的模块真实可导入 | 被引用的符号内部逻辑未被简化 |

**第二行是这套机制的结构性上限**：它锁定的是「引用可解析」，不是「语义等价」。

### 3.3 第三层：冻结脚本 —— 有 check 目标，但不在 `ci` 里

这是最严重的一处。核查结果（`go-hive/Makefile` 与 `.github/workflows/go.yml` 命中数）：

```
freeze_api_responses         Makefile=0  CI=0
freeze_env_config_contract   Makefile=0  CI=0
export_api_routes            Makefile=0  CI=0
api_parity                   Makefile=0  CI=0
check_api_proto              Makefile=0  CI=0
gen_package_parity           Makefile=0  CI=0
freeze_tool_contract         Makefile=2  CI=0   ← 唯一例外
```

**唯一例外值得单独说清**：`freeze_tool_contract.py` 有一个 `tool-contract-check` 目标（`Makefile:134`），做的是「校验 `contracts/tool-definitions.json` 自洽」；另有 `tool-contract-report`（`:137`，只报告不阻断）。**这两个目标都不在 `ci` 的依赖列表里**。

`make ci` 的定义（`go-hive/Makefile:289`）：

```make
ci: fmt-check vet test cross parity parity-targets wiring-check compat-check arch-check
```

注意三件事：
1. **没有** `race`（`go.yml` 里 race 只在 nightly 跑，注释说明需要 C 工具链）。
2. **没有** `tool-contract-check`——台账自洽检查是「可用但未接线」。
3. **没有任何**台账刷新或台账新鲜度校验目标。

**这正是最值得改的一点**：`tool-contract-check` 已经写好了，把它加进 `ci` 是一行改动，成本近乎为零。它只能校验台账**内部自洽**（不能发现台账过期），但至少能防住手工编辑导致的 JSON 结构损坏。

**后果链条**：

```
冻结脚本无门禁 → 台账只能手动刷 → 没人记得刷 → 台账落后 876 提交
                                              ↓
                            台账结论与代码现状矛盾（见 §1.1、§2.3 第 3 点）
                                              ↓
                            读者看到「PASS」但实际未验证
```

这不是推测，§2.3 里 `context_usage` 的归因冲突就是这个链条的实证。

### 3.4 第四层：CI 触发面 — 设计正确

`.github/workflows/go.yml` 是唯一 workflow，触发路径设计得比预期严谨：

```yaml
paths:
  - 'go_hive/go-hive/**'
  - 'go_hive/scripts/**'
  - 'go_hive/.github/workflows/go.yml'
  - 'core/tests/**'
  - 'core/framework/**'   # 注释：Python 侧改名/删除同样会让注解失效，必须纳入触发面
```

把 `core/tests/**` 与 `core/framework/**` 纳入触发是正确的——很多双仓库 parity 项目漏了这一步，导致上游改动不触发下游校验。**这一层没找到问题。**

### 3.5 四层门禁的合成覆盖

| 缺口类型 | 能被拦住吗 |
| --- | --- |
| Go 测试没有 parity 注解 | ✅ `check_parity.sh` |
| 注解指向的 Python 符号被删 | ✅ `check_parity_targets.sh` |
| 注解指向的 Python 符号行为被改 | ❌ **无人管** |
| 两侧路由数量不一致 | ❌ 台账有数据，但不在 CI 里比对 |
| 响应体悄悄变形 | ❌ 同上（且覆盖仅 38.5%） |
| SSE 帧结构漂移 | ❌ 同上（且台账落后 876 提交） |
| 写操作语义不一致 | ❌ 探针覆盖 14.2%，几乎无 |
| 新包没有对齐证据 | ❌ `struct_only` 不产生 gap |

**结论：这套门禁能保证「每个测试都声称自己有上游对应物」，不能保证「这个对应物仍然等价」。** 前者是文档纪律，后者才是 parity。

---

## 4. 差异的根因分类

把 §2 的 40 余处差异按「根因」而不是「症状」归类，只有 6 类。这个分类决定了修复方式完全不同——**混在一起谈就会得出错误的优先级**。

### 4.1 类型 A：真实的架构差异（14 条，**不是缺陷，应保留**）

Go 侧做了不同的架构选择，导致可观测行为不同但语义等价或更合理。

| 实例 | 差异 | 为什么是对的 |
| --- | --- | --- |
| `execution_*` / `node_loop_*` 9 类 envelope | Go 多 36 帧 | Go 有 execution/node_loop 分层，Python 是单层 |
| `browser/contexts` 空态 | `{available:true,count:0}` vs `{available:false,reason}` | 进程内 registry vs 跨进程 bridge |
| `mcp.enabled` / `mcp.servers` / `mcp.namespace` | Go-only 配置键 | Python 用 registry + `.mcp.json`，无等价配置面 |
| `csv_sql` catalog-only | 无 DuckDB | 行照旧广播以保持工具面形状 |
| `sentinel_setup` 相位隔离 | 不出现在 colony worker 池 | 有意分层，防 worker 越权 |

**处理建议：不改代码，只改文档口径。** 这类差异的价值恰恰在于它被明确登记了——需要做的是让「A 类差异」在台账里有独立字段，而不是和「真缺口」混在同一个 `DECLARED` 桶里。

### 4.2 类型 B：表示层差异（约 8 条，**低优先，可选修**）

同一语义的不同序列化。

| 实例 | 两侧形态 | 性质 |
| --- | --- | --- |
| 模型价格 | `5.0` vs `5` | proto double 允许两种 |
| schema 数字字面量 | `25.0` vs `25` | Go float64 序列化 |
| `model-provider-prefix` | `openai/gpt-4o` vs `gpt-4o` | ⚠️ **见下** |

**`model-provider-prefix` 要单独提出来**：它看起来像表示层，但下游可能按前缀路由或记账。如果前端/日志/计费拿 provider 字符串做 key，两侧数据不可合并。**建议把它从「表示层」升到「待确认语义层」**，确认下游不依赖前缀后再降级。

### 4.3 类型 C：语义定义不同（3 条，**需要产品决策**）

| 实例 | Python | Go | 影响面 |
| --- | --- | --- | --- |
| `iteration` 计数器 | 会话累计（0,1,2,3） | 每回合重置（0,1） | 进度显示、断点续跑、SDK 兼容 |
| `context_usage.message_count` 开场值 | 1（有种子消息） | 0 | UI 读数、token 预算提示 |
| `stop` 流尾部 `loop_state_changed` | 有 | 无 | 客户端状态机收尾 |

**这三条不是 bug，是「回合」这个概念在两侧定义不同。** 必须有人明确回答「用户从 Python 切到 Go 时，这些读数变化是否可接受」，否则前端和 SDK 会在不可预期的时刻暴露差异。归档为 `intentional-structural` 只是**记录**了决定，没有**做出**决定。

### 4.4 类型 D：能力缺口（2 条，**需要补实现**）

| 缺口 | 影响 | 严重度 |
| --- | --- | --- |
| `hive.channels` entry-point 发现未实现 | 用 pip 安装的频道插件在 Go 端口不可用 | 中高（生态兼容） |
| colony 相位无 live 抓包（P-08） | 主用法的提示词一致性只有 golden 证据 | 中（验证缺口，非功能缺口） |

这两条是 `go_partial` 与 `P-08` 的实体。**第一条是真功能缺失，第二条是验证缺失**——性质不同，但都影响「能不能放心切过去」。

### 4.5 类型 E：口径 / 台账缺陷（4 处，**修文档不改代码**）

| 缺陷 | 位置 | 后果 |
| --- | --- | --- |
| 跨层比较当同层呈现 | `tool-definitions.json::statistics` | 149 vs 59 被读成「Go 多 103 个工具」 |
| `literal_only` 与 `aligned` 混桶 | `env-vars.json` | 68/84 看起来比实际好 |
| `struct_only` 不计入 `open_gaps` | `package-parity.json` | `open_gaps: 0` 虚假干净 |
| 台账无「新鲜度」字段 | 全部 9 份 | 读者无法判断结论是否适用于当前代码 |

**这一类最便宜也最高杠杆**：不改一行产品代码，只改元数据，就能把「看起来一致」和「实际一致」区分开。

### 4.6 类型 F：真未验证（4 处，**需要新增工作**）

| 未验证面 | 体量 |
| --- | --- |
| 写操作响应/副作用对拍 | 115 条路由未覆盖（134 中仅 19 有探针） |
| `type_mismatches 7` 工具 schema | 7 处待逐条定性 |
| `internal/credentials` 维度级对齐 | 28 文件 10,165 行 |
| `internal/pipeline` 行为等价 | 12 文件 1,434 行，`parity_refs=0` |

这一类是「没人看过」，不是「看过说没问题」。**报告里最不该做的事就是把它们算进「已核实一致」。**

### 4.7 分类汇总

| 类型 | 数量 | 需要动什么 | 优先级 |
| --- | ---: | --- | --- |
| A 架构差异 | 14 | 只改口径 | P3 |
| B 表示层 | ~8 | 可选修 1 处（provider prefix 先确认） | P3 |
| C 语义定义 | 3 | **产品决策** | P2 |
| D 能力缺口 | 2 | 补 entry-point；补 colony live 抓包 | P2 |
| E 口径缺陷 | 4 | 改台账元数据 | **P1（最便宜）** |
| F 真未验证 | 4 | 新增验证工作 | **P1（风险最高）** |

---

## 5. 风险判定

一致性差异本身不是安全漏洞，但它会放大已有的安全问题——**因为「两侧一致」会被当作「行为正确」的证据**。

### 5.1 与上一轮 P0 的叠加效应

`docs/code-quality-review-20261124.md` 的 P0-1（MCP 注册 API 可执行任意命令）之所以能成立，一部分原因就是**写操作面从未做两侧对拍**。如果 `POST /api/mcp/servers` 有响应级/副作用级探针，Python 侧「注册需要什么前置校验」的行为差异就会在开发期暴露出来，而不是等到安全审查。

同一条逻辑适用于另外三处未覆盖的高危写面：

| 写路由 | 已有质量问题 | 为什么 parity 探针能帮上忙 |
| --- | --- | --- |
| `POST /api/mcp/servers` | P0-1 RCE | Python 侧有 server 白名单/路径校验行为，对拍会暴露 Go 侧缺失 |
| `POST /api/credentials/local` | 凭据写入无加固 | 两侧对密钥长度/格式校验的行为差异可见 |
| `PUT /api/config/llm` | base_url 可指向任意主机（SSRF 面） | 两侧对 URL 校验行为不同会被发现 |
| `/api/colonies/import/*` | 导入任意 bundle | 两侧对路径穿越的处理差异可见 |

**这是本轮分析最重要的安全结论：parity 覆盖率不足不只是「质量债」，它是一条真实的安全盲区。** 增强写面对拍应当被视为安全加固手段，而不是文档工作。

### 5.2 风险矩阵

| 风险 | 概率 | 影响 | 依据 |
| --- | --- | --- | --- |
| 台账过期导致误判「已一致」 | **高（已发生）** | 中 | §2.3 `context_usage` 归因冲突 |
| 写操作语义分歧上线后才暴露 | 中 | **高** | 覆盖率 14.2% |
| 上游改行为、符号名不变 → 门禁全绿 | 中 | 中 | §3.2 结构性上限 |
| 频道插件在 Go 端口静默不可用 | 中 | 中 | entry-point 未实现 |
| `iteration` 语义差异影响客户端 | 低 | 中 | 已声明但未做决策 |
| `internal/credentials` 与上游行为漂移 | 低 | **高** | `struct_only`，10,165 行 |

---

## 6. 建议（按性价比排序）

### 6.1 P1 — 一周内可完成，不改产品逻辑

**① 把 `tool-contract-check` 加进 `ci`（一行改动，先做这个）。**

`go-hive/Makefile:289`：

```make
-ci: fmt-check vet test cross parity parity-targets wiring-check compat-check arch-check
+ci: fmt-check vet test cross parity parity-targets wiring-check compat-check arch-check tool-contract-check
```

目标已经存在（`Makefile:134`），脚本已经能跑，只是没接线。它只能防手工编辑把台账 JSON 改坏，但成本是零。

**② 给 9 份台账加「新鲜度」字段，并在 CI 里校验。**

```json
{"generated_at": "...", "source_commit": "982136f8",
 "go_version": "1.0.27-go.1", "python_version": "1.0.15",
 "commits_behind": 876, "stale": true}
```

CI 里加一条轻量检查：`commits_behind > 0` 时在 PR 上留 warning（不 fail），`stale` 阶段在台账头部渲染醒目提示。**这是成本最低、收益最高的一项**——它把 §5.2 第一行风险直接消掉。

**③ 把冻结脚本接进 CI 的 nightly，产出 diff 而不是覆盖。**

不需要每次都重冻。nightly 跑一次 `freeze_api_responses.py` 到临时目录，与已提交台账做 diff：
- 无 diff → 台账仍然有效
- 有 diff → 在 job summary 里列出来，由人决定是「代码变了」还是「台账该刷了」

**④ 修三处口径缺陷（§4.5），纯文档改动。**

- `tool-definitions.json::statistics` 顶部加 `"comparison_basis": "cross-layer (python tool-library reference vs go runtime)"`
- `env-vars.json` 把 `literal_only` 从 `aligned` 分母里拆出，单列 `effective_aligned`
- `package-parity.json` 把 `struct_only` 计入 `unverified`，与 `open_gaps` 并列而不是相互抵消

### 6.2 P1 — 两周内，需要写代码

**⑤ 给 `type_mismatches 7` 定性。** 这是唯一「已知有差异但没人看」的工具面缺口，7 条逐条判断是表示层还是真类型不同。**工时约 2 小时**，产出是一张表。

**⑥ 补 colony 相位的 live 抓包（P-08）。** 复刻 `independent` 相位的双跑流程，把 colony 首轮 system prompt 也做逐字对拍。这是主用法，值得一次投入。**工时约 1 天**（主要是夹具搭建）。

**⑦ 建立写操作场景对拍的最小骨架。** 不求覆盖 115 条，先做 **5 条最关键**的：

| 路由 | 为什么先做这条 |
| --- | --- |
| `POST /api/mcp/servers` | 直接关联 P0-1 |
| `PUT /api/config/llm` | SSRF 面 + base_url 校验 |
| `POST /api/credentials/local` | 凭据写入校验 |
| `POST /api/sessions/{id}/fork` | 复杂状态复制，易分歧 |
| `POST /api/queens` | 生命周期入口 |

方法：两侧各自跑同一串写操作 → 比对**响应体 + 最终状态快照**（不是中间帧）。这套骨架建立后，后续加路由的边际成本很低。**工时约 2–3 天。**

### 6.3 P2 — 需要产品/架构决策

**⑧ 明确 `iteration` 语义，并写进对接文档。** 做一个明确选择：跟随 Python（会话累计）还是保留 Go（每回合重置）。若保留 Go，需在 SSE 契约里标注，并让前端不依赖该字段做跨回合判断。

**⑨ 决定 `hive.channels` entry-point 是否实现。** 若 Go 端口只支持 stdio 频道，需在文档里明确「pip 频道包不支持」，避免用户按 Python 文档安装后静默失败。

**⑩ 给 `internal/orchestrator`（3,410 行 `unwired`）一个结论**：接进去，还是删掉。悬空的 3,410 行既增加维护面，又是永久的一致性盲区。

### 6.4 P3 — 可排期

**⑪ 给 `internal/credentials` 补维度级对齐证据。** 10,165 行、安全边界、当前只有 `struct_only`。至少要对 Fernet 实现的加密参数、密钥派生、轮换行为做两侧对拍。

**⑫ 给 `Parity-exempt` 建立理由枚举。** 把 1992 条自由文本收敛到 6–8 个枚举值（`upstream-no-tests` / `go-only-extension` / `structural-layering` / `platform-specific` …），并给每个枚举标注「是否真的不需要一致性验证」。

### 6.5 不建议做的

- **不要把 `DECLARED` 桶拆成更细的 verdict 名称**再继续增加例外类型。40 处例外里 14 处是 A 类（架构差异，永久有效），已接近「例外多于规则」的临界点。更好的做法是把 A 类沉淀成**能力清单**（Go 独有特性表），而不是在 diff 里永久挂着。
- **不要为了数字好看去降低比对严格度**。`non-verbatim-numeric` 这种豁免应该保持最小。

---

## 7. 已核实为一致的部分（可以放心）

| 面 | 证据强度 | 说明 |
| --- | --- | --- |
| 首轮 system prompt | **最强** | 21,584 字符 0 字节 diff，有 live 抓包 |
| 首轮 opening messages | **最强** | 4,344 字符 0 字节 diff |
| Skill catalog 渲染 | 强 | 10/10 golden + live 3,985 字符 |
| CLI 表面 | 强 | 74 路径全重合 + 副作用电池 |
| 路由存在性 | 强 | 222/226，有效缺失 0，扩展全登记 |
| GET 响应体 | 强 | 95.7% 覆盖，0 FAIL |
| 工具 description/schema（同层） | 强 | 48/48 逐字，归一化残差 0 |
| 默认工具面（24 个名字） | 强 | 硬编码对齐，注释留痕 |

**这八项构成一个可信的「Go 端口可以跑同样的对话」基础。** 上层的 agent 对话体验（提示词 + 工具面 + CLI）一致性是扎实的；不一致集中在**运行时的可观测细节**（SSE 读数）和**写操作的副作用**上。

---

## 8. 方法论与局限

### 8.1 本报告的取证方式

- **不采信文档自述数字**，全部重新跑脚本或 jq 核验。
- 对 `contracts/*.json` 的字段语义逐个确认（`path` 是模板还是展开路径、`surface.union` 是 ref 还是 tgt、`go` 是数组还是含 `routes` 的对象），因为第一遍读时这三处都读错过。
- 交叉验证：台账之间互相矛盾时（§1.1、§2.3），以**代码实测**为准。
- 抽查反向验证豁免理由：对最高频的 2 条 `Parity-exempt` 理由回到 `core/` 实际核查。

### 8.2 未覆盖 / 局限

| 项 | 原因 |
| --- | --- |
| 未重跑冻结脚本 | 需启动两侧服务并配置假 LLM 网关；本轮为只读分析，不产生新台账 |
| ~~`type_mismatches 7` 未定性~~ | **已补做 → §8.3.1（真实差异是 1 条，不是 7 条）** |
| ~~`parse_differs 5` env 变量未逐条分析~~ | **已补做 → §8.3.2（3 条真差异、2 条假阳性）** |
| ~~前端 <-> 后端契约一致性~~ | **已补做 → §8.3.3（前端方向零悬空）** |
| ~~真实上游行为变更检测~~ | **已补做 → §9**（漂移面只有 4 个提交：1 个 merge、1 个反向对齐；产出 2 条缺陷） |

### 8.3 补做项结果（2026-11-24 复核轮）

本轮把上一版 §8.2 列出的三项「未覆盖」补做完毕。三项里**只有一项产出了新的真实差异**，另外两项的产出主要是台账自身的缺陷。

#### 8.3.1 `type_mismatches 7` —— 6 条测错了层，1 条是真的

逐条读 `contracts/tool-definitions.json` 的 7 条记录，并与运行时真实的 schema 来源对拍：

| 工具 | 参数 | 台账记录的 Python 类型 | 台账记录的 Go 类型 | 运行时被 overlay 覆盖 |
| --- | --- | --- | --- | --- |
| `attach_file` | `paths` | `anyOf` | `array<string>` | 是 |
| `csv_append` | `rows` | `array<object*>` | `array<untyped>` | 是 |
| `csv_write` | `columns` | `array<string>` | `array<untyped>` | 是 |
| `csv_write` | `rows` | `array<object*>` | `array<untyped>` | 是 |
| `image_generate` | `reference_images` | `array<string>` | `array<untyped>` | 是 |
| `pdf_read` | `files` | `array<string>` | `array<untyped>` | 是 |
| `terminal_job_start` | `limits` | `object*` | `object` | **否** |

**机制**：模型看到的 schema 不是台账统计的那一层。会话装配的最后一步 `internal/cli/session_tools.go:283` 调用 `applyToolContractParity(catalogue.defs)`，用 `internal/cli/tool_contract_parity.json`（Python 侧转储，已剥 `title` 与 `CONTEXT_PARAMS`）把 50 个同名工具（42 core + 8 queen lifecycle）的 `description` 与 `parameters` **逐字覆盖**。执行路径不受影响，只换模型看到的那份定义。

所以上表前 6 条在运行时被 Python 原文替换掉了，模型看不到 Go 侧的 `array<untyped>`。台账统计的是 `catalog_gen` 聚合层，测的是一个模型接触不到的面。

**唯一真实差异是 `terminal_job_start.limits`。** 它在 overlay 清单里存在，但该条的 `apply_parameters=false`、`apply_description=false`（有意不覆盖）。冻结契约里 `limits` 是 `anyOf[object, null]` 且 `default: null`，Go 运行时发出的是裸 `object`、没有默认值。后果是模型在 Go 侧**不倾向也不容易显式传 `null`**，两侧对「显式关闭 limits」的表达能力不同。这是真差异，但影响面窄（只有主动传 `limits: null` 才会体现）。

结论：这一维度的真实差异数是 **1，不是 7**。

#### 8.3.2 `parse_differs 5` 环境变量 —— 2 条假阳性，3 条真差异

| 变量 | 台账状态 | 实测判定 | 严重度 |
| --- | --- | --- | --- |
| `HIVE_SPLIT_WORKER_EVENTS` | `parse_differs` | **假阳性**，两侧语义一致 | 无 |
| `HIVE_DESKTOP_MODE` | `parse_differs` | 分歧落在死代码上，活门一致 | 无 |
| `HIVE_MAX_ITER` | `parse_differs` | **真差异**，失败方向相反 | 中 |
| `HIVE_PAST_RECALL_TIMEOUT` | `default_and_parse_differ` | **真差异**，Python 更脆 | 低 |
| `HIVE_BRIDGE_PORT` | `parse_differs` | **真差异**，Go 是超集且更正确 | 中 |
| `HIVE_STORAGE_PATH` | `parse_differs` | 微差异（大小写/空白处理） | 低 |

逐条说明：

1. **`HIVE_SPLIT_WORKER_EVENTS` 是假阳性。** Python `core/framework/host/colony_runtime.py:1245` 判 `lower() not in ("1","true","yes")` 就返回；Go `internal/colony/runtime.go:702-708` 是 `switch strings.ToLower(strings.TrimSpace(...))`，命中同样三个值才开启。语义完全一致（大小写不敏感、默认关闭），Go 多一个 `TrimSpace` 只是让 `" 1 "` 也生效。台账归为 `parse_differs` 是分类器只比较 `parse` 字段的种类（`bool_deny_list` vs `string`）造成的。

2. **`HIVE_DESKTOP_MODE` 的分歧落在死代码上。** Python `core/framework/config.py:21` 的 `DESKTOP_MODE = bool(os.environ.get(...))` 确实有「`"0"` 也当真」的问题，但全仓没有任何消费者；唯一真正做门控的是 `credentials/key_storage.py:254` 的 `== "1"`，与 Go `credentials/keys.go:174` 的 `== "1"` 完全一致。**语义无差异，不构成风险。**（Python 自己留着这段死代码，Go 没有照抄，是正确的取舍。）

3. **`HIVE_MAX_ITER` 是真差异，且两侧失败方向相反。** Python `core/framework/server/queen_orchestrator.py:1616-1618` 用 `_iter_cap.isdigit()` 校验后 `int(...)`，`"0"` 能通过校验 → `max_iterations=0` → **循环一次都不跑**；Go 的 `envPositiveInt`（`internal/server/chat_memory_wiring.go:91-101`）明确拒绝 `<=0` → 回落到 `999_999` **无界**。同一个 `HIVE_MAX_ITER=0`，Python 是「立刻停止」，Go 是「永不停止」。**这是本轮唯一一条会在运维层面造成相反行为的差异。**

4. **`HIVE_PAST_RECALL_TIMEOUT` 是真差异，Python 一侧更脆。** Python `core/framework/agent_loop/past_conversations_reminder.py:34` 在 **import 期**执行 `float(os.environ.get(...))`，垃圾值直接抛 `ValueError` 让模块导入失败；Go 在 `internal/memory/timeline.go:845-855` 与 `internal/agentloop/past_conversations_reminder.go:34-44` 都静默回落 3 秒。另外 Python 接受 `0` 与负数 → 超时变 0 或负 → 召回永久静默跳过，而 Go 拒绝非正值。**两侧对「配错」的暴露方式相反：Python 炸在启动，Go 静默降级。**

5. **`HIVE_BRIDGE_PORT` 是真差异，且台账注记有误导性。** Python 7 处读取的默认值并不统一：`core/framework/server/app.py:646/700/766` 用 `9229`，`core/framework/host/worker.py:42`、`core/framework/tools/queen_lifecycle_tools.py:2691`、`tools/src/gcu/bridge_host.py:306`、`tools/src/gcu/server.py:220` 用 `14829`。Go 的 4 处全部是 `14829`。

   Go 的实际做法（`internal/server/routes_app_extra.go:490-512`）是**以 14830 为主、9230 作为 legacy 回落**，是 Python 的严格超集；而 Python `app.py` 只探 9230。未设该变量时两侧探测端口不同，**这一条 Go 更正确**（Go 自身的测试注释 `routes_app_extra_test.go:430` 写明 9230「the Go bridge does not bind」）。

   但台账 `ENV_REVIEWED` 给的理由是「Per-site defaults (14829/9229) match upstream」。这句话字面成立（Python 就是 upstream），却掩盖了「同一变量未设时两侧探测端口不同」这个事实，读起来像是已经对齐。

6. **`HIVE_STORAGE_PATH` 微差异。** Go 三个读取点都做 `TrimSpace`，Python 不做。带前后空白的值会落到不同目录。低危，但从 shell 里带引号粘贴过路径时行为会不一致。

**方法论发现（比上面 6 条更重要）：`env-vars.json` 的 `status` 列不是纯扫描产物。** `go_hive/scripts/freeze_env_config_contract.py` 内嵌两张手写判定表 —— `CURATED`（约 498 行起）与 `ENV_REVIEWED`（约 886 行起），硬编码了 11 条状态。也就是说这一列的结论部分是人工判断，其中至少 `HIVE_BRIDGE_PORT` 那条注记并不准确。**读这份台账时，`aligned` 可以当扫描结果信，`parse_differs` 要回到注记逐条验证。**

#### 8.3.3 前端 ↔ 后端契约 —— 前端方向零悬空

做法：从 `frontend/src/api/*.ts` 提取全部去重路径（解析模板字符串、三元表达式、`queenPath()` 一类前缀 helper），再与 Go 的 181 条路由、Python 的 183 条路由三方对拍。

**前端 → 后端：0 条悬空。** 初筛出来的 6 条疑似悬空全部是解析假阳性，逐一回源码确认都有对应路由：`/mcp/servers/{name}/{enable|disable}`（`mcp.ts:70` 的三元表达式）、`/models/endpoints/{name}/models?fresh=1`（`models.ts:87`）、`${queenPath(id)}/reload`（`skills.ts:154`）等。**这一面不存在「前端调用了不存在的接口」这类问题。**

**路由总量对拍独立佐证了 §2.1。** 我另写一套扫描器重算，得到的「Go 独有 5 条」与台账 `extra_in_go 5` **路径完全相同**；Python 侧独有的 7 条全部是测试夹具路由（`/success`、`/value-error`、`/key-error`、`/not-found`、`/runtime-error`、`/v1/models`、`/`）。§2.1「路由存在性强」的判定可以放心采用。

**但那 5 条 Go 扩展里有 4 条既没有 Python 对应物、也没有任何前端调用者：**

| 路由 | Python 对应物 | 前端调用者 | 判断 |
| --- | --- | --- | --- |
| `POST /api/mcp/reload` | 无（Python 只能按服务器 reload） | 无 | Go 扩展，无入口 |
| `POST /api/skills/reload` | 无（Python 只有 `/api/queen/{id}/skills/reload`） | 无 | Go 扩展，无入口 |
| `GET /api/sessions/{id}/reminders` | 无 | 无（`DebugPanel` 从会话状态读，不走此接口） | Go 扩展，无入口 |
| `DELETE /api/sessions/{id}/reminders` | 无 | 无 | Go 扩展，无入口 |
| `DELETE /api/sessions/{first}/{second}` | 别名，承接 `/sessions/history/{id}` | 有 | 兼容别名 |

第 5 条之外的 `GET /api/runtime-logs` 是 Go 独有但**有**前端调用者（Runtime logs 抽屉），属于正常的 Go 扩展。上面 4 条则是「注册了、无 Python 双胞胎、也无 UI 入口」——它们不构成缺陷（可能是给 agent 或外部调用方留的口子），但**在清单里被记成「有登记理由的扩展」时，应该同时记下「当前无入口」**，否则下一次审计会重复论证一遍。

**额外风险：`DELETE /api/sessions/{first}/{second}` 是一个无约束通配路由。** `internal/server/routes_sessions.go:80` 注册它是为了兼容 Python 的显式 `DELETE /api/sessions/history/{id}`，但它的匹配面覆盖**任何**两段式 `/api/sessions/*/*` 的 DELETE。将来若新增 `DELETE /api/sessions/{id}/something`，请求会先被这个兜底 handler 接走，而不是落到新 handler 上。当前前端只调 `/sessions/history/{id}`，暂无实际影响，但这是一个埋着的路由优先级陷阱。

#### 8.3.4 补做对总评的影响

一句话结论的方向不变，变的是三个维度的**刻度**：

- **工具定义面**：真实差异从 7 降到 1。这一面比台账读起来要好，但代价是台账口径必须修，否则 6 条噪音会长期掩盖那 1 条真的。
- **配置 / 环境变量**：从「5 条待查」变成「3 条真差异 + 2 条假阳性」。其中 `HIVE_MAX_ITER=0` 是唯一会造成相反运维行为的，建议单独立项。
- **路由 + 前端**：维持强势判定，并新增一条通配路由的埋雷记录。

### 8.4 一句话结论（复核用）

> 这个 Go 端口在「模型看到什么」和「命令行怎么用」上已经做到了字节级一致，值得信任；在「写操作产生什么副作用」和「事件流的读数怎么算」上还没有对拍证据，不该被当成已验证。把这两块补上之前，任何「100% parity」的说法都不成立。

**§9 补做后的限定（必须先读）**：上面这句的前半段在 1.0.15 这个唯一真实漂移面上**已获实证**；但后半段从「还没有对拍证据」升级为「**已有一处确凿证据**」——`profile.go` 的记忆裸写（§9.4 D-1）就落在唯一的写入口上。所以最终结论应读作：*写操作面的欠验证不是风险概率，而是已经兑现的事实。*

## 9. 上游同步面实测（本轮新增）

前八章的口径是「台账说了什么」。本章换一个方向：**从 git 历史出发，直接测「上游到底改了什么、Go 跟上了没有」**。这是 §8.2 里唯一一条「未覆盖」的补做。

### 9.1 先修正一个拓扑事实：上游不是外部仓库

前几版报告（以及多数 `// Parity:` 注释）都隐含一个假设——`core/` 是另一个仓库。实测不成立：

```
$ git -C /Users/mac/hive/core      rev-parse --show-toplevel
/Users/mac/hive
$ git -C /Users/mac/hive/go_hive   rev-parse --show-toplevel
/Users/mac/hive
```

`/Users/mac/hive` 是**唯一**的 git 根。`core/`（Python 上游，`pyproject.toml` 1.0.15）、`go_hive/`（Go 端口，`1.0.27-go.1`）、`pi_hive/`（第三个实现）都只是它的子目录。

三个直接后果：

1. **不能直接 `git log` 做「上游 vs 端口」对比。** 必须用 pathspec `core/framework/` 过滤，否则数出来是整个 monorepo 的提交（含大量 `reports:`、交付留档），与行为无关。
2. **「落后 N 个提交」这个指标本身没有解释力。** §1.1 表里的 883、348、182 绝大多数与 framework 行为无关。真实漂移面要过滤后重算（见 9.2）。
3. **台账有两处，前几版只列了一处：**
   - `go_hive/contracts/` —— 12 份 JSON（本报告主体）
   - **仓库根 `contracts/`** —— 2 份此前未被纳入全景：`module-inventory.json`（冻结点 `7a6e4f1ec`，11-24）、`storage-fields.json`（`98b7cd145`，11-21）。其中 `module-inventory.json` 是全仓最新的台账之一。

顺带修正 §1.1：该表有 3 行 commit hash 与实测不符。以本节实测为准：`api-routes.json` 冻结点 `bb1f7317a`／11-24 17:46／落后 13；`config-keys.json` 与 `env-vars.json` 同为 `826b1f39b`／11-23 22:56／落后 182；`docs/package-parity.json` 是 `46dabdb56`／11-24 01:44／落后 136（而非 854）。

### 9.2 Go 移植基线与其后的真实漂移面

Go 端口的起点是 `8a1d26468`：

```
8a1d26468  2026-11-18 20:17:52 +0800
chore(go_hive): 纯 Go 移植 P0 基线入库，供并行 lane 派生
```

自该提交到 HEAD：

| 指标 | 数值 |
| --- | ---: |
| monorepo 全部提交 | 1,882 |
| 其中动 `core/framework/` 的 | **4** |
| `core/framework/` 历史提交总数（全部） | 1,553 |

这 4 个提交的明细：

| commit | 日期 | 性质 |
| --- | --- | --- |
| `b4714e5d4` | 11-16 | 上游特性：每次记忆变更都留痕，手写的笔记归属归自己 |
| `ef4779efe` | 11-16 | 上游特性：记忆笔记在她回答之前送达，可从 Settings → Memory 设置 |
| `856854659` | 11-21 | `fix(agent-loop): persist is_skill_content through storage round-trip`。提交正文写明「**Go 已实现读写该字段，补到 Python 侧**」——**反向对齐**，不是 Go 漂移 |
| `265d93d17` | 11-22 | merge 1.0.15「Notes in Time」发布系列（8 提交 / 35 文件） |

关键读数：**11-16 那两个上游特性，是随 `265d93d17` 这一次 merge 一起进来的**（它们出现在 `8a1d26468..HEAD` 里，说明是经 `origin/main` 较晚合入本仓库）。合入之后至 11-24，`core/framework/` **零变更**。

所以上一版 §0 的「已落后 HEAD 876 个提交、台账描述的不是当前代码」——方向对，但**归因错了**：落后的不是 Go，也不是上游，是 **`go_hive/contracts/` 里的台账**。上游自 11-22 起就冻结了，是台账没跟着刷新。

这个修正让结论变得**更好处理**而不是更糟：上游已停止变动，意味着台账可以一次性对齐并长期保持，是没有「追不完的上游」风险的纯收益工作。

### 9.3 1.0.15 逐文件对拍

| 上游文件 | 变更 | Go 对应 | 判定 |
| --- | --- | --- | --- |
| `core/framework/agents/queen/memory_log.py`（207 行，新文件） | 所有记忆变更留痕 | `internal/memory/memory_log.go`（590 行） | **高保真** |
| `core/framework/agents/queen/queen_memory_v2.py::build_memory_document` | frontmatter 构造 | `internal/memory/memory.go:232` `BuildMemoryDocument` | 同签名；**缺陷在调用方，见 9.4** |
| `core/framework/server/routes_memories.py` | 3 条新路由 + delete→retire 语义 | `internal/server/routes_memories_extra.go` | 等价 |
| `core/framework/config.py` | `MEMORY_REFLECTION_MODELS`、默认 `model` 改 `worker`、`HIVE_MEMORY_RECALL`、`memory_recall` 段 | `internal/memory/recall_config.go`（对齐）／`internal/server/chat_memory_wiring.go`（见 9.5） | 一半对齐、**一半有缺陷** |
| `core/framework/agents/queen/recall_selector.py`（±88 行） | 打分与文案 | `internal/memory/recall.go:127-146` | 已跟上 |
| `core/framework/agent_loop/memory_reminders.py`（146 行） | 两个 ReminderSource | `internal/agentloop` 同名源 | 逐字一致 |
| `core/framework/agent_loop/types.py` | `past_conversation_recall_provider`、`memory_recall_provider`、`memory_index_provider` | `AgentContext` 对应字段 + `chat_reminders.go:84-96` | 等价 |
| `core/framework/server/session_manager.py` | `class _MemoryLLM` | `internal/server/chat_memory_llm.go` | **同构** |
| `core/framework/server/queen_orchestrator.py` | `_recall_for_message`／`_refresh_recall_cache`／`_inject_recall_if_changed`／`_recall_past_conversations`／`_queen_identity_hook` | `internal/server/chat_runtime_recall.go` 全套 | 等价（含 3s seed 超时、`lastRecall` 去重、空 query 守卫） |
| `core/framework/server/routes_config.py` | +2 路由 `/api/config/memory` GET/PUT；`_update_user_profile_memory` 走 `memory_log.write` | `config_memory.go`（路由齐）／`profile.go`（**D-1**） | 路由对齐、**调用语义分歧** |
| 前端 `MemorySettingsSection` | 新设置面板 | 同名组件，`SettingsModal.tsx:447`（上游 `:444`） | 两侧均已接线 |

**1.0.15 的行为面，Go 侧整体跟上了**，例外集中在下两节，且都不是架构差异。

### 9.4 D-1（硬缺陷）：`profile.go` 裸写，绕过 `memory_log`

Go 侧 `internal/server/profile.go`：

```go
214: func SyncUserProfileMemory(home hivehome.Home, displayName, about any) {
...
272:     content := memory.BuildMemoryDocument("User Profile", description, "profile", body)
273:     _ = os.WriteFile(memoryPath, []byte(content), 0o644)
```

Python 侧 `core/framework/server/routes_config.py:748`：

```python
# The identity lines are the owner's and the rest the reflection's: it stays whoever's it was.
memory_log.write(mem_dir, profile_filename, content, author="owner", claim=False, reason="profile settings")
```

**这不是能力缺失，是绕过。** Go 里对应 `claim=False` 的参数**已经存在，注释还点名了这个调用点**（`internal/memory/memory_log.go:85-87`）：

```go
// KeepAuthor marks a change that leaves the file whoever's it was, like
// the settings page's identity lines (upstream ``claim=False``).
KeepAuthor bool
```

而 `memory.Write` 会补 `author` / `learned` / `confirmed` 三个 frontmatter 字段并追加 `log.jsonl`（`memory_log.go:321-386`）；`BuildMemoryDocument` 只产出 `name` / `description` / `type`（`internal/memory/memory.go:232`）。

后果逐条：

| 丢失项 | 影响 |
| --- | --- |
| `author` | 文件归属消失。上游语义是「identity 行归 owner，其余归 reflection，改写不夺走归属」，Go 每次都把整份文件洗成无主 |
| `learned` / `confirmed` | 这两个日期是 `recall_selector` 排序与 `FormatRelativeAge`（「last confirmed N days ago」）的输入。抹掉后该文件在召回打分里退化为无年龄信息 |
| `log.jsonl` 条目 | **历史断链**：每次保存用户资料都是一次不留痕的全量覆盖，`/api/memories/history` 查不到。Python 侧 `memory_log.write` 是唯一入口，因此这是**单点可闭环比对** |
| `MaxFileSizeBytes` 校验 | 裸写不做大小检查（`memory.Write` 会返回 `TooLarge`） |
| 归属守卫 `guard()` | 裸写不经过 owner/reflection 越权检查 |

`profile.go` 的第二处写（`:343`）是 avatar 上传，与记忆无关，已排除。同类裸写已全仓排查（`atomicfs.WriteFile` / `os.WriteFile`），其余命中点均在非记忆目录（`timeline.go` 的元数据、`routes_colony_workers_data.go`、`routes_session_report.go`、`routes_queens_avatar.go`），或属 `memory_log` 本体，**只有这一处是真缺陷**。

**加重情节（也是方法论收获）**：覆盖该行为的测试 `internal/server/routes_config_meta_test.go:514` 直接拿 `memory.BuildMemoryDocument(...)` 做**字节相等断言**：

```go
wantMemory := memory.BuildMemoryDocument(
    "User Profile", "User identity: Ada Lovelace", "profile",
    "## Identity\n- **Name:** Ada Lovelace\n- **About:** 42")
...
if string(data) != wantMemory { ... }
```

`BuildMemoryDocument` 天然不含那三个字段，所以这个断言**在构造上就把「无 author」固化成预期**。该测试标着 `// Parity-exempt: no upstream test drives profile memory synchronisation`——注解门禁（§3.1）看到豁免标记就放行，**分歧对门禁完全不可见**。

修法极小（现有参数直接用）：

```go
_, _ = memory.Write(memDir, "user-profile.md", content, memory.WriteOptions{
    Author: "owner", KeepAuthor: true, Reason: "profile settings",
})
```

需同步调整的是那两条断言（改为断言 frontmatter 含 `author: owner`、`learned`、`confirmed`），并把 `Parity-exempt` 换成指向 `routes_config.py::_update_user_profile_memory` 的真实注解。

### 9.5 D-2（一致性缺陷）：`memory_reflection` 的数值校验比 Python 宽

同属 1.0.15 面。`memory_reflection.every_turns` / `long_every` 的解析：

Python（`core/framework/config.py:1040`）：

```python
def positive(key: str, fallback: int) -> int:
    value = raw.get(key, fallback)
    is_count = isinstance(value, int) and not isinstance(value, bool)
    return value if is_count and value >= 1 else fallback
```

Go（`internal/server/chat_memory_wiring.go:308`）：

```go
value, ok := toFloat(section[key])
if !ok || value < 1 || value != float64(int(value)) {
    return fallback
}
return int(value)
```

`toFloat`（`internal/server/hive_config.go:142`）接受 `bool`（`true` → `1`）与 `string`（`"2"` → `2`）。于是：

| 配置值 | Python 结果 | Go 结果 | 一致 |
| --- | --- | --- | --- |
| `6` | 6 | 6 | ✅ |
| `0` / `-3` | 6（fallback） | 6（fallback） | ✅ |
| `"abc"` | 6 | 6 | ✅ |
| `6.5` | 6 | 6 | ✅ |
| `2.0`（整值浮点） | **6** | **2** | ❌ |
| `true` | **6** | **1** | ❌ |
| `"2"`（数字字符串） | **6** | **2** | ❌ |

后果：配置里写了 `"every_turns": 2.0` 或 `true`，Go 按每 2 次 / 每 1 次反射一次，Python 按默认 6 次。**反射频率最多放大 6 倍**——每轮都跑模型，是成本与噪音问题，且**不报错、不告警**。

值得注意的是**隔壁就写对了**：同批代码里 `internal/memory/recall_config.go:104` 的 `recallSeconds` 显式把 `nil, bool, string` 全部拒绝，注释写明「对齐 Python 的 `isinstance(wait, int|float)`」。同一次 1.0.15 落地，`memory_recall` 的解析逐字对齐，`memory_reflection` 的却复用了通用的 `toFloat`。

这不是「不懂语义」，是**复用了不该复用的 helper**——`toFloat` 是为「宽松地读一个数字」设计的（HTTP 载荷、配置展示等 5 处调用），不是为「严格对齐 Python 的整数判定」设计的。

修法：给 `positive()` 加类型守卫，只接受整数形态（`json.Number` 可整数化 / `int` / `int64`），或直接复用 `recallSeconds` 的同款守卫再补整数校验。

### 9.6 已核实为等价（1.0.15 面，可以放心）

| 组件 | 对拍结果 |
| --- | --- |
| `memory_log.py`（207）↔ `memory_log.go`（590） | **高保真**。文件头注释逐句镜像；`Write`／`Retire`／`guard`／`MaxFileSizeBytes`／`log.jsonl` 结构一致；`Reorganised`↔`confirms=False`、`KeepAuthor`↔`claim=False` 映射正确 |
| `_MemoryLLM` ↔ `chatMemoryLLM` | **同构**。都是「每次调用读配置」；`model != "worker"` 直接用 session 模型；`worker_llm` 段变了才重建（Go 用 `json.Marshal`，map key 已排序，等价于 `sort_keys=True`）；无 worker 段回退 session |
| `get_memory_recall_config` ↔ `recall_config.go` | **逐字对齐**，含 `HIVE_MEMORY_RECALL` 覆盖、模式白名单、`wait_seconds` 类型守卫、默认 `10.0` |
| `confirms=False` 传递链 | 短反思／长反思两条路径都正确经 `toolOptions` → `WriteOptions.Reorganised` 传到 `Write` |
| `/api/memories` 路由全集 | 5 条（`/api/memories`、`/file` GET+POST、`/history`、`/restore`、`/retired`）与台账一致，无缺 |
| `/api/config/memory` GET+PUT | 路由齐全（`config_memory.go`），仅调用语义见 D-1 |
| 前端 `MemorySettingsSection` | 两侧均已接线，不是「写好未挂载」 |
| `memory_reminders` 两个源 | `MemoryIndexReminderSource`／`MemoryRecallReminderSource` 与上游同构，注册顺序见 `chat_reminders.go:226-227` |
| `routes_memories_extra.go` 的 delete→retire | 与 Python 一致（走 `Retire` 而非 `os.Remove`） |
| `_recall_for_message` 三模式分流 | `background`（`injectRecall` 缓存投递 + 后台刷）、`wait` / `index`（ReminderSource）分流与上游一致 |

### 9.7 本章对总判断的修正

- **§8.4 的一句话结论需要加限定**：在 1.0.15 这个唯一真实漂移面上，「模型看到什么」确实字节级一致；但**「写操作产生什么副作用」有一处确凿缺陷（D-1），且正好落在唯一的写入口上**。这与 §0 第 2 条（写操作面 14.2% 覆盖）互为印证：写操作欠验证不是概率问题，已经兑现了。
- D-1、D-2 都**不需要产品决策**，都在几十行范围内，属于「可以立刻做」。按性价比应排在 §6 建议之前。
- 本轮取证副产品：**`// Parity-exempt:` 会让注解门禁对真实分歧视而不见**（D-1 的测试就是活例）。这给 §3.1 的结论补了一个具体案例——1,992 条自由文本豁免里，已确认至少有一条在保护一个缺陷。
- 反向收获：**上游自 11-22 起 `core/framework/` 零变更**，因此「对齐台账」是一次性工作，不存在追不完的上游。这把 §6.1 的优先级从「应该做」提升到「现在做最划算」。

---

*报告生成：2026-11-24 · v3 定稿（含 §9 上游同步面实测）· 只读分析，未修改任何产品代码*
*取证方式：全部数字以 `git log -1 -- <ledger>` / `git rev-list --count` / 源码逐行核对重算，未采信任何文档自述值*
*交叉引用：`docs/code-quality-review-20261124.md`（同批次安全/性能审查，P0-1 与本报告 §5.1 相关）*
