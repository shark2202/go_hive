# go-hive 依赖清单

> 本文件由 `go_hive/scripts/dep_inventory.py` 生成，请勿手工编辑。
> 校验：`cd go_hive/go-hive && make deps-check`；重生成：`make deps-update`。

## 0. 摘要

- 工具链：`go version go1.26.11 darwin/arm64`
- 外部模块 **39** 个 = 直接 **7** + 间接 **13** + 仅图内 **19**。
- 进入编译闭包的外部模块 **19** 个；其余 **20** 个不产生代码。
- 许可证已识别 **35** / 39。

## 1. 依赖清单

类别口径：直接 = `go.mod` 首个 `require` 块；间接 = 带 `// indirect` 的条目；仅图内 = 只参与最小版本选择、不写进 `go.mod`。编译闭包由 `go list -deps ./...` 判定。

| 模块 | 版本 | 类别 | 编译闭包 | 许可证 |
| --- | --- | --- | --- | --- |
| `github.com/dustin/go-humanize` | `v1.0.1` | 间接 | ✓ | MIT |
| `github.com/ebitengine/purego` | `v0.11.3` | 直接 | — | Apache-2.0 |
| `github.com/go-rod/rod` | `v0.116.2` | 直接 | ✓ | MIT |
| `github.com/go-rod/stealth` | `v0.4.9` | 直接 | ✓ | MIT |
| `github.com/google/pprof` | `v0.0.0-20260802141513-ef3492d7dac3` | 仅图内 | — | Apache-2.0 |
| `github.com/google/uuid` | `v1.6.0` | 间接 | ✓ | BSD-3-Clause |
| `github.com/hashicorp/golang-lru/v2` | `v2.0.7` | 仅图内 | — | MPL-2.0 |
| `github.com/kr/pretty` | `v0.1.0` | 仅图内 | — | UNVERIFIED |
| `github.com/mattn/go-isatty` | `v0.0.24` | 直接 | ✓ | MIT |
| `github.com/ncruces/go-strftime` | `v1.0.0` | 间接 | ✓ | MIT |
| `github.com/odvcencio/gotreesitter` | `v0.57.0` | 直接 | ✓ | MIT |
| `github.com/remyoudompheng/bigfft` | `v0.0.0-20230129092748-24d4a6f8daec` | 间接 | ✓ | BSD-3-Clause |
| `github.com/ysmood/fetchup` | `v0.2.3` | 间接 | ✓ | MIT |
| `github.com/ysmood/goob` | `v0.4.0` | 间接 | ✓ | MIT |
| `github.com/ysmood/gop` | `v0.2.0` | 仅图内 | — | UNVERIFIED |
| `github.com/ysmood/got` | `v0.40.0` | 间接 | ✓ | MIT |
| `github.com/ysmood/gotrace` | `v0.6.0` | 仅图内 | — | UNVERIFIED |
| `github.com/ysmood/gson` | `v0.7.3` | 间接 | ✓ | MIT |
| `github.com/ysmood/leakless` | `v0.9.0` | 间接 | ✓ | MIT |
| `golang.org/x/mod` | `v0.41.0` | 仅图内 | — | BSD-3-Clause |
| `golang.org/x/sync` | `v0.23.0` | 仅图内 | — | BSD-3-Clause |
| `golang.org/x/sys` | `v0.48.0` | 间接 | ✓ | BSD-3-Clause |
| `golang.org/x/tools` | `v0.50.0` | 仅图内 | — | BSD-3-Clause |
| `gopkg.in/check.v1` | `v1.0.0-20180628173108-788fd7840127` | 仅图内 | — | UNVERIFIED |
| `gopkg.in/yaml.v3` | `v3.0.1` | 直接 | ✓ | MIT AND Apache-2.0 |
| `modernc.org/cc/v4` | `v4.29.7` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/ccgo/v4` | `v4.36.1` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/fileutil` | `v1.4.0` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/gc/v2` | `v2.6.5` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/gc/v3` | `v3.1.5` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/goabi0` | `v0.2.0` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/libc` | `v1.77.1` | 间接 | ✓ | BSD-3-Clause |
| `modernc.org/mathutil` | `v1.7.1` | 间接 | ✓ | BSD-3-Clause |
| `modernc.org/memory` | `v1.12.1` | 间接 | ✓ | BSD-3-Clause |
| `modernc.org/opt` | `v0.2.0` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/sortutil` | `v1.2.1` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/sqlite` | `v1.60.1` | 直接 | ✓ | BSD-3-Clause |
| `modernc.org/strutil` | `v1.2.1` | 仅图内 | — | BSD-3-Clause |
| `modernc.org/token` | `v1.1.0` | 仅图内 | — | BSD-3-Clause |

许可证分布（39 个外部模块）：Apache-2.0 x2, BSD-3-Clause x20, MIT x11, MIT AND Apache-2.0 x1, MPL-2.0 x1, UNVERIFIED x4。

## 2. 编译闭包

共 19 个外部模块（另有本模块自身）：

- `github.com/dustin/go-humanize` `v1.0.1` — MIT
- `github.com/go-rod/rod` `v0.116.2` — MIT
- `github.com/go-rod/stealth` `v0.4.9` — MIT
- `github.com/google/uuid` `v1.6.0` — BSD-3-Clause
- `github.com/mattn/go-isatty` `v0.0.24` — MIT
- `github.com/ncruces/go-strftime` `v1.0.0` — MIT
- `github.com/odvcencio/gotreesitter` `v0.57.0` — MIT
- `github.com/remyoudompheng/bigfft` `v0.0.0-20230129092748-24d4a6f8daec` — BSD-3-Clause
- `github.com/ysmood/fetchup` `v0.2.3` — MIT
- `github.com/ysmood/goob` `v0.4.0` — MIT
- `github.com/ysmood/got` `v0.40.0` — MIT
- `github.com/ysmood/gson` `v0.7.3` — MIT
- `github.com/ysmood/leakless` `v0.9.0` — MIT
- `golang.org/x/sys` `v0.48.0` — BSD-3-Clause
- `gopkg.in/yaml.v3` `v3.0.1` — MIT AND Apache-2.0
- `modernc.org/libc` `v1.77.1` — BSD-3-Clause
- `modernc.org/mathutil` `v1.7.1` — BSD-3-Clause
- `modernc.org/memory` `v1.12.1` — BSD-3-Clause
- `modernc.org/sqlite` `v1.60.1` — BSD-3-Clause

## 3. 许可证核验缺口

以下模块未能在本机 module cache 中找到许可证原文。它们在发行前必须补齐核验：

- `github.com/kr/pretty` `v0.1.0`（仅图内，不编译）— 模块未在 cache 中
- `github.com/ysmood/gop` `v0.2.0`（仅图内，不编译）— 模块未在 cache 中
- `github.com/ysmood/gotrace` `v0.6.0`（仅图内，不编译）— 模块未在 cache 中
- `gopkg.in/check.v1` `v1.0.0-20180628173108-788fd7840127`（仅图内，不编译）— 模块未在 cache 中

补齐方式：在联网机器执行 `go mod download <module>`，或人工读取该版本归档内的许可证文件后更新判定规则。
