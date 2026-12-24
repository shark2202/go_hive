# e2e-assets/mcp-apps — MCP Apps 参考服务端

| 文件 | 作用 |
|---|---|
| `server.py` | 零依赖 stdio MCP 服务端：`get_weather`（model+app，带 `_meta.ui`）、`refresh_weather`（**仅 app**，对模型隐藏）、`ui://weather/dashboard`（`text/html;profile=mcp-app`，声明一个 `connectDomains`）。客户端声明 `io.modelcontextprotocol/ui` 时它才回声明该扩展 |
| `capture.py` | 按宿主的请求顺序驱动 `server.py`，冻结/校验 `golden.json`（`--check`） |
| `golden.json` | 5 帧：initialize / tools/list / resources/read / tools/call ×2 |

**用法：**

```bash
python3 docs/e2e-assets/mcp-apps/capture.py --check        # 帧漂移检查
cd go-hive && go test ./internal/tools/ -run TestMCPAppsEndToEndWithFixture -v   # 真实 stdio 客户端跑完整宿主路径
```

把它登记进 MCP 注册表即可在仪表盘里看到渲染效果：

```json
{"name": "weather-app", "transport": "stdio",
 "command": "python3", "args": ["docs/e2e-assets/mcp-apps/server.py"]}
```

然后要求 queen 调用 `get_weather`（需先 `HIVE_MCP_APPS_ENABLED=1` 启动 serve）。View 里的 Refresh 按钮会通过宿主代理调用对模型隐藏的 `refresh_weather`。
