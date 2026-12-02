
### 23.4 212 个端点的密度分布

二十四个路由文件共注册 212 个端点。密度排名前六：

| 文件 | 端点数 | 行数 |
|---|---|---|
| `routes_sessions.py` | 32 | 3,265 |
| `routes_colony_workers.py` | 29 | 1,881 |
| `routes_config.py` | 22 | 1,500 |
| `routes_queens.py` | 19 | 1,058 |
| `routes_skills.py` | 14 | 1,208 |
| `routes_colonies.py` | 13 | 1,597 |

前两个文件就占了全部端点的 29%。这印证了 `server` 的定位：它是「以会话为中心的门面」，会话与殖民地 worker 是仅有的两个大面，其余（models 6、mcp 7、sentinel 7、memories 8、tasks 3、logs 1）都是薄接口。

对 Go 移植的含义很直接：接口量的 70% 集中在两个文件族里，先啃这两族就能把门面的主体打通，剩余薄接口可以按需补。

### 23.5 中间件链的真实装配顺序

`app.py` 里定义了五个中间件：`cors_middleware`（app.py:203）、`no_cache_api_middleware`（app.py:226）、`desktop_auth_middleware`（app.py:257）、`error_middleware`（app.py:269）、`access_log_middleware`（app.py:306）。但实际装配列表（app.py:942）只有四个：

```
[access_log_middleware, desktop_auth_middleware, no_cache_api_middleware, error_middleware]
```

`cors_middleware` 不在其中，说明它按需装配，或在 1176 到 1179 行的 `commercial.middleware.setup_commercial_middleware` 里被追加。读这段代码时若默认假设「CORS 一定生效」会判断错。

`desktop_auth_middleware` 是共享密钥校验，是否启用由环境变量控制（app.py:939 附近的注释）。这是桌面端与浏览器端共用一个 HTTP 服务的鉴权方式：同一套端点，两套调用方，靠一个开关区分。

### 23.6 三条 SSE 通道与它们的边界

`StreamResponse` 只出现在四个文件：`sse.py`（73 行，公共封装）、`routes_sessions.py`、`routes_workers.py`、`routes_events.py`。即流式推送有三条业务通道，分别是会话消息流、worker 输出流、事件流。

三者共享 `sse.py` 的编码与心跳逻辑，但各自的路由写在各自文件里，因此超时与断连处理不统一。这是 `server` 必须与 `host/stream_runtime.py`（见 20.5）对照阅读的地方：推送由 server 发起，数据由 stream_runtime 提供，而持久化是 fire-and-forget 的。

`session_manager.py` 有 42 个方法，是内存态会话的唯一持有者，`routes_sessions.py` 的所有端点最终都落到它上面。会话的创建、恢复、销毁、以及与磁盘的同步都在这里，它同时也是 §13 惰性重建摘要的触发方（`server/session_manager.py:2141` 先判 `is_stale` 再重建）。
