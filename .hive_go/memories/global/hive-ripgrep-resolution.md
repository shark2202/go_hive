---
name: hive-ripgrep-resolution
description: Hive's rg is an externally provisioned binary, not embedded — resolution order (HIVE_RIPGREP_PATH, PATH, hardcoded candidates), usable-binary checks, the allow_fallback Go-walk downgrade, and the schema text that claims Python regex while the impl is Go RE2
type: environment
author: reflection
learned: 2026-11-24
confirmed: 2026-11-24
---

## rg 是外部依赖，不是内嵌（2026-11-24 核实）

- `terminal_rg` 壳出 `exec.CommandContext`（terminal_search.go:217,466）；go.mod 无 ripgrep Go 移植，仓库无随包二进制。
- 解析顺序（terminalRipgrepCandidates :66-118）：`HIVE_RIPGREP_PATH`（须绝对路径，否则**不回落**）→ `exec.LookPath("rg")` → 硬编码 `/usr/bin/rg`、`/usr/local/bin/rg`、`/opt/homebrew/bin/rg`、`/home/linuxbrew/.linuxbrew/bin/rg`、`$CARGO_HOME/bin/rg`（Windows 另一组）。
- 每个候选过 `terminalUsableRipgrep`：存在 + 非目录 + 2s 内 `--version` 输出以 `ripgrep ` 开头。
- 本机实际二进制：`~/.hermes/tools/ripgrep-15.2.0-darwin-arm64/rg`（v15.2.0，features +pcre2，PCRE2 10.45 JIT），在 PATH 第 26 段。仓库对 `.hermes` / `ripgrep-15` 零引用 → 由运行环境引导层 provision，非仓库自带。
- 缺失时：默认返回 `ripgrep_required` + 安装提示；仅 `allow_fallback=true` 且参数全在支持集内才降级为进程内 Go 遍历 + `regexp.Compile`(:579)。`extra_args`、未知 type_filter、复杂 glob 不降级。
- 并行的 `search_files` 工具是纯原生 `filepath.WalkDir`（search.go:216,413），零 rg 依赖。

## 文档漂移：schema 说 Python，实现是 Go RE2

tool schema 写 "approximate Python search / Python regex syntax"（terminal_tool_descriptions.go:98，冻结进 tool_surface_flat.json:1366、tool_contract_parity.json:1600），实现却是 Go RE2（同文件 :562 自称 "approximate Go search"）。按 Python 语法写回调模式会失败。为什么这段文字会冻进生成的 JSON：见 `hive-tool-surface-contracts`。

选哪个检索工具、rg 的实测覆盖率与退出码坑：见 `hive-code-search-tooling`。
