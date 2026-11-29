# bridge-mode 评估：它是什么，能否移植到 go_hive

日期：2026-11-24
对象：`/Users/mac/codes/bytecoder/docs/features/bridge-mode.md`

## 1. 它是什么

bytecoder 的 `FEATURE_BRIDGE_MODE` 是一套**远程驾驶本地 CLI** 的协议：

1. 本地 CLI 向控制面 `POST /v1/environments/bridge` 注册，拿到 `environment_id` + `environment_secret`；
2. 用 `GET /v1/environments/{id}/work/poll` 长轮询（10s 超时）领取 work；
3. `ack` 确认、`heartbeat` 续租、`stop` 取消；
4. 本地 `sessionRunner` 创建/恢复一个 REPL session 执行；
5. 工具权限请求通过 `POST /v1/sessions/{id}/events` 发到控制面，用户在网页上批准/拒绝；
6. `archive` 归档、`reconnect` 重连。

协议细节（`src/bridge/bridgeApi.ts`）：`anthropic-version: 2023-06-01`、`anthropic-beta: environments-2025-11-01`、`x-environment-runner-version`、可选 `X-Trusted-Device-Token`；401 时用 OAuth 刷新重试一次；GrowthBook `tengu_ccr_bridge` 门控。控制面是 bytecoder.ai / claude.ai 一侧的闭源服务，不是公开标准。

## 2. 能不能移植

分两种口径：

| 口径 | 结论 | 原因 |
|---|---|---|
| **原样移植**：让 go_hive 注册成 Anthropic/bytecoder 的 bridge 环境 | ❌ 不建议、也不应作为目标 | 私有 beta 协议；OAuth + GrowthBook + trusted-device 都是第三方控制面的；work 是 Claude Code REPL 会话，权限事件也是 Claude Code 的工具权限语义；go_hive 的 queen/colony 不是 REPL。还要依赖第三方账号与 ToS。 |
| **移植模式**：在 Hive 自己的控制面实现同等能力 | ✅ 可行，工作量中等 | 协议形状简单（注册/轮询/ack/心跳/会话/审批/归档），go_hive 已有大半底座。 |

## 3. go_hive 现有底座

| bridge 概念 | go_hive 对应物 | 状态 |
|---|---|---|
| environment | 一个 `hive serve` 实例（机器/目录/容量） | 需新增注册与身份 |
| work / lease | 一个 turn 请求（session + 消息） | 需新增队列/租约/ack/heartbeat |
| session | go_hive session（queen DM / colony） | 已有创建、恢复、停止；无远程 archive/reconnect |
| permission | `ask_user` 公园 + tool_tiers/allowlist | 有 park 事件，但**没有逐工具远程审批协议** |
| 长轮询 / NAT 穿透 | `internal/sentinel/listeners.go`：Telegram getUpdates、Slack Socket Mode、Hive Inbox SSE 都是 outbound | 模式已有，可直接复用 |
| 控制面 | `go-hive-cloud`（M1–M7：JWT/streamToken、SQLite、Inbox SSE、LLM 代理） | 有 auth/存储/SSE；**没有 environment/work 端点** |
| 远程 HTTP | `hive serve` + `HIVE_DESKTOP_TOKEN` | 只解决本机/内网直连，不做注册与租约 |

## 4. 如果做，最小竖切

控制面（go-hive-cloud，建议记为 M8）：

- `POST /v1/environments/bridge`（注册，返回 env_id/secret，支持 reuse）
- `GET /v1/environments/{id}/work/poll`（长轮询）
- `POST .../work/{workId}/ack|heartbeat|stop`
- `POST /v1/sessions/{id}/archive`、`.../bridge/reconnect`
- `POST /v1/sessions/{id}/events`（审批结果）
- 每 environment 的租约表、过期回收、审计。

客户端（go-hive）：

- 注册 + poll 循环 + ack + heartbeat goroutine + 断线退避；
- session runner：work → `POST /api/sessions` 或恢复已有 session；
- 权限桥：go_hive 的 `ask_user` / tool_tiers 事件 → 远程审批 → 注入回答；
- 断线重连、归档、容量上报。

安全（不可省）：

- 环境 secret 只存哈希；设备配对/可信设备；TLS；
- 服务端 ID 白名单（bytecoder 的 `^[a-zA-Z0-9_-]+$` 同样适用）；
- 远程审批必须逐次可见、可审计；不能把 `terminal_exec` 当成默认放行。

估时（真实代码量口径）：最小竖切（单环境、单会话、注册→轮询→心跳→跑一个 DM 会话→一次审批往返）约 **3–5 天**；生产化（多会话、恢复、归档、限流、审计、故障注入测试）约 **2–3 周**。

## 5. 为什么值得/不值得

- **值得**：go_hive 目前远程访问只有两条路：暴露本地 HTTP（需内网/端口/Token）或用 Telegram/Slack/邮件这类消息通道（只能聊天，不能管理会话生命周期、不能逐工具审批）。bridge 模式补的是“NAT 后面的本地 agent 被控制面租用/驾驶”的能力，和 go-hive-cloud 的私有云方向一致。
- **不值得**：如果目的只是“从 claude.ai/bytecoder.ai 控制 go_hive”，那是在借用第三方控制面与私有协议，既不可控也不合规；如果只是远程聊天，现有 channels/Sentinel 已够。

## 6. 部署拓扑：serve 作控制面，bridge 在本地 pull

可以，但要把“控制面”和“本地执行面”分开：

```
       控制面（serve --bridge-control 或 go-hive-cloud）
       ┌──────────────────────────────────────────────┐
       │ environment registry / work queue / lease    │
       │ 审批事件 / 审计 / 容量                       │
       └───────────────▲──────────────────────────────┘
                       │  worker 主动 outbound HTTPS
                       │  register → long-poll → ack → heartbeat
       ┌───────────────┴──────────────────────────────┐
       │ go_hive bridge（每台执行机一个）             │
       │  不自己跑会话：调用本机 serve 的 /api/*      │
       └───────────────┬──────────────────────────────┘
                       │ localhost HTTP/SSE
       ┌───────────────▼──────────────────────────────┐
       │ go_hive serve（本机运行时）                  │
       │ session manager / queen / colony / workers   │
       │ 会话与事件落盘在 worker 的 HIVE_HOME         │
       └──────────────────────────────────────────────┘
```

要点：

1. **方向**：永远是 worker 的 bridge 主动连控制面（长轮询或 SSE），控制面不反连 worker；NAT/防火墙后面也能用。
2. **控制面职责**：environment 注册、work 队列与租约、ack/heartbeat/stop、审批事件、审计、容量；**不存会话正文**（正文在 worker 的 HIVE_HOME），只存 environment/session 映射和状态。
3. **bridge 职责**：注册、轮询、ack、心跳、断线重连；把 work 翻译成本机 serve 的 `/api/sessions` / `/api/sessions/{id}/chat` 调用；把 `ask_user`/审批事件回传并等待答复；失败时按租约重领或上报失败。它**不直接 exec 任意 shell**，只走 serve 的会话 API。
4. **serve 作控制面**：适合单团队/自建。可以加一个 `--bridge-control` 开关把 environment/work 端点挂在 serve 上；但 serve 默认只绑 loopback、数据模型是本机会话，直接暴露公网不合适，需要 TLS + 独立 token + 限流。
5. **cloud 作控制面**：多团队/公网推荐 `go-hive-cloud`（已有 JWT/streamToken、SQLite、SSE），新增 M8 的 environment/work 端点；serve 仍是每台机器的本地执行面。
6. **会话归属**：一个 work 绑定一个 session；worker 本地已有该 session 就 resume，没有就按 work 的 goal/queen 创建。租约过期后控制面可重派，但同一 session 不能同时被两个 worker 持有（lease + generation）。
7. **审批**：bridge 收到本机 `ask_user`/工具审批请求 → 传控制面 → 控制面 UI 决定 → bridge 把答复注入本机会话并恢复；必须有超时默认拒绝和审计记录。

最小竖切建议：控制面先做“注册 + 轮询 + ack + heartbeat”，bridge 只支持“跑一个已有 DM 会话的一轮消息 + 一次 ask_user 审批”，确认闭环后再加 archive/reconnect/multi-session。



## 7. 建议

不要移植 bytecoder 的 bridge 代码本身；把它当成协议形状参考，在 `go-hive-cloud` 里做 Hive 自己的 M8：

1. 先做注册 + 长轮询 + ack/heartbeat + 跑一个已有 DM 会话；
2. 再做 `ask_user` 的远程审批闭环（这是与 Claude Code 权限模型最不一样、也最需要自研的部分）；
3. 最后补 archive/reconnect、多会话容量、审计与限流。

## 8. 能不能用自定义 webui channel 代替 bridge

可以覆盖“远程聊天”，不能单独覆盖“控制面”。

go_hive 现在已有 channel 宿主：`internal/channels`（stdio JSON-RPC 插件）+ `serve` 启动时按 `configuration.json` 的 `channels.<name>` 拉起子进程。插件可以是任意语言，方法只有：

- `open_session(queen_id, session_id?, title?)`
- `send(session_id, text, images?, display_text?)`
- `subscribe(session_id)` → `message | question | error | files | idle`
- `unsubscribe` / `set_title` / `judge`

配置示例：

```json
"channels": {
  "webui": {
    "enabled": true,
    "command": ["/path/to/webui-channel"],
    "args": [],
    "env": { "WEBUI_WS_URL": "wss://your-web-backend" }
  }
}
```

它能做：远程 WebSocket/SSE 聊天、发图、看皇后回复、显示 `ask_user` 问题并把回答作为下一条消息发回、接收 `attach_file` 文件。
它不能做：

- 列出/切换任意 session（只知道自己 open 过的 id）；
- 读取加入前的历史（`subscribe` 只收实时输出，没有 events history）；
- 看 tool_call 事件、任务、colony 面板；
- 驱动已经孵化 colony 的会话（host 会返回 `session_locked`）；
- environment 注册、work 队列、lease/ack/heartbeat、容量、多机派活；
- 工具级远程审批（只有 `ask_user` 问答；tool_tiers 是会话创建时的静态配置）。

如果让插件绕过 host 直接调本机 `/api/*`，可以补上 session 列表/历史/colony 会话；但那时它已经是一个“借 channel 壳的 bridge”，而且需要自己处理认证、租约和审批。

结论：**只要远程聊天 + 回答 ask_user，用 webui channel 最省事（2–4 天）；要多机派活、会话管理、工具审批，仍然需要 bridge/控制面。两者可以并存：channel 做消息面，bridge 做管理面。**


