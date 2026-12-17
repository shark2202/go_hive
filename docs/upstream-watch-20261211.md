# 上游巡检报告 · 2026-12-11

对象：`go_hive` ← 上游 `https://github.com/aden-hive/hive`
性质：**只读调研，未改任何代码**。台账：`docs/upstream-watch.md`；周期任务 `ri43qyjr`（每周一 09:00）。

## 1. 本轮结论

**无新版本、无新提交。**

| 项 | 值 | 取证 |
|---|---|---|
| 上游最新 release | `v1.0.16`（2026-11-29T22:56Z） | `GET /repos/aden-hive/hive/releases?per_page=5` 首条 |
| 上游最新 tag | `v1.0.16` = `5ce5c5c21` | `GET /repos/aden-hive/hive/tags?per_page=5` |
| 上游 main tip | `7a96ac2b5`（2026-12-10T00:33Z） | `GET /repos/aden-hive/hive/commits?per_page=5` |
| go_hive 声明基线 | `aden-hive`/`aden-tools` **1.0.15**（`6703b434`） | `hive_docs/00-method-and-baseline.md`、`docs/releases/v1.0.27-go.1.md` |

main tip 与 2026-12-10 轮记录逐位相同（`7a96ac2b5`）→ 本轮上游零变化，下方差距表沿用上两轮结论，**并在本轮逐条用 grep 复核过落点行号**（见 §4）。

## 2. 待移植：v1.0.16「Pictures in Skills」

上游 v1.0.16 只有技能面改动，无 API 破坏性变更、无 schema/依赖变更：技能可携带图片与二进制文件；zip 里 `__MACOSX`/`.DS_Store` 跳过；复制文本文件不再多写 `\r`；包内 API 变为 `SkillFile.content: str | bytes`、新增 `file_content(raw)`、`GET /api/sessions/{id}/skill-installs` 的二进制项回 `{"path","bytes"}`。

| # | 上游 1.0.16 变更 | go_hive 现状（本轮复核） | 差距 | 优先级 |
|---|---|---|---|---|
| 1 | zip 上传技能不再拒绝非 UTF-8 文件 | `internal/server/routesskills/routes_skills_upload.go:258` 仍返回 `binary file '%s' not supported yet` | 未移植 | P1 |
| 2 | zip 内 `__MACOSX/`、`.DS_Store` 等隐藏段跳过 | 全仓 0 处 `__MACOSX`；解包只跳 `SKILL.md` 与目录项（同文件 245/249 附近） | 未移植 | P1（与 1 同批） |
| 3 | `SkillFile.content: str \| bytes` + `file_content(raw)` | `internal/skills/skill_writer.go:23` 仍是 `Content string`；写盘 `:222` `[]byte(sf.Content)` | 未移植 | P1（1/2/4 的前置） |
| 4 | `write_skill(source_path=…)` 可复制二进制 | `internal/skills/agent_tools.go:406,440,449-452` 收集 `binaries` 后整批报 `non-UTF8 files which the skill writer can't carry` | 未移植 | P1 |
| 5 | 复制文本文件不被多写 `\r` | `skill_writer.go:222` 用 `os.WriteFile`，Go 无行尾转换 | **不适用**（Python 专有缺陷） | 否 |
| 6 | skill-installs 二进制项只回 `{path, bytes}` | `internal/skills/install_requests.go:26,123,186` 只存/回 `{path, content}` | 未移植 | P2 |
| 7 | 前端同意弹窗二进制显示 `binary, 47 KB` | `frontend/src/api/skills.ts:96` 仅 `{path,content}`；`SkillInstallConsent.tsx:136` 直渲 `content` | 未移植 | P2 |
| 8 | 删除 `x-automation` 预设技能（main，未发布） | `internal/skills/_preset_skills/x-automation/SKILL.md` 仍在（402 行）；`manager_test.go`、`colony/skills_surface_test.go`、`queen/profiles_test.go` 引用它 | 未移植 | P3（需同改 3 处测试） |
| 9 | 双包 1.0.15 → 1.0.16 并互 pin | Go 不消费 Python 包 | 不适用（版本口径另见 §5） | 决策 |

## 3. 待移植：main 上未发布（下一个 tag 才会成为"新版本内容"）

| # | 上游未发布变更 | go_hive 现状（本轮复核） | 差距 | 优先级 |
|---|---|---|---|---|
| 10 | **MCP 传输改为 streamable HTTP**（原先 `POST <url>/mcp/v1` 是没有任何服务器实现的协议，远端服务器全部失败） | `internal/tools/mcp_client.go:465,578,652` 仍 `POST /mcp/v1` → **忠实移植了上游同一缺陷**；测试用自建 `/mcp/v1` 假服务（`internal/tools/mcp_pagination_test.go:252`、`internal/cli/mcp_loader_test.go:50`）→ 假绿 | 未移植 | **P1** |
| 11 | MCP OAuth 登录（令牌 `$HIVE_HOME/mcp_oauth/<name>.json` 0600、401 → `MCP_SIGN_IN_REQUIRED`、`routes_mcp` 四个 oauth 端点、前端 `McpSignIn.tsx`） | `grep` 全仓 0 处 `mcp_oauth`/`MCP_SIGN_IN`/oauth 实现（含 `internal/server/routesmcp`） | 未移植（整个特性缺失） | P2（依赖 #10） |
| 12 | 重开聊天后 queen 回复重复（段号只数本 iteration 内注入） | `frontend/src/lib/chat-helpers.ts` 仍是旧版（无 `iterStart`/`queenIterStart`） | 未移植（同一 bug 存在于 Go 前端） | P1（~50 行 + 测试） |
| 13 | 女王灵魂开关：`PUT /api/queen/{id}/soul/settings` + profile 页开关 | `internal/server/routescredentials/routes_credentials_soul.go` 无 `soul/settings` 路由；前端 `QueenSoulSection.tsx:144` 仍指引去 configuration.json | 未移植（`enabled` 读取侧已实现，只缺写入口） | P2 |

## 4. 本轮取证方式

- 上游侧：三次 GitHub REST 调用（releases / tags / commits），非本地克隆 diff。
- 本仓侧：对 §2、§3 每一行做 `grep -n` 落点复核，行号即本轮实测；未运构建、未跑测试。
- 上一轮（12-09）做的 `6703b434..origin/main` 提交量统计（9 提交、+2,100/−587）本轮未重算，因 tip 未变。

## 5. 待决策：版本编号口径

`docs/CHANGELOG.md` 声明规则为 `<上游版本>-go.<移植修订号>`，即上游 1.0.16 的下一版应叫 `1.0.16-go.2`；但 `1.0.16-go.1`…`1.0.27-go.1` 已被占用为独立递进发行号，规则与实际不一致。

- **A（建议）**：Go 发行号独立演进（下一版 `1.0.28-go.1`），release notes 增「上游基线」固定栏，并把 CHANGELOG 的规则句改成事实。
- **B**：回到 `<上游版本>-go.N`，下一版记 `1.0.16-go.2`，接受编号回退。
- **C**：本轮不追 1.0.16 内容，仅登记。

未决策前不动任何版本号。

## 6. 未做 / 风险

- 未克隆上游做逐文件 diff；本轮"无变化"仅由 GitHub API 的 tags+commits 支撑，若上游强推改写历史则不可见。
- §2/§3 的"未移植"判定基于落点 grep，等价于"该处仍是旧实现"；不等于"整个特性完全不存在"（例外：§3 #11 已全仓检索确认缺失）。
- 优先级是移植成本与用户可见度排序，未与排期对齐。
