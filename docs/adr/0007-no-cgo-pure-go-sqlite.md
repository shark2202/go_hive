# ADR-0007 禁用 cgo，纯 Go SQLite，离线六平台可复现

- 状态：Accepted
- 日期：2026-12-18

## Context

目标是以单二进制分发，在 darwin / linux / windows × amd64 / arm64 六个目标上可构建。
传统 SQLite 绑定依赖 cgo 与系统库，交叉编译需要目标平台的 C 工具链，且运行期依赖
系统 OpenSSL 版本。这会让「下载即用」变成「先装编译环境」。

## Decision

全仓库 `CGO_ENABLED=0`。SQLite 使用 `modernc.org/sqlite`（纯 Go 转译），驱动名 `sqlite`。
依赖总数压到 8 个直接依赖，构建全程 `GOPROXY=off GOSUMDB=off` 可离线完成。

## Consequences

收益：六个目标无需交叉工具链即可构建；产物不依赖系统库；构建可离线复现。

代价：纯 Go SQLite 性能低于 C 版；无法使用需要 cgo 的库（包括部分浏览器自动化方案）；
`modernc.org/sqlite` 的体积与内存占用更高。连接池刻意设 `MaxOpenConns(1)`，把并发
压力转成串行等待，换取可预测的 WAL 行为。

## Evidence

- `go-hive/go.mod`（`modernc.org/sqlite`）
- `go-hive/Makefile`（`cross` 目标、`OFFLINE` 变量）
- `internal/tracker/`、`internal/ratelimit/`（单写者连接池）
