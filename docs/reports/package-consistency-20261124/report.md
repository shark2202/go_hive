# Python `hive` ↔ Go `go_hive` 逐源码包一致性审计

- 日期：2026-11-24
- 基线：`main@fa2c1475`；Python `aden-hive 1.0.15`；Go `1.0.27-go.1`（upstream 1.0.15）
- Python 面：`core/framework/**`（`core/hive` 为公开再导出）+ `tools/src/**`
- Go 面：`go_hive/go-hive/internal/**` + `cmd/**` + `frontend/**`
- 方法：逐包读双方公开符号/常量/默认值/状态机/序列化/错误路径，以两侧测试与契约（`contracts/*.json`、`docs/*-diff.md`）为交叉证据；已登记且有意保留的差异不计为新发现。
- 证据标记：✅ = 主控本轮复核过两侧代码；◇ = 分包代理核查（给出 file:line，主控未逐行复核）。

## 0. 一页总表

| Python 包 | Go 包 | 判定 | 关键差异（详见 §2） |
|---|---|---|---|
| agent_loop/** | internal/agentloop + visionfallback | **功能缺口 7 + 语义偏差 3** | P0-14~18、A1/A2/A5-A9 |
| llm/** | internal/llm | **功能缺口** | thinking_blocks/StreamErrorEvent/402/订阅头/缓存尾块/断流语义 |
| pipeline/** | internal/pipeline | 功能缺口+登记 | skill 热更、凭据解析、accounts_prompt、MCP stage |
| schemas/** | internal/schemas | 语义偏差 | datetime 格式、必填校验、0 值归一化 |
| config.py | hiveconf/hivehome/server | 语义偏差 | HIVE_HOME 缓存、JSONInt 严格性、RuntimeConfig 聚合 |
| rate_limiter.py | ratelimit | 一致（Go 扩展） | halt_campaign omitempty |
| observability/logging.py | logging | 登记差异 | JSON/human 格式、trace 上下文 |
| host/colony_runtime,worker,worker_profiles, ... | colony + host + tracker | **主体一致，9 处偏差（3 高）** | P0-1/2/19/20、A21-A26 |
| host/event_bus,event_log,triggers,webhook,playbook,health,resources,logs | eventbus/triggers/playbook/runtimehealth/resources/runtimelogs | **一致+2 处未登记** | `cpu_pct` 恒 0、darwin 内存口径、cron 5 年 horizon |
| agents/queen/** | queen + memory + soul | queen 一致；memory/soul 6 处偏差 | P0-21/22、A27-A29 |
| credentials/** | credentials | **功能缺口** | env-only key 不解析、本地保存不健康检查、权限/索引语义 |
| skills/** | skills | 主体一致，4 处语义差 | A30 |
| loader/** | agents + mcpregistry + cli | 主体一致，7 处语义差 | P0-9、A31-A33 |
| server/**（会话/事件骨架） | server + session + sessionreport | 待补（分包代理截断） | 路由已全部接线 |
| server/**（queen/cred/soul/... 路由族） | server routes_* | **功能缺口** | 3 个 hook 未接线、queen session 过滤、scaffold、排序 |
| storage/** | storage | 一致 + 权限/写盘边界差 | A36 |
| tasks/** | tasks | 一致 + 非法 status 分叉 | P0-10 |
| maintenance/** | maintenance | 一致 | 4 文件对应 |
| sentinel/** | sentinel | 一致（路由 hook 缺） | A16 |
| global_db/** | globaldb | 一致（CLI 缺） | A41 |
| testing/** | quality/toolgolden/llmjudge | 7/8 未移植 | Python 测试框架整体缺位 |
| tracker/decision_tracker.py、host/stream_runtime.py | schemas/decision,run | 已登记未移植 | 数据模型在、写入器缺；loop 不消费 |
| utils/** | atomicfs/pyenv | 1 移植 + 2 未移植 | `drop_launcher_pythonhome`、`TaskRegistry` |
| tools/**、tools/src/** | tools + senders/channels/... | 核心一致；集成返回形状 + PDF 缺口 | P0-8、A34/A35 |
| core/hive 公开 SDK | 无 | **结构缺口** | Go 全在 internal，不可被衍生项目 import |
| core/frontend/** | go-hive/frontend | 功能等价；4 处非 i18n | A39 |

## 1. 差异总汇（按严重度）

> 登记状态口径：`未登记` = `alignment-differences.md` 与专项矩阵/契约中均未找到；`已登记:X` = 已有书面登记但差异仍存在。证据标记见页首。

### 1.1 高严重度（用户可见 / 数据安全 / 核心语义）

| # | 面 | 差异 | 登记状态 | 证据 |
|---|---|---|---|---|
| P0-1 | Colony | worker 未调 `report_to_parent` 却正常退出：Python 合成 `partial` + `no_explicit_report`，Go 记 `completed/success` | 未登记 | `worker.py:640-668` vs `colony/runtime.go:1318-1326` ✅ |
| P0-2 | Colony/Tracker | `scope='global'` 四个执行器（含 queen）全返回“无 global DB”，但工具 schema 仍枚举 global；云团队库不可用且误导 | 未登记 | `tracker/tools.go:834-898` vs `tools/tracker_tools.py:142-300` ✅ |
| P0-3 | Server | `/api/messages/classify`、`classify-colony` 生产态恒 500：`MessageRouteDeps.BuildLLM` 未接线 | 未登记 | `app.go:228`、`routes_messages_extra.go:175-181` ✅ |
| P0-4 | Credentials | env-only key：Go adapter 仅加密 store，`hive-cred`/工具返回 not_found（Python composite encrypted+env） | 未登记 | `credentials/adapter.go:166-172`、`cli/cred.go:25` ✅ |
| P0-5 | Credentials | 本地保存恒 `run_health_check=false`：status 恒 active、identity 空、valid/message 恒 null | 未登记 | `routes_credentials_local.go:182-188`、`local.go:106-150` ✅ |
| P0-6 | Server | `RefreshQueenIdentity`、`ValidateProviderKey` 未接线：改 profile/persona 不重建活跃身份；PUT /llm 不校验密钥 | 未登记 | `app.go:286-291`、`routes_queens.go:434,580,788` ✅ |
| P0-7 | Server | `queenLiveDM` 未排除 `channel`/`superseded`：POST /session 可把频道会话当 live DM；/session/new 会 park 频道会话 | 未登记 | `routes_queens_sessions.go:25-31,319`、`session.go:86,153,165` ✅ |
| P0-8 | Tools | `pdf_read` 接受 `password` 参数却直接报“不支持解密”（Python pdfplumber 可解密） | 未登记 | `pdf/pdf_read.go:129`、`pdf/doc.go:21` ✅ |
| P0-9 | MCP | Go 写 `last_fetched` 无时区；Python `is_index_stale` 用 aware/naive 相减抛 TypeError 且未捕获 → **共享 HIVE_HOME 时 Python 崩** | 未登记 | `mcpregistry/registry.go:875` vs `mcp_registry.py:590-596` ✅ |
| P0-10 | Tasks | `task_update` 非法 status：Go 直落盘；Python 校验失败，读回时整份 tasks.json 判损坏 → 跨实现任务列表消失 | 未登记 | `tasks/session_tools.go:528` vs `tasks/tools/session_tools.py:517` ◇ |
| P0-11 | LLM | 推理块被丢弃：`ThinkingBlocks` 无生产者；需回传签名的推理模型可能 400 | 未登记 | `stream_anthropic.go:283-286`、`stream_events.go:57` ✅ |
| P0-12 | LLM | 非 2xx 无 `StreamErrorEvent.error_type/upstream_status`；`EmitPaymentRequired` 无调用点 → 402 无 SSE、前端无法分类/弹升级 | 部分（event:payment_required 在 coverage-registry 标 partial） | `stream_openai.go:140-164`、`eventbus/emit.go:94` ✅ |
| P0-13 | LLM | Claude Code 订阅缺 billing/anthropic-beta/UA；Codex 无 Responses 桥 | 未登记 | `request_shape.go:157-162`、`transport.go:220-229` ✅ |
| P0-14 | AgentLoop | replay 断路与豁免表全缺：正常 `terminal_job_logs` 轮询 5 次被 park；重复失败副作用 ×N | 已登记:runtime-elements-gap-matrix A1/A2 | `types.py:295-329`、`agent_loop.py:5457-5520` vs 全仓无 replay | ◇ |
| P0-15 | AgentLoop | 工具超时探活未接进 loop：挂死 MCP 连接不回收 | 未登记（E 级“语义未验”未单列） | `tool_result_handler.py:489-575` vs `tools/execute.go:151,250-330` 零调用 ◇ |
| P0-16 | AgentLoop | mid-turn prune 与截图驱逐未执行（helper 在、无调用点） | 未登记 | `agent_loop.py:6026,6067` vs `conversation.go:788,872` 零调用 ◇ |
| P0-17 | AgentLoop | 空响应被当完成回合；`EMPTY_RESPONSES` 无生产者 | 未登记 | `agent_loop.py:2455-2540` vs `worker_stall.go:127-201`、`park_reason.go:25` ◇ |
| P0-18 | AgentLoop | silent tool nudge 未移植：连续多轮工具无文本不再自我纠正 | 未登记 | `agent_loop.py:2694-2715` vs 全仓无 `silent_tool` ◇ |
| P0-19 | Colony | `SpawnBatch` 先 `UnblockDispatch`：停摆中仍可 spawn 存活 worker | 未登记 | `colony_runtime.py:1103-1114` vs `colony/runtime.go:716` ◇ |
| P0-20 | Colony | profile 的 integrations（凭据 alias）、browser_profile、无凭据 MCP 过滤未应用 | 未登记 | `colony_runtime.py:1678-1691,1719` vs `colony/runtime.go:453-478` ◇ |
| P0-21 | Memory | 反思提示缺三段规则（author/learned/confirmed 维护、owner 不可改、删除留理由），短缺约 430B | 测试标 Parity-exempt，docs 未登记 | `reflection_agent.py:566-571,605-607` vs `memory/reflection.go:555-645` ◇ |
| P0-22 | Soul | probes 无 `<recalled_memories>` 注入；每日反思模型槽恒 chat provider（Python 用 worker_llm） | 未登记 | `soul_probes.py:55-75,102-104`、`soul_reflection.py:642-650` vs `soul/probes.go:121-163`、`loader_soul_daily.go:37-43` ◇ |

### 1.2 中低严重度

| # | 面 | 差异 | 登记状态 | 证据 |
|---|---|---|---|---|
| A1 | AgentLoop | queen 工具预算：Python 150（独立）/500（colony） vs Go 固定 30/50 | 已登记:limits-surface D3 | `agent.py:20-36` vs `loop_config.go:155-157` ✅ |
| A2 | AgentLoop | queen 迭代上限：Python 999999 vs Go 每回合 50；开场事件仍报 999999 | 已登记:limits-surface D1 | `queen_orchestrator.py:1616` vs `chat_memory_wiring.go:64` ✅ |
| A3 | AgentLoop | 压缩缺 0a 超大用户消息截断、失败熔断 | 已登记:alignment-differences §5（microcompact/prune 部分） | `compaction.py:332-512` vs `loop.go:370-416` ✅ |
| A4 | AgentLoop | 工具结果预览纯字符截断、无 JSON 元数据；小结果不落盘 | 已登记:limits-surface D5/D6 | `tool_result_handler.py:238-330` vs `tool_result_spillover.go:72-114` ✅ |
| A5 | AgentLoop | doom-loop 粒度：Python turn 级指纹窗口+分流；Go 单调用 streak warn3/park5，且 escalate 无 queen/judge 守卫 | 已登记:gap-matrix A3（粒度）；escalate 守卫未登记 | `stall_detector.py:77` vs `doom_loop.go:61,108,178`、`loop.go:991-997` ◇ |
| A6 | AgentLoop | judge `output_keys` 隐式 RETRY 门缺失；Level 0 skip_judge 语义差 | 已登记:gap-matrix A4/A5 | `judge_pipeline.py:96-143` vs `judge.go:99,119` ◇ |
| A7 | AgentLoop | reminder 顺序/归属：memory 在 turn_context 前（Py）vs 后（Go）；Sentinel 源在独立 hub | 未登记 | `agent_loop.py:919-937` vs `chat_reminders.go:203-227`、`sentinel_runtime.go:129` ◇ |
| A8 | AgentLoop | GoalContext 进入静态系统提示，colony prompt 双份且异文 | 未登记 | `agent_loop.py:6313` vs `prompting.go:140,168`、`loop.go:474` ◇ |
| A9 | AgentLoop | 工具输入 `input_data` 键序排序 vs 插入序 | 未登记 | `agent_loop.py:6300-6315` vs `loop.go:441-470` ◇ |
| A10 | LLM | 缓存：`system_dynamic_suffix` 未拆 cache_control 静态前缀 | 未登记 | `litellm.py:398-443,2191-2195` vs `complete.go:173-179` ◇ |
| A11 | LLM | 断流无 finish_reason：Py 不产 Finish，Go 合成 `Finish(stop="")`；流瞬态重试 3 次 vs 仅 429/空响应 | 未登记 | `litellm.py:3242-3339` vs `stream_openai.go:296-317` ◇ |
| A12 | LLM | Completion 无 `Credits`，turn 事件 credits 恒 nil；OpenRouter compat 构造器无调用点；Gemini `<tool_code>` 无提取 | 未登记 | `litellm.py:754-830,2941-2950` vs `llm.go:50-67`、`request_shape.go:99-127` ◇ |
| A13 | Resources | `cpu_pct` 恒 0；darwin avail/used 口径偏离 psutil；取整半偶 vs 半上 | 未登记 | `resources.go:111,356`、`mem_darwin.go:64-45` vs `runtime_resources.py:163-183` ✅ |
| A14 | Triggers | cron 5 年 horizon：超长 gap 少计 count/丢 next_due | 未登记 | `triggers/cron.go:9,97` ◇ |
| A15 | Credentials | 权限/索引：Go 0700/0600+原子写 vs Python umask 0755/0644+非原子；index 损坏语义相反 | 未登记 | `storage.go:115-128,152,297-313` vs `storage.py:174-183,290-313` ◇ |
| A16 | Server | `RefreshListeners` 未接线：PUT sentinel notifications 后不启动监听 | 未登记 | `app.go:267-271`、`routes_sentinel.go:292` ✅ |
| A17 | Server | colony scaffold 额外创建 `skills/`、`runs/`、`triggers.json`；queen-mail/correspondents 按 id 排序非配置序 | 未登记 | `routes_colonies.go:451-476`、`claude_code_queens.go:73` ◇ |
| A18 | Pipeline | skill watcher 缺失、凭据解析无 Antigravity、`accounts_prompt` 留空、MCP stage 不改变 worker 工具面 | 未登记 | `stage_skill_registry.go:92-95`、`stage_llm_provider.go:125-158`、`stage_credential_resolver.go:36-69`、`colony/trigger.go:160-190` ◇ |
| A19 | Schemas | datetime UTC RFC3339Nano vs 本地 isoformat；缺必填校验；显式 0 被归一化；Run.started_at null | 未登记 | `types.go:19-24`、`goal.go:28-35`、`decision.go:81-83`、`run.go:280-311` ◇ |
| A20 | Config | HIVE_HOME 缓存/展开语义；JSONInt 只认整数（8192.0/true 回退）；无 RuntimeConfig 聚合（temperature 默认未进请求） | 未登记 | `home.go:17-30`、`config_slots.go:385-394`、`config.py:1473-1483` ◇ |
| A21 | Colony | `failed/stopped` 报告缺 `tool_calls_used/budget_limited/...` 且全路径无 `tokens_used` | 未登记 | `worker.py:716-759` vs `colony/runtime_publish.go:50-90` ◇ |
| A22 | Colony | 超时等待：Py 强停并取 `_result`+末条摘录；Go 仅合成 failed/timeout，worker 仍在跑 | 未登记 | `colony_runtime.py:2222-2255` vs `colony/runtime.go:805-844` ◇ |
| A23 | Colony | resume 不查 janitor 墓碑、不接 queen tools 覆盖；guidance 以普通消息写入 | 未登记 | `colony_runtime.py:1910` vs `colony/resume_workers.go:76` ◇ |
| A24 | Colony | worker 系统提示多一句 hive-cred 安装说明，非逐字 | 未登记 | `worker_definition.py:190` vs `colony/worker_definition.go:79` ◇ |
| A25 | Colony | `WorkerScheduler` 死代码（无生产引用），双排队模型漂移风险 | 未登记 | `colony/scheduler.go:92` ◇ |
| A26 | Worker | Go 固定 `StallDetectionThreshold=999`（关闭响应相似度守卫）；Python worker 用 3 | 未登记 | `worker_loop_config.go:63` vs `types.py:75` ✅ |
| A27 | Memory | 反思回放无 `now` 参数，恒 `time.Now`（测试不可控时基） | 未登记 | `reflection_agent.py:725-785` vs `memory/reflection.go:647,721` ◇ |
| A28 | Memory | BM25 文档长度：Py 字符数 vs Go 词元数（排序可能分叉） | 已登记:memory-notes-parity §Residuals | `turn_index.py:200` vs `recall_counts.go:49-55` ◇ |
| A29 | Soul | 每日首跑：Py 先 sleep 120s，Go 启动即跑一次 | 未登记 | `soul_reflection.py:675` vs `reflection_run.go:236-249` ◇ |
| A30 | Skills | watcher 未实现；时间戳 `+00:00` vs `Z`；`skill_files=""` 严格度；安装名越界 Go 加固 | 未登记 | `manager.py:306-352`、`overrides.py:90`、`skill_writer.py:86` vs 对应 Go 文件 ◇ |
| A31 | Skills/Agents | worker 排除集 Go 多排 `tasks`；Go spec 扩展 YAML/对象形 tools/node_type；description 非字符串 Go 整份解码失败 | 未登记 | `agent_loader.py:1321-1375` vs `agents/agent_spec.go` ◇ |
| A32 | MCP | dict 形 `mcp_servers.json` 顺序与 registry 列表顺序：Py 文件/插入序 vs Go 排序 → 跨 server 同名工具归属可能相反 | 未登记 | `tool_registry.py:696-699`、`mcp_registry.py:466-469` vs `mcp_registry.go:177-191`、`registry.go:636` ◇ |
| A33 | MCP | 协议版本固定 `2025-06-18` 且忽略服务端；SSE 探活恒 true；错误文案不同；catalog 多 `server_tool` | 未登记 | `mcp_client.py:418-422,1082-1109` vs `mcp_client.go:727-739`、`mcp_sse.go:175-183` ◇ |
| A34 | Tools | 6 模块 158 actions 的成功体/错误形状不同（github/slack/telegram/airtable/trello/stripe），未进任何契约 | 未登记 | `github_tool.py:100,1314` 等 vs `rest.go:367,629,644`等 ◇ |
| A35 | Tools | `csv_append` total_rows 计算与扩展名校验顺序不同 | 未登记 | `csv_tool.py:38,177` vs `local_time_csv.go:50,140` ◇ |
| A36 | Storage | 4 类文件 Py 0600 vs Go 0644（reminder_state/.pruned/last_janitor_report/server.lock） | 未登记（storage-doc §9.1 未收录） | `utils/io.py:18`、`janitor.py:73,173`、`retention.py:1033` vs Go 对应 ◇ |
| A37 | Storage | 整数 env 未复用 int() 语义：下划线/空白值 Py 生效、Go 回落 | 未登记 | `reminders.py:47`、`config.py:1541` vs `reminders.go:24`、`maintenance/config.go:146` ◇ |
| A38 | Storage | `goal=""` 二次 create 清锚、`_internal` 过滤 truthiness、写盘失败误报 not found、sentinel id `__invalid__` 折叠 | 未登记 | `session_tools.py:415-421`、`store.py:317-329,582-596`、`sentinel/store.py:113,205` vs Go 对应 ◇ |
| A39 | Frontend | 4 处非 i18n 语义差：ghost 路由（Py 永久 Connecting vs Go not-found）、refresh 返回 Promise、侧栏空态、问候 fallback；7 个 i18n 缺键 | 未登记（文档“63 全 i18n”不成立） | `colony-chat.tsx:315-321,2287` vs Go 对应；`home.tsx:452,456` ◇ |
| A40 | 云端 | `streamtoken_refresh.py` 无 Go 实现（HIVE_CLOUD_BASE 模式） | 未登记（out_of_scope 列表有） | `server/app.py:1069` ✅ |
| A41 | 云 CLI | `python -m framework.global_db.cli` 6 子命令无 Go 命令 | 已登记:gap-matrix C9 | `global_db/cli.py` ✅ |
| A42 | 公开面 | Go 无 `hive` 公共 SDK（全 internal） | 未登记 | `go.mod`/目录 ✅ |
| A43 | Windows | `drop_launcher_pythonhome` 无 Go 对应 | 未登记（module-inventory unported） | `utils/python_env.py` ✅ |
| A44 | 测试框架 | `framework.testing` 7 文件未移植（仅 llm_judge） | 已登记:module-inventory unported | `core/framework/testing/**` ✅ |

> 主控复核（✅）覆盖：P0-1/2/3/4/5/6/7/8/9/11/12/13、A1-A4、A13、A16、A26、A36 的代码锚点；其余 ◇ 为分包代理结论，主控抽查了对应文件存在性与关键行。


## 2. 分包详情

### 2.1 llm ↔ internal/llm —— **功能缺口**

| # | 类型 | Py 锚点 | Go 锚点 | 差异与影响 |
|---|---|---|---|---|
| 1 | 功能缺口 | `litellm.py:3534-3541,3611-3618` | `stream_openai.go:140-164`、`stream_anthropic.go:92-104`、`eventbus/emit.go:94` | 非 2xx 直接返 error，不产 `StreamErrorEvent(error_type/upstream_status)`；`EmitPaymentRequired` 全仓无调用 → 402 无 SSE，前端无法分类/弹升级 ✅ |
| 2 | 功能缺口 | `litellm.py:3159-3182,3326-3338` | `stream_anthropic.go:283-286`、`stream_events.go:57` | thinking_blocks 被丢弃，`FinishEvent.ThinkingBlocks` 无生产者 → 需回传签名的推理模型可能 400 ✅ |
| 3 | 功能缺口 | `litellm.py:2941-2950,3489-3515` | `request_shape.go:99-127` | OpenRouter tool-compat 构造器无调用点；Gemini `<tool_code>` 文本工具调用无提取 |
| 4 | 功能缺口 | `litellm.py:531-566,1544-1549,1876-1889` | `request_shape.go:157-162`、`transport.go:220-229` | Claude Code 订阅缺 billing/anthropic-beta/user-agent；Codex 无 Responses 桥 ✅（头缺失） |
| 5 | 语义 | `litellm.py:754-830,1955` | `llm.go:50-67`、`chat_turn_emitter.go:243-247` | Completion 无 Credits，turn 事件 credits 恒 nil |
| 6 | 语义 | `litellm.py:398-443,2191-2195` | `complete.go:173-179`、`transport.go:649-696` | `system_dynamic_suffix` 未拆 cache_control 静态前缀 |
| 7 | 语义 | `litellm.py:3242-3339` | `stream_openai.go:296-317` | 无 finish_reason 断流：Py 不产 Finish，Go 合成 `Finish(stop="")` |
| 8 | 语义 | `litellm.py:1259-1299,3587-3596` | `stream_openai.go:125-184` | 流瞬态错误 Py 重试 3 次，Go 仅 429/空响应 |

一致：stream event 类型/字段、429 退避/Retry-After、KeyPool、key_check 表/状态码、model_catalog.json 字节一致。

### 2.2 pipeline ↔ internal/pipeline —— **登记差异 + 功能缺口**

- skill watcher：Py 启 watcher（`skill_registry.py:52`），Go 仅按需 Reload（`stage_skill_registry.go:92-95`）。
- 凭据解析：Py `get_api_key` 含凭据库/订阅/Antigravity（`llm_provider.py:73-93`）；Go stage 仅 api_keys/literal/env（`stage_llm_provider.go:125-158`），注释称由 MainSlotProvider 承担。
- `accounts_prompt`：Py 产出（`credential_resolver.py:45-49`），Go 留空（`stage_credential_resolver.go:36-69`）。
- MCP stage：Py 应用到 worker 工具面（`colony_runtime.py:640-669`），Go 明确不应用（`colony/trigger.go:160-190`）。
- 一致：阶段排序/短路/transform、cost_guard 阈值与文案、input_validation 的 isinstance 语义、run_post 吞异常继续。

### 2.3 schemas ↔ internal/schemas —— **语义偏差**

- datetime：Py 本地 `datetime.now().isoformat()`（无偏移）；Go UTC RFC3339Nano（`types.go:15-24` vs `run.py:39,77`）✅。
- 必填校验：Go 缺 Pydantic 必填（Goal.id/metric/target、Constraint.id、goal/nodes/edges/entry_node）（`goal.go:28-35`、`agent_config.go:305-327`）。
- 显式 0 归一化：confidence 0→0.5、max_iterations 0→30、priority 0→1（`decision.go:81-83`、`agent_config.go:112-117`）。
- 缺 `started_at` 的 Run：Py 取 now，Go 输出 null（`run.go:280-311`）。
- 一致：extra=allow↔Extra、computed 字段、data_buffer↔memory 别名、Checkpoint 时间（两侧本地微秒）、Goal 0.9 加权。

### 2.4 config ↔ hiveconf/hivehome/server —— **语义偏差（键表已登记）**

- `HIVE_HOME`：Py import 时缓存 + expanduser；Go 每次 Resolve + Abs（`config.py:42-49` vs `hivehome/home.go:17-30`）。
- 数值读取：Py 直接返回 JSON 原值（float/bool 可用）；Go `JSONInt` 只认整数，`8192.0/true` 回退 catalog/默认（`config_slots.go:385-394`、`hiveconf.go:55-75`）✅。
- 无 RuntimeConfig 聚合：Go 缺 `temperature=0.7` 等默认进请求体（`config.py:1473-1483`）。
- 一致：137 键/131 aligned（登记）、BOM/尾随数据/损坏回落、aux/max tokens 公式、endpoint→api_keys→literal→credential→env 键序。

### 2.5 rate_limiter ↔ ratelimit —— **一致（Go 扩展）**

- `halt_campaign` 为 omitempty：hourly/too_fast 响应缺该键，Py 显式 false（`rate_limiter.py:235-241` vs `ratelimit/rate_limiter.go:316-328`）。
- retry_after_seconds 取整半偶 vs 远离零，边界差 0.1。
- 一致：8 组限值/ceiling、SQLite schema/WAL/busy_timeout、判定顺序、env>config>default。

### 2.6 logging ↔ internal/logging —— **登记差异**

- `observability-surface-diff.md §3`：JSON/human 格式、`[LEVEL]`、trace 上下文、ring 分流在 Go 缺失。
- 摘要 `text_chars` 字符 vs 字节（非 ASCII 不同）。
- 一致：`hive-server.log` 路径/20MiB×3/`HIVE_NO_FILE_LOG`、行首时间戳、均不输出完整密钥。

### 2.7 eventbus / triggers / playbook / health / logs —— **一致 + 2 处未登记**

| # | 面 | 差异 | 级别 |
|---|---|---|---|
| 1 | resources | `cpu_pct` 恒 0（未采集 cpu_times）；darwin avail/used 口径偏离 psutil；取整半偶 vs 半上 | 中 ✅ |
| 2 | triggers | cron 5 年 horizon：超长 gap 少计 count/丢 next_due | 低 |

- eventbus：77 EventType 名称/值逐字一致；订阅并发 10/超时 15s、seq+1000 环缓冲、sticky LOOP_STATE、append-only 重开、events_policy 11 类型、snapshot 14 键一致；差异：worker 日志写入门槛（Go 有 resolver 即写）、快照 flush 多 execution_completed/failed、`get_history(limit<0)` 不截断。
- SSE：live 34/34、replay 17/17、history 42/42；仅 stop 尾 1 帧 `loop_state_changed` 差（非契约）。
- triggers/webhook：missed cron/interval 数学、响应码 202/404/405/400/401、≥1MiB→400、批合并单 stamp 一致；登记形态差（JSON 空格/编码、task 空白判断、map 遍历序）。
- playbook：结构差异已登记（Py 进程内 exec vs Go 外部解释器+行协议+900s），语义逐项一致。
- runtimehealth：12 条 marker、degraded/healthy/snapshot 逐字。
- runtimelogs：5 模型字段序/默认、目录布局、坏行跳过、summary tmp→rename、attention 5 阈值、llm_debug 门控一致；微差空 error `""` vs null、contentHash 转义/浮点字面、时间戳秒级（已登记）。

### 2.8 credentials ↔ internal/credentials —— **功能缺口**

| # | 差异 | Py | Go | 级别 |
|---|---|---|---|---|
| 1 | env-only key 不解析：Go adapter 仅加密 store，`hive-cred`/工具返回 not_found（Py composite encrypted+env） | `store_adapter.py:815-829` | `adapter.go:166-172`、`cli/cred.go:25` | 高 ✅ |
| 2 | 本地保存不跑健康检查：Go 硬编码 false → status 恒 active、identity 空、valid/message 恒 null | `routes_credentials.py:734-749` | `routes_credentials_local.go:182-188`、`local.go:106-150` | 高 ✅ |
| 3 | 目录/文件权限 0700/0600 vs umask 0755/0644 | `storage.py:174-183` | `storage.go:115-128` | 中 |
| 4 | index.json 损坏：Py 返回空骨架/吞写失败；Go 从 .enc 重建/上抛写失败 | `storage.py:290-352` | `storage.go:297-382` | 中 |
| 5 | 未知顶层字段 Pydantic extra 保留 vs Go 结构体丢弃 | `models.py:59,144` | `models.go:227-243` | 中低 |
| 6 | `.enc` 非原子写/无锁 vs Go 原子写+indexMu | `storage.py:196,309` | `storage.go:68,152,366` | 低 |
| 7 | Aden 错误归一：Py 原生异常 vs Go `AdenClientError` | `aden/client.py:298-324` | `aden_client.go:526-577` | 低 |
| 8 | 缺 `validate_account`；browse identity 顺序排序 vs 插入序 | — | `local.go`、`catalog.go:46` | 低 |

一致：118 spec（过滤后 114）、18 字段映射/默认、check-agent 14 字段+两阶段+alternative_group、健康检查器 42/42、key_storage 路径/权限/优先级、resolve 顺序/模板语法/hive-cred 三子命令与退出码。

### 2.9 server 路由族 —— **功能缺口（hook 未接线）**

- 已接线族：credential/soul/local/soul-probe/runtime-logs/channel/prompt/memory/message/maintenance/event/app-extra/browser/models/tasks/reminders/colony-worker/worker/sentinel/execution/colony/colony-tools/queen/queen-tools/skills/queen-mail/claude-code（`app.go:186-332`）✅。
- 未接线 hook：
  - `MessageRouteDeps.BuildLLM` → `/api/messages/classify`、`classify-colony` 恒 500（`app.go:228`、`routes_messages_extra.go:175-181`）✅。
  - `QueenRouteDeps.RefreshQueenIdentity`、`ValidateProviderKey` → 改 profile/persona 不重建活跃会话；PUT /llm 不校验密钥（`app.go:286-291`、`routes_queens.go:434,580,788`）✅。
  - `SentinelRouteDeps.RefreshListeners` → 保存通知配置后不启动入站监听（`app.go:267-271`、`routes_sentinel.go:292`）✅。
- 语义差：`queenLiveDM` 未排除 channel / superseded → POST /session 可能返回频道会话为 live DM；/session/new 会 park 频道会话（`routes_queens_sessions.go:25-31,319` vs `routes_queens.py:632-635,869`）✅。
- scaffold 额外创建 `skills/`、`runs/`、`triggers.json`；claude/correspondents 按 id 排序而非配置序。
- 一致：路由集/方法 0 缺失（cred 213、soul 218、channel 225、prompt 226、memory 227、message 228、maintenance 230、sentinel 267、colonies 277、colony-tools 282、queen 286、queen-tools 292、queen-mail 327、claude 332、logs 224）；状态码/键集/错误串抽样一致；queen tools snapshot 九键、credentials 409/503、soul 状态、import 204/201/409、channels 三态一致。

### 2.10 frontend ↔ go-hive/frontend —— **功能等价，4 处非 i18n 语义差**

- 文件面：Python 233 个源文件，Go 全部包含，无 py-only；Go 多 16 个文件（i18n 实现/中文词条/新测试）。
- 内容面：233 个共有文件中 170 个逐字节一致，63 个有差异；抽查 `ChatPanel.tsx`（1021 行 diff）为 `useI18n()` + `t("原文")` 包装，无逻辑变化。
- **A39（未登记，文档“63 全 i18n”不成立）**：
  - ghost 路由：Python 未知 `/colony/<id>` 一次 fire-and-forget + 需 `!loading` 才渲染，永久 Connecting（`colony-chat.tsx:315-321,2287`）；Go 有 settled/pending 状态机，渲染 not-found（`colony-chat.tsx:325,349-361,518-519`）。
  - `ColonyContext.refresh` 返回 `void`（Py）vs `Promise`（Go，契约扩展，调用点忽略）。
  - 侧栏空态：Py 直接“无 colony”，Go 先 Loading。
  - 问候 fallback：Py `"|| there"` vs Go 拆键，语义等价。
  - 7 个 i18n 缺键（home/McpServersPanel）→ 中文界面残留英文。
- API 字面量与 SSE 事件名集合：两侧均 24 个事件名，py-only/go-only 为空；核心逻辑文件 `api/client.ts`、`sessions.ts`、`types.ts`、`hooks/use-sse.ts`、`lib/chat-helpers.ts` 逐字节相同。
- 静态服务：Py `app.py:1214-1238` catch-all+越界防护 ↔ Go `app.go:335,716-758` embed+no-store，语义一致。
- 未复核：zh 翻译质量与动态 label 全覆盖；Go dist 与 src 同步性（未 build）。

### 2.11 colony / host / tracker ↔ internal/colony + host + tracker —— **主体一致，9 处偏差（3 个高严重度）**

- Worker 状态机：Python `worker.py:74-79` 6 态 ↔ Go `colony/scheduler.go:41-52`，逐值一致 ✅。
- Worker loop：Python `DEFAULT_LOOP_CONFIG` 3/1/30/3/200 ↔ Go `worker_loop_config.go:52-90`，逐值一致 ✅。
- 高严重度（详见 §1.1）：
  - **P0-1 无显式报告即成功**：Python `worker.py:640-668` 合成 `partial` + `no_explicit_report`；Go `runtime.go:1318-1326` 直接 `WorkerCompleted` / `publishReport(finalText)` → queen 把“沉默失败”当成功 ✅。
  - **P0-2 global tracker 不可用**：`tracker/tools.go:834-898` 的 `scope='global'` 四执行器恒返回“无 global DB”，schema 仍枚举 global ✅。
  - **P0-19 spawn 自动解封**：Go `SpawnBatch` 先 `UnblockDispatch`（`runtime.go:716`），停摆中仍可 spawn 存活 worker；Python `dispatch_blocked` 拒绝 spawn（`colony_runtime.py:1103-1114`）。
  - **P0-20 profile 绑定未应用**：Python 按 profile 应用 integrations（凭据 alias）、browser_profile、无凭据 MCP 过滤（`colony_runtime.py:1678-1691,1719`）；Go 只打 `ProfileName` 标签（`runtime.go:453-478`）。
- 中低：超时等待语义（Py 强停并取结果 vs Go 合成 failed 后 worker 继续，A22）、报告字段缺 `tool_calls_used/budget_*/output_file/tokens_used`（A21）、resume 不查 janitor 墓碑/不接 queen tools（A23）、worker 提示多一句（A24）、`WorkerScheduler` 死代码（A25）、worker stall=999（A26）。
- 一致抽样：worker.json 工具面、tracker v3 DDL/PRAGMA/触发器/门控、colony binding/metadata/colony_db（含 `playbook_runs` DDL、软删/vacate）、自适应预算算法、stop 级联与 grace。
- 未复核：overseer 注入是否重入 execute、崩溃恢复 7/7、escalation 账本（依赖既有 e2e 登记）。

### 2.12 agents/queen, memory, soul ↔ internal/queen + memory + soul —— **queen 一致；memory/soul 有 6 处偏差**

- queen：13 个 YAML 逐字节一致（67,014 B）✅；8 段提示 + 两相位组合 + credentials + 首轮 identity 逐字；identity 渲染同构；13 人格字段/工具类别同。小差异：preset 空串过滤、avatar 接受目录 vs 常规文件、物化 YAML 用 `Marshal` 而非 `safe_dump`（内容同、字节异）。
- memory：目录布局/文件名/清单、memory_log 五操作 + owner 守卫 + 4KB UTF-8 上限 + log 键序、recall 年龄=最后确认日、selector 提示/补位/三模式/10s、reflection 6/4/worker 与 worker_llm 槽、timeline 抽提参数均一致 ✅。
  - **P0-21**：反思提示缺 author/learned/confirmed 维护、owner 不可改、删除留理由三段（`reflection_agent.py:566-571,605-607` vs `reflection.go:555-645`），短缺约 430B；Go 测试标 Parity-exempt 但 docs 未登记。
  - A27 反思回放无 `now` 参数；A28 BM25 文档长度字符 vs 词元（已登记 memory-notes-parity）。
- soul：存储/字符计数/render/due 门（hour=4、review 待批、1h×3）、soul 提示逐字、QueenProfileSource 去反向依赖一致 ✅。
  - **P0-22**：probes 无 `<recalled_memories>` 注入（`soul_probes.py:55-75,102-104` vs `probes.go:121-163`，全仓无该串）；每日反思模型槽恒 `resolveChatProvider`（`loader_soul_daily.go:37-43`），Python 在 worker_llm 已配时用 worker（`soul_reflection.py:642-650`）。
  - A29 首跑时机：Py 先 sleep 120s，Go 启动即跑一次。

### 2.13 skills / loader / MCP ↔ internal/skills + mcpregistry + agents —— **主体一致，11 处语义差**

- 内置 skill：25 个文件逐字节一致（含契约哈希 229,354B）✅。
- 6 scope/扫描根顺序与 last-wins、解析/frontmatter/visibility、overrides 主开关/preset/tombstone、catalog 排序/phase/5000/300、连接池 acquire/release/health/reconnect/cleanup+30s、默认裸名/首占/覆写 13 用例、max_tools+essential 豁免、resolve 顺序：全部一致。
- skills 差异（A30）：watcher 未实现；时间戳 `+00:00` vs `Z`；`skill_files=""` Py 当空列表、Go 报 must be array；安装名/subdir 越界 Go 加固。
- MCP 差异（A32/A33/P0-9）：
  - **P0-9**：Go `last_fetched` 无时区，Python `is_index_stale` 读 Go 文件抛 TypeError（未捕获）→ 共享 HIVE_HOME 时 Python 崩 ✅。
  - dict 形 `mcp_servers.json` 顺序：Py 文件序 vs Go 按名排序 → 跨 server 同名工具 first-wins 可能相反。
  - registry 列表顺序：Py 插入序 vs Go 字母序。
  - 协议版本固定 `2025-06-18` 且忽略服务端返回；SSE 探活恒 true（Py ping 可判 dead）；catalog 多 `server_tool`；错误文案不同。
- agents 差异（A31）：worker 排除集 Go 多排 `tasks`；Go spec 扩展 YAML/对象形 tools/node_type/顶层 max_tokens/conversation_mode；description 非字符串 Go 整份解码失败。
- 未复核：真实外部 MCP server（登记为外部未验证）；skill/mcp CLI 实机。

### 2.14 storage / tasks / maintenance / sentinel / global_db / testing / utils / cli —— **一致 + 6 处边界分叉**

- storage：9 个 Python 文件 ↔ Go 同名/同职责文件齐全；三代迁移分支/marker/冲突后缀、5 态+highwatermark+archive 三键+claim 五分支、janitor 默认阈值与锁 TTL、sentinel 300s/5 次/hive 通道/token 16 位/四类模板、grid SQL 与 count cache TTL 60 一致；`go test ./internal/storage ./internal/tasks` 通过 ✅。
- **P0-10**：`task_update` 非法 status Go 直落盘；Python pydantic 校验失败，读回时整份 tasks.json 判损坏 → 跨实现任务列表消失（`session_tools.go:528` vs `session_tools.py:517`）。
- A36 权限：`reminder_state.json`/`.pruned.json`/`last_janitor_report.json`/`server.lock` Py 0600 vs Go 0644（storage-doc §9.1 未收录）。
- A37 env：整数 env 未复用 `int()` 语义，下划线/空白值 Py 生效、Go 静默回落。
- A38 小项：`goal=""` 二次 create 清锚、`_internal` 过滤 truthiness、写盘失败误报 not found、sentinel colony id `__invalid__` 折叠。
- maintenance：archive/janitor/retention/cli 四文件均有 Go 对应。
- sentinel：九文件均有 Go 对应；路由侧 `RefreshListeners` 未接线见 §2.9。
- global_db：client/count_cache/grid_query 已移植；`cli.py` 6 子命令未移植（A41）。
- testing：仅 `llm_judge.py` → `internal/llmjudge`；其余 7 文件未移植且无运行时消费者（A44）。
- utils：`io.py::atomic_write` → `internal/atomicfs`；`text.py::humanize_slug` 在 `routes_colonies.go`；`python_env.py`、`task_registry.py` 未移植（A43）。
- CLI：47 个 hive 路径与 hive-cred 4 子命令由 `docs/cli-surface-diff.md` 记录为全对齐；本轮未逐条重放。
- 文档冲突：`observability-surface-diff` 称三级运行日志未移植，与 `storage-contract-diff §8` 及 `internal/runtimelogs` 实存矛盾。

### 2.15 tools / integrations / 额外能力包 ↔ internal/tools + senders + channels + ... —— **一致（按契约）**

- 工具定义：会话面 48/59；description 逐字 48/48；input_schema 归一化 48/48（raw 40/48，8 条纯表示差：数值字面 4 + `session_cwd` 4）。未进会话面的 7 名：`ask_user`（运行时合成）、`collect_result`/`credentials`/`csv_sql`/`search_tools`/`sentinel_setup`/`suggest_colony`（部分为运行时层）。来源：`docs/tool-contract-diff.md §3.1`（round 9 live recheck）。
- integrations：上游 103 模块/865 actions；Go 102 模块/854 actions + senders 9 = 863；唯一缺口 `csv_sql`/`excel_sql`（DuckDB/cgo 有意排除）；impl/spec 854/854 覆盖。分级 A12/B91/C0/D1/E0，无真实第三方凭据验证。来源：`docs/integrations-evidence-audit.md`。
- harness 工具组（terminal/files/charts/memory/hive_core）在 `internal/tools` 有对应；tool tiers/search_tools/deferred 暴露由 `docs/tool-contract-diff.md` 记录（always-on 24 / deferred 72 / unique 39）。
- 额外包：senders（9 个 ESP action，`HIVE_EMAIL_SENDERS` 默认关）、channels、charts（Skia，登记例外）、attachments、browserbridge、lsp、astgrep、claudecode、longmemeval 在 Go 侧均有独立实现；Python 对等物位于 `tools/src` 或缺失（Go-only 扩展）。
- **A34**：6 个声明式 REST 模块、158 actions 的成功体/错误形状不同：Python 常返回 `{success,data}` / `{success,channel,ts,message}` / `count/records/created_time` / `{boards}` 等封装，Go 返回 provider 原始 JSON；telegram 401/403/404/429 文案未特化。
- **A35**：`csv_append` 的 `total_rows` 计算与扩展名校验顺序不同。
- **P0-8**：`pdf_read` 接受 `password` 却直接报“Go port 不支持解密”，Python pdfplumber 可解。
- 计数漂移：deferred 实测 75 vs 文档 72；registry 149→181（文档总表口径过期）。
- 未复核：91 个无凭据集成、真实 MCP server、multipart 上传、分页残余（zoom/gmail/google_docs/google_maps/salesforce/bigquery）。

### 2.16 agent_loop ↔ internal/agentloop —— **功能缺口 7 项 + 语义偏差 3 项**

| # | 差异 | Py | Go | 状态 |
|---|---|---|---|---|
| 1 | replay 断路/豁免全缺：正常轮询被 park、重复失败副作用 ×N | `types.py:295-329`、`agent_loop.py:5457-5520` | 全仓无 `replay` | 已登记 gap-matrix A1/A2，仍开放 |
| 2 | 工具超时探活未接进 loop，挂死 MCP 不回收 | `tool_result_handler.py:489-575` | `tools/execute.go:151,250-330` 零调用 | 未登记 P0-15 |
| 3 | mid-turn prune 与截图驱逐不执行 | `agent_loop.py:6026,6067` | `conversation.go:788,872` 零调用 | 未登记 P0-16 |
| 4 | 空响应被当完成回合，`EMPTY_RESPONSES` 无生产者 | `agent_loop.py:2455-2540` | `worker_stall.go:127-201` | 未登记 P0-17 |
| 5 | silent tool nudge 未移植 | `agent_loop.py:2694-2715` | 全仓无 `silent_tool` | 未登记 P0-18 |
| 6 | doom-loop 粒度：turn 指纹+分流 vs 单调用 streak 3/5 | `stall_detector.py:77` | `doom_loop.go:61,108,178` | 已登记 gap-matrix A3 |
| 7 | judge `output_keys` 隐式 RETRY、Level 0 语义 | `judge_pipeline.py:96-143` | `judge.go:99,119` | 已登记 gap-matrix A4/A5 |
| 8 | reminder 顺序与 Sentinel 源归属不同 | `agent_loop.py:919-937` | `chat_reminders.go:203-227`、`sentinel_runtime.go:129` | 未登记 A7 |
| 9 | GoalContext 进静态提示，colony prompt 双份异文 | `agent_loop.py:6313` | `prompting.go:140,168`、`loop.go:474` | 未登记 A8 |
| 10 | 工具预算 30/50 vs 30×5；迭代 50 vs 999999 | `agent.py:20-36` | `loop_config.go:155-157` | 已登记 limits-surface D3/D1 |

- 一致抽样：Judge J2 重试/fail-open/非瞬态上抛、工具输入 coercion、stream watchdog 600/120/120、visible_error、turn_context、park 原因 11 种、reminder 9 注入点与 footer、n-gram 停滞与游标恢复、LLM 压缩 prompt 逐字、visionfallback 常量/marker/坐标重映射。
- 未复核：prompting 文案逐句、`escalateDoomLoop` 的 queen/judge 自跳过判定。

### 2.17 server（会话/事件骨架） ↔ server + session + sessionreport —— **一致**

- 会话磁盘布局：`meta.json` / `state.json` / `events.jsonl` / `conversations/parts` 两侧一致（`session_manager.py:618,1155,1257` ↔ `session/session.go:164,195-209,263,363`）✅。
- 冷恢复/锁/superseded/phase：Go `session/cold.go`、`session/fork.go`、`server/session_fork_handoff.go` 均有对应；`Session` 结构含 `SupersededBy`/`QueenResumeFrom`/`QueenDir`/`PhaseState`/`Channel()`。
- titles：`clean_title` 包装/后缀/长度、system prompt、meta `title_source` 两侧逐条对应（抽样）✅。
- stall_check：默认 0.5、judge slot、reminder 文案、事件订阅两段一致（抽样）✅。
- SSE/会话端点：既有 `docs/api-contract-diff.md` 记录 105/107 PASS、0 FAIL；`contracts/sse-frames` live 34/34、history 42/42。
- 待补：分包代理结果被截断，session manager 的逐方法（fork/handoff/retire/stop/reap）未逐行复核；`_session_report.py` ↔ `internal/sessionreport` 只做了文件级映射。
- 已发现的路由级问题见 §2.9（不影响会话骨架本身）。

## 3. 已登记例外（非新发现）

- 浏览器渲染字节（Skia vs PIL）、字体度量、dpr。
- EventBus 异步派发、SSE Go 每回合信封、工具输出 golden 12 例外。
- playbook 外部解释器 + 900s 守护、croniter 子集、webhook 形态微差。
- oauth2 平台 provider 4 模块、Aden 云端 token 拉取、channels 宿主、Windows 实机。
- 版本双轨、recall JSON 索引、decision/run 数据模型无写入器、stream_runtime 未移植。

## 4. 建议修复优先级

**P0（用户可见回归 / 数据安全，建议先修）**

1. P0-1 无显式报告即成功：Go 应按 Python 合成 `partial` + `no_explicit_report`，否则 queen 验收被“沉默失败”误导。
2. P0-2 global tracker：接云 DB 或从 schema 移除 `scope='global'`，不能“可用但恒失败”。
3. P0-3/6/7 Server：接 `BuildLLM`、`RefreshQueenIdentity`、`ValidateProviderKey`；`queenLiveDM` 排除 channel/superseded。
4. P0-4/5 Credentials：adapter 增加 env fallback；本地保存接健康检查器。
5. P0-9 MCP `last_fetched` 时区：写 `+00:00`/UTC，避免 Python 读 Go 文件崩溃。
6. P0-10 task status 校验：拒绝非法值，避免跨实现 tasks.json 损坏。
7. P0-11/12/13 LLM：thinking_blocks 回传、StreamError error_type、402 payment_required、Claude Code/Codex 订阅头。
8. P0-8 PDF 加密：要么实现解密，要么把 `password` 从 schema 移除，不能“接受但必败”。

**P1（执行语义/协议）**

9. P0-14~18 AgentLoop：补 replay 断路/豁免（已有 P0 登记）、工具超时探活、mid-turn prune/截图驱逐、空响应 park、silent nudge。
10. P0-19/20 Colony：spawn 前尊重 stop/dispatch_blocked；应用 profile integrations/browser/无凭据 MCP 过滤。
11. P0-21/22 Memory/Soul：补反思提示三段规则与 `<recalled_memories>` 注入；每日反思按 worker_llm 选模型。
12. A1/A2 queen 预算与迭代：改回 Python 口径，或在 alignment 总表明确登记“更紧的 Go 策略”。
13. A3 压缩补 0a 截断与失败熔断（prune/microcompact 已登记）。
14. A34 集成返回/错误形状：为 158 个 action 建契约或统一封装。

**P2（一致性与可观测性）**

15. A4 工具结果预览 JSON 元数据；A13 cpu_pct/darwin 内存口径。
16. A26 worker stall=999、A28 BM25 文档长度、A32/A33 MCP 顺序/探活、A39 前端 ghost 路由。
17. A36/A37 权限与 env 解析；A40/A41/A42/A43 云 CLI、公开 SDK、Windows PYTHONHOME。

## 5. 未验证

- 91 个第三方集成、真实 MCP server、真实订阅端点、真实 Aden/Google/HubSpot 往返。
- Windows 权限/Chmod、Darwin 真机 RSS、webhook 1MiB 边界实跑。
- 前端 zh 翻译质量与动态 label 全覆盖；Go dist 与 src 同步性。
- SSE stop 尾帧（登记为非契约）。
- **覆盖说明**：12 个分包代理中 11 个返回结果；`parity-server-core` 两次输出均被长度截断，server 会话骨架仅有主控抽样 + 既有契约证据（§2.17）。其余分包均给出 file:line，主控对高严重度项做了代码复核（✅），◇ 项为代理结论。
