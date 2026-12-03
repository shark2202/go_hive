# GitHub CI 实测 — 2026-12-03

## 结论

**GitHub Actions 已真实运行并通过。** 镜像仓库
[`shark2202/go_hive`](https://github.com/shark2202/go_hive) 的 `go-hive` workflow
在提交 `72ae8abdc` 上完成：

- run: <https://github.com/shark2202/go_hive/actions/runs/47078560968>
- `quality (CGO_ENABLED=0)`：**success**
- `cross`：**6/6 success**（darwin/linux/windows × amd64/arm64）
- `make ci-mirror`：`TOTAL 7105 7105 0`；`check_parity: OK — 7105 个测试全部带有 parity 注解或豁免说明`
- workflow 文件：[`go_hive/.github/workflows/go.yml`](../../../.github/workflows/go.yml)
- 原始运行记录：[`run.json`](run.json)、[`run-list.txt`](run-list.txt)

## 配置口径

1. **镜像仓库不是 monorepo**：根目录是 `go-hive/`、`scripts/`、`contracts/`，没有
   Python `core/`。CI 使用 `make ci-mirror`，它与 `make ci` 共享 Go 侧门禁
   （fmt/vet/staticcheck/deadcode/gosec/deps/test/cross/parity/wiring/arch），
   但明确不跑 `compat-check` / `consistency-matrix-check` / `coverage-registry-check`
   ——这些需要 Python 参考树，镜像不存在，不能伪造通过。
2. **quality 跑 macOS**：测试套件含 macOS 原生 golden（`ls` 诊断文案、HFS
   时间戳精度）以及按 Darwin 冻结的 gosec 基线；Linux 交叉编译由 `cross` job
   覆盖。`gosec` 通过 `scripts/gosec_darwin.sh` 固定到同一文件集，避免 Linux
   构建标签造成基线误报。
3. **发布链路保留 workflow**：`publish_go_hive.sh` 现在同步
   `.github/workflows/` 和根 `contracts/`，因此镜像 CI 与 Go 测试所依赖的
   `contracts/skill-discovery.json` 不再缺失。
4. **完整 monorepo 门禁仍然是 `make ci`**：在 `/Users/mac/hive/go_hive/go-hive`
   下运行；镜像专用入口只是 `make ci-mirror`。

## 复现

```bash
# 本地镜像布局
cd /Users/mac/.publish-go-hive/repo/go-hive
make ci-mirror

# 远端
gh run list --repo shark2202/go_hive --limit 5
gh run view 47078560968 --repo shark2202/go_hive
```

## 维护提示

- 修改 `.github/workflows/go.yml` 后，`publish_go_hive.sh` 会带上 workflow；
  推送即触发新 run。
- `quality` 目前是 macOS runner；若改为 Ubuntu，请先把平台相关 golden 与
  gosec 基线改成按平台分文件，否则会出现真实失败。
- 镜像 CI 不证明 Python 互操作；互操作/一致性仍以 monorepo `make ci` 与
  `compat-check` 为准。
