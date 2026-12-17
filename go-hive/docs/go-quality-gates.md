# Go 质量门禁

本文件说明 `go_hive/go-hive` 的静态检查、死代码、安全扫描与依赖台账门禁。
所有门禁都在离线、`CGO_ENABLED=0` 下运行；工具本身不进发行二进制。

## 1. 门禁一览

| 目标 | 工具 | 基线文件 | 阻断条件 |
| --- | --- | --- | --- |
| `make fmt-check` | `gofmt` | — | 有未格式化文件 |
| `make gofumpt-check` | `gofumpt`（可选） | — | 有未格式化文件；工具缺失时明确 SKIP |
| `make vet` | `go vet` | — | 任何诊断 |
| `make staticcheck-check` | `staticcheck` | `internal/quality/staticcheck_baseline.json` | 新增问题；基线过期（已修复未降线） |
| `make deadcode-check` | `deadcode` | `internal/quality/deadcode_baseline.json` | 新增不可达符号；基线过期 |
| `make gosec-check` | `gosec` | `internal/quality/gosec_baseline.json` | 新增安全问题；基线过期 |
| `make deps-check` | `dep_inventory.py` | — | 依赖清单/许可证台账与模块图不一致 |

`make lint` 依次运行上述检查；`make ci` 还会跑 test、cross、parity、parity-targets、
wiring-check、compat-check、consistency-matrix-check、coverage-registry-check、
consistency-evidence-test 与 arch-check（17 道，需要同级 Python 参考树）。
不含 Python 参考树的 mirror 布局用 `make ci-mirror`：同上但去掉 compat-check /
consistency-* / coverage-registry-check（它们要读 `core/` 与 `../scripts/`）。

## 2. 棘轮规则

三个基线门禁都按「只降不升」工作：

- 新增问题 → 失败，必须修复；
- 问题被修复 → 也失败，必须 `--update` 把上限降下来；
- 行号移动不触发失败（键里不含行号）。

对应的重生成目标是 `staticcheck-update` / `deadcode-update` /
`gosec-update`。更新基线等于**显式接受当前债务**，提交说明里要写清原因。

## 3. deadcode

工具来自独立的 `tools/` module（`golang.org/x/tools@v0.53.0`），用
`make tools` 构建到 `dist/tools/deadcode`。它不进入主模块的 `go.mod`。

已知语义边界：

- `hive/` 是对外公开包（`type X = internal.Y` 门面）。其中的导出符号即使
  没有被任何入口调用，也可能是有意的公开 API。基线里冻结了这类记录；
  **新增公开 API 触发 deadcode 新增时**，确认不是死代码后运行
  `make deadcode-update`，并在提交说明中写明「公开 API，非死代码」。
- e2e 辅助包（`e2e/*gw`）没有 `main`，也会被报告；同为已冻结项。

## 4. gosec

`gosec` 默认扫描全部规则。其中 G703（路径穿越）与 G706（日志注入）来自
污点分析，实测**结果不稳定**：同一棵树多次运行会在
`internal/server/worker_read.go` 上多出/少掉一条记录。不稳定的门禁比没有
门禁更糟，因此这两条规则被排除在基线之外，改由非阻断的
`make gosec-report` 输出完整报告（写入 `dist/gosec-report.json`）供人工审阅。

生成文件（`// Code generated ... DO NOT EDIT.`）由分析器的
`-exclude-generated` 排除，不计入基线。

## 5. 格式化工具

`gofumpt` 比 `gofmt` 更严格。它不在本机的离线 module cache 中，因此
`gofumpt-check` 在工具缺失时打印 SKIP 而不是假装通过：

```bash
go install mvdan.cc/gofumpt@v0.9.2
```

安装后再运行 `make gofumpt-check`；如果报告未格式化文件，用
`gofumpt -w .` 处理（纯格式变更，不改语义）。

## 6. 依赖台账

- `go_hive/DEPENDENCY_INVENTORY.md`：完全由 `dep_inventory.py` 生成，
  包含模块、版本、直接/间接/仅图内、编译闭包、许可证、核验缺口。
- `go_hive/go-hive/THIRD_PARTY_NOTICES.md`：第 1 节的 Go 模块表由同一脚本
  维护（标记块内），其余人工撰写的说明保持不动。

`dep_inventory.py` 只读本机 module cache：许可证从模块自带的
`LICENSE`/`COPYING`/`NOTICE` 文件识别，不按模块路径猜。未下载到本机的
模块标为 `UNVERIFIED`，并在清单 §3 列出；发行前必须补齐。

## 7. 与 `refactor-freeze` 的关系

结构重构（拆文件、移动包）只改变代码位置，不改变可观察行为。验收顺序：

```bash
make lint                        # 静态门禁必须绿
make test                        # 行为不变
make parity && make parity-targets
make refactor-freeze             # 契约文件 sha256；合法移动写 allowlist
```
