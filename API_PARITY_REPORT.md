# Go hive vs Python hive — API 行为对比报告

- 生成时间：2026-12-01T23:40:17+08:00
- 仓库：`/Users/mac/hive`
- 分支 / 提交：`main` / `c85d2fee5`
- Python hive：`hive 1.0.15`，端口 `64902`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-53953/python-home`
- Go hive：`hive 1.0.27-go.1`，端口 `64903`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-53953/go-home`
- LLM：provider=`openai` model=`deepseek-flash-1017` api_base=`https://token.tokenbroad.com/v1` key_env=`BROADTOKEN_API_KEY`
- 启动耗时：Python 3.81s / Go 0.26s
- 阶段耗时：静态端点 0.16s → 创建会话 0.69s → 对话流程 30.01s → 会话端点 0.02s → 重启场景 12.14s
- 进程存活：Python 正常 / Go 正常

**端点对比：17/18 PASS，1 FAIL。**
**流程对比：FAIL**（4/5 项通过）

> 对比规则：状态码必须相同；JSON 键集合与类型（递归，数组取前 3 个元素）必须相同；
> 动态值（id、时间戳、端口等）不参与比较。`额外字段` 记入差异但仍判 FAIL，
> 因为本报告服务于后续修复，需要看到完整缺口。

## 结论

- 端点契约 17/18 通过；1 条 FAIL，逐条见下方端点明细。

## 汇总

| # | 端点 | 方法 | 状态码 (Py/Go) | 结果 | 差异数 |
|---|------|------|----------------|------|--------|
| 1 | `/api/health` | GET | 200/200 | **PASS** | 0 |
| 2 | `/api/config/llm` | GET | 200/200 | **PASS** | 0 |
| 3 | `/api/credentials` | GET | 200/200 | **PASS** | 0 |
| 4 | `/api/credentials/specs` | GET | 200/200 | **PASS** | 0 |
| 5 | `/api/queen/profiles` | GET | 200/200 | **PASS** | 0 |
| 6 | `/api/models` | GET | 200/200 | **PASS** | 0 |
| 7 | `/api/models/overview` | GET | 200/200 | **PASS** | 0 |
| 8 | `/api/org-chart` | GET | 200/200 | **PASS** | 0 |
| 9 | `/api/skills` | GET | 200/200 | **PASS** | 0 |
| 10 | `/api/mcp/servers` | GET | 200/200 | **PASS** | 0 |
| 11 | `/api/sessions` | POST | 201/201 | **PASS** | 0 |
| 12 | `/api/sessions` | GET | 200/200 | **PASS** | 0 |
| 13 | `/api/sessions/{id}` | GET | 200/200 | **PASS** | 0 |
| 14 | `/api/sessions/{id}/events` | GET | 200/200 | **PASS** | 0 |
| 15 | `/api/sessions/{id}/events/history` | GET | 200/200 | **PASS** | 0 |
| 16 | `/api/sessions/{id}/snapshot` | GET | 200/200 | **PASS** | 0 |
| 17 | `/api/sessions/{id}/stats` | GET | 200/200 | **FAIL** | 29 |
| 18 | `/api/sessions/{id}/tasks` | GET | 404/404 | **PASS** | 0 |

## 端点明细

### 1. GET `/api/health` — PASS

- 状态码：Python `200` / Go `200`
- ✓ status == 'ok' — python='ok' go='ok'

### 2. GET `/api/config/llm` — PASS

- 状态码：Python `200` / Go `200`
- ✓ provider 相同 — python='openai' go='openai'
- ✓ model 相同 — python='deepseek-flash-1017' go='deepseek-flash-1017'
- ✓ has_api_key 两边都为 true — python=True go=True

### 3. GET `/api/credentials` — PASS

- 状态码：Python `200` / Go `200`
- ✓ credentials 是数组
- ✓ credential 数量相同 — python=0 go=0

### 4. GET `/api/credentials/specs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ specs 数量相同 — python=115 go=115
- ✓ credential_id 集合相同 — python 独有 0 个

### 5. GET `/api/queen/profiles` — PASS

- 状态码：Python `200` / Go `200`
- ✓ queen 数量相同 — python=13 go=13
- ✓ queen id 集合相同

### 6. GET `/api/models` — PASS

- 状态码：Python `200` / Go `200`
- 备注：两边都没有 /api/models，真实端点名为 /api/models/overview
- ✓ 两边都未实现 /api/models — python=200 go=200

### 7. GET `/api/models/overview` — PASS

- 状态码：Python `200` / Go `200`
- ✓ llm 槽位 provider/model 相同 — python={'source': 'catalog', 'provider': 'openai', 'model': 'deepseek-flash-1017', 'endpoint': None, 'subscription': None, 'api_base': 'https://token.tokenbroad.com/v1', 'max_context_tokens': None, 'has_extra_body': False} go={'api_base': 'https://token.tokenbroad.com/v1', 'endpoint': None, 'has_extra_body': False, 'max_context_tokens': None, 'model': 'deepseek-flash-1017', 'provider': 'openai', 'source': 'catalog', 'subscription': None}

### 8. GET `/api/org-chart` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 两边都未实现 /api/org-chart — python=200 go=200

### 9. GET `/api/skills` — PASS

- 状态码：Python `200` / Go `200`
- ✓ skill 数量相同 — python=195 go=195
- ✓ skill 名称集合相同 — python 独有 ｜go 独有 

### 10. GET `/api/mcp/servers` — PASS

- 状态码：Python `200` / Go `200`
- ✓ server 名称集合相同 — python=5 go=5

### 11. POST `/api/sessions` — PASS

- 状态码：Python `201` / Go `201`
- ✓ 两边都创建成功 (201) — python=201 go=201
- ✓ 响应都带 session_id — python='session_20261201_233934_f0ef5945' go='session_20261201_233934_75f90474'
- ✓ queen 身份已绑定 (queen_id 非空) — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'

### 12. GET `/api/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 两边列表都包含刚建的会话 — python=1 go=1

### 13. GET `/api/sessions/{id}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ session_id 回显正确 — python='session_20261201_233934_f0ef5945' go='session_20261201_233934_75f90474'
- ✓ queen_phase 相同 — python='independent' go='independent'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'

### 14. GET `/api/sessions/{id}/events` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 都返回 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 15. GET `/api/sessions/{id}/events/history` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 历史事件非空（turn 之后） — python total=19 go total=24
- ✓ events 都是数组

### 16. GET `/api/sessions/{id}/snapshot` — PASS

- 状态码：Python `200` / Go `200`
- ✓ activity 相同 — python='awaiting_user' go='awaiting_user'
- ✓ awaiting_input 相同 — python=True go=True

### 17. GET `/api/sessions/{id}/stats` — FAIL

- 状态码：Python `200` / Go `200`
- 仅 Python 有的字段（28）：`active_workers (number)`, `adaptive_tool_budget (object)`, `adaptive_tool_budget.enabled (bool)`, `adaptive_tool_budget.nominal (null)`, `adaptive_tool_budget.samples (number)`, `colony_id (string)`, `event_bus (object)`, `event_bus.events_by_type (object)`, `event_bus.events_by_type.client_input_committed (number)`, `event_bus.events_by_type.client_input_received (number)`, `event_bus.events_by_type.client_input_requested (number)`, `event_bus.events_by_type.client_output_delta (number)` … 共 28 个
- ✗ stats 都非空 — python keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers'] go keys=[]

<details><summary>响应摘要</summary>

Python：`{"active_workers": 0, "adaptive_tool_budget": {"enabled": true, "nominal": null, "samples": 0}, "colony_id": "session_20261201_233934_f0ef5945", "event_bus": {"events_by_type": {"client_input_committed": 1, "client_input…`

Go：`{}`

</details>

### 18. GET `/api/sessions/{id}/tasks` — PASS

- 状态码：Python `404` / Go `404`
- 备注：状态码 Python 404 / Go 404（该会话尚无任务列表，两边同为 404，属预期一致）
- ✓ tasks 都是数组

## 流程对比（创建会话 → /chat → 落盘 → SSE）

- 提示词：`Reply with exactly: PARITY_OK`
- POST `/api/sessions/{id}/chat`：Python `200` / Go `200`
- assistant 落盘 part 数：Python 2 / Go 2
- 回复文本：Python `PARITY_OK` / Go `PARITY_OK`
- assistant part 字段：Python `['content', 'reasoning_content', 'role', 'seq']` / Go `['content', 'reasoning_content', 'role', 'seq']`

- ✓ chat 都返回 200 — python=200 go=200
- ✓ 两边都落盘了 assistant part — python=True go=True
- ✓ assistant 回复包含 PARITY_OK — python='PARITY_OK' go='PARITY_OK'
- ✗ SSE 事件类型集合相同 — python=['client_input_committed', 'client_input_received', 'client_input_requested', 'client_output_delta', 'client_reasoning', 'context_usage_updated', 'llm_reasoning_delta', 'llm_turn_complete', 'loop_state_changed', 'node_loop_iteration', 'session_snapshot', 'session_title_updated'] go=['client_input_committed', 'client_input_received', 'client_input_requested', 'client_output_delta', 'context_usage_updated', 'execution_completed', 'execution_started', 'llm_turn_complete', 'loop_state_changed', 'node_loop_completed', 'node_loop_iteration', 'node_loop_started', 'session_snapshot', 'session_title_updated']
- ✓ SSE 帧都带 event: 名称（或都不带） — python event 名称 0 个，go 0 个

> 注：Python 额外落盘的 assistant part 是会话创建时的开场白；`event:` 名称差异属于线格式（Python 只发 `data:`，Go 额外带 `event:` 名），当前前端 `api/client.ts::subscribeSse` 会解析但 `onEvent` 不消费事件名，所以不影响现有 UI。

### SSE（各订阅 10 秒）

**Python 事件 type 序列（去重保序）：** `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → llm_turn_complete → client_input_committed → node_loop_iteration → context_usage_updated → session_title_updated → client_input_requested → loop_state_changed`

**Go 事件 type 序列（去重保序）：** `session_snapshot → client_input_received → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed → execution_started → node_loop_started → client_input_committed → node_loop_iteration → context_usage_updated → session_title_updated → node_loop_completed → execution_completed`

- 帧数：Python 77 / Go 43
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Python `session_snapshot → client_input_received → llm_reasoning_delta → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_committed → node_loop_iteration → context_usage_updated → llm_reasoning_delta → session_title_updated → client_reasoning → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed`
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Go `session_snapshot → client_input_received → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed → execution_started → loop_state_changed → node_loop_started → client_input_committed → node_loop_iteration → context_usage_updated → session_title_updated → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → node_loop_completed → client_input_requested → loop_state_changed → execution_completed`
- SSE `event:` 名称：Python `[]` / Go `[]`
- 仅 Python 有的事件类型：`['client_reasoning', 'llm_reasoning_delta']`
- 仅 Go 有的事件类型：`['execution_completed', 'execution_started', 'node_loop_completed', 'node_loop_started']`

## 场景对比：重启后打开已不在内存的会话

模拟前端：先用返回的 session id 打开会话页，然后重启 serve（同端口、同 HIVE_HOME），再用旧 id 订阅 `/events`；若 `/events` 非 200，就像页面那样再 POST 一次 `/api/sessions`。两种请求体各测 10 秒：`blank` = `{}`（新建一个无关会话），`resume` = `{"queen_resume_from": 旧 id}`（`pages/queen-dm.tsx` 的 `onSessionGone` 实际发的恢复请求）。

| 指标 | Python | Go |
|------|--------|----|
| 重启耗时 | 2.28s | 0.26s |
| GET `/api/sessions/{旧 id}` | 200 | 200 |
| 旧会话出现在 `/api/sessions` 列表 | False | False |
| `/events` 首次状态码 | 404 | 404 |
| `/events` 状态码集合（blank 循环） | [404] | [404] |
| blank：POST 次数 | ≥30（达上限） | ≥30（达上限） |
| blank：POST 状态码集合 | [201] | [201] |
| blank：POST 耗时 min/中位/max | 108.6/117.2/574.2ms | 37.8/46.1/61.4ms |
| blank：按中位耗时折算的创建速率 | ≈9/s | ≈22/s |
| resume：POST 次数 | 1 | 1 |
| resume：POST 后旧 id 的 `/events` | 200 | 200 |
| resume：旧 id 是否恢复可订阅 | True | True |
| resume：POST 返回的 session id 是否复用旧 id | True | True |
| resume：产生的不同 session id 数 | 1 | 1 |
| resume：POST 耗时 min/中位/max | 143.0/143.0/143.0ms | 23.0/23.0/23.0ms |

> blank 循环 POST 计数上限 30 次：达到上限的一侧记 `≥30`，真实速率看折算值。

**结论：** 两边都会自愈：POST `queen_resume_from=<旧 id>` 之后旧 id 的 `/events` 都回到 200，前端循环会停止。差别只在速率放大器：空创建（POST `{}`）两边都陷入循环：Python 30 次 / Go 30 次（10s 窗口，上限 30），中位耗时 Python 117.2ms / Go 46.1ms，约 3×。

## 磁盘证据

| 证据 | Python | Go |
|------|--------|----|
| `events.jsonl` 文件数 | 31 | 31 |
| `events.jsonl` 总行数（前 50 个文件） | 273 | 176 |
| `queens/` 下的身份目录 | `['queen_growth']` | `['queen_growth']` |
| 会话目录数 | 31 | 31 |

两侧的 `events.jsonl` 与会话树都随会话创建落盘；上表用于核对同一组文件的规模。

## 最重要的 5 个差异

1. SSE 事件序列：Go 少发 client_reasoning, llm_reasoning_delta 等 2 种事件类型
2. GET /api/sessions/{id}/stats — stats 都非空：python keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers'] go keys=[]

## 复现

```bash
uv run python go_hive/scripts/api_parity.py
```

脚本每次自行挑选空闲端口、创建临时 HIVE_HOME、拉起两侧 serve，结束后清理（`--keep` 可保留）。
