---
name: go-only-package-classification
description: 对一个只存在于 Go 侧的 internal 包做三分类判定（合理新增/可疑/应删），含正确的仓库路径、Python 等价能力搜索法、死码判定与落库格式
---

# Go-only 包三分类

判断一个**只存在于 Go 侧**的包（`internal/<pkg>`）该不该存在，输出三分类之一：`合理新增` / `可疑` / `应删`。每条结论必须带 file:line。

## 路径事实（先记牢，省掉踩坑）

| 东西 | 正确路径 |
|---|---|
| Python 源码根 | `/Users/mac/hive/core`、`/Users/mac/hive/tools` |
| Python 测试 | `/Users/mac/hive/core/tests/`（`e2e/` 下常有 harness） |
| Go 源码根 | `/Users/mac/hive/go_hive/go-hive`（`internal/`、`cmd/`） |
| **契约文件** | **`/Users/mac/hive/go_hive/contracts/`**（仓库根下，**不是** `go-hive/contracts/`，**不是** `docs/`） |

契约文件写错路径会得到「0 命中」的假结论。找不到文件时先 `find . -name "env-vars.json"`，不要凭记忆断言某变量缺失。

## 四步判定

### 第 1 步：这个包做什么

```bash
cd /Users/mac/hive/go_hive/go-hive
ls internal/<pkg>/
grep -n "^func \|^type \|^const " internal/<pkg>/*.go | grep -v _test | head -40
```

读包的 doc comment（`package <pkg>` 上面那几行）。Go 作者通常在那里写明意图和 Python 对应物，这句话是线索但**不是证据**，必须自己核。

### 第 2 步：Python 侧有没有等价能力

不要只 grep 包名字面量。按能力搜，至少覆盖三种形态：

```bash
cd /Users/mac/hive
# 1) 同名/近义模块
grep -rn "def <能力动词>" --include=*.py core/ tools/ | head -20
# 2) 相关环境变量（注意 Go 侧常改名）
grep -rn "HIVE_<猜测名>" --include=*.py core/ tools/ | head
# 3) 测试 harness —— 很多「Go 独有」其实是 Python 测试期能力的生产化
grep -rniE "<关键词>" --include=*.py core/tests/ | head -20
```

结论只能是三种之一，且都要给证据：
- **有等价能力**：给 Python 的 `file:line` + 说明机制差异。
- **部分有**：拆开写哪部分有、哪部分没有。
- **明确没有**：写出你搜过哪些模式（证明是搜索过而不是没找到）。

### 第 3 步：Go 侧是不是死码

```bash
cd /Users/mac/hive/go_hive/go-hive
# 生产调用方：按 import path 找，排除测试
grep -rn "internal/<pkg>" --include=*.go . | grep -v _test.go | wc -l
grep -rln "internal/<pkg>" --include=*.go . | grep -v _test.go
```

- 命中 **0 处生产调用 + 只有 _test.go 引用** → 死码，倾向 `应删`。
- 命中 **≥1 处生产调用** → 不是死码，按第 4 步定性。
- 包内导出的函数是否还有调用方，也要单独看（整包被 import 但某几个导出函数无人调用）。

### 第 4 步：定性

| 判据 | verdict |
|---|---|
| Python 有等价能力，Go 因语言差异换了机制，且作用域相当 | `合理新增` |
| Python 无等价能力，但 Go 侧有真实生产调用方，且填补的是 Go 架构必需的缝 | `合理新增` |
| 作用域被放大（Python 只在测试/开发期用，Go 编译进生产路径且无护栏） | `可疑`，写清误触发后果 |
| 与既有包功能重叠、或只有测试引用、或纯为绕过某个设计问题 | `应删`，写清删掉后谁受影响 |

「作用域放大」是本次审计反复出现的真实问题：Python 的 monkeypatch 式测试 seam 变成 Go 的生产环境变量开关。这类要判 `可疑` 并写明**误设置的后果**，不要因为它能编译、有调用方就判合理。

## 落库

写 `go_only_packages` 表（已注册可写），一次 `tracker_upsert`：

- `pkg`（主键，必须与种子行同名）
- `go_loc`：包内非测试行数，`cat internal/<pkg>/*.go | wc -l` 减去 `_test.go`
- `py_equiv`：`有` / `部分有` / `无` + 一句机制说明
- `py_evidence`：Python 的 `file:line` 或你搜过的模式清单
- `go_callers`：生产调用点的文件路径（排除 `_test.go`）
- `verdict`：只能是 `合理新增` / `可疑` / `应删`
- `rationale`：判据 + 证据 + 建议动作
- `done_at`：ISO 时间戳，写完这一行立刻填

**只写你负责的那几行。** `tracker_upsert` 是整行覆盖，碰别人的行会抹掉已有结论。

## 收尾

回复里只写结论摘要：包名 → verdict → 一句理由 → 关键 file:line。详细论证在 `rationale` 里，不要复述。
