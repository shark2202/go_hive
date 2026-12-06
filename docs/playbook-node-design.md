# Playbook Node.js 外部桥：需求-设计-验收链（已闭合）

> **双形态说明（2026-12-06）**：
> - **canonical 结构化存储（agent 面向）**：`go_hive/docs/playbook-node-design.json`（`go-hive-ontology/1` 特化切片，parent 为 `go_hive/docs/playbook-transport-stdio-design.json`）
> - **canonical 可视化展示（人类面向）**：`go_hive/docs/playbook-node-design.html`
> - **生成器（单一事实源）**：`go_hive/scripts/gen_playbook_node_design.py`
> - 漂移检查：`uv run --no-project python go_hive/scripts/gen_playbook_node_design.py --check`
>
> 本文只保留叙述性上下文与决策摘要；字段级事实、追踪矩阵、验收链以 JSON/HTML 为准。

> 状态：**implemented（2026-12-06；本机 Node 24.21.0 测试通过）**。
> 范围：`go_hive` 以外部 Node 进程执行 `.play.js` / `.play.ts`，语义与 Python `.play.py` 桥对称。

---

## 0. 结论

Node 桥是**传输层本体的特化**，不是第二套协议：

- 继承传输层不变量 **I1–I18**、过程 **P1–P17**、消息目录、验收 **A1–A17**；
- 只新增 Node 特有项：**NI1–NI8**、7 个特化类、6 个特化过程、2 个状态机、5 个时序、7 个缺口；
- 需求/设计/任务/验收使用独立命名空间 **NR/ND/NT/NA**，与传输链的 R/D/A/T **不再冲突**；
- 共享桥抽取（`ScriptPlaybook` / `runtimeSpec` / `handleRequest`）是**前置条件**，Node 实现 `runtimeSpec` + `node_bootstrap.js`，**不复制** `handleRequest`；
- 缺 Node → `status="unsupported"`、`dispatched=0`，**绝不回退到 Python**。

### 0.1 闭合性判据

| 判据 | 状态 |
| --- | --- |
| 每条 NR 至少映射 1 个 ND 和 1 个 NA | ✅ `validate()` 强制 |
| 每个 ND 被至少 1 条 NR 引用 | ✅ |
| 每个 NA 被至少 1 条 NR 或 NI 引用 | ✅ |
| 继承的 I/P/消息/A 在父本体中存在 | ✅ `validate()` 读取父 JSON |
| ID 全局唯一、无同名不同义 | ✅ NR/ND/NA/NT 前缀 |
| 任务依赖存在 | ✅ |
| 非目标、未验证、风险显式 | ✅ |
| 机器可读 + 可视化 + 漂移门禁 | ✅ JSON + HTML + `--check` |

## 1. 决策冲突的收敛（M1–M5）

| # | 旧矛盾 | 收敛结果 |
| --- | --- | --- |
| M1 | Node D2 “放弃协议版本” vs 传输 D11 “加 protocol” | **复用消息类型；`protocol` / `language` 为 additive 字段**；缺省视为 `hive-playbook/1`，未知版本 fail closed |
| M2 | Node D11 “不抽接口” vs 传输 T5 “抽接口” | **方案 A：先抽共享桥**（传输 T5 为前置），Node 实现 `runtimeSpec` + `node_bootstrap.js` |
| M3 | Node D11 与 Node T4 自相矛盾 | T4 改为“抽接口（P0）”，D11 改为“先抽接口，再实现 Node” |
| M4 | Node R9（env 台账）在传输链无对应 | 降级为 **NI6 / NR9**（Node 特有不变式），不强行改传输链 |
| M5 | Node A1–A15 与传输 A1–A17 同号不同义 | Node 改用 **NA1–NA17**，并在矩阵中引用传输 A1–A17 |

## 2. 继承与特化

```text
父本体：go_hive/docs/playbook-transport-stdio-design.json（go-hive-ontology/1）
继承：I1–I18 不变量、P1–P17 过程、11 类消息、A1–A17 验收
特化：NI1–NI8、7 类、6 过程、2 状态机、5 时序、7 缺口
```

### 2.1 Node 特有不变式（NI1–NI8）

| ID | 不变量 | 违反后果 |
| --- | --- | --- |
| NI1 | `.play.js` 需 Node ≥ 20；`.play.ts` 需 Node ≥ 22.6；低于版本返回 `unsupported` | 假成功 |
| NI2 | TypeScript 只做 type stripping；`enum` / `namespace` / 参数属性 / decorator 显式报错 | 静默错误 |
| NI3 | `tracker_query` / `tracker_count` 为 async，必须 `await` | 脚本拿到 Promise |
| NI4 | 原语通过 `globalThis` 在 `import` 前注入；`run(args, ctx)` 为别名 | 模块级 `lane()` 抛错 |
| NI5 | 默认 ESM；CJS 为 fallback；继承 `NODE_PATH`，不代管 npm | 解析错误 |
| NI6 | `HIVE_NODE` 是唯一新增 env；登记为 `go_only` | env 台账漂移 |
| NI7 | 缺 Node 返回 `unsupported`，**不回退 Python** | 执行错误语言 |
| NI8 | npm 裸包从 colony/cwd 的 `node_modules`（软链到临时工作目录）解析；不安装/不管理依赖；`NODE_PATH` 仅 CJS | 裸导入失败 |

### 2.2 Node 特有类 / 过程 / 状态

- 类：`NodeRunner`、`NodeBootstrap`、`NodeScript`、`TSModule`、`NodeInterpreter`、`NodeWireError`、`ContextObject`
- 过程：`NP1 SpawnNodeRunner`、`NP2 LoadNodeScript`、`NP3 ExecuteNodeRun`、`NP4 ResolveTS`、`NP5 MapNodeError`、`NP6 CloseNodeRunner`
- 状态机：`NodeRunner`（同传输 S1）、`NodeLoad`（Detect → VersionCheck → Strip → Compile → Loaded / UnsupportedVersion / SyntaxError）

## 3. 需求链（NR1–NR13）

| ID | 优先级 | 需求 | 链路 | 继承不变量 |
| --- | --- | --- | --- | --- |
| NR1 | P0 | 执行 `.play.js` | ND1, ND3, ND8 / NA1–NA3 | I1, I2, I5, I7 |
| NR2 | P1 | 执行 `.play.ts`（Node ≥ 22.6） | ND5 / NA7, NA16 | I10, I17 |
| NR3 | P0 | 8 原语同构 | ND3, ND7, ND8 / NA1, NA2, NA8–NA10 | I12, I13 |
| NR4 | P0 | 只有两个动词跨进程 | ND3 / NA6 | I7 |
| NR5 | P0 | `HIVE_NODE` → `node` → `nodejs` | ND6, ND12 / NA13, NA17 | I17 |
| NR6 | P0 | 持久化与 resume | ND4 / NA12 | I18 |
| NR7 | P0 | 工具载荷/通知/运行行同构 | ND10 / NA11 | I14 |
| NR8 | P0 | 生命周期与安全 | ND1, ND9 / NA4–NA6 | I8–I11 |
| NR9 | P0 | env 面最小且登记 | ND12 / NA17 | — |
| NR10 | P0 | 桥/契约/跨语言/真 LLM 证据 | ND1 / NA14, NA15 | I3, I4, I6 |
| NR11 | P1 | 协议版本 additive | ND2 / NA16 | I5 |
| NR12 | P0 | 机器可读 + 可视化 + 漂移门禁 | ND11 / NA17 | — |
| NR13 | P0 | npm 裸包从 colony/cwd `node_modules` 解析（软链到临时工作目录），不安装/不管理依赖 | ND13 / NA18 | I9 |

> 完整追踪矩阵见 JSON `chain.matrix` 与 HTML §03。

## 4. 设计链（ND1–ND13）

| ID | 决策 | 继承 |
| --- | --- | --- |
| ND1 | 外部 Node 进程 + 行式 JSON-RPC | I1, I8 |
| ND2 | 复用消息类型；`protocol` / `language` 为 additive | I5 |
| ND3 | 只有 `dispatch_one` / `query_rows` 跨进程 | I7 |
| ND4 | `scriptLanguage` + `.play.js/.ts` 持久化 | I18 |
| ND5 | TypeScript 原生 type stripping | I10 |
| ND6 | 解释器解析 `HIVE_NODE` | I17 |
| ND7 | `tracker_query` / `tracker_count` 为 async | — |
| ND8 | `globalThis` 注入 + `ctx` 第二参数 | — |
| ND9 | 错误定位 `Error.stack` → `(playbook line N)` | I5 |
| ND10 | 复用 `playbook_runs` / `[PLAYBOOK_COMPLETE]` / 控制面 | I14 |
| ND11 | 先抽接口（方案 A） | — |
| ND12 | env 面与不假成功 | I9, I17 |
| ND13 | npm 依赖解析：`resolveNodeModulesPath` + 临时工作目录 `node_modules` 软链 | I9 |

## 5. 协议与语义

```json
{
  "type": "init",
  "protocol": "hive-playbook/1",
  "language": "node",
  "script": "...",
  "run_id": "pb_...",
  "default_timeout": 600.0,
  "concurrency_cap": 8
}
```

```js
export const meta = { name: "...", description: "...", concurrency: 4 };

export async function run(args) {
  await converge({
    pending: async () => await tracker_query("SELECT ..."),
    dispatch: async (row) => worker({ task: "...", data: { id: row.id } }),
    max_rounds: 3,
  });
  return { remaining: await tracker_count("SELECT ...") };
}
```

| Python | JS/TS | 说明 |
| --- | --- | --- |
| `tracker_query` / `tracker_count` | **async（必须 await）** | Node 无同步 JSON-RPC |
| `worker` | async | 一致 |
| `converge` | async | `pending` / `dispatch` 可返回 Promise |
| `lane` / `log` / `phase` / `deadletter` | 同步 | 一致 |
| 命名空间注入 | `globalThis` + `ctx` | 模块级 `lane()` 需先注入 |
| `(playbook line N)` | `Error.stack` 帧 | `Error.prepareStackTrace` |

### 5.1 npm 依赖

Node playbook 可以直接 `import` 已安装的 npm 包：

- **解析顺序**：`<colonyDir>/node_modules` → `<colonyDir>/playbooks/node_modules` → 进程 cwd 的 `node_modules`；命中第一个存在的目录。
- **机制**：`startScriptPlaybook` 将该目录软链为临时工作目录的 `node_modules`，因此 ESM 裸导入（`import "pkg"`）与 CJS `require` 都能解析；`NODE_PATH` 仅对 CJS 生效。
- **不代管依赖**：桥不执行 `npm install`、不锁定版本、不清理依赖；由部署或用户安装到上述目录。
- **失败模式**：找不到包时 Node 报模块解析错误；无 `node_modules` 时无依赖脚本仍可运行。
- **安全**：npm 包与 Python 包同属“可信作者”模型；包代码以 hive 进程用户身份执行，不是沙箱。

## 6. 实施任务（NT1–NT13）

| ID | 依赖 | 写入范围 | 完成检查 |
| --- | --- | --- | --- |
| NT1 | — | 生成器 + JSON + HTML | `--check` 通过；继承校验通过 |
| NT2 | NT1 | 本文 | 叙事与 canonical 一致 |
| NT3 | NT1 | `python.go` / `python_bootstrap.py` | `protocol` / `language` additive；Python 忽略未知字段 |
| NT4 | NT3 | `bridge.go` / `python.go` / `node.go` | 抽 `ScriptPlaybook` / `runtimeSpec` / `handleRequest`；Python 行为不变 |
| NT5 | NT4 | `node.go` / `node_bootstrap.js` | 同一目录/状态机 |
| NT6 | NT5 | `node_bootstrap.js` | converge/worker/lane/deadletter/错误行号通过 |
| NT7 | NT4 | `rows.go` / `playbook_tools.go` | `.play.js/.ts` 解析确定 |
| NT8 | NT5 | `node_bootstrap.js` | TS 版本闸门与不支持语法报错通过 |
| NT9 | NT5 | `contracts/env-vars.json` | `HIVE_NODE` 登记 `go_only` |
| NT10 | NT5, NT7 | 测试 | 桥/契约测试全绿；无静默 skip |
| NT11 | NT10 | — | 跨语言对照一致 |
| NT12 | NT11, NT9 | — | 全量 CI、`CGO_ENABLED=0` 六平台、真 E2E |
| NT13 | NT5 | `bridge.go` / `playbook_tools.go` / `node_extra_test.go` | `node_modules` 软链 + `resolveNodeModulesPath`；ESM 裸导入测试通过 |

## 7. 验收链（NA1–NA18）

> 除 NA15（P1，opt-in 真 LLM E2E，未在验收中运行）外，其余均为 P0。

| ID | 测试 | 通过条件 |
| --- | --- | --- |
| NA1 | `TestNodeBridgeConvergesAllRows` | 真实 Node 子进程收敛；`dispatched` 正确 |
| NA2 | `TestNodeBridgeRetryThenSucceed` / `TestNodeBridgeBackoffDelaysRetry` | 重试 + 退避；每次尝试计入 `dispatched`；退避延迟被观测 |
| NA3 | `TestNodeBridgePermanentFailureDeadLetteredOnce` | 永久失败只死信一次 |
| NA4 | `TestNodeBridgePendingRequestRegisteredBeforeSend` | 1000 次即时应答；无 `response for unknown id` |
| NA5 | `TestNodeBridgeRunDeadlineStopsStalledChild` | 静默守护杀进程组并返回可诊断错误 |
| NA6 | `TestNodeBridgeCancellationTerminatesProcess` | `ctx` 取消回收子进程；未知 method fail closed |
| NA7 | `TestNodeBridgeMissingMeta/MissingRun/SyntaxError` | load 阶段真实错误；零派发 |
| NA8 | `TestNodeBridgeRuntimeErrorSurfaces` | `run()` 异常带 `(playbook line N)` |
| NA9 | `TestNodeBridgeLaneLimitsConcurrency` / `RateGateSpacesDispatches` | lane 并发 + 启动速率 |
| NA10 | `TestNodeBridgeChunkDefaultsToCap` / `WarnsWhenChunkExceedsCap` | chunk 语义与警告文案 |
| NA11 | `TestNodePlaybookPayloadMatchesPython` / `TestNodePlaybookRecordsRunRow` / `TestNodePlaybookCompleteNotice` | 载荷字段、`playbook_runs` 行、`[PLAYBOOK_COMPLETE]` 通知一致 |
| NA12 | `TestRunPlaybookSavedNodeNameResumes` | 保存后按名重跑即续跑 |
| NA13 | `TestRunPlaybookNodeWithoutInterpreterIsUnsupported` | `unsupported`、`dispatched=0` |
| NA14 | `TestNodePlaybookPayloadMatchesPython` | Python 与 Node 在同一 fixture 上字段一致 |
| NA15 | `TestRealLLMPlaybookNodeWorkerE2E`（P1, opt-in） | `HIVE_REAL_LLM_E2E=1` 全链路 |
| NA16 | `TestNodeProtocolVersionNegotiation` / `TestNodeVersionErrorMapsToUnsupported` | 缺省 v1；未知版本 fail closed；NodeVersionError → unsupported |
| NA17 | `TestNodeEnvSurfaceAndDrift` | `HIVE_NODE` 为 `go_only`；`--check` 退出 0 |
| NA18 | `TestNodeBridgeNpmDependency` | 软链 `node_modules` 后裸包可解析；不安装依赖 |

## 7.1 本机验证（2026-12-06）

| 命令 | 结果 |
| --- | --- |
| `go test ./internal/playbook -run 'TestNode|TestResolveNode' -count=1` | PASS（28 个测试） |
| `go test ./internal/colony -run 'TestRunPlaybookNode|TestRunPlaybookSavedNode|TestRunPlaybookNodeTypeScript|TestRunPlaybookNodeLoadError|TestNodePlaybook|TestNodeAndPython' -count=1` | PASS（9 个测试） |
| `go test ./internal/playbook ./internal/colony -count=1` | PASS |
| `go test ./internal/cli -run Playbook -count=1` | PASS（real-LLM Node E2E 为 opt-in） |
| `go build ./...` | PASS |
| `gofmt -l internal/playbook internal/colony` | clean |
| `go vet ./internal/playbook ./internal/colony` | clean |
| `uv run --no-project python go_hive/scripts/gen_playbook_node_design.py --check` | OK |

## 8. 未验证、风险与待拍板

**未验证**：Node 20/22/23 版本矩阵；TS 边界语法；Windows 进程清理；npm 解析顺序为 colony/cwd `node_modules`（Windows 软链可能失败，且不安装依赖）；NA15 真 LLM Node E2E 为 opt-in 未跑；32 MiB 压力；Bun/Deno/wasm（范围外）。

**风险**：Node/Python 错误语义漂移；async `tracker_query` 差异；TS 不是完整转译；复制 `handleRequest` 会立即漂移；env 台账漂移；Windows 孙进程残留。

**待拍板**：`.play.ts` 是否 v1；扩展名是否只支持 `.js/.ts`；`globalThis + ctx` 是否够用；`tracker_query` 是否改名；错误类型是否统一为 `BridgeError`。

## 9. 旧 ID 映射

| 旧 | 新 | 说明 |
| --- | --- | --- |
| R1–R10 | NR1–NR10 | 语义保持 |
| R11–R12 | NR11–NR12 | 新增（协议版本 / 双输出） |
| D1–D12 | ND1–ND12 | D2/D11 已按 M1/M2 收敛 |
| T1–T10 | NT1–NT12 | 新增接口抽取、env、文档 |
| A1–A15 | NA1–NA15 | 语义保持 |
| — | NA16–NA17 | 新增版本协商 / env+漂移 |
| — | NR13 / ND13 / NA18 / NT13 | 新增 npm 依赖解析 |

## 10. 代码锚点

| 主题 | 文件:行 |
| --- | --- |
| 传输本体（父） | `go_hive/docs/playbook-transport-stdio-design.json` |
| 桥协议 | `go_hive/go-hive/internal/playbook/python.go:239-265` |
| 先登记后发送 | `go_hive/go-hive/internal/playbook/python_bootstrap.py:311-347` |
| 进程组 | `go_hive/go-hive/internal/playbook/python_process_unix.go` |
| 工具入口 | `go_hive/go-hive/internal/colony/playbook_tools.go:193-354` |
| 语言判定 | `go_hive/go-hive/internal/colony/playbook_tools.go:361` |
| 载荷 | `go_hive/go-hive/internal/colony/playbook_verbatim.go` |
| 持久化 | `go_hive/go-hive/internal/colony/colony_db.go:19-138` |
| env 台账 | `go_hive/contracts/env-vars.json` |
| 运行时选型 | `go_hive/docs/playbook-runtime-options.md` |

## 11. 复现

```bash
cd go_hive

# 生成 + 校验
uv run --no-project python scripts/gen_playbook_node_design.py
uv run --no-project python scripts/gen_playbook_node_design.py --check

# 实现后
cd go-hive
go test ./internal/playbook -run 'TestNode|TestResolveNode' -v -count=1
go test ./internal/colony -run 'TestRunPlaybookNode|TestNodePlaybook' -v -count=1
PATH= HIVE_NODE= go test ./internal/colony -run TestNodePlaybookWithoutInterpreterIsUnsupported -v
```

---

**一句话**：Node 桥现在是传输本体的**特化切片**；需求（NR）→ 设计（ND）→ 任务（NT）→ 验收（NA）全部带追踪，继承项在父本体中存在性由 `validate()` 强制，冲突项 M1–M5 已收敛；npm 依赖通过临时工作目录的 `node_modules` 软链解析，桥本身不安装依赖。
