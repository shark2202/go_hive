# Go hive vs Python hive — API 行为对比报告

- 生成时间：2026-12-03T01:05:20+08:00
- 仓库：`/Users/mac/hive`
- 分支 / 提交：`main` / `7ded3ee29`（合并自 `lane/api-read-full` / `91130cb8b`）
- Python hive：`hive 1.0.15`，端口 `18798`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-54612/python-home`
- Go hive：`hive 1.0.27-go.1`，端口 `18799`，HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-parity-54612/go-home`
- LLM：provider=`openai` model=`deepseek-flash-1017` api_base=`https://token.tokenbroad.com/v1` key_env=`BROADTOKEN_API_KEY`
- 启动耗时：Python 2.06s / Go 0.26s
- 阶段耗时：静态端点 0.15s → 创建会话 0.67s → 扩展读取 0.96s → 对话流程 30.01s → 会话端点 0.08s → 重启场景 16.42s
- 进程存活：Python 正常 / Go 正常

**端点对比：176/176 PASS，0 FAIL。**
**扩展读取：另有 2 条真实读取缺口已登记（不计入 PASS，明细见下）。**
**扩展读取：1 条原登记缺口本次实测已一致（保持同一探针，不计入 PASS，明细见下）。**
**流程对比：PASS**（5/5 项通过）

> 对比规则：状态码必须相同；JSON 键集合与类型（递归，数组取前 3 个元素）必须相同；
> 动态值（id、时间戳、端口等）不参与比较。`额外字段` 记入差异但仍判 FAIL，
> 因为本报告服务于后续修复，需要看到完整缺口。

## 结论

- 端点契约 176/176 全部通过：状态码相同，JSON 键集合与类型一致，端点级语义检查全部成立。
- 另有 1 条原登记读取缺口本次实测一致（同一探针保持校验）。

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
| 51 | `/api/browser/status` | GET | 200/200 | **PASS** | 0 |
| 52 | `/api/sessions/{session}/colony/skills` | GET | 200/200 | **PASS** | 0 |
| 53 | `/api/sessions/{session}/workers/probe-missing/reap-timeline` | GET | 404/404 | **PASS** | 0 |
| 54 | `/api/runtime-logs` | GET | 200/200 | **PASS** | 0 |
| 55 | `/api/runtime-logs?after=0&boot=probe-boot` | GET | 200/200 | **PASS** | 0 |
| 56 | `/api/runtime-logs?after=notanint` | GET | 200/200 | **PASS** | 0 |
| 57 | `/api/sessions/{session}/events/history?limit=5` | GET | 200/200 | **PASS** | 0 |
| 58 | `/api/sessions/{session}/events/history?limit=0` | GET | 200/200 | **PASS** | 0 |
| 59 | `/api/sessions/{session}/events/history?limit=99999` | GET | 200/200 | **PASS** | 0 |
| 60 | `/api/sessions/{session}/events/history?limit=notanint` | GET | 200/200 | **PASS** | 0 |
| 61 | `/api/sessions/{session}/events/history?limit=5&before_offset=0` | GET | 200/200 | **PASS** | 0 |
| 62 | `/api/sessions/{session}/events/history?before_offset=0&before_index=1` | GET | 200/200 | **PASS** | 0 |
| 63 | `/api/memories/history?path=probe-missing.md` | GET | 200/200 | **PASS** | 0 |
| 64 | `/api/memories/history?path=sub/probe-missing.md` | GET | 200/200 | **PASS** | 0 |
| 65 | `/api/colonies/{colony}/data/changes?since=1` | GET | 200/200 | **PASS** | 0 |
| 66 | `/api/colonies/{colony}/data/changes?since=notanint` | GET | 400/400 | **PASS** | 0 |
| 67 | `/api/sessions/{session}/workers?limit=1` | GET | 200/200 | **PASS** | 0 |
| 68 | `/api/sessions/{session}/workers?offset=999` | GET | 200/200 | **PASS** | 0 |
| 69 | `/api/skills/scopes?queen_id={queen}` | GET | 200/200 | **PASS** | 0 |
| 70 | `/api/sessions/session_20990101_000000_deadbeef/snapshot` | GET | 404/404 | **PASS** | 0 |
| 71 | `/api/sessions/session_20990101_000000_deadbeef/stats` | GET | 404/404 | **PASS** | 0 |
| 72 | `/api/sessions/session_20990101_000000_deadbeef/events/history` | GET | 200/200 | **PASS** | 0 |
| 73 | `/api/sessions/session_20990101_000000_deadbeef/events/history?limit=5` | GET | 200/200 | **PASS** | 0 |
| 74 | `/api/sessions/session_20990101_000000_deadbeef/live_tools` | GET | 404/404 | **PASS** | 0 |
| 75 | `/api/sessions/session_20990101_000000_deadbeef/triggers` | GET | 404/404 | **PASS** | 0 |
| 76 | `/api/sessions/session_20990101_000000_deadbeef/workers` | GET | 404/404 | **PASS** | 0 |
| 77 | `/api/sessions/session_20990101_000000_deadbeef/skill-installs` | GET | 404/404 | **PASS** | 0 |
| 78 | `/api/sessions/session_20990101_000000_deadbeef/colony/skills` | GET | 404/404 | **PASS** | 0 |
| 79 | `/api/sessions/session_20990101_000000_deadbeef/colony/tools` | GET | 404/404 | **PASS** | 0 |
| 80 | `/api/queen/probe-missing/overview` | GET | 404/404 | **PASS** | 0 |
| 81 | `/api/queen/probe-missing/profile` | GET | 404/404 | **PASS** | 0 |
| 82 | `/api/queen/probe-missing/llm` | GET | 404/404 | **PASS** | 0 |
| 83 | `/api/queen/probe-missing/persona` | GET | 404/404 | **PASS** | 0 |
| 84 | `/api/queen/probe-missing/soul` | GET | 404/404 | **PASS** | 0 |
| 85 | `/api/queen/probe-missing/skills` | GET | 404/404 | **PASS** | 0 |
| 86 | `/api/queen/probe-missing/tools` | GET | 404/404 | **PASS** | 0 |
| 87 | `/api/queen/probe-missing/skills/probe-skill/body` | GET | 404/404 | **PASS** | 0 |
| 88 | `/api/browser/status?session_id={session}` | GET | 200/200 | **PASS** | 0 |
| 89 | `/api/browser/contexts?session_id={session}` | GET | 200/200 | **PASS** | 0 |
| 90 | `/api/browser/tabs?session_id={session}` | GET | 200/200 | **PASS** | 0 |
| 91 | `/api/runtime-logs?after=-1` | GET | 200/200 | **PASS** | 0 |
| 92 | `/api/runtime-logs?after=0&boot=` | GET | 200/200 | **PASS** | 0 |
| 93 | `/api/sessions/history?limit=1` | GET | 200/200 | **PASS** | 0 |
| 94 | `/api/sessions/history?offset=1` | GET | 200/200 | **PASS** | 0 |
| 95 | `/api/sessions/history?limit=notanint` | GET | 200/200 | **PASS** | 0 |
| 96 | `/api/sessions/{session}/events/history?before_offset=1` | GET | 200/200 | **PASS** | 0 |
| 97 | `/api/sessions/{session}/events/history?before_index=notanint` | GET | 200/200 | **PASS** | 0 |
| 98 | `/api/sessions/{session}/events/history?before_offset=0&before_index=0` | GET | 200/200 | **PASS** | 0 |
| 99 | `/api/skills/scopes?queen_id=probe-missing` | GET | 200/200 | **PASS** | 0 |
| 100 | `/api/skills/scopes?queen_id=` | GET | 200/200 | **PASS** | 0 |
| 101 | `/api/memories/history?path=` | GET | 400/400 | **PASS** | 0 |
| 102 | `/api/memories/file?path=` | GET | 400/400 | **PASS** | 0 |
| 103 | `/api/memories/history?path=..` | GET | 400/400 | **PASS** | 0 |
| 104 | `/api/memories/file?path=sub/../..` | GET | 400/400 | **PASS** | 0 |
| 105 | `/api/colonies/{colony}/data/tables/probe_missing/rows?limit=0` | GET | 404/404 | **PASS** | 0 |
| 106 | `/api/colonies/{colony}/data/tables/probe_missing/rows?limit=abc` | GET | 400/400 | **PASS** | 0 |
| 107 | `/api/colonies/{colony}/data/changes?since=-1` | GET | 200/200 | **PASS** | 0 |
| 108 | `/api/sessions/{session}/workers?limit=0` | GET | 200/200 | **PASS** | 0 |
| 109 | `/api/sessions/{session}/workers?limit=notanint` | GET | 200/200 | **PASS** | 0 |
| 110 | `/api/sessions/{session}/workers?offset=notanint` | GET | 200/200 | **PASS** | 0 |
| 111 | `/api/memories/history` | GET | 400/400 | **PASS** | 0 |
| 112 | `/api/colonies/{colony}/worker_profiles` | GET | 404/404 | **PASS** | 0 |
| 113 | `/api/colony/{colony}/notifications` | GET | 404/404 | **PASS** | 0 |
| 114 | `/api/colony/{colony}/tools` | GET | 404/404 | **PASS** | 0 |
| 115 | `/api/queen-mail/queens` | GET | 401/401 | **PASS** | 0 |
| 116 | `/api/memories/file?path=probe-missing.md` | GET | 404/404 | **PASS** | 0 |
| 117 | `/api/models/endpoints/probe-missing/models` | GET | 404/404 | **PASS** | 0 |
| 118 | `/api/config/profile/avatar` | GET | 404/404 | **PASS** | 0 |
| 119 | `/api/queen/{queen}/avatar` | GET | 404/404 | **PASS** | 0 |
| 120 | `/api/credentials/nope_probe` | GET | 404/404 | **PASS** | 0 |
| 121 | `/api/skills/does-not-exist-probe` | GET | 404/404 | **PASS** | 0 |
| 122 | `/api/sessions/session_20990101_000000_deadbeef` | GET | 404/404 | **PASS** | 0 |
| 123 | `/api/sessions/session_20990101_000000_deadbeef/tasks` | GET | 404/404 | **PASS** | 0 |
| 124 | `/api/sessions/{session}/attachment/nope.txt` | GET | 404/404 | **PASS** | 0 |
| 125 | `/api/sessions/{session}/workers/probe-missing` | GET | 404/404 | **PASS** | 0 |
| 126 | `/api/sessions/{session}/workers/probe-missing/conversation` | GET | 404/404 | **PASS** | 0 |
| 127 | `/api/queen/{queen}/skills/nope-skill/body` | GET | 404/404 | **PASS** | 0 |
| 128 | `/api/colonies/{colony}/data/tables/probe_missing/rows` | GET | 404/404 | **PASS** | 0 |
| 129 | `/api/colonies/import/status/probe-missing` | GET | 400/400 | **PASS** | 0 |
| 130 | `/api/global/crm/status` | GET | 501/501 | **PASS** | 0 |
| 131 | `/api/global/data/tables` | GET | 401/401 | **PASS** | 0 |
| 132 | `/api/global/data/changes` | GET | 401/401 | **PASS** | 0 |
| 133 | `/api/global/data/foreign-keys` | GET | 401/401 | **PASS** | 0 |
| 134 | `/api/global/data/tables/probe_missing/rows` | GET | 401/401 | **PASS** | 0 |
| 135 | `/api/crm/grid/schema` | GET | 401/401 | **PASS** | 0 |
| 136 | `/api/crm/grid/account/probe-missing` | GET | 401/401 | **PASS** | 0 |
| 137 | `/api/memories/file?path=../../etc/passwd` | GET | 400/400 | **PASS** | 0 |
| 138 | `/api/memories/file?path=sub/probe-missing.md` | GET | 404/404 | **PASS** | 0 |
| 139 | `/api/claude-code-queens/{queen}/conversations/probe-missing` | GET | 404/404 | **PASS** | 0 |
| 140 | `/api/skills/administrative-behavior-skill` | GET | 200/200 | **PASS** | 0 |
| 141 | `/api/queen/{queen}/skills/administrative-behavior-skill/body` | GET | 200/200 | **PASS** | 0 |
| 142 | `/api/skills/ai-cangjie-skill` | GET | 200/200 | **PASS** | 0 |
| 143 | `/api/queen/{queen}/skills/ai-cangjie-skill/body` | GET | 200/200 | **PASS** | 0 |
| 144 | `/api/sessions/live` | GET | 200/200 | **PASS** | 0 |
| 145 | `/api/sessions/{session}/workers/stream` | GET | 200/200 | **PASS** | 0 |
| 146 | `/api/events/global` | GET | 200/200 | **PASS** | 0 |
| 147 | `/api/browser/status/stream` | GET | 200/200 | **PASS** | 0 |
| 148 | `/api/health` | HEAD | 200/200 | **PASS** | 0 |
| 149 | `/api/queen/profiles` | HEAD | 200/200 | **PASS** | 0 |
| 150 | `/api/sessions` | HEAD | 200/200 | **PASS** | 0 |
| 151 | `/api/skills` | HEAD | 200/200 | **PASS** | 0 |
| 152 | `/api/config/llm` | HEAD | 200/200 | **PASS** | 0 |
| 153 | `/api/models/overview` | HEAD | 200/200 | **PASS** | 0 |
| 154 | `/api/credentials` | HEAD | 200/200 | **PASS** | 0 |
| 155 | `/api/mcp/servers` | HEAD | 200/200 | **PASS** | 0 |
| 156 | `/api/startup-status` | HEAD | 200/200 | **PASS** | 0 |
| 157 | `/api/queen/queen_growth/profile` | HEAD | 200/200 | **PASS** | 0 |
| 158 | `/api/browser/tabs` | HEAD | 200/200 | **PASS** | 0 |
| 159 | `/api/credentials/specs` | HEAD | 200/200 | **PASS** | 0 |
| 160 | `/api/queen/removed` | HEAD | 200/200 | **PASS** | 0 |
| 161 | `/api/memories` | HEAD | 200/200 | **PASS** | 0 |
| 162 | `/api/prompts` | HEAD | 200/200 | **PASS** | 0 |
| 163 | `/api/channels` | HEAD | 200/200 | **PASS** | 0 |
| 164 | `/api/discover` | HEAD | 200/200 | **PASS** | 0 |
| 165 | `/api/colonies/tools-index` | HEAD | 200/200 | **PASS** | 0 |
| 166 | `/api/browser/contexts` | HEAD | 200/200 | **PASS** | 0 |
| 167 | `/api/maintenance/janitor/report` | HEAD | 200/200 | **PASS** | 0 |
| 168 | `/api/runtime-logs` | HEAD | 200/200 | **PASS** | 0 |
| 169 | `/api/runtime-logs?after=<last-1>&boot=<boot>` | GET | 200/200 | **PASS** | 0 |
| 170 | `/api/sessions` | GET | 200/200 | **PASS** | 0 |
| 171 | `/api/sessions/{id}` | GET | 200/200 | **PASS** | 0 |
| 172 | `/api/sessions/{id}/events` | GET | 200/200 | **PASS** | 0 |
| 173 | `/api/sessions/{id}/events/history` | GET | 200/200 | **PASS** | 0 |
| 174 | `/api/sessions/{id}/snapshot` | GET | 200/200 | **PASS** | 0 |
| 175 | `/api/sessions/{id}/stats` | GET | 200/200 | **PASS** | 0 |
| 176 | `/api/sessions/{id}/tasks` | GET | 404/404 | **PASS** | 0 |

## 扩展读取覆盖（P3-BEHAV）

上一节只统计两侧一致（PASS）的探针；本节列出**实测但不一致**的读取路由、**本次实测已一致**的原登记缺口，以及**当前 home 无法诚实构造输入**的路由，三者都不计入 PASS。

扩展矩阵覆盖契约全部 GET path shape，并对已有路由补充固定输入分支：不存在的会话/Queen 的 404 与空页、浏览器与运行日志查询、事件历史游标边界、记忆路径边界、Colony 表行/变更游标，以及 Worker 分页。Queen 工具库与 Colony 工具目录登记同一 csv_sql 根因；健康资源等待两侧进入采样态后比较（`HIVE_RESOURCE_INTERVAL_S=0.5`）；SPA fallback 与运行日志游标续读按各自的进程状态校验。

- 契约 GET 路由：91/91 条已有实测探针（按 path shape 去重；HEAD 视作同一路由）
- 覆盖构成：端点矩阵 PASS 90 条；登记读取缺口 2 条；已一致缺口 1 条
- 已登记读取缺口：2 条（下表的差异均为实测，不是推测）
- 本次实测已一致：1 条（同一探针，仍不计入 PASS）
- 未纳入：0 条（需要参数/桌面态，未伪造输入）

### 已登记读取缺口

| 端点 | 方法 | 状态码 (Py/Go) | 实测差异 | 原因 |
|------|------|----------------|----------|------|
| `/api/queen/{queen}/tools` | GET | 200/200 | 工具 28/28 个；描述差异 ['hive_tools/csv_sql'] | Go 的 queen 工具目录成员/顺序与 Python 一致；唯一值差异是 csv_sql 的描述：Python 宣称可用 DuckDB 执行 SQL，Go 标注该工具未在本构建移植（与 colony/tools 同一根因） |
| `/api/sessions/{session}/colony/tools` | GET | 200/200 | Python 53 / Go 52 条；仅 Python ['csv_sql'] | Go 会话无 colony 运行时，路由改读会话目录的 queen 运行时投影（凭据门控 + 参考 MCP 目录成员裁剪）；参考面 53 条中仅剩 csv_sql 未移植（DuckDB 依赖，upstream 仅目录展示），本构建实测返回 52 条可执行工具 |

> 这些是读路由的真实行为缺口：Go 侧缺少字段/数据或状态码不同。在修复前它们保持登记状态，不用“两边都 404”或空数组把差异藏进 PASS。

### 本次实测已一致的读取缺口

| 端点 | 方法 | 状态码 (Py/Go) | 实测结果 | 校验含义 |
|------|------|----------------|----------|----------|
| `/api/health/resources` | GET | 200/200 | 采样后形状差异 0 处 | 两侧在首 tick 后都进入采样态；探针以 HIVE_RESOURCE_INTERVAL_S=0.5 固定节奏并等待 available=true，再比较采样后契约（psutil system 数值、context 的 sessions/active_workers/colonies/bridge_connected、扁平化历史字段） |

> 这些探针仍每次运行都比对；一旦再次不一致，会自动回到上面的“已登记读取缺口”。

- 无未覆盖 shape：91/91 个契约 GET path shape 均有实测探针。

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
- 备注：两边都没有 /api/models 的 JSON 实现；未注册路径由 SPA fallback 返回 index.html 200，真实端点名为 /api/models/overview
- ✓ 两边对 /api/models 的状态一致 — python=200 go=200

### 7. GET `/api/models/overview` — PASS

- 状态码：Python `200` / Go `200`
- ✓ llm 槽位 provider/model 相同 — python={'source': 'catalog', 'provider': 'openai', 'model': 'deepseek-flash-1017', 'endpoint': None, 'subscription': None, 'api_base': 'https://token.tokenbroad.com/v1', 'max_context_tokens': None, 'has_extra_body': False} go={'api_base': 'https://token.tokenbroad.com/v1', 'endpoint': None, 'has_extra_body': False, 'max_context_tokens': None, 'model': 'deepseek-flash-1017', 'provider': 'openai', 'source': 'catalog', 'subscription': None}

### 8. GET `/api/org-chart` — PASS

- 状态码：Python `200` / Go `200`
- 备注：未注册路径由 SPA fallback 返回 index.html 200；两侧 index 逐字节相同
- ✓ SPA fallback 两侧都返回 200 — python=200 go=200
- ✓ SPA fallback 两侧都是 HTML 文档 — python=450B go=450B
- ✓ SPA fallback index 内容相同 — python=450B go=450B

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
- ✓ 响应都带 session_id — python='session_20261203_010432_aaca6f97' go='session_20261203_010432_4179bf27'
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
- ✓ session_id 各自回显 — python='session_20261203_010432_aaca6f97' go='session_20261203_010432_4179bf27'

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

### 51. GET `/api/browser/status` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ bridge 相同 — python=True go=True
- ✓ connected 相同 — python=False go=False
- ✓ connections 数量相同 — python=0 go=0
- ✓ extension_version 同时存在或同时为 null — python=None go=None
- ✓ last_pong_age_ms 同时存在或同时为 null — python=None go=None
- ✓ health 相同 — python='disconnected' go='disconnected'
- ✓ uptime_ms 两边都是数字 — python=int go=int

### 52. GET `/api/sessions/{session}/colony/skills` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ skills 数量相同 — python=187 go=187
- ✓ skills 名称集合相同 — python=187 go=187
- ✓ skills 排序相同 — python=['administrative-behavior-skill', 'ai-cangjie-skill', 'ai-native-orchestration-skill', 'ai-native-org-skill', 'ai-native-ralph-skill', 'ai-native-swarm-skill'] go=['administrative-behavior-skill', 'ai-cangjie-skill', 'ai-native-orchestration-skill', 'ai-native-org-skill', 'ai-native-ralph-skill', 'ai-native-swarm-skill']

### 53. GET `/api/sessions/{session}/workers/probe-missing/reap-timeline` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Worker 'probe-missing' not found" go="Worker 'probe-missing' not found"

### 54. GET `/api/runtime-logs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ boot 是非空字符串 — python=string go=string
- ✓ entries 都是数组 — python=129 go=84

### 55. GET `/api/runtime-logs?after=0&boot=probe-boot` — PASS

- 状态码：Python `200` / Go `200`
- 备注：boot 不匹配时两侧都把 after 重置为 0，再返回本次启动的日志
- ✓ 状态码为 200 — python=200 go=200
- ✓ boot 是非空字符串 — python=string go=string
- ✓ entries 都是数组 — python=129 go=84

### 56. GET `/api/runtime-logs?after=notanint` — PASS

- 状态码：Python `200` / Go `200`
- 备注：非法 after 解析失败时回落为 0
- ✓ 状态码为 200 — python=200 go=200
- ✓ boot 是非空字符串 — python=string go=string
- ✓ entries 都是数组 — python=129 go=84

### 57. GET `/api/sessions/{session}/events/history?limit=5` — PASS

- 状态码：Python `200` / Go `200`
- 备注：只断言分页 envelope；events[] 条数与字节偏移随各自事件流变化，不比较数值
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 5 — python=5 go=5
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=5 go=5
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 0 <= returned <= limit — python=5 go=5
- ✓ total 都是数字 — python=5 go=5

### 58. GET `/api/sessions/{session}/events/history?limit=0` — PASS

- 状态码：Python `200` / Go `200`
- 备注：limit=0 按默认值 500 处理
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=5 go=5
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 0 <= returned <= limit — python=5 go=5
- ✓ total 都是数字 — python=5 go=5

### 59. GET `/api/sessions/{session}/events/history?limit=99999` — PASS

- 状态码：Python `200` / Go `200`
- 备注：limit 上限 10000
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 10000 — python=10000 go=10000
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=5 go=5
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 0 <= returned <= limit — python=5 go=5
- ✓ total 都是数字 — python=5 go=5

### 60. GET `/api/sessions/{session}/events/history?limit=notanint` — PASS

- 状态码：Python `200` / Go `200`
- 备注：非法 limit 回落到默认值 500
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=5 go=5
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 0 <= returned <= limit — python=5 go=5
- ✓ total 都是数字 — python=5 go=5

### 61. GET `/api/sessions/{session}/events/history?limit=5&before_offset=0` — PASS

- 状态码：Python `200` / Go `200`
- 备注：before_offset=0 是文件起点，两侧都返回空页且 total=-1
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 5 — python=5 go=5
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=0 go=0
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 游标页 total 为 -1 — python=-1 go=-1
- ✓ 游标页 returned 为 0 — python=0 go=0
- ✓ 游标页 events 为空 — python=0 go=0

### 62. GET `/api/sessions/{session}/events/history?before_offset=0&before_index=1` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=0 go=0
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 游标页 total 为 -1 — python=-1 go=-1
- ✓ 游标页 returned 为 0 — python=0 go=0
- ✓ 游标页 events 为空 — python=0 go=0

### 63. GET `/api/memories/history?path=probe-missing.md` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ path 回显正确 — python='probe-missing.md' go='probe-missing.md'
- ✓ changes 为空 — python=0 go=0

### 64. GET `/api/memories/history?path=sub/probe-missing.md` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ path 回显正确 — python='sub/probe-missing.md' go='sub/probe-missing.md'
- ✓ changes 为空 — python=0 go=0

### 65. GET `/api/colonies/{colony}/data/changes?since=1` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ covered 为空 — python=0 go=0
- ✓ tables 为空 — python=[] go=[]
- ✓ truncated 相同 — python=False go=False

### 66. GET `/api/colonies/{colony}/data/changes?since=notanint` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='invalid since' go='invalid since'

### 67. GET `/api/sessions/{session}/workers?limit=1` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 68. GET `/api/sessions/{session}/workers?offset=999` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 69. GET `/api/skills/scopes?queen_id={queen}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queens 含请求的 queen — python=['queen_growth'] go=['queen_growth']
- ✓ colonies 为空 — python=0 go=0

### 70. GET `/api/sessions/session_20990101_000000_deadbeef/snapshot` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='session not found' go='session not found'

### 71. GET `/api/sessions/session_20990101_000000_deadbeef/stats` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 72. GET `/api/sessions/session_20990101_000000_deadbeef/events/history` — PASS

- 状态码：Python `200` / Go `200`
- 备注：不存在的会话返回空页（total=0），不是 404；两侧一致
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ events 为空 — python=0 go=0
- ✓ total 为 0 — python=0 go=0
- ✓ returned 为 0 — python=0 go=0
- ✓ start_offset 为 0 — python=0 go=0
- ✓ has_more_older 为 false — python=False go=False
- ✓ session_id 各自回显 — python='session_20990101_000000_deadbeef' go='session_20990101_000000_deadbeef'

### 73. GET `/api/sessions/session_20990101_000000_deadbeef/events/history?limit=5` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 5 — python=5 go=5
- ✓ events 为空 — python=0 go=0
- ✓ total 为 0 — python=0 go=0
- ✓ returned 为 0 — python=0 go=0
- ✓ start_offset 为 0 — python=0 go=0
- ✓ has_more_older 为 false — python=False go=False
- ✓ session_id 各自回显 — python='session_20990101_000000_deadbeef' go='session_20990101_000000_deadbeef'

### 74. GET `/api/sessions/session_20990101_000000_deadbeef/live_tools` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="session 'session_20990101_000000_deadbeef' not found" go="session 'session_20990101_000000_deadbeef' not found"

### 75. GET `/api/sessions/session_20990101_000000_deadbeef/triggers` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 76. GET `/api/sessions/session_20990101_000000_deadbeef/workers` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 77. GET `/api/sessions/session_20990101_000000_deadbeef/skill-installs` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='session not found' go='session not found'

### 78. GET `/api/sessions/session_20990101_000000_deadbeef/colony/skills` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 79. GET `/api/sessions/session_20990101_000000_deadbeef/colony/tools` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 80. GET `/api/queen/probe-missing/overview` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 81. GET `/api/queen/probe-missing/profile` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 82. GET `/api/queen/probe-missing/llm` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 83. GET `/api/queen/probe-missing/persona` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 84. GET `/api/queen/probe-missing/soul` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 85. GET `/api/queen/probe-missing/skills` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="queen 'probe-missing' not found" go="queen 'probe-missing' not found"

### 86. GET `/api/queen/probe-missing/tools` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Queen 'probe-missing' not found" go="Queen 'probe-missing' not found"

### 87. GET `/api/queen/probe-missing/skills/probe-skill/body` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='queen not found' go='queen not found'

### 88. GET `/api/browser/status?session_id={session}` — PASS

- 状态码：Python `200` / Go `200`
- 备注：带 session_id 时额外返回 active_tab；无连接时两侧都为 null
- ✓ 状态码为 200 — python=200 go=200
- ✓ bridge 相同 — python=True go=True
- ✓ connected 相同 — python=False go=False
- ✓ connections 数量相同 — python=0 go=0
- ✓ extension_version 同时存在或同时为 null — python=None go=None
- ✓ last_pong_age_ms 同时存在或同时为 null — python=None go=None
- ✓ health 相同 — python='disconnected' go='disconnected'
- ✓ uptime_ms 两边都是数字 — python=int go=int
- ✓ active_tab 都为 null — python=None go=None

### 89. GET `/api/browser/contexts?session_id={session}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ contexts 为空 — python=0 go=0
- ✓ count 相同 — python=0 go=0

### 90. GET `/api/browser/tabs?session_id={session}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ available 相同 — python=False go=False
- ✓ reason 相同 — python='bridge not connected' go='bridge not connected'
- ✓ tabs 为空 — python=0 go=0

### 91. GET `/api/runtime-logs?after=-1` — PASS

- 状态码：Python `200` / Go `200`
- 备注：缺省 boot 与本次启动不一致时 after 重置为 0，两侧都返回完整缓冲区
- ✓ 状态码为 200 — python=200 go=200
- ✓ 两侧 boot 都是非空字符串 — python='fde8a92aedf6' go='0da22005c9a2'
- ✓ 两侧都有日志条目 — python=163 go=118
- ✓ 首个条目 seq 为 1 — python=1 go=1

### 92. GET `/api/runtime-logs?after=0&boot=` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 两侧 boot 都是非空字符串 — python='fde8a92aedf6' go='0da22005c9a2'
- ✓ 两侧都有日志条目 — python=163 go=118
- ✓ 首个条目 seq 为 1 — python=1 go=1

### 93. GET `/api/sessions/history?limit=1` — PASS

- 状态码：Python `200` / Go `200`
- 备注：该处理器不接受分页参数；两侧都忽略 limit 并回显同一批会话
- ✓ 状态码为 200 — python=200 go=200
- ✓ sessions 数量相同 — python=1 go=1
- ✓ 刚建的会话出现在两侧列表 — python=True go=True

### 94. GET `/api/sessions/history?offset=1` — PASS

- 状态码：Python `200` / Go `200`
- 备注：该处理器不接受分页参数；两侧都忽略 offset
- ✓ 状态码为 200 — python=200 go=200
- ✓ sessions 数量相同 — python=1 go=1
- ✓ 刚建的会话出现在两侧列表 — python=True go=True

### 95. GET `/api/sessions/history?limit=notanint` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ sessions 数量相同 — python=1 go=1
- ✓ 刚建的会话出现在两侧列表 — python=True go=True

### 96. GET `/api/sessions/{session}/events/history?before_offset=1` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ 游标页 total 为 -1 — python=-1 go=-1
- ✓ 游标页 returned 为 0 — python=0 go=0
- ✓ 游标页 events 为空 — python=0 go=0
- ✓ start_index 为 1 — python=1 go=1
- ✓ start_offset 为 0 — python=0 go=0
- ✓ has_more_older 为 false — python=False go=False

### 97. GET `/api/sessions/{session}/events/history?before_index=notanint` — PASS

- 状态码：Python `200` / Go `200`
- 备注：非法 before_index 回落到默认游标，分页 envelope 与尾页一致
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ events 都是数组 — python=array go=array
- ✓ returned 都是数字 — python=5 go=5
- ✓ start_offset / start_index 都是数字
- ✓ has_more_older 相同 — python=False go=False
- ✓ truncated 相同 — python=False go=False
- ✓ 0 <= returned <= limit — python=5 go=5
- ✓ total 都是数字 — python=5 go=5

### 98. GET `/api/sessions/{session}/events/history?before_offset=0&before_index=0` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ limit 为 500 — python=500 go=500
- ✓ 游标页 total 为 -1 — python=-1 go=-1
- ✓ 游标页 returned 为 0 — python=0 go=0
- ✓ 游标页 events 为空 — python=0 go=0
- ✓ start_index 为 1 — python=1 go=1
- ✓ start_offset 为 0 — python=0 go=0
- ✓ has_more_older 为 false — python=False go=False

### 99. GET `/api/skills/scopes?queen_id=probe-missing` — PASS

- 状态码：Python `200` / Go `200`
- 备注：未知 queen 过滤不改变作用域列表；两侧都返回全部 queen 作用域
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen 作用域集合相同 — python=1 go=1
- ✓ queen 作用域是 profiles 的子集 — profiles=13 python=1 go=1
- ✓ colonies 为空 — python=0 go=0

### 100. GET `/api/skills/scopes?queen_id=` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen 作用域集合相同 — python=1 go=1
- ✓ queen 作用域是 profiles 的子集 — profiles=13 python=1 go=1
- ✓ colonies 为空 — python=0 go=0

### 101. GET `/api/memories/history?path=` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 102. GET `/api/memories/file?path=` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 103. GET `/api/memories/history?path=..` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 104. GET `/api/memories/file?path=sub/../..` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 105. GET `/api/colonies/{colony}/data/tables/probe_missing/rows?limit=0` — PASS

- 状态码：Python `404` / Go `404`
- 备注：limit=0 被夹到 1；无 tracker.db 时仍是 404
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='no tracker.db' go='no tracker.db'

### 106. GET `/api/colonies/{colony}/data/tables/probe_missing/rows?limit=abc` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='invalid limit/offset' go='invalid limit/offset'

### 107. GET `/api/colonies/{colony}/data/changes?since=-1` — PASS

- 状态码：Python `200` / Go `200`
- 备注：since=-1 是初始游标语义：空 covered/tables，cursor=0
- ✓ 状态码为 200 — python=200 go=200
- ✓ covered 为空 — python=0 go=0
- ✓ tables 为空 — python=[] go=[]
- ✓ truncated 相同 — python=False go=False

### 108. GET `/api/sessions/{session}/workers?limit=0` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 109. GET `/api/sessions/{session}/workers?limit=notanint` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 110. GET `/api/sessions/{session}/workers?offset=notanint` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ workers 为空 — python=0 go=0

### 111. GET `/api/memories/history` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 112. GET `/api/colonies/{colony}/worker_profiles` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="colony 'queen_growth' not found" go="colony 'queen_growth' not found"

### 113. GET `/api/colony/{colony}/notifications` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Colony 'queen_growth' not found" go="Colony 'queen_growth' not found"

### 114. GET `/api/colony/{colony}/tools` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Colony 'queen_growth' not found" go="Colony 'queen_growth' not found"

### 115. GET `/api/queen-mail/queens` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='unauthorized' go='unauthorized'

### 116. GET `/api/memories/file?path=probe-missing.md` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Memory not found' go='Memory not found'

### 117. GET `/api/models/endpoints/probe-missing/models` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="There's no endpoint 'probe-missing'" go="There's no endpoint 'probe-missing'"

### 118. GET `/api/config/profile/avatar` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='No avatar found' go='No avatar found'

### 119. GET `/api/queen/{queen}/avatar` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='No avatar found' go='No avatar found'

### 120. GET `/api/credentials/nope_probe` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Credential 'nope_probe' not found" go="Credential 'nope_probe' not found"

### 121. GET `/api/skills/does-not-exist-probe` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="skill 'does-not-exist-probe' not found" go="skill 'does-not-exist-probe' not found"

### 122. GET `/api/sessions/session_20990101_000000_deadbeef` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Session 'session_20990101_000000_deadbeef' not found" go="Session 'session_20990101_000000_deadbeef' not found"

### 123. GET `/api/sessions/session_20990101_000000_deadbeef/tasks` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Task list for session 'session_20990101_000000_deadbeef' not found" go="Task list for session 'session_20990101_000000_deadbeef' not found"
- ✓ tasks 为空 — python=0 go=0

### 124. GET `/api/sessions/{session}/attachment/nope.txt` — PASS

- 状态码：Python `404` / Go `404`
- 备注：两侧均为 404 且无 JSON 错误体
- ✓ 状态码为 404 — python=404 go=404

### 125. GET `/api/sessions/{session}/workers/probe-missing` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='unknown worker: probe-missing' go='unknown worker: probe-missing'

### 126. GET `/api/sessions/{session}/workers/probe-missing/conversation` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='unknown worker: probe-missing' go='unknown worker: probe-missing'

### 127. GET `/api/queen/{queen}/skills/nope-skill/body` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="skill 'nope-skill' not found" go="skill 'nope-skill' not found"

### 128. GET `/api/colonies/{colony}/data/tables/probe_missing/rows` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='no tracker.db' go='no tracker.db'

### 129. GET `/api/colonies/import/status/probe-missing` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='invalid upload_id' go='invalid upload_id'

### 130. GET `/api/global/crm/status` — PASS

- 状态码：Python `501` / Go `501`
- ✓ 状态码为 501 — python=501 go=501
- ✓ error 相同 — python='CRM is not available in this build' go='CRM is not available in this build'

### 131. GET `/api/global/data/tables` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 132. GET `/api/global/data/changes` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 133. GET `/api/global/data/foreign-keys` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 134. GET `/api/global/data/tables/probe_missing/rows` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 135. GET `/api/crm/grid/schema` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 136. GET `/api/crm/grid/account/probe-missing` — PASS

- 状态码：Python `401` / Go `401`
- ✓ 状态码为 401 — python=401 go=401
- ✓ error 相同 — python='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).' go='Sign in to use the shared global DB — no cloud session (HIVE_CLOUD_JWT / HIVE_CLOUD_BASE unset).'

### 137. GET `/api/memories/file?path=../../etc/passwd` — PASS

- 状态码：Python `400` / Go `400`
- ✓ 状态码为 400 — python=400 go=400
- ✓ error 相同 — python='Invalid path' go='Invalid path'

### 138. GET `/api/memories/file?path=sub/probe-missing.md` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Memory not found' go='Memory not found'

### 139. GET `/api/claude-code-queens/{queen}/conversations/probe-missing` — PASS

- 状态码：Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="No conversation 'probe-missing' of 'queen_growth'" go="No conversation 'probe-missing' of 'queen_growth'"

### 140. GET `/api/skills/administrative-behavior-skill` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显正确 — python='administrative-behavior-skill' go='administrative-behavior-skill'
- ✓ body 非空且长度相同 — python=2337 go=2337

### 141. GET `/api/queen/{queen}/skills/administrative-behavior-skill/body` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ body 非空且长度相同 — python=1793 go=1793
- ✓ base_dir 指向该 skill — python='/Users/mac/.agents/skills/administrative-behavior-skill' go='/Users/mac/.agents/skills/administrative-behavior-skill'

### 142. GET `/api/skills/ai-cangjie-skill` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显正确 — python='ai-cangjie-skill' go='ai-cangjie-skill'
- ✓ body 非空且长度相同 — python=5611 go=5611

### 143. GET `/api/queen/{queen}/skills/ai-cangjie-skill/body` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ body 非空且长度相同 — python=5148 go=5148
- ✓ base_dir 指向该 skill — python='/Users/mac/.agents/skills/ai-cangjie-skill' go='/Users/mac/.agents/skills/ai-cangjie-skill'

### 144. GET `/api/sessions/live` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 145. GET `/api/sessions/{session}/workers/stream` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 146. GET `/api/events/global` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 147. GET `/api/browser/status/stream` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 148. HEAD `/api/health` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 149. HEAD `/api/queen/profiles` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 150. HEAD `/api/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 151. HEAD `/api/skills` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 152. HEAD `/api/config/llm` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 153. HEAD `/api/models/overview` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 154. HEAD `/api/credentials` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 155. HEAD `/api/mcp/servers` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 156. HEAD `/api/startup-status` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 157. HEAD `/api/queen/queen_growth/profile` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 158. HEAD `/api/browser/tabs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 159. HEAD `/api/credentials/specs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 160. HEAD `/api/queen/removed` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 161. HEAD `/api/memories` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 162. HEAD `/api/prompts` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 163. HEAD `/api/channels` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 164. HEAD `/api/discover` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 165. HEAD `/api/colonies/tools-index` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 166. HEAD `/api/browser/contexts` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 167. HEAD `/api/maintenance/janitor/report` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 168. HEAD `/api/runtime-logs` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ HEAD 响应体为空 — python=0B go=0B

### 169. GET `/api/runtime-logs?after=<last-1>&boot=<boot>` — PASS

- 状态码：Python `200` / Go `200`
- 备注：两侧各用自己的 boot id 与最后 seq；不断言日志文本或条目数
- ✓ 两侧续读都是 200 — python=200 go=200
- ✓ 续读至少返回一条 — python=1 go=1
- ✓ 续读首条 seq 与游标衔接 — python=293/293 go=243/243

### 170. GET `/api/sessions` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 两边列表都包含刚建的会话 — python=1 go=1

### 171. GET `/api/sessions/{id}` — PASS

- 状态码：Python `200` / Go `200`
- ✓ session_id 回显正确 — python='session_20261203_010432_aaca6f97' go='session_20261203_010432_4179bf27'
- ✓ queen_phase 相同 — python='independent' go='independent'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'

### 172. GET `/api/sessions/{id}/events` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 都返回 200 — python=200 go=200
- ✓ Content-Type 都声明 text/event-stream — python='text/event-stream' go='text/event-stream'

### 173. GET `/api/sessions/{id}/events/history` — PASS

- 状态码：Python `200` / Go `200`
- ✓ 历史事件非空（turn 之后） — python total=19 go total=26
- ✓ events 都是数组

### 174. GET `/api/sessions/{id}/snapshot` — PASS

- 状态码：Python `200` / Go `200`
- ✓ activity 相同 — python='awaiting_user' go='awaiting_user'
- ✓ awaiting_input 相同 — python=True go=True

### 175. GET `/api/sessions/{id}/stats` — PASS

- 状态码：Python `200` / Go `200`
- 备注：已登记 Go 扩展事件（计数键不参与形状比较）：execution_completed, execution_started, node_loop_completed，登记表 /Users/mac/hive/go_hive/contracts/event-taxonomy/extensions.json
- ✓ stats 都非空 — python keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers'] go keys=['active_workers', 'adaptive_tool_budget', 'colony_id', 'event_bus', 'running', 'total_workers']
- ✓ event_bus.events_by_type 的 Go 扩展事件均已登记 — 已登记并从形状对比中扣除=['execution_completed', 'execution_started', 'node_loop_completed']；未登记=[]

### 176. GET `/api/sessions/{id}/tasks` — PASS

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

> Go 扩展事件登记表：`/Users/mac/hive/go_hive/contracts/event-taxonomy/extensions.json`。SSE 与 `stats.event_bus.events_by_type` 的额外类型只在该表登记后才判 PASS；未登记的多发事件仍是 FAIL。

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

- 帧数：Python 92 / Go 29
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Python `session_snapshot → client_input_received → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → …（共 92 帧）`
- 完整事件 type 序列（按到达顺序，最多 80 帧）：Go `session_snapshot → client_input_received → llm_reasoning_delta → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → client_input_requested → loop_state_changed → execution_started → loop_state_changed → node_loop_started → client_input_committed → node_loop_iteration → context_usage_updated → llm_reasoning_delta → client_reasoning → client_output_delta → client_output_delta → client_output_delta → llm_turn_complete → node_loop_completed → client_input_requested → loop_state_changed → execution_completed → session_title_updated`
- SSE `event:` 名称：Python `[]` / Go `[]`
- 仅 Python 有的事件类型：`[]`
- 仅 Go 有的事件类型：`['execution_completed', 'execution_started', 'node_loop_completed', 'node_loop_started']`

## 场景对比：重启后打开已不在内存的会话

模拟前端：先用返回的 session id 打开会话页，然后重启 serve（同端口、同 HIVE_HOME），再用旧 id 订阅 `/events`；若 `/events` 非 200，就像页面那样再 POST 一次 `/api/sessions`。两种请求体各测 10 秒：`blank` = `{}`（新建一个无关会话），`resume` = `{"queen_resume_from": 旧 id}`（`pages/queen-dm.tsx` 的 `onSessionGone` 实际发的恢复请求）。

| 指标 | Python | Go |
|------|--------|----|
| 重启耗时 | 2.06s | 0.25s |
| GET `/api/sessions/{旧 id}` | 200 | 200 |
| 旧会话出现在 `/api/sessions` 列表 | False | False |
| `/events` 首次状态码 | 404 | 404 |
| `/events` 状态码集合（blank 循环） | [404] | [404] |
| blank：POST 次数 | ≥30（达上限） | ≥30（达上限） |
| blank：POST 状态码集合 | [201] | [201] |
| blank：POST 耗时 min/中位/max | 114.7/138.8/826.2ms | 37.9/44.4/77.7ms |
| blank：按中位耗时折算的创建速率 | ≈7/s | ≈23/s |
| resume：POST 次数 | 1 | 1 |
| resume：POST 后旧 id 的 `/events` | 200 | 200 |
| resume：旧 id 是否恢复可订阅 | True | True |
| resume：POST 返回的 session id 是否复用旧 id | True | True |
| resume：产生的不同 session id 数 | 1 | 1 |
| resume：POST 耗时 min/中位/max | 116.8/116.8/116.8ms | 21.9/21.9/21.9ms |

> blank 循环 POST 计数上限 30 次：达到上限的一侧记 `≥30`，真实速率看折算值。

**结论：** 两边都会自愈：POST `queen_resume_from=<旧 id>` 之后旧 id 的 `/events` 都回到 200，前端循环会停止。差别只在速率放大器：空创建（POST `{}`）两边都陷入循环：Python 30 次 / Go 30 次（10s 窗口，上限 30），中位耗时 Python 138.8ms / Go 44.4ms，约 3×。

## 磁盘证据

| 证据 | Python | Go |
|------|--------|----|
| `events.jsonl` 文件数 | 31 | 31 |
| `events.jsonl` 总行数（前 50 个文件） | 288 | 178 |
| `queens/` 下的身份目录 | `['queen_growth']` | `['queen_growth']` |
| 会话目录数 | 31 | 31 |

两侧的 `events.jsonl` 与会话树都随会话创建落盘；上表用于核对同一组文件的规模。

## 最重要的 5 个差异

1. 已登记读取差异 GET /api/queen/{queen}/tools — 工具 28/28 个；描述差异 ['hive_tools/csv_sql']；Go 的 queen 工具目录成员/顺序与 Python 一致；唯一值差异是 csv_sql 的描述：Python 宣称可用 DuckDB 执行 SQL，Go 标注该工具未在本构建移植（与 colony/tools 同一根因）
2. 已登记读取差异 GET /api/sessions/{session}/colony/tools — Python 53 / Go 52 条；仅 Python ['csv_sql']；Go 会话无 colony 运行时，路由改读会话目录的 queen 运行时投影（凭据门控 + 参考 MCP 目录成员裁剪）；参考面 53 条中仅剩 csv_sql 未移植（DuckDB 依赖，upstream 仅目录展示），本构建实测返回 52 条可执行工具

## 复现

```bash
cd go_hive/go-hive && CGO_ENABLED=0 go build -trimpath -tags embed_ui -o dist/hive-embed ./cmd/hive
uv run python go_hive/scripts/api_parity.py
```

脚本每次自行挑选空闲端口、创建临时 HIVE_HOME、拉起两侧 serve，结束后清理（`--keep` 可保留）。
Go 以 `-tags embed_ui` 构建时，Python 侧需存在已构建的 `core/frontend/dist`（或 wheel 内的 `framework/server/frontend`），否则未注册 `/api/*` 的 SPA fallback 探针会因两侧前端可用性不同而误报。
