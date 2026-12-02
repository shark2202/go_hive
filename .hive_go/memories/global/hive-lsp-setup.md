---
name: hive-lsp-setup
description: Recipe for making the built-in `lsp` tool usable in a queen session — root discovery is cwd-only so all 7 servers default to unrooted; set an absolute rootDir in <cwd>/.hive/lsp.json (gopls example), plus which actions are worth calling and known server gaps
type: environment
author: reflection
learned: 2026-11-24
confirmed: 2026-11-24
---

# Hive LSP：在 queen 会话里把它用起来

适用：queen 会话需要语义级代码智能（定义、引用、实现、诊断、符号树）时。工具选型与 rg 的边界见 `hive-code-search-tooling`。

## 核心机制（已读源码确认）

- action 有 status / capabilities / diagnostics / definition / type_definition / implementation / references / hover / symbols；实现是 `go-hive/internal/lsp`（约 8380 行，完整 LSP 客户端）。
- **根探测 cwd-only**：`DiscoverServers(cwd, ...)` 只从会话工作目录开始找根标记。会话工作目录是 `.hive_go/queens/<queen>/sessions/<session>`，那儿没有 `go.mod`，所以默认 7 个服务器全部 `unrooted`、0 available、0 running。传绝对路径文件也不管用。
- 出路：`<cwd>/.hive/lsp.json` 里给服务器设 `rootDir`（绝对路径）。`discovery.go:99` 对 rootDir 存在的情况直接置 `Rooted = true`，不需要根标记。

## 一次性配置（gopls）

在会话目录建 `.hive/lsp.json`：

```json
{
  "schema_version": 1,
  "servers": {
    "gopls": {
      "command": "gopls",
      "args": ["serve"],
      "rootDir": "/Users/mac/hive/go_hive/go-hive",
      "fileTypes": [".go", ".mod", ".sum", ".work"],
      "languageId": "go"
    }
  }
}
```

之后 `lsp action=status` 应显示 `gopls available root=go.mod`。

## 路径要求（踩过）

- **必须用真实绝对路径**。会话目录里的 `repo -> 仓库` 软链接会被拒：`lsp path_rejected: file not found`。（ast_grep 认软链接，lsp 不认。）
- 文件必须在 `rootDir` 之下。

## 实测有效的调用

| 需求 | 调用 |
|---|---|
| 精确定义/签名 | `hover`（返回类型、struct 大小与偏移） |
| 谁调用了我 | `references`（含测试文件，跨包） |
| 接口有哪些实现 | `implementation`（interface → 实现类型） |
| 文件结构 | `symbols` + file（21 symbols 带行列号与签名） |
| 全仓搜符号 | `symbols` + file="*"（**会连 Go module cache 里的依赖一起搜**，噪音大） |
| 编译级检查 | `diagnostics` + file="*"（e2e 下 `_test.go` 可能超时未刷新） |

## 已知缺口

- 内置 catalog 只有 7 个服务器，`CatalogTarget = 55`（`catalog.go:22`）。
- 前端没有 typescript-language-server（全局和 `frontend/node_modules` 都没装），只有 tsserver 裸二进制在 `frontend/node_modules/.bin/tsserver`。要用 TS 语义能力需先 `npm i -D typescript-language-server`。
- 其余 bashls / pyright / yamlls 本机也没装。
