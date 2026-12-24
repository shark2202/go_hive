# formal/ — MCP Apps 宿主的形式模型

| 文件 | 作用 |
|---|---|
| `MCPAppsHost.tla` | TLA+ 状态机：动作、转移关系 `Next`、`Spec`，以及以不变量公式书写的 INV-MCPAPP-01…15 |
| `MCPAppsHost_s0.cfg` | TLC 配置 A：View 由服务端 `s0` 交付，MIME 门禁通过 |
| `MCPAppsHost_s1.cfg` | TLC 配置 B：同 A，但 View 由 `s1` 交付（验证服务端绑定不是"第一个服务端"的偶然） |

**运行（需要 Java 11+ 与 tla2tools.jar）：**

```bash
java -jar tla2tools.jar MCPAppsHost.tla -config MCPAppsHost_s0.cfg -workers auto
java -jar tla2tools.jar MCPAppsHost.tla -config MCPAppsHost_s1.cfg -workers auto
# 降级路径：复制任一 cfg，把 MimeOK = FALSE，再跑一次；不应有任何 Ready 可达状态。
```

**没有 Java 时的等价机器检查**（CI 必跑，与 TLA+ 模块逐动作同构）：

```bash
cd ../go-hive && go test ./internal/mcpapps/formal/ -v
```

两个产物必须保持同步：改 `.tla` 的动作/不变量时同步改 `checker.go`，反之亦然。不变量 ID 在设计文档、TLA+、Go 检查器三处一致。定理与证明见 [`docs/2026-12-18-mcp-apps-host-proof.md`](../docs/2026-12-18-mcp-apps-host-proof.md)。
