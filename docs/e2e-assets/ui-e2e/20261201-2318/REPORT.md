# UI E2E — 2026-12-01 23:18 (Orca embedded browser, real serve)

- 服务：`/Users/mac/hive/go_hive/dist/slots/20261201-22/hive serve --host 0.0.0.0 --port 8787`
- `GET /api/health` → 200 `{"status":"ok","resources":{"renderers":9,...}}`
- 页面 1：`http://127.0.0.1:8787/` → 标题 `Hive`，侧边栏/蜂群/Hive map 正常渲染，页面文本含 **v1.0.27-go.1**
- 页面 2：点击侧边栏 “Go Hive” → `http://127.0.0.1:8787/#/colony/go-hive`，蜂群面板与历史消息渲染，SSE `[SSE] connected` 日志出现
- 网络：34 个请求，HTTP >=400 **0**
- 控制台：无 error（仅 SSE 连接日志）
- 截图：`dashboard-colony.png`（421 KB，本目录）

复现命令（Orca CLI）：

```bash
orca tab create --url http://127.0.0.1:8787/ --json
orca wait --page <id> --selector "#root > *" --json
orca exec --page <id> --command "read" --json
orca click --page <id> --element @e26 --json   # 侧边栏 Go Hive
orca eval --page <id> --expression 'document.title+"|"+(document.body.innerText.match(/v[0-9]+\.[0-9]+\.[0-9]+-go\.[0-9]+/)||["no-version"])[0]' --json
orca network --page <id> --limit 100 --json
orca screenshot --page <id>
```
