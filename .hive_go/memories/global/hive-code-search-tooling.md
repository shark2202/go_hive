---
name: hive-code-search-tooling
description: Which retrieval tool answers which question in the Hive repo — ast_grep for syntax, lsp for types/definitions/references, rg for text/config/docs — plus measured rg coverage (Go backend ~100%, frontend only 21%) and its exit-code trap
type: environment
author: reflection
learned: 2026-11-24
confirmed: 2026-11-24
---

Pick the tool by the kind of question, not by habit. All numbers measured 2026-11-24 on the go-hive repo.

## 分工

| 层 | 工具 | 依据 |
|---|---|---|
| 语法结构（"这种写法存不存在"） | ast_grep | 结构模式匹配，能做结构性否定 |
| 类型/定义/引用/实现/悬停 | lsp | 跨文件语义 |
| 文本/配置/文档/日志/构建产物/非代码 | rg | 无语法树可言的层 |

- ast_grep 工作根 = session workdir，需 `ln -s <repo> repo`（接受软链）。
- lsp 需要真实绝对路径（拒绝软链）并配 `rootDir`，步骤见 `hive-lsp-setup`。
- LSP 强在**类型解析后**的问题：这个调用到底落到哪个定义、接口谁实现、类型是什么。ast_grep 强在**语法层面**：某结构存不存在（否定结论可靠）、批量抽取。纯文本/配置/日志走 rg。

## 实测 rg 边界

- **服务端 rg 近乎无损**：`mux.HandleFunc` 首参强制字符串字面量 → 225/227 直接可抠出（GET92 POST85 DELETE20 PUT18 PATCH11 bare1，与 go/ast 逐项一致，交叉验证通过）。
- **前端 rg 只有 21% 可用**：160 个 `api.*(` 调用中，同行纯引号字面量仅 34（21%）可直接读；同行反引号无插值 7；同行反引号带 `${}` 插值 54（只看得到骨架）；首参换行 60（单行模式完全瞎）；余 5 条未归类（嵌套泛型）。
- **函数拼接 = rg 归零**：`api/skills.ts:102-103` 定义 `queenPath()`，8 处调用，`rg '/api/queen/'` 命中 0 条。
- **跨行变量**：`use-sse.ts:47` 定义 `const path = .../events...`，`:52` 才 `subscribeSse(path)`；三种 `(?s)` 跨行模式全部 0 匹配——这就是 `/sessions/{}/events` 被误判"未使用"的根因。

## 坑：rg 退出码

`0`=有匹配、`1`=无匹配、`2`=**出错**（路径不存在/正则非法）。用 `-q` 判真值时 1 和 2 必须分开，否则"目录不存在"被读成"没有匹配"，把工具故障当成结论。

## 规则

- 任何"前端调了但后端没实现"的判断，必须走 TS Compiler API / AST 做变量解析；rg 结果只能当**上界估计**并在报告里声明（与 `user-wants-verified-claims` 同一条原则）。
- 本机 rg 二进制从哪来、缺失时怎么降级：见 `hive-ripgrep-resolution`。
