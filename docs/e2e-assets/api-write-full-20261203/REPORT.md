# Go hive vs Python hive — bounded API write/state matrix

- Generated: `2026-12-05T07:36:04+08:00`
- Repository: `/Users/mac/hive/.wt/lane-api-nonget`
- Branch: `lane/api-nonget`
- Commit: `7bf03ee1d`
- Baseline (main): `e3a99fb01`
- Python hive: `hive 1.0.15`, port `18956`, HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home`
- Go hive: `hive 1.0.27-go.1`, port `18957`, HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home`
- Phases: 配置功能开关 0.04s → 记忆设置 0.01s → 用户档案 0.02s → 扩展配置 0.64s → 凭据/模型/MCP/Agent 0.16s → 提示词 CRUD 0.02s → 记忆文件 CRUD 0.02s → 会话与触发器 12.79s → 女王写面 1.34s → Colony 写面 0.11s → 技能上传 0.07s

**Write probes: 175/175 PASS, 0 FAIL (0 registered gaps, 0 unregistered).**

**Mutating comparisons: 127 mutating HTTP calls, 99 unique method+route, 90 write path shapes; 48 follow-up/read probes.**

**Non-GET contract coverage: 99/131 probed, 32 not probed (every one classified in `route-coverage.json`).**

> Comparison rules: status codes must match; recursive JSON key sets and types must match
> (values such as ids, timestamps, ports and mtimes are not compared); endpoint-specific
> semantic checks assert the values that encode the write and the post-write state.
> A registered gap is measured and explained, never counted as PASS.

## Summary

| # | Probe | Method | Route | Status (Py/Go) | Result | Diff count |
|---|-------|--------|-------|----------------|--------|------------|
| 1 | 配置功能开关-基线 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 2 | 配置功能开关-写入 | PUT | `/api/config/features` | 200/200 | **PASS** | 0 |
| 3 | 配置功能开关-读回 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 4 | 配置功能开关-恢复 | PUT | `/api/config/features` | 200/200 | **PASS** | 0 |
| 5 | 配置功能开关-恢复读回 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 6 | 记忆设置-基线 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 7 | 记忆设置-写入 | PUT | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 8 | 记忆设置-读回 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 9 | 记忆设置-恢复 | PUT | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 10 | 记忆设置-恢复读回 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 11 | 用户档案-基线 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 12 | 用户档案-写入 | PUT | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 13 | 用户档案-读回 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 14 | 用户档案-恢复 | PUT | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 15 | 用户档案-恢复读回 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 16 | 外部技能源-写入 | PUT | `/api/config/external-skills` | 200/200 | **PASS** | 0 |
| 17 | 外部技能源-读回 | GET | `/api/config/external-skills` | 200/200 | **PASS** | 0 |
| 18 | 外部技能源-重置 | PUT | `/api/config/external-skills` | 200/200 | **PASS** | 0 |
| 19 | LLM 配置-基线 | GET | `/api/config/llm` | 200/200 | **PASS** | 0 |
| 20 | LLM 配置-自定义端点写入 | PUT | `/api/config/llm` | 200/200 | **PASS** | 0 |
| 21 | LLM 配置-读回 | GET | `/api/config/llm` | 200/200 | **PASS** | 0 |
| 22 | LLM 槽位-写入 worker_llm | PUT | `/api/config/llm-sections` | 200/200 | **PASS** | 0 |
| 23 | LLM 槽位-读回 worker_llm | GET | `/api/config/llm-sections` | 200/200 | **PASS** | 0 |
| 24 | LLM 槽位-清空 worker_llm | PUT | `/api/config/llm-sections` | 200/200 | **PASS** | 0 |
| 25 | 供应商库-写入 | PUT | `/api/config/provider-library` | 200/200 | **PASS** | 0 |
| 26 | 供应商库-读回 | GET | `/api/config/provider-library` | 200/200 | **PASS** | 0 |
| 27 | 供应商库-应用到 judge | POST | `/api/config/provider-library/apply` | 200/200 | **PASS** | 0 |
| 28 | 供应商库-清空 judge | PUT | `/api/config/llm-sections` | 200/200 | **PASS** | 0 |
| 29 | 供应商库-删除 | PUT | `/api/config/provider-library` | 200/200 | **PASS** | 0 |
| 30 | 速率限制-基线 | GET | `/api/config/rate-limits` | 200/200 | **PASS** | 0 |
| 31 | 速率限制-写入 | PUT | `/api/config/rate-limits` | 200/200 | **PASS** | 0 |
| 32 | 速率限制-读回 | GET | `/api/config/rate-limits` | 200/200 | **PASS** | 0 |
| 33 | 速率限制-恢复 | PUT | `/api/config/rate-limits` | 200/200 | **PASS** | 0 |
| 34 | Sentinel 配置-写入 | PUT | `/api/config/sentinel` | 200/200 | **PASS** | 0 |
| 35 | Sentinel 配置-读回 | GET | `/api/config/sentinel` | 200/200 | **PASS** | 0 |
| 36 | Sentinel 配置-重置 | PUT | `/api/config/sentinel` | 200/200 | **PASS** | 0 |
| 37 | 用户头像-上传 | POST | `/api/config/profile/avatar` | 200/200 | **PASS** | 0 |
| 38 | 凭据-保存 | POST | `/api/credentials` | 201/201 | **PASS** | 0 |
| 39 | 凭据-读回 | GET | `/api/credentials/{}` | 200/200 | **PASS** | 0 |
| 40 | 凭据-删除 | DELETE | `/api/credentials/{}` | 200/200 | **PASS** | 0 |
| 41 | 本地凭据-保存 | POST | `/api/credentials/local` | 201/201 | **PASS** | 0 |
| 42 | 本地凭据-删除 | DELETE | `/api/credentials/local/{}/{}` | 200/200 | **PASS** | 0 |
| 43 | 凭据-校验未知供应商 | POST | `/api/credentials/validate-key` | 200/200 | **PASS** | 0 |
| 44 | 模型端点-写入 | PUT | `/api/models/endpoints/{}` | 200/200 | **PASS** | 0 |
| 45 | 模型端点-删除 | DELETE | `/api/models/endpoints/{}` | 200/200 | **PASS** | 0 |
| 46 | 模型槽位-删除 worker_llm | DELETE | `/api/models/slots/{}` | 200/200 | **PASS** | 0 |
| 47 | 模型端点-本地探测服务 | PUT | `/api/models/endpoints/{}` | 200/200 | **PASS** | 0 |
| 48 | 模型槽位-切换到本地端点 | PUT | `/api/models/slots/{}` | 200/200 | **PASS** | 0 |
| 49 | 模型槽位-清理本地端点槽位 | DELETE | `/api/models/slots/{}` | 200/200 | **PASS** | 0 |
| 50 | 模型端点-清理本地探测服务 | DELETE | `/api/models/endpoints/{}` | 200/200 | **PASS** | 0 |
| 51 | MCP 服务-添加 | POST | `/api/mcp/servers` | 201/201 | **PASS** | 0 |
| 52 | MCP 服务-停用 | POST | `/api/mcp/servers/{}/disable` | 200/200 | **PASS** | 0 |
| 53 | MCP 服务-启用 | POST | `/api/mcp/servers/{}/enable` | 200/200 | **PASS** | 0 |
| 54 | MCP 服务-切换模式 | POST | `/api/mcp/servers/{}/mode` | 200/200 | **PASS** | 0 |
| 55 | MCP 服务-健康检查 | POST | `/api/mcp/servers/{}/health` | 200/200 | **PASS** | 0 |
| 56 | MCP 服务-列表包含 | GET | `/api/mcp/servers` | 200/200 | **PASS** | 0 |
| 57 | MCP 服务-移除 | DELETE | `/api/mcp/servers/{}` | 200/200 | **PASS** | 0 |
| 58 | MCP 服务-移除后列表 | GET | `/api/mcp/servers` | 200/200 | **PASS** | 0 |
| 59 | 浏览器上下文-全部关闭 | POST | `/api/browser/contexts/close` | 200/200 | **PASS** | 0 |
| 60 | Agent-凭据检查 | POST | `/api/credentials/check-agent` | 200/200 | **PASS** | 0 |
| 61 | Agent-元数据更新 | PATCH | `/api/agents/metadata` | 200/200 | **PASS** | 0 |
| 62 | Agent-软删除 | DELETE | `/api/agents` | 200/200 | **PASS** | 0 |
| 63 | 提示词-创建 | POST | `/api/prompts` | 201/201 | **PASS** | 0 |
| 64 | 提示词-创建后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 65 | 提示词-更新 | PATCH | `/api/prompts/{}` | 200/200 | **PASS** | 0 |
| 66 | 提示词-更新后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 67 | 提示词-删除 | DELETE | `/api/prompts/{}` | 200/200 | **PASS** | 0 |
| 68 | 提示词-删除后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 69 | 提示词-删除后更新为 404 | PATCH | `/api/prompts/{}` | 404/404 | **PASS** | 0 |
| 70 | 记忆文件-创建 | POST | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 71 | 记忆文件-创建后读回 | GET | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 72 | 记忆文件-更新 | PUT | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 73 | 记忆文件-更新后读回 | GET | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 74 | 记忆文件-历史 | GET | `/api/memories/history` | 200/200 | **PASS** | 0 |
| 75 | 记忆文件-恢复到创建版本 | POST | `/api/memories/restore` | 200/200 | **PASS** | 0 |
| 76 | 记忆文件-删除 | DELETE | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 77 | 记忆文件-删除后读回 404 | GET | `/api/memories/file` | 404/404 | **PASS** | 0 |
| 78 | 会话-创建 | POST | `/api/sessions` | 201/201 | **PASS** | 0 |
| 79 | 会话-创建后详情 | GET | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 80 | 会话-记录消息 | POST | `/api/sessions/{}/record-message` | 200/200 | **PASS** | 0 |
| 81 | 会话-记录后事件历史 | GET | `/api/sessions/{}/events/history` | 200/200 | **PASS** | 0 |
| 82 | 会话-presence | POST | `/api/sessions/{}/presence` | 200/200 | **PASS** | 0 |
| 83 | 会话-关闭 colony 弹窗 | POST | `/api/sessions/{}/dismiss-colony-pivot` | 200/200 | **PASS** | 0 |
| 84 | 会话-清空已完成任务 | POST | `/api/sessions/{}/tasks/clear-completed` | 200/200 | **PASS** | 0 |
| 85 | 会话-恢复归档任务 | POST | `/api/sessions/{}/tasks/unarchive` | 200/200 | **PASS** | 0 |
| 86 | 会话-标记 colony 已生成 | POST | `/api/sessions/{}/mark-colony-spawned` | 200/200 | **PASS** | 0 |
| 87 | 会话-上传附件 | POST | `/api/sessions/{}/upload-attachment` | 200/200 | **PASS** | 0 |
| 88 | 会话-报告包 | POST | `/api/sessions/{}/report-bundle` | 200/200 | **PASS** | 0 |
| 89 | 会话-分叉 | POST | `/api/sessions/{}/fork` | 201/201 | **PASS** | 0 |
| 90 | 会话-分叉后历史 | GET | `/api/sessions/history` | 200/200 | **PASS** | 0 |
| 91 | 会话-标题更新 | PATCH | `/api/sessions/{}/title` | 200/200 | **PASS** | 0 |
| 92 | 会话-标题读回 | GET | `/api/sessions/history` | 200/200 | **PASS** | 0 |
| 93 | 女王会话-获取 | POST | `/api/queen/{}/session` | 200/200 | **PASS** | 0 |
| 94 | 女王会话-选择当前会话 | POST | `/api/queen/{}/session/select` | 200/200 | **PASS** | 0 |
| 95 | 触发器-创建 | POST | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 96 | 触发器-创建后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 97 | 触发器-更新 | PATCH | `/api/sessions/{}/triggers/{}` | 200/200 | **PASS** | 0 |
| 98 | 触发器-更新后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 99 | 触发器-停用 | POST | `/api/sessions/{}/triggers/{}/deactivate` | 200/200 | **PASS** | 0 |
| 100 | 触发器-停用后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 101 | 触发器-重复停用幂等 | POST | `/api/sessions/{}/triggers/{}/deactivate` | 200/200 | **PASS** | 0 |
| 102 | 触发器-启用 | POST | `/api/sessions/{}/triggers/{}/activate` | 200/200 | **PASS** | 0 |
| 103 | 触发器-启用后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 104 | 触发器-重复启用幂等 | POST | `/api/sessions/{}/triggers/{}/activate` | 200/200 | **PASS** | 0 |
| 105 | 会话-Colony 导入初始化 | POST | `/api/colonies/import/init` | 201/201 | **PASS** | 0 |
| 106 | 会话-Colony 导入分块 | PUT | `/api/colonies/import/chunk/{}` | 200/200 | **PASS** | 0 |
| 107 | 会话-Colony 导入完成 | POST | `/api/colonies/import/finalize/{}` | 201/201 | **PASS** | 0 |
| 108 | 会话-加载 Colony | POST | `/api/sessions/{}/colony` | 200/200 | **PASS** | 0 |
| 109 | 会话-停止全部 Worker | POST | `/api/sessions/{}/workers/stop-all` | 200/200 | **PASS** | 0 |
| 110 | 会话-停止未知 Worker | POST | `/api/sessions/{}/workers/{}/stop` | 404/404 | **PASS** | 0 |
| 111 | 会话-取消女王回合 | POST | `/api/sessions/{}/cancel-queen` | 200/200 | **PASS** | 0 |
| 112 | 会话-解决错过触发器 | POST | `/api/sessions/{}/colony/resolve_missed` | 200/200 | **PASS** | 0 |
| 113 | 会话-卸载 Colony | DELETE | `/api/sessions/{}/colony` | 200/200 | **PASS** | 0 |
| 114 | 会话-Colony 夹具清理 | DELETE | `/api/colonies/{}` | 200/200 | **PASS** | 0 |
| 115 | 会话-批准技能安装 | POST | `/api/sessions/{}/skill-installs/{}` | 200/200 | **PASS** | 0 |
| 116 | 会话-删除 | DELETE | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 117 | 会话-删除后 live 列表不再包含 | GET | `/api/sessions` | 200/200 | **PASS** | 0 |
| 118 | 会话-删除后详情转 cold | GET | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 119 | 会话-重复删除为 404 | DELETE | `/api/sessions/{}` | 404/404 | **PASS** | 0 |
| 120 | 会话-从历史删除 | DELETE | `/api/sessions/history/{}` | 200/200 | **PASS** | 0 |
| 121 | 会话-历史删除后读回 | GET | `/api/sessions/history` | 200/200 | **PASS** | 0 |
| 122 | 会话-删除 fork 历史 | DELETE | `/api/sessions/history/{}` | 200/200 | **PASS** | 0 |
| 123 | 会话-fork 历史删除后读回 | GET | `/api/sessions/history` | 200/200 | **PASS** | 0 |
| 124 | 女王会话-新建 | POST | `/api/queen/{}/session/new` | 200/200 | **PASS** | 0 |
| 125 | 女王会话-清理新建会话 | DELETE | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 126 | 女王-初始化偏好 | POST | `/api/queen/initialize-preferences` | 200/200 | **PASS** | 0 |
| 127 | 女王-模型写入 | PUT | `/api/queen/{}/llm` | 200/200 | **PASS** | 0 |
| 128 | 女王-模型读回 | GET | `/api/queen/{}/llm` | 200/200 | **PASS** | 0 |
| 129 | 女王-模型清空 | PUT | `/api/queen/{}/llm` | 200/200 | **PASS** | 0 |
| 130 | 女王-档案更新 | PATCH | `/api/queen/{}/profile` | 200/200 | **PASS** | 0 |
| 131 | 女王-人格写入 | PUT | `/api/queen/{}/persona` | 200/200 | **PASS** | 0 |
| 132 | 女王-人格读回 | GET | `/api/queen/{}/persona` | 200/200 | **PASS** | 0 |
| 133 | 女王-头像上传 | POST | `/api/queen/{}/avatar` | 200/200 | **PASS** | 0 |
| 134 | 女王-头像读回 | GET | `/api/queen/{}/profile` | 200/200 | **PASS** | 0 |
| 135 | 女王-头像删除 | DELETE | `/api/queen/{}/avatar` | 200/200 | **PASS** | 0 |
| 136 | 女王-头像删除后读回 | GET | `/api/queen/{}/profile` | 200/200 | **PASS** | 0 |
| 137 | 女王-工具白名单写入 | PATCH | `/api/queen/{}/tools` | 200/200 | **PASS** | 0 |
| 138 | 女王-工具白名单重置 | DELETE | `/api/queen/{}/tools` | 200/200 | **PASS** | 0 |
| 139 | 女王技能-重载 | POST | `/api/queen/{}/skills/reload` | 200/200 | **PASS** | 0 |
| 140 | 女王-灵魂配置读回 | GET | `/api/queen/{}/soul` | 200/200 | **PASS** | 0 |
| 141 | 自定义女王-创建 | POST | `/api/queen/create` | 201/201 | **PASS** | 0 |
| 142 | 女王技能-创建 | POST | `/api/queen/{}/skills` | 201/201 | **PASS** | 0 |
| 143 | 女王技能-正文读回 | GET | `/api/queen/{}/skills/{}/body` | 200/200 | **PASS** | 0 |
| 144 | 女王技能-更新开关 | PATCH | `/api/queen/{}/skills/{}` | 200/200 | **PASS** | 0 |
| 145 | 女王技能-正文更新 | PUT | `/api/queen/{}/skills/{}/body` | 200/200 | **PASS** | 0 |
| 146 | 女王技能-重命名 | POST | `/api/queen/{}/skills/{}/rename` | 200/200 | **PASS** | 0 |
| 147 | 女王技能-删除 | DELETE | `/api/queen/{}/skills/{}` | 200/200 | **PASS** | 0 |
| 148 | 自定义女王-移除 | POST | `/api/queen/{}/remove` | 200/200 | **PASS** | 0 |
| 149 | 自定义女王-恢复 | POST | `/api/queen/{}/restore` | 200/200 | **PASS** | 0 |
| 150 | 女王灵魂-手写保存 | PUT | `/api/queen/{}/soul` | 200/200 | **PASS** | 0 |
| 151 | 女王灵魂-回滚到版本 1 | POST | `/api/queen/{}/soul/rollback` | 200/200 | **PASS** | 0 |
| 152 | 女王灵魂-接受建议 | POST | `/api/queen/{}/soul/proposals/{}/decide` | 200/200 | **PASS** | 0 |
| 153 | Colony 导入-初始化 | POST | `/api/colonies/import/init` | 201/201 | **PASS** | 0 |
| 154 | Colony 导入-初始化回显 | POST | `/api/colonies/import/init` | 201/201 | **PASS** | 0 |
| 155 | Colony 导入-分块 | PUT | `/api/colonies/import/chunk/{}` | 200/200 | **PASS** | 0 |
| 156 | Colony 导入-完成 | POST | `/api/colonies/import/finalize/{}` | 201/201 | **PASS** | 0 |
| 157 | Colony 数据表-更新行 | PATCH | `/api/colonies/{}/data/tables/{}/rows` | 200/200 | **PASS** | 0 |
| 158 | Colony 工作档案-写入 | POST | `/api/colonies/{}/worker_profiles` | 201/201 | **PASS** | 0 |
| 159 | Colony 工作档案-列表 | GET | `/api/colonies/{}/worker_profiles` | 200/200 | **PASS** | 0 |
| 160 | Colony 工作档案-删除 | DELETE | `/api/colonies/{}/worker_profiles/{}` | 200/200 | **PASS** | 0 |
| 161 | Colony 通知-写入 | PUT | `/api/colony/{}/notifications` | 200/200 | **PASS** | 0 |
| 162 | Colony 通知-读回 | GET | `/api/colony/{}/notifications` | 200/200 | **PASS** | 0 |
| 163 | Colony 通知-切换到 Hive 通道 | PUT | `/api/colony/{}/notifications` | 200/200 | **PASS** | 0 |
| 164 | Colony 通知-测试发送 | POST | `/api/colony/{}/notifications/test` | 200/200 | **PASS** | 0 |
| 165 | Colony 工具白名单-写入 | PATCH | `/api/colony/{}/tools` | 200/200 | **PASS** | 0 |
| 166 | Colony 重命名 | POST | `/api/colonies/{}/rename` | 200/200 | **PASS** | 0 |
| 167 | Colony 软删除 | DELETE | `/api/colonies/{}` | 200/200 | **PASS** | 0 |
| 168 | Colony 旧版导入 | POST | `/api/colonies/import` | 201/201 | **PASS** | 0 |
| 169 | Colony 旧版导入-软删除 | DELETE | `/api/colonies/{}` | 200/200 | **PASS** | 0 |
| 170 | Colony 脚手架-创建 | POST | `/api/colonies/{}/scaffold` | 200/200 | **PASS** | 0 |
| 171 | Colony 脚手架-软删除 | DELETE | `/api/colonies/{}` | 200/200 | **PASS** | 0 |
| 172 | Colony 导入-取消初始化 | POST | `/api/colonies/import/init` | 201/201 | **PASS** | 0 |
| 173 | Colony 导入-取消 | DELETE | `/api/colonies/import/{}` | 204/204 | **PASS** | 0 |
| 174 | 技能上传-用户作用域 | POST | `/api/skills/upload` | 201/201 | **PASS** | 0 |
| 175 | 技能上传-详情读回 | GET | `/api/skills/{}` | 200/200 | **PASS** | 0 |

## Coverage

- 127 mutating HTTP calls across 99 unique method+route probes (90 path shapes), plus 48 follow-up reads.
- Config: features, memory settings, profile, LLM selection, LLM sections, provider library,
  rate limits, sentinel tuning, external skill roots, user avatar.
- Credentials: encrypted dummy credential CRUD, local named account save/delete,
  unknown-provider key validation, agent credential check (verify=false).
- Models: custom endpoint create/delete, worker_llm slot create through a local
  OpenAI-compatible stub, slot reset.
- MCP: add, disable, enable, mode, local /bin/true health handshake, list, remove;
  browser context close.
- Prompts: create, list, patch, list, delete, empty list, 404 after delete.
- Memory files: create, get, update, get, history, restore, delete, 404 after delete.
- Sessions: create, detail, record-message, events history, attachment upload, report bundle,
  fork, presence, dismiss-pivot, task archive/unarchive, mark-colony-spawned, title,
  queen-session get/select, bootable colony load, worker stop-all/unknown-stop, cancel-queen,
  resolve-missed, colony unload, pending skill-install approval, delete, live-list removal,
  cold detail, history delete for both original and fork, fresh queen-session create + cleanup.
- Timer triggers: create, list, patch task + interval, deactivate, list, idempotent deactivate,
  activate, list, idempotent activate.
- Queens: initialize-preferences, LLM set/get/clear, profile patch, persona put/get,
  avatar upload/get/delete, tools patch/reset, skill reload, soul read, hand-written soul save,
  rollback, proposal acceptance, custom queen create/remove/restore and queen-scoped
  skill create/get/patch/body/rename/delete.
- Colonies: chunked import init/chunk/finalize, legacy multipart import, scaffold, tracker row
  update, worker profile put/list/delete, notifications put/get, Hive-channel test send
  (not connected, no network), tool allowlist, rename, soft delete (imported, legacy,
  scaffold), import cancel.
- User-scoped skill upload + detail read; agent metadata patch + soft delete.
- Not exercised: routes whose success path needs an external service or model turn
  (`external-blocked`: CRM, global DB, Telegram/Slack, Aden resync, message classification,
  chat, compact-and-fork, trigger run, queen-context, soul reflection/probing, queen-mail),
  and routes that would mutate the host desktop, destructive state, or an unbounded live
  runtime (`not-safe`: reveal routes, janitor, credential-form on a live turn). Each carries
  a precise reason code and block class in `route-coverage.json`.

### Recorded state observation (not a PASS)

After `POST /api/colonies/{}/rename`, both HTTP responses match, but Go also rewrites
`metadata.json` to the new id (`name` + `colony_id`) while Python leaves `name` at the old id
(and has no `colony_id`). The Go side has a deliberate repoint test for this; it is recorded as
a disk-state divergence, not silently counted as a passing state comparison.

A DM queen session is also a known structural difference: Python gives every session a
unified `ColonyRuntime`, while the Go DM session is runtime-free. With a colony loaded the
worker/cancel routes above match; after unload they do not: Go returns the explicit
`No active colony` fallback for stop-all, 503 for an unknown worker, and an empty `workers`
object from cancel-queen, where Python returns its empty stop summary, 404, and the same
summary inside cancel-queen. `matrix.json` records those six responses under
`dm_worker_fallback_observation`; they are deliberately not counted as PASS.

`queen_phase` after colony load is likewise recorded as state: Python reports `independent`,
Go reports `colony`; the response shape and the write fields match, so the probe asserts the
colony binding rather than hiding a failing value comparison.

## Non-GET route coverage

- Contract non-GET routes: **131**
- Probed by this matrix: **99**
- Not probed: **32**
- Reason counts: `{"destructive": 1, "host_side_effect": 3, "llm": 8, "network": 18, "setup": 2}`
- Block classes: `{"external-blocked": 26, "not-safe": 6}`

| # | Method | Route shape | Coverage | Reason code | Block class | Reason |
|---|--------|-------------|----------|-------------|-------------|--------|
| 1 | DELETE | `/api/agents` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 2 | PATCH | `/api/agents/metadata` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 3 | POST | `/api/browser/contexts/close` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 4 | POST | `/api/browser/tab/reveal` | not_probed | host_side_effect | not-safe | Reveals/focuses a host browser tab through the desktop bridge; the effect is outside the disposable HIVE_HOME and would disturb the operator's browser. |
| 5 | POST | `/api/colonies/import` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 6 | PUT | `/api/colonies/import/chunk/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 7 | POST | `/api/colonies/import/finalize/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 8 | POST | `/api/colonies/import/init` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 9 | DELETE | `/api/colonies/import/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 10 | DELETE | `/api/colonies/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 11 | PATCH | `/api/colonies/{}/data/tables/{}/rows` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 12 | POST | `/api/colonies/{}/rename` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 13 | POST | `/api/colonies/{}/reveal` | not_probed | host_side_effect | not-safe | Runs the platform file manager (`open` on macOS) on a host path; opening a Finder window is a desktop side effect, not bounded API state. |
| 14 | POST | `/api/colonies/{}/scaffold` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 15 | POST | `/api/colonies/{}/worker_profiles` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 16 | DELETE | `/api/colonies/{}/worker_profiles/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 17 | PUT | `/api/colony/{}/notifications` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 18 | POST | `/api/colony/{}/notifications/test` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 19 | PATCH | `/api/colony/{}/tools` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 20 | PUT | `/api/config/external-skills` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 21 | PUT | `/api/config/features` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 22 | PUT | `/api/config/llm` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 23 | PUT | `/api/config/llm-sections` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 24 | PUT | `/api/config/memory` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 25 | PUT | `/api/config/profile` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 26 | POST | `/api/config/profile/avatar` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 27 | PUT | `/api/config/provider-library` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 28 | POST | `/api/config/provider-library/apply` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 29 | PUT | `/api/config/rate-limits` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 30 | PUT | `/api/config/sentinel` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 31 | POST | `/api/credentials` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 32 | POST | `/api/credentials/check-agent` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 33 | POST | `/api/credentials/local` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 34 | DELETE | `/api/credentials/local/{}/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 35 | POST | `/api/credentials/resync` | not_probed | network | external-blocked | Re-syncs OAuth credentials from the Aden backend; needs ADEN_API_KEY and network access. |
| 36 | POST | `/api/credentials/validate-key` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 37 | DELETE | `/api/credentials/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 38 | POST | `/api/crm/changed` | not_probed | network | external-blocked | Proxies the team CRM backend (`/v1/...`); the CRM store lives behind the cloud service, not in HIVE_HOME. |
| 39 | POST | `/api/crm/claim` | not_probed | network | external-blocked | Proxies the team CRM backend; claim/release semantics are server-side team state. |
| 40 | POST | `/api/crm/grid/{}` | not_probed | network | external-blocked | Proxies a CRM grid create to the cloud CRM backend. |
| 41 | POST | `/api/crm/grid/{}/group-counts` | not_probed | network | external-blocked | Proxies a CRM group-count query to the cloud CRM backend. |
| 42 | POST | `/api/crm/grid/{}/query` | not_probed | network | external-blocked | Proxies a CRM grid query to the cloud CRM backend. |
| 43 | DELETE | `/api/crm/grid/{}/{}` | not_probed | network | external-blocked | Proxies a CRM record delete to the cloud CRM backend. |
| 44 | PATCH | `/api/crm/grid/{}/{}` | not_probed | network | external-blocked | Proxies a CRM record update to the cloud CRM backend. |
| 45 | POST | `/api/crm/grid/{}/{}/stage` | not_probed | network | external-blocked | Proxies a CRM stage move to the cloud CRM backend. |
| 46 | POST | `/api/crm/release` | not_probed | network | external-blocked | Proxies the team CRM backend; release semantics are server-side team state. |
| 47 | POST | `/api/global/data/tables/{}/group-counts` | not_probed | network | external-blocked | Queries the shared global database service, which is external to both disposable homes. |
| 48 | POST | `/api/global/data/tables/{}/query` | not_probed | network | external-blocked | Queries the shared global database service, which is external to both disposable homes. |
| 49 | DELETE | `/api/global/data/tables/{}/rows` | not_probed | network | external-blocked | Deletes a row in the shared global database service, which is external to both disposable homes. |
| 50 | PATCH | `/api/global/data/tables/{}/rows` | not_probed | network | external-blocked | Updates a row in the shared global database service, which is external to both disposable homes. |
| 51 | POST | `/api/global/data/tables/{}/rows` | not_probed | network | external-blocked | Inserts a row in the shared global database service, which is external to both disposable homes. |
| 52 | POST | `/api/maintenance/janitor/run` | not_probed | destructive | not-safe | Runs the janitor over HIVE_HOME, retiring stale sessions/artifacts; it is a cleanup action whose timing-dependent deletions would race the matrix's own fixtures. |
| 53 | POST | `/api/mcp/servers` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 54 | DELETE | `/api/mcp/servers/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 55 | POST | `/api/mcp/servers/{}/disable` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 56 | POST | `/api/mcp/servers/{}/enable` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 57 | POST | `/api/mcp/servers/{}/health` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 58 | POST | `/api/mcp/servers/{}/mode` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 59 | DELETE | `/api/memories/file` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 60 | POST | `/api/memories/file` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 61 | PUT | `/api/memories/file` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 62 | POST | `/api/memories/restore` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 63 | POST | `/api/messages/classify` | not_probed | llm | external-blocked | Classifies a message with the configured model; spends an LLM turn and needs model output. |
| 64 | POST | `/api/messages/classify-colony` | not_probed | llm | external-blocked | Classifies a colony message with the configured model; spends an LLM turn and needs model output. |
| 65 | DELETE | `/api/models/endpoints/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 66 | PUT | `/api/models/endpoints/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 67 | DELETE | `/api/models/slots/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 68 | PUT | `/api/models/slots/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 69 | POST | `/api/prompts` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 70 | DELETE | `/api/prompts/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 71 | PATCH | `/api/prompts/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 72 | POST | `/api/queen-mail/letters` | not_probed | setup | not-safe | Requires an authorized Claude-Code queen conversation reference (`from` + mail token) and delivers inter-queen mail; a fresh home has no such conversation. |
| 73 | POST | `/api/queen/create` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 74 | POST | `/api/queen/initialize-preferences` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 75 | DELETE | `/api/queen/{}/avatar` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 76 | POST | `/api/queen/{}/avatar` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 77 | PUT | `/api/queen/{}/llm` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 78 | PUT | `/api/queen/{}/persona` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 79 | PATCH | `/api/queen/{}/profile` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 80 | POST | `/api/queen/{}/remove` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 81 | POST | `/api/queen/{}/restore` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 82 | POST | `/api/queen/{}/session` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 83 | POST | `/api/queen/{}/session/new` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 84 | POST | `/api/queen/{}/session/select` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 85 | POST | `/api/queen/{}/skills` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 86 | POST | `/api/queen/{}/skills/reload` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 87 | DELETE | `/api/queen/{}/skills/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 88 | PATCH | `/api/queen/{}/skills/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 89 | PUT | `/api/queen/{}/skills/{}/body` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 90 | POST | `/api/queen/{}/skills/{}/rename` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 91 | PUT | `/api/queen/{}/soul` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 92 | POST | `/api/queen/{}/soul/proposals/{}/decide` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 93 | POST | `/api/queen/{}/soul/proposals/{}/probe` | not_probed | llm | external-blocked | Requires a pending soul proposal and probe questions; answering them spends model turns. |
| 94 | POST | `/api/queen/{}/soul/reflect` | not_probed | llm | external-blocked | Runs soul reflection with the queen's model in a background task; spends an LLM turn and writes a proposal. |
| 95 | POST | `/api/queen/{}/soul/rollback` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 96 | DELETE | `/api/queen/{}/tools` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 97 | PATCH | `/api/queen/{}/tools` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 98 | POST | `/api/sentinel/slack/validate` | not_probed | network | external-blocked | Calls Slack's API to validate a bot/app token. |
| 99 | POST | `/api/sentinel/telegram/detect-chat` | not_probed | network | external-blocked | Calls the Telegram API to discover chat ids. |
| 100 | POST | `/api/sentinel/telegram/validate` | not_probed | network | external-blocked | Calls the Telegram API to validate a bot token. |
| 101 | POST | `/api/sessions` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 102 | DELETE | `/api/sessions/history/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 103 | DELETE | `/api/sessions/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 104 | POST | `/api/sessions/{}/cancel-queen` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 105 | POST | `/api/sessions/{}/chat` | not_probed | llm | external-blocked | Sends a chat turn to the queen and waits for model output; the read harness already covers the streaming surface without spending a turn here. |
| 106 | DELETE | `/api/sessions/{}/colony` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 107 | POST | `/api/sessions/{}/colony` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 108 | POST | `/api/sessions/{}/colony/resolve_missed` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 109 | POST | `/api/sessions/{}/compact-and-fork` | not_probed | llm | external-blocked | Compacts the conversation with the model before forking; spends an LLM turn. |
| 110 | POST | `/api/sessions/{}/credential-form` | not_probed | setup | not-safe | Submits a secure credential form for a parked queen turn; needs a correlation id from a live `credentials(collect)` request. |
| 111 | POST | `/api/sessions/{}/dismiss-colony-pivot` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 112 | POST | `/api/sessions/{}/fork` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 113 | POST | `/api/sessions/{}/mark-colony-spawned` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 114 | POST | `/api/sessions/{}/presence` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 115 | POST | `/api/sessions/{}/queen-context` | not_probed | llm | external-blocked | Queues an external event for the queen's next iteration; delivering it to a live queen can trigger a model turn, and a dead queen is revived first. |
| 116 | POST | `/api/sessions/{}/record-message` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 117 | POST | `/api/sessions/{}/report-bundle` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 118 | POST | `/api/sessions/{}/reveal` | not_probed | host_side_effect | not-safe | Opens the session folder in the platform file manager; a host desktop action outside HIVE_HOME. |
| 119 | POST | `/api/sessions/{}/skill-installs/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 120 | POST | `/api/sessions/{}/tasks/clear-completed` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 121 | POST | `/api/sessions/{}/tasks/unarchive` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 122 | PATCH | `/api/sessions/{}/title` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 123 | POST | `/api/sessions/{}/triggers` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 124 | PATCH | `/api/sessions/{}/triggers/{}` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 125 | POST | `/api/sessions/{}/triggers/{}/activate` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 126 | POST | `/api/sessions/{}/triggers/{}/deactivate` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 127 | POST | `/api/sessions/{}/triggers/{}/run` | not_probed | llm | external-blocked | Fires a trigger immediately, which starts a queen turn and spends model tokens. |
| 128 | POST | `/api/sessions/{}/upload-attachment` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 129 | POST | `/api/sessions/{}/workers/stop-all` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 130 | POST | `/api/sessions/{}/workers/{}/stop` | probed | probed | probed | Measured against both servers by this matrix; see probes. |
| 131 | POST | `/api/skills/upload` | probed | probed | probed | Measured against both servers by this matrix; see probes. |

## State evidence

### features_after_write

```json
{
  "go": {
    "colonies_applied": 0,
    "features": {
      "memory_timeline": true
    }
  },
  "python": {
    "colonies_applied": 0,
    "features": {
      "memory_timeline": true
    }
  }
}
```

### features_after_restore

```json
{
  "go": {
    "features": {
      "adaptive_tool_budget": true,
      "email_senders": false,
      "memory_timeline": false,
      "stall_check": false
    }
  },
  "python": {
    "features": {
      "adaptive_tool_budget": true,
      "email_senders": false,
      "memory_timeline": false,
      "stall_check": false
    }
  }
}
```

### memory_after_restore

```json
{
  "go": {
    "memory": {
      "recall_mode": "index",
      "recall_mode_env": null,
      "recall_modes": [
        "index",
        "wait",
        "background"
      ],
      "reflection_model": "worker",
      "reflection_models": [
        "worker",
        "main"
      ]
    }
  },
  "python": {
    "memory": {
      "recall_mode": "index",
      "recall_mode_env": null,
      "recall_modes": [
        "index",
        "wait",
        "background"
      ],
      "reflection_model": "worker",
      "reflection_models": [
        "worker",
        "main"
      ]
    }
  }
}
```

### profile_after_restore

```json
{
  "go": {
    "about": "",
    "density": "",
    "displayName": "",
    "prompt_library_sort": null,
    "theme": ""
  },
  "python": {
    "about": "",
    "density": "",
    "displayName": "",
    "prompt_library_sort": null,
    "theme": ""
  }
}
```

### credential_saved

```json
{
  "go": {
    "saved": "write_matrix_dummy"
  },
  "python": {
    "saved": "write_matrix_dummy"
  }
}
```

### prompt_created

```json
{
  "go": {
    "category": "custom",
    "content": "write matrix probe content",
    "custom": true,
    "id": "custom_1796427350122",
    "skills": [],
    "tags": [
      "probe"
    ],
    "title": "Write Matrix Prompt"
  },
  "python": {
    "category": "custom",
    "content": "write matrix probe content",
    "custom": true,
    "id": "custom_1796427350121",
    "skills": [],
    "tags": [
      "probe"
    ],
    "title": "Write Matrix Prompt"
  }
}
```

### prompts_after_delete

```json
{
  "go": {
    "prompts": []
  },
  "python": {
    "prompts": []
  }
}
```

### memory_created

```json
{
  "go": {
    "author": null,
    "confirmed": "2026-12-05",
    "content": "---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n",
    "created": true,
    "description": "write matrix probe",
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-05",
    "mtime": 1796427350.13946,
    "name": "Write Matrix Memory",
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": "profile"
  },
  "python": {
    "author": null,
    "confirmed": "2026-12-05",
    "content": "---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n",
    "created": true,
    "description": "write matrix probe",
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-05",
    "mtime": 1796427350.1389017,
    "name": "Write Matrix Memory",
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": "profile"
  }
}
```

### memory_updated

```json
{
  "go": {
    "author": "owner",
    "confirmed": "2026-12-05",
    "content": "---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n",
    "description": null,
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-05",
    "mtime": 1796427350.1452277,
    "name": null,
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": null
  },
  "python": {
    "author": "owner",
    "confirmed": "2026-12-05",
    "content": "---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n",
    "description": null,
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-05",
    "mtime": 1796427350.1447618,
    "name": null,
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": null
  }
}
```

### memory_after_delete

```json
{
  "go": {
    "error": "Memory not found"
  },
  "python": {
    "error": "Memory not found"
  }
}
```

### session_created

```json
{
  "go": {
    "agent_path": "",
    "colony_id": null,
    "colony_spawned": false,
    "description": "",
    "goal": "",
    "has_worker": false,
    "loaded_at": 1796427351.4120882,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "independent",
    "queen_supports_images": true,
    "session_id": "session_20261205_073551_47efb176",
    "spawned_colony_id": null,
    "uptime_seconds": 0.1
  },
  "python": {
    "agent_path": "",
    "colony_id": null,
    "colony_spawned": false,
    "description": "",
    "goal": "",
    "has_worker": false,
    "loaded_at": 1796427350.1613052,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "independent",
    "queen_supports_images": true,
    "session_id": "session_20261205_073550_6810bcdf",
    "spawned_colony_id": null,
    "uptime_seconds": 1.2
  }
}
```

### attachment_uploaded

```json
{
  "go": {
    "content_type": "text/plain",
    "extracted_text": "matrix attachment body",
    "filename": "matrix-note.txt",
    "original_name": "matrix-note.txt",
    "page_images": [],
    "path": "data/attachments/matrix-note.txt",
    "session_id": "session_20261205_073551_47efb176"
  },
  "python": {
    "content_type": "text/plain",
    "extracted_text": "matrix attachment body",
    "filename": "matrix-note.txt",
    "original_name": "matrix-note.txt",
    "page_images": [],
    "path": "data/attachments/matrix-note.txt",
    "session_id": "session_20261205_073550_6810bcdf"
  }
}
```

### report_bundle

```json
{
  "go": {
    "bundle_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/tmp-go/hive-session-reports-3560216372/report_20261205_073551_session_20261205_073551_47efb176.tar.gz",
    "content_type": "application/gzip",
    "filename": "report_20261205_073551_session_20261205_073551_47efb176.tar.gz",
    "marker": {
      "description": "write matrix probe",
      "label": "bad",
      "label_source": "user_reported",
      "reported_at": "2026-12-04T23:35:51Z",
      "reporter": "desktop",
      "severity": "low"
    },
    "ok": true,
    "sha256": "1c0335de7f9ebd16adfafa80f63ad53b608c5a2d2724304793042a5fc1fa9759",
    "size": 14737,
    "stats": {
      "binary_files": 0,
      "binary_omitted": 0,
      "files": 9,
      "images_stripped": 0,
      "text_files": 9
    }
  },
  "python": {
    "bundle_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/tmp-python/hive-session-reports/report_20261205_073551_session_20261205_073550_6810bcdf.tar.gz",
    "content_type": "application/gzip",
    "filename": "report_20261205_073551_session_20261205_073550_6810bcdf.tar.gz",
    "marker": {
      "description": "write matrix probe",
      "label": "bad",
      "label_source": "user_reported",
      "reported_at": "2026-12-04T23:35:51Z",
      "reporter": "desktop",
      "severity": "low"
    },
    "ok": true,
    "sha256": "56bf9017c77cfdf2a7b66b3920932a9debaaa1e213baba1ce3ea06b9a4ac6b11",
    "size": 30783,
    "stats": {
      "binary_files": 0,
      "binary_omitted": 0,
      "files": 8,
      "images_stripped": 0,
      "text_files": 8
    }
  }
}
```

### session_forked

```json
{
  "go": {
    "queen_id": "queen_growth",
    "session_id": "session_20261205_073551_097c172d"
  },
  "python": {
    "queen_id": "queen_growth",
    "session_id": "session_20261205_073551_c8ef0c8c"
  }
}
```

### trigger_after_deactivate

```json
{
  "go": {
    "triggers": [
      {
        "enabled": false,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  },
  "python": {
    "triggers": [
      {
        "enabled": false,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  }
}
```

### trigger_after_activate

```json
{
  "go": {
    "triggers": [
      {
        "enabled": true,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90,
          "next_fire_at": 1796432752014,
          "next_fire_in": 5399.99485707283
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  },
  "python": {
    "triggers": [
      {
        "enabled": true,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90,
          "next_fire_at": 1796432752014,
          "next_fire_in": 5399.994760207977
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  }
}
```

### session_colony_loaded

```json
{
  "go": {
    "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_load_colony",
    "colony_id": "matrix_load_colony",
    "colony_spawned": true,
    "description": "",
    "goal": "",
    "has_worker": true,
    "loaded_at": 1796427351.4120882,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "colony",
    "queen_supports_images": true,
    "session_id": "session_20261205_073551_47efb176",
    "spawned_colony_id": "write-matrix-colony",
    "uptime_seconds": 0.7
  },
  "python": {
    "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_load_colony",
    "colony_id": "matrix_load_colony",
    "colony_spawned": true,
    "description": "",
    "goal": "",
    "has_worker": true,
    "loaded_at": 1796427350.1613052,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "independent",
    "queen_supports_images": true,
    "session_id": "session_20261205_073550_6810bcdf",
    "spawned_colony_id": "write-matrix-colony",
    "uptime_seconds": 1.9
  }
}
```

### dm_worker_fallback_observation

```json
{
  "cancel_queen": {
    "go": {
      "payload": {
        "cancelled": true,
        "workers": {}
      },
      "status": 200
    },
    "python": {
      "payload": {
        "cancelled": true,
        "workers": {
          "errors": null,
          "queued_cancelled": 0,
          "stopped": [],
          "stopped_count": 0,
          "timed_out": []
        }
      },
      "status": 200
    }
  },
  "stop_all": {
    "go": {
      "payload": {
        "error": "No active colony on this session",
        "stopped": []
      },
      "status": 200
    },
    "python": {
      "payload": {
        "errors": null,
        "queued_cancelled": 0,
        "stopped": [],
        "stopped_count": 0,
        "timed_out": []
      },
      "status": 200
    }
  },
  "stop_unknown": {
    "go": {
      "payload": {
        "error": "No active colony on this session"
      },
      "status": 503
    },
    "python": {
      "payload": {
        "error": "Worker 'no_such_worker' not found"
      },
      "status": 404
    }
  }
}
```

### session_after_delete

```json
{
  "go": {
    "agent_name": "Matrix Load Colony",
    "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_load_colony",
    "cold": true,
    "colony_spawned": true,
    "created_at": 1796427351.428024,
    "has_messages": true,
    "live": false,
    "session_id": "session_20261205_073551_47efb176",
    "spawned_colony_id": "write-matrix-colony"
  },
  "python": {
    "agent_name": "Matrix Load Colony",
    "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_load_colony",
    "cold": true,
    "colony_spawned": true,
    "created_at": 1796427350.1685061,
    "has_messages": true,
    "live": false,
    "session_id": "session_20261205_073550_6810bcdf",
    "spawned_colony_id": "write-matrix-colony"
  }
}
```

### session_disk_before_history_delete

```json
{
  "go": {
    "attachment": true,
    "meta": {
      "agent_name": "Matrix Load Colony",
      "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_load_colony",
      "colony_spawned": true,
      "created_at": 1796427351.428024,
      "phase": "colony",
      "queen_id": "queen_growth",
      "spawned_colony_at": "2026-12-04T23:35:51.884924+00:00",
      "spawned_colony_id": "write-matrix-colony",
      "title": "Write Matrix Session",
      "title_source": "user"
    },
    "triggers": []
  },
  "python": {
    "attachment": true,
    "meta": {
      "agent_name": "Matrix Load Colony",
      "agent_path": "/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_load_colony",
      "colony_spawned": true,
      "created_at": 1796427350.1685061,
      "phase": "independent",
      "queen_id": "queen_growth",
      "spawned_colony_at": "2026-12-04T23:35:51.882419+00:00",
      "spawned_colony_id": "write-matrix-colony",
      "title": "Write Matrix Session",
      "title_source": "user"
    },
    "triggers": []
  }
}
```

### soul_after_put

```json
{
  "go": {
    "enabled": true,
    "history": [
      {
        "at": "2026-12-05T07:36:04+08:00",
        "author": "owner",
        "changes": 0,
        "note": "edited by hand",
        "version": 1
      }
    ],
    "hour": 4,
    "last_result": null,
    "last_run": null,
    "mode": "review",
    "probes": 0,
    "probing": false,
    "proposal": null,
    "queen_id": "queen_growth",
    "reflecting": false,
    "sections": [
      {
        "evidence": 1,
        "items": [
          {
            "date": "2026-12-05",
            "text": "write matrix soul item"
          }
        ],
        "key": "now",
        "limit": 300,
        "max_age_days": null,
        "title": "Now",
        "used": 22
      }
    ],
    "updated_at": "2026-12-05T07:36:04+08:00",
    "version": 1
  },
  "python": {
    "enabled": true,
    "history": [
      {
        "at": "2026-12-05T07:36:04+08:00",
        "author": "owner",
        "changes": 0,
        "note": "edited by hand",
        "version": 1
      }
    ],
    "hour": 4,
    "last_result": null,
    "last_run": null,
    "mode": "review",
    "probes": 0,
    "probing": false,
    "proposal": null,
    "queen_id": "queen_growth",
    "reflecting": false,
    "sections": [
      {
        "evidence": 1,
        "items": [
          {
            "date": "2026-12-05",
            "text": "write matrix soul item"
          }
        ],
        "key": "now",
        "limit": 300,
        "max_age_days": null,
        "title": "Now",
        "used": 22
      }
    ],
    "updated_at": "2026-12-05T07:36:04+08:00",
    "version": 1
  }
}
```

### colony_import_init

```json
{
  "go": {
    "received": 0,
    "upload_id": "575d483dc0d56db5"
  },
  "python": {
    "received": 0,
    "upload_id": "92609a0bc8ff79f9"
  }
}
```

### colony_metadata_after_rename

```json
{
  "go": {
    "id": "matrix_colony",
    "name": "matrix_colony",
    "worker_profiles": [
      {
        "integrations": {},
        "name": "default",
        "skill_name": "",
        "task": ""
      }
    ]
  },
  "python": {
    "id": "matrix_colony",
    "name": "matrix_colony",
    "worker_profiles": [
      {
        "integrations": {},
        "name": "default",
        "skill_name": "",
        "task": ""
      }
    ]
  }
}
```

## Disk evidence

| Item | Python | Go |
|------|--------|----|
| configuration.json 子集 | {"memory_recall": {"mode": "index"}, "memory_timeline": false, "rate_limits": {"linkedin.invite.daily": 50}, "user_profile": {"about": "", "displayName": ""}} | {"memory_recall": {"mode": "index"}, "memory_timeline": false, "rate_limits": {"linkedin.invite.daily": 50}, "user_profile": {"about": "", "displayName": ""}} |
| custom_prompts.json | [] | [] |
| global/write-matrix-probe.md 残留 | false | false |
| 会话 meta.json | null | null |
| triggers.json 文件 | [] | [] |
| mcp_registry/installed.json | {"servers": {}} | {"servers": {}} |
| colony metadata.json | {"deleted": true, "id": "matrix_colony", "name": "matrix_colony", "worker_profiles": [{"integrations": {}, "name": "default", "skill_name": "", "task": ""}]} | {"deleted": true, "id": "matrix_colony", "name": "matrix_colony", "worker_profiles": [{"integrations": {}, "name": "default", "skill_name": "", "task": ""}]} |
| colony tracker probe row | [["r1", "two"]] | [["r1", "two"]] |
| 自定义女王技能文件 | [] | [] |
| 用户技能上传文件 | true | true |
| 会话附件文件 | false | false |
| report bundle 文件 | true | true |
| 用户/女王头像残留 | {"queen": false, "user": true} | {"queen": false, "user": true} |

## Probe detail

### 1. GET `/api/config/features` — 配置功能开关-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ feature 名称集合相同 — python=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check'] go=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check']
- ✓ feature 值都是布尔 — python=[True, False, False, False] go=[True, False, False, False]

### 2. PUT `/api/config/features` — 配置功能开关-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ memory_timeline 已打开 — python=True go=True
- ✓ colonies_applied 是数字 — python=0 go=0

### 3. GET `/api/config/features` — 配置功能开关-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ memory_timeline 读回为 true — python=True go=True

### 4. PUT `/api/config/features` — 配置功能开关-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 恢复后 memory_timeline 为 false — python=False go=False

### 5. GET `/api/config/features` — 配置功能开关-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ features 恢复到基线 — python={'adaptive_tool_budget': True, 'email_senders': False, 'memory_timeline': False, 'stall_check': False} go={'adaptive_tool_budget': True, 'email_senders': False, 'memory_timeline': False, 'stall_check': False}
- ✓ feature 名称集合相同 — python=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check'] go=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check']

### 6. GET `/api/config/memory` — 记忆设置-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 相同 — python='index' go='index'
- ✓ recall_modes 相同 — python=['index', 'wait', 'background'] go=['index', 'wait', 'background']

### 7. PUT `/api/config/memory` — 记忆设置-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 写入为 background — python='background' go='background'
- ✓ recall_modes 不变 — python=['index', 'wait', 'background'] go=['index', 'wait', 'background']

### 8. GET `/api/config/memory` — 记忆设置-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 读回为 background — python='background' go='background'

### 9. PUT `/api/config/memory` — 记忆设置-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 恢复为 index — python='index' go='index'

### 10. GET `/api/config/memory` — 记忆设置-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 恢复到基线 — python='index' go='index'

### 11. GET `/api/config/profile` — 用户档案-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 相同 — python='' go=''
- ✓ about 相同 — python='' go=''

### 12. PUT `/api/config/profile` — 用户档案-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 写入相同 — python='Write Matrix User' go='Write Matrix User'
- ✓ about 写入相同 — python='write matrix probe' go='write matrix probe'
- ✓ theme 不变 — python='' go=''

### 13. GET `/api/config/profile` — 用户档案-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 读回相同 — python='Write Matrix User' go='Write Matrix User'
- ✓ about 读回相同 — python='write matrix probe' go='write matrix probe'
- ✓ density 不变 — python='' go=''

### 14. PUT `/api/config/profile` — 用户档案-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 恢复相同 — python='' go=''
- ✓ about 恢复相同 — python='' go=''

### 15. GET `/api/config/profile` — 用户档案-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 档案恢复到基线 — python={'displayName': '', 'about': '', 'theme': '', 'density': '', 'prompt_library_sort': None} go={'about': '', 'density': '', 'displayName': '', 'prompt_library_sort': None, 'theme': ''}

### 16. PUT `/api/config/external-skills` — 外部技能源-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ paths 回显请求路径 — python=['/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/external-skills'] go=['/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/external-skills']
- ✓ resolved 存在且发现 1 个技能 — python=[{'path': '/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/external-skills', 'resolved': '/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/external-skills', 'exists': True, 'skills': 1}] go=[{'exists': True, 'path': '/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/external-skills', 'resolved': '/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/external-skills', 'skills': 1}]

### 17. GET `/api/config/external-skills` — 外部技能源-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ paths 读回请求路径 — python=['/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/external-skills'] go=['/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/external-skills']

### 18. PUT `/api/config/external-skills` — 外部技能源-重置

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ paths 重置为空 — python=[] go=[]

### 19. GET `/api/config/llm` — LLM 配置-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ provider 相同 — python='openai' go='openai'
- ✓ model 相同 — python='deepseek-flash-1017' go='deepseek-flash-1017'

### 20. PUT `/api/config/llm` — LLM 配置-自定义端点写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ provider 写入相同 — python='openai' go='openai'
- ✓ model 写入相同 — python='deepseek-flash-1017' go='deepseek-flash-1017'
- ✓ api_base 写入相同 — python='https://token.tokenbroad.com/v1' go='https://token.tokenbroad.com/v1'
- ✓ api_key_env_var 写入相同 — python='BROADTOKEN_API_KEY' go='BROADTOKEN_API_KEY'
- ✓ has_api_key 为 true — python=True go=True
- ✓ sessions_swapped 是数字 — python=0 go=0

### 21. GET `/api/config/llm` — LLM 配置-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ provider 读回相同 — python='openai' go='openai'
- ✓ model 读回相同 — python='deepseek-flash-1017' go='deepseek-flash-1017'
- ✓ api_base 读回相同 — python='https://token.tokenbroad.com/v1' go='https://token.tokenbroad.com/v1'

### 22. PUT `/api/config/llm-sections` — LLM 槽位-写入 worker_llm

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ role 回显 worker_llm — python='worker_llm' go='worker_llm'
- ✓ section.model 回显 — python='gpt-test' go='gpt-test'
- ✓ section.api_base 回显 — python='http://127.0.0.1:1/v1' go='http://127.0.0.1:1/v1'

### 23. GET `/api/config/llm-sections` — LLM 槽位-读回 worker_llm

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ worker_llm.model 读回 — python='gpt-test' go='gpt-test'

### 24. PUT `/api/config/llm-sections` — LLM 槽位-清空 worker_llm

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ section 清空为 null — python=None go=None

### 25. PUT `/api/config/provider-library` — 供应商库-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write-matrix-lib' go='write-matrix-lib'
- ✓ section.model 回显 — python='gpt-test' go='gpt-test'

### 26. GET `/api/config/provider-library` — 供应商库-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ library 条目存在 — python='gpt-test' go='gpt-test'

### 27. POST `/api/config/provider-library/apply` — 供应商库-应用到 judge

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ role 回显 judge — python='judge' go='judge'
- ✓ section.model 回显 — python='gpt-test' go='gpt-test'
- ✓ sessions_swapped 是数字 — python=0 go=0

### 28. PUT `/api/config/llm-sections` — 供应商库-清空 judge

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ section 清空为 null — python=None go=None

### 29. PUT `/api/config/provider-library` — 供应商库-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ section 为 null — python=None go=None

### 30. GET `/api/config/rate-limits` — 速率限制-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ invite daily 为 50 — python=50 go=50

### 31. PUT `/api/config/rate-limits` — 速率限制-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ invite daily 写入为 25 — python=25 go=25

### 32. GET `/api/config/rate-limits` — 速率限制-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ invite daily 读回为 25 — python=25 go=25

### 33. PUT `/api/config/rate-limits` — 速率限制-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ invite daily 恢复为 50 — python=50 go=50

### 34. PUT `/api/config/sentinel` — Sentinel 配置-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ write_matrix_probe 写入 — python=True go=True

### 35. GET `/api/config/sentinel` — Sentinel 配置-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ write_matrix_probe 读回 — python=True go=True

### 36. PUT `/api/config/sentinel` — Sentinel 配置-重置

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ sentinel 重置为空 — python={} go={}

### 37. POST `/api/config/profile/avatar` — 用户头像-上传

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ avatar_url 相同 — python='/api/config/profile/avatar' go='/api/config/profile/avatar'

### 38. POST `/api/credentials` — 凭据-保存

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ saved 回显 — python='write_matrix_dummy' go='write_matrix_dummy'

### 39. GET `/api/credentials/{}` — 凭据-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ credential_id 回显 — python='write_matrix_dummy' go='write_matrix_dummy'
- ✓ credential_type 相同 — python='api_key' go='api_key'
- ✓ key_names 相同 — python=['api_key'] go=['api_key']
- ✓ created_at 非空 — python='2026-12-04T23:35:49.960420+00:00' go='2026-12-04T23:35:49.97582Z'

### 40. DELETE `/api/credentials/{}` — 凭据-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 为 true — python=True go=True

### 41. POST `/api/credentials/local` — 本地凭据-保存

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ saved 回显 — python='write_matrix_local/probe' go='write_matrix_local/probe'
- ✓ status 相同 — python='active' go='active'
- ✓ identity 相同 — python={} go={}
- ✓ valid 同为 null — python=None go=None
- ✓ message 同为 null — python=None go=None

### 42. DELETE `/api/credentials/local/{}/{}` — 本地凭据-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 为 true — python=True go=True

### 43. POST `/api/credentials/validate-key` — 凭据-校验未知供应商

- Status: Python `200` / Go `200`
- Note: Unknown providers short-circuit without a network call on both sides.
- ✓ 状态码为 200 — python=200 go=200
- ✓ valid 为 true — python=True go=True
- ✓ message 相同 — python='No health check for write-matrix-unknown' go='No health check for write-matrix-unknown'

### 44. PUT `/api/models/endpoints/{}` — 模型端点-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write_matrix_ep' go='write_matrix_ep'
- ✓ api_base 回显 — python='http://127.0.0.1:1/v1' go='http://127.0.0.1:1/v1'
- ✓ builtin 为 false — python=False go=False
- ✓ has_key 为 false — python=False go=False

### 45. DELETE `/api/models/endpoints/{}` — 模型端点-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='write_matrix_ep' go='write_matrix_ep'

### 46. DELETE `/api/models/slots/{}` — 模型槽位-删除 worker_llm

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ slot 回显 — python='worker_llm' go='worker_llm'
- ✓ summary 为 null — python=None go=None
- ✓ sessions_switched 是数字 — python=0 go=0

### 47. PUT `/api/models/endpoints/{}` — 模型端点-本地探测服务

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ api_base 回显 — python='http://127.0.0.1:54760/v1' go='http://127.0.0.1:54760/v1'

### 48. PUT `/api/models/slots/{}` — 模型槽位-切换到本地端点

- Status: Python `200` / Go `200`
- Note: The endpoint lists models from a local OpenAI-compatible stub, so no provider network is used.
- ✓ 状态码为 200 — python=200 go=200
- ✓ slot 回显 — python='worker_llm' go='worker_llm'
- ✓ summary.provider 为 openai — python='openai' go='openai'
- ✓ summary.endpoint 回显 — python='write_matrix_probe_ep' go='write_matrix_probe_ep'
- ✓ summary.model 回显 — python='matrix-model' go='matrix-model'
- ✓ summary.api_base 回显 — python='http://127.0.0.1:54760/v1' go='http://127.0.0.1:54760/v1'
- ✓ sessions_switched 是数字 — python=0 go=0

### 49. DELETE `/api/models/slots/{}` — 模型槽位-清理本地端点槽位

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ summary 为 null — python=None go=None

### 50. DELETE `/api/models/endpoints/{}` — 模型端点-清理本地探测服务

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='write_matrix_probe_ep' go='write_matrix_probe_ep'

### 51. POST `/api/mcp/servers` — MCP 服务-添加

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ server.name 回显 — python='write-matrix-mcp' go='write-matrix-mcp'
- ✓ server.source 为 local — python='local' go='local'
- ✓ server.transport 为 stdio — python='stdio' go='stdio'
- ✓ server.mode 为 tools — python='tools' go='tools'
- ✓ server.enabled 为 true — python=True go=True

### 52. POST `/api/mcp/servers/{}/disable` — MCP 服务-停用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write-matrix-mcp' go='write-matrix-mcp'
- ✓ enabled 为 false — python=False go=False

### 53. POST `/api/mcp/servers/{}/enable` — MCP 服务-启用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write-matrix-mcp' go='write-matrix-mcp'
- ✓ enabled 为 true — python=True go=True

### 54. POST `/api/mcp/servers/{}/mode` — MCP 服务-切换模式

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write-matrix-mcp' go='write-matrix-mcp'
- ✓ mode 为 cli — python='cli' go='cli'

### 55. POST `/api/mcp/servers/{}/health` — MCP 服务-健康检查

- Status: Python `200` / Go `200`
- Note: Spawns the locally registered /bin/true stdio server; both sides report an unhealthy handshake without network access. Error text is transport-specific and is not compared.
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='write-matrix-mcp' go='write-matrix-mcp'
- ✓ status 为 unhealthy — python='unhealthy' go='unhealthy'
- ✓ tools 为 0 — python=0 go=0
- ✓ error 非空 — python="Failed to connect to MCP server: [Errno 2] No such file or directory: '/bin/true'" go='no MCP client transport configured'

### 56. GET `/api/mcp/servers` — MCP 服务-列表包含

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 列表包含 write-matrix-mcp — python=True go=True

### 57. DELETE `/api/mcp/servers/{}` — MCP 服务-移除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ removed 回显 — python='write-matrix-mcp' go='write-matrix-mcp'

### 58. GET `/api/mcp/servers` — MCP 服务-移除后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 列表不再包含 write-matrix-mcp — python/go list checked

### 59. POST `/api/browser/contexts/close` — 浏览器上下文-全部关闭

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ closed 为空 — python=[] go=[]

### 60. POST `/api/credentials/check-agent` — Agent-凭据检查

- Status: Python `200` / Go `200`
- Note: verify=false keeps the check local: the fixture agent declares no credential nodes.
- ✓ 状态码为 200 — python=200 go=200
- ✓ required 为空 — python=[] go=[]
- ✓ has_aden_key 为 false — python=False go=False

### 61. PATCH `/api/agents/metadata` — Agent-元数据更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ ok 为 true — python=True go=True

### 62. DELETE `/api/agents` — Agent-软删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 指向 matrix_agent — python='/private/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_agent' go='/private/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_agent'
- ✓ purged 为 false — python=False go=False

### 63. POST `/api/prompts` — 提示词-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ id 非空 — python='custom_1796427350121' go='custom_1796427350122'
- ✓ title 相同 — python='Write Matrix Prompt' go='Write Matrix Prompt'
- ✓ content 相同 — python='write matrix probe content' go='write matrix probe content'
- ✓ category 相同 — python='custom' go='custom'
- ✓ custom 为 true — python=True go=True
- ✓ tags 相同 — python=['probe'] go=['probe']
- ✓ skills 相同 — python=[] go=[]

### 64. GET `/api/prompts` — 提示词-创建后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ title 读回相同 — python='Write Matrix Prompt' go='Write Matrix Prompt'
- ✓ content 读回相同 — python='write matrix probe content' go='write matrix probe content'

### 65. PATCH `/api/prompts/{}` — 提示词-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ id 回显 — python='custom_1796427350121' go='custom_1796427350122'
- ✓ title 更新相同 — python='Write Matrix Prompt v2' go='Write Matrix Prompt v2'
- ✓ tags 更新相同 — python=['probe', 'updated'] go=['probe', 'updated']

### 66. GET `/api/prompts` — 提示词-更新后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ title 读回为 v2 — python='Write Matrix Prompt v2' go='Write Matrix Prompt v2'
- ✓ tags 读回为 updated — python=['probe', 'updated'] go=['probe', 'updated']

### 67. DELETE `/api/prompts/{}` — 提示词-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='custom_1796427350121' go='custom_1796427350122'

### 68. GET `/api/prompts` — 提示词-删除后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 提示词列表为空 — python=[] go=[]

### 69. PATCH `/api/prompts/{}` — 提示词-删除后更新为 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Prompt not found' go='Prompt not found'

### 70. POST `/api/memories/file` — 记忆文件-创建

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ created 为 true — python=True go=True
- ✓ name 相同 — python='Write Matrix Memory' go='Write Matrix Memory'
- ✓ description 相同 — python='write matrix probe' go='write matrix probe'
- ✓ type 相同 — python='profile' go='profile'
- ✓ scope 相同 — python='global' go='global'
- ✓ path 相同 — python='global/write-matrix-probe.md' go='global/write-matrix-probe.md'
- ✓ content 相同（日期归一） — python='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n' go='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n'

### 71. GET `/api/memories/file` — 记忆文件-创建后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 读回相同 — python='Write Matrix Memory' go='Write Matrix Memory'
- ✓ type 读回相同 — python='profile' go='profile'
- ✓ content 读回相同（日期归一） — python='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n' go='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n'

### 72. PUT `/api/memories/file` — 记忆文件-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ author 为 owner — python='owner' go='owner'
- ✓ content 更新相同（日期归一） — python='---\nauthor: owner\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body updated\n' go='---\nauthor: owner\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body updated\n'

### 73. GET `/api/memories/file` — 记忆文件-更新后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ content 读回包含更新正文 — python='---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n' go='---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n'

### 74. GET `/api/memories/history` — 记忆文件-历史

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ changes 非空 — python=[{'n': 2, 'at': '2026-12-05T07:35:50+08:00', 'op': 'write', 'file': 'write-matrix-probe.md', 'author': 'owner', 'reason': 'seeded', 'sources': [], 'before': None, 'after': '---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n'}, {'n': 3, 'at': '2026-12-05T07:35:50+08:00', 'op': 'write', 'file': 'write-matrix-probe.md', 'author': 'owner', 'reason': 'edited on the Memory page', 'sources': [], 'before': '---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n', 'after': '---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n'}] go=[{'n': 2, 'at': '2026-12-05T07:35:50+08:00', 'op': 'write', 'file': 'write-matrix-probe.md', 'author': 'owner', 'reason': 'seeded', 'sources': [], 'before': None, 'after': '---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n'}, {'n': 3, 'at': '2026-12-05T07:35:50+08:00', 'op': 'write', 'file': 'write-matrix-probe.md', 'author': 'owner', 'reason': 'edited on the Memory page', 'sources': [], 'before': '---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n', 'after': '---\nauthor: owner\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body updated\n'}]

### 75. POST `/api/memories/restore` — 记忆文件-恢复到创建版本

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ content 恢复为创建正文 — python='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n' go='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-05\nconfirmed: 2026-12-05\n---\n\nwrite matrix memory body\n'

### 76. DELETE `/api/memories/file` — 记忆文件-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 相同 — python='global/write-matrix-probe.md' go='global/write-matrix-probe.md'

### 77. GET `/api/memories/file` — 记忆文件-删除后读回 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Memory not found' go='Memory not found'

### 78. POST `/api/sessions` — 会话-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ session_id 非空 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ queen_id 非空 — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'
- ✓ colony_id 同为 null — python=None go=None
- ✓ has_worker 同为 false — python=False go=False

### 79. GET `/api/sessions/{}` — 会话-创建后详情

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'

### 80. POST `/api/sessions/{}/record-message` — 会话-记录消息

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 recorded — python='recorded' go='recorded'
- ✓ seq 是数字 — python=0 go=1

### 81. GET `/api/sessions/{}/events/history` — 会话-记录后事件历史

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 存在 client_input_received 事件 — python=True go=True

### 82. POST `/api/sessions/{}/presence` — 会话-presence

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ ok 为 true — python=True go=True
- ✓ resumed 为 false — python=False go=False

### 83. POST `/api/sessions/{}/dismiss-colony-pivot` — 会话-关闭 colony 弹窗

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ dismissed 为 false — python=False go=False
- ✓ reason 为 no_pending_pivot — python='no_pending_pivot' go='no_pending_pivot'

### 84. POST `/api/sessions/{}/tasks/clear-completed` — 会话-清空已完成任务

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ archived 为空 — python=[] go=[]

### 85. POST `/api/sessions/{}/tasks/unarchive` — 会话-恢复归档任务

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ restored 为空 — python=[] go=[]

### 86. POST `/api/sessions/{}/mark-colony-spawned` — 会话-标记 colony 已生成

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ colony_spawned 为 true — python=True go=True
- ✓ spawned_colony_id 回显 — python='write-matrix-colony' go='write-matrix-colony'

### 87. POST `/api/sessions/{}/upload-attachment` — 会话-上传附件

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ filename 相同 — python='matrix-note.txt' go='matrix-note.txt'
- ✓ path 相同 — python='data/attachments/matrix-note.txt' go='data/attachments/matrix-note.txt'
- ✓ content_type 相同 — python='text/plain' go='text/plain'
- ✓ original_name 相同 — python='matrix-note.txt' go='matrix-note.txt'
- ✓ extracted_text 相同 — python='matrix attachment body' go='matrix attachment body'
- ✓ page_images 为空 — python=[] go=[]

### 88. POST `/api/sessions/{}/report-bundle` — 会话-报告包

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ ok 为 true — python=True go=True
- ✓ content_type 相同 — python='application/gzip' go='application/gzip'
- ✓ marker.description 相同 — python='write matrix probe' go='write matrix probe'
- ✓ marker.severity 为 low — python='low' go='low'
- ✓ size 是数字 — python=30783 go=14737
- ✓ sha256 非空 — python='56bf9017c77cfdf2a7b66b3920932a9debaaa1e213baba1ce3ea06b9a4ac6b11' go='1c0335de7f9ebd16adfafa80f63ad53b608c5a2d2724304793042a5fc1fa9759'
- ✓ stats.files 是数字 — python=8 go=9

### 89. POST `/api/sessions/{}/fork` — 会话-分叉

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ fork session_id 非空 — python='session_20261205_073551_c8ef0c8c' go='session_20261205_073551_097c172d'
- ✓ fork queen_id 非空 — python='queen_growth' go='queen_growth'

### 90. GET `/api/sessions/history` — 会话-分叉后历史

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ fork 在历史中为 cold — python=True go=True
- ✓ fork 在历史中非 live — python=False go=False

### 91. PATCH `/api/sessions/{}/title` — 会话-标题更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ title 相同 — python='Write Matrix Session' go='Write Matrix Session'

### 92. GET `/api/sessions/history` — 会话-标题读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ history title 相同 — python='Write Matrix Session' go='Write Matrix Session'
- ✓ history live 为 true — python=True go=True

### 93. POST `/api/queen/{}/session` — 女王会话-获取

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ status 为 live — python='live' go='live'

### 94. POST `/api/queen/{}/session/select` — 女王会话-选择当前会话

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ status 为 live — python='live' go='live'

### 95. POST `/api/sessions/{}/triggers` — 触发器-创建

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ trigger_id 非空 — python='user-write-matrix-timer' go='user-write-matrix-timer'
- ✓ name 相同 — python='Write Matrix Timer' go='Write Matrix Timer'
- ✓ trigger_type 相同 — python='timer' go='timer'
- ✓ interval_minutes 为 60 — python=60 go=60

### 96. GET `/api/sessions/{}/triggers` — 触发器-创建后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 触发器数量为 1 — python=1 go=1
- ✓ enabled 为 true — python=True go=True
- ✓ task 相同 — python='write matrix probe' go='write matrix probe'

### 97. PATCH `/api/sessions/{}/triggers/{}` — 触发器-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'
- ✓ task 更新相同 — python='write matrix probe updated' go='write matrix probe updated'
- ✓ interval_minutes 更新为 90 — python=90 go=90

### 98. GET `/api/sessions/{}/triggers` — 触发器-更新后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ task 读回为 updated — python='write matrix probe updated' go='write matrix probe updated'
- ✓ interval 读回为 90 — python=90 go=90

### 99. POST `/api/sessions/{}/triggers/{}/deactivate` — 触发器-停用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 deactivated — python='deactivated' go='deactivated'
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'

### 100. GET `/api/sessions/{}/triggers` — 触发器-停用后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ enabled 读回为 false — python=False go=False

### 101. POST `/api/sessions/{}/triggers/{}/deactivate` — 触发器-重复停用幂等

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 already_inactive — python='already_inactive' go='already_inactive'

### 102. POST `/api/sessions/{}/triggers/{}/activate` — 触发器-启用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 activated — python='activated' go='activated'
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'

### 103. GET `/api/sessions/{}/triggers` — 触发器-启用后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ enabled 读回为 true — python=True go=True
- ✓ task 保持 updated — python='write matrix probe updated' go='write matrix probe updated'

### 104. POST `/api/sessions/{}/triggers/{}/activate` — 触发器-重复启用幂等

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 already_active — python='already_active' go='already_active'

### 105. POST `/api/colonies/import/init` — 会话-Colony 导入初始化

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ upload_id 非空 — python='55e27e8dd8dcab79' go='365c74e6c76edabd'

### 106. PUT `/api/colonies/import/chunk/{}` — 会话-Colony 导入分块

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ received 等于分块长度 — python=572 go=572

### 107. POST `/api/colonies/import/finalize/{}` — 会话-Colony 导入完成

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ name 回显 — python='matrix_load_colony' go='matrix_load_colony'
- ✓ replaced 为 false — python=False go=False

### 108. POST `/api/sessions/{}/colony` — 会话-加载 Colony

- Status: Python `200` / Go `200`
- Note: Uses a bootable fixture colony (worker.json included). queen_phase differs after load (Python stays independent, Go moves to colony) and is recorded as state, not asserted.
- ✓ 状态码为 200 — python=200 go=200
- ✓ colony_id 回显 — python='matrix_load_colony' go='matrix_load_colony'
- ✓ has_worker 为 true — python=True go=True
- ✓ agent_path 指向加载的 colony — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_load_colony' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_load_colony'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'

### 109. POST `/api/sessions/{}/workers/stop-all` — 会话-停止全部 Worker

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ stopped 为空 — python=[] go=[]
- ✓ stopped_count 为 0 — python=0 go=0
- ✓ queued_cancelled 为 0 — python=0 go=0
- ✓ timed_out 为空 — python=[] go=[]
- ✓ errors 为 null — python=None go=None

### 110. POST `/api/sessions/{}/workers/{}/stop` — 会话-停止未知 Worker

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python="Worker 'no_such_worker' not found" go="Worker 'no_such_worker' not found"

### 111. POST `/api/sessions/{}/cancel-queen` — 会话-取消女王回合

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ cancelled 为 true — python=True go=True
- ✓ workers.stopped 为空 — python=[] go=[]
- ✓ workers.stopped_count 为 0 — python=0 go=0
- ✓ workers.errors 为 null — python=None go=None

### 112. POST `/api/sessions/{}/colony/resolve_missed` — 会话-解决错过触发器

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ results 为空 — python={} go={}

### 113. DELETE `/api/sessions/{}/colony` — 会话-卸载 Colony

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ colony_unloaded 为 true — python=True go=True

### 114. DELETE `/api/colonies/{}` — 会话-Colony 夹具清理

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='matrix_load_colony' go='matrix_load_colony'
- ✓ purged 为 false — python=False go=False

### 115. POST `/api/sessions/{}/skill-installs/{}` — 会话-批准技能安装

- Status: Python `200` / Go `200`
- Note: The pending request is a matrix-written fixture; approving installs it into the shared skill library.
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-installed-skill' go='matrix-installed-skill'
- ✓ decision 为 approve — python='approve' go='approve'
- ✓ installed_path 指向共享技能库 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/skills/matrix-installed-skill' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/skills/matrix-installed-skill'
- ✓ replaced 为 false — python=False go=False
- ✓ queen_told 为 true — python=True go=True

### 116. DELETE `/api/sessions/{}` — 会话-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ stopped 为 true — python=True go=True

### 117. GET `/api/sessions` — 会话-删除后 live 列表不再包含

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ live 列表不含已删会话 — python=False go=False

### 118. GET `/api/sessions/{}` — 会话-删除后详情转 cold

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'
- ✓ live 为 false — python=False go=False
- ✓ cold 为 true — python=True go=True
- ✓ has_messages 为 true — python=True go=True

### 119. DELETE `/api/sessions/{}` — 会话-重复删除为 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同（id 归一） — python="Session '<id>' not found" go="Session '<id>' not found"

### 120. DELETE `/api/sessions/history/{}` — 会话-从历史删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='session_20261205_073550_6810bcdf' go='session_20261205_073551_47efb176'

### 121. GET `/api/sessions/history` — 会话-历史删除后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 历史不含已删会话 — python=False go=False

### 122. DELETE `/api/sessions/history/{}` — 会话-删除 fork 历史

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 fork — python='session_20261205_073551_c8ef0c8c' go='session_20261205_073551_097c172d'

### 123. GET `/api/sessions/history` — 会话-fork 历史删除后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 历史不含 fork 会话 — python=False go=False

### 124. POST `/api/queen/{}/session/new` — 女王会话-新建

- Status: Python `200` / Go `200`
- Note: Creates a fresh queen DM session with no initial prompt, so no model turn is spent.
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 非空 — python='session_20261205_073557_e5487663' go='session_20261205_073557_fbefc94e'
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ status 为 created — python='created' go='created'

### 125. DELETE `/api/sessions/{}` — 女王会话-清理新建会话

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261205_073557_e5487663' go='session_20261205_073557_fbefc94e'
- ✓ stopped 为 true — python=True go=True

### 126. POST `/api/queen/initialize-preferences` — 女王-初始化偏好

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ initialized 包含 queen — python=['queen_growth'] go=['queen_growth']
- ✓ initialized 包含 queen (go) — python=['queen_growth'] go=['queen_growth']

### 127. PUT `/api/queen/{}/llm` — 女王-模型写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ section.model 回显 — python='gpt-test' go='gpt-test'
- ✓ sessions_switched 是数字 — python=0 go=0

### 128. GET `/api/queen/{}/llm` — 女王-模型读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ section.model 读回 — python='gpt-test' go='gpt-test'
- ✓ default_model 非空 — python='openai/deepseek-flash-1017' go='openai/deepseek-flash-1017'

### 129. PUT `/api/queen/{}/llm` — 女王-模型清空

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ section 清空为 null — python=None go=None
- ✓ sessions_switched 是数字 — python=0 go=0

### 130. PATCH `/api/queen/{}/profile` — 女王-档案更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ id 回显 — python='queen_growth' go='queen_growth'
- ✓ name 为 Matrix Growth — python='Matrix Growth' go='Matrix Growth'
- ✓ title 为 Matrix Probe — python='Matrix Probe' go='Matrix Probe'
- ✓ has_avatar 为 false — python=False go=False

### 131. PUT `/api/queen/{}/persona` — 女王-人格写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ persona.title 写入 — python='Matrix Persona' go='Matrix Persona'

### 132. GET `/api/queen/{}/persona` — 女王-人格读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ persona.title 读回 — python='Matrix Persona' go='Matrix Persona'
- ✓ persona.name 读回 — python='Matrix Growth' go='Matrix Growth'

### 133. POST `/api/queen/{}/avatar` — 女王-头像上传

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ avatar_url 相同 — python='/api/queen/queen_growth/avatar' go='/api/queen/queen_growth/avatar'
- ✓ has_avatar 为 true — python=True go=True

### 134. GET `/api/queen/{}/profile` — 女王-头像读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ has_avatar 读回为 true — python=True go=True

### 135. DELETE `/api/queen/{}/avatar` — 女王-头像删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ has_avatar 为 false — python=False go=False

### 136. GET `/api/queen/{}/profile` — 女王-头像删除后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ has_avatar 读回为 false — python=False go=False

### 137. PATCH `/api/queen/{}/tools` — 女王-工具白名单写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ enabled_mcp_tools 为 null — python=None go=None
- ✓ categories 非空 — python=[{'name': 'file_ops', 'tools': ['pdf_read', 'attach_file'], 'in_role_default': True, 'always_enabled': True}, {'name': 'code_editing', 'tools': ['read_file', 'edit_file'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_basic', 'tools': ['terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage'], 'in_role_default': True, 'always_enabled': True}, {'name': 'terminal_advanced', 'tools': ['terminal_job_start', 'terminal_job_manage', 'terminal_job_logs', 'terminal_output_get', 'terminal_pty_open', 'terminal_pty_run', 'terminal_pty_close'], 'in_role_default': False, 'always_enabled': False}, {'name': 'spreadsheet_advanced', 'tools': ['csv_read', 'csv_info', 'csv_write', 'csv_append', 'csv_sql', 'excel_read', 'excel_info', 'excel_write', 'excel_append', 'excel_search', 'excel_sheet_list', 'excel_sql'], 'in_role_default': False, 'always_enabled': False}, {'name': 'browser_basic', 'tools': ['browser_setup'], 'in_role_default': True, 'always_enabled': False}, {'name': 'browser_interaction', 'tools': ['browser_setup'], 'in_role_default': True, 'always_enabled': False}, {'name': 'browser_core', 'tools': ['browser_setup'], 'in_role_default': False, 'always_enabled': True}, {'name': 'browser_extended', 'tools': ['browser_setup'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_core', 'tools': ['terminal_exec', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_extended', 'tools': ['terminal_rg', 'terminal_glob'], 'in_role_default': False, 'always_enabled': False}, {'name': 'files_core', 'tools': ['attach_file'], 'in_role_default': False, 'always_enabled': False}, {'name': 'context_core', 'tools': ['get_current_time', 'get_account_info'], 'in_role_default': False, 'always_enabled': False}, {'name': 'web_core', 'tools': ['web_scrape'], 'in_role_default': False, 'always_enabled': False}, {'name': 'research', 'tools': ['web_scrape', 'pdf_read'], 'in_role_default': True, 'always_enabled': False}, {'name': 'context_awareness', 'tools': ['get_current_time', 'get_account_info', 'search_messages', 'search_timeline'], 'in_role_default': True, 'always_enabled': True}, {'name': 'charts', 'tools': ['chart_render'], 'in_role_default': True, 'always_enabled': False}, {'name': 'media', 'tools': ['image_generate'], 'in_role_default': True, 'always_enabled': False}] go=[{'always_enabled': True, 'in_role_default': True, 'name': 'file_ops', 'tools': ['pdf_read', 'attach_file']}, {'always_enabled': False, 'in_role_default': False, 'name': 'code_editing', 'tools': ['read_file', 'edit_file']}, {'always_enabled': True, 'in_role_default': True, 'name': 'terminal_basic', 'tools': ['terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_advanced', 'tools': ['terminal_job_start', 'terminal_job_manage', 'terminal_job_logs', 'terminal_output_get', 'terminal_pty_open', 'terminal_pty_run', 'terminal_pty_close']}, {'always_enabled': False, 'in_role_default': False, 'name': 'spreadsheet_advanced', 'tools': ['csv_read', 'csv_info', 'csv_write', 'csv_append', 'csv_sql', 'excel_read', 'excel_info', 'excel_write', 'excel_append', 'excel_search', 'excel_sheet_list', 'excel_sql']}, {'always_enabled': False, 'in_role_default': True, 'name': 'browser_basic', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': True, 'name': 'browser_interaction', 'tools': ['browser_setup']}, {'always_enabled': True, 'in_role_default': False, 'name': 'browser_core', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': False, 'name': 'browser_extended', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_core', 'tools': ['terminal_exec', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_extended', 'tools': ['terminal_rg', 'terminal_glob']}, {'always_enabled': False, 'in_role_default': False, 'name': 'files_core', 'tools': ['attach_file']}, {'always_enabled': False, 'in_role_default': False, 'name': 'context_core', 'tools': ['get_current_time', 'get_account_info']}, {'always_enabled': False, 'in_role_default': False, 'name': 'web_core', 'tools': ['web_scrape']}, {'always_enabled': False, 'in_role_default': True, 'name': 'research', 'tools': ['web_scrape', 'pdf_read']}, {'always_enabled': True, 'in_role_default': True, 'name': 'context_awareness', 'tools': ['get_current_time', 'get_account_info', 'search_messages', 'search_timeline']}, {'always_enabled': False, 'in_role_default': True, 'name': 'charts', 'tools': ['chart_render']}, {'always_enabled': False, 'in_role_default': True, 'name': 'media', 'tools': ['image_generate']}]

### 138. DELETE `/api/queen/{}/tools` — 女王-工具白名单重置

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ enabled_mcp_tools 为 null — python=['list_senders', 'setup_email_sender', 'send_from_sender', 'pick_sender', 'send_campaign', 'sender_history', 'suppress_recipient', 'list_suppressed', 'adjust_sender', 'pdf_read', 'attach_file', 'terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage', 'browser_setup', 'web_scrape', 'get_current_time', 'get_account_info', 'search_messages', 'search_timeline', 'chart_render', 'image_generate'] go=['list_senders', 'setup_email_sender', 'send_from_sender', 'pick_sender', 'send_campaign', 'sender_history', 'suppress_recipient', 'list_suppressed', 'adjust_sender', 'pdf_read', 'attach_file', 'terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage', 'browser_setup', 'web_scrape', 'get_current_time', 'get_account_info', 'search_messages', 'search_timeline', 'chart_render', 'image_generate']
- ✓ categories 非空 — python=[{'name': 'file_ops', 'tools': ['pdf_read', 'attach_file'], 'in_role_default': True, 'always_enabled': True}, {'name': 'code_editing', 'tools': ['read_file', 'edit_file'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_basic', 'tools': ['terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage'], 'in_role_default': True, 'always_enabled': True}, {'name': 'terminal_advanced', 'tools': ['terminal_job_start', 'terminal_job_manage', 'terminal_job_logs', 'terminal_output_get', 'terminal_pty_open', 'terminal_pty_run', 'terminal_pty_close'], 'in_role_default': False, 'always_enabled': False}, {'name': 'spreadsheet_advanced', 'tools': ['csv_read', 'csv_info', 'csv_write', 'csv_append', 'csv_sql', 'excel_read', 'excel_info', 'excel_write', 'excel_append', 'excel_search', 'excel_sheet_list', 'excel_sql'], 'in_role_default': False, 'always_enabled': False}, {'name': 'browser_basic', 'tools': ['browser_setup'], 'in_role_default': True, 'always_enabled': False}, {'name': 'browser_interaction', 'tools': ['browser_setup'], 'in_role_default': True, 'always_enabled': False}, {'name': 'browser_core', 'tools': ['browser_setup'], 'in_role_default': False, 'always_enabled': True}, {'name': 'browser_extended', 'tools': ['browser_setup'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_core', 'tools': ['terminal_exec', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage'], 'in_role_default': False, 'always_enabled': False}, {'name': 'terminal_extended', 'tools': ['terminal_rg', 'terminal_glob'], 'in_role_default': False, 'always_enabled': False}, {'name': 'files_core', 'tools': ['attach_file'], 'in_role_default': False, 'always_enabled': False}, {'name': 'context_core', 'tools': ['get_current_time', 'get_account_info'], 'in_role_default': False, 'always_enabled': False}, {'name': 'web_core', 'tools': ['web_scrape'], 'in_role_default': False, 'always_enabled': False}, {'name': 'research', 'tools': ['web_scrape', 'pdf_read'], 'in_role_default': True, 'always_enabled': False}, {'name': 'context_awareness', 'tools': ['get_current_time', 'get_account_info', 'search_messages', 'search_timeline'], 'in_role_default': True, 'always_enabled': True}, {'name': 'charts', 'tools': ['chart_render'], 'in_role_default': True, 'always_enabled': False}, {'name': 'media', 'tools': ['image_generate'], 'in_role_default': True, 'always_enabled': False}] go=[{'always_enabled': True, 'in_role_default': True, 'name': 'file_ops', 'tools': ['pdf_read', 'attach_file']}, {'always_enabled': False, 'in_role_default': False, 'name': 'code_editing', 'tools': ['read_file', 'edit_file']}, {'always_enabled': True, 'in_role_default': True, 'name': 'terminal_basic', 'tools': ['terminal_exec', 'terminal_rg', 'terminal_glob', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_advanced', 'tools': ['terminal_job_start', 'terminal_job_manage', 'terminal_job_logs', 'terminal_output_get', 'terminal_pty_open', 'terminal_pty_run', 'terminal_pty_close']}, {'always_enabled': False, 'in_role_default': False, 'name': 'spreadsheet_advanced', 'tools': ['csv_read', 'csv_info', 'csv_write', 'csv_append', 'csv_sql', 'excel_read', 'excel_info', 'excel_write', 'excel_append', 'excel_search', 'excel_sheet_list', 'excel_sql']}, {'always_enabled': False, 'in_role_default': True, 'name': 'browser_basic', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': True, 'name': 'browser_interaction', 'tools': ['browser_setup']}, {'always_enabled': True, 'in_role_default': False, 'name': 'browser_core', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': False, 'name': 'browser_extended', 'tools': ['browser_setup']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_core', 'tools': ['terminal_exec', 'terminal_output_get', 'terminal_job_logs', 'terminal_job_manage']}, {'always_enabled': False, 'in_role_default': False, 'name': 'terminal_extended', 'tools': ['terminal_rg', 'terminal_glob']}, {'always_enabled': False, 'in_role_default': False, 'name': 'files_core', 'tools': ['attach_file']}, {'always_enabled': False, 'in_role_default': False, 'name': 'context_core', 'tools': ['get_current_time', 'get_account_info']}, {'always_enabled': False, 'in_role_default': False, 'name': 'web_core', 'tools': ['web_scrape']}, {'always_enabled': False, 'in_role_default': True, 'name': 'research', 'tools': ['web_scrape', 'pdf_read']}, {'always_enabled': True, 'in_role_default': True, 'name': 'context_awareness', 'tools': ['get_current_time', 'get_account_info', 'search_messages', 'search_timeline']}, {'always_enabled': False, 'in_role_default': True, 'name': 'charts', 'tools': ['chart_render']}, {'always_enabled': False, 'in_role_default': True, 'name': 'media', 'tools': ['image_generate']}]

### 139. POST `/api/queen/{}/skills/reload` — 女王技能-重载

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ ok 为 true — python=True go=True
- ✓ kind 为 queen — python='queen' go='queen'

### 140. GET `/api/queen/{}/soul` — 女王-灵魂配置读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='queen_growth' go='queen_growth'
- ✓ enabled 为 false — python=False go=False

### 141. POST `/api/queen/create` — 自定义女王-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ queen.id 回显 — python='matrix_queen' go='matrix_queen'
- ✓ queen.name 回显 — python='Matrix Queen' go='Matrix Queen'
- ✓ queen.title 回显 — python='Probe' go='Probe'
- ✓ queen.custom 为 true — python=True go=True

### 142. POST `/api/queen/{}/skills` — 女王技能-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ name 回显 — python='matrix-custom-skill' go='matrix-custom-skill'
- ✓ installed_path 非空 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/queens/matrix_queen/skills/matrix-custom-skill' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/queens/matrix_queen/skills/matrix-custom-skill'
- ✓ replaced 为 false — python=False go=False
- ✓ enabled 为 true — python=True go=True
- ✓ provenance 相同 — python='user_ui_created' go='user_ui_created'

### 143. GET `/api/queen/{}/skills/{}/body` — 女王技能-正文读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-custom-skill' go='matrix-custom-skill'
- ✓ description 相同 — python='write matrix custom skill' go='write matrix custom skill'
- ✓ body 非空 — python='# Write Matrix Skill\n\nBody.' go='# Write Matrix Skill\n\nBody.'
- ✓ editable 为 true — python=True go=True

### 144. PATCH `/api/queen/{}/skills/{}` — 女王技能-更新开关

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-custom-skill' go='matrix-custom-skill'
- ✓ enabled 为 false — python=False go=False
- ✓ ok 为 true — python=True go=True

### 145. PUT `/api/queen/{}/skills/{}/body` — 女王技能-正文更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-custom-skill' go='matrix-custom-skill'
- ✓ installed_path 非空 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/queens/matrix_queen/skills/matrix-custom-skill' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/queens/matrix_queen/skills/matrix-custom-skill'

### 146. POST `/api/queen/{}/skills/{}/rename` — 女王技能-重命名

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ old_name 回显 — python='matrix-custom-skill' go='matrix-custom-skill'
- ✓ new_name 回显 — python='matrix-custom-skill-v2' go='matrix-custom-skill-v2'
- ✓ ok 为 true — python=True go=True

### 147. DELETE `/api/queen/{}/skills/{}` — 女王技能-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-custom-skill-v2' go='matrix-custom-skill-v2'
- ✓ removed 为 true — python=True go=True

### 148. POST `/api/queen/{}/remove` — 自定义女王-移除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='matrix_queen' go='matrix_queen'
- ✓ removed 为 true — python=True go=True

### 149. POST `/api/queen/{}/restore` — 自定义女王-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ queen_id 回显 — python='matrix_queen' go='matrix_queen'
- ✓ removed 为 false — python=False go=False

### 150. PUT `/api/queen/{}/soul` — 女王灵魂-手写保存

- Status: Python `200` / Go `200`
- Note: The soul config is a matrix-written fixture: a fresh queen has none and no API route creates it.
- ✓ 状态码为 200 — python=200 go=200
- ✓ enabled 为 true — python=True go=True
- ✓ version 为 1 — python=1 go=1
- ✓ now 条目写入 — python='write matrix soul item' go='write matrix soul item'
- ✓ history 记录 version 1 — python='edited by hand' go='edited by hand'

### 151. POST `/api/queen/{}/soul/rollback` — 女王灵魂-回滚到版本 1

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ version 为 2 — python=2 go=2
- ✓ now 条目保留 — python='write matrix soul item' go='write matrix soul item'
- ✓ history 记录回滚 — python='back to version 1' go='back to version 1'

### 152. POST `/api/queen/{}/soul/proposals/{}/decide` — 女王灵魂-接受建议

- Status: Python `200` / Go `200`
- Note: The pending proposal is a matrix-written fixture, matching the on-disk proposal format.
- ✓ 状态码为 200 — python=200 go=200
- ✓ version 为 3 — python=3 go=3
- ✓ 建议条目写入 — python='write matrix proposal item' go='write matrix proposal item'
- ✓ history 记录建议应用 — python=1 go=1

### 153. POST `/api/colonies/import/init` — Colony 导入-初始化

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ upload_id 非空 — python='f44f2a1afa37612f' go='1b2cfcee94c978a6'
- ✓ received 为 0 — python=0 go=0

### 154. POST `/api/colonies/import/init` — Colony 导入-初始化回显

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ upload_id 非空 — python='92609a0bc8ff79f9' go='575d483dc0d56db5'

### 155. PUT `/api/colonies/import/chunk/{}` — Colony 导入-分块

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ received 等于 455 — python=455 go=455

### 156. POST `/api/colonies/import/finalize/{}` — Colony 导入-完成

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ name 回显 — python='matrix_colony' go='matrix_colony'
- ✓ path 非空 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_colony' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_colony'
- ✓ files_imported 为 3 — python=3 go=3
- ✓ replaced 为 false — python=False go=False

### 157. PATCH `/api/colonies/{}/data/tables/{}/rows` — Colony 数据表-更新行

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ updated 为 1 — python=1 go=1

### 158. POST `/api/colonies/{}/worker_profiles` — Colony 工作档案-写入

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ worker_profiles 含 probe-profile — python=True go=True

### 159. GET `/api/colonies/{}/worker_profiles` — Colony 工作档案-列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ worker_profiles 含 probe-profile — python=True go=True

### 160. DELETE `/api/colonies/{}/worker_profiles/{}` — Colony 工作档案-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 为 true — python=True go=True
- ✓ profile_name 回显 — python='probe-profile' go='probe-profile'

### 161. PUT `/api/colony/{}/notifications` — Colony 通知-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ colony_id 回显 — python='matrix_colony' go='matrix_colony'
- ✓ sentinel_enabled 为 false — python=False go=False
- ✓ channel 为 telegram — python='telegram' go='telegram'

### 162. GET `/api/colony/{}/notifications` — Colony 通知-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ colony_id 回显 — python='matrix_colony' go='matrix_colony'
- ✓ sentinel_enabled 为 false — python=False go=False

### 163. PUT `/api/colony/{}/notifications` — Colony 通知-切换到 Hive 通道

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ channel 为 hive — python='hive' go='hive'

### 164. POST `/api/colony/{}/notifications/test` — Colony 通知-测试发送

- Status: Python `200` / Go `200`
- Note: The Hive channel returns its in-band not-connected result without a cloud JWT/base; the disposable homes carry neither, so no external message is sent.
- ✓ 状态码为 200 — python=200 go=200
- ✓ ok 为 false — python=False go=False
- ✓ message_id 同为 null — python=None go=None
- ✓ error 非空 — python='hive not connected (no cloud JWT/base)' go='hive not connected (no cloud JWT/base)'
- ✓ error 相同 — python='hive not connected (no cloud JWT/base)' go='hive not connected (no cloud JWT/base)'

### 165. PATCH `/api/colony/{}/tools` — Colony 工具白名单-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ colony_id 回显 — python='matrix_colony' go='matrix_colony'
- ✓ enabled_mcp_tools 为 null — python=None go=None
- ✓ refreshed_runtimes 为 0 — python=0 go=0

### 166. POST `/api/colonies/{}/rename` — Colony 重命名

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ renamed 为 true — python=True go=True
- ✓ old_name 回显 — python='matrix_colony' go='matrix_colony'
- ✓ new_name 回显 — python='matrix_colony_b' go='matrix_colony_b'

### 167. DELETE `/api/colonies/{}` — Colony 软删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='matrix_colony_b' go='matrix_colony_b'
- ✓ purged 为 false — python=False go=False

### 168. POST `/api/colonies/import` — Colony 旧版导入

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ name 回显 — python='matrix_legacy' go='matrix_legacy'
- ✓ path 非空 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/colonies/matrix_legacy' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/colonies/matrix_legacy'
- ✓ files_imported 为 3 — python=3 go=3
- ✓ replaced 为 false — python=False go=False

### 169. DELETE `/api/colonies/{}` — Colony 旧版导入-软删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='matrix_legacy' go='matrix_legacy'
- ✓ purged 为 false — python=False go=False

### 170. POST `/api/colonies/{}/scaffold` — Colony 脚手架-创建

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ colony_id 回显 — python='matrix_scaffold' go='matrix_scaffold'
- ✓ scaffolded 为 true — python=True go=True

### 171. DELETE `/api/colonies/{}` — Colony 脚手架-软删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='matrix_scaffold' go='matrix_scaffold'
- ✓ purged 为 false — python=False go=False

### 172. POST `/api/colonies/import/init` — Colony 导入-取消初始化

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ upload_id 非空 — python='44ac9ac59e4ab9e7' go='d0abd2debf807548'

### 173. DELETE `/api/colonies/import/{}` — Colony 导入-取消

- Status: Python `204` / Go `204`
- ✓ 状态码为 204 — python=204 go=204

### 174. POST `/api/skills/upload` — 技能上传-用户作用域

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ name 回显 — python='matrix-upload-skill' go='matrix-upload-skill'
- ✓ installed_path 非空 — python='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/python-home/skills/matrix-upload-skill' go='/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-77501/go-home/skills/matrix-upload-skill'
- ✓ replaced 为 false — python=False go=False
- ✓ scope 为 user — python='user' go='user'
- ✓ target_id 为 null — python=None go=None
- ✓ enabled 为 true — python=True go=True

### 175. GET `/api/skills/{}` — 技能上传-详情读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 回显 — python='matrix-upload-skill' go='matrix-upload-skill'
- ✓ description 相同 — python='write matrix uploaded skill' go='write matrix uploaded skill'
- ✓ body 非空 — python='---\nname: matrix-upload-skill\ndescription: write matrix uploaded skill\n---\n\n# Matrix Upload\n\nBody.\n' go='---\nname: matrix-upload-skill\ndescription: write matrix uploaded skill\n---\n\n# Matrix Upload\n\nBody.\n'

## Reproduce

```bash
cd /Users/mac/hive/.wt/lane-api-nonget
uv run python go_hive/scripts/api_write_matrix.py --port-python 18900 --port-go 18901
# --no-build reuses the binary at go_hive/go-hive/dist/hive-embed
```

The script starts both servers on the given local ports with throwaway
`HIVE_HOME` directories and per-side `TMPDIR`; `--keep` preserves the homes and
logs for inspection. Existing read checks live in `go_hive/scripts/api_parity.py`
and were not changed by this matrix. Machine-readable artifacts:
`matrix.json` and `route-coverage.json` in this directory.
