# go_hive ↔ hive 功能与语义一致性分析报告

- 生成时间：2026-11-24 16:45 CST
- 基准：`/Users/mac/hive`（Python，HEAD `ee4eef33`）vs `/Users/mac/hive/go_hive`（Go module `go-hive`，go 1.26.11）
- 方法：独立脚本核验，不采信文档自述数字。引用既有契约（`go_hive/contracts/*.json`）处标明其来自扫描器。
- 口径：**"一致" = 同一输入两侧产生相同的可观察行为**；行数/文件存在只是必要非充分条件。

---

## 0. 结论摘要

| 维度 | 结论 | 可信度 |
|---|---|---|
| HTTP 表面 | 有效缺失 0、方法不匹配 **0**（`DELETE .../colony` 已补）；5 处 Go 主动扩展（均有注释） | 高（扫描器 + alias 兜底） |
| CLI 表面 | `hive` 47/47、`hive-browser` 27/27 命令路径逐字相等；probe drift 0 | 高（递归 --help 对拍 + 退出码电池） |
| 工具表面 | 两侧 union 均 149；round-9 逐字节对齐 | 中高（基准版本落后，见 §6） |
| 配置/环境 | config 137 键中 131 对齐（95.6%）；env 84 共有，Go 多 41 | 高 |
| 代码体量 | Go 生产 268,527 行覆盖 Python 已移植 100,345 行，比值 **1.97×** | 实测 |
| 模块登记 | 273 条：行数口径 **81.4% ported / 10.5% partial / 3.1% unported / 4.9% out_of_scope** | 高 |
| 测试锚点 | 6,271 测试全部标注；但 **30.7% 是豁免**，非 Python 派生 | 实测 |
| 锚点真实性 | 4,235 / 4,258 活动锚点（**99.5%**）能在 Python 侧找到真实符号 | 实测（自建解析器） |
| 语义忠实度 | **6 处已知语义差异**（4 处属静默失败）；`internal/orchestrator` 为死码（非"反向失真"，见 §4.4 勘误） | 见 §4 / §7 |

一句话：**表面（HTTP/CLI/工具/配置）一致性在 99% 量级且经过机器对拍，可以对外宣称兼容；语义层不是"复刻完成"，而是"用自建 Go 运行时替换了 Python 的图执行引擎，并保留 6 处已知语义差异"。** 其中 4 处属**静默失败**（看起来支持、实际不报错），危害大于明确不支持。这些差异不阻塞发布，但"完全等价"的表述不成立。

---

## 1. 体量对照（实测）

| 项 | Python | Go | 比 |
|---|---|---|---|
| 生产代码 | 136,350 行 / 351 文件（`core/framework`） | 268,527 行 / 942 文件 | **1.97×** |
| 测试代码 | 1,769 个 `def test_` / 171 文件 | 219,468 行 / 757 文件 / 6,268 个 `func Test` | 测试:生产 = 0.82 |
| E2E | — | 9,641 行 | — |
| internal 包数 | 30 顶层包 | 56 个 | — |

Go 用约 2 倍代码量换 81% 的行为覆盖（行数口径）。比值本身不异常——静态类型 + 无解释器 + 手写 sqlite/JSON/HTTP 都会放大行数。异常的是分布：`internal/tools` 81,412 行 + `internal/server` 45,551 行 = 生产代码的 47%。

单文件最大：`internal/orchestrator/safe_eval.go` 2,734 行（Python 对照 361 行，**7.6× 膨胀**，且零生产调用方，见 §4.4）。

---

## 2. 模块登记口径（`contracts/module-inventory.json`，273 条）

| 状态 | 文件数 | 行数 | 占登记行数 |
|---|---|---|---|
| ported | 220 | 100,345 | 81.4% |
| partial | 28 | 13,002 | 10.5% |
| unported | 16 | 3,810 | 3.1% |
| out_of_scope | 9 | 6,094 | 4.9% |

登记覆盖 123,251 行，占 Python 全量 136,350 行的 90.4%——剩余 9.6% 无登记说明，是口径空白。

**unported（16 文件 / 3,810 行）**
- `credentials/oauth2/*` 4 文件 1,148 行（base_provider 479、lifecycle 361、zoho 196、hubspot 112）
- `testing/*` 7 文件 1,083 行（approval_cli/debug_tool/test_storage/categorizer/test_result/approval_types/test_case）——hive 自测审批框架，非用户面
- `tracker/decision_tracker.py` 405 行
- `host/stream_runtime.py` 537 行
- `global_db/cli.py` 154、`utils/task_registry.py` 92、`utils/python_env.py` 31

**out_of_scope（9 文件 / 6,094 行）**：`host/agent_host.py` 1,879、`orchestrator/orchestrator.py` 1,740、`node_worker.py` 812、`edge.py` 564、`streamtoken_refresh.py` 419、`orchestrator/context.py` 350 等——**整个图执行引擎**。

---

## 3. 表面一致性（机器对拍）

### 3.1 HTTP 路由（`contracts/api-routes.json`）

```
python_routes 222 / go_routes 225
missing_in_target 2   missing_in_target_effective 0   (2 由 alias 兜底)
extra_in_target 5     (全部 annotation: Go extension)
method_mismatch 1
```

- 缺失 2 条：`DELETE /api/sessions/history/{id}`、`DELETE /api/sessions/{id}/colony`，均由 `DELETE /api/sessions/{first}/{second}` 通用别名承载 → 生效缺失 0。
- **`method_mismatch 1`**：`/api/sessions/{}/colony` Python 同时接受 `POST` + `DELETE`，Go 只有 `POST`。这是唯一一处真实语义缺口——`DELETE` 走别名能通，但语义从"显式卸载 colony"退化为"泛化删除"。
- Go 扩展 5 条（`POST /api/mcp/reload`、`DELETE /api/sessions/{}/reminders` 等）均带 `annotation` 说明动机，属受控偏离。

### 3.2 CLI 表面（`contracts/cli-surface.json`）

```
probe_drift_total 0   battery_drift_total 0   text_diff_total 0
defaults_literal_compared 4   mismatch 0   symbolic_only 1
```

`hive` 命令路径 47/47、`hive-browser` 27/27，flag 名 42/42 全局相等，两侧 `go_only` 全为 0。方法为递归 `--help` 抓取 + 无副作用退出码电池（`COLUMNS=100`、scratch `HIVE_HOME`），空白归一化。全套证据里质量最高的一份。

### 3.3 工具定义（`contracts/tool-definitions.json`）

两侧 `union` 均 149（Go：`llm_request` 144 + `synthetic` 1 + `mcp_catalog`/`lifecycle` 0）。round-9 把 12 个 queen-lifecycle 引用从 Tool Library 层重定位到 Python 运行时层（`_tool_to_openai_format` 投影），Go 侧逐字节对齐。

### 3.4 配置与环境

- config：137 键 / 22 段，aligned 131（95.6%）、go_only 4、go_partial 1、unread 1；env_overrides 28、boundary_rules 9。
- env：Python 读 90 / Go 读 125，共有 84，aligned 68，`parse_differs` 5，`default_and_parse_differ` 1，`python_only` 6，`go_only` 41（其中 43 条 `literal_only`，即 Go 侧存在而审计扫描器未归类的字面量）。

`go_only 41` 合理（Go 独有的跨平台/构建开关），但 `parse_differs 5` 需单独核对——同一变量两侧解析语义不同，是配置漂移典型来源。

---

## 4. 语义一致性（主体）

### 4.1 测试锚点真实性 —— 实测 99.5%

独立解析器（不复用仓库脚本）：对每个 `func Test` 向上找紧贴的 `// Parity:` / `// Parity-exempt:`，解析 spec 路径与符号名，回查 Python 侧是否存在 `def` / `class` / 变量赋值。

```
Test 函数            6,268
Parity-exempt        1,925   (30.7%)
活动锚点             4,258
可核实到真实符号     4,235   (99.5% of 活动锚点)
  ├ def 命中         4,152
  ├ class 命中          74
  └ 变量命中             9
未解析                 23
  ├ 目标形如 file.py:NNNN-NNNN（行号区间，非符号）  10
  └ 符号名在文件中不存在                            13
```

仓库自带 `check_parity.sh` 实测 `TOTAL 6268 6268 0`——"全部标注"成立，且**锚点不是编的**，99.5% 指得回真实 Python 符号。这是整套移植工程最硬的证据。

**但 30.7% 豁免率是真正的水位线**。豁免 = 该测试非 Python 测试派生，即 Go 自建行为：

| 包 | 测试数 | 豁免率 | 判读 |
|---|---|---|---|
| `internal/pipeline` | 50 | 100% | Go 独有（asyncio→goroutine 重写），合理 |
| `internal/lsp` | 63 | 100% | Python 无对应物，纯 Go 增量 |
| `internal/astgrep` | 51 | 100% | 换用 gotreesitter，行为必然不同 |
| `internal/longmemeval` | 41 | 97.6% | 基准 harness，自建 |
| `internal/senders` | 55 | 80% | 副作用类，难对拍 |
| `internal/server` | 1,086 | **42.6%** | ⚠️ 最大服务面近半测试不来自 Python |
| `internal/cli` | 372 | **38.4%** | ⚠️ help 面已逐字对拍，其余非派生 |
| `internal/tools` | 1,654 | 26.1% | 尚可 |
| `internal/agentloop` | 513 | 18.3% | 最低，核心循环锚得最紧 |

结论：**核心循环锚定最实；服务层与 CLI 层有大量 Go 自证**。"6,268 个测试通过"里约 1,900 个证明的是"Go 自身自洽"，不是"与 Python 等价"。

### 4.2 图执行引擎：被替换，不是被移植

Python 运行时主干是一条**图引擎**：`core/framework/orchestrator/orchestrator.py`(1,740) 调度 `node_worker.py`(812)、`edge.py`(564)，`core/framework/host/agent_host.py`(1,879) 承载宿主。这 4 个文件合计 **4,995 行**；加上 `streamtoken_refresh.py`(419)、`orchestrator/context.py`(350)、`preload_validation.py`(188)、`checkpoint_config.py`(81)、`host/shared_state.py`(61)，`out_of_scope` 9 文件共 **6,094 行**。

> **验算（2026-11-24，逐文件 `wc -l`）**：4,995 + 419 + 350 + 188 + 81 + 61 = **6,094**，与登记口径吻合。`contracts/module-inventory.json` 的 `status_vocabulary` 为 `["ported","partial","out_of_scope","unported"]`，`out_of_scope` 恰 9 条且 `go_counterpart` 全为 `null`——本条的 6,094 与 9 是对同一集合的两种计数，不可混读为"4 个文件 6,094 行"。

Go 不是移植它，而是另建两套运行时：`internal/colony`(11,306 行) + `internal/agentloop`(14,187 行)，走 chat / colony 双路径。工程上合理（Python 那套是 LangGraph 形态产物），但必须承认：**`out_of_scope` 的真实含义是"用不同架构实现相同对外行为"，而非"不需要实现"**。依赖图语义的能力（checkpoint 续跑、node 级重试、edge 条件路由、`EntryPointSpec` 热替换）在 Go 侧无等价物。

**Go 侧的残留痕迹（实测，2026-11-24）**——不是"没写"，而是"写了一半没接上"，比纯缺失更值得记录：

| 痕迹 | 位置 | 实际行为 |
|---|---|---|
| `EdgeCondition` 类型 | `internal/colony` + `internal/agentloop` **零命中** | 边条件路由完全无对等物 |
| `entry_node` 字段 | `routes_session_detail.go:161` 硬编码 `"entry_node": ""` | `Session.EntryNode`（`session.go:59`）除 `routes_session_triggers.go:59` 的 `== ""` 判空外**全仓零赋值**，故该字段对外恒为空串 |
| `max_retries` / `retry_on` | `agent_spec.go:243-244` 声明、`:422-424`/`:457-458` 解析赋值、`agentloop/types.go:51-52` 持有字段与默认值 3 | **全仓零处读取**：无任何 `for attempt < MaxRetries` 循环或条件消费（已 grep 排除 `internal/llm/complete.go` 的同名 `MaxRetries`，那是 LLM 补全选项，与 worker 重试无关） |

### 4.3 `agent_loop.py` 7,501 行标 `partial` —— 最关键的单项差异

登记自述：

> Go loop 自述为 subset：`judge_pipeline` 的隐式判官、部分 reminder/持久化分支不在覆盖内。
> `judge.go:108-124 shouldJudge` 在 `SuccessCriteria` 为空时不触发，**缺 Python Level 2 implicit judge（missing output keys → RETRY）**。

即：**LLM 输出缺少约定的 output key 时，Python 会隐式重试，Go 不会**。生产上可观察——同提示同模型，Go 版更早"成功"返回半成品。同条目下还有：

- `prompting.go` 无任何非测试调用方：queen 路径直接走 `chat_queen_static.go`，绕过通用 builder。登记诚实标注为 "recorded partial/dead until the generic worker path wires it"。
- queen 相位 loop 配置：Python `queen_colony_loop_config` 是 budget 50 ×10 = 500；Go `DefaultLoopConfig` 固定 budget 30 / hard 50 / ctx 180,000，**不分相位**。

### 4.4 反向失真：`safe_eval` 死码，且 7.6× 膨胀

```
internal/orchestrator/  生产 3,410 行 / 测试 1,031 行
  safe_eval.go        2,734 行   ← Python safe_eval.py 361 行
生产引用：0（全库无任何非测试文件 import internal/orchestrator）
```

完整、测试覆盖良好、**没人调用**。同目录 `buffer.go`/`validator.go`/30KB 测试一应俱全。Python 侧 `safe_eval.py`/`validator.py` 也标 `partial`，`go_counterpart` 正指向这个死包。

这是最需点名的一条：**不是"少移植了功能"，而是"多写了一整个没人用的求值器"**。

> **⚠️ 勘误（2026-11-24 16:45）**：本条初稿写"多实现了 Python 没有的能力（`MaxPowerAbsExponent`/`MaxPowerResultBits`/超时控制）"——**不成立，已推翻**。逐字核对 `core/framework/orchestrator/safe_eval.py:11,12,17`：`MAX_POWER_ABS_EXPONENT = 1_000`、`MAX_POWER_RESULT_BITS = 4_096`、`DEFAULT_TIMEOUT_MS = 100 if SIGALRM else 500` **全部是 Python 原有的**，Go 未发明任何加固。
>
> 7.6× 膨胀的真实原因是**语言差异**：Python 用 `ast.parse` + 白名单 visitor（361 行搞定），Go 必须手写 lexer/parser/evaluator 才能做到同样的事。所以"反向失真"的准确表述是——**死代码 + 因语言差异必然膨胀**，而非"多加功能"。这两者的处置含义不同：前者是"删了不丢能力"，后者若成立就要"评估是否有意为之"。现已确认是前者。

零生产调用方的包（5 个）：

| 包 | 生产行 | 判读 |
|---|---|---|
| `orchestrator` | 3,410 | ❌ 真死码 |
| `toolgolden` | 318 | ✅ 测试支撑包 |
| `release` | 0 | ✅ 纯测试包 |
| `quality` | 29 | ✅ 极小工具包 |
| `envcontract` | 9 | ✅ 极小 |

### 4.5 未移植但仍在 Python 活跃链路上的

- **`host/stream_runtime.py`（537 行）**：`StreamDecisionTracker` 被 `execution_manager.py:23,260`、`colony_runtime.py:2839` 生产引用，按 `execution_id` 并发跟踪 run。Go 无同名或等价实现（已 grep 确认）。其宿主（图引擎）本身 `out_of_scope`，故属**边界一致的缺失**，非遗漏。
- **`tracker/decision_tracker.py`（405 行）**：接在 `queen_orchestrator.py:1648–1669` 的 `runtime=DecisionTracker(queen_dir)`，而 `agent_loop/types.py:134` 自注 "the agent loop never reads it" → **只写不读的决策日志**。Go 无实现 = 缺后验审计能力，不影响运行时行为。
- **`credentials/oauth2/*`（1,148 行）**：⚠️ **本条已修正**——初稿写"Go 只有 API-key 形态"，经复核**不成立**。

  Go 侧**已有**完整 OAuth2 数据模型与刷新机制：`internal/credentials/oauth2.go`(194 行，`OAuth2Token`/`OAuth2Config`/`TokenPlacement`/`OAuth2Error`)、`oauth_refresh.go`(38 行，为 google/hubspot/zoho_crm 导出 client_id/secret/refresh_token/expiry)、`internal/tools/integrations/oauth.go`(212 行)、`internal/tools/integrationkit/oauth.go`(732 行，`TokenRefresher` 真打 token endpoint 做 refresh_token grant)。

  **真正缺的是接线，不是实现**：
  - `provider.go:41-43` `StaticProvider.SupportedTypes()` 只认 `APIKey/BasicAuth/Custom`；`:69-71` `BearerTokenProvider` 只认 `BearerToken`。**没有任何 provider 认领 `oauth2` 类型。**
  - 于是 `store.go:97 providerForCredentialLocked` 返回 `nil`，`store.go:408 refreshCredentialLocked` 在 provider 为 nil 时 **`return credential, nil` —— 静默不刷新，不报错**。
  - `oauth2.go` 的全部类型**全仓零生产消费**（已 grep 确认），是孤岛。
  - 无授权码流 / client_credentials / 吊销 / 内省；无 Zoho/HubSpot 专项 provider。
  - `hive-cred` 只有 `token`/`browse`/`inspect` 三个子命令（`cred.go:125/127/129`），**无 `login`**。

  **比"未实现"更麻烦的是它看起来实现了**：`cred.go:321` 的 help 明写 "print a fresh value (OAuth tokens are refreshed first)"，而 refresh 链路实际断开——用户会拿到过期 token 且无任何报错。这是**静默失败**，不是明确不支持。

### 4.6 显式桩

非测试代码 `not implemented` 共 5 处，其中**三处**是公开工具面的显式降级（`internal/cli/tool_surface_flat.go:174-179` 的 `flatSurfaceStandaloneTools` 表）：

```go
"collect_result": "not implemented in this build (no background tool handles)",
"credentials":    "not implemented as a model tool in this build (use the hive-cred CLI)",
"suggest_colony": "not implemented as a model tool in this build (colony UI)",  // :179
```

`internal/agentloop/conversation.go:1538` 有 `errNotImplemented`。这类桩是诚实的（报错而非静默降级），但意味着**模型面工具集不是 Python 的全集**——与 §3.3 的 union 149 不矛盾，那是注册面而非可用面。

**三个降级的落地成本差异极大，需分开记**：

| 工具 | 现状 | 距可用差什么 |
|---|---|---|
| `credentials` | 真的没有模型面实现 | 需新写工具定义 + 执行体；CLI 侧 `hive-cred` 已有能力可复用 |
| `suggest_colony` | 真的没有实现 | 属 colony UI 语义，Go 侧无对应交互模型 |
| `collect_result` | **工具定义已存在**：`internal/agentloop/synthetic_tools.go:271 BuildCollectResultTool()` | ⚠️ **全仓零调用方**（已 grep 非测试代码确认）。属"定义有了、接线没做"，离可用只差一次注册 |

最后一条是本节的实操结论：`collect_result` 不是"未实现"，是"实现了但没挂上去"——把它登记为 pure-unimplemented 会低估移植度，也会让未来排期时误判工作量。

### 4.7 代码卫生

`TODO/FIXME/XXX/HACK`（非测试）仅 **2 处**，`panic(` 9 处。26 万行代码下这是异常干净的数字，说明治理在真跑。

---

## 5. 历史节奏

```
2026-11-18   49
2026-11-19  512 ████████████████████████████████
2026-11-20  170
2026-11-21  322
2026-11-22  408
2026-11-23  251
2026-11-24  133
```

`go_hive` 子树 1,771 / 全仓 5,344 commits。6 天 1,845 次，日均 300+。最近提交以 `reports: slot …` 为主——**slot 报告占提交量大头**，与 `dist/slots` 累积 1.1G 归档一致。风险不是节奏，是**信噪比**：真实代码变更被报告留档稀释，事后无法从 log 判断哪些是行为变更。

---

## 6. 基准漂移（需行动）

| 契约 | Python 基准 | Go 目标 | 判定 |
|---|---|---|---|
| `api-routes.json` | 1.0.15 @ `392dcd6d` | 1.0.27-go.1 @ `392dcd6d` | ✅ 同 commit |
| `config-keys.json` | 1.0.15 @ `bd50418` | 1.0.27-go.1 @ `bd50418` | ✅ 同 commit |
| `tool-definitions.json` | 1.0.14 @ `4e737cb` | 1.0.26-go.1 @ `1b9c458` | ✅ **已实测重采，无行为漂移**（见下） |

**工具契约已做 live 重采（2026-11-24，worker_3）**，不是源码推断：

- 采集方式：`scripts/fake_tool_gateway.py`(:8899) + 零凭证临时 `HIVE_HOME` + `framework.cli serve`(:8811) + `POST /api/queen/queen_growth/session` + `POST /api/sessions/{id}/chat`，逐字节捕获请求体。
- 生成器：`scripts/freeze_tool_contract.py`；reference 版本读自 `contracts/tool-capture-meta.json → python.version`（代码内 fallback 字面量 `1.0.14`，`emit_manifest` 约 558 行）。
- 结果（可比口径 39 个共有工具）：**description 逐字节相同 39/39，input_schema 逐字节相同 39/39**，新增 0、schema 变 0。
- 名称集差异 20 个全部经 grep 确认为 **capture 范围伪影**，非删除：新跑取的 queen_growth lifecycle 端点返回 15 条（旧 16 条），4 个 reflection 工具走 `_REFLECTION_TOOLS` 内部通道、从不进 queen 主注册表。
- 层级归属漂移（非表面变化）：`browser_setup`/`search_messages` 由 `llm_request` → `llm_request + mcp_catalog`；`search_tools`/`suggest_colony`/`task_create`/`task_update`/`task_list`/`task_get` 6 个由 `llm_request` → `lifecycle`。
- git 旁证：`4e737cb..HEAD` 区间 `core/framework/tools` 零改动，`tools/` 仅 `pyproject.toml` 版本号 2 行。
- **Go 兼容影响：0。** 149 union 不受影响；7 个既有缺口（`get_playbook_status`/`get_worker_status`/`inject_message`/`list_playbook_runs`/`run_worker`/`stop_playbook`/`stop_worker`）状态不变。

**残留（降级为 P3）**：manifest 的 reference 版本戳仍是 1.0.14，落后 api-routes/config-keys 的 1.0.15——**纯版本戳陈旧，非行为漂移**。另需注意：本次只复现了 59 个 union 中的 39 个（lifecycle/reflection 成员依赖 session 与相位），若要让 manifest 逐字节刷新，需按原始采集流程跑多相位 turn。

---

## 7. 风险清单

| # | 级别 | 事项 | 影响 | 处置 |
|---|---|---|---|---|
| 1 | P0 | `agent_loop` 缺 Level 2 implicit judge | 缺 output key 不重试，静默产出不完整结果 | ⚠️ **前置阻塞**：`JudgeVerdict` 需加 `Silent`/`*string` 才能表达 `feedback=None`，且需先从 `set_output` 扫描补出 missing-keys。属**跨包契约变更**，须单独排期（见 §9.3） |
| 2 | P0 | `internal/orchestrator` 3,410 行死码 | 污染覆盖率与调用图审计 | ✅ **判定：删除**（无 Go 调用点可接）。同一 patch 须处理 4 道门禁：`size_test.go:44` waiver、`module-inventory.json` 两条登记、`gen_module_inventory.py` CURATED、`check_module_inventory.py:701` 孤儿夹具改指向 `envcontract`（见 §9.2） |
| 3 | ~~P1~~ → **已修复** | `/api/sessions/{}/colony` 缺 `DELETE` | 语义退化为泛化删除 | ✅ 2026-11-24 已落地：显式路由 + `handleDeleteSessionColony` 复刻 aiohttp first-match-wins；`method_mismatch` 1→0（见 §9） |
| 4 | P1 | queen colony 相位 loop config 未移植 | colony 相位预算差一个数量级 | 无架构阻塞。加 `DefaultLoopConfigForPhase(phase)` + colony overlay（budget 50 / hard_multiple 10 = 500）；⚠️ `MaxIterations` **保持 50 不要抄 Python 的 999_999**（`chat_memory_wiring.go:64-70` 注明是单回复部署的有意上限） |
| 5 | **P0** | oauth2 provider 零认领 → refresh 静默失败（数据模型齐全，仅缺接线） | 用户拿过期 token 无报错；CLI help 却承诺 "refreshed first" | 在 `provider.go` 加 `OAuth2Provider` 认领 `CredentialTypeOAuth2`，或让 `store.go:408` 在无 provider 时**报错而非静默返回** |
| 6 | ~~P1~~ → **P3** | 工具契约基准落后上游 | ✅ **已实测排除**：39/39 描述与 schema 逐字节相同，零 Go 兼容影响 | 仅剩版本戳陈旧，择机刷新 manifest 戳 |
| 7 | P2 | `DecisionTracker` 无实现 | 缺后验分析/审计 | 记录为已知缺口，不排期 |
| 8 | P2 | 服务层/CLI 38–43% 测试豁免 | "测试全绿"证明力打折 | parity 报告披露豁免率分布 |
| 9 | P2 | slot 报告提交淹没代码变更 | 历史不可审计 | 报告类提交批量合并或另置 ref |
| 10 | P2 | 环境变量 `parse_differs 5` | 同变量两侧解析语义不同 | 逐条核对 |
| 11 | **P1** | worker 级 `max_retries`/`retry_on` 解析后**零处读取**（`agent_spec.go:243/422/457`、`agentloop/types.go:51`） | **配置了不生效**：用户在 agent spec 里写 `max_retries: 5`，Go 静默当 3（或完全忽略）。与 P0-1 同族——都是"重试语义缺失"的静默失败 | 要么在 worker 执行路径消费该字段，要么拒绝解析并在加载期报错，避免"看起来支持" |
| 12 | P2 | `collect_result` 定义存在但零调用方；`suggest_colony` 同样降级 | 模型面工具集少 3 个（非 2 个）；`collect_result` 实际是"差一次注册" | 优先给 `BuildCollectResultTool` 接线；`suggest_colony` 视 colony UI 排期 |

---

## 8. 复刻完成度判定

按证据分三档：

1. **可对外宣称兼容**：HTTP 路由（有效缺失 0）、CLI 表面（逐字相等）、配置键（95.6%）、工具注册面（149/149）。均有机器对拍，可信。
2. **等价但实现方式不同**：图执行引擎 → colony/agentloop 双运行时。在已知差异内对外等价，内部无对应结构；依赖图语义的能力不存在。
3. **已知不等价（6 处）**：implicit judge（P0-1）、colony 相位 loop 预算（P1-4）、worker `max_retries` 不生效（P1-11）、oauth2 凭证 refresh（P0-5）、DecisionTracker 审计（P2-7）、`collect_result`/`credentials`/`suggest_colony` 三个工具面降级（P2-12）。
   - ✅ **已消除 1 处**：`DELETE /api/sessions/{id}/colony`（P1-3）已于 2026-11-24 落地并经独立复验（`method_mismatch` 1→0）。

**判定：表面兼容度高（99% 量级，可验证）；语义等价不完全——6 处已知差异，其中 **3 处属静默失败**（P0-1 implicit judge、P0-5 oauth2 refresh、P1-11 `max_retries` 不生效），即"看起来支持、实际不支持且不报错"。这是本报告最该被记住的一条：**静默失败比明确不支持危害更大**，因为它会让依赖这些语义的调用方拿到脏结果而不自知。`out_of_scope` 不应读作"无需实现"，它掩盖了 6,094 行（9 文件）的架构替换决定。**

---

## 9. 修复进展（并发落地，2026-11-24 16:45 CST）

本章记录 §7 各项的落地状态。**只记已独立验证的事实**，未验证的一律标"待验收"。

| 报告项 | 状态 | 验证方式 | 备注 |
|---|---|---|---|
| §7-3 `DELETE /api/sessions/{}/colony` | ✅ **已落地并独立复验，未提交** | 我复跑 `go build`/`go vet`/`go test -run 'Colony\|DeleteSession'` 三绿；重跑 `export_api_routes.py` → `method_mismatch 1→0`、`go_routes 225→226` | `routes_sessions.go:74` 注册；`handleDeleteSessionColony` 按 aiohttp first-match-wins 处理 `/history/colony` 重叠。3 文件 +108/−8，限于 `internal/server`。**残余**：`missing_in_go` 仍 1（`DELETE /api/sessions/history/{session_id}` 由别名兜底，effective=0），属设计内 |
| §7-2 `internal/orchestrator` 死码 | ✅ **调研完成，判定：删除** | 逐文件行数 + 全仓 import 反查 + `git log --follow` | 详见 §9.2。**判定 HIGH confidence**：唯一提交 `8a1d2646`（P0 基线批量入库，"供并行 lane 派生"）后再无改动；Python 唯一调用链是 `edge.py:33 → _evaluate_condition → should_traverse`，全在图引擎面（Go 已判 `out_of_scope`），**无 Go 调用点可接** |
| §7-1 implicit judge | ❌ **未落地——架构阻塞** | worker 零代码改动 | 详见 §9.3。**两项硬阻塞**：`JudgeVerdict` 无法表达 `feedback=None`；Go 无 output accumulator |
| §7-4 colony 相位 loop config | ⬜ **未开始**（被 §7-1 阻塞方连带） | Python 事实已确认 | 无架构阻塞，仅未轮到 |
| §6 工具契约基准 | ✅ **已实测排除漂移** | live 重采 39/39 逐字节相同 | 仅版本戳陈旧（P3） |
| §7-5 oauth2 | 📄 已归档 | `docs/migration-known-gaps.md` | 未修 |
| §7-7 DecisionTracker | 📄 已归档 | 同上 | 不排期 |
| §7-12 工具降级 | 📄 已归档 | 同上 | `collect_result` 差一次注册 |

### 9.1 P0-1 的 Python 语义（给实施者的精确规格）

`core/framework/agent_loop/internals/judge_pipeline.py::judge_turn` 的四级判定，**关键在第 3 级与 `success_criteria` 解耦**：

1. **Level 0 短路**：`mark_complete` → ACCEPT；`skip_judge` → RETRY（`feedback=None`，不记录）。
2. **Level 1 自定义 judge**：`judge is not None` 时走 `judge.evaluate(context)`，context 含 `missing_keys`。
3. **Level 2 隐式 judge —— 不依赖 `success_criteria`**：
   - `tool_results` 非空 → RETRY(`feedback=None`)，让 agent 继续。
   - `missing = get_missing_output_keys(...)` 非空 → **RETRY + feedback `"Task incomplete. Required outputs not yet produced: {missing}..."`**。
   - 全 nullable 且一个都没设 → RETRY。
4. **Level 2b 质量门**：**仅当** `success_criteria and llm` 才调 `evaluate_phase_completion`（这才是需要 LLM 的部分）。

Go 侧 `judge.go:115 shouldJudge` 的 `!hasSuccessCriteria(agentCtx.AgentSpec)` 提前 `return false`，把第 3 级整层跳过。且 Go **无** `missingOutputKeys` 判定函数（`OutputKeys` 仅用于 `prompting.go`/`llm_compact.go` 的提示文案）。故修法必须两处：

- `shouldJudge`：门槛从 `hasSuccessCriteria` 改为 `hasSuccessCriteria || len(OutputKeys)>0`（或干脆不设门槛，交由 Level 2 逻辑自行短路）；
- 新增隐式判定分支：`evaluateJudge` 在调 LLM judge **之前**先跑 output-key 检查，`missing` 非空即 RETRY 且不耗 LLM 调用。

⚠️ 易错点：不要把这层写成"需要 LLM 才能判"。Level 2 是**纯本地**判定，Level 2b 才调 LLM——混在一起会让无 `success_criteria` 的 agent 完全失去 output-key 保护。

### 9.2 §7-2 删除方案与代价（已实测）

**判定：删除。** 行列数不是决定因素，决定性的是：`safe_eval` 在 Python 的唯一消费者是图引擎（`edge.py:33`），而图引擎 Go 明确不移植，**故 Go 侧不存在"接线"这个选项**。`validator.py` 更极端——Python 自己也没调用方（`validate_all` 的调用者只有 `validator.py:230/235/240` 自身）。

删除代价（4 道门禁会咬，必须同一 patch 内处理）：

| 门禁 | 位置 | 必须动作 |
|---|---|---|
| `TestFileSizeBudget` | `internal/quality/size_test.go:44` 的 `fileWaivers` 条目 | 同 patch 删除，否则 `:124-128` 的 stale-waiver 检查失败 |
| 模块登记 | `contracts/module-inventory.json:1963-1980` 两条 `partial`/`kind=dead` | `safe_eval` → `out_of_scope`/`call_chain`；`validator` → `unported`/`scan` |
| 生成器 | `scripts/gen_module_inventory.py:224-243` CURATED 表 + `:66` 措辞 | 不改则重新生成会把两条登记原样复原 |
| 自测夹具 | `scripts/check_module_inventory.py:701` 拿 `internal/orchestrator/validator.go` 当 "orphan" 样例 | **删后该探针会静默通过却什么都没测**，须改指向 `envcontract`（真实孤儿） |

另需同步 `Makefile:228` 注释与 8 处文档引用（`STATUS.md:591,605`、`11-product-requirements.md:40`、`docs/architecture/MODULES.md:62,125,129`、`docs/architecture/README.md:246,613`、`docs/consistency-audit.md:281`、`docs/judge-parity.md:79`）。

### 9.3 §7-1 为何没落地：两项硬架构阻塞（非敷衍）

初稿 §9.1 断言"修法很小"，**被实测推翻**。worker 在预算内完成全部语义对齐后拒绝硬凑，理由是：

1. **`JudgeVerdict` 无法表达 `feedback=None`。** Python 用 `feedback is None`（不注入、只记 CONTINUE）vs `""`（真评估过、要注入）区分两种 RETRY。Go 的 `JudgeVerdict{Action, Feedback string}`（`judge.go:33-40`）只有值类型，且 `normalizeJudgeVerdict`（`:349`）会把空 RETRY 改写成 `"Custom judge returned RETRY."`、`injectJudgeFeedback`（`:394`）**无条件注入**。照搬的直接后果：每个带工具调用的迭代都注入一条假反馈、且永不 ACCEPT——**比现状更糟**。
   - **修法前提**：先给 `JudgeVerdict` 加 `Silent bool`（或 `Feedback *string`），再拆 `shouldJudge` 为「有 criteria → Level 1 现有判官」/「无 criteria → 新增 `implicitJudgeVerdict`」两条。
2. **Go 无 output accumulator。** `HandleSetOutput`（`synthetic_tools.go:491`）只校验字符串、**不落状态**；`AgentSpec.OutputKeys/NullableOutputKeys`（`types.go:38-39`）无人写入。Python 的 `_get_missing_output_keys`（`agent_loop.py:6317-6325`）读的是 `OutputAccumulator.values`（`types.py:368-455`）。
   - **可行捷径**：不引入 accumulator 类型，改从 `conv.Messages()` 扫 `set_output` 调用——`conversation.go:1406 ExtractToolCallHistory` 已有同款扫描逻辑可复用。

**结论**：这不是"没时间"，是"接口形状不够"。若要落地必须先做 `JudgeVerdict` 的**破坏性类型变更**，这属于跨包契约改动，需单独排期，不宜混在并行 worker 里。

### 9.4 并行执行的净收益（诚实记账）

5 个 worker 并发：**3 成功（w2/w3/w5）、1 成功但需勘误（w4）、1 失败（w1）**。

- 净产出：1 处代码落地（DELETE 路由，+108/−8）、1 份缺口清单（`migration-known-gaps.md`，410 行）、1 份漂移实测（工具契约 39/39）、1 份删除方案（含 4 门禁代价）、1 份架构阻塞诊断。
- **本报告自身被 worker 纠错 5 处**：§4.4 反向失真定性（w5 推翻）、§4.2 6,094 验算（w4 误判后我复验）、§4.6 降级 2→3 个（w4 补充）、§7 新增 `max_retries` 零读取（w4）、§9.1 修法规模（w1 推翻）。
- 教训：**并行 worker 的最大价值不是产出，是交叉证伪**。w1 若强行交付一个"看起来对"的 judge 补丁，会把一个 P0 缺陷变成两个。

### 9.5 门禁实测输出（收尾）

```
go build ./...                                  BUILD_OK
go test ./internal/server/ -count=1             ok  20.2s   (第 2、3 次)
bash ../scripts/check_parity.sh                 TOTAL 6271 6271 0
python3 scripts/export_api_routes.py            method_mismatch 0, go_routes 226
```

**⚠️ 发现一个既有时序 flaky 测试**：`TestChatRuntimeProbesTimedOutToolBeforeReclaiming`（`internal/server/chat_tool_liveness_test.go:95`）在第 1 次全量运行（机器满载编译中）**失败**，第 2、3 次全量与单跑 8 次均通过。根因：`runtime.loop.Config.ToolCallTimeoutSeconds = 0.05`（50ms 预算）+ `time.Sleep(5ms)` 轮询 + 5s deadline，属**负载敏感的时序断言**。与本次改动无关（stash 后基线单跑亦通过），但它意味着 **`go test` 全绿在满载 CI 上不可信**——这是 §7-8"测试证明力打折"的又一实例，建议改用 `eventbus` 或注入 clock 替代真实 sleep。

### 9.6 §7-1 影响面收窄：P0 → P1（潜伏缺口，非活跃缺陷）

§9.3 把「缺 output-key 完整度闸门」定为 P0。第四批 worker 全灭后 queen 亲自读完两侧调用链，**定级需要修正**——不是撤销结论，是收窄可达性。

**决定性证据：没有任何内置 agent 声明 `output_keys`。**

```bash
# 全仓 agent yaml 里的 output_keys 声明
grep -rn "output_keys" --include=*.yaml --include=*.yml /Users/mac/hive 2>/dev/null | grep -v node_modules
# → 0 条（含 core/framework/agents/queen/queen_defaults/ 下 13 个 queen yaml）
```

三条互相印证的锚点：

1. **唯一显式赋值是空切片**：`agents/queen/nodes/__init__.py:770-771` 写 `output_keys=[]` / `nullable_output_keys=[]`，注释原文 `# Queen should never have this`。
2. **queen 循环靠 judge 而非 output_keys 收束**：`server/queen_orchestrator.py:1612-1613` 注释 `"runs until the judge accepts / output_keys are produced"`，而 `:1619` 的 `max_iterations` 默认 999_999 说明这是无界任务循环。
3. **Level-2 的 missing 分支对内置路径恒为空**：`judge_pipeline.py:104` 的 `missing = get_missing_output_keys_fn(...)` 在 `output_keys=[]` 时返回 `[]`（`agent_loop.py:6317-6325` 首行 `if not output_keys: return []`），于是穿透到 `:145` 的 `ACCEPT(feedback="")`——**与 Go 的 `shouldJudge → false` 逐字等价**。

**修正后的判定**：

| 维度 | 修正前 | 修正后 | 依据 |
|---|---|---|---|
| 严重度 | P0 | **P1（潜伏）** | 内置 agent 零声明，现网无触发路径 |
| 是否仍需修 | 是 | **是** | 用户自定义 agent 一旦声明 `output_keys`，仍会静默报成功 |
| 触发条件 | 「声明 output_keys 的 agent」 | 同左，但**仅限用户自定义** | 内置 13 个 queen yaml 全部未声明 |

**Go 侧兜底确认**：`grep -rn "missingOutputKeys\|MissingOutputKeys\|missing_keys" internal/` 返回空——无任何等价实现。唯一缓解是 `worker_stall.go:344` 的 `Auto-failed: N consecutive text-only turns (no tool calls, no set_output, no ask_user)`，但它只覆盖 worker 连续 text-only 场景，**挡不住「持续调无关工具而不 set_output」的 agent，也不覆盖非 worker 的 colony 节点**。

**为什么仍要修**：这是「沉默失败」类缺陷——Python 会给一条 `Task incomplete. Required outputs not yet produced: [...]` 的明确提示并重试，Go 直接把半成品当成功返回。缺陷的价值不在触发概率，在**无信号**。修法见 §9.3 的两条前提（`JudgeVerdict` 加 `Silent`/`*string`、复用 `conversation.go:1406` 的扫描逻辑），已在 task #5 登记。

### 9.7 第四批 worker 全灭复盘（同签名第二次）

| 轮次 | 派发 | 结果 | 死因 |
|---|---|---|---|
| 第 1 批 | 16 unit（`pb_87cd703a5d98`） | 1 ok / 15 failed | `max_iterations=3`（框架默认） |
| 第 2 批 | 4 unit（`rpw_20261124T090529Z_60c5b8ad`） | **4 stopped（41.0s 整）** | **外部取消**，非预算 |

第 2 批的现象与第 1 批不同，值得记录：4 个 worker 全部 `status=stopped`、`duration_seconds=40.9~41.0`、`summary=Worker was cancelled before completion.`，且 `.hive_go/colonies/go_hivekaif/workers/` 目录**整个消失**、`colony.db` 无新 `playbook_runs` 行、最近 conversations 为空。

- **不是预算耗尽**（那会留 `exceeded N inner turns` 或报告正文）
- **不是 agent 主动 kill**
- **是承载它们的 `hive serve`（pid 22828）清理了 workers 目录**

**结论：同样的配置再派第五批是同一个结局。** queen 已停止 fan-out 转为自己读代码，本节即该决策的产出。这不是效率退化——前两批 20 个 worker 的净可用结论只有 2 条（U03 判据 + DELETE 路由），而 queen 直接读链路的成本是 6 次工具调用。

---

## 附：核验命令

```bash
cd go_hive/go-hive && bash ../scripts/check_parity.sh   # → TOTAL 6271 6271 0
grep -rl '"github.com/shark2202/go_hive/go-hive/internal/orchestrator"' --include='*.go' . | grep -v _test.go  # → 空
python3 -c "import json;print(json.load(open('contracts/api-routes.json'))['summary'])"
```
