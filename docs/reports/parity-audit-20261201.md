# go_hive ↔ Hive 四层对齐审计（2026-12-01）

> 代码点：`c85d2fee5`（工作区另有与本审计无关的未提交文件）
> 审计时间：2026-12-01T23:35+08:00
> 性质：**实测报告**。本文件的每条结论都标注了它来自「我这一轮跑出来的」还是「仓库里的声明」。

## 0. 结论

**没有完全对齐。四层里只有「文件存储迁移」这一层通过。**

| 层 | 判定 | 依据类型 |
|---|---|---|
| 静态结构一致 | **不可判定 + 账本 stale** | 实跑 |
| 功能契约一致 | **不通过**（17/18 + 1 FAIL + 流程 FAIL） | 实跑 |
| 行为等价 | **不通过**（SSE 事件集合双向不同） | 实跑 |
| 文件存储 / 迁移 | **通过**（迁移字节级一致；新写入语义一致、字节不同） | 实跑 |
| CFG / DFG 一致 | **不可判定**（仓库无任何比对物） | 实跑（搜索） |

一句话：文件能原样搬过去，行为不能保证原样。

## 1. 判据（开工前写死，缺席即不通过）

| # | 判据 | 通过条件 |
|---|---|---|
| J1 | 静态结构 | `gen_package_parity.py --check` 无 DRIFT，且存在 CFG/DFG 比对生成物 |
| J2 | 功能契约 | `api_parity.py` 端点 18/18 PASS、FAIL=0 |
| J3 | 行为等价 | 同一场景两侧 SSE 事件集合相同、帧级 golden 相等 |
| J4 | 存储迁移 | 同一 legacy home 经 Python 与 Go 各迁一份后，逐文件 diff 为 0（db/enc 按结构比） |

判定口径：未观测 = 不通过；声明不是证据。

## 2. J1 静态结构 — 不可判定 + stale

```
$ uv run python go_hive/scripts/gen_package_parity.py --check
package-parity: DRIFT
  - go_hive/docs/package-parity-matrix.html is stale
  - go_hive/docs/package-parity.json is stale
  - go_hive/docs/integration-coverage.json is stale
```

`grep -rl 'CFG\|DFG' go_hive/scripts go_hive/contracts` 只命中两个变量名（`GO_WORKER_CFG`、`CFG_STATUS_VOCAB`），
**`contracts/` 下没有任何控制流图 / 数据流图，也没有「什么算 CFG 一致」的判定标准**。
因此「内部核心设计与 CFG/DFG 一致」这一项**没有任何已被测量的证据**，只能记不可判定。

补充（实跑）：`check_parity.sh` → OK，7,061 个测试全部带 `// Parity:` 注解或豁免说明。
这只证明**台账自洽**，不证明实现等价。

## 3. J2 功能契约 — 不通过

```
$ uv run python go_hive/scripts/api_parity.py
[parity] endpoints: 17/18 PASS
[parity] flow: FAIL
[parity] diff 1: SSE 事件序列：Go 少发 client_reasoning, llm_reasoning_delta
[parity] diff 2: GET /api/sessions/{id}/stats — python keys=['active_workers',
  'adaptive_tool_budget','colony_id','event_bus','running','total_workers']  go keys=[]
```

失败端点：`GET /api/sessions/{id}/stats` → Go 返回**空对象**，29 处字段差。
其余 17 条（health / config/llm / credentials / credentials/specs / queen/profiles / models /
models/overview / org-chart / skills / mcp/servers / sessions ×4 / events / snapshot / tasks）PASS。

**覆盖率警告**：`api_parity.py` 只覆盖 18 个端点，而参考侧路由 222 条 → **实测覆盖 ≈ 8%**。
剩余 ~204 条端点的形状与语义未验证。

## 4. J3 行为等价 — 不通过

同一流程（创建会话 → `/chat` → SSE 订阅 10s）：

| 指标 | Python | Go |
|---|---|---|
| `/chat` 状态码 | 200 | 200 |
| assistant 落盘 part | 2 | 2 |
| 回复文本 | `PARITY_OK` | `PARITY_OK` |
| assistant part 字段 | `content/reasoning_content/role/seq` | 同左 |
| SSE 帧数 | 71 | 54 |
| 仅 Python 有的事件 | `client_reasoning`、`llm_reasoning_delta` | — |
| 仅 Go 有的事件 | — | `execution_started`、`execution_completed`、`node_loop_completed` |

文本与落盘一致，**事件流不一致**。`llm_reasoning_delta` / `client_reasoning` 缺失意味着思考过程在前端不可见
（静默降级，不报错）；Go 多出的 3 个执行期事件在前端没有消费方。

未跑：`sse_payload_parity.py` 的帧级 golden diff（比本项更细，会逐帧比字段）。

## 5. J4 文件存储 / 迁移 — 通过

```
$ bash go_hive/scripts/storage_compat_run.sh --work /tmp/sc-work --out /tmp/sc-out
```

装置说明：同一份 legacy fixture 复制两份，**Python 实现迁一份、Go 实现迁一份**，再逐文件 diff
（db 比 schema+行，`.enc` 用同一 Fernet key 交叉读）。这是三层证据里的第三级：端到端可复现。

| fixture | 文件数 (py/go) | identical | changed | opaque | only_py | only_go | JSON 字段差 | SQLite 差 |
|---|---|---|---|---|---|---|---|---|
| v1（pre-v2 布局） | 20/20 | 18 | 0 | 2 | 0 | 0 | 0 | 0 |
| v2（pre-v3 布局） | 59/59 | 56 | 0 | 3 | 0 | 0 | 0 | 0 |
| colony-fork | 32/32 | 30 | 0 | 2 | 0 | 0 | 0 | 0 |
| probes（新写入） | 14/14 | 1 | **10** | 3 | 0 | 0 | **0** | 0 |

- **迁移路径**：字节级一致（opaque 仅 `tracker.db` / `.enc`，已按结构、行、交叉解密验证）。
- **新写入路径**：10 个文件 SHA 不同（单文件差 6–37 字节），但**字段差 0** → 语义一致、字节不一致。
  涉及 `metadata.json`、`credentials/metadata/index.json`、`checkpoints/*`、`conversations/*`。
- **凭据**：`go_reads_python_ids = [demo_oauth, demo_api_key]`，`python_reads_go_ids` 相同 → 双向可读。
- **serve 启动迁移**：`go test ./internal/server/ -run TestStorageStartupMigrations` → **6/6 PASS**
  （v1 home、v2 home、二次启动幂等、失败非致命、只读 home 注入）。

结论：老用户把 `HIVE_HOME` 指到 Go 版能原样读起，不丢字段。这一层可以判通过。

## 6. 本轮抓到的两个陈旧证据（按「错误必须变成检查」登记）

### E1 — `surface_audit.py` 的「缺失 0」是假绿，现在的「缺失 83」是假红

- 现象：`--strict` 报 `Python→Go 缺失 83（待修 83）`、`前端→Go 缺失 72`、退出码 1。
- 复算：递归 grep 全部 83 条 → **83/83 都能在 `internal/server/<子包>/` 找到注册语句，真缺失 0**。
- 根因：`go_hive/scripts/surface_audit.py:324` 用非递归 `server_dir.glob("*.go")`；
  路由重构进 `routesagents/`、`routesskills/`、`routesbrowser/` 等子包后脚本看不见。
  实测顶层 `mux.HandleFunc` 137 条 vs 递归 227 条。
- 待做检查：改 `rglob("*.go")`，并处理 `path.name` 在子包间重名；改完必须能红（塞一条假缺失）再能绿。

### E2 — `go_hive/API_PARITY_REPORT.md` 的「18/18 PASS」是旧环境快照

- 会话开始时读到的版本写「18/18 PASS，0 FAIL」；提交 `2da413ada`（`test(api): record live parity snapshot (17/18; stats/SSE diffs)`）
  已把它改为 **17/18 PASS + 流程 FAIL**，与本轮复跑一致。**旧的 18/18 结论已作废，不要再引用。**
- 本轮再跑 `api_parity.py` 会重写该文件（git 现显示 `M`，`20/20` 行差异），差异仅端口、耗时、临时路径 ——
  属复跑痕迹，不是内容回退。
- 该报告绑定单次环境（本次无 vendor key；`/api/models`、`/api/org-chart` 两侧均为 200/200，
  历史版本记录的是 404/404）。换环境必须重跑，不能跨环境引用。

### E3 — package-parity 三个生成物 stale

见 §2。生成物过期时，任何引用它们的「已对齐」结论都失效。

## 7. 复现

```bash
cd /Users/mac/hive

# J1
uv run python go_hive/scripts/gen_package_parity.py --check
bash go_hive/scripts/check_parity.sh

# J2 + J3（各起一个 Python 与一个 Go 服务，约 30s）
uv run python go_hive/scripts/api_parity.py

# J4（真双侧迁移对跑，约 40s）
bash go_hive/scripts/storage_compat_run.sh --work /tmp/sc-work --out /tmp/sc-out

# 存储启动迁移单测
cd go_hive/go-hive && go test ./internal/server/ -run TestStorageStartupMigrations -v
```

## 8. 未覆盖（本报告不声称通过）

| 面 | 状态 | 原因 |
|---|---|---|
| 外观 CLI（help 文本、退出码逐字） | 未跑 | 需先构建 `hive`/`hive-cred`/`hive-browser`/`browserbridge` 四个二进制 |
| 约 204 条未覆盖端点 | 未跑 | `api_parity.py` 只覆盖 18 条 |
| SSE 帧级 golden | 未跑 | `sse_payload_parity.py` 未执行 |
| 91 个第三方集成 | 未验证 | 无凭据 |
| Windows 双平台 | 未验证 | 无实机 |
| CFG / DFG | 不可判定 | 无测量物、无判定标准 |

## 9. 按风险排序的迁移阻塞项

1. `GET /api/sessions/{id}/stats` 在 Go 上返回空对象 —— 依赖 stats 的 UI/巡检会读到空数据。
2. `llm_reasoning_delta` / `client_reasoning` 无 emitter —— 思考流静默消失。
3. 204/222 端点未验证 —— 未知面。
4. 11 个事件只有 Go 常量、无生产 emitter（见 `coverage-registry.json`）。
5. `attach_file` 的图片/PDF 只到工具结果层，到不了 LLM。
6. 91 个集成无凭据；Windows 无实机。
