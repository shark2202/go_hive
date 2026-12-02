# P0 差分用例清单（2026-11-29）

> 配套机器清单：`p0-differential-cases-20261129.json`
> 校验器：`go_hive/scripts/check_p0_cases.py`
> 快照：HEAD `6feba2951` · 范围：事件 emitter、env 解析、configuration 键
> 上游报告：`alignment-status-20261129.md` §6

---

## 0. 先说一个会改变结论的发现

`coverage-registry.json` 生成于 **2026-11-24 01:42**，而多个事件 emitter 的实现文件落在 **2026-11-25/26**：

| 实现文件 | 时间 |
|---|---|
| `internal/server/credential_events.go` | 11-25 20:29 |
| `internal/server/trigger_runtime.go` | 11-25 13:00 |
| `internal/server/chat_context_compacted.go` | 11-26 00:26 |
| `internal/server/chat_routes.go` | 11-26 00:28 |

按当前源码重扫后，原来的“20 个事件缺 emitter”应拆成：

| 分类 | 数量 | 含义 |
|---|---:|---|
| `already_emitted` | **8** | Go 已发布，registry 过期造成的假缺口 |
| `port_required` | **4** | 真实缺口，需要补 |
| `out_of_scope` | **3** | 图时代路径，C12 已登记 out_of_scope |
| `no_gap` | **6** | Python 侧没有生产者，或前后端都已齐全，不是 Go 缺口 |
| `frontend_gap` | **1** | 两侧后端都已发布，前端缺 handler |

**结论：P0 事件面真正要补的是 4 个，不是 20 个。** 先重生成 `coverage-registry.json`，再按本清单施工。

---

## 1. 执行等级

| 等级 | 含义 | 现在能否跑 |
|---|---|---|
| `static` | 锚点存在性 + 常量/引用扫描 | **能**：`check_p0_cases.py --scan-events` |
| `unit` | 在对应 Go 包新增表驱动测试 | 需写测试 |
| `e2e` | 真实 HTTP/SSE/进程场景 | 需场景夹具 |
| `decision` | 需产品/架构拍板后才能写断言 | 需决策 |

当前清单 34 条：`static/decision` 可立即纳入审计；`unit/e2e` 是施工项。

---

## 2. 事件面（22 条）

### 2.1 已发布，registry 需刷新（9 条：8 条 `already_emitted` + 1 条 `no_gap`）

| ID | 事件 | Python 生产点 | Go 当前点 | 动作 |
|---|---|---|---|---|
| EVT-001 | `context_compaction_started` | `compaction.py:387` | `chat_context_compacted.go:51` | 核对 payload 三键；重生成 registry |
| EVT-002 | `credential_provider_connected` | `routes_credentials.py:75` | `credential_events.go:31` | 核对 provider null 语义 |
| EVT-003 | `credential_provider_disconnected` | `routes_credentials.py:75` | `credential_events.go:28` | 核对 trigger 值 |
| EVT-005 | `crm_changed` | `routes_events.py:523` | `routes_events.go:161` | 核对 entities 排序/去重 |
| EVT-006 | `session_snapshot` | `routes_events.py:375` | `chat_routes.go:314` | 核对 SSE 首帧位置与字段 |
| EVT-008 | `tool_catalog_refreshed` | `routes_credentials.py:88`、`sentinel_tool.py:462` | `credential_events.go:50`、`sentinel_setup_tool.go:123` | 核对两个 trigger 值 |
| EVT-010 | `trigger_available` | `session_manager.py:1899` | `chat_routes.go:507` | 核对 next_fire_at/fire_count |
| EVT-011 | `trigger_removed` | `session_manager.py:1897` | `trigger_runtime.go:265` | 核对 payload 同形 |
| EVT-021 | `payment_required` | `event_bus.py:1000` | `emit.go:107`；前端 `ChatPanel.tsx:2227` 等三处 | 核对前端消费；registry 改 true |

> EVT-021 原本记为“前端缺 handler”，复核后发现 `PaymentRequiredCard` 与三处 `case "payment_required"` 已存在，归入 `no_gap`。

验收：`coverage-registry` 重生成后 `go_emitter=true`；对应 `go test` 断言 payload 键集合与值口径。

### 2.2 真实缺口（4 条，P0 施工项）

| ID | 事件 | Python 生产点 | Go 现状 | 触发场景 | payload |
|---|---|---|---|---|---|
| **EVT-004** | `credentials_required` | `queen_lifecycle_tools.py:1465` | 仅 SSE 允许名单 `chat_routes.go:415` | `run_worker` 凭据预检失败 | `credential_errors_to_json` + `agent_path` |
| **EVT-007** | `skill_install_requested` | `queen_lifecycle_tools.py:2396` | 仅允许名单 `chat_routes.go:417` | `write_skill` scope=global | `{request_id,name}` |
| **EVT-009** | `tools_config_changed` | `routes_queen_tools.py:593`、`routes_colony_tools.py:318` | 仅常量 | PATCH/DELETE queen/colony tools | `{scope,scope_id,action}` |
| **EVT-012** | `worker_colony_loaded` | `session_manager.py:1857` | 仅允许名单 `chat_routes.go:412` | colony 绑定/加载 | `{colony_id,agent_path,goal,node_count}` |

验收模板（以 EVT-004 为例）：

1. 用真实 `ChatRuntime` 或可注入的凭据预检失败，触发 `run_worker`。
2. 订阅 session bus，断言收到 `credentials_required`。
3. 断言 `data` 的键集合与 Python `credential_errors_to_json(e) + agent_path` 一致。
4. 断言 SSE 客户端能收到该事件（允许名单不是发布点）。

### 2.3 图时代，登记 out_of_scope（3 条）

| ID | 事件 | Python 生产点 | 处置 |
|---|---|---|---|
| EVT-013 | `execution_resurrected` | `execution_manager.py:772` | C12 图宿主 out_of_scope；registry 标 out_of_scope |
| EVT-014 | `stream_started` | `execution_manager.py:300` | 同上 |
| EVT-015 | `stream_stopped` | `execution_manager.py:445` | 同上 |

### 2.4 两侧都只有常量，不是 Go 缺口（5 条）

| ID | 事件 | Python 事实 | 处置 |
|---|---|---|---|
| EVT-016 | `goal_achieved` | 仅 `event_bus.py:125` 常量；非测试代码无生产点 | 标 dead constant，移出缺口 |
| EVT-017 | `state_conflict` | 仅常量 | 同上 |
| EVT-018 | `task_list_reattach_mismatch` | 仅常量；全仓无生产点 | 同上 |
| EVT-019 | `task_list_reset` | 仅 SSE replay 允许名单，无发布点 | 标 replay-only |
| EVT-020 | `missed_triggers` | `triggers.py:9` 文档称会发，实际无发布点 | 先确认是否上游漏实现 |

> EVT-020 需要单独决策：如果 Python 本应发布而没发布，这是上游 bug；Go 不应先补一个 Python 没有的行为。

### 2.5 后端已发、前端缺 handler（1 条）

| ID | 事件 | Go 发布点 | 缺什么 | 动作 |
|---|---|---|---|---|
| EVT-022 | `tool_call_replay_detected` | `eventbus/emit.go:485` | 前端 handler（全仓无引用） | 新增 UI 提示或登记为无 UI 需求 |

---

## 3. env 解析（6 条）

每条都给出输入矩阵；完整矩阵在 JSON 的 `matrix` 字段。执行方式：在对应 Go 包加表驱动测试，Python 侧用同一张表跑参考表达式。

### ENV-001 `HIVE_BRIDGE_PORT`

- Python：`int(os.environ.get(..., "14829"))`（worker 路径）；`app.py` 三处默认 **9229**；非法值抛 `ValueError`。
- Go：`TrimSpace + Atoi`；`browser_profile.go` 对 `<=0` 或 `>=65535` 回默认；`queen_lifecycle_workers.go` 接受任意 `Atoi` 结果。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| unset | 14829 / 9229（按消费者） | 14829 | Python 内部不一致，先定参考 |
| `" 14829"` | 14829 | 14829 | 一致 |
| `"abc"` | ValueError | 默认 | 差异 |
| `"0"` | 0 | browser 默认 / queen 接受 0 | 差异 + Go 内部不一致 |
| `"-1"` | -1 | browser 默认 / queen 接受 | 差异 |
| `"70000"` | 70000 | browser 默认 / queen 接受 | 差异 |

**先决条件**：确定 worker 路径与 app 路径哪个是参考；否则无法定义“正确”。

### ENV-002 `HIVE_DESKTOP_MODE`

- Python：`config.py:21` 模块级 `bool(env)`，任意非空为真（`"0"` 也真）；`key_storage.py:254` 另用 `== "1"`。
- Go：`credentials/keys.go:174` 仅 `== "1"`。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| unset | False | false | 一致 |
| `"1"` | True / gate true | true | 一致 |
| `"0"` | True（config 常量）/ gate false | false | 取决于 config 常量消费方 |
| `"true"` | True / gate false | false | 同上 |
| `""` | False | false | 一致 |

**先决条件**：列全 Python `DESKTOP_MODE` 常量的消费点，再决定是否实现 truthiness。

### ENV-003 `HIVE_MAX_ITER`

- Python：`raw.isdigit() ? int(raw) : 999999`（`queen_orchestrator.py:1618`）。
- Go：`TrimSpace + Atoi`，必须 `>0`，否则回配置默认。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| unset | 999999 | 配置默认（queen 999999） | 一致 |
| `"3"` | 3 | 3 | 一致 |
| `" 3"` | 999999 | 3 | 差异 |
| `"+3"` | 999999 | 3 | 差异 |
| `"0"` | 0 | 默认 | 差异 |
| `"-1"` | 999999 | 默认 | 值一致（原因不同） |
| `"abc"` | 999999 | 默认 | 一致 |
| 超 int64 | 大整数 | 溢出→默认 | 差异 |

### ENV-004 `HIVE_SPLIT_WORKER_EVENTS`

- Python：`.lower() in ("1","true","yes")`，**不 trim**。
- Go：`TrimSpace + lower`。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| `" true "` | false | true | **差异（唯一差异）** |
| 其余 | 一致 | 一致 | — |

最小改动：Go 去掉 `TrimSpace`，或登记 trim 为扩展。

### ENV-005 `HIVE_STORAGE_PATH`

- Python：`os.environ.get` 原值 + truthiness，不 trim。
- Go：`attach_file.go` 用原值；`browser_cli_artifacts.go` 用 `TrimSpace`。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| `" "` | 候选 `Path(" ")` | attach 候选；CLI 忽略 | 差异 + Go 内部不一致 |
| `""` / unset | 无候选 | 无候选 | 一致 |
| 正常路径 | 一致 | 一致 | — |

### ENV-006 `HIVE_PAST_RECALL_TIMEOUT`

- Python：`float(getenv(default "3"))`；非法值 **import 期抛错**。
- Go：非法/`<=0` 回 3s。

| 输入 | Python | Go | 判定 |
|---|---|---|---|
| unset | 3.0 | 3s | 一致 |
| `"0"` | 0.0 | 3s | 差异 |
| `"-1"` | -1.0 | 3s | 差异 |
| `"abc"` / `""` | ValueError（进程失败） | 3s | 差异 |
| `" 2 "` | 2.0 | 2s | 一致 |

**待拍板**：Python 的 import 期崩溃是否算可观察契约。若算，Go 需要 fail-fast；若不算，登记 fallback 为有意差异。

---

## 4. configuration（6 条）

| ID | 键 | 分类 | 事实 | 验收 |
|---|---|---|---|---|
| CFG-001 | `mcp.enabled` | Go 扩展 | Python 无读取点；Go 默认 true，gate 整个 MCP | 默认值不改变裸名路径 |
| CFG-002 | `mcp.namespace` | Go 扩展 | 默认空=裸名；非空前缀 | 空值路径与 Python 裸名逐字一致 |
| CFG-003 | `mcp.timeout_seconds` | Go 扩展 | env > file > 240s | `TestMCPCallResultTimeoutPrecedence` |
| CFG-004 | `mcp.servers` | Go 扩展 | list 或 map；同名覆盖；`enabled:false` 移除 | 两种形状 + 覆盖 + 移除 |
| **CFG-005** | `channels.<name>.enabled` | **go_partial（自动发现已实现）** | Python 按已安装 entry point 名自动发现；Go 在无 `command`/`entry_point` 时按 section 名惰性发现同名 entry point（bridge `--list`，按 interpreter/python_path/env 缓存），显式 `entry_point` 优先 | 同名自动绑定、显式优先、纯 command 不发现、发现错误逐通道不缓存 |
| CFG-006 | `created_at` | 无缺口 | 安装器写、两侧运行时不读；Go 写配置时保留 | 已有 `TestConfigWritesPreserveChannelsAndCreatedAt` |

### CFG-005：自动发现已实现，残余差异已登记

| 输入 | Python | Go |
|---|---|---|
| `enabled=true`，装了同名 entry point，无 command/entry_point | running | running（bridge 自动绑定同名 entry point） |
| `enabled=true` + `entry_point=name` | running（字段被忽略，按 name 发现） | running（显式 `entry_point` 优先） |
| `enabled=true` + `command` | running（忽略 command） | running（stdio；Go 扩展） |
| 未安装同名 entry point，`enabled=true` | 不出现在列表 | failed（loud failure；已登记扩展） |
| 已安装但无配置 section | off | 不出现（configured-only states；已登记扩展） |

决策：已实现“按 section 名隐式发现 entry point”（lane/channels）；进程边界（JSON 往返、`subscribe`/`set_title` 拒绝记日志）、loud failure 与 configured-only states 作为已登记扩展保留，详见 `contracts/config-support-ledger.json`。

---

## 5. 怎么执行

### 5.1 现在就能跑的静态门禁

```bash
uv run --no-project python3 go_hive/scripts/check_p0_cases.py --scan-events --strict
```

输出示例：

```
check_p0_cases: OK — 34 cases (config=6, env=6, events=22);
already_emitted=8, frontend_gap=2, go_only_extension=4, go_partial=1,
no_gap=6, out_of_scope=3, parse_differs=6, port_required=4
```

它做三件事：

1. 校验 34 条用例的必填字段与枚举；
2. 解析 `file:line` 锚点，确认文件存在、行号在范围内；
3. `--scan-events` 重扫当前 Go/Python 源码，发现“标记为已发布但找不到 emitter”或“标记为缺口但 emitter 已存在”的漂移。

建议加入 CI（`make ci` 或独立 job）；是否改 `Makefile` 需要单独确认。

### 5.2 事件施工顺序

1. 重生成 `coverage-registry.json`（先消掉 8 条假缺口）。
2. 补 EVT-004、EVT-007、EVT-009、EVT-012 的发布点与单测。
3. 把 EVT-013–015 标 `out_of_scope`。
4. 把 EVT-016–020 标 `dead_constant` / `replay_only`，并从矩阵缺口计数中移除。
5. EVT-022 补前端 handler 或登记；EVT-021 只刷新 registry。
6. `check_p0_cases.py --scan-events --strict` 应为 0 警告。

### 5.3 env 施工顺序

1. 先定参考语义（ENV-001 的 14829/9229、ENV-002 的 truthiness、ENV-006 的 fail-fast）。
2. 每个变量加一张表驱动测试，直接复用本清单的 `matrix`。
3. Python 侧用同一张表跑参考表达式，输出 JSON；与 Go 输出做 diff。
4. 差异要么修实现，要么进 `contracts/invariants.json` 的 `exceptions`。

### 5.4 config 施工顺序

1. CFG-001–004 作为 Go 扩展保留，补“默认值不改裸名路径”的回归。
2. CFG-005 按 section 名隐式发现已实现；剩余进程边界/loud failure/configured-only states 保持登记扩展。
3. CFG-006 从 `unread` 失败计数中移除，改标 `write_only`。

---

## 6. 需要拍板的 5 件事

| # | 决策 | 影响 |
|---|---|---|
| D1 | `HIVE_BRIDGE_PORT` 以 14829 还是 9229 为参考 | ENV-001 全部用例 |
| D2 | `HIVE_DESKTOP_MODE` 是否复刻 Python truthiness | ENV-002 |
| D3 | `HIVE_PAST_RECALL_TIMEOUT` 非法值：fail-fast 还是 fallback | ENV-006 |
| D4 | `channels.<name>.enabled` 隐式 entry point 发现 | 已实现（lane/channels）；残余进程边界差异登记为扩展 |
| D5 | `missed_triggers` 是否算上游漏实现 | EVT-020 |

未拍板前，对应用例保持 `decision`，不得写成 PASS。
