# ACP runner 启动命令与必填 env 键名（部署 runbook）

**这份文件回答的问题只有一个：** 换一台机器、重新 clone 一个 hive 之后，要让某个 runner 连通它的模型网关，需要哪条启动命令、哪几个 env 键名、键名去哪里取值。

**取数条件：** 仓 `/Users/mac/workspace/go_hive`，分支 `dev`，HEAD `0441f044`，取数时刻 2026-12-13 21:31 CST。runner 事实取自 `~/go_hive/.go_hive/configuration.json`（本仓未跟踪，见下文"为什么需要这份文件"）。

## 1. 与已有文档的分工，避免第四份副本

同一件事的三个既有落点，记的都是**形状**，不是**每个 runner 需要什么**：

| 落点 | 记什么 |
|---|---|
| `docs/configuration.md` §2.4「多 agent runner」小节（约 :152） | `runners.<kind>.<id>.env` 的类型、默认值、ACP 只继承固定白名单加这张表 |
| `contracts/config-keys.json:1480` | 同一字段的契约条目：`object str->str`、默认 `{}`、`status: go_only`、go 读点见同目录 `env-config-contract-diff.md:257` |
| `docs/env-config-contract-diff.md:257` | 同一字段的环境变量契约差异行 |

所以本文件**不重述语义**，只补上面三处都没有的东西：七条真实的 command 与各自的 env 键名。

## 2. 为什么需要这份文件

2026-12-13 21:29 CST 在 HEAD `0441f044` 上实测（`git grep -l`，只算被跟踪文件）：

| 键名 | 被跟踪文件命中数 |
|---|---:|
| `GEMINI_API_KEY_AUTH_MECHANISM` | 0 |
| `GEMINI_CLI_TRUST_WORKSPACE` | 0 |
| `GOOGLE_GEMINI_BASE_URL` | 0 |
| `GEMINI_MODEL` | 0 |
| `FREEHAND_HOME` | 0 |
| `npm_config_cache` | 0 |
| `BROADTOKEN_API_KEY` | 38（全部在 `docs/reports/`、`docs/e2e-assets/` 的既有报告里，不是 runner 配置说明） |

也就是说，runner 的 env 键名与启动命令在版本库里**一条都没有**。它们只活在一份未被跟踪的 `~/go_hive/.go_hive/configuration.json` 里。这就是本文存在的理由，也是「换台机器装不通」的根因。

## 3. 七条 runner 的实测事实

`configuration.json` 里 `queen_mail.runners` 下共 7 条，`kind` 全部为 `acp`。

| runner id | 启动命令 | 该 runner 的 env 键名 | 键名性质 |
|---|---|---|---|
| `queen_claude` | `npx -y @agentclientprotocol/claude-agent-acp` | `npm_config_cache` | 无机密，指向 npm 缓存目录 |
| `queen_codex` | `npx -y @zed-industries/codex-acp` | `npm_config_cache` | 同上 |
| `queen_pi` | `npx -y --package=pi-acp --package=@earendil-works/pi-coding-agent pi-acp` | `npm_config_cache` | 同上 |
| `queen_opencode` | `npx -y opencode-ai acp` | `npm_config_cache` | 同上 |
| `queen_gemini` | `npx -y @google/gemini-cli --acp` | `GEMINI_API_KEY`、`GEMINI_API_KEY_AUTH_MECHANISM`、`GEMINI_CLI_TRUST_WORKSPACE`、`GEMINI_MODEL`、`GOOGLE_GEMINI_BASE_URL`、`GOOGLE_GENAI_API_VERSION`、`npm_config_cache` | 第 1 个是密钥，其余是非机密调参与网关地址 |
| `queen_deepseek` | `/usr/local/bin/dsh --profile acp --patch /Users/mac/go_hive/.go_hive/agents/acp/queen_deepseek/dsh-tokenbroad.patch.yml` | 无 | 凭据在 patch 文件与 dsh 自身配置里，不走 env 表 |
| `queen_freehand` | `/Users/mac/.local/bin/freehand --provider openai-chat --api-base https://token.tokenbroad.com/v1 --model deepseek-flash-1017 --api-key-env BROADTOKEN_API_KEY acp` | `BROADTOKEN_API_KEY`、`FREEHAND_HOME` | 第 1 个是密钥，第 2 个是数据目录 |

**取值一律不写进本文档。** 密钥留在 `~/go_hive/.go_hive/configuration.json`，本文只登记键名。

### 3.1 两个密钥键指向同一把值（2026-12-13 21:42 CST 实测）

`queen_gemini` 的 `GEMINI_API_KEY` 与 `queen_freehand` 的 `BROADTOKEN_API_KEY` **当前是同一个值**（等值判定 True，两者均 48 字符、31 个不同字符、纯字母数字，非占位串形状）。两条 base 的 host 也同为 `token.tokenbroad.com`。

上表按 runner 分行写，容易读成"要申请两把"。实际含义相反，三条：

1. **只需一把。** 新机器上申请或取用一把值，同时填进这两个键。
2. **轮换耦合。** 换值必须两处同时换，只换一处会让另一个 provider 立刻认证失败，而失败表现是 runner 连不上网关，不像"密钥没换"。
3. **爆炸半径合并。** 这把值泄漏等于两个 provider 同时失效，定级按两者中更贵的那个算，不按单条 runner 算。

这条事实只出现在未被跟踪的 `configuration.json` 里，版本库零记录；本文是它第一次被写进可版本化的地方。值本身仍不落盘。

**注意 `queen_deepseek` 与 `queen_freehand` 的命令里带绝对路径**，其中一条指向 `~/go_hive/.go_hive/agents/...`。这两个 runner 换机器时不能只照抄命令，路径必须先存在，否则 runner 起不来而报错看起来像 ACP 协议问题。

## 4. 版本钉死（决定已下）

`npx -y <pkg>` 不指定版本时，每次拉最新版。后果是同一份 runbook 在不同日子装出不同东西，"线上跑的是哪一版"无法回答。**决定：钉死。** 代价是升级要改文件，接受。

2026-12-13 21:31 CST 用 `npm view <pkg> version` 查得的当前版本：

| 包 | 版本 | 钉死后的命令片段 |
|---|---|---|
| `@agentclientprotocol/claude-agent-acp` | `0.117.1` | `npx -y @agentclientprotocol/claude-agent-acp@0.117.1` |
| `@zed-industries/codex-acp` | `0.16.0` | `npx -y @zed-industries/codex-acp@0.16.0` |
| `@google/gemini-cli` | `0.73.0` | `npx -y @google/gemini-cli@0.73.0 --acp` |
| `opencode-ai` | `1.19.6` | `npx -y opencode-ai@1.19.6 acp` |
| `pi-acp` | `0.0.36` | `npx -y --package=pi-acp@0.0.36 --package=@earendil-works/pi-coding-agent@1.10.0 pi-acp` |
| `@earendil-works/pi-coding-agent` | `1.10.0` | 同上 |

**本文件只给"应该改成什么"，不代为改动 `configuration.json`。** 那七个 runner 是活的，改配置等于改运行时，要单独排期并在改动后实测连通。另外：盘上全局 `gemini --version` 也是 `0.73.0`，与 npm 上的 `@google/gemini-cli` 同号，但两者是否同一发行物**未核**，所以钉版本只能钉 npm 包名加版本，不能拿全局二进制的版本号当依据。

## 5. harness 侧的三个行为（HEAD `0441f044` 实测）

1. **env 值零校验，只校验键名形态。** `validatedEnv`（`go-hive/internal/queenmail/config.go:591`）对键名走 `validEnvName`（只允许字母、下划线、非首位的数字），值只要 `raw.(string)` 成立就原样收下。`validEnvName` 不过的键**静默丢弃**，不报错。所以"我配了但它没生效"最常见的原因是键名形态不对，而不是值不对。
2. **没有 preflight。** `required.*env` 之类在 `internal/queenmail/` 与 `internal/acp/` 零命中。少配一个键，启动不会失败，只会在连接网关时以别的形式失败。
3. **`PATH` 恰恰是最好的例子，我先前写反了（2026-12-13 21:54 更正）。** `turnEnv`（HEAD `0441f044` 上 `go-hive/internal/acp/runner.go:683`，工作区 `:773`）是两个循环写同一个 map：第一段把白名单键（含 `PATH`）与 `LC_*` / `XDG_*` 塞进 `values`，第二段 `for key, value := range queen.Env { values[key] = value }` 是**赋值**。所以 `queen.Env` 里写 `PATH` 会把白名单那个 `PATH` **就地替掉**，不是叠加、不是被忽略。我早先写的「`PATH` 在继承白名单里，所以不能当作配置侧未校验的例子」是错的，作废。

   **第二层，比覆盖更安静，本节新增：** 两段都用**字面键名**做键，只有第一段的**判定**用了大写（`strings.ToUpper` 一类），而 `validEnvName`（`config.go:611`）允许小写字母。于是 `queen.Env` 里写 `Path` 或 `path`，**两个键并存**、不覆盖，`execve` 只看大写 `PATH`，小写那个成为死键，写入方以为改了行为，实际什么都没改。实测（照 HEAD 逻辑模拟）：写 `PATH` → 键数 3、覆盖成功；写 `Path` → 键数 4、覆盖失败但两个键都在；`os` 里是 `Path`、配置写 `path` → 两个键都在、键数 2。全仓 `grep -n "EqualFold\|ToLower(k"` 在 `queenmail/` 与 `acp/` 下**零命中**，没有任何大小写归一。

   **对登记表的两条要求**（这两条不是我拍的板，是实测给判据的）：`overridable=false` 的判定必须**大小写不敏感**，否则 `Path` 是绕过判据的合法写法；`validEnvName` 的字符集校验与「这个键是否允许被覆写」是两件事，前者放行 `PATH`、`LD_PRELOAD`、`NODE_OPTIONS`、`DYLD_INSERT_LIBRARIES`（四个实测全 True），不能当后者用。
4. **脱敏有一处例外。** `String()`（`go-hive/internal/queenmail/config.go` 约 :123-140）对非 `claude-code` 的 kind 把整个 `Env` 替换成 `«redacted»`，`claude-code` 保持旧形状。所以 dump 出来看不到 `GEMINI_API_KEY` 明文，但 `queen_claude` 的 env 不作此处理。

**行号说明：** 本节行号是 HEAD 上的。工作区里 `config.go` 与 `runner.go` 当前都是 `M`（脏），工作区内 `validatedEnv` 在 `:624`、`turnEnv` 在 `:773`。引用行号时须连同"HEAD 还是工作区"一起写。

## 6. 本文件不覆盖的部分

- 网关可达性与凭据有效性：不测。本文只登记键名，不验证值能用。
- `npx -y` 在钉死之前每次实际解析到哪一份：断言不了。钉死后这一问题消失，但**当前配置仍是浮动的**，所以今天仍然回答不了。
- 各 runner 对 ACP 协议的版本兼容：未测。`protocol_version` 是另一个字段，不在本文范围。
- 跨平台的 env 差异：只在 macOS（Darwin）上取过数。`PATHEXT`、`SYSTEMROOT`、`USERPROFILE` 这类键只在白名单里出现，Windows 下的实际行为未核。
