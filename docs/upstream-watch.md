# 上游巡检台账（go_hive ← aden-hive/hive）

运行方式：定时任务每周一 09:00 跑一轮（`schedule_prompt` 任务 `35sd67z3`（cron `0 9 * * 1`；宿主对定时任务设有效期，过期需重建））。无变化只落一行；有新版本落完整对比表。只调研、不改代码。

口径：
- 基线从 `hive_docs/00-method-and-baseline.md` 取（当前：`aden-hive`/`aden-tools` **1.0.15**、commit `6703b434`）。
- 本文件只记 **Python 上游发行线**；Go 移植线编号（`*-go.N`）见 `docs/CHANGELOG.md`，两者不混用。
- 上游本地克隆：`/Users/mac/hive`（`git fetch --tags` 后与 `origin/main` 比对）。

## 2026-12-09 · 有新版本：v1.0.16「Pictures in Skills」

- 最新 tag：`v1.0.16`（release commit `5ce5c5c21`，2026-11-29）。
- tag 之后 main 上的未发布提交：`efc548efc`「移除 X automation skill 与 X 专属选择器」（PR #7553，2026-12-03 并入）；main tip `8e66eca03`。
- 基线 `6703b434` → `origin/main`：4 个提交、17 个文件、+168 / −499。
- 主题集中在**技能面**：技能可携带图片/二进制文件；无 API 破坏性变更、无 schema 变更、无新依赖。

### 变更 × go_hive 现状

| # | 上游变更 | 上游落点 | go_hive 现状 | 差距 | 需改 |
|---|---|---|---|---|---|
| 1 | zip 上传技能不再拒绝非 UTF-8 文件（"binary file 'x' not supported yet" 移除） | `core/framework/server/routes_skills.py` `_extract_from_zip` | `internal/server/routesskills/routes_skills_upload.go:258` 仍返回同一句拒绝 | 未移植 | P1 |
| 2 | zip 里的 `__MACOSX/`、`.DS_Store` 等隐藏段跳过 | 同上 | 无（全仓 0 处 `__MACOSX`）；zip 解包只跳 `SKILL.md`（`routes_skills_upload.go:245,249`） | 未移植 | P1（与 1 同批） |
| 3 | `SkillFile.content: str \| bytes` + `file_content(raw)`：UTF-8 走文本、否则保字节 | `core/framework/skills/skill_writer.py` | `internal/skills/skill_writer.go:23` `Content string`；`write_skill_contract` 与 `agent_tools.go:372` 仍写「every other UTF-8 file」 | 未移植 | P1（1/2 的前置） |
| 4 | `write_skill(source_path=…)` 可复制二进制文件（原先整批报错退出） | `core/framework/tools/queen_lifecycle_tools.py` | `internal/skills/agent_tools.go:406,440,449-452` 收集 `binaries` 后整批报 `non-UTF8 files which the skill writer can't carry` | 未移植 | P1 |
| 5 | 复制文本文件不被多写 `\r`（`write_text` → `write_bytes`） | `skill_writer.write_skill` | `internal/skills/skill_writer.go:222` 用 `os.WriteFile`，Go 不做行尾转换 | **不适用**（Python 专有缺陷） | 否 |
| 6 | skill-installs 里二进制文件以 base64 存、接口只回 `{path, bytes}` | `install_requests.py`（`_stored`/`draft_of`/`shown_files`）、`routes_skills.py` | `internal/skills/install_requests.go:24-26,67-69,121-125` 只存/回 `{path, content}` | 未移植 | P2 |
| 7 | 前端同意弹窗把二进制文件显示为 `binary, 47 KB` | `SkillInstallConsent.tsx`、`api/skills.ts` | `frontend/src/api/skills.ts:96` 仅 `{path,content}`；`SkillInstallConsent.tsx:136` 直接渲染 `content`（`formatBytes` 已有，`src/lib/attachments.ts:10`） | 未移植 | P2 |
| 8 | 删除 `x-automation` 预设技能；`browser-automation/SKILL.md` 去掉 X/Twitter 段落；linkedin 的 See-also 去引用 | `_preset_skills/x-automation/`、`_default_skills/browser-automation/SKILL.md` | `internal/skills/_preset_skills/x-automation/SKILL.md`（16.8K）仍在；browser-automation 仍含 X；`manager_test.go:105+`、`colony/skills_surface_test.go:485+`、`queen/profiles_test.go:55` 引用它 | 未移植 | P3（内容清理，需同改 3 处测试） |
| 9 | `pyproject` 双包 1.0.15 → 1.0.16 并互 pin | `core/pyproject.toml`、`tools/pyproject.toml` | 不直接影响 Go 构建 | 见下「版本口径」 | 决策 |

### 结论

- 本轮上游改动**全部落在技能面上**，6 项待移植（1/2/3/4/6/7/8），其中 3 → 1/2/4 是一组耦合改动（不先让 `SkillFile` 收字节，后面三处都接不上），P2 的 6/7 也只在该组落地后才有意义。
- 不需要动作的两项：5（Python 专有行尾缺陷，Go 无对应路径）、9 的包 pin（Go 不消费 Python 包）。
- 一个连带影响：`write_skill(source_path=…)` 的工具描述被上游改了（"every other file, images included"），而本仓 `internal/skills/write_skill_contract.go:41` 存的是逐字冻结描述，工具面 desc 逐字对齐（47/47）会随本项一起漂移。

### 待决策：版本编号口径

上游已到 `1.0.16`，本仓最新 Go 版是 `1.0.27-go.1`，其自述上游基线为 `1.0.15`（`docs/releases/v1.0.27-go.1.md`）。`docs/CHANGELOG.md` 声明的规则是 `<上游版本>-go.<移植修订号>`，即上游 1.0.16 的下一版应叫 `1.0.16-go.2`，但 `1.0.16-go.1`…`1.0.27-go.1` 已被占用为独立递进的发行号，规则与实际已不一致（`hive_docs/00-method-and-baseline.md:48` 也登记过这条混用风险）。

- 选项 A（建议）：Go 发行号独立演进（下一版 `1.0.28-go.1`），另在 release notes 增一栏「上游基线」固定记录；同时把 `CHANGELOG` 里的规则句改成事实。
- 选项 B：回到 `<上游版本>-go.N`，下一版记 `1.0.16-go.2`，需要接受编号回退。
- 选项 C：本轮不追 1.0.16 内容，仅登记（技能面小改动，可延后）。

未决策前不写任何版本号变更。

## 2026-12-10 · 无新发布，main 上有 4 个未发布提交

- 最新 tag 仍是 `v1.0.16`（`5ce5c5c21`，2026-11-29，`gh release list` 与 `git tag` 双证）：**本轮没有新版本**。
- 上一轮记录后 main 前进 4 个提交（`8e66eca03` → `7a96ac2b5`，2026-12-09）：`f3865bbc6` MCP OAuth + streamable HTTP（+1,829/−133，20 文件）、`e3e93ced5` 重开聊天后 queen 回复重复、`c1acccfc9` 灵魂开关、`841c95367` 仅测试。
- 基线 `1.0.15` → `origin/main`：共 9 个提交、+2,100/−587。上游 `uv.lock`/`pyproject` 未再过版本，无新依赖。

### 变更 × go_hive 现状

| # | 上游变更 | 上游落点 | go_hive 现状 | 差距 | 需改 |
|---|---|---|---|---|---|
| 10 | **`http` 传输改为 MCP streamable HTTP**：原先 POST `<url>/mcp/v1`，是没有任何 MCP 服务器实现的协议，远端服务器全部失败（Slack 的 404）；改用 SDK `streamable_http_client` + 单一持久会话，连接失败给出原因而非超时 | `core/framework/loader/mcp_client.py` `open_remote_session` | `internal/tools/mcp_client.go:465`（tools/list）、`:578`（tools/call）、`:652`（liveness）仍是 `POST /mcp/v1`；`internal/tools/mcp_client.go:331` 的 `url()` 只是拼 base URL | **忠实移植了同一个缺陷**：Go 版对任何真实远端 MCP 服务器同样不可用（只有自建的 `/mcp/v1` 假服务能通，`internal/tools/mcp_pagination_test.go:252` 就是自建假服务，所以测试测不出来） | P1（功能面真实不可用；需重写 http 传输为 streamable HTTP：POST 到端点 + `Accept: application/json, text/event-stream` + 会话 id 头 + SSE 帧解析） |
| 11 | **OAuth 登录**：无 `Authorization` 头的远端服务器走 OAuth（MCP 授权规范）；令牌存 `$HIVE_HOME/mcp_oauth/<name>.json`（0600）并跨重启刷新；后台连接不发起登录，401 快速失败为 `MCP_SIGN_IN_REQUIRED`；`hive mcp run` 把同一令牌交给 mcp2cli | `mcp_oauth.py`(323)、`mcp_oauth_login.py`(205)、`mcp_errors.py`、`routes_mcp.py`（`POST .../oauth/start`、`GET/DELETE .../oauth`、`GET /api/mcp/oauth/callback`）、前端 `McpSignIn.tsx`(256) | 全仓 0 处 `mcp_oauth` / `MCP_SIGN_IN` / `oauth` 相关实现；`internal/server/routesmcp/routes_mcp.go:80-101` 只有 servers/enable/disable/health/mode/reload 九个端点；前端无 `McpSignIn.tsx` | 未移植（整个特性缺失） | P2（依赖 #10：没有 streamable HTTP 会话，OAuth 令牌也无处挂；建议与 #10 同批，或先只做 #10 并通过 `Authorization` 头支持静态令牌） |
| 12 | **重开聊天后 queen 回复重复**：`queenSegmentFor` 把「所有见过的注入」都算进段号，重访时 live 重放（500 事件 + SSE 环形缓冲）与旧页重放对同一条回复算出两个 id，按 id 合并不掉；改为只数该 iteration 内的注入（新增 `queenIterStart`/`noteQueenIterStart`/`isQueenTextDelta`/`queenIterKey`） | `core/frontend/src/lib/chat-helpers.ts`、`chat-helpers.segment-window.test.ts`(87) | `frontend/src/lib/chat-helpers.ts:703-715` 仍是旧版（`t < deltaTime` 数全部注入，无 `iterStart`），`:1096` 调用点同样是两参形式；无对应测试文件 | 未移植（同一 bug 在 Go 前端存在） | P1（用户可见重复气泡，改动 ~50 行 + 一个测试） |
| 13 | **灵魂开关**：profile 页的 Soul 段加开关，`PUT /api/queen/{id}/soul/settings` `{"enabled": bool}` 改 `soul.queens.<id>.enabled`（原子写、保留其余字段与文件，关→开可恢复）；`Switch` 支持 `label` 作可访问名 | `routes_soul.py:handle_put_soul_settings`、`QueenSoulSection.tsx`、`api/queens.ts`、`Switch.tsx` | 后端 `internal/server/routescredentials/routes_credentials_soul.go:50-54` 只挂 GET/PUT/decide/rollback/reflect，无 `soul/settings`；前端 `frontend/src/components/QueenSoulSection.tsx:144` 仍写「Turn it on in configuration.json…」；`frontend/src/api/queens.ts:277` 只有 `setSoul`；`frontend/src/components/Switch.tsx` 无 `label` 入参 | 未移植 | P2（后端 ~30 行 + 前端开关；`enabled` 的读取侧 Go 已实现，只缺写入口） |
| 8 | （上轮登记）删除 `x-automation` 预设技能 | `_preset_skills/x-automation/` | `internal/skills/_preset_skills/x-automation/SKILL.md` 仍在（402 行）；`manager_test.go`、`colony/skills_surface_test.go`、`queen/profiles_test.go` 仍引用 | 未移植（与上轮判断一致） | P3 |

### 结论

- **本轮无新发布**，所以没有新的 release body 可逐条对；上表的 10–13 是 main 上 `v1.0.16` 之后的未发布行为变更，随下一次发版才会成为「新版本内容」，届时需再核一次是否被改写。
- 优先级最高的不是新特性而是 **#10**：这是「忠实移植了上游缺陷」的典型——上游已认定为「远端服务器全部失败」的 bug，Go 版仍在用同一路径，而现有测试用的是自建 `/mcp/v1` 假服务（`mcp_pagination_test.go:252`、`cli/mcp_loader_test.go:50`），形成假绿。
- #11 是 #10 的自然延伸（OAuth 需要持久 HTTP 会话）；#12 是纯前端 50 行修复，独立可做；#13 后端只差一个写入口。
- 上轮的 6 项技能面待移植（1/2/3/4/6/7）与版本编号决策仍未落地，本轮不重复登记。

## 2026-12-11 · 无变化

- 最新 tag 仍 `v1.0.16`（`5ce5c5c21`，2026-11-29）；main tip 仍 `7a96ac2b5`（2026-12-10T00:33Z），与 2026-12-10 记录一致；无新提交、无新发布。上轮 1–13 项状态不变。完整报告（本轮对 13 项逐条 grep 复核过落点行号）：`docs/upstream-watch-20261211.md`。

## 2026-12-13 · 无变化

- 最新 tag 仍 `v1.0.16`（`5ce5c5c21`，2026-11-29）；main tip 仍 `7a96ac2b5`（2026-12-10T00:33Z），48h 内无新提交、无新发布。逐条 grep 复核 1–13 项落点行号未变：`routes_skills_upload.go:258` 仍拒二进制、`__MACOSX` 0 处、`mcp_client.go:465/578/652` 仍 `POST /mcp/v1`、`MCP_SIGN_IN` 0 处、`chat-helpers.ts` 无 `iterStart`、无 `soul/settings`、`x-automation` 预设仍在 → 全部仍未移植。

## 2026-12-14 · 无变化

- 最新 tag 仍 `v1.0.16`（release commit `5ce5c5c21`，2026-11-29）；main tip 仍 `7a96ac2b5`（2026-12-10T00:33Z）。双证：GitHub API（`releases?per_page=3` 头部仍是 v1.0.16/v1.0.15/v1.0.14；`commits?sha=main&per_page=5` 头部仍是 `7a96ac2b5`）与本地克隆 `/Users/mac/hive`（`git fetch --tags` 后 `git rev-parse origin/main` = `7a96ac2b5`、`git tag --sort=-creatordate` 最新仍 `v1.0.16`）。
- 逐条 grep 复核 1–13 项落点未漂移：`routes_skills_upload.go:258` 仍是 `binary file '%s' not supported yet`；`__MACOSX` 全仓 0 处；`skill_writer.go:23` 仍 `Content string`；`agent_tools.go:451` 仍整批拒 `non-UTF8 files`；`install_requests.go:24-26/67-69` 仍只 `{path, content}`；`frontend/src/api/skills.ts:96` 同形状、`SkillInstallConsent.tsx:136` 仍直渲 `{s.content}`；`x-automation/SKILL.md` 仍在（17,171B）；`mcp_client.go:465/578/652` 三处仍 `Post("/mcp/v1"`；`MCP_SIGN_IN` 与 `mcp_oauth` 均 0 处；`chat-helpers.ts` 的 `iterStart` 0 处（`deltaTime` 仍在 706/711）；`soul/settings` 0 处、`QueenSoulSection.tsx:144` 与 `api/queens.ts:277` 未变、`Switch.tsx` 仍无 `label` 入参（`label` 仅作为 `<label>` 元素与注释出现）→ 全部仍未移植。
- 未决策项不变：版本编号口径（上游 `1.0.16` vs 本仓 `1.0.27-go.1`），见 2026-12-09「待决策：版本编号口径」。
- **假绿项（本轮优先指认）**：#10 MCP http 传输。上游已把 `<url>/mcp/v1` 判定为「远端服务器全部失败」并改用 streamable HTTP；Go 侧三处调用点仍是 `POST /mcp/v1`（`mcp_client.go:465/578/652`），而测试用的正是自建 `/mcp/v1` 假服务（`internal/tools/mcp_pagination_test.go:252`、`internal/cli/mcp_loader_test.go:50`），于是**测试全绿、真实远端 MCP 服务器一律连不通**。这是「忠实移植了上游缺陷」的典型：加测试发现不了，只能换传输实现。优先级维持 P1。
- 05:0xZ 复核（本轮）：上面这一节独立重跑一遍结论不变（tag `v1.0.16`、main tip `7a96ac2b5`、13 项落点逐条 grep 未漂移）。一处方法差异：本次 `git fetch`（https 协议）**超时失败**（`Recv failure: Operation timed out`），本地 `origin/main` 是上一次成功拉取的旧引用，其值 `7a96ac2b5` 与 GitHub API 一致故结论不受影响；（随后重试 `git fetch --tags` **成功**，`origin/main` 仍 `7a96ac2b5`，本地引用已是新取的值；结论仍是「无变化」——只是别把一次 fetch 超时当「拉不到」。）
- **无变化**（2026-12-14 13:03 同日复核）：最新 tag 仍 `v1.0.16`（release commit `5ce5c5c21`，2026-11-29）、main tip 仍 `7a96ac2b5`（2026-12-10T00:33Z）—— API `releases?per_page=1` 与 `commits?sha=main&per_page=1` 各取一次均与上条一致；1–13 项落点再次逐条 grep 未漂移，假绿项 #10 依旧（`mcp_client.go:465/578/652` 三处 `Post("/mcp/v1"`）。本轮无新动作。

## 2026-12-14 · 无变化（已登记）· 追加新发现 #14

- 本轮独立复核（13:01 CST，与上一节的 13:03 是两次独立运行）：最新 tag 仍 `v1.0.16`（`5ce5c5c21`，2026-11-29）、main tip 仍 `7a96ac2b5`（2026-12-10T00:33:54Z）。**双证一致**：GitHub API `releases?per_page=3` / `commits?sha=main&per_page=5`，与本地 clone `/Users/mac/hive` 的 `git fetch --tags` 后 `origin/main` 同值；`git rev-list --count v1.0.16..origin/main` = 8 个提交（与「无新提交」一致）。
- 1–13 项落点本轮逐条 grep **未漂移**：`routes_skills_upload.go:258` 仍拒二进制、`__MACOSX` 仍 0 处、`skill_writer.go:23` 仍 `Content string`、`agent_tools.go:451` 仍拒非 UTF-8、`install_requests.go:26/69/123` 仍只 `{path,content}`、`frontend/src/api/skills.ts:76/96` 同、`_preset_skills/x-automation/SKILL.md` 仍在（17,171 B）、`mcp_client.go:465/578/652` 仍 `Post("/mcp/v1"`、无 `streamable_http|text/event-stream`、`mcp_oauth|MCP_SIGN_IN` 0 处、`chat-helpers.ts` 无 `iterStart`、无 `soul/settings`。
- 因此**不重复登记「无变化」**，也不新写 `docs/upstream-watch-20261214.md`（按规则只有新 tag / 新提交才写）。本节只追加一条本轮**新发现**。

### 新增 #14 · 默认 flat 工具面把 queen mail 两个工具投影掉（假绿，非上游变更）

| # | 项 | 上游落点 | go_hive 现状 | 差距 | 需改 |
|---|---|---|---|---|---|
| 14 | `list_queens` / `message_queen` 在**运行时 registry** 注册（`queen_mail` 开启且该 queen 参与时），第一轮请求 `tools[]` 里就有 | `core/framework/tools/queen_mail_tools.py:12`（`if session is None or not config.enabled or (queen_id and not config.includes(queen_id)): return 0`），由 `core/framework/tools/queen_lifecycle_tools.py:3979-3981` 调用 | 工具**能注册进 catalogue**（`session_tools_queen_mail.go`，in-process 测试全绿），但**发不出去**：`contracts/tool-definitions.json`（reference python `1.0.14`，59 个工具）**0 个** queen mail → `internal/cli/tool_surface_flat.json`（39 个名字）同样没有 → `scripts/gen_tool_surface_flat.py` 只从契约取层、**不从 catalogue 回填** → `toolcatalog.Manifest.ModelDefs`（`surface.go:260-284`）只发清单内名字，旁路仅 `StandaloneTools` / `ColonyPhaseOnly` | **行为分歧**：默认 flat 面下真实女王看不见这两个工具 | **P1** |

**实测证据**（真 `hive serve` 的请求体，经记录代理捕获）：

- `HIVE_TOOL_SURFACE` 未设（=flat，默认）：请求 `tools[]` 25 个，**无** `message_queen` / `list_queens`。
- `HIVE_TOOL_SURFACE=grouped`：请求 `tools[]` **214** 个，**有** `message_queen` 与 `list_queens`。

**为什么是假绿**：现有群邮测试要么 in-process 直接调 `Mail.Send`（`internal/queenmail/mail_test.go`、`adapters_qmail_group_test.go`），要么只断言 **catalogue**（`internal/cli/session_tools_queen_mail_test.go`）。没有任何一个用例断言 **advertised surface**（`ModelDefs()` 投影），所以「注册了」被当成「模型能用了」。这与 #10 同属一类：**测试与真实可达性之间隔了一层，而测试恰好落在近的那一侧。**

**修复模式仓库里已有先例**：`toolcatalog.ColonyPhaseOnly`（`surface.go:138`）就是同一形状——「Python 只在 colony 绑定时注册它，所以冻结契约没捕获，运行时按条件并入」。queen mail 缺一个等价物（例如 `QueenMailGated`，仅当 `queen_mail.enabled` 且该 queen 参与时并入两个名字）。按此模式改动面很小：`toolcatalog` 加一个条件集 + `ModelDefs` 多一个并入点 + 一条用例断言「enabled 时 `message_queen` 出现在 advertised names」。

**顺带记录（以免下次重复踩）**：为验证 #14 去跑真实 LLM L3 时，凭据侧现状是 —— 该 key 对 `token.tokenbroad.com` 返回 401（`无效的 API Key`），对 `api.deepseek.com` 列模型 200 但 `chat/completions` **402 Insufficient Balance**，`user/balance` = `{"is_available":false,"total_balance":"-1.01"}`。**真实 LLM 证据仍缺，原因是账户欠费，不是配置或网络**（`127.0.0.1:7890` 代理正常、直连亦通）。

### 本轮结论

1. **假绿项优先级不变**：#10（MCP http 传输忠实移植了上游已判定的缺陷）仍是 P1 榜首，测试用自建 `/mcp/v1` 假服务，真实远端一律连不通。
2. **新增 #14 同级 P1**，但它与 #10 性质不同：#10 是**忠实移植了上游缺陷**，#14 是**本仓冻结契约漏项导致的行为分歧**——上游模型看得到，本仓模型看不到。判断依据不是注释，而是 `queen_mail_tools.py:12` 的运行时注册 + 两轮实测请求体的工具数差（25 vs 214）。
3. 上轮 6 项技能面待移植（1/2/3/4/6/7）、#11 OAuth、#12 前端重复气泡、#13 灵魂开关、版本编号口径决策，状态一律不变，本轮不重复展开。

## 2026-12-17 · 无变化

- 最新 tag 仍 `v1.0.16`（release commit `5ce5c5c21`，2026-11-29）；main tip 仍 `7a96ac2b5`（2026-12-10T00:33:54Z），7 天无新提交、无新发布。双证一致：GitHub API（`releases?per_page=3` 头部 v1.0.16/v1.0.15/v1.0.14；`commits?sha=main&per_page=5` 头部 `7a96ac2b5`）与本地 clone `/Users/mac/hive`（`git fetch --tags` 后 `origin/main` = `7a96ac2b5`、最新 tag `v1.0.16`、`v1.0.16..origin/main` = 8 个提交）。
- 1–14 项落点逐条 grep 未漂移：`routes_skills_upload.go:258` 仍拒二进制、`__MACOSX` 0 处、`skill_writer.go:23` 仍 `Content string`、`agent_tools.go:451` 仍拒非 UTF-8、`install_requests.go:25-26` 仍只 `{path, content}`、`x-automation/SKILL.md` 仍在（16.8K）、`mcp_client.go:465/578/652` 三处仍 `Post("/mcp/v1"`、`streamable_http|text/event-stream` 0 处、`mcp_oauth|MCP_SIGN_IN` 0 处、`chat-helpers.ts` 无 `iterStart`（`deltaTime` 仍在 706/711）、`soul/settings` 0 处、`QueenSoulSection.tsx:144` 未变、`tool_surface_flat.json` 仍 0 个 `message_queen` → 全部仍未移植，假绿项 #10 与 #14 依旧。
- 未决策项不变：版本编号口径（上游 `1.0.16` vs 本仓 `1.0.27-go.1`）。
- 附注：台账写的定时任务 `35sd67z3` 已不在宿主任务表（`schedule_prompt list` 为空），本轮手工补跑并重建每周一 09:00 任务。
