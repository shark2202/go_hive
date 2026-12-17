# ADR-0004 `// Parity:` 注解是可审计契约

- 状态：Accepted
- 日期：2026-12-18

## Context

这是一个逐行为对齐 Python 上游的移植项目。判断「某个行为是否真的移植过来了」不能靠读代码
印象，需要有机器可校验的映射。同时，移植过程中必然出现有意偏离，那些偏离也需要落档，
否则会被后来者当成遗漏去「修」。

## Decision

每个测试函数上方必须有一条 `// Parity: <上游路径>::<测试名>`，声明它对应上游的哪个行为；
确实没有上游对应物的测试必须写 `// Parity-exempt: <理由>`。
`scripts/check_parity.sh` 在 CI 中强制这一点，缺注解即失败。

当前规模：`// Parity:` 约 7,807 条、`// Parity-exempt:` 约 2,462 条。

## Consequences

收益：覆盖率可审计，偏离可解释；跨语言对照有稳定锚点。

代价：这些注解是**功能性注释**，不能当噪音删除——删除会让 `make ci` 失败并摧毁项目的
核心可审计性。因此注释治理策略必须把它们排除在外（见 ADR-0010）。上游重构时注解路径会
漂移，需要人工跟随。

## Evidence

- `scripts/check_parity.sh`
- `go-hive/Makefile`（`parity` / `parity-targets`）
