# 装配地图（路由注册函数 → `app.go`）

> 由 Coordinator 依据合并后代码实测生成。
> 装配 lane 只改 `internal/server/app.go` 与新增适配器文件；不得改各路由文件的行为。
> 状态（2026-12-18 复核）：**全部 27 个导出的 `Register*Routes` 已在 `app.go` 装配**，
> `internal/server` 共 229 处 `mux.Handle*` 注册。原「待接线清单」已完成，本文件保留为装配约束参考。

## 1. 现状

`internal/server/app.go` 通过 `registerHomeRouteTables` 与 `registerLiveRouteTables` 装配全部路由表。
27 个注册函数与 14 个路由子包（`routesagents` / `routesapp` / `routesbrowser` / `routescolonies` /
`routescoloniesimport` / `routescolonytools` / `routescredentials` / `routeseventshistory` /
`routesexecution` / `routesmcp` / `routesmodels` / `routesqueens` / `routesskills` / `routeutil`）一一对应。

历史记录：2026-11-18 P0 切片时 `app.go` 只接线 4 个注册函数；wave 1 之后逐步补齐，
到 v1.0.27-go.1 已无未接线的导出注册函数。

## 2. 装配约束（仍适用）

1. **先注册具体路径，再注册 SPA catch-all**；`HandleFunc` 模式冲突会 panic，装配后必须跑一次真实 `app.Handler()` 构造测试。
2. `chat_routes.go` 已占用 `GET /api/sessions/{id}/events`、`POST .../chat`，新增 execution 路由不得重复。
3. `routes_colony_workers` 与 `routes_workers` 都含 `/api/sessions/{id}/workers`，以 `routes_colony_workers.go` 为准，`routes_workers.go` 只注册 stream/stop-all/stop/reap-timeline。
4. 所有 seam 未接线时必须返回明确的 501/503，**不得返回空 200 或假数据**。
5. 新增路由表时同步更新 `contracts/openapi.json` 与 `contracts/api-responses/`，`make compat-check` 会校验。

## 3. 非路由装配点

| 装配点 | 位置 | 说明 |
| --- | --- | --- |
| `integrations.New(...).Install(registry)` | `internal/tools/integrations/` | 集成工具安装器接入会话工具注册表（`internal/cli/session_tools.go`） |
| `colonyhost.New(...)` | `internal/host/` | Colony spawn/run/SSE 入口，供 execution 路由与 SSE 推送使用（`internal/cli/loader_colony_host.go`） |
| QueenMail / Claude Code queen | `internal/queenmail/`、`internal/claudecode/` | 在 `app.go` 中与 `routesqueens` 一同装配 |

## 4. 验收（G3）

```
cd go_hive/go-hive && make ci
CGO_ENABLED=0 go test -tags e2e -count=1 ./e2e/...
go build -o dist/hive ./cmd/hive && HIVE_HOME=/tmp/hive_smoke ./dist/hive serve --port 8787
# 冒烟：/api/health 200；POST /api/sessions 201；无 key POST /chat 503；GET / 200 或明确 404；新增路由抽样 200/4xx 非 404
```
