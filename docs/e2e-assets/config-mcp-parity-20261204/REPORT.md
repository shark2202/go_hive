# configuration.json MCP 配置面收口 — 2026-12-04

## 目标

删除 Go 独有的 `configuration.json` `mcp` 块，使 MCP 配置面与 Python 参考一致：

- `mcp.enabled`
- `mcp.namespace`
- `mcp.timeout_seconds`
- `mcp.servers`

MCP server 只从 `<HIVE_HOME>/mcp_registry/installed.json` 加载；`HIVE_MCP_CALL_RESULT_TIMEOUT` 仍是唯一的 timeout 环境变量覆盖。

## 结果

| 指标 | 之前 | 之后 |
|---|---:|---:|
| configuration.json keys | 137 | **133** |
| sections | 22 | **21** |
| aligned | 131 | 131 |
| go_only | 4 | **0** |
| go_partial | 1 | 1 |
| unread | 1 | 1 |
| env overrides | 28 | **27** |
| boundary rules | 9 | **8** |

## 验证

```bash
cd /Users/mac/hive/go_hive/go-hive
go test -count=1 -timeout 180s ./internal/cli ./internal/tools ./internal/envcontract
```

结果：

```text
ok  github.com/shark2202/go_hive/go-hive/internal/cli  25.834s
ok  github.com/shark2202/go_hive/go-hive/internal/tools  3.943s
ok  github.com/shark2202/go_hive/go-hive/internal/envcontract  2.618s
```

完整门禁：

```bash
env -u HIVE_HOME make ci
```

结果：**rc=0**，C1–C14 全 PASS，7,099 tests，consistency evidence 322/322 OK，coverage registry 141 rows / 11 known gaps。

代码提交：

```text
317891940 fix(config): remove Go-only configuration.json mcp block
```

## 产品风险（需明确接受）

- `mcp.enabled` 全子系统 kill switch 已删除；现在只能逐个禁用 registry server。
- `mcp.namespace` 生产配置项已删除；内部 namespace 能力保留但不再由 configuration.json 开启。
- `configuration.json` 中的 `mcp` 块现在被**静默忽略**，与 Python 一致，不发出迁移警告。
- `mcp.timeout_seconds` 文件回退删除；仅保留 `HIVE_MCP_CALL_RESULT_TIMEOUT`。

这是为配置面逐键对齐接受的行为变化，不是新增功能。
