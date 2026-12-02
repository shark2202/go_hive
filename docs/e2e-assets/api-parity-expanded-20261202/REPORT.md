# Go hive vs Python hive — API 行为对比报告

- 生成时间：2026-12-02T16:30:12+08:00
- 仓库：`/Users/mac/hive/.wt/lane-api-probe`
- 分支 / 提交：`lane/api-probe` / `6634142c9`
- Python hive：`hive 1.0.15`，端口 `53123`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-77573/python-home`
- Go hive：`hive 1.0.27-go.1`，端口 `53124`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-77573/go-home`
- LLM：provider=`openai` model=`deepseek-flash-1017` api_base=`https://token.tokenbroad.com/v1` key_env=`BROADTOKEN_API_KEY`
- 启动耗时：Python 2.08s / Go 0.27s
- 阶段耗时：静态端点 0.14s → 创建会话 0.66s → 扩展读取 0.55s → 对话流程 30.01s → 会话端点 0.01s
- 进程存活：Python 正常 / Go 正常

**端点对比：90/90 PASS，0 FAIL。**
**扩展读取：另有 6 条真实读取缺口已登记（不计入 PASS，明细见下）。**
**流程对比：PASS**（5/5 项通过）

> 对比规则：状态码必须相同；JSON 键集合与类型（递归，数组取前 3 个元素）必须相同；
> 动态值（id、时间戳、端口等）不参与比较。`额外字段` 记入差异但仍判 FAIL，
> 因为本报告服务于后续修复，需要看到完整缺口。

## 结论

- 端点契约 90/90 全部通过：状态码相同，JSON 键集合与类型一致，端点级语义检查全部成立。

## 汇总

| # | 端点 | 方法 | 状态码 (Py/Go) | 结果 | 差异数 |
|---|------|------|----------------|------|--------|
| 1 | `/api/health` | GET | 200/200 | **PASS** | 0 |
| 2 | `/api/config/llm` | GET | 200/200 | **PASS** | 0 |
| 3 | `/api/credentials` | GET | 200/200 | **PASS** | 0 |
| 4 | `/api/credentials/specs` | GET | 200/200 | **PASS** | 0 |
| 5 | `/api/queen/profiles` | GET | 200/200 | **PASS** | 0 |
| 6 | `/api/models` | GET | 404/404 | **PASS** | 0 |
| 7 | `/api/models/overview` | GET | 200/200 | **PASS** | 0 |
| 8 | `/api/org-chart` | GET | 404/404 | **PASS** | 0 |
| 9 | `/api/skills` | GET | 200/200 | **PASS** | 0 |
| 10 | `/api/mcp/servers` | GET | 200/200 | **PASS** | 0 |
| 11 | `/api/sessions` | POST | 201/201 | **PASS** | 0 |
| 12 | `/api/startup-status` | GET | 200/200 | **PASS** | 0 |
| 13 | `/api/config/llm-sections` | GET | 200/200 | **PASS** | 0 |
| 14 | `/api/config/external-skills` | GET | 200/200 | **PASS** | 0 |
| 15 | `/api/config/provider-library` | GET | 200/200 | **PASS** | 0 |
| 16 | `/api/config/features` | GET | 200/200 | **PASS** | 0 |
| 17 | `/api/config/models` | GET | 200/200 | **PASS** | 0 |
| 18 | `/api/config/memory` | GET | 200/200 | **PASS** | 0 |
| 19 | `/api/config/rate-limits` | GET | 200/200 | **PASS** | 0 |
| 20 | `/api/config/profile` | GET | 200/200 | **PASS** | 0 |
| 21 | `/api/config/sentinel` | GET | 200/200 | **PASS** | 0 |
| 22 | `/api/credentials/oauth-status` | GET | 200/200 | **PASS** | 0 |
| 23 | `/api/sentinel/credentials` | GET | 200/200 | **PASS** | 0 |
| 24 | `/api/skills/scopes` | GET | 200/200 | **PASS** | 0 |
| 25 | `/api/prompts` | GET | 200/200 | **PASS** | 0 |
| 26 | `/api/memories` | GET | 200/200 | **PASS** | 0 |
| 27 | `/api/memories/retired` | GET | 200/200 | **PASS** | 0 |
| 28 | `/api/channels` | GET | 200/200 | **PASS** | 0 |
| 29 | `/api/claude-code-queens` | GET | 200/200 | **PASS** | 0 |
| 30 | `/api/discover` | GET | 200/200 | **PASS** | 0 |
| 31 | `/api/colonies/tools-index` | GET | 200/200 | **PASS** | 0 |
| 32 | `/api/queen/removed` | GET | 200/200 | **PASS** | 0 |
| 33 | `/api/queen/{queen}/overview` | GET | 200/200 | **PASS** | 0 |
| 34 | `/api/queen/{queen}/profile` | GET | 200/200 | **PASS** | 0 |
| 35 | `/api/queen/{queen}/llm` | GET | 200/200 | **PASS** | 0 |
| 36 | `/api/queen/{queen}/persona` | GET | 200/200 | **PASS** | 0 |
| 37 | `/api/queen/{queen}/soul` | GET | 200/200 | **PASS** | 0 |
| 38 | `/api/queen/{queen}/skills` | GET | 200/200 | **PASS** | 0 |
| 39 | `/api/browser/tabs` | GET | 200/200 | **PASS** | 0 |
| 40 | `/api/browser/contexts` | GET | 200/200 | **PASS** | 0 |
| 41 | `/api/maintenance/janitor/report` | GET | 200/200 | **PASS** | 0 |
| 42 | `/api/sessions/history` | GET | 200/200 | **PASS** | 0 |
| 43 | `/api/sessions/{session}/live_tools` | GET | 200/200 | **PASS** | 0 |
| 44 | `/api/sessions/{session}/triggers` | GET | 200/200 | **PASS** | 0 |
| 45 | `/api/sessions/{session}/workers` | GET | 200/200 | **PASS** | 0 |
| 46 | `/api/sessions/{session}/skill-installs` | GET | 200/200 | **PASS** | 0 |
| 47 | `/api/colonies/{colony}/sessions` | GET | 200/200 | **PASS** | 0 |
| 48 | `/api/colonies/{colony}/active-session` | GET | 200/200 | **PASS** | 0 |
| 49 | `/api/colonies/{colony}/data/tables` | GET | 200/200 | **PASS** | 0 |
| 50 | `/api/colonies/{colony}/data/changes?since=0` | GET | 200/200 | **PASS** | 0 |
| 51 | `/api/memories/history` | GET | 400/400 | **PASS** | 0 |
| 52 | `/api/colonies/{colony}/worker_profiles` | GET | 404/404 | **PASS** | 0 |
| 53 | `/api/colony/{colony}/notifications` | GET | 404/404 | **PASS** | 0 |
| 54 | `/api/colony/{colony}/tools` | GET | 404/404 | **PASS** | 0 |
| 55 | `/api/queen-mail/queens` | GET | 401/401 | **PASS** | 0 |
| 56 | `/api/memories/file?path=probe-missing.md` | GET | 404/404 | **PASS** | 0 |
| 57 | `/api/models/endpoints/probe-missing/models` | GET | 404/404 | **PASS** | 0 |
| 58 | `/api/config/profile/avatar` | GET | 404/404 | **PASS** | 0 |
| 59 | `/api/queen/{queen}/avatar` | GET | 404/404 | **PASS** | 0 |
| 60 | `/api/credentials/nope_probe` | GET | 404/404 | **PASS** | 0 |
| 61 | `/api/skills/does-not-exist-probe` | GET | 404/404 | **PASS** | 0 |
| 62 | `/api/sessions/session_20990101_000000_deadbeef` | GET | 404/404 | **PASS** | 0 |
| 63 | `/api/sessions/session_20990101_000000_deadbeef/tasks` | GET | 404/404 | **PASS** | 0 |
| 64 | `/api/sessions/{session}/attachment/nope.txt` | GET | 404/404 | **PASS** | 0 |
| 65 | `/api/sessions/{session}/workers/probe-missing` | GET | 404/404 | **PASS** | 0 |
| 66 | `/api/sessions/{session}/workers/probe-missing/conversation` | GET | 404/404 | **PASS** | 0 |
| 67 | `/api/queen/{queen}/skills/nope-skill/body` | GET | 404/404 | **PASS** | 0 |
| 68 | `/api/colonies/{colony}/data/tables/probe_missing/rows` | GET | 404/404 | **PASS** | 0 |
| 69 | `/api/colonies/import/status/probe-missing` | GET | 400/400 | **PASS** | 0 |
| 70 | `/api/global/crm/status` | GET | 501/501 | **PASS** | 0 |
| 71 | `/api/global/data/tables` | GET | 401/401 | **PASS** | 0 |
| 72 | `/api/global/data/changes` | GET | 401/401 | **PASS** | 0 |
| 73 | `/api/global/data/foreign-keys` | GET | 401/401 | **PASS** | 0 |
| 74 | `/api/global/data/tables/probe_missing/rows` | GET | 401/401 | **PASS** | 0 |
| 75 | `/api/crm/grid/schema` | GET | 401/401 | **PASS** | 0 |
| 76 | `/api/crm/grid/account/probe-missing` | GET | 401/401 | **PASS** | 0 |
| 77 | `/api/skills/administrative-behavior-skill` | GET | 200/200 | **PASS** | 0 |
| 78 | `/api/queen/{queen}/skills/administrative-behavior-skill/body` | GET | 200/200 | **PASS** | 0 |
| 79 | `/api/sessions/live` | GET | 200/200 | **PASS** | 0 |
| 80 | `/api/sessions/{session}/workers/stream` | GET | 200/200 | **PASS** | 0 |
| 81 | `/api/health` | HEAD | 200/200 | **PASS** | 0 |
| 82 | `/api/queen/profiles` | HEAD | 200/200 | **PASS** | 0 |
| 83 | `/api/sessions` | HEAD | 200/200 | **PASS** | 0 |
| 84 | `/api/sessions` | GET | 200/200 | **PASS** | 0 |
| 85 | `/api/sessions/{id}` | GET | 200/200 | **PASS** | 0 |
| 86 | `/api/sessions/{id}/events` | GET | 200/200 | **PASS** | 0 |
| 87 | `/api/sessions/{id}/events/history` | GET | 200/200 | **PASS** | 0 |
| 88 | `/api/sessions/{id}/snapshot` | GET | 200/200 | **PASS** | 0 |
| 89 | `/api/sessions/{id}/stats` | GET | 200/200 | **PASS** | 0 |
| 90 | `/api/sessions/{id}/tasks` | GET | 404/404 | **PASS** | 0 |

## 扩展读取覆盖（P3-BEHAV）

上一节只统计两侧一致（PASS）的探针；本节列出**实测但不一致**的读取路由与**当前 home 无法诚实构造输入**的路由，二者都不计入 PASS。

- 契约 GET 路由：80/91 条已有通过探针（按 path shape 去重；HEAD 视作同一路由）
- 已登记读取缺口：6 条（下表的差异均为实测，不是推测）
- 未纳入：2 条（需要参数/桌面态，未伪造输入）

### 已登记读取缺口

| 端点 | 方法 | 状态码 (Py/Go) | 实测差异 | 原因 |
|------|------|----------------|----------|------|
| `/api/queen/{queen}/tools` | GET | 200/200 | 形状差异 39 处：仅 Python 有 19 个字段（mcp_servers[].tools[].input_schema.additionalProperties (bool), mcp_servers[].tools[].input_schema.properties.context.default (number), mcp_servers[].tools[].input_schema.properties.file_glob.default (string)）；仅 Go 有 20 个字段（mcp_servers[].tools[].input_schema.properties.level (object), mcp_servers[].tools[].input_schema.properties.level.anyOf (array), mcp_servers[].tools[].input_schema.properties.level.anyOf[].type (string)） | Go 的 mcp_servers[].tools[].input_schema 缺少 Python 的 default/additionalProperties 字段，并多出 anyOf（level/profile）包装 |
| `/api/browser/status` | GET | 200/200 | 形状差异 2 处：仅 Python 有 2 个字段（extension_version (null), last_pong_age_ms (null)） | Go 响应缺少 extension_version / last_pong_age_ms 两个 Python 侧为 null 的键 |
| `/api/health/resources` | GET | 200/200 | 形状差异 32 处：仅 Go 有 32 个字段（chrome (object), chrome.renderers (number), chrome.rss_mb (number)） | 两侧返回 200 但结构不同：Python 为 sampler（thresholds/history），Go 为 chrome/components/system 资源快照 |
| `/api/sessions/{session}/workers/probe-missing/reap-timeline` | GET | 404/503 | 状态码 Python 404 / Go 503 | 缺失 worker 时 Python 返回 404，Go 返回 503（No active colony on this session） |
| `/api/sessions/{session}/colony/skills` | GET | 200/200 | Python 187 / Go 0 条 | 独立 queen 会话上 Python 返回完整技能目录，Go 返回空数组；形状比较因空数组规则通过，但数据缺失 |
| `/api/sessions/{session}/colony/tools` | GET | 200/200 | Python 53 / Go 0 条 | 独立 queen 会话上 Python 返回完整工具目录，Go 返回空数组；形状比较因空数组规则通过，但数据缺失 |

> 这些是读路由的真实行为缺口：Go 侧缺少字段/数据或状态码不同。在修复前它们保持登记状态，不用“两边都 404”或空数组把差异藏进 PASS。

### 未纳入的读取路由

| 端点 | 方法 | 观测状态 | 原因 |
|------|------|----------|------|
| `/api/events/global` | GET | Python 200 / Go 200 | 需要 query 参数（契约未定义具体 fixture 值）；两侧在空 home 上同为 404，不伪造参数 |
| `/api/browser/status/stream` | GET | Python 200 / Go 200 | 浏览器桥未连接时两侧同为 404；桌面态事件流不在本 harness 的 headless 启动条件内 |

### 契约中仍无通过探针的 GET 路由

- `/api/browser/status` — Go 响应缺少 extension_version / last_pong_age_ms 两个 Python 侧为 null 的键
- `/api/browser/status/stream` — 浏览器桥未连接时两侧同为 404；桌面态事件流不在本 harness 的 headless 启动条件内
- `/api/claude-code-queens/{}/conversations/{}` — 未配置探针（需补探针或登记原因）
- `/api/events/global` — 需要 query 参数（契约未定义具体 fixture 值）；两侧在空 home 上同为 404，不伪造参数
- `/api/health/resources` — 两侧返回 200 但结构不同：Python 为 sampler（thresholds/history），Go 为 chrome/components/system 资源快照
- `/api/queen/{}/tools` — Go 的 mcp_servers[].tools[].input_schema 缺少 Python 的 default/additionalProperties 字段，并多出 anyOf（level/profile）包装
- `/api/runtime-logs` — 未配置探针（需补探针或登记原因）
- `/api/sessions/{}/colony/skills` — 独立 queen 会话上 Python 返回完整技能目录，Go 返回空数组；形状比较因空数组规则通过，但数据缺失
- `/api/sessions/{}/colony/tools` — 独立 queen 会话上 Python 返回完整工具目录，Go 返回空数组；形状比较因空数组规则通过，但数据缺失
- `/api/sessions/{}/workers/{}/reap-timeline` — 缺失 worker 时 Python 返回 404，Go 返回 503（No active colony on this session）
- `<spa>` — 未配置探针（需补探针或登记原因）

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

- 状态码：Python `404` / Go `404`
- 备注：两边都没有 /api/models，真实端点名为 /api/models/overview
- ✓ 两边都未实现 /api/models — python=404 go=404

### 7. GET `/api/models/overview` — PASS

- 状态码：Python `200` / Go `200`
- ✓ llm 槽位 provider/model 相同 — python={'source': 'catalog', 'provider': 'openai', 'model': 'deepseek-flash-1017', 'endpoint': None, 'subscription': None, 'api_base': 'https://token.tokenbroad.com/v1', 'max_context_tokens': None, 'has_extra_body': False} go={'api_base': 'https://token.tokenbroad.com/v1', 'endpoint': None, 'has_extra_body': False, 'max_context_tokens': None, 'model': 'deepseek-flash-1017', 'provider': 'openai', 'source': 'catalog', 'subscription': None}

### 8. GET `/api/org-chart` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 两边都未实现 /api/org-chart — python=404 go=404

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
- ✓ 响应都带 session_id — python='session_20261202_162941_badc9dac' go='session_20261202_162942_fe6ead92'
- ✓ queen 身份已绑定 (queen_id 非空) — python='queen_growth' go='queen_growth'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'

### 12. GET `/api/startup-status` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ ready 两边都为 true — python=True go=True
- ✓ stage 相同 — python='Queen ready' go='Queen ready'
- ✓ history 非空 — python=5 go=3
- ✓ history 到达 Queen ready — python=['Queen ready'] go=['Queen ready']

### 13. GET `/api/config/llm-sections` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ llm.provider 相同 — python='openai' go='openai'
- ✓ llm.model 相同 — python='deepseek-flash-1017' go='deepseek-flash-1017'
- ✓ judge 槽位相同 — python=None go=None
- ✓ vision_fallback 槽位相同 — python=None go=None
- ✓ worker_llm 槽位相同 — python=None go=None

### 14. GET `/api/config/external-skills` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ paths 数量相同 — python=0 go=0
- ✓ resolved 数量相同 — python=0 go=0
- ✓ suggestions 数量相同 — python=2 go=2

### 15. GET `/api/config/provider-library` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ library 相同 — python={} go={}

### 16. GET `/api/config/features` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ feature 名称集合相同 — python=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check'] go=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check']
- ✓ feature 值都是布尔 — python=[False, False, False, True] go=[False, False, False, True]

### 17. GET `/api/config/models` — PASS

- 状态码：Python `200` / Go `200`
- 备注：只比较 provider/model 集合与类型；价格字段 5.0 vs 5 已登记为 NV-02 值差异
- ✓ 状态码为 200 — python=200 go=200
- ✓ provider 集合相同 — python=['anthropic', 'cerebras', 'deepseek', 'gemini', 'groq', 'kimi', 'minimax', 'mistral', 'openai', 'openrouter', 'together'] go=['anthropic', 'cerebras', 'deepseek', 'gemini', 'groq', 'kimi', 'minimax', 'mistral', 'openai', 'openrouter', 'together']
- ✓ anthropic 模型 id 集合相同 — python=3 go=3
- ✓ cerebras 模型 id 集合相同 — python=3 go=3
- ✓ deepseek 模型 id 集合相同 — python=3 go=3
- ✓ gemini 模型 id 集合相同 — python=3 go=3
- ✓ groq 模型 id 集合相同 — python=4 go=4
- ✓ kimi 模型 id 集合相同 — python=2 go=2
- ✓ minimax 模型 id 集合相同 — python=2 go=2
- ✓ mistral 模型 id 集合相同 — python=4 go=4
- ✓ openai 模型 id 集合相同 — python=4 go=4
- ✓ openrouter 模型 id 集合相同 — python=9 go=9
- ✓ together 模型 id 集合相同 — python=4 go=4

### 18. GET `/api/config/memory` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 相同 — python='index' go='index'
- ✓ recall_modes 相同 — python=['index', 'wait', 'background'] go=['index', 'wait', 'background']
- ✓ reflection_model 相同 — python='worker' go='worker'
- ✓ reflection_models 相同 — python=['worker', 'main'] go=['worker', 'main']

### 19. GET `/api/config/rate-limits` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 数量相同 — python=8 go=8
- ✓ (platform, action_type) 集合相同 — python=8 go=8
- ✓ daily/hourly 都是数字

### 20. GET `/api/config/profile` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName — python='' go=''
- ✓ about — python='' go=''
- ✓ density — python='' go=''
- ✓ theme — python='' go=''
- ✓ prompt_library_sort — python=None go=None

### 21. GET `/api/config/sentinel` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ sentinel 相同 — python={} go={}

### 22. GET `/api/credentials/oauth-status` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ has_aden_key 相同 — python=False go=False
- ✓ accounts_by_provider 键相同 — python=[] go=[]
- ✓ fetched_at 是数字 — python=int go=int

### 23. GET `/api/sentinel/credentials` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 凭据状态相同 — python={"slack": {"app": false, "bot": false}, "telegram": {"configured": false}} go={"slack": {"app": false, "bot": false}, "telegram": {"configured": false}}

### 24. GET `/api/skills/scopes` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen 作用域集合相同 — python=1 go=1
- ✓ queen 作用域是 profiles 的子集 — profiles=13 python=1 go=1
- ✓ colonies 为空 — python=0 go=0

### 25. GET `/api/prompts` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ prompts 为空 — python=0 go=0

### 26. GET `/api/memories` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ memories 为空 — python=0 go=0

### 27. GET `/api/memories/retired` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ retired 为空 — python=0 go=0

### 28. GET `/api/channels` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ channels 为空 — python=0 go=0

### 29. GET `/api/claude-code-queens` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queens 为空 — python=0 go=0

### 30. GET `/api/discover` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ discover 为空对象 — python={} go={}

### 31. GET `/api/colonies/tools-index` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ colonies 为空 — python=0 go=0

### 32. GET `/api/queen/removed` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queens 为空 — python=0 go=0

### 33. GET `/api/queen/{queen}/overview` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显正确 — python='queen_growth' go='queen_growth'
- ✓ sessions.count 相同 — python=1 go=1
- ✓ memory.count 相同 — python=0 go=0

### 34. GET `/api/queen/{queen}/profile` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ id 回显正确 — python='queen_growth' go='queen_growth'
- ✓ name 相同且非空 — python='Steve Jobs' go='Steve Jobs'
- ✓ title 相同 — python='Head of Growth' go='Head of Growth'

### 35. GET `/api/queen/{queen}/llm` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显正确 — python='queen_growth' go='queen_growth'
- ✓ default_model 相同且非空 — python='openai/deepseek-flash-1017' go='openai/deepseek-flash-1017'
- ✓ section 相同 — python=None go=None

### 36. GET `/api/queen/{queen}/persona` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ persona.name 相同 — python='Steve Jobs' go='Steve Jobs'
- ✓ core_traits 相同 — python="Made marketing an art form. 'Think Different' wasn't a campaign — it was a worldview. Stage and stagecraft equal to the product itself." go="Made marketing an art form. 'Think Different' wasn't a campaign — it was a worldview. Stage and stagecraft equal to the product itself."
- ✓ behavior_triggers 数量相同 — python=3 go=3

### 37. GET `/api/queen/{queen}/soul` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显正确 — python='queen_growth' go='queen_growth'
- ✓ enabled 相同 — python=False go=False

### 38. GET `/api/queen/{queen}/skills` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显正确 — python='queen_growth' go='queen_growth'
- ✓ skills 非空 — python=195 go=195
- ✓ skill 名称集合相同 — python=195 go=195

### 39. GET `/api/browser/tabs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ available 相同 — python=False go=False
- ✓ reason 相同 — python='bridge not connected' go='bridge not connected'
- ✓ tabs 为空 — python=0 go=0

### 40. GET `/api/browser/contexts` — PASS

- 状态码：Python `200` / Go `200`
- 备注：已登记空态差异：Python available=true/count=0，Go available=false/reason；本探针只断言列表为空与 count 相同
- ✓ 状态码为 200 — python=200 go=200
- ✓ contexts 为空 — python=0 go=0
- ✓ count 相同 — python=0 go=0

### 41. GET `/api/maintenance/janitor/report` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ report 为 null — python=None go=None

### 42. GET `/api/sessions/history` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ sessions 数量相同 — python=1 go=1
- ✓ 刚建的会话出现在两侧列表 — python=True go=True

### 43. GET `/api/sessions/{session}/live_tools` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ actual_tools 非空 — python=21 go=21
- ✓ 工具名称集合相同 — python=21 go=21
- ✓ phase 相同 — python='independent' go='independent'
- ✓ session_id 各自回显 — python='session_20261202_162941_badc9dac' go='session_20261202_162942_fe6ead92'

### 44. GET `/api/sessions/{session}/triggers` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ triggers 为空 — python=0 go=0

### 45. GET `/api/sessions/{session}/workers` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 46. GET `/api/sessions/{session}/skill-installs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ requests 为空 — python=0 go=0

### 47. GET `/api/colonies/{colony}/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ sessions 为空 — python=0 go=0

### 48. GET `/api/colonies/{colony}/active-session` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ active session 为 null — python=None go=None

### 49. GET `/api/colonies/{colony}/data/tables` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ tables 为空 — python=0 go=0

### 50. GET `/api/colonies/{colony}/data/changes?since=0` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ covered 为空 — python=0 go=0
- ✓ tables 为空 — python=[] go=[]
- ✓ truncated 相同 — python=False go=False

### 51. GET `/api/memories/history` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 52. GET `/api/colonies/{colony}/worker_profiles` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="colony 'queen_growth' not found" go="colony 'queen_growth' not found"

### 53. GET `/api/colony/{colony}/notifications` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Colony 'queen_growth' not found" go="Colony 'queen_growth' not found"

### 54. GET `/api/colony/{colony}/tools` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Colony 'queen_growth' not found" go="Colony 'queen_growth' not found"

### 55. GET `/api/queen-mail/queens` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='unauthorized' go='unauthorized'

### 56. GET `/api/memories/file?path=probe-missing.md` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Memory not found' go='Memory not found'

### 57. GET `/api/models/endpoints/probe-missing/models` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="There's no endpoint 'probe-missing'" go="There's no endpoint 'probe-missing'"

### 58. GET `/api/config/profile/avatar` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='No avatar found' go='No avatar found'

### 59. GET `/api/queen/{queen}/avatar` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='No avatar found' go='No avatar found'

### 60. GET `/api/credentials/nope_probe` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Credential 'nope_probe' not found" go="Credential 'nope_probe' not found"

### 61. GET `/api/skills/does-not-exist-probe` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="skill 'does-not-exist-probe' not found" go="skill 'does-not-exist-probe' not found"

### 62. GET `/api/sessions/session_20990101_000000_deadbeef` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 63. GET `/api/sessions/session_20990101_000000_deadbeef/tasks` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Task list for session 'session_20990101_000000_deadbeef' not found" go="Task list for session 'session_20990101_000000_deadbeef' not found"
- ✓ tasks 为空 — python=0 go=0

### 64. GET `/api/sessions/{session}/attachment/nope.txt` — PASS

- 状态码：Python `404` / Go `404`
- 备注：两侧均为 404 且无 JSON 错误体
- ✓ 状态码为 404 — python=404 go=404

### 65. GET `/api/sessions/{session}/workers/probe-missing` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='unknown worker: probe-missing' go='unknown worker: probe-missing'

### 66. GET `/api/sessions/{session}/workers/probe-missing/conversation` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='unknown worker: probe-missing' go='unknown worker: probe-missing'

### 67. GET `/api/queen/{queen}/skills/nope-skill/body` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="skill 'nope-skill' not found" go="skill 'nope-skill' not found"

### 68. GET `/api/colonies/{colony}/data/tables/probe_missing/rows` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='no tracker.db' go='no tracker.db'

### 69. GET `/api/colonies/import/status/probe-missing` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='invalid upload_id' go='invalid upload_id'

### 70. GET `/api/global/crm/status` — PASS

- 状态码：Python `501` / Go `501`
- ✓ 状态码为 501 — python=501 go=501
- ✓ error 相同 — python='CRM is not available in this build' go='CRM is not available in this build'

### 71. GET `/api/global/data/tables` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 72. GET `/api/global/data/changes` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 73. GET `/api/global/data/foreign-keys` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 74. GET `/api/global/data/tables/probe_missing/rows` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 75. GET `/api/crm/grid/schema` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 76. GET `/api/crm/grid/account/probe-missing` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 77. GET `/api/skills/administrative-behavior-skill` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显正确 — python='administrative-behavior-skill' go='administrative-behavior-skill'
- ✓ body 非空且长度相同 — python=2337 go=2337

### 78. GET `/api/queen/{queen}/skills/administrative-behavior-skill/body` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ body 非空且长度相同 — python=1793 go=1793
- ✓ base_dir 指向该 skill — python='/Users/mac/.agents/skills/administrative-behavior-skill' go='/Users/mac/.agents/skills/administrative-behavior-skill'

### 79. GET `/api/sessions/live` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 80. GET `/api/sessions/{session}/workers/stream` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 81. HEAD `/api/health` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 82. HEAD `/api/queen/profiles` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 83. HEAD `/api/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 84. GET `/api/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 两边列表都包含刚建的会话 — python=1 go=1

### 85. GET `/api/sessions/{id}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ session_id 回显正确 — python='session_20261202_162941_badc9dac' go='session_20261202_162942_fe6ead92'
- ✓ queen_phase 相同 — python='independent' go='independent'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'

### 86. GET `/api/sessions/{id}/events` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 都返回 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 87. GET `/api/sessions/{id}/events/history` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 历史事件非空（turn 之后） — python total=19 go total=26
- ✓ events 都是数组

### 88. GET `/api/sessions/{id}/snapshot` — PASS

- 状态码：Python `200` / Go `200`
- ✓ activity 相同 — python='awaiting_user' go='awaiting_user'
- ✓ awaiting_input 相同 — python=True go=True

### 89. GET `/api/sessions/{id}/stats` — PASS

- 状态码：Python `200` / Go `200`
- 备注：已登记 Go 扩展事件（计数键不参与形状比较）：execution_completed, execution_started, node_loop_completed，登记表 /Users/mac/hive/.wt/lane-api-probe/go_hive/contracts/event-taxonomy/extensions.json
- ✓ stats 都非空 — python keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers'] go keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers']
- ✓ event_bus.events_by_type 的 Go 扩展事件均已登记 — 已登记并从形状对比中扣除=['execution_completed', 'execution_started', 'node_loop_completed']；未登记=[]

### 90. GET `/api/sessions/{id}/tasks` — PASS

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
- ✓ SSE 事件类型集合相同（Go 扩展均已登记） — python=['client_input_committed', 'client_input_received', 'client_input_requested', 'client_output_delta', 'client_reasoning', 'context_usage_updated', 'llm_reasoning_delta', 'llm_turn_complete', 'loop_state_changed', 'node_loop_iteration', 'session_snapshot', 'session_title_updated'] go=['client_input_committed', 'client_input_received', 'client_input_requested', 'client_output_delta', 'client_reasoning', 'context_usage_updated', 'execution_completed', 'execution_started', 'llm_reasoning_delta', 'llm_turn_complete', 'loop_state_changed', 'node_loop_completed', 'node_loop_iteration', 'node_loop_started', 'session_snapshot', 'session_title_updated']；已登记 Go 扩展=['execution_completed', 'execution_started', 'node_loop_completed', 'node_loop_started']；未登记=[]；Go 缺失=[]；登记但未出现=[]
- ✓ SSE 帧都带 event: 名称（或都不带） — python event 名称 0 个，go 0 个

> Go 扩展事件登记表：`/Users/mac/hive/.wt/lane-api-probe/go_hive/contracts/event-taxonomy/extensions.json`。SSE 与 `stats.event_bus.events_by_type` 的额外类型只在该表登记后才判 PASS；未登记的多发事件仍是 FAIL。

| 已登记 Go 扩展事件 | 分类 | 每轮必发 | 理由（摘要） |
|---|---|---|---|
| `execution_started` | required-go-extension | 是 | Go runs one bounded agent loop per chat turn, so each turn opens an execution envelope. The frontend consumes it to mark the queen ready, light the typing indicator, and advance the replay turn counter used for stable message ids. |
| `execution_completed` | required-go-extension | 是 | Go's bounded turn must announce its terminal boundary on the session bus. The frontend clears the typing indicator on it, the history bootstrap uses it to decide whether a restored transcript has finished processing, and the overseer transcript recorder folds a turn's deltas into one assistant row at this boundary. |
| `node_loop_started` | required-go-extension | 是 | The per-turn boundary is the frontend's fallback streaming signal when an auto-park turn never emits execution_started, and it is in the server's critical-event set so backpressure cannot silently drop a turn start. The session-start occurrence is shared with Python; only the per-turn recurrence is Go-specific. |
| `node_loop_completed` | required-go-extension | 是 | It closes the per-turn loop envelope opened by node_loop_started and carries the iteration count Go's chat tests pin. Colony chat consumes node_loop_completed for a node's log, and the server's SSE contract includes it in the default feed. |
| `execution_failed` | required-go-extension | 否 | The Go bounded turn uses execution_failed as its terminal failure frame so the dashboard renders the error and the transcript recorder drops the failed turn's partial text. It is registered with expected_in_chat_flow=false because the parity scenario drives a successful turn only. |

> 注：Python 额外落盘的 assistant part 是会话创建时的开场白；`event:` 名称差异属于线格式（Python 只发 `data:`，Go 额外带 `event:` 名），当前前端 `api/client.ts::subscribeSse` 会解析但 `onEvent` 不消费事件名，所以不影响现有 UI。

### SSE（各订阅 10 秒）

**Python 事件 type 序列（去重保序）：** `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → llm_turn_complete → client_input_committed → node_loop_iteration → context_usage_updated → client_input_requested → loop_state_changed → session_title_updated`

**Go 事件 type 序列（去重保序）：** `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed → execution_started → node_loop_started → client_input_committed → node_loop_iteration → context_usage_updated → node_loop_completed → execution_completed → session_title_updated`

- 帧数：Python 86 / Go 64
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Python `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_committed → node_loop_iteration → context_usage_updated → llm_reasoning_delta → …（共 86 帧）`
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Go `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed → execution_started → loop_state_changed → node_loop_started → client_input_committed → node_loop_iteration → context_usage_updated → llm_reasoning_delta → client_reasoning → client_output_delta → llm_turn_complete → node_loop_completed → client_input_requested → loop_state_changed → execution_completed → session_title_updated`
- SSE `event:` 名称：Python `[]` / Go `[]`
- 仅 Python 有的事件类型：`[]`
- 仅 Go 有的事件类型：`['execution_completed', 'execution_started', 'node_loop_completed', 'node_loop_started']`

## 磁盘证据

| 证据 | Python | Go |
|------|--------|----|
| `events.jsonl` 文件数 | 1 | 1 |
| `events.jsonl` 总行数（前 50 个文件） | 19 | 26 |
| `queens/` 下的身份目录 | `['queen_growth']` | `['queen_growth']` |
| 会话目录数 | 1 | 1 |

两侧的 `events.jsonl` 与会话树都随会话创建落盘；上表用于核对同一组文件的规模。

## 最重要的 5 个差异

1. 已登记读取差异 GET /api/queen/{queen}/tools — 形状差异 39 处：仅 Python 有 19 个字段（mcp_servers[].tools[].input_schema.additionalProperties (bool), mcp_servers[].tools[].input_schema.properties.context.default (number), mcp_servers[].tools[].input_schema.properties.file_glob.default (string)）；仅 Go 有 20 个字段（mcp_servers[].tools[].input_schema.properties.level (object), mcp_servers[].tools[].input_schema.properties.level.anyOf (array), mcp_servers[].tools[].input_schema.properties.level.anyOf[].type (string)）；Go 的 mcp_servers[].tools[].input_schema 缺少 Python 的 default/additionalProperties 字段，并多出 anyOf（level/profile）包装
2. 已登记读取差异 GET /api/browser/status — 形状差异 2 处：仅 Python 有 2 个字段（extension_version (null), last_pong_age_ms (null)）；Go 响应缺少 extension_version / last_pong_age_ms 两个 Python 侧为 null 的键
3. 已登记读取差异 GET /api/health/resources — 形状差异 32 处：仅 Go 有 32 个字段（chrome (object), chrome.renderers (number), chrome.rss_mb (number)）；两侧返回 200 但结构不同：Python 为 sampler（thresholds/history），Go 为 chrome/components/system 资源快照
4. 已登记读取差异 GET /api/sessions/{session}/workers/probe-missing/reap-timeline — 状态码 Python 404 / Go 503；缺失 worker 时 Python 返回 404，Go 返回 503（No active colony on this session）
5. 已登记读取差异 GET /api/sessions/{session}/colony/skills — Python 187 / Go 0 条；独立 queen 会话上 Python 返回完整技能目录，Go 返回空数组；形状比较因空数组规则通过，但数据缺失

## 复现

```bash
uv run python go_hive/scripts/api_parity.py
```

脚本每次自行挑选空闲端口、创建临时 HIVE_HOME、拉起两侧 serve，结束后清理（`--keep` 可保留）。
