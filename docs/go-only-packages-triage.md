# Go-only 包三分类裁决（15 个）

- 日期：2026-11-25
- 范围：`go_hive/go-hive/internal/*` 中**只存在于 Go 侧、Python 树无同名对应物**的 15 个包
- Python 参考：`/Users/mac/hive/core`、`/Users/mac/hive/tools`
- 契约文件：`/Users/mac/hive/go_hive/contracts/`（仓库根，不在 `go-hive/` 下）
- 方式：只读源码逐行对照，未修改任何源码
- 落库：`tracker.db` 的 `go_only_packages` 表（15 行全部 `done_at` 非空）

## 0. 结论摘要

| 判定 | 包数 | 非测试 LOC | 包 |
| --- | --- | --- | --- |
| 合理新增 | 12 | 22,179 | `attachments` `charts` `claudecode` `hiveclock` `llmjudge` `logging` `lsp` `mcpregistry` `platform` `ratelimit` `senders` `visionfallback` |
| 可疑 | 1 | 2,027 | `internal/astgrep` |
| 应删 | 2 | 318 | `release`（0 LOC 生产） `toolgolden`（318） |
| 合计 | 15 | 24,524 | |

一句话：**「Go-only」整体不是冗余，12/15 是语言差异或架构缝隙的必要填补；真正需要动的只有 3 个包 —— 一个可疑（`astgrep` 无闸门进生产工具面）、两个应删（`release` 空壳、`toolgolden` 测试设施放进了生产树）。**

判据（与 `go-only-package-classification` skill 一致）：

| 判据 | verdict |
| --- | --- |
| Python 有等价能力，Go 因语言差异换机制，作用域相当 | 合理新增 |
| Python 无等价能力，但 Go 有真实生产调用方，且填补 Go 架构必需的缝 | 合理新增 |
| 作用域被放大（Python 只在测试/开发期用，Go 编译进生产路径且无护栏） | 可疑 |
| 与既有包重叠 / 只有测试引用 / 纯为绕过设计问题 | 应删 |

## 1. 合理新增（12）

| 包 | 非测试 LOC | Python 等价物 | 生产调用方 |
| --- | --- | --- | --- |
| `attachments` | 159 | `tools/src/aden_tools/utils/attachments.py:36` `:84` `:99` `:130` | `internal/server/routes_session_attachment.go:233-269`、`prepare_chat_input.go:51,67`、`tools/integrations/attach_file.go:90,97,388,389` |
| `charts` | 1,296 | `tools/src/chart_tools/tools.py:55` `:101` `:116` `:74-81` | `internal/cli/session_tools_charts.go:16,19,30,50` |
| `claudecode` | 1,627 | `core/framework/server/claude_code_queens.py:103` `:226` `:290` `:333` `:355` `:378` `:445` `:465` `:489`；`queen_mail.py:41,83`；`config.py:1097,1151` | `internal/queenmail/claude_side.go`、`internal/server/adapters_qmail.go`、`internal/server/claude_code_queens.go` |
| `hiveclock` | 38 | `core/tests/e2e/longmemeval.py:375`（仅测试期） | 4 处：`tools/integrations/local_time_csv.go`、`server/chat_runtime.go`、`agentloop/prompting.go`、`agentloop/loop.go` |
| `llmjudge` | 220 | `core/framework/testing/llm_judge.py:18` `:73` `:160` | `internal/cli/cli.go:139`（seam 注入）、`internal/cli/skill.go:1269` |
| `logging` | 187 | `core/framework/observability/logging.py:116` `:289` `:291` `:297-299` | `internal/cli/loader_soul_probe.go:26,34`、`internal/sentinel/logging.go:55,65` |
| `lsp` | 5,637 | **无**（Python 零 LSP 客户端） | `internal/cli/session_tools_code_intel.go:32-35`、`:68-71`；闸门 `tools/builtin/lsp.go:167` |
| `mcpregistry` | 8,630 | `core/framework/loader/mcp_registry.py:28` `:73` `:155` `:161` `:191` `:336` `:599` `:916`；`pipeline/stages/mcp_registry.py:20`；`loader/mcp_cli.py:38,93` | `internal/pipeline/stage_mcp_registry.go`、`server/routes_mcp.go`、`cli/mcp_config.go`、`cli/cli.go`、`cli/loader_session_runtime.go`、`cli/loader_preloaded_session.go`、`mcpregistry/mcp2cli.go`、`claudecode/claude_transcript.go` |
| `platform` | 24 | `core/framework/server/routes_sessions.py:2529-2534`、`routes_colonies.py:1427-1429` | `server/routes_colonies.go:418`、`routes_session_history.go:249` |
| `ratelimit` | 992 | `core/framework/rate_limiter.py:41`（业务窗口表）；出站节奏门**无**对应 | `llm/transport.go:45`、`agentloop/tool_rate_limit.go:23`、`server/config_meta.go:83,126,129,136,160`、`server/llm_config.go:484,492` |
| `senders` | 2,843 | `tools/src/aden_tools/senders/{registry,providers,rotation,sendlog}.py:87/50-183/84/122` | `internal/server/adapters_senders.go`、`e2e/cmd/storagecompat/main.go` |
| `visionfallback` | 526 | `core/framework/agent_loop/internals/vision_fallback.py:78` `:110` `:143` `:178` `:247` `:270-279` | `internal/agentloop/vision_caption.go:50,55,57`、`cli/loader_model_slots.go:92-93` |

### 三条值得单独记住的判定

**`lsp` 与 `astgrep` 是两个相反的结论，差别只在闸门。** 两者 Python 侧都是零实现，但 `lsp` 有 `LSPEnabled`（`internal/tools/builtin/lsp.go:167`）读 `lsp.json` 的 `settings.enabled`，默认关闭、配置缺失即整个工具不进目录 —— 5,637 行是 opt-in 的新能力，不污染 39 个默认工具面。`internal/astgrep` 没有这个闸门（见 §2）。

**`hiveclock` 是「合理新增 + 两条已登记差异」。** 机制换得对（Go 无 monkeypatch，改用 env seam + 单一 `Now()` 出口），但作用域确实从测试期扩到了生产：4 处生产调用点，误设 `HIVE_FAKE_NOW` 会让全链路时间戳静默失真且无护栏。已作为 F02（作用域放大）与 F03（契约低估，`contracts/env-vars.json` 把它标成 `literal_only` / `prod_reads=[]`，实际是 `os.Getenv(常量)` 间接引用，扫描器只认内联字面量）登记。

**`ratelimit` 不是 429 处理器。** 拆两层：窗口表是 `rate_limiter.py:41` 的忠实移植；`call_limiter.go` 的出站主动 pacing（llm/tools 桶，阻塞到窗口允许）Python 没有对应物 —— Python 只有收到 429 之后的反应式退避（`llm/litellm.py:1686`），那是另一条路径（Go `llm/provider.go:347` + `llm/transport.go:141` 承担）。默认 `nil` = 无限制，不配不生效；桶命名空间显式拒绝 `linkedin.invite.hourly` 这类业务键（`call_limiter.go:332`），不会把业务限流配置误当调用限流。

## 2. 可疑（1）

### `internal/astgrep`（2,027 LOC）

**判定：可疑 —— 无闸门进生产工具面，且注释与代码自相矛盾。**

- **Python 侧零实现**：`ast.grep|ast_grep|astgrep`、`tree.sitter|tree_sitter` 在 `core/` `tools/` 全空；`contracts/tool-definitions.json` 无 `ast_grep` 条目；文检基线只有 ripgrep 式文本搜索，无结构化模式引擎。Go 侧是 2,027 行自包含原生实现（不 exec 外部二进制），声明 13 种语言。
- **矛盾点**：`internal/cli/session_tools_code_intel.go:10-11` 注释写着「ast_grep is a post-1.0 opt-in capability」，但 `:30-31` 没有任何 opt-in 条件 —— 直接 `NewAstGrepTool` 后无条件 `appendCodeIntelligenceDef`。紧接着 `:32-35` 给 `lsp` 写了真正的闸门（`LSPEnabled` 读 `lsp.json`），同一文件内就有相反写法的对照实现。授权依据也弱：`docs/ast-grep-design.json` 的 `status` 是 `"design"`，不是 `approved`/`shipped`。
- **误触发后果**：ast-grep 的模式语法与 ripgrep 正则不同类（`$VAR` 捕获、元变量、语言特定 AST），模型在 lazy tier 里看到两个名字相似的工具存在真实误选风险；用错时跨 13 种语言的元变量误匹配会产出「看似精确实则错误的批量改写建议」，比文本 grep 的误命中危险得多。同时无条件把这份语法层依赖加进每个会话（含从不做结构化检索的会话）。
- **建议动作（二选一）**：(a) 按注释本意补上与 `lsp` 对称的配置闸门（`ast_grep.json` 的 `settings.enabled`，默认 `false`）；或 (b) 若本阶段只需与 Python 对齐，移除 `session_tools_code_intel.go:30-31` 的注册行，保留 `internal/astgrep` 作为未接线库。任一动作落地前，不应计入已验证的 parity 能力。

## 3. 应删（2）

### `internal/release`（0 非测试 LOC）

- **事实**：目录里只有 `release_script_test.go`，文件头是 `package release_test`，没有任何非测试 `.go`。`go build ./internal/release/` 直接报 `no non-test Go files`。包外 `internal/release` 零 import。
- **为什么不是合理新增**：发布流程的唯一实现在 `.github/workflows/release.yml:245` → `go_hive/scripts/release.sh`（12,849 字节，产出六平台归档）。该目录没有为发布新增任何 Go 能力，只是在 `internal/` 下给两个 shell 脚本的字符串断言找了个空壳包。
- **受影响面**：删掉不碰运行时，只丢 2 个打包回归测试。
- **建议动作**：把两个 Test 整体迁到有真实包体的位置（如 `internal/bundle` 下作 `_test.go`，或独立 `make check-packaging` 目标），保留断言、去掉空壳目录，顺带消掉 `go build ./...` 里这条噪音。注意它不参与 agent 运行时，属构建/分发侧。

### `internal/toolgolden`（318 LOC）

- **事实**：`canonical.go:98 Canonicalize`、`canonical.go:132 FromGoldenPayload`、`golden.go:49/80/95 LoadScenarios/LoadFixtures/WriteFixtures` 全仓零生产调用，18 处引用全部来自 `_test.go`（`internal/cli/task_tools_test.go:276`、`internal/tools/builtin/tool_output_golden_test.go` 等 4 个文件）。
- **是测试设施**：包自己的 doc 就写着「canonicalises tool *result* text so the two runtimes can be compared」，且 `canonical.go:12` 明说规则与 `go_hive/scripts/tool_output_golden.py` 镜像、靠人工保持同步 —— 它是跨运行时快照测试的比对器，不是运行时能力。
- **真实代价**：① 同一套规范化规则在 Python（`tool_output_golden.py:155`）与 Go（`canonical.go:98`）各维护一份、靠人工同步，漂移后表现为「测试通过但两运行时实际不一致」的假绿；② `internal/` 下出现一个可被任何生产代码 import 的包，误用即把快照去敏逻辑带进消息体。
- **建议动作**：不是删能力，是迁出生产树 —— 移到 `internal/testutil/toolgolden`（或与调用方同目录的 testhelper 子包）。4 个测试文件改 import 路径即可，覆盖率零损失。同时建议给规则加共享 fixtures 断言（两侧对同一批输入产出同一规范形）以除人工同步。

## 4. 对既有文档的修正

`docs/package-consistency-audit-20261125.md` §2 末尾把 Go-only 包整体写成「**Go-only（非缺口）**：`lsp`、`astgrep`、`quality`、`arghelp`、`hiveclock`、`release`、`hive-browser`、`hive-longmemeval`、隐藏 `queen-mail-mcp`」。

按本裁决，「非缺口」对其中 3 个不成立：`astgrep` 是可疑（无闸门进生产工具面）、`release` 与 `toolgolden`（原列表未列）应删。另注：`quality`、`arghelp`、`hive-browser`、`hive-longmemeval`、`queen-mail-mcp` 不在本轮 15 个种子行内，未做三分类，仍是未验证状态。

## 5. 未验证 / 下一步

1. `quality`、`arghelp`、`hive-browser`、`hive-longmemeval`、`queen-mail-mcp` 五个 Go-only 包未评审，需补种子行后按同一 skill 跑。
2. `senders` 的 F01（sendgrid/mailjet ESP 通道未实现）与 `hiveclock` 的 F02/F03 属能力/契约缺口，建议并入 `docs/migration-known-gaps.md` 而非本表。
3. `astgrep` 的处置（加闸门 vs 摘注册行）需产品或架构拍板，两案影响面已在 §2 写明。
