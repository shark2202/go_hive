# Hive 产品需求与设计文档（PRD + Design）

> 文件名：`hive_prd.md`
> 版本：1.0（文档）；产品基线：`hive 1.0.27-go.1`（Go 实现），上游语义基线：`aden-hive / aden-tools 1.0.15`
> 扫描快照：仓库 HEAD `cd0dcf47`（2026-12-19），Go 模块 `github.com/shark2202/go_hive/go-hive`（Go 1.26.11）
> 定位：**可独立交付的产品—需求—设计说明书**。不依赖仓库内其他文档即可理解产品、完成复刻、组织验收。
> 文档语言：简体中文。

---

## 0. 文档说明

### 0.1 这份文档回答什么

1. **产品是什么**：解决什么问题、给谁用、边界在哪、成功如何度量。
2. **要做什么**：按域编号的功能需求（FR）与非功能需求（NFR），每条带优先级与可判定验收标准。
3. **怎么做**：架构、模块、状态机、数据模型、协议、配置、安全与运维设计。
4. **如何复刻**：环境与依赖、构建命令、实施顺序（里程碑）、契约冻结清单、验收门禁、已知差异与风险。

### 0.2 口径与证据来源

本文把仓库中三类材料合并为单一事实源：

| 来源 | 内容 | 用法 |
| --- | --- | --- |
| `hive_docs/00–21` | 对 Python 版 Hive 本体的源码级调研（上游 1.0.15） | 产品语义与机制的权威描述（架构、AgentLoop、Colony、记忆、技能、触发器等） |
| 仓库根 `00–15`、`STATUS.md`、`DELIVERY.md`、`docs/support-matrix.md` | Go 移植的目标、历史状态快照、验收与缺口 | 迁移口径、历史快照说明、已知差异 |
| `go-hive/` 源码与测试、`contracts/*.json`、`architecture/model.yaml`、`go-hive-cloud/`、`browserbridge/`、`wxbot_channel/` | 当前可执行实现与冻结契约 | 当前产品能力、接口面、数据格式、质量门禁 |

> **数字口径提醒**：仓库内文档含多个历史快照（2026-11-18 / 11-22 / 12-18），测试数、路由数、parity 注解数随版本增长。本文对会漂移的计数一律标注“快照”；复刻验收以**你自己仓库内`make ci` 的实测输出与 `contracts/*.json`** 为准。当前冻结契约快照：OpenAPI 181 路径 / 226 操作；CLI `hive` 47 路径 + `hive-browser` 27 路径；事件类型 77；配置键 147（21 section）；环境变量 133；模块清单 273 条。

### 0.3 阅读路径

- **产品/决策者**：§1 → §2 → §3 → §4 → §12（风险与边界）
- **架构师/后端**：§5 → §6 → §7 → §8 → §9 → §10 → §11
- **前端**：§5.4 → §9.13 → §10
- **测试/质量**：§3（验收标准）→ §9.15 → §11.4 → §11.5
- **直接复刻的实施者**：§11（实施手册）→ §9（设计细节查阅）→ 附录 A–E

### 0.4 术语表

| 术语 | 定义 |
| --- | --- |
| **Hive / OpenHive** | 本产品：多 Agent 长期、并行、可审计地完成真实业务工作的运行时 + 应用 + SDK |
| **Queen** | 面向用户、长期存在的 Agent（有身份、人格、记忆、技能、Soul、会话）；每个需求由一个 Queen 会话承载 |
| **Colony** | 一个自包含目录（Queen 的 overseer 会话 + Worker 模板/配置 + Tracker + 技能 + 触发器 + Playbook） |
| **Worker** | Queen 的 AgentLoop 克隆：单一任务、更窄工具、严格预算、无人格、无长期记忆、不可再派工 |
| **AgentLoop** | 全系统唯一执行原语：一次 turn 内驱动「模型流 → 工具调用 → 回填 → 判定 → 压缩/预算/停泊」 |
| **Tracker** | 每个 Colony 一个 SQLite 共享账本；“实际做完什么”的唯一事实来源 |
| **Plan / Task** | Queen 的意图与任务清单（文件型），跨重载存活 |
| **Playbook** | 在 Tracker 行上批量编排 Worker 的脚本（Go 原生 `.play.json` 或 Python `.play.py`），重跑即续跑 |
| **Skill** | Agent Skills 标准的 `SKILL.md` 能力包，可被发现/信任/门控/热重载/由 Queen 撰写 |
| **Soul** | Queen 的自我叙事（第一人称短文本），常驻系统提示、可审阅可回滚 |
| **ReminderHub** | 在固定时点向上下文注入短 `<system-reminder>` 的注意力机制（15 类 Source × 9 个 Point） |
| **EventBus** | 每会话事件总线：77 种事件、SSE 推送、`events.jsonl` 落盘、全局事件总线 |
| **Trigger** | 定时（cron/interval）或 Webhook 唤醒会话的机制 |
| **Sentinel** | 可选自治守护：Queen 停泊时判定「继续 / 完成 / 升级给人」 |
| **Channel** | 外部聊天应用接入插件（进程内或 stdio 子进程），每个会话映射为一个 Queen session |
| **Queen Mail** | Queen 之间的信件通信（点对点 + 分组群发 + 回信链深度护栏） |
| **Claude Code Queen / ACP Agent** | 把外部编码 Agent（`claude -p` 或 ACP v1 协议进程）作为可通信 Queen/工具的适配 |
| **MCP** | Model Context Protocol：外部工具服务器（stdio/http/sse/unix），支持「工具模式」与「CLI 模式」 |
| **MCP Apps** | MCP 的 UI 扩展（`io.modelcontextprotocol/ui`）：`ui://` 资源在聊天中以沙箱 iframe 渲染 |
| **Browser Bridge** | 常驻桥进程 + Chrome 扩展，让 Agent 操作用户已登录的浏览器；`hive-browser` 为 CLI 客户端 |
| **HIVE_HOME** | 数据根目录（默认 `~/.hive`，`HIVE_HOME` 可覆盖），全部状态以文件 + 每 Colony SQLite 存储 |
| **Go 移植 / go_hive** | 本仓库的纯 Go、无 cgo 实现；与 Python 上游保持数据与协议兼容 |
| **Parity / Parity-exempt** | 每个 Go 测试必须声明的上游来源注解，或显式豁免理由 |
| **Hive Cloud / go-hive-cloud** | 云端中继（Inbox / global-db / CRM grid / LLM 代理）的客户端契约与可私有化替代实现 |

---

## 1. 产品定义

### 1.1 一句话定位

**Hive 不是一个“会调用工具的聊天机器人”，而是让多个 Agent 在真实业务中长期、并行、可审计地工作的运行时与应用。**

它由三件事构成：

1. **一个执行原语**：`AgentLoop`。Queen 是它，每个 Worker 也是它；没有节点图、没有边、没有共享数据缓冲区。
2. **一层控制平面**：预算、停泊/恢复、上下文压缩、提醒注入、事件总线、判定器、看门狗。它们不改变“谁在思考”，只决定“何时继续、何时停、何时找人、何时收尾”。
3. **一组入口与沉淀**：Dashboard / CLI / 渠道 / 触发器 / Sentinel / 记忆 / 技能 / Playbook / Soul。

### 1.2 要解决的问题

现有 LLM Agent 产品在真实业务中长期运行时普遍出现五类失败：

| 问题 | Hive 的答案 |
| --- | --- |
| **长任务活不过一次会话**：进程重启、用户离开、上下文溢出即前功尽弃 | 磁盘即真相：会话按 `parts/<seq>.json` 写穿、游标 `cursor.json` 记录待处理输入与停止标记；停泊后可跨天恢复；Colony 目录可整体导入导出 |
| **并行工作无法协调**：多个 Agent 互相覆盖、重复派发、结果不可追溯 | 单 Queen 单会话 + Colony 是部署单元；Tracker 是共享事实账本；Worker 只写注册表白名单行；Plan 存意图；EventBus/ReminderHub 传信号与注意力 |
| **上下文窗口是唯一记忆** | 三级记忆作用域 + 反思沉淀 + BM25 历史会话召回 + 可选时间线；Soul 每日带证据约束地修订 |
| **方法无法复用**：每次从零提示 | 技能（`SKILL.md`）渐进披露 + 信任门控 + 热重载 + Queen 可写；Playbook 在 Tracker 行上批量重放，重跑即续跑 |
| **自治不可控**：定时任务和“外部消息”可能偷偷唤醒 Agent 做危险操作 | 触发器/渠道/Sentinel 都受显式配置、限额、深度护栏、人类审批点（建群、Soul review 模式、凭据表单）约束 |

### 1.3 设计哲学

**Execute first, then systematize（先亲手做，再系统化）**：Queen 先自己完成一个单元（pilot），再 `write_skill` 固化为方法，最后用 `run_playbook` 在 Tracker 剩余行上并发收敛。产品不要求用户先画工作流图，而是让流程从真实执行中沉淀。

### 1.4 目标用户与核心场景

| 用户 | 核心诉求 | 典型场景 |
| --- | --- | --- |
| **业务负责人（增长/销售/内容/运营）** | 把一句话目标变成可验收结果，不必学编排框架 | 雇用领域 Queen（Growth/Sales/Content 等），委派调研、外联、内容生产、CRM 跟进 |
| **独立开发者 / 自动化工程师** | 本地可运行、可脚本化、可扩展工具与渠道；数据自己掌控 | 本地 `hive serve`，接 MCP、自写技能与 Playbook、接微信/Telegram/Slack |
| **AI 平台 / 运维** | 私有化部署、可观测、可审计、可备份回滚、多 Agent 隔离 | 多 Colony 并行、预算与速率限制、诊断包、Janitor 保留策略、私有 Cloud 替代 |
| **安全/合规评审者** | 明确信任边界、密钥不回显、危险操作可解释 | 凭据加密与只写不读、技能信任门禁、文件/网络出站策略、审计事件 |

### 1.5 产品形态与交付物

| 形态 | 入口 | 说明 |
| --- | --- | --- |
| **完整应用** | `hive serve` / `hive open` | HTTP+SSE API + 内嵌 React Dashboard（默认 `127.0.0.1:8787`） |
| **CLI** | `hive` / `hive-cred` / `hive-browser` | 会话、Queen、Colony、技能、MCP、Janitor、调试器；凭据按需取值；浏览器自动化 |
| **SDK** | Go 公开外观 `go-hive/hive` | 复用循环、Colony、事件、记忆、技能、模型层的语义化版本承诺 |
| **常驻伴生进程** | `browserbridge` | 浏览器桥（独立 Go module，零外部依赖） |
| **聊天渠道插件** | `channels.<name>`（stdio 协议） | 如 `wxbot_channel`（微信 iLink） |
| **云端/私有化服务** | `go-hive-cloud` | Inbox / global-db / CRM grid / LLM 代理 的客户端契约兼容实现 |
| **分发物** | 六平台归档 + `SHA256SUMS` + `install.sh` | 每个归档含 `hive`、`hive-cred`、`hive-browser`、`browserbridge`、LICENSE/NOTICE/README |

### 1.6 边界与非目标

| 非目标 | 说明 |
| --- | --- |
| 不重新设计产品 | Go 移植不新增上游没有的能力，不改 UI 交互，不改 Queen 人格与技能内容（Go 扩展需显式登记为 `go_extension`） |
| 不做 Python 插件 ABI 兼容 | 对等的是数据与协议，不是进程内扩展机制；渠道通过 stdio 协议桥接 |
| 不移植死代码 | 图执行器仅保留给独立 Agent/旧格式，不在 Colony 主路径 |
| 不做 OS 级沙箱 | 终端工具、Playbook、浏览器桥、渠道能力上限等于运行用户的权限；凭据加密、技能信任门禁、工具白名单是边界内的减法 |
| 不追求逐行翻译 | 内部结构可用 Go 惯用法，外部行为必须一致 |
| 不承诺未验证集成 | 第三方凭据类工具未做真实厂商调用时以支持矩阵“未验证”声明为准 |

---

## 2. 产品目标与成功度量

### 2.1 五轴产品目标（Go 移植口径）

| 目标 | 含义 | 验收证据 |
| --- | --- | --- |
| **外观一致** | 模型/前端/脚本可见的字段级逐字：HTTP/SSE 字段、tool 定义、skill 内容、env、`configuration.json`、CLI help/输出 | `contracts/*.json` + compat-check C1–C13 |
| **语义一致** | 同输入同行为同可观测结果：AgentLoop/Colony/Playbook/memory/soul/queen-mail 全链路 | 每个测试带 `// Parity:` 注解 + 双跑证据 |
| **功能一致** | 上游每个工具/路由/命令/机制在 Go 侧存在且可被真实调用 | 模块清单 273 条 0 未登记；缺口登记在 backlog |
| **特性一致** | 热重载、调度、多模态、升级兼容、MCP 热重载等机制完整 | 兼容策略 + 升级检查 |
| **无痛无损迁移** | 同一个 `HIVE_HOME` 直接可用：旧数据零丢失、启动自动迁移、可回滚 | 旧 home e2e、回滚演练、安装升级 |

冲突优先级：**语义一致 > 外观一致 > 功能一致 > 特性一致**；迁移路是硬门槛，任一不满足不得宣称交付。

### 2.2 平台优势目标

- 全仓库 `CGO_ENABLED=0`，`import "C"` 为 0；SQLite 用纯 Go `modernc.org/sqlite`。
- 六平台交叉编译：darwin / linux / windows × amd64 / arm64。
- 离线可构建可测试：`GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod`。
- 依赖显式批准；不引入 cgo 或运行时下载。

### 2.3 产品级成功指标（面向使用与复刻）

| 维度 | 指标 | 目标/判据 |
| --- | --- | --- |
| 可用性 | `hive serve` 冷启动后 `/api/health` 200；`/` 与 `/assets/*` 200（embed 构建） | 发布包实测 |
| 执行可靠性 | 用户 Stop 后重启不自动恢复；停泊/崩溃后从 parts+cursor 恢复 | 状态机与 e2e 覆盖 |
| 隔离与安全 | 越界路径/符号链接拒绝；凭据 secret 不出现在任何 API/日志/聊天正文 | 安全测试与审查 |
| 数据兼容 | 同 `HIVE_HOME` Python↔Go 双跑零丢失；升级可回滚 | G2 演练 |
| 质量门禁 | `make ci` 退出码 0（17 道门禁） | 本地与 CI 可复现 |
| 交付完整性 | 六平台归档 + SHA256SUMS + 安装脚本；解压即用 | release 检查单 |
| 记忆效果（参考） | LongMemEval-M 上游参考 82.0%（Go 提供评测入口 `hive-longmemeval`） | 作为回归指标而非营销保证 |

---

## 3. 需求规格

### 3.1 编号与优先级约定

- 功能需求：`FR-<域>-<序号>`；非功能需求：`NFR-<类>-<序号>`。
- 优先级：**P0**（首个可运行产品必须）、**P1**（完整产品必须）、**P2**（机制完整/增强）、**P3**（可选或外部条件依赖）。
- 每条需求必须有可判定验收标准；不能判定的写成设计约束。

### 3.2 FR-01 安装、启动与分发

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-01-01 | P0 | 提供单进程 HTTP 服务：`hive serve [--host 127.0.0.1] [--port 8787] [--colony NAME] [--model M] [--open] [--verbose] [--debug]` | 默认绑定回环；`GET /api/health` 200；未知端口/参数有明确错误退出码 |
| FR-01-02 | P0 | `hive open` 启动服务并打开 Dashboard；`hive --version` 输出 `hive <version>` | 实测输出与版本常量一致 |
| FR-01-03 | P0 | 六平台归档（tar.gz/zip）含 `hive`/`hive-cred`/`hive-browser`/`browserbridge` + 许可与文档 + `SHA256SUMS` | `shasum -c` 全 OK；解压后可运行 `--version` |
| FR-01-04 | P1 | `install.sh` 安装四二进制到同一 bin 目录；校验 SHA256，篡改/缺件拒装 | 负向对照（篡改 SHA256SUMS 拒装） |
| FR-01-05 | P1 | Dashboard 可嵌入单二进制（`-tags embed_ui`），无内嵌时回退磁盘 `frontend/dist` | `/`、深链、`/assets/index-*.js` 200 |
| FR-01-06 | P2 | 无前端构建环境时 `release.sh` 可降级为纯 API/CLI 二进制并明确告警 | 日志显式说明 |

### 3.3 FR-02 Hive Home 与配置

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-02-01 | P0 | 数据根默认 `~/.hive`，`HIVE_HOME` 覆盖并支持 `~` 展开；`HIVE_CONFIG_FILE` 可替换配置文件 | 单测覆盖 env 覆盖与 tilde；不创建字面 `~` 目录 |
| FR-02-02 | P0 | 启动自动创建目录骨架；`credentials/`、`secrets/` 权限 `0700` | 目录权限断言 |
| FR-02-03 | P0 | 配置唯一权威为 `$HIVE_HOME/configuration.json` + 环境变量；缺失键用默认值；部分键支持 env 覆盖 | 配置读取类型严格；坏文件回退默认 |
| FR-02-04 | P1 | 配置写入走 JSON 合并 + 原子替换；写失败 500 且内存不先行生效 | 原子写单测；热切换测试 |
| FR-02-05 | P1 | 21 个配置 section（147 键快照）与 133 个环境变量被实现并登记 | `contracts/config-keys.json`、`env-vars.json`；envcontract 门禁 |
| FR-02-06 | P2 | 配置热重载：`llm`/`queen_llm` 对运行中会话按回合切换；`vision_fallback` 下一张图生效；`worker_llm` 对新 Colony/会话生效 | 真 `serve` + 假上游 e2e |

### 3.4 FR-03 Queen 身份、人格与阶段

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-03-01 | P0 | 13 个内置 Queen 身份档案（YAML）：领域、人格原型、职位、默认工具类别、默认预设技能 | 档案列表与字段测试；`hive queen list/show` |
| FR-03-02 | P1 | 新用户默认激活 6 个 Queen（Growth、RevOps/Sales、Content、Lead Gen、Outbound、Brand & Design）；其余可“雇用/移除/恢复” | 软删除幂等；恢复；Org Chart 展示 |
| FR-03-03 | P1 | 两阶段 `independent` / `colony`；旧值归一化（`working`/`reviewing`→`colony`，`incubating`→`independent`） | 阶段切换事件 `queen_phase_changed`；工具面差异正确 |
| FR-03-04 | P1 | Queen 提示 = 静态身份/人格/角色/工具协议 + 动态后缀（时间、召回、经验、任务/Worker/Tracker）；静态前缀支持 provider 前缀缓存 | 提示分块测试；Soul 紧随身份进入系统提示 |
| FR-03-05 | P1 | Queen 专属模型、工具白名单、技能、Soul、头像/资料可配置 | `/api/queen/{id}/*` 路由与 profile 校验 |

### 3.5 FR-04 会话、聊天与附件

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-04-01 | P0 | `POST /api/sessions` 创建会话（普通 / fork-into-new-colony 分支）；返回 201 + 会话投影 | 201；请求键 `model`/`initial_prompt`/`colony_id`/`session_id`/`queen_name`/`queen_resume_from`/`initial_phase` |
| FR-04-02 | P0 | `POST /api/sessions/{id}/chat` 投递用户消息：空消息 400、未知会话 404、已 spawn colony 409 `session_locked`、无 LLM 503 | 状态码与错误体逐字 |
| FR-04-03 | P0 | `GET /api/sessions/{id}/events` 会话事件 SSE：`event: <type>` + `data: <json>`、首帧 `session_snapshot`、20s keepalive 注释、`?types=` 过滤 | 真 HTTP 流断言；非流式客户端 500 |
| FR-04-04 | P0 | 会话转录写穿持久化：`conversations/parts/<seq>.json` + `cursor.json`；同 ID 重建恢复 | create→chat→落盘→再 chat e2e |
| FR-04-05 | P1 | 会话列表（live + cold 磁盘投影）、历史游标分页（1MB 反向 tail、64KB 字段截断、20s 读超时）、标题自动生成（≤6 词，用户标题不覆盖）、`title_source` 区分 auto/user | 路由测试 + `session_title_updated` 事件 |
| FR-04-06 | P1 | 会话分支 `POST .../fork` 与 `compact-and-fork`：复制到切点、丢弃之后 parts、任务计划清空、`meta.forked_from` 记录；压缩点之前不可作分支点 | 分支测试与错误码 |
| FR-04-07 | P1 | 用户 Stop 后 `user_stopped=True` 写盘，重启不自动恢复；只有新的 `wake=True` 注入才解除 | 状态恢复测试 |
| FR-04-08 | P1 | 附件：`upload-attachment` 落盘到 `data/attachments`（0600、同名消歧）；支持图片 `image_url`、PDF 文本抽取（≤200 页，>10MB 仅路径）、CSV 前 200 行、文本内联（>256KB 只内联 8KiB 头）、`hive-attachment://` 与 `data:` URI（拒绝穿越/符号链接） | 路径安全单测；真实模型读图 e2e |
| FR-04-09 | P1 | `attach_file` 工具产物以内容块进入模型（provider 不支持时显式 not-delivered，不静默丢失） | 供应商能力矩阵测试 |
| FR-04-10 | P1 | 会话报告包 `POST .../report-bundle`：tar.gz、8 类凭据脱敏正则、`user_report.json` 标记、SHA-256、manifest，单文件 256MiB/总 1GiB 上限 | 打包与脱敏测试 |
| FR-04-11 | P2 | `ask_user` 多问题/选项卡片；凭证表单停泊与恢复；session 级 `presence`/`queen-context`/`record-message`/`cancel-queen` | 事件与路由测试 |
| FR-04-12 | P2 | 会话统计 `/stats`、`/snapshot`、`/live_tools`、`/tasks`、`/reminders`、`/workers` 读面 | 路由契约测试 |

### 3.6 FR-05 AgentLoop 执行内核

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-05-01 | P0 | 唯一执行原语：一个 turn 内「构建输入 → 流式模型 → 工具批处理 → 回填 → 判定 → 检查预算/停顿/压缩/中断」 | turn 生命周期测试；Queen/Worker/独立 Agent 共用 |
| FR-05-02 | P0 | 输入注入走队列，在迭代边界 drain；`inject_event`/`inject_trigger`；清 `user_stopped` 并唤醒 | 并发注入测试；工具执行期间到达的消息在下次模型调用前进入上下文 |
| FR-05-03 | P0 | 统一流事件：TextDelta/TextEnd/Reasoning/ ToolCall/ToolResult/Finish/StreamError；文本→`client_output_delta`，推理→`client_reasoning` | provider 流解析测试 |
| FR-05-04 | P0 | 两级流看门狗：TTFT 600s / 事件间 120s；有界重试 5 次（指数退避单次≤60s）；429/529/overloaded 容量重试 600s；上下文过大先压缩再试；continue nudge 每回合≤3 | 假上游超时/429/上下文错误测试 |
| FR-05-05 | P1 | 工具预算五层：每回合软预算（Queen 30/Colony 50/Worker 30）→ 硬停（Queen ×5=150 / Colony ×10=500 / Worker ×3=90）→ 生命周期预算（Queen 0 不限 / Worker 200）→ 上下文预算（默认 180k）→ 时间/流预算；宽限回合仅允许 `report_to_parent`/`tracker_upsert`/`task_update` | 预算测试；宽限工具过滤断言 |
| FR-05-06 | P1 | 自适应 Worker 运行预算：只采样成功且未被预算截断的 Worker；样本≥3 后中位数/p90；p90>4×中位数不收缩；下限 30；可 `HIVE_ADAPTIVE_TOOL_BUDGET=0` 关闭 | 统计收缩/证据抬升测试 |
| FR-05-07 | P1 | 上下文压缩：预留 buffer（8000 固定 / 0.4 比例 / 12000 警告）、工具结果 >30k 字符落盘、`set_output` >2k 落盘、微压缩保留最近 6 条、连续失败 3 次熔断、摘要最大 8192 tokens、超长用户消息 >100k 截头尾 | 压缩测试与 `context_compacted` 事件 |
| FR-05-08 | P1 | 停泊/恢复：`park_reason`（`TURN_DONE`/`UNKNOWN`/失败类等）写游标；恢复读回；doom-loop / 连续相同调用升级；stall check（需 judge 槽位） | `docs/e2e-assets/stall-check-e2e` 类 e2e |
| FR-05-09 | P1 | ReminderHub：9 点（SESSION_START/USER_PROMPT_SUBMIT/POST_TOOL_USE/TOOL_BUDGET_CHECKPOINT/PRE_COMPACT/POST_COMPACT/STOP/IDLE_TICK/STREAM_STALLED）×15 类 Source；统一 `<system-reminder>` 包装并附页脚；异常隔离；按角色过滤 | Source 注册矩阵测试；提醒渲染断言 |
| FR-05-10 | P1 | Judge 验收：声明 `success_criteria` 时每轮结束判定 `MET/RETRY/UNSUPPORTED`；无 judge 且声明标准时 `unsupported` 不计通过 | 判定事件 `judge_verdict`；RETRY 归一化 |
| FR-05-11 | P1 | 并行只读工具（`CONCURRENCY_SAFE_TOOLS`，上限 10）与串行写工具分区执行；每工具超时 60s（`browser_` 180s）；上下文参数由框架注入不可伪造 | 工具执行器测试 |
| FR-05-12 | P2 | 媒体/视觉：图片工具结果；纯文本主模型走 `vision_fallback` 描述（含坐标近似）；历史保留最多 2 张截图 | Caption 测试 |
| FR-05-13 | P2 | 会话花费硬上限（`HIVE_SESSION_COST_LIMIT_USD`）、工具速率限制、doom-loop 滑窗检测 | 单测 |

### 3.7 FR-06 Colony、Queen 编排与 Worker

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-06-01 | P0 | Colony 是自包含目录，绑定不可变 `ColonyBinding{name,dir,tracker_db}`；无 binding 的 Tracker 工具拒绝执行 | 绑定稳定性测试；路径不靠 session 猜 |
| FR-06-02 | P0 | Colony scaffold（幂等，不覆盖已有 triggers.json）、rename、软删除、import 分块（init/chunk/finalize/status/delete）安全解包 | 路由测试；拒绝绝对路径/`..`/符号链接逃逸 |
| FR-06-03 | P0 | `run_worker` 批量派工立即返回；Worker 并发上限 4（`HIVE_MAX_CONCURRENT_WORKERS`），超限入 `_pending_queue` 顺序提升；幂等键 TTL 300s、自动复活≤3 | 派工/排队测试 |
| FR-06-04 | P0 | Worker 继承 Queen 的 AgentLoop 但不继承编排权/Queen-only 工具；Worker 不可再派工、不可直接面对用户 | 工具面剥离测试 |
| FR-06-05 | P0 | Worker 报告 `report_to_parent(status,summary,data)` → `subagent_report` → Queen 收到 `[WORKER_REPORT]` 用户回合，含 `batch_remaining` | 真实 e2e；`batch_remaining==0` 才最终验收 |
| FR-06-06 | P1 | Worker 状态机 `QUEUED→PENDING→RUNNING→COMPLETED/FAILED/STOPPED`；结果状态 `success/partial/failed/timeout/stopped`；停止宽限 10s | 状态转换测试 |
| FR-06-07 | P1 | 软超时（默认 600s）到点广播 `[SOFT TIMEOUT]`；硬超时 `max(4×soft, soft+600)` 上限 3600s，强制停止并合成 timeout 结果 | 超时测试 |
| FR-06-08 | P1 | `resume_worker_ids` + `guidance` 从保存转录恢复，累计工具调用数不重置；可提高 `max_iterations` | 恢复测试 |
| FR-06-09 | P1 | Worker Profiles（`/worker_profiles` CRUD）：工具、模型、浏览器 profile、凭据 alias 绑定；每 Worker 独立标签组、可指定 Chrome Profile | 路由测试与浏览器隔离测试 |
| FR-06-10 | P1 | 会话建群（fork session into colony）：复制会话 + 压缩 + seed conversation + tracker 初始化；原 session 锁定（`colony_spawned`）必须 compact-and-fork 才能继续 | `session_locked` 409；建群流程 e2e |
| FR-06-11 | P1 | Playbook：Go 原生 JSON `.play.json` 与 Python `.play.py`（外部 python3 + stdio JSON-RPC）；`meta{name,description,concurrency=8,max 32}` + `run(args)`；API `tracker_query/tracker_count/worker/converge/lane/deadletter/log/phase` | 收敛/重试退避/限速/死信/resume 测试；字段级对齐证据 |
| FR-06-12 | P1 | Playbook 运行：短跑≤1.5s 直接返回；长跑返回 `started + run_id` 后台收敛；完成注入 `[PLAYBOOK_COMPLETE]`；`get/stop/list` 状态 | run log 写 `colony.db` `playbook_runs` |
| FR-06-13 | P2 | 监控与控制：`stop_worker`、`inject_message`、worker 列表/详情/转录/reap-timeline/stream、stop-all；doom-loop 升级 `[WORKER_ESCALATION]` → `list_worker_questions` → `reply_to_worker` | 真实 serve e2e |

### 3.8 FR-07 状态与协调（Tracker / Plan / EventBus）

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-07-01 | P0 | Tracker SQLite schema v3：`_tracker_registry`、`_tracker_meta`、`_tracker_changes`；每 Colony 一个 `tracker/tracker.db`（WAL） | schema 测试；变更触发器自动工作 |
| FR-07-02 | P0 | 四个工具：`tracker_sql`（Queen only，原生 SQL）、`tracker_register_writable`（Queen only，校验表/列/唯一索引 key）、`tracker_upsert`（Queen+Worker，key upsert/append）、`tracker_query`（只读 SELECT） | 权限与幂等测试 |
| FR-07-03 | P0 | SQL 护栏：拒 `ATTACH/DETACH/PRAGMA/VACUUM/REINDEX/load_extension`；`_` 前缀表拒绝 DDL/DML、允许 SELECT；单次≤20 语句；变更日志≤10,000 条 | 拒绝分支测试 |
| FR-07-04 | P0 | EventBus：每会话环形历史（默认 1000）、订阅/退订/按类型等待、持久化 `events.jsonl`、写盘剥离 `full_request`；`HIVE_DEBUG_EVENTS=1` 写 `event_logs/` | 事件测试与去重 seq |
| FR-07-05 | P0 | 事件模型统一信封：`type/stream_id/node_id/execution_id/data/timestamp/correlation_id/colony_id/seq`（+可选 run_id）；77 种类型登记在 `AllEventTypes` | 契约测试 |
| FR-07-06 | P1 | 全局事件 SSE `GET /api/events/global` 只转发 5 类全局事件（凭据连接/断开、工具目录刷新、工具配置变更、CRM 变更），data-only 帧 | SSE 测试 |
| FR-07-07 | P1 | Plan/Task 文件型任务清单：`tasks.json`；工具 `task_create/update/list/get`；跨重载存活；提醒源与事件 `task_*` | 存储与提醒测试 |
| FR-07-08 | P1 | 事件 → 消费路径：SSE、`QueenOrchestrator`（`SUBAGENT_REPORT`→`[WORKER_REPORT]`）、提醒源、前端、标题/反思订阅者；`SESSION_SNAPSHOT` 首帧重建忙闲状态 | 事件路由测试 |

### 3.9 FR-08 记忆与 Soul

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-08-01 | P0 | 记忆文件作用域：`memories/global/`、`memories/colonies/<c>/`、`memories/agents/queens/<id>/`、`memories/agents/<name>/`；每份 Markdown（可带 frontmatter `name/type/description/author/learned/confirmed`） | 目录与解析测试 |
| FR-08-02 | P0 | 硬限制：每作用域≤200 文件、单文件≤4KB；全局类别 `profile/preference/environment/feedback` | 越限拒绝测试 |
| FR-08-03 | P0 | 反思：默认每 6 个用户回合反思一次，每 4 次做长反思；上下文压缩时与会话结束也触发；反思模型有 `write_memory_file`/`delete_memory_file` 两工具；`author: owner` 文件不可覆盖/删除 | 反思运行与归属保护测试 |
| FR-08-04 | P0 | 记忆变更日志：每作用域 `log.jsonl`（时间/作者/原因/前后文本/证据）；删除可恢复，Memory 页可查历史与恢复 | 历史/恢复路由测试 |
| FR-08-05 | P0 | 记忆到达 Queen 三模式：`index`（默认，增量文件名+一行描述）、`wait`（每消息模型挑选，≤10s）、`background`（并行挑选）；`memory_recall` 配置热生效 | 提醒源测试 |
| FR-08-06 | P1 | 历史会话 BM25 召回：按作用域/所有者 SQLite 倒排索引，`k1=1.2,b=0.75`，≤12 查询词、≥6 段、用户/助手各 500 字符、CJK 双字切分、排除当前会话、3s 超时降级 | 召回测试；索引布局 |
| FR-08-07 | P1 | 可选时间线（`memory_timeline` flag）：按 12,000 字符批次/3 条消息或 300s 写 `timeline.jsonl`；`search_timeline` 工具 | flag 开关测试 |
| FR-08-08 | P1 | `search_messages` 跨会话检索工具；记忆/时间线 HTTP 读写（`/api/memories*`） | 路由测试 |
| FR-08-09 | P1 | Soul：5 个 section（`now` 300 字、`people` 800、`threads` 600、`views` 600、`changes` 400）与默认过期规则（now 14 天）；存储 `soul.json`、`history/`、`proposals/`、`log.jsonl`、`state.json` | schema 与上限测试 |
| FR-08-10 | P1 | 每日反思：`mode=review/auto`、`hour`、`max_edits=5`、`bootstrap_edits=30`、来源筛选（渠道会话/titles/include/exclude/bootstrap_memories、字符上限）；证据约束：引文逐字校验、`evidence:2` 需两个不同来源 | 证据校验测试 |
| FR-08-11 | P2 | Soul 审阅/回滚/探针：提案逐条批准/编辑/回滚；`probes.json` 对比当前与提案后回答 | 路由与探针测试 |

### 3.10 FR-09 技能体系（Skills）

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-09-01 | P0 | 技能遵循 Agent Skills 标准：`SKILL.md` YAML frontmatter（`name` 必填、与目录一致、≤64；`description` 必填 ≤1024；可选 `license/compatibility/metadata/allowed-tools`）+ markdown 正文 + 可选 `scripts/ references/ assets/` | parser 测试；容忍未加引号冒号；name 缺省取目录名 |
| FR-09-02 | P0 | 六层发现作用域与优先级：framework 0 / preset 1 / user 2 / queen_ui 3 / colony_ui 4 / project 5；同名后扫描者胜并告警；扫描边界最大深度 4、≤2000 目录、跳过 `.git/node_modules/__pycache__` 与虚拟环境 | 发现测试 |
| FR-09-03 | P0 | 内置技能 `go:embed` 打包并在运行时物化：框架默认 12 个（browser-automation、colony-progress-tracker、context-preservation、error-recovery、image-generation、note-taking、pdf、quality-monitor、slack-notifications-setup、telegram-notifications-setup、worker-delegation、writing-hive-skills）+ 预设 8 个（chart-creation-foundations、linkedin-automation、terminal-tools-* 共 5、x-automation）；预设默认关闭 | 内置技能列表断言 |
| FR-09-04 | P0 | 用户作用域含 `~/.agents/skills`、`~/.hive/skills`、`configuration.json` 的 `external_skills` | 发现测试 |
| FR-09-05 | P0 | 项目作用域信任门禁：默认不信任；三态判定（始终可信/用户已信任/未信任）；git `origin` 检测 3s 超时；localhost 永远可信；`HIVE_TRUST_PROJECT_SKILLS=1` 可跳过；持久化 `trusted_repos.json` `{version:1,entries:[{repo_key,added_at,project_path}]}` | 信任存储与 glob 兼容测试 |
| FR-09-06 | P0 | 交互式信任确认（本次/永久/拒绝；非交互输出安全提示）；`hive skill trust` | CLI 测试 |
| FR-09-07 | P0 | 覆盖存储 schema 1：`skills_overrides.json`（`version`、`all_defaults_disabled`、`overrides{name:{enabled,provenance,trust,param_overrides,notes}}`、`deleted_ui_skills`）；优先级：墓碑删除 > 显式启停 > preset 角色默认 > 全局默认 | 覆盖优先级测试 |
| FR-09-08 | P1 | 渐进披露：目录只给 `name + description`，加载全文后标记 `is_skill_content` 且压缩时受保护；技能目录提醒源增量更新 | 提醒与压缩测试 |
| FR-09-09 | P1 | 工具门控：`allowed-tools` 预批准列表；真正硬边界仍是 Queen/Worker 允许列表与凭据 | 门控测试 |
| FR-09-10 | P1 | `write_skill(scope=colony/queen/global)`：colony/queen 直接写对应目录并同步重载；global 生成安装请求由用户批准；`skill_view`/`list_skills` 工具 | 写入→下次 spawn 可见 |
| FR-09-11 | P1 | 热重载：监听目录/文件变更；对全部 Colony 运行时与 Queen 会话重载；单点 panic 不影响其他 | 实时重载测试 |
| FR-09-12 | P1 | 技能注册表与 CLI：`hive skill list/install/remove/info/init/validate/doctor/update/search/fork/test/trust`；远程索引（`HIVE_REGISTRY_URL` 可覆盖）、缓存、断网降级、按 tier 提示信任 | CLI 对等测试 |
| FR-09-13 | P2 | HTTP 技能面：`/api/skills`、`/api/skills/reload`、`/api/skills/scopes`、`/api/skills/upload`、`/api/skills/{name}`、`/api/queen/{id}/skills*`（body/rename/reload） | 路由测试 |

### 3.11 FR-10 工具、集成、MCP 与浏览器

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-10-01 | P0 | 统一工具模型：`name/description/JSON Schema`，执行返回结构化 `ToolResult`（文本/图片/附件/错误），错误转文本不抛异常；`CONTEXT_PARAMS` 从 schema 剥离并由框架注入 | 注册表/执行器测试 |
| FR-10-02 | P0 | 内置工具组：`terminal-tools`（terminal_exec/job_start/job_logs/job_manage/pty_open/pty_run/pty_close/rg/glob/output_get）、`files-tools`（read_file/write_file/edit_file/search_files）、`chart-tools`（chart_render）、`memory-tools`（search_messages/search_timeline）、`hive_tools`（attach_file/pdf_read/web_scrape/get_current_time/get_account_info/image_generate/csv_*，可选 excel_* 与 email senders） | 内置工具清单测试 |
| FR-10-03 | P0 | 终端能力：默认 cwd 会话工作目录；超时、输出上限（256KiB/路）、溢出 `output_handle`、后台任务、POSIX PTY；路径沙箱拒绝越界/符号链接逃逸 | 沙箱与超时测试 |
| FR-10-04 | P0 | 工具分层：eager（全 schema）+ searchable（只给名字+摘要）；`search_tools` 加载后持久化到 `meta.json`；空 eager 集合=关闭分层（fail-open） | 分层不变量测试 |
| FR-10-05 | P0 | 工具类别表与默认值：file_ops/code_editing/terminal_basic/terminal_advanced/spreadsheet_advanced/browser_*/terminal_core/terminal_extended/files_core/context_core/web_core/http_core/research/context_awareness/charts/media/email_senders；Queen 默认 eager=file_ops+terminal_basic+context_awareness+browser_core；Worker 默认 keep-set=browser_core+terminal_core+files_core+context_core+web_core；可由 `queen_tools`/`worker_tools.always_enabled_categories` 覆盖 | 类别表测试 |
| FR-10-06 | P0 | MCP 注册表与传输：stdio/http/sse/unix；`hive mcp install/add/mode/run/remove/enable/disable/list/info/config/search/health/init/update`；注册表位于 `~/.hive/mcp_registry/`（installed.json/config.json/cache/） | CLI 与注册表测试 |
| FR-10-07 | P0 | MCP 两种模式：工具模式（默认，工具进入模型列表）与 CLI 模式（`--as-cli`，工具不进列表，经 `mcp2cli` 映射为命令由终端调用）；`hive mcp mode <name> cli` / `tools` | 模式切换测试 |
| FR-10-08 | P1 | MCP 连接池：按 server 名池化子进程、refcount、transition latch、健康检查、重连、清理；工具命名空间 `mcp__<server>__<tool>`；重名 first-wins；`max_tools` 限制用户 server；OAuth 刷新后重启 server | 连接池测试 |
| FR-10-09 | P0 | 浏览器桥组成：Chrome 扩展（1.7.4，随仓库分发）+ `browserbridge` 常驻进程 + `hive-browser` CLI + 工具；`hive serve` 自动拉起并守护 bridge | 真实 Chrome e2e |
| FR-10-10 | P0 | `browserbridge`：WS `127.0.0.1:14829/bridge`（RFC6455，20s ping/20s 超时、多 profile 注册表、同名顶替 4002、app 心跳 5s/12s）、HTTP `127.0.0.1:14830`、control RPC `14831`、零外部依赖 | 假扩展协议测试；真实 Chrome 验证 |
| FR-10-11 | P1 | 上游 22 个 active MCP 浏览器工具全部实现（lifecycle 3、tabs 4、nav 2、inspection 5、interact 2、advanced 5、script 1）；`browser_interact` 13 action；`browser_select`；11 个 legacy 工具明确未注册/不作为回退 | PARITY.md 逐行核对 |
| FR-10-12 | P1 | 浏览器上下文/标签组：每 Worker 独立 tab group、共享或指定 Chrome Profile；`create_context/register_context/destroy_context/list_contexts`、adopt/release、健康阻塞、telemetry JSONL、社媒限速钩子 | 上下文注册表测试 |
| FR-10-13 | P1 | `hive-browser` CLI 27 条路径：setup/status/stop/open/navigate/reload/interact/select/upload/screenshot/evaluate/script/tab/page/dialog/help；全部支持 `--json`；坐标用视口比例 0..1 | CLI 对等测试 |
| FR-10-14 | P1 | 浏览器行为约束（技能强制）：禁止自启/杀 Chrome、Bridge、gcu、Hive desktop；恢复顺序等待重试→关自己标签页→报告失败→升级 | 技能正文与审查 |
| FR-10-15 | P0 | 集成工具集：103 模块 / 863 action（102 integrations + senders），23 个安装器；默认会话目录加载集成工具；senders 受 `email_senders`/`HIVE_EMAIL_SENDERS` 开关默认关闭 | 安装器去重测试；目录计数 |
| FR-10-16 | P1 | 有意排除：`csv_sql`/`excel_sql`（DuckDB 依赖）显式返回未知 action，不做 stub | 断言 `ErrUnknownAction` |
| FR-10-17 | P1 | 原语 HTTP 工具家族：`http_request`/`http_download`/`http_upload`；会话级 transport + cookie jar（无包级状态）；`ClearCookies`/`RejectedCookies`；`netguard` 出站策略（私网/回环/metadata 拦截，校验地址即拨号地址防 DNS rebinding） | netguard/nativehttp 测试 |
| FR-10-18 | P2 | 代码智能工具：`ast_grep` 只读结构化搜索、`ast_analyze` 仓库分析、`lsp` 客户端（内置目录 7 个代表 server + 自定义配置） | 工具测试 |
| FR-10-19 | P2 | 社媒限速器：SQLite 持久化账本；四层限额解析（env/配置/默认）；平台动作默认表（linkedin/x 等）；停用判定 | ratelimit 测试 |
| FR-10-20 | P2 | MCP Apps 宿主：协商 `io.modelcontextprotocol/ui` 扩展、解析 `_meta.ui`（嵌套与扁平）、`ui://` 资源读取与 MIME 门禁/缓存、双 iframe 沙箱 + CSP 注入、postMessage JSON-RPC 桥（initialize/tool-input/tool-result/tools/call/resources/read/open-link/message/update-model-context/request-display-mode/size-changed/teardown/ping/notifications/message）、View RPC 审计 | 规范检查器/单测/前端组件测试 |

### 3.12 FR-11 模型、LLM 与凭据

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-11-01 | P0 | Provider 抽象：`Completer.AComplete` 与 `StreamCompleter.ACompleteStream`；统一流事件；非流式/流式返回一致 `Completion`；流式不支持或中断回退非流式 | 接口测试 |
| FR-11-02 | P0 | 真实 HTTP 传输：OpenAI-compatible `POST {api_base}/chat/completions`（缺 `/v1` 自动补、Bearer）；Anthropic Messages `POST {api_base}/v1/messages`（`x-api-key`、`anthropic-version: 2023-06-01`）；按模型族选协议 | 假上游测试 |
| FR-11-03 | P0 | 模型目录：12 provider（Anthropic/OpenAI/Gemini/Groq/Cerebras/MiniMax/Mistral/Together/DeepSeek/Kimi/Hive/OpenRouter）、8 预设（claude_code/zai_code/codex/minimax_code/kimi_code/hive_llm/antigravity/ollama_local）；每模型带 `max_tokens/max_context_tokens/supports_vision/pricing_usd_per_mtok` | 目录与能力测试 |
| FR-11-04 | P0 | 模型槽位与解析：`llm`（主）、`worker_llm`、`queen_llm.<queen_id>`、`vision_fallback`、`judge`、`memory_reflection.model`、`soul.queens.<id>.model`；Queen 解析顺序 `queen_llm[id] → llm → 目录默认`；Worker 用 `worker_llm` 否则继承 Queen | 槽位解析测试 |
| FR-11-05 | P1 | Provider 纯逻辑层：模型/端点分类、cache_control 前缀白名单与静态/动态分块、历史缓存断点、Retry-After 解析、指数退避+抖动、backpressure 地板、缓存 token 提取、成本优先级（usage.cost→hidden response_cost→目录定价）、截断 JSON 修复、工具格式转换、日志摘要、`parallel_tool_calls` 锁存、OpenRouter tool-compat 消息、`ExtraLLMKWargs`、非流式 max_tokens 预算、429 与空响应重试（上限 10/3） | 单测矩阵 |
| FR-11-06 | P1 | Key 池：多 key 轮询；429 冷却（默认 60s）；全冷却选最早恢复；线程安全 | 并发测试 |
| FR-11-07 | P1 | OpenAI 兼容端点：`model_endpoints.<name>.api_base`（内置 magpie `127.0.0.1:3425/v1`）；端点 key 存凭据库（`endpoint_<name>`）不写配置文件；无 key 本地端点不误发环境 key；`GET {api_base}/models` 实时拉取带 60s 缓存 | 端点测试 |
| FR-11-08 | P1 | 订阅支持：Claude Code（`~/.claude/.credentials.json` + macOS Keychain）、Codex（`~/.codex/auth.json`）、Antigravity 订阅（accounts 文件 V1–V4 / IDE SQLite 载入、OAuth refresh）；文档声明订阅合规风险 | Provider 测试；无真实凭据时限界声明 |
| FR-11-09 | P0 | 凭据数据模型：`CredentialObject{id,credential_type,keys{value(secret),expires_at},provider_id,alias,identity,auto_refresh}`；类型 `api_key/oauth2/basic_auth/bearer_token/custom` | 模型测试 |
| FR-11-10 | P0 | 加密存储默认 `EncryptedFileStorage`：每凭据一个 `.enc`（Fernet 兼容：AES-128-CBC+HMAC，跨语言双向可读）；密钥来自 `HIVE_CREDENTIAL_KEY`（缺失生成临时 key 并告警）；`index.json` 未加密只存元数据；其他实现 EnvVar/InMemory/Composite；原子写 | 交叉测试（Python↔Go 互读） |
| FR-11-11 | P0 | 解析与刷新：alias 选择、加密存储查找、`refresh_if_needed`、OAuth 过期自动刷新（提前 5 分钟）、刷新失败抛 `CredentialExpiredError` 而非返回坏 token | 刷新测试 |
| FR-11-12 | P0 | 凭据工具 `credentials`：`help/collect/attach/detach`；任何 action 不返回 secret；`collect` 只传字段规格+correlation id，前端 `POST /api/sessions/{id}/credential-form` 直接写存储并恢复停泊 turn；`browse/inspect/reveal` 退役到 `hive-cred` | e2e：表单提交恢复 turn |
| FR-11-13 | P0 | `hive-cred token/browse/inspect`：按需取新鲜值（触发刷新）、`--json`；secret 不在 stdout 以外的文件/日志落盘 | CLI 测试 |
| FR-11-14 | P1 | 预检：启动与 spawn 前检查凭据；缺失发 `credential_required` 事件并弹表单；批量 spawn 一次预检；失败 Worker 工具过滤 | 预检测试 |
| FR-11-15 | P1 | 账号与多租户：`account=<alias>` 选择；Worker Profile `integrations:{provider:alias}` 绑定；显式参数优先；`strict-account` 模式（多账号未指定返回 `account_selection_required`） | 账号选择测试 |
| FR-11-16 | P1 | 凭据 HTTP 面：CRUD、`/specs`、`/oauth-status`、`/check-agent`、`/resync`、`/validate-key`、`/local`、`/credentials/{id}`；GET 只返回元数据；解密失败单条 409 `recoverable=true`、列表放 `unreadable_credentials` | 路由测试与实测证据 |

### 3.13 FR-12 自治：触发器与 Sentinel

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-12-01 | P0 | Trigger 模型：`{id,trigger_type(timer/webhook),trigger_config,description,task,enabled,last_fired_at,next_due_at}`；每会话 `triggers.json` | 存储测试 |
| FR-12-02 | P0 | Timer：cron / interval 校验与 next-due；活动触发器重启恢复（`PersistActiveTriggers`）；fire 注入 `forced:true` 并记火统计 | 路由与重启恢复测试 |
| FR-12-03 | P1 | Webhook：嵌入式服务精确路径、HMAC-SHA256、JSON-or-raw 载荷、`webhook_received` 事件；按 stream 订阅 | webhook 测试 |
| FR-12-04 | P1 | Triggers 生命周期六路由：创建（slug 归一与冲突后缀、失败回滚、`trigger_activated`）、PATCH（合并、重挂、`trigger_updated`）、run、activate、deactivate、`colony/resolve_missed`（`invalid_decision:`） | 路由测试 |
| FR-12-05 | P1 | Sentinel 分类器：Queen 停泊且目标未完成时三选一（继续/完成/升级）；硬阻塞先于分类器；节奏 `classify_after_seconds=300`、`max_nudges_before_escalate=5`、`escalate_when_ui_attached=false`；只在 Colony opt-in | Sentinel 单测与状态事件 |
| FR-12-06 | P1 | 升级渠道：Hive Inbox（`HIVE_CLOUD_BASE`+JWT）、Telegram Bot、Slack Socket Mode；四种报告；token 不可伪造（HMAC/常量时间比较）；回复回注 Queen | 单测（注入 HTTP）；真实凭据投递标记未验证 |
| FR-12-07 | P1 | `sentinel_setup` 模型工具：help/status/store_token/detect_chat/configure/test；凭据写加密 store 并桥接 env、发 `tool_catalog_refreshed` | 工具契约逐字测试 |
| FR-12-08 | P2 | Sentinel 状态持久化与日志：`notifications.json`、`escalations/*.json`、`HIVE_SENTINEL_LOG=1` 写 `logs/sentinel.log` | 持久化测试 |

### 3.14 FR-13 渠道、Queen Mail、外部 Agent（Claude Code / ACP / 群聊）

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-13-01 | P1 | Channel 插件宿主：配置 `channels.<name>`（`enabled`/`entry_point`/`interpreter`/`python_path`/`command`/`args`/`cwd`/`env`/其他原样进 hello config）；`command` 与 `entry_point` 互斥；启用但配置非法/无入口报告 failed 而非静默丢弃 | 发现与启动测试 |
| FR-13-02 | P1 | 渠道协议 `hive-channel/1`：stdio 行分隔 JSON；启动/停止 30s、握手 10s、单调用 60s；`SessionBackend` 契约 = open_session/send/subscribe/unsubscribe/set_title/judge；输出 5 类 `message/question/error/files/idle`；按序单 goroutine 投递（至多一次） | 协议测试与假插件 |
| FR-13-03 | P1 | Python 渠道桥：二进制内嵌 `bridge.py` 写到私有临时目录；`importlib.metadata` 发现 `hive.channels` entry point、30s start/stop、stdout 重定向 stderr | python 桥测试 |
| FR-13-04 | P1 | 渠道会话映射：每个聊天（群/私聊）映射一个 Queen session；`SESSION_FORKED` 后跟随新 session；Dashboard 可见不抢占；状态目录 `$HIVE_HOME/channels/<name>` | 会话测试 |
| FR-13-05 | P2 | `wxbot_channel`：微信 iLink bot 渠道（Python 独立工程），经 stdio 插件桥接；`login`（QR PNG/HTML/URL、`--json` 不泄 token）、凭证文件与 channel `cred_path` 一致 | 协议测试与独立运行说明 |
| FR-13-06 | P1 | Turn Context 插件：`turn_context.<name>.enabled`；每条回答用户消息的回合前调用；返回文本包 `<system-reminder>` 放用户消息前；5s 超时或异常跳过不阻塞 | turn context 测试 |
| FR-13-07 | P1 | Queen Mail：配置 `queen_mail{enabled,queens,daily_limit=100,max_depth=8,max_parallel_turns=2,claude_code}`；`list_queens`/`message_queen(to,text)`；每个写信人在收信 Queen 处固定会话；`[Name(queen_id)]: ...` 格式；回复沿原路返回；`queens/mail.jsonl` 记录 id/time/kind/from/to/session/caused_by/depth/chars/dropped | 双 Queen 真实 e2e（depth 4） |
| FR-13-08 | P1 | Queen Mail 护栏：用户消息/定时器/Worker 报告重置链深度；两 Queen 互信 ≤ `max_depth`；每日限额（回复不计）；`max_parallel_turns` | 限额测试 |
| FR-13-09 | P1 | Queen Mail 分组（Go 扩展）：`groups:{name:[queen ids]}`、`group_limit_mode=per_send` / `per_recipient`；`to="group:<name>"` 每成员独立信件/hop id；回复全组同机制；过滤 participant、跳过自己、空组不投递；尽力投递+入队重试 | 分组测试；台账登记 go_extension |
| FR-13-10 | P1 | Claude Code Queen：`queen_mail.claude_code.<id>{name,api_key,permission_mode,...}`；对固定会话以 `claude -p --output-format json` 跑 turn；合并同通信者来信；每轮注入 `hive` MCP server（list_queens/message_queen）；仅继承必要 env；Dashboard 只读虚线卡片；进程树超时清理 | 真实 `claude -p` 验证；安全隔离测试 |
| FR-13-11 | P2 | ACP client（Go 扩展，非 parity 声明）：独立 `internal/acp`（不导入 server/cli/tools）；ACP v1 over stdio 换行分隔 JSON-RPC；版本与能力诚实协商；内置 agent 注册表 + 仅 argv 启动（模型不能给任意可执行/argv/env）；权限策略与 workspace-root 策略；多轮会话/排队/取消/工具与计划事件；不捆绑 Node；`acp_*` 工具族选配 | 假 agent 协议测试；导入边界测试；至少一个真实 adapter e2e |
| FR-13-12 | P2 | Agent Queens 只读面：`GET /api/agent-queens`、`GET /api/agent-queens/{kind}/{queen_id}/conversations/{conversation_id}`（Claude Code / ACP 等外部 queen 的会话展示） | 路由测试 |
| FR-13-13 | P3 | 群聊（Group Chat，设计已定稿未实施）：以 Queen DM session 为基础；建群不创建 session，首条消息为每个成员绑定 `channel="group_chat"` 线程 session；成员=1 人类+N Queen；无 @ 扇出全部，`@name` 定向；同一条群消息群记录只存一份；不修改既有 DM/Colony | 设计验收 AC1–AC6（实施后） |

### 3.15 FR-14 HTTP API、SSE、全局数据与导入导出

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-14-01 | P0 | 传输边界：`internal/server` 只含路由/校验/事件镜像，不含 Agent 决策；错误统一 `{error:...}`；未知 session 404、坏 JSON 400、状态冲突 409、未配置 LLM 503 | 路由测试 |
| FR-14-02 | P0 | 路由面（契约快照 181 路径/226 操作）：会话 47、queen 25、colonies 18、config 12、credentials 9、crm 9、global 7、mcp 7、browser 6、memories 5、skills 5、models 4、sentinel 4、colony 3、agents 2、claude-code-queens 2、health 2、maintenance 2、messages 2、prompts 2、queen-mail 2、其余单条（/、channels、discover、events、runtime-logs、startup-status） | 路由契约测试与 API 双跑 |
| FR-14-03 | P0 | SSE 契约：会话事件帧 `event: <EventType>` + `data: <AgentEvent JSON>`，订阅先发 `session_snapshot`，空闲 `: keepalive`；全局事件 data-only 白名单 5 类；轮询式 SSE（live sessions / workers stream / browser status stream）仅变化才推 | SSE 契约测试 |
| FR-14-04 | P1 | 队列满背压：会话 SSE 非阻塞丢帧由 snapshot+重连恢复；全局事件队列满断开让客户端重连 | 背压测试 |
| FR-14-05 | P1 | 会话子域路由：创建/列表/历史/详情/删除/stats/triggers/snapshot/live_tools/events/history/fork/compact-and-fork/colony/spawned/queen-context/record-message/presence/cancel-queen/attachments/report-bundle/reveal/title/workers/stream/stop/stop-all/reap-timeline/conversation | 逐条契约 |
| FR-14-06 | P1 | 配置与模型路由：`/api/config/{models,sentinel,features,memory,llm-sections,llm,provider-library,rate-limits,profile,external-skills}` 与 `/api/models/{overview,endpoints/{name},slots/{slot}}`；严格 JSON 解析、尾随垃圾读空、订阅陈旧键清理 | 路由与热切换测试 |
| FR-14-07 | P1 | MCP 与技能路由：`/api/mcp/*`（servers CRUD/enable/disable/health/mode/reload）、`/api/skills*` | 路由测试 |
| FR-14-08 | P1 | 全局数据与 CRM Grid：`/api/global/data/*`、`/api/global/crm/status`、`/api/crm/grid/*`、`/api/crm/claim` / `/api/crm/release`；无云端时按本地/未配置降级 | 纯逻辑与路由测试 |
| FR-14-09 | P1 | Colony 导入：`init`→分块上传→`finalize`→`status`→`delete`；支持 tar/tar.gz/tar.bz2/tar.xz 与 desktop 多根归档；安全解包；落盘后重绑 Tracker 路径 | 安全测试 |
| FR-14-10 | P1 | 诊断与运维路由：`/api/health`、`/api/health/resources`、`/api/startup-status`、`/api/runtime-logs`、`/api/maintenance/janitor/{run,report}`、`/api/events/global` | 路由测试 |
| FR-14-11 | P2 | 启动状态与资源采样：健康资源阈值 `HIVE_RESOURCE_*`、历史长度、执行器状态（max/active/queued） | 采样测试 |
| FR-14-12 | P2 | 本地绑定安全：默认无认证依赖绑定 `127.0.0.1`；`HIVE_DESKTOP_TOKEN` 仅保护 HTTP；`/api` 点段 307 防护；请求体限流 | 安全测试 |

### 3.16 FR-15 前端 Dashboard

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-15-01 | P0 | 路由：`/`(Home/Hive Map)、`/queen/:id`(DM)、`/queen/:id/profile`、`/colony/:id`(聊天+Data/Plan/Automations/Workers)、`/claude-code/:id`、`/agent-queens/:kind/:id`、`/org-chart`、`/models`、`/skills-library`(含 MCP Tools tab)、`/prompt-library`、`/memory-library`、`/credentials`、`*`(NotFound)；`/tool-library` 重定向 skills MCP tab；`/queen-routing` 重定向 `/` | 路由测试 |
| FR-15-02 | P0 | 技术栈：React 18 + TypeScript 5.6 + Vite 6 + Tailwind 4 + react-router 7 + ECharts 5 + Mermaid 11 + Shiki 4 + react-markdown；vitest + Testing Library | 构建与测试通过 |
| FR-15-03 | P0 | 关键交互：ChatPanel（流式文本/推理、工具气泡、附件、问题卡片、Worker 并行气泡、模型错误卡、支付要求）；ColonyPanel（Data 表格/Plan/Automations/Workers）；HiveMap/OrgChart；MultiQuestionWidget；ModelPicker/ProviderManager；Soul/Tools 区；RuntimeLogsDrawer；BrowserStatusBadge | 组件测试；真实浏览器 e2e |
| FR-15-04 | P1 | 实时更新：会话 SSE、全局事件、live sessions、worker stream、browser status；断线重连与 snapshot 恢复 | 前端测试 |
| FR-15-05 | P1 | 页面懒加载：除 AppLayout 与 Home 外按路由 code split；ColonyChat 以 route param 作 key 防跨 colony 状态串 | 测试与代码约束 |
| FR-15-06 | P1 | 移动端适配与 Colony 聊天常显（窄屏布局） | 移动视口测试 |
| FR-15-07 | P2 | 国际化：i18n/zh 资源；Markdown/代码高亮；MCP Apps 沙箱 iframe 组件（双 iframe 代理、CSP） | 测试 |
| FR-15-08 | P1 | 构建与嵌入：`npm run build` → `dist/`；`make embed-ui` / `-tags embed_ui` 嵌入单二进制；无嵌入时回退磁盘前端产物 | 发布包 `/` 与 assets 200 |

### 3.17 FR-16 CLI

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-16-01 | P0 | `hive` 根：`serve/open/queen/colony/session/chat/skill/debugger/mcp/janitor`；argparse 兼容帮助版面（COLUMNS/终端宽度/80，标签列对齐） | help 对等 74/74 路径（`hive` 47 + `hive-browser` 27） |
| FR-16-02 | P0 | `queen list/show/sessions`；`colony list/info/delete`；`session list/stop`；`chat <session_id> <message> [--server URL]` | CLI 测试 |
| FR-16-03 | P1 | `debugger`：本地浏览 `~/.hive/llm_logs`、`--session/--port/--logs-dir/--limit-files/--output/--no-open/--include-tests` | 快照/服务测试 |
| FR-16-04 | P1 | `mcp` 14 子命令（install/add/mode/run/remove/enable/disable/list/info/config/search/health/init/update）；整段参数透传 | CLI 测试 |
| FR-16-05 | P1 | `janitor run/status`（默认 dry-run，`--execute` 才执行）；保留策略三档 | CLI 与库层测试 |
| FR-16-06 | P1 | `hive-browser` 27 路径 + `--json`；legacy 动词从 help 隐藏但仍解析执行 | CLI 对等测试 |
| FR-16-07 | P1 | 隐藏扩展规则：Go-only 命令/flag 不出现在公开 help，但解析/执行路径可用并登记 | cli-surface.json 契约 |
| FR-16-08 | P2 | 错误信封与退出码：usage 错误与上游逐字节（stdout/stderr/exit） | 134 例双跑（126 例全同；8 例差异登记） |

### 3.18 FR-17 云中继与私有化部署（go-hive-cloud）

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-17-01 | P0 | 独立 Go module（`github.com/shark2202/go_hive/go-hive-cloud`，无 cgo），`hive-cloud serve/token/version/help` | 构建与 CLI |
| FR-17-02 | P0 | 认证：自签 HS256 JWT + streamToken；streamToken 双钥轮换窗口（`--stream-secret-previous`）；`/user/refresh-stream-token-from-stream` | 认证测试与轮换边界 |
| FR-17-03 | P0 | Global-DB 端点 `/v1/global-db/*`（8 个）；每 team SQLite；语句门禁 + SQLite 方言翻译层；变更/审计 | L1 契约回放 + 真客户端 L2 |
| FR-17-04 | P0 | Inbox：`/v1/inbox/{messages,resolve,runtime/stream}`（SSE `event: reply`）、`POST /internal/inbox/reply`；Sentinel escalation→回复注入闭环 | L2 真客户端冒烟 |
| FR-17-05 | P1 | Gateway 可用性 `/v1/gateway/availability`；`POST /v1/messages` Anthropic Messages 透传（非流式+SSE 逐事件 flush、上游 4xx/5xx 原样、超时取消、显式 base URL/凭据/鉴权）；`POST /v1/images/generations` JSON 契约透传 | L2 e2e |
| FR-17-06 | P1 | CRM grid：7 个证据充分端点（query/group-counts/get/create/patch/delete/stage）基于每 team SQLite 行页+参数化过滤/搜索/排序/分页；schema/claim/release 保持 planned 不注册 | 26/26 冒烟 |
| FR-17-07 | P1 | 部署件：systemd/launchd、docker compose、备份/恢复/校验/升级脚本；演练备份→删除→恢复→健康检查→升级回滚 | 19/19 证据 |
| FR-17-08 | P1 | 契约自检：`contracts/cloud-surface.json` 强制路由集合=implemented 集合、observed 全覆盖、SSE 事件一致、WS 显式 | `gen_cloud_surface.py --check` |
| FR-17-09 | P2 | 客户端兼容：`HIVE_CLOUD_BASE` 指向自建后，globaldb tracker、inbox escalation、streamToken 刷新、Anthropic LLM 客户端可真实跑通 | 证据 JSON |
| FR-17-10 | P3 | 不提供闭源 Inbox UI；模型路由/计费/配额/真实图片后端不实现，状态标注 unknown | 明示非目标 |

### 3.19 FR-18 运维、可观测与保留策略

| ID | 优先级 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| FR-18-01 | P0 | 进程日志：`$HIVE_HOME/logs/hive-server.log` 轮转（20MiB×3）；`HIVE_NO_FILE_LOG` 非空即关闭（含 `=0`） | logging 测试 |
| FR-18-02 | P0 | 运行日志三级：L1 `summary.json`、L2 `details.jsonl`、L3 `tool_logs.jsonl`；LLM debug `~/.hive/llm_logs` | 字段逐字测试 |
| FR-18-03 | P0 | 事件审计：`events.jsonl` 落盘、`HIVE_DEBUG_EVENTS` 全局事件日志、诊断报告包凭据脱敏 | 测试 |
| FR-18-04 | P1 | Janitor 三档：tier-1 过期日志、tier-2 完成 Worker 深清理、tier-3 Queen 卫生与存档、安全上下文、server marker、`.janitor.lock`；`retention` 配置 | 42 测试（库层）+ CLI 测试 |
| FR-18-05 | P1 | 资源与健康：`/api/health`、`/api/health/resources`（无 cgo 的 darwin/linux 内存探测）、`runtimehealth` 网络错误分类与降级原因（240 字符截断） | 平台单测 |
| FR-18-06 | P1 | 崩溃与升级可恢复：迁移链幂等、损坏文件跳过/重建策略、可回滚 | 重启恢复矩阵测试 |
| FR-18-07 | P2 | 遥测快照与文档生成物：architecture graph/ontology、consistency matrix、invariants、coverage registry 可机检 | `--check` 门禁 |

### 3.20 非功能需求（NFR）

| ID | 类别 | 需求 | 验收标准 |
| --- | --- | --- | --- |
| NFR-01 | 可移植性 | 纯 Go、无 cgo；六平台交叉编译；离线构建 | `CGO_ENABLED=0 GOPROXY=off … go build ./...`；`make cross` |
| NFR-02 | 兼容性 | 数据目录、JSON 字段、SQLite schema、凭据 `.enc`、SSE 帧、tool 定义、CLI help 与上游可观察一致；任何差异必须登记 | 不变量注册表 + 双跑/契约 diff |
| NFR-03 | 可靠性 | 磁盘是恢复唯一真相；原子写（临时文件+rename）；崩溃/重启后可由 parts+cursor 重建；用户 Stop 不被自动复活 | 故障注入与重启测试 |
| NFR-04 | 安全性 | 凭据加密且只写不读；路径穿越/符号链接逃逸拒绝；出站私网拦截与 DNS rebinding 防护；Tracker SQL 护栏；技能信任门禁；最小权限启动外部进程 | 安全测试与审查报告 |
| NFR-05 | 隐私 | 会话报告包仅脱敏凭据，保留调试所需正文；secret 不进日志/聊天正文/配置 | 脱敏测试；扫描 |
| NFR-06 | 性能 | 默认本地服务可交互：流式增量响应；历史读取 1MB 反向 tail/20s 超时；Tracker 快照 50ms 查询预算；模型列表 60s 缓存；召回 3s 超时；memory recall warm p50 参考 12.7ms | 基准与超时测试（`BENCHMARKS.md`） |
| NFR-07 | 可扩展性 | 工具（内置/MCP/浏览器）、渠道、Turn Context、模型槽位、Queen 档案、技能、Playbook 均为可插拔；新增依赖需批准 | 契约与扩展测试 |
| NFR-08 | 可观测性 | 事件总线、运行日志三级、LLM 调试日志、health/resources、runtime-logs、诊断包 | 路由与日志测试 |
| NFR-09 | 可测试性 | 每个 `TestXxx` 带 `// Parity:` 或 `// Parity-exempt:`；e2e 用 `-tags e2e`；假上游可脚本化；质量门禁可作为 `go test` 运行 | `make ci` 退出码 0 |
| NFR-10 | 可维护性 | 分层依赖方向由 `internal/quality` 强制（server/tools/agentloop/memory 不得反向导入调用方）；架构图与包边界可机检；死代码/注释棘轮 | `make arch-check`、deadcode-check |
| NFR-11 | 可用性 | 首启可完成：`hive serve` 后 Dashboard 可用；无 key 时会话仍可创建，chat 明确 503 不伪造成功；错误可读 | 冷启动冒烟 |
| NFR-12 | 合规/许可 | Apache-2.0 LICENSE + NOTICE + THIRD_PARTY_NOTICES 随归档分发 | 许可清单检查 |
| NFR-13 | 资源上限 | 所有循环/流/工具/并发/输出必须有界（见 §9.13 限制表） | 配置与代码常量一致性测试 |
| NFR-14 | 国际化 | 文档与 UI 支持中文；错误文案/提示词在需要一致处逐字（`[WORKER_REPORT]`、`[PLAYBOOK_COMPLETE]`、`<system-reminder>` 包装等） | 契约测试 |

### 3.21 跨切面设计约束（必须遵守）

1. **一个需求只有一个 Queen 会话**；建群后原 session 被锁定，必须 compact-and-fork 才能继续。
2. **一个 Colony 只有一个 `ColonyBinding{name,dir,tracker_db}`**；无 binding 的 Tracker 工具拒绝执行，绝不猜路径。
3. **Tracker 是事实，Plan 是意图**；不能互相替代。
4. **Worker 不直接面对用户**；只能 `report_to_parent` 或 `escalate` 给 Queen。
5. **磁盘是恢复的唯一真相**；内存状态必须可由 parts + cursor 重建。
6. **工具调用必须有界**：每回合软/硬预算、生命周期预算、单调用超时、内容大小上限、并行只读上限。
7. **提醒是建议，不是指令**：统一包 `<system-reminder>` 并带“仅相关时行动、不要向用户提及”的页脚。
8. **存在不可信输入边界**：技能来自仓库、MCP 来自第三方、渠道消息来自外部、网页内容可能含提示注入——所有入口做最小权限与显式配置。
9. **任何可观察差异必须登记**：`Parity-exempt` / `go_extension` / 不变量注册表，不允许静默差异。

---

## 4. 关键用户旅程（验收叙事）

### 4.1 首次使用：从零到第一个结果

1. 运行 `hive serve --open`（默认 `127.0.0.1:8787`），Dashboard 加载，`/api/health` 200。
2. 在 Models/Credentials 配置 `llm`（或设 `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`），选择模型槽位。
3. 在 Home 选择一位 Queen（默认已激活 6 位），进入 DM 发起需求；Queen 流式回答并可调用工具/技能。
4. Queen 认为需要长期并行时调用 `suggest_colony`；**用户确认**后建群：原会话锁定，产生 Colony 目录、Tracker、worker 模板。
5. Queen 调 `run_worker` 派 N 个 Worker；Worker 并发执行，每份结果以 `[WORKER_REPORT]` 回合回到 Queen 会话；Tracker 行可查。
6. Queen 验收/汇总；用户可打包报告（`report-bundle`）或让 Queen `write_skill` / `run_playbook` 沉淀复现。

### 4.2 无人值守：触发与升级

1. 用户在 Colony 配置 Trigger（cron/interval 或 Webhook），持久化 `triggers.json`。
2. 服务存活期间到点触发 `inject_trigger`，Queen 被唤醒执行任务。
3. Queen 停泊且目标未完成时，Sentinel 在 300s 后分类：继续 nudge（≤5 次）或升级。
4. 升级写 `escalations/` 并通过 Inbox/Telegram/Slack 通知；用户回复经 Webhook/轮询回注 Queen 会话。

### 4.3 本地开发者：CLI + 浏览器 + MCP

1. `hive mcp add --name comfy --transport stdio --as-cli -- …` 把大工具集映射为命令行；或 `hive mcp install` 工具模式。
2. `hive serve` 自动拉起 `browserbridge`；Agent 通过 `browser_setup` / `hive-browser` 操作用户已登录 Chrome（每 Worker 独立标签组）。
3. `hive chat <session> "…"` 从终端发消息；`hive session list/stop` 管理；`hive debugger` 浏览 LLM 调试日志。

### 4.4 平台运维：私有化与备份

1. 部署 `hive-cloud serve`（systemd/launchd/docker compose），`HIVE_CLOUD_BASE` 指向自建；签发 JWT/streamToken。
2. 客户端 globaldb tracker、Sentinel Inbox、streamToken 刷新、Anthropic Messages 代理均连通自建。
3. 定期备份 `$HIVE_HOME` 与 cloud 数据目录；演练恢复与升级回滚；`hive janitor` 清理过期日志/Worker/会话。


---

## 5. 系统设计：架构总览

### 5.1 八层职责视图（产品语义层）

从执行到边界，依赖方向自上而下：

```
┌──────────────────────────────────────────────────────────────┐
│ 8. 能力与边界   Tools / MCP · Credentials · Budgets · Models  │
├──────────────────────────────────────────────────────────────┤
│ 7. 沉淀         Memory · Soul                                 │
├──────────────────────────────────────────────────────────────┤
│ 6. 自治         Trigger · Sentinel                            │
├──────────────────────────────────────────────────────────────┤
│ 5. 方法         Skill · Playbook                              │
├──────────────────────────────────────────────────────────────┤
│ 4. 信号         Event Bus · Reminder Hub                      │
├──────────────────────────────────────────────────────────────┤
│ 3. 状态         Plan（意图）· Tracker（事实）                  │
├──────────────────────────────────────────────────────────────┤
│ 2. 组织         Colony · Queen · Worker                       │
├──────────────────────────────────────────────────────────────┤
│ 1. 执行         AgentLoop（唯一原语）                          │
└──────────────────────────────────────────────────────────────┘
```

| 层 | 原语 | 回答的问题 |
| --- | --- | --- |
| 1 执行 | AgentLoop | 一个 Agent 如何走一步？ |
| 2 组织 | Colony / Queen / Worker | 谁负责什么、谁跟谁说话？ |
| 3 状态 | Plan / Tracker | 想做什么？实际做完什么？ |
| 4 信号 | EventBus / ReminderHub | 刚发生了什么？现在该注意什么？ |
| 5 方法 | Skill / Playbook | 怎么做？如何批量做？ |
| 6 自治 | Trigger / Sentinel | 何时醒？何时找人？ |
| 7 沉淀 | Memory / Soul | 学到了什么？成了谁？ |
| 8 边界 | Tools / MCP / Credentials / Budgets / Models | 能做什么、不能做什么？ |

### 5.2 代码依赖分层（`architecture/model.yaml`）

Go 实现把依赖方向编码为 8 个 layer（`entry → harness/assembly → transport → orchestration → runtime → capability → foundation`）：

| Layer | 名称 | 职责 |
| --- | --- | --- |
| entry | 入口层 | `cmd/hive`、`cmd/hive-cred`、`cmd/hive-browser`、`cmd/hive-longmemeval`；只做 argv 解析与退出码转换 |
| harness | 测试与评测装置 | e2e 确定性假上游、契约对照工具、发布脚本测试；不随发布物交付 |
| assembly | 装配层 | `internal/cli`、`internal/host`、`internal/hivehome`、`internal/hiveconf`：读配置、构造 home/工具注册表/MCP runtime/会话与 colony 运行时 |
| transport | 传输层 | `internal/server` 及子包：路由、会话查找、校验、事件镜像；不含 Agent 决策 |
| orchestration | 编排层 | `internal/colony`、`internal/queen`、`internal/queenmail`、`internal/claudecode`、`internal/acp`、`internal/tasks`、`internal/sentinel`、`internal/triggers`、`internal/host` |
| runtime | 执行原语层 | `internal/agentloop`（唯一执行原语）、`internal/playbook` |
| capability | 能力层 | `internal/tools`（含 `builtin`/`integrations`/`integrationkit`）、`internal/llm`、`internal/llmjudge`、`internal/memory`、`internal/skills`、`internal/soul`、`internal/credentials`、`internal/senders`、`internal/charts`、`internal/visionfallback`、`internal/mcpregistry`、`internal/nativehttp`、`internal/netguard`、`internal/astanalyze`、`internal/astgrep`、`internal/lsp`、`internal/ratelimit`、`internal/globaldb`、`internal/longmemeval` |
| foundation | 基础层 | `internal/eventbus`、`internal/storage`、`internal/session`、`internal/schemas`、`internal/atomicfs`、`internal/hivehome`、`internal/hiveclock`、`internal/hiveconf`、`internal/runtimelogs`、`internal/resources`、`internal/runtimehealth`、`internal/logging`、`internal/streamtoken`、`internal/quality`、`internal/envcontract`、`internal/proptest`、`internal/arghelp` |

质量门禁 `internal/quality` 以 `go test` 强制：`internal/server`、`internal/tools`、`internal/agentloop`、`internal/memory` 不得导入其调用方；架构图/包边界由 `make arch-check` 校验（快照：约 87–115 包、8 层、234 边）。

### 5.3 进程与部署拓扑

```text
浏览器 / Electron 渲染进程（或移动浏览器）
        │ HTTP + SSE（默认 127.0.0.1:8787）
        ▼
┌──────────────── hive serve（单进程多会话）────────────────┐
│ SessionManager                                            │
│   ├─ Session A：Queen AgentLoop + EventBus + 会话目录       │
│   ├─ Session B：Colony Queen（ColonyBinding）+ ColonyRuntime│
│   └─ ChannelHost / TurnContextHost / SentinelManager       │
│ 进程内：MCP stdio 子进程、工具线程池、Playbook 任务、       │
│         webhook server、trigger timer、browserbridge 守护   │
└───────────────────────────────────────────────────────────┘
        │                    │                     │
        ▼                    ▼                     ▼
   $HIVE_HOME          外部 MCP servers       用户 Chrome
 (文件 + SQLite)     (stdio/http/sse/unix)   ← browserbridge(14829 WS/14830 HTTP/14831 control)
                                              ← Chrome 扩展 1.7.4
```

关键事实：

- **单进程多会话**：每个 live session 自带 EventBus、LLM provider（按槽位解析）、会话目录。
- **无外部数据库**：状态全部是文件 + 每 Colony 一个 SQLite（tracker.db / colony.db）。
- **浏览器桥独立进程**：`hive serve` 负责拉起与看护；bridge 比任何单次工具进程长寿；桌面模式监视 `HIVE_DESKTOP_PARENT_PID` 父死自退。
- **桌面模式**：`HIVE_DESKTOP_MODE`/`HIVE_DESKTOP_PARENT_PID`/`HIVE_DESKTOP_TOKEN`/`HIVE_DESKTOP_THEME`（Electron 拥有前端时 Python/Go 只提供 API）。
- **云端可选**：`HIVE_CLOUD_BASE` 指向 Hive Cloud 或自建 `go-hive-cloud`。

### 5.4 一条消息的完整生命周期

```text
[1] 前端 POST /api/sessions/<id>/chat
[2] 路由校验会话、附件落盘、预处理（图片/PDF/CSV/文本）
[3] SessionManager 找到/恢复该 session 的 Queen AgentLoop（或 Go 的每 turn ChatRuntime）
      inject_event(message, is_client_input=True) → 入队
[4] AgentLoop turn：
      ├─ 构建本轮输入：系统提示（静态身份/人格 + 动态召回/时间/Soul）
      │   + ReminderHub（SESSION_START/USER_PROMPT_SUBMIT/POST_TOOL/...）
      │   + 历史消息 + 工具结果
      ├─ LLM stream（文本/推理/工具调用增量）
      ├─ 工具批处理（只读并行 ≤10；其余串行；超时/落盘/截断）
      ├─ 结果回填；judge 判定（有 success_criteria 时）
      └─ 检查预算/停顿/压缩/中断
[5] 事件：client_output_delta / client_reasoning / tool_call_* / reminder_injected /
      context_usage_updated / judge_verdict → EventBus → SSE + events.jsonl
[6] 回合结束（模型只回文本）→ park_reason=TURN_DONE，游标写盘
[7] 持久化：每条消息 parts/<seq>.json；cursor.json 记录迭代/输出/待输入/停止标记
```

设计要点：

- **输入不是直接塞对话**：`inject_event` 入队，迭代边界 drain，避免与流写入竞争；工具执行期间到达的消息在下一次模型调用前进入上下文。
- **Worker 报告不是回调**：Worker 终态发 `subagent_report`，`QueenOrchestrator` 格式化为 `[WORKER_REPORT]` 用户回合注入 Queen。
- **停止是显式状态**：用户 Stop 写 `user_stopped=true`；重启不自动恢复，只有新 `wake=True` 注入才解除。
- **SSE 首帧 `session_snapshot`**：新订阅从环形历史重建忙闲状态，不依赖下一实时事件。

---

## 6. 模块与包地图

### 6.1 仓库顶层结构

```
go_hive/
├── README.md / STATUS.md / DELIVERY.md / ...   # 项目文档（部分为历史快照）
├── 00–15*.md                                   # Go 移植目标/需求/设计/QA 文档（00/11/12 为 Go 口径）
├── hive_docs/00–21 + G/C/B/A/T HTML            # Python 上游本体调研报告（产品语义权威）
├── contracts/                                  # 冻结契约（openapi/asyncapi/tool/config/env/storage/events/...）
├── architecture/{model.yaml,graph.json,ontology.json}  # 架构模型与生成物
├── formal/MCPAppsHost.tla                      # MCP Apps 宿主形式化模型
├── docs/                                       # 设计定稿、验收证据、支持矩阵、契约 diff、e2e 资产
├── scripts/                                    # 240+ 门禁/生成器/双跑/发布/验证脚本
├── go-hive/                                    # 主 Go module（hive / hive-cred / hive-browser / hive-longmemeval）
├── go-hive-cloud/                              # 云端中继私有化替代（独立 Go module）
├── browserbridge/                              # 浏览器桥（独立 Go module + Chrome 扩展 1.7.4）
├── wxbot_channel/                              # 微信 iLink 渠道插件（独立 Python 工程）
└── .github/workflows/                          # CI
```

### 6.2 主模块 `internal/` 包职责（全量 63+ 包）

| 包 | 职责要点 |
| --- | --- |
| `agentloop` | 唯一执行原语：turn、流事件、工具批处理、压缩、预算、停泊、judge、提醒、doom loop、成本、媒体块、转录存储 |
| `colony` | ColonyRuntime：worker 注册/并发队列/超时/恢复/转录/报告/自适应预算、colony.db 记账、seed |
| `host` | Colony 宿主组合（Start/Spawn/Run/Bus/Stats/Stop）、MCP allowlist |
| `queen` | 13 个默认档案（内嵌 YAML）、身份提示、阶段提示段、静态提示 |
| `queenmail` | Queen 间信件：点对点/分组/限额/深度/队列/审计、外部 agent 边界接口、stdio MCP |
| `claudecode` | Claude Code Queen 运行器（`claude -p` JSON 输出、进程树清理、转录） |
| `acp` | ACP v1 stdio JSON-RPC 客户端/权限/会话/转录（Go 扩展） |
| `sentinel` | 停泊分类器、升级源、通知器（Inbox/Telegram/Slack）、监听器、token、`sentinel_setup` 工具 |
| `channels` | 渠道插件宿主：发现/配置/stdio 协议/Python 桥/进程生命周期/订阅 |
| `triggers` | Trigger 存储与 next-due 计算（cron/interval）、missed-fire |
| `tasks` | 文件型任务计划存储/作用域/提醒/工具/路由 |
| `eventbus` | 事件类型常量、总线路由、历史环、日志、全局总线 |
| `session` | 会话目录解析/元数据/转录恢复/worker 路径/冷会话投影 |
| `storage` | 会话/对话/检查点存储、v2/v3 迁移、colony_sessions、并发与属性测试 |
| `tracker` | Tracker SQLite schema v3、决策记录、运行时日志、并发 |
| `credentials` | 凭据模型/加密存储/解析/刷新/校验/catalog/OAuth2/provider/store/工具 |
| `skills` | 发现/解析/信任/覆盖/目录/安装请求/实时重载/工具门控/内置技能 |
| `memory` | 三级记忆文件/反思/召回/时间线/搜索 |
| `soul` | Soul 存储/反思/证据校验/提案/探针/回滚 |
| `tools` | 注册表/执行器/参数转换/分层/类别默认；`builtin`（终端、文件、http、ast、lsp、diff）；`integrations`（103 模块/863 action，23 安装器）；`integrationkit`；`mcp_*`（客户端/连接池/注册表/UI 资源/别名） |
| `llm` | Provider 抽象/HTTP 传输/流/重试/缓存断点/成本/key 池/模型目录/端点/能力/antigravity/mock |
| `llmjudge` | success_criteria 判定器（typesafe 协议） |
| `mcpregistry` | MCP 注册表/安装/解析/健康/版本/mcp2cli 桥/nativecli |
| `nativehttp` / `netguard` | 会话级 HTTP 客户端（cookie jar/根沙箱）与出站策略 |
| `mcpapps`（+`formal/`） | MCP Apps 规范检查器/形式化模型 |
| `search`/`astanalyze`/`astgrep`/`lsp` | 代码智能：结构化搜索、仓库分析、LSP 客户端与目录 |
| `visionfallback` | 纯文本主模型的图片 caption（含坐标） |
| `charts` / `senders` / `attachments` / `sessionreport` | 图表渲染、邮件发件人 9 action、附件净化/MIME、诊断包脱敏打包 |
| `chat*`（在 server 内） | ChatRuntime、工具层、提醒、colony 桥、凭证停泊、记忆接线、SSE |
| `server` | App 工厂、SessionManager、QueenOrchestrator、路由族（sessions/colonies/queens/credentials/config/models/mcp/skills/memories/events/tasks/workers/triggers/sentinel/soul/prompts/channels/maintenance/browser）、SSE、webhook、trigger runtime、sentinel runtime、UI 嵌入 |
| `pipeline` / `runtimelogs` / `runtimehealth` / `resources` / `logging` / `hiveclock` / `hiveconf` / `hivehome` / `atomicfs` / `schemas` / `globaldb` / `streamtoken` / `ratelimit` / `quality` / `envcontract` / `proptest` / `testframework` / `toolgolden` / `longmemeval` / `pyenv` / `arghelp` / `release` | 基础与工程质量支持（见 §5.2） |
| `cmd/hive` / `cmd/hive-cred` / `cmd/hive-browser` / `cmd/hive-longmemeval` | 入口 |

### 6.3 未完成/P2 占位（截至快照）

- `internal/mcpapps` 仅含规范检查器与形式化模型（宿主协议实现在 `internal/tools/mcp_apps*.go` 与 `internal/server/routesmcp/routes_mcp_apps.go`，前端 `components/mcp-apps/McpAppView.tsx`）。
- `acp` / `claudecode` / `queenmail` 的 Go 扩展（非上游 parity）持续演进；`docs/acp-client-design.html` 明确 ACP 不在 parity 声明内。
- 群聊（group chat）仅设计定稿，未实施。
- `mysql/sqlite` 集成、`astanalyze roots`、部分 ACP runner 为 WIP（提交 `b0b3a906`）。

---

## 7. 数据与持久化设计

### 7.1 `HIVE_HOME` 目录布局（v3）

```text
$HIVE_HOME/                         # 默认 ~/.hive；HIVE_HOME 覆盖
├── configuration.json              # 全局配置（21 section；见 §9.12）
├── credentials/                    # 0700：<id>.enc + index.json（元数据，不含 secret）
├── secrets/                        # 0700：密钥/令牌辅助
├── mcp_registry/                   # installed.json、config.json、cache/、工具缓存
├── memories/
│   ├── global/                     # 跨 Queen/Colony
│   ├── colonies/<name>/            # Colony 作用域
│   └── agents/queens/<id>/         # Queen 作用域；agents/<name>/ 为 Worker Agent
├── queens/<queen_id>/
│   ├── profile.yaml
│   ├── skills/、skills_overrides.json
│   ├── soul/{soul.json, history/, proposals/, log.jsonl, state.json, probes.json}
│   └── sessions/<session_id>/
│       ├── meta.json               # title/title_source/phase/colony_spawned/spawned_colony_id
│       ├── events.jsonl
│       ├── conversations/{parts/<seq>.json, cursor.json, meta.json}
│       ├── tasks.json
│       ├── triggers.json
│       ├── reminder_state.json
│       ├── timeline.jsonl（可选）
│       └── data/{attachments/, 溢写文件}
├── colonies/<name>/
│   ├── metadata.json               # name/created_at/queen_name/scaffolded/deleted/source_session_id
│   ├── worker.json                 # 默认 Worker 模板（goal/tools/loop_config）
│   ├── profiles/<name>/worker.json
│   ├── tools.json、skills_overrides.json、skills/
│   ├── playbooks/<name>.play.py|.play.json
│   ├── tracker/tracker.db（+ -wal/-shm）
│   ├── colony.db                   # playbook_runs 等框架簿记
│   ├── seed_conversation/          # fork 时的 Queen 对话快照
│   ├── queens/<queen>/sessions/<sid>/
│   ├── workers/<worker_id>/{meta.json, conversations/, result.json, events.jsonl}
│   ├── triggers.json
│   ├── notifications.json
│   └── escalations/<id>.json
├── channels/<name>/                # 渠道状态目录
├── turn_context/<name>/
├── logs/、event_logs/、llm_logs/、compaction_log/、archive/
├── .message_index/                 # 历史召回索引（events/ data/ meta/ recall/*.sqlite3）
├── trusted_repos.json              # 技能信任
├── registry_cache/                 # 技能注册表缓存
└── exports/                        # 默认导出目录（Go 口径固定 $HIVE_HOME/exports；见 §9.14）
```

**路径解析要点**：

- DM 会话在 `queens/<q>/sessions/`；Colony overseer 会话在 `colonies/<c>/queens/<q>/sessions/`；同一 `session_id` 可能同时出现在多棵 Colony 树里（fork 保留 id），查找必须遍历候选而非取首个。
- Tracker 位于 `tracker/`（v3 迁移从歧义的 `data/` 移出）。
- Colony 目录自包含，可整体打包导入导出。

### 7.2 会话与转录格式

- **part 文件**：每条消息 `conversations/parts/<seq>.json`（含 role/content/tool calls/attachments/标记如 `is_skill_content`）。
- **缓存的游标** `cursor.json`：`iteration`、`turn`、`accumulated_output`、`tool_calls`、`stall_repeat`、`last_fingerprint`、`pending_inputs[]`、`park_reason`、`updated_at`、`user_stopped`。派生状态，损坏按不存在处理并从 parts 重建。
- **session meta** `meta.json`：`title`、`title_source(auto|user)`、`phase`、`colony_spawned`、`spawned_colony_id`、`spawned_colony_at`、`forked_from`；按 key 合并、原子替换、未知字段保留。
- **事件日志** `events.jsonl`：每行 `AgentEvent.ToDict()`，写盘剥离 `data.full_request`。
- **tasks.json**：Queen/Worker 任务计划（跨重载存活）。
- **triggers.json**：顶层数组 `{id,trigger_type,trigger_config,description,task,enabled,last_fired_at,next_due_at}`。
- **reminder_state.json**：提醒冷却/上限状态。
- **原子性**：所有 JSON 写入使用 `internal/atomicfs`（临时文件 + rename）；写权限 `0600`/目录 `0700` 用于敏感数据。

### 7.3 Tracker SQLite schema v3

```sql
_tracker_registry(table_name TEXT, write_columns JSON, key_columns JSON, mode TEXT, registered_at)
_tracker_meta(key TEXT PRIMARY KEY, value, updated_at)
_tracker_changes(id INTEGER PRIMARY KEY, table_name TEXT, pk JSON, op TEXT, changed_at)
```

- 业务表由 Queen 用 `tracker_sql` 创建；`tracker_register_writable` 校验表/列存在且 key 列有唯一索引覆盖，然后安装 `AFTER INSERT/UPDATE` 触发器写入 `_tracker_changes`。
- `_` 前缀表由框架拥有：`tracker_sql` 拒绝对其 DDL/DML，允许 SELECT 自省；拒绝 `ATTACH/DETACH/PRAGMA/VACUUM/REINDEX/load_extension`；单次 SQL ≤20 语句；变更日志最多 10,000 条机会式清理。
- 并发：WAL 模式；单写者；跨进程写需 WAL+重试。
- `colony.db`：Playbook run log（`playbook_runs`）等框架簿记，不与 Tracker 业务混合。

### 7.4 凭据存储

- 每凭据 `<id>.enc`：Fernet 兼容密文（AES-128-CBC + HMAC），密钥来自 `HIVE_CREDENTIAL_KEY`（缺失时生成临时 key 并告警；丢失会导致旧 `.enc` 不可读，服务对不可读文件自愈为 `unreadable_credentials`）。
- `index.json`（**未加密**）：id、provider、alias、可见 key 名、identity、过期时间、最后刷新时间；不含 secret。
- 形态：`api_key` / `oauth2`（access+refresh+expires）/ `basic_auth` / `bearer_token` / `custom`。
- 多账号：`account=<alias>`；无 alias 时唯一账号或 `default`。
- 工具/HTTP 永不返回 secret；`hive-cred token` 现取现值并触发刷新。

### 7.5 迁移与兼容

启动迁移链（幂等、非致命 warning、失败不破坏原数据）：

```text
v2 → v3（storage 布局：Tracker 移入 tracker/ 等）
   → colony_sessions（Colony 会话目录统一）
   → tracker bootstrap（schema v3 表/触发器）
```

- 旧 `HIVE_HOME` 允许 Python 与 Go 交替读写（双向 Fernet、JSON 字段、SQLite schema 兼容）。
- 已知口径差异：v1 `exports/` 基准 Python=CWD、Go=`$HIVE_HOME/exports`（已决策 D2-A，保持 Go 基准并登记）。
- 回滚：迁移只增不删，旧二进制可回读；Go→Python 回滚演练 0 删除/0 覆盖（G2 证据）。


---

## 8. 执行内核设计（AgentLoop）

### 8.1 输入对象

| 对象 | 作用 | 关键字段 |
| --- | --- | --- |
| `AgentSpec` | 声明 Agent 是什么 | `id/name/description`、`system_prompt`、`tools`、`tool_access_policy`（`all` / `explicit` / `none`）、`output_keys`、`success_criteria`、`skip_judge`、`report_schema` |
| `AgentContext` | 一次执行的上下文 | `llm`、可用工具、`goal_context`、`input_data`、`session_id/colony_id`、动态提示/工具 provider、`execution_id` |
| `LoopConfig` | 循环策略 | 回合数、预算、上下文、超时、看门狗、后台工具、压缩参数、钩子 |
| `AgentResult` | 输出 | 成功/失败、输出键值、迭代数、工具调用数、报告、错误 |

### 8.2 Turn 状态机

```text
execute(ctx)
  ├─ 恢复/初始化 conversation、cursor、预算、提醒源绑定
  ├─ 无可运行输入 → park 等待（写 cursor.park_reason）
  └─ turn loop（单回合内可多次 model↔tool）
       1. 每轮构建输入（动态系统后缀、ReminderHub pending、历史、工具结果）
       2. llm stream（按槽位 provider；流事件 emit）
       3. 文本/推理增量 → 事件 → SSE
       4. 工具调用分区：concurrency-safe 只读并行（≤10）；其余串行
       5. 结果回填：超时/错误归一化、>30k 落盘、图片/PDF 内容块/视觉回退
       6. judge 判定（声明 success_criteria 时）
       7. 检查预算（软/硬/生命周期/上下文/时间）、停顿、压缩、中断、用户停止
       8. 继续 → 1；或结束回合 → park_reason
  └─ finalize：AgentResult + 报告
```

核心文件（Go，`internal/agentloop`，约 3.8 万行含测试）：`loop.go`、`loop_turn_steps.go`、`loop_executor.go`、`loop_guards.go`、`loop_judge.go`、`streaming_completer.go`、`compaction*.go`、`context_*.go`、`cursor_resume.go`、`park_reason.go`、`reminder_hub.go`、`reminders.go`、`tool_batch_*.go`、`doom_loop*.go`、`stall*.go`、`judge.go`、`goal_eval.go`、`memory_reminders.go`、`past_conversations_reminder.go`、`tracker_snapshot_reminder.go`、`visible_error.go`。

### 8.3 默认循环配置与上限

| 参数 | Queen | Colony Queen | Worker |
| --- | ---: | ---: | ---: |
| `max_iterations` | 999,999 | 999,999 | 3 + 1 grace |
| `tool_call_budget` | 30 | 50 | 30 |
| `tool_call_hard_multiple` | 5（硬停 150） | 10（硬停 500） | 3（硬停 90） |
| `tool_call_lifetime_budget` | 0（不限） | 0 | 200 |
| `max_context_tokens` | 180,000 | 180,000 | 180,000 |
| `max_tool_result_chars` | 30,000 | 30,000 | 30,000 |
| `skip_judge` | true | true | 依 criteria |

覆盖边界（`run_worker`/内部白名单）：`max_iterations 1–1000`、`grace_iterations 0–3`、`tool_call_budget 0–200`、`tool_call_lifetime_budget 0–2000`、`max_context_tokens 1000–1,000,000`；`tool_call_hard_multiple` 框架锁定不可覆盖。`run_worker` 对外只暴露批级 `max_iterations` 与 `tool_call_lifetime_budget`（丢弃 per-task `loop_config_overrides`）。

### 8.4 工具执行与结果处理

- 执行器接口：`func(ToolCallRequest) (ToolResult, error)`；错误文本作为 `is_error` 工具结果回给模型，不终止整轮。
- `CONCURRENCY_SAFE_TOOLS`（只读）并行，默认上限 10；写工具串行。
- 每工具超时 60s，`browser_` 180s；上下文参数（`agent_id/data_dir/profile/session_cwd/colony_id/principal` 等）从 schema 剥离并由框架注入。
- 工具结果 `ToolResult{content, is_error, attachments, images}`；大结果溢写文件并给 `output_handle`；MCP 图片工具与 `hive-browser screenshot` 结果识别并内联。
- `set_output` 超 2000 字符溢写；历史截图最多保留 2 张。

### 8.5 流看门狗、重试与降级

| 预算/机制 | 默认 | 语义 |
| --- | ---: | --- |
| `llm_stream_ttft_timeout_seconds` | 600s | 请求到第一个事件 |
| `llm_stream_inter_event_idle_seconds` | 120s | 事件间静默（`llm_stream_inactivity_timeout_seconds` 旧别名覆盖） |
| `max_stream_retries` | 5 | 有界重试，指数退避，单次≤60s |
| capacity retry | 600s | 429/529/overloaded 按墙钟预算重试 |
| context-too-large | — | 先压缩再重试 |
| continue nudge | 3/回合 | 流“活着但卡住”时取消流、保留已产出、追加续写提示 |
| session idle nudge | 120s（失败停泊 30s），≤3/会话 | 会话活着但无进展时提醒；Sentinel 开启时让位 |
| 后台工具超时 | 235s | 后台化工具 |
| MCP 客户端结果上限 | 240s | 环境变量覆盖 |

### 8.6 上下文压缩

- 预留：`compaction_buffer_tokens=8000`、`compaction_buffer_ratio=0.4`、`compaction_warning_buffer_tokens=12000`。
- 触发：接近上下文上限、provider context-window 错误、手动 compact；连续失败 3 次熔断；LLM 摘要最大输出 8192 tokens；超长用户消息 >100k 截头尾。
- 微压缩：保留最近 6 个工具结果（`HIVE_MICROCOMPACT_KEEP_RECENT`）；已加载技能正文/关键段受保护；溢写文件的 handle 在压缩前写入 Tracker/消息提示（context-preservation 技能与提醒源配合）。
- 事件：`context_compaction_started` / `context_compacted` / `context_usage_updated`；压缩后触发 `POST_COMPACT` 提醒与一次记忆反思。

### 8.7 Judge 与验收

- 有 `success_criteria` 的 Agent（Worker 目标、Playbook worker schema）每轮结束调用 `Judge`：`MET` / `RETRY`（带反馈）/ `UNSUPPORTED`（无 judge 或无法判定，不计通过）。
- `llmjudge` 走 `judge` 槽位（typesafe 协议）；`stall_check` 开启时 Queen 回合以 `turn_done` 结束会判定“宣称要做却停手”，命中注入一次提醒（不发布事件）。
- 空 Tracker 表单独记录 `empty_tracker`；成功标准由模型生成，不是形式化规格。

### 8.8 ReminderHub：工程化的注意力

**9 个注入点**：`SESSION_START`、`USER_PROMPT_SUBMIT`、`POST_TOOL_USE`、`TOOL_BUDGET_CHECKPOINT`、`PRE_COMPACT`、`POST_COMPACT`、`STOP`、`IDLE_TICK`、`STREAM_STALLED`。

**15 类 Source 与角色**：

| Source | 适用 | 时点 | 内容 |
| --- | --- | --- | --- |
| `tasks` | 有任务工具 | START/USER/POST_TOOL/POST_COMPACT/STOP | 计划快照、漂移、无计划提醒 |
| `memory_index` | Queen | START/USER/POST_COMPACT | 记忆文件名+一行描述增量 |
| `memory_recall` | Queen（wait/background） | START/USER/POST_COMPACT | 模型挑选的记忆内容 |
| `past_conversations` | Queen | START/USER | BM25 6 段历史 |
| `turn_context` | Queen | START/USER | 外部包上下文 |
| `active_workers` | Queen | USER | 在飞 Worker 列表 |
| `colony_worker_snapshot` | Colony Queen | BUDGET_CHECKPOINT | 舰队快照（≤8） |
| `tracker_snapshot` | Colony Queen | POST_TOOL | 表与行数（≤10 表，50ms 预算；首触发 3 回合，之后 10/20 回合） |
| `worker_tracker_snapshot` | Worker | POST_TOOL | 每 20 次工具调用一次 |
| `colony_parallel` | Colony Queen | POST_TOOL | 并行扇出 nudge（冷却 4 回合，上限 4） |
| `searchable_tools` | Queen/分层 Worker | START/USER/POST_TOOL/POST_COMPACT | 可搜索工具增删 |
| `skills_catalog` | Queen/Worker | 同上 | 技能目录增量 |
| `idle_nudge` | 所有 | IDLE_TICK | 停泊/停顿唤醒 |
| `stream_stall` | 所有 | STREAM_STALLED | 流卡住续写 |
| `sentinel_escalation` | 开启 Sentinel 的 Colony Queen | IDLE_TICK | 继续/完成/找人三选一 |

工程约束：

- 按角色 `bind()` 过滤；过滤函数异常时**保留**该源（fail-open）。
- 单写者：时间点提醒只进 pending，由 loop 在迭代边界 drain；ticker 不直接写对话。
- render 失败只记 debug；统一包装 `<system-reminder>…\n\nOnly act on this if relevant... NEVER mention this reminder to the user.\n</system-reminder>`。
- 冷却/上限各源自管；默认不唤醒已停泊 Agent，除非源声明 `energizes=True`（如 CRM reveal）。

### 8.9 停泊、恢复与失败语义

- `park_reason` 取值覆盖 `TURN_DONE`、`UNKNOWN`、LLM 错误、doom loop、空回合、凭证缺失、ask_user 等；恢复时按 parts+cursor 重建。
- Doom loop：滑窗检测重复工具调用，Worker 触发向上升级 `[WORKER_ESCALATION]`，Queen 可 `reply_to_worker` 注入 `[QUEEN_REPLY]`。
- 用户中断：取消当前 turn、写 `user_stopped`；不派发待处理输入，直到新的 wake 注入。
- 声明的不可恢复错误必须显式（`visible_error`），不伪造成功。

---

## 9. 能力与边界设计

### 9.1 Colony / Queen / Worker 编排

**ColonyRuntime 默认参数**：`max_concurrent_workers=4`（`HIVE_MAX_CONCURRENT_WORKERS`）、`adaptive_tool_budget=true`、`cache_ttl=60s`、`batch_interval=0.1s`、`max_history=1000`、`result_retention_max=1000`、`idempotency_ttl=300s`、`max_resurrections=3`、`STOP_TIMEOUT_SEC=10s`。

**Queen 两阶段**：

| 阶段 | 工具面 | 行为 |
| --- | --- | --- |
| independent | `suggest_colony`、任务工具、`write_skill`、`search_tools`、Queen Mail、全部动态 MCP 工具 | 自己做事；发现并行/周期/长时任务时提议建群（需用户确认） |
| colony | 增加 `run_worker`、`run_playbook`、`stop_worker`、Tracker 工具、Trigger、Worker 监控 | 扇出、验收、写技能、编排 |

**Queen 拥有的东西**：对话、任务计划、Tracker（建表/注册可写列/SQL 验收）、提问权（`ask_user`）、建群权（用户确认）、技能作者权、调度权（`set_trigger`）、Worker 控制（停止/恢复/注入/查看状态）。

**Worker 原则**：Focused（单一任务）、Ephemeral（无人格无长期记忆）、No escalation 实时听众（阻塞就保存已有结果并报告）、Can't delegate、Fail-fast（瞬时错误重试一次、结构性错误修正一次）。Worker 系统提示还要求：简洁直奔结果、写给人看的消息有“人味”、多步任务用 `task_*` 自管理、上下文裁剪前把 URL/ID/路径写进 Tracker 或消息、只调用一次 `report_to_parent` 然后停止。

**Worker 工具面**：`terminal_exec`/`terminal_rg`/`terminal_glob`、`set_output`、`report_to_parent`、`tracker_upsert`/`tracker_query`、`task_create/update/list/get`，加上受 Queen 范围与凭据过滤的动态 MCP 工具；Queen-only 工具剥离（编排、`suggest_colony`、阶段切换、`write_skill`、`search_tools`、阈值/监控、`tracker_sql`/`tracker_register_writable`、Queen Mail）。

**报告格式**（`[WORKER_REPORT]` 用户回合）：

```text
[WORKER_REPORT]
worker_id: ...
status: success | partial | failed | timeout | stopped
summary: ...
data: {...}
batch_remaining: N
```

**超时**：软截止默认 600s → 广播 `[SOFT TIMEOUT]`；硬截止 `max(4×soft, soft+600)`，上限 3600s，强制停止并合成 timeout 结果；软窗口内提交报告保留。

**恢复**：`run_worker(resume_worker_ids, guidance)` 从保存转录恢复、可提高回合上限、guidance 作为用户回合注入、累计工具调用从游标恢复。

**自适应 Worker 预算**：仅采样 success 且未被预算截断的 Worker；样本≥3 取中位数与 p90；p90>4×中位数不收缩；否则按倍率 2.0 收缩并受 max-guard 1.25 抬升限制；下限 30；窗口 50。Go 实现详见 `internal/colony` + `internal/agentloop`。

**Playbook**：

- 脚本契约：`meta{name,description,concurrency}`（默认 8，上限 32）、`async run(args)`；注入 `tracker_query/tracker_count/worker/converge/lane/deadletter/log/phase`。
- 运行模型：同步 load（compile+exec+校验）→ 短跑 ≤1.5s 直接返回 `completed/failed`；长跑返回 `started+run_id` 后台收敛；完成注入 `[PLAYBOOK_COMPLETE]`。
- 并发：`meta.concurrency/converge chunk` → `lane`（并发/速率）→ colony `max_concurrent_workers`（作为下限临时抬高 `max(原值, meta concurrency)` 后恢复）。
- 状态：脚本存 `colonies/<c>/playbooks/<name>.play.py|.play.json`；run log 写 `colony.db`；业务状态只在 Tracker。**Runner 不保存“做到哪一行”**：重跑即续跑；Hive 重启丢运行中循环，重跑按名续接。
- 错误/死信：编译/缺 meta/异常 → `failed`+traceback；Worker 生命周期失败按 retries/backoff；未解决行进 deadletter；0 派发给 hint。
- 安全：不是沙箱（Python 脚本或外部 python3 均全权限）；Go 二进制零 Python 链接，Python playbook 通过外部解释器（`HIVE_PYTHON` → `python3` → `python`）+ stdio JSON-RPC。

### 9.2 工具系统与 MCP

- **来源三合一**：内置 harness（进程内）、外部 MCP（独立进程/HTTP/SSE/unix）、浏览器（Bridge + 扩展）。对模型统一为 `Tool{name,description,inputSchema}`。
- **注册表**：按名注册，重名 first-wins；工具组名可作允许列表/`@server:` 引用；`mcp__<server>__<tool>` 命名空间；裸名别名层与标准别名。
- **分层**：eager 全 schema + searchable 名字+一行摘要；`search_tools("select:a,b")` 或自然语言（词元重叠 ≤5）；promote 顺序持久化 `meta.json`；空 eager=关闭分层；对“允许但未注册”诚实报告。
- **MCP 传输与注册表**：`stdio{command,args,env}`、`http{url,headers}`、`sse{url}`、`unix{socket_path}`；注册表 `installed.json`/`config.json`/`cache/`；远程索引默认 24h 刷新；`max_tools` 限制用户 server；健康检查/启停/配置覆盖/别名；OAuth 刷新重启 server。
- **MCP 连接池**：按 server 名复用、refcount、transition latch、健康检查、重连、清理；超时优先级只由 `HIVE_MCP_CALL_RESULT_TIMEOUT` 覆盖。
- **MCP 内容**：结构化解包（text/image/structuredContent/_meta）；图片工具识别；结果顺序保持；分页支持；MCP Apps UI 通道。
- **集成目录**：102 integrations + 1 senders = 103 模块 / 863 action；23 安装器；`csv_sql`/`excel_sql` 有意排除；凭据类默认需 `account` 或默认账号，strict-account 模式；网络扫描器默认注册（需授权目标）。
- **原生 HTTP 工具**：`http_request/http_download/http_upload`；每会话独立 transport + 内存 cookie jar；`netguard` 校验地址即拨号地址防 DNS rebinding；拒绝私网/回环/metadata（按策略）。
- **代码智能**：`ast_grep`（只读结构化搜索）、`ast_analyze`（仓库依赖/事实分析）、`lsp`（7 个内置代表 server + 自定义配置）。

### 9.3 浏览器桥与 `hive-browser`

- 组成：Chrome 扩展 1.7.4（仓库内 `browserbridge/extension/`）⇄ WS `127.0.0.1:14829/bridge` ⇄ `browserbridge`（supervisor 守护）⇄ `hive-browser` CLI / 工具（真实命中测试、shadow DOM）。
- 端口：14829 WS、14830 HTTP（side panel API：contexts/tabs health/action-history/profile-star/adopt/release）、14831 control RPC（allowlist、`client_hello(owner_pid)`、server-pushed notify）。
- 心跳：WS 层 20s ping/20s timeout；app 5s ping/12s timeout；空闲 30s 自退（由 `hive serve` keepalive 维持）。
- 协议：`{id,type,...params}` 请求、`{id,result|error}` 响应；同名 profile 顶替 `4002`；断开时在飞请求失败。
- 能力：全部 22 个 active MCP 工具（lifecycle 3 / tabs 4 / nav 2 / inspection 5 / interact 13 action 1 工具 + select / advanced 5 / script 1）；L2 上下文/标签组注册表（create/register/destroy/list、group-id 路由、starred default、adopt/release、tab_event/tab_group_event/cdp_event 消费、stale-context sweep、health blockers、telemetry JSONL、社媒限速钩子）。
- 安全与行为约束：禁止 Agent 自启/杀浏览器进程；坐标用视口比例；每个 Worker 独立标签组；共享或指定 Chrome Profile；撤权/多账号用 WorkerProfile；技能 `browser-automation` 强制恢复顺序。

### 9.4 LLM 层设计

- **接口**：`Completer.AComplete` / `StreamCompleter.ACompleteStream`；`Completion{content, reasoning, tool_calls, usage, cost_usd, finish_reason, raw}`；流事件类型见 §8.5。
- **协议**：OpenAI-compatible（`/chat/completions`，缺 `/v1` 自动补，Bearer）；Anthropic Messages（`/v1/messages`，`x-api-key` + `anthropic-version`）；模型族选择；Antigravity 订阅（Gemini contents/schema 清洗、SSE、端点回退、401 重试）。
- **错误分类**：transient（重试）/ capacity（429/529，按墙钟预算）/ context-too-large（压缩重试）/ auth（显式失败）/ 其他。
- **缓存断点**：Anthropic `cache_control` 前缀白名单（静态身份前缀与动态后缀分隔）、历史缓存断点；OpenRouter tool-compat 消息形状；`parallel_tool_calls` 发送判定与拒绝锁存；`ExtraLLMKWargs`（订阅头、ollama `num_ctx`、`extra_body`）。
- **成本**：优先 `usage.cost`，其次隐藏 `response_cost`，最后目录定价；每会话花费上限。
- **模型目录**：12 provider + 8 预设；`max_tokens/max_context_tokens/supports_vision/pricing_usd_per_mtok`；未知模型回退且不支持视觉时默认允许视觉（仅显式 false 才关闭），纯文本模型过滤“只产图”工具并走 vision_fallback。
- **端点**：`model_endpoints.<name>.api_base`；Magpie 内置 `127.0.0.1:3425/v1`；key 存凭据库 `endpoint_<name>`；无 key 本地端点使用占位 key 防误发环境 key；`/models` 60s 缓存；上下文窗口字段兼容 `context_length/max_model_len/max_context_tokens/context_window`。
- **凭据与刷新**：见 §7.4；OAuth 自动刷新（提前 5 分钟）；预检与凭证表单停泊；`hive-cred`。

### 9.5 技能、记忆与 Soul 设计要点

- **技能渐进披露**：目录只给 name+description；加载正文进对话并标记 `is_skill_content`；`SkillsCatalogReminderSource` 在 START/USER/POST_TOOL/POST_COMPACT 维护增量；目录变更热重载全部运行时；单点 panic 隔离。
- **技能写入**：`write_skill` colony/queen 直写并强制同步重载；global 走安装请求由用户批准；`skills_overrides.json` 覆盖与墓碑删除。
- **记忆到达**：index 默认（108 题并列第一且无额外延迟）；wait/background 每消息一次模型调用；BM25 召回与时间线可选；Memory 页面支持历史/恢复。
- **Soul 证据约束**：新增/改写必须附逐字引文且确实出现在读过的对话里；`evidence:2` 需不同人/不同会话两条；每次≤`max_edits`；超字符上限拒绝保存；超 `max_age_days` 淘汰；有未决提案时下次反思等待。

### 9.6 自治（Trigger / Sentinel）设计

- **Trigger**：timer（cron/interval）与 webhook（HMAC-SHA256、精确路径、JSON-or-raw）；每会话持久化；timer 只在服务存活时运行；错过触发发 `missed_triggers` 并需 `resolve_missed` 决策，不自动补跑（上游同样如此）。
- **Sentinel**：停泊后按 `classify_after_seconds=300` 分类；硬阻塞先于分类器；三选一 继续 nudge（≤5 次）/ 完成 / 升级；`escalate_when_ui_attached=false`；仅在 Colony opt-in；升级写 `escalations/` 并按配置通知 Inbox/Telegram/Slack；回复经 webhook/长轮询/SSE 回注。
- **安全**：token 不可伪造（HMAC+常量时间比较）；bot 权限最小化；群聊可见者即可能触发 Agent；高权限工具需限制渠道/人。

### 9.7 渠道、Queen Mail、Claude Code、ACP、MCP Apps 设计

- **Channel**：配置解析优先级 `command`（Go stdio 插件）或 `entry_point`（Python 桥），互斥；启用无入口 → failed；协议 `hive-channel/1` 行分隔 JSON，host 方法 `open_session/send/subscribe/unsubscribe/set_title/judge`；输出 5 类；订阅按序单 goroutine；Python 桥只依赖标准库并把 stdout 重定向到 stderr；渠道状态目录 `$HIVE_HOME/channels/<name>`。
- **Queen Mail**：点对点信件模型 `Letter` + `Cause`（caused_by/depth）+ 限额 + 队列重试 + `mail.jsonl` 审计；分组复用 `to="group:<name>"` 与 `message_queen(queen_id="group:")`；`group_limit_mode` 控制计数；外部 agent（Claude Code / ACP）通过 `AgentInboxes`/`AgentRunner` 接口接入，避免包循环依赖。
- **Claude Code Queen**：每封信在固定 Claude 会话以 `claude -p --output-format json` 运行一轮；同通信者来信合并；每轮注入 `hive` MCP server（`list_queens`/`message_queen`）；进程树超时清理；只继承必要 env；`bypassPermissions` 风险需用 `queens`/`max_depth`/`daily_limit` 收窄。
- **ACP client**：独立包；stdio 换行分隔 JSON-RPC 2.0；能力诚实协商（只声明实际提供的 fs/terminal/auth/elicitation）；内置 agent 注册表 + 仅 argv 启动，模型只能选注册名不能给任意可执行/argv/env；权限与 workspace-root 统一策略；会话管理/排队/取消/工具与计划事件/转录；不捆绑 Node/acpx；不暴露原始 `acp_request/fs/read/fs/write/terminal`；不做 OS 沙箱声明。
- **MCP Apps 宿主**：能力协商 `io.modelcontextprotocol/ui`；解析 `_meta.ui.resourceUri`（嵌套与扁平）与 `visibility`；`ui://` 资源 MIME 门禁 + TTL/容量缓存；工具结果双通道（模型 text 不变 + UI 原始 CallToolResult）；Web 端双 iframe 沙箱代理 + CSP 注入（`_meta.ui.csp`）；postMessage JSON-RPC 桥（initialize/tool-input/tool-result/tools/call/resources/read/open-link/message/update-model-context/request-display-mode/size-changed/resource-teardown/ping/notifications/message）；View 发起 RPC 审计；`formal/MCPAppsHost.tla` 检查器与测试。

### 9.8 服务端 API 设计

- **分层**：`App`（工厂/中间件/路由装配）+ `SessionManager`（live sessions 插入序、恢复、LLM 槽位构建）+ `QueenOrchestrator`（Queen 会话、worker 报告转回合、建群/fork/标题）+ 路由注册函数（按域分文件）。
- **路由族**（OpenAPI 快照 181 路径 / 226 操作，`contracts/openapi.json`）：
  - 会话 `/api/sessions/*`（47 路径）
  - Queen `/api/queen/*`、`/api/queens/*`（25）
  - Colony `/api/colonies/*`、`/api/colony/*`（21）
  - 配置 `/api/config/*`（12）与模型 `/api/models/*`（4）
  - 凭据 `/api/credentials/*`（9）
  - CRM `/api/crm/*`（9）、全局数据 `/api/global/*`（7）
  - MCP `/api/mcp/*`（7）、技能 `/api/skills*`（5）、记忆 `/api/memories*`（5）
  - Sentinel（4）、agents（2）、claude-code-queens（2）、health（2）、maintenance（2）、messages（2）、prompts（2）、queen-mail（2）、channels/discover/events/runtime-logs/startup-status/root 各 1
- **错误与状态码**：统一 `{error:...}`；404 未知资源、400 坏输入、409 状态冲突（`session_locked`、凭据不可读 recoverable）、500 服务端、503 未配置 LLM（聊天）。
- **SSE 契约**：
  - 会话事件：`event: <EventType>` + `data: <AgentEvent JSON>`；首帧 `session_snapshot`；`: keepalive`；`?types=` 过滤；队列满丢帧由重连+snapshot 恢复；非 Flusher 500。
  - 全局事件：仅白名单 5 类，data-only 帧；队列满断开重连。
  - 轮询式：live sessions/workers/browser status 仅在签名变化时推 `snapshot`/`status`。
- **安全边界**：OSS 模式无认证（依赖只绑 127.0.0.1）；对外暴露必须加认证/反代；`HIVE_DESKTOP_TOKEN` 只保护 HTTP；`/api` 点段 307；请求体限制；导入安全解包；附件路径根约束。
- **Go 扩展路由**（已登记）：`POST /api/mcp/reload`、`GET/DELETE /api/sessions/{sid}/reminders`、`DELETE /api/sessions/{first}/{second}`、`POST /api/skills/reload`。

### 9.9 前端设计

- **技术栈**：React 18 + TypeScript 5.6 + Vite 6 + Tailwind 4 + react-router 7 + ECharts 5 + Mermaid 11 + Shiki 4 + react-markdown/remark-gfm；测试 vitest 4 + Testing Library + jsdom。
- **路由表**：Home `/`（Hive Map 总览 + Queen/Colony 选择）、`/queen/:id`（DM）、`/queen/:id/profile`（人格/模型/工具/Soul/技能）、`/colony/:id`（聊天 + Data/Plan/Automations/Workers）、`/claude-code/:id`（只读）、`/agent-queens/:kind/:id`、`/org-chart`、`/models`、`/skills-library?tab=mcp`、`/prompt-library`、`/memory-library`、`/credentials`、`*`；`/tool-library`→skills MCP tab；`/queen-routing`→`/`。
- **状态与事件**：会话 SSE、全局 SSE、live sessions/worker stream/browser status；snapshot 恢复；调试面板 DebugStateContext。
- **关键组件**：ChatPanel（流式/推理/工具气泡/附件/问题卡片/Worker 气泡/模型错误/支付）、ColonyPanel、HiveMap/PositionCatalog/QueenAvatar、MultiQuestionWidget、ModelPicker/ProviderManager/ModelErrorCard、QueenSoulSection/QueenToolsSection/MemorySettingsSection、RuntimeLogsDrawer、BrowserStatusBadge、McpAppView（沙箱 iframe 双代理/CSP）、图表/数据网格/Tutorial/i18n(zh)。
- **移动端**：响应式布局，窄屏下 Colony 聊天保持可见（提交 `cd0dcf47`）。
- **构建**：`npm run build`（`tsc && vite build`）→ `dist/`；`make embed-ui`/`embed_ui.sh` 嵌入 `-tags embed_ui`；源码树不带 `frontend/dist`，release 现场构建或 `--no-embed` 降级。

### 9.10 CLI 设计

- **对等口径**：`hive` 47 路径 + `hive-browser` 27 路径 = 74/74；argparse 版面（`arghelp` 模拟宽度/标签列/section）；usage 错误 134 例双跑（126 全同，8 例登记差异）。
- **命令树**：
  - `hive serve/open`：服务与 Dashboard
  - `hive queen list/show/sessions`
  - `hive colony list/info/delete`
  - `hive session list/stop`
  - `hive chat <session_id> <message> [--server URL]`
  - `hive skill list/install/remove/info/init/validate/doctor/update/search/fork/test/trust`
  - `hive debugger [--session --port --logs-dir --limit-files --output --no-open --include-tests]`
  - `hive mcp install/add/mode/run/remove/enable/disable/list/info/config/search/health/init/update`
  - `hive janitor run/status`（默认 dry-run，`--execute`）
  - `hive-cred token/browse/inspect`
  - `hive-browser setup/status/stop/open/navigate/reload/interact/select/upload/screenshot/evaluate/script/tab/page/dialog/help`
- **隐藏扩展**：Go-only 内部命令/flag（如 `hive queen-mail-mcp`、`hive-browser` 5 个 legacy 动词）不渲染 help 但保留解析执行；不得出现在公开面对照。
- **退出码**：与上游对齐（usage 2、桥未连接 2 等）；`--json` 输出稳定结构。

### 9.11 云中继（go-hive-cloud）设计

- **目标**：用自建服务替换闭源 Hive Cloud（hive-backend + LLM 代理 + 凭据代理），对客户端可观察契约（路径/方法/字段/状态码/SSE 事件/错误文案）完全一致。
- **可恢复 vs 不可恢复**：客户端可观察契约可恢复（客户端源码即规格）；服务端内部语义（授权/配额/计费/team 成员/迁移/JWT 细节）与 LLM 代理内部（路由/计费/图片后端）不能保证，标注 unknown 不实现。
- **已实现面**：`serve/token/version/help`；HS256 JWT + streamToken（双钥轮换）；`/v1/global-db/*` 8 端点；`/v1/inbox/{messages,resolve,runtime/stream}` + `/internal/inbox/reply`；`/v1/gateway/availability`；`/user/refresh-stream-token-from-stream`；`/v1/crm/*` 7 个证据充分端点；`/v1/messages` 与 `/v1/images/generations` 透传；每 team SQLite + 语句门禁 + 方言翻译；审计/可选限流；部署件与备份恢复升级演练。
- **契约自检**：`contracts/cloud-surface.json` + `gen_cloud_surface.py --check`（路由集合=implemented、observed 全覆盖、SSE 一致、WS 显式）。
- **验收分层**：L1 契约回放（golden JSON）→ L2 真实客户端接入（`HIVE_CLOUD_BASE` 指向自建）→ L3 真实云双跑（需真实登录态，当前阻塞）。

### 9.12 配置与环境变量设计

**加载顺序**：`HIVE_HOME`（env）→ `~/.hive` 或桌面指定；`HIVE_CONFIG_FILE` 可另指配置；文件值 → 缺失用默认 → 部分键被 env 覆盖。

**21 个配置 section（快照 147 键，`contracts/config-keys.json`）**：`channels`、`judge`、`llm`、`loop`、`memory_recall`、`memory_reflection`、`model_endpoints`、`pipeline`、`provider_library`、`queen_llm`、`queen_mail`、`queen_tools`、`retention`、`sentinel`、`soul`、`top-level`、`turn_context`、`user_profile`、`vision_fallback`、`worker_llm`、`worker_tools`。

**关键默认值**：

| 域 | 键/默认 |
| --- | --- |
| 主模型 | `llm{provider,model,max_tokens,max_context_tokens,api_key/api_key_env_var,api_base,extra_body,api_keys,aux_max_tokens,use_*_subscription}`；缺省模型 `gpt-4o-mini`；缺 key 时 chat 503 |
| 记忆 | `memory_reflection{every_turns=6,long_every=4,model=worker}`；`memory_recall{mode=index,wait_seconds=10}`；`memory_timeline=false` |
| Soul | `soul.queens.<id>{enabled,mode=review,hour=4,max_edits=5,bootstrap_edits=30,sources,include/exclude_titles,bootstrap_memories,session_chars=12000,message_chars=400,model=queen}` |
| Queen Mail | `enabled,queens[],groups{},group_limit_mode=per_send,daily_limit=100,max_depth=8,max_parallel_turns=2,claude_code{}` |
| Sentinel | `classify_after_seconds=300,max_nudges_before_escalate=5,escalate_when_ui_attached=false` |
| Flags | `adaptive_tool_budget=true,email_senders=false,memory_timeline=false,stall_check=false`（`/api/config/features`） |
| 循环 | `loop.max_tool_result_chars=30000`；`HIVE_MAX_ITER` 可压 Queen 回合数 |
| 浏览器 | `gcu_enabled`、`gcu_viewport_scale`（0.1–1.0，默认 0.8） |
| 保留 | `retention` 三档 janitor |

**环境变量（快照 133，`contracts/env-vars.json`）**：核心 `HIVE_HOME`、`HIVE_CONFIG_FILE`、`HIVE_API_KEY`、`OPENAI_API_KEY`/`OPENAI_BASE_URL`/`OPENAI_API_BASE`、`ANTHROPIC_API_KEY`/`ANTHROPIC_API_BASE`/`ANTHROPIC_BASE_URL`、`HIVE_CREDENTIAL_KEY`、`HIVE_MAX_CONCURRENT_WORKERS`、`HIVE_MAX_ITER`、`HIVE_ADAPTIVE_*`、`HIVE_PYTHON`、`HIVE_RETENTION_*`、`HIVE_CLOUD_BASE`/`HIVE_CLOUD_JWT`、`HIVE_BROWSERBRIDGE_*`、`HIVE_DESKTOP_MODE`/`HIVE_DESKTOP_PARENT_PID`/`HIVE_DESKTOP_TOKEN`、`HIVE_NO_FILE_LOG`、`HIVE_DEBUG_EVENTS`、`HIVE_*_TIMEOUT_SECONDS`、`HIVE_TASK_REMINDER_*`、`HIVE_RESOURCE_*`、`HIVE_SESSION_COST_LIMIT_USD`、`HIVE_LME_*`（评测）等。

**常见坑**：`max_context_tokens` 不等于模型窗口（未知模型回退 32k/180k）；`tool_call_budget=0` 表示禁用软/硬预算；`grace_iterations=0` 关闭宽限；`HIVE_MAX_ITER` 破坏 Queen 永远在线语义；`memory_recall.mode` 对运行中会话下一条消息生效；`stall_check` 需 judge；Sentinel 按 Colony opt-in；`rate_limits` 只约束调用限速器的代码；`HIVE_CREDENTIAL_KEY` 丢失不可读 `.enc` 被自愈删除；`HIVE_DESKTOP_TOKEN` 只保护 HTTP。

### 9.13 限制与配额总表（必须实现为有界）

| 维度 | 限制 | 可调 |
| --- | --- | --- |
| 单回合工具 | Queen 硬停 150 / Colony 500 / Worker 90 | 部分（Worker 软预算/生命周期；hard_multiple 锁定） |
| 生命周期工具 | Worker 200 | Queen 覆盖 0–2000 |
| 回合数 | Worker 3+1 | Queen 覆盖 1–1000 |
| 内容大小 | 工具结果 30k；输出值 2k；用户消息 100k | 配置/覆盖 |
| 历史图片 | 2 张 | 代码 |
| 并发 Worker | 4 | `HIVE_MAX_CONCURRENT_WORKERS` |
| Playbook 并发 | 8 / 硬上限 32 | env/meta |
| 单 Playbook 运行 | 无墙钟上限（脚本/Worker 超时约束） | — |
| 工具并行只读 | 10 | 代码 |
| 单工具超时 | 60s；`browser_` 180s | 代码 |
| MCP 结果/后台工具 | 240s / 235s | env/代码 |
| Tracker | 单次 SQL ≤20 语句；变更日志 10k；快照 50ms 预算 | 代码 |
| 记忆 | 200 文件 × 4KB/作用域 | 代码 |
| 技能扫描 | 深度 4、2000 目录、单名≤64、描述≤1024 | 代码 |
| Queen Mail | 100 封/天，深度 8 | 配置 |
| Sentinel | 5 次 nudge 后升级 | 配置 |
| 报告包 | 单文件 256MiB、总 1GiB | 代码 |
| 会话列表/历史 | 1MB 反向 tail、64KB 字段截断、20s 读超时、历史游标分页 | 代码 |
| 请求执行器 | 32 worker（`HIVE_REQUEST_EXECUTOR_MAX`） | env |
| 日志 | 20MiB×3 轮转 | 代码 |

### 9.14 安全模型与威胁边界

**信任边界**：

| 边界 | 风险 | 设计控制 |
| --- | --- | --- |
| 本地 HTTP | 无认证若绑定 0.0.0.0 会暴露工具/凭据能力 | 默认 127.0.0.1；对外必须加反代/认证；`HIVE_DESKTOP_TOKEN`；`/api` 点段防护 |
| 文件系统 | 路径穿越/符号链接逃逸（附件、导入、报告、工作区根） | 根约束 + realpath/拒绝符号链接 + 文件名净化 + 大小上限 |
| 出站网络 | SSRF/私网/metadata/DNS rebinding | `netguard`（校验地址即拨号地址）+ 工具策略 |
| Tracker SQL | 逃逸到其他库/破坏框架表 | denylist（ATTACH/PRAGMA/VACUUM/REINDEX/load_extension）、`_` 表保护、只读 SELECT 自省、语句数上限 |
| 凭据 | 泄露到日志/聊天/配置/报告 | 加密存储、index 无 secret、工具只写不读、报告包 8 类脱敏、`hive-cred` 现取 |
| 技能 | 不受信仓库代码/指令自动加载 | 项目技能默认不信任、git remote 校验、持久化信任、交互确认、headless 显式开关 |
| MCP 子进程 | 继承用户权限、恶意工具描述/结果 | 显式注册/启用、max_tools、allowlist、健康检查；不宣称沙箱 |
| 浏览器桥 | 操作用户真实登录账号、提示注入 | 扩展/桥只绑回环、profile 隔离、行为约束技能、用户授权目标、Worker 独立标签组 |
| 渠道/Queen Mail/外部 Agent | 外部消息唤醒高权限 Agent、两个 Agent 无限回信 | 显式启用/participants、daily_limit、max_depth、HMAC token、最小 env、bypassPermissions 警示 |
| Playbook | 全权限脚本 | 明确“不是沙箱”；来自 Queen/用户；路径与文件权限沿用 OS |
| OS 权限 | 能力上限=运行用户 | 文档明示；建议隔离账户/容器运行；不引入虚假隔离声明 |

**已知安全修复记录**：附件读写 symlink 逃逸、任务体无限流、`/api` 点段 307；`govulncheck` 0 OSV（go1.26.11）。

### 9.15 可观测性、保留与运维设计

- **日志**：`logs/hive-server.log`（20MiB×3，`HIVE_NO_FILE_LOG` 非空关闭）；运行日志 L1/L2/L3；LLM 调试 `llm_logs`；`HIVE_DEBUG_EVENTS` 全局事件 JSONL。
- **事件/统计**：每会话 `events.jsonl`；`/api/sessions/{id}/stats`、`/api/health`、`/api/health/resources`、`/api/runtime-logs`、`/api/startup-status`。
- **诊断包**：`POST /api/sessions/{id}/report-bundle`（脱敏凭据、保留正文、限制大小、manifest/SHA-256/`user_report.json`）。
- **Janitor**：tier-1 过期日志、tier-2 完成 Worker 深清理、tier-3 Queen 卫生与存档；安全上下文（server marker、锁文件）；默认 dry-run；`retention` 配置；报告 `GET /api/maintenance/janitor/report` 与 `hive janitor status`。
- **备份**：`$HIVE_HOME` 目录级备份；cloud 提供备份/恢复/校验脚本与演练；恢复后健康检查。

### 9.16 质量保证与验收门禁设计

**17 道 `make ci` 门禁**（以 Makefile 为准）：

```
fmt-check · gofumpt-check · vet · staticcheck-check · deadcode-check · gosec-check · deps-check ·
test · cross（六平台） · parity · parity-targets · wiring-check · compat-check（C1–C13） ·
consistency-matrix-check · coverage-registry-check · consistency-evidence-test · arch-check
```

- **Parity 注解**：每个 `func TestXxx` 注释块声明 `// Parity: <上游测试/符号>` 或 `// Parity-exempt: <理由>`；`scripts/check_parity.sh` 与 `check_parity_targets.sh` 双退出码 0；引用必须指向真实存在文件/符号（含生产代码引用）。快照示例：1.0.27 测试 5,756、refs 6,274、QC 9/9、compat 12/12/13。
- **契约冻结**：`contracts/*.json` 由生成器/校验器维护（openapi/asyncapi/api-routes/api-proto/tool-definitions/tool-capture-meta/config-keys/env-vars/storage-fields/event-taxonomy/cli-surface/module-inventory/invariants/queen-profile/worker-profile/worker.schema/channel-plugin-protocol/env-parse-vectors/...）；`make compat-check` 校验漂移并拒绝未登记差异。
- **不变量注册表** `contracts/invariants.json`：surface（CLI/HTTP/WS/storage/...）× level（hard/scoped/candidate）× status（aligned/partial/not_frozen/unverified），每条带 evidence 与 check 命令。
- **架构门禁**：`make arch-check` 校验 7 个生成物一致；`internal/quality` 以 go test 强制 import 边界与仓库卫生（如注释棘轮、死代码）。
- **双跑与 e2e**：`e2e/`（`-tags e2e`）；`docs/e2e-assets/**` 证据；`go-hive/scripts` 与根 `scripts/` 提供真二进制+真 HTTP 冒烟（13 项）、浏览器真实 Chrome e2e、配置热切换、stall-check、vision caption、playbook 逐字对照、cloud L2 冒烟等。
- **QC**：`scripts/qc_check.py --full --smoke`（9/9，含制品/cgo/口径/回归/冒烟）。
- **发布**：`scripts/release.sh` 产六平台归档 + SHA256SUMS；`install-verify` 17 PASS/0 FAIL/1 SKIP；许可/第三方清单随包；`make vulncheck`（离线退出码 3=UNVERIFIED 不冒充通过）。

---

## 10. 复刻实施手册

### 10.1 环境与依赖（主模块 go-hive）

- Go **1.26.11**；`CGO_ENABLED=0`；离线构建 `GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod`。
- 直接依赖（`go.mod` 快照）：`modernc.org/sqlite v1.60.1`（纯 Go SQLite，驱动名 `sqlite`）、`gopkg.in/yaml.v3 v3.0.1`、`github.com/mattn/go-isatty v0.0.24`、`github.com/ebitengine/purego v0.11.3`（声明预留）、`github.com/go-rod/rod v0.116.2` + `go-rod/stealth v0.4.9`（浏览器/渲染）、`github.com/go-sql-driver/mysql v1.8.1`、`github.com/odvcencio/gotreesitter v0.57.0`。
- 前端：Node + npm（Vite 6/React 18）；`frontend/package.json` 锁定依赖；可选 `npm run build`。
- Playbook Python 模式：外部 `python3`（`HIVE_PYTHON` 可指定），二进制不链接 Python。
- 独立 module：`go-hive-cloud`（stdlib + sqlite）、`browserbridge`（**零外部依赖**）、`wxbot_channel`（Python ≥3.9 + `wechatbot-sdk>=0.3.0`）。

### 10.2 构建与运行（复现步骤）

```bash
cd go_hive/go-hive
go mod download                      # 首次需要网络预热
make test                            # 离线测试
make build                           # 构建 dist/hive
make ci                              # 完整 17 道门禁
make embed-ui                        # 构建前端并嵌入（-tags embed_ui → dist/hive-embed）
make cross                           # 六平台交叉编译

# 运行
HIVE_HOME=/tmp/hive-home ./dist/hive serve --host 127.0.0.1 --port 8787
curl -s http://127.0.0.1:8787/api/health
# 浏览器打开 http://127.0.0.1:8787/

# 其他二进制
go build ./cmd/hive-cred ./cmd/hive-browser ./cmd/hive-longmemeval
cd ../browserbridge && go test ./... && go build ./cmd/browserbridge
cd ../go-hive-cloud && go test ./... && go build ./cmd/hive-cloud
```

**Make 目标（快照 53 个）**：`test/test-v/vet/fmt-check/gofumpt-check/staticcheck-check/deadcode-check/gosec-check/deps-check/lint/build/embed-ui/cross/race/parity/parity-targets/consistency-matrix(-check)/coverage-registry-check/arch-check/compat-check/wiring-check/ci/vulncheck/install-verify/refactor-freeze/tool-contract-check/cli-surface-check/...`；以 `make help` 为准。

### 10.3 复刻顺序与里程碑（建议路线）

| 里程碑 | 交付 | 完成判据（DoD） |
| --- | --- | --- |
| **M0 工程地基** | 模块骨架、`atomicfs`、`hivehome`、`hiveclock`、`hiveconf`、`version`、日志、目录权限 | 目录布局/权限测试；离线构建通过 |
| **M1 数据与配置契约** | `contracts` 冻结、config/env 读取、storage v2/v3 迁移、session 目录解析、凭据模型与加密存储（Fernet 互读） | 契约测试；Python↔Go 凭据互读；迁移幂等 |
| **M2 基础能力** | `llm`（HTTP 传输/流/重试/槽位/目录）、`tools` 注册表/分层/执行器、`builtin`、`skills`、`memory`、`soul`、`eventbus`、`tasks`、`question` 等 | 库层测试全绿；对等注解；不变量登记 |
| **M3 执行内核** | `agentloop` 全量：turn、流事件、工具批处理、压缩、预算、停泊/恢复、judge、ReminderHub、doom loop、stall、成本 | 单测+e2e；Stop/恢复/预算/提醒契约 |
| **M4 编排与自治** | `colony`（worker 池/报告/恢复/自适应预算）、`playbook`（Go 原生 + Python 外部解释器）、`triggers`、`sentinel`、`queen` 档案/提示、`host` | 真实 serve e2e：派工→报告；playbook 收敛/死信；trigger 唤醒；Sentinel 分类 |
| **M5 传输与前端** | `server` 路由族（181 路径/226 操作）、SSE、ChatRuntime、webhook、trigger runtime、sentinel runtime、凭证表单、附件、报告包、导入导出；React Dashboard 全页面 + embed | 路由契约；SSE 帧；真 HTTP 冒烟；Dashboard `/` 与 assets 200；移动端适配 |
| **M6 工具生态** | 103 集成模块/863 action、MCP（注册表/连接池/CLI 模式）、nativehttp/netguard、ratelimit、code intelligence、vision fallback、charts、senders | 安装器去重与目录测试；假上游工具证据；未验证项显式声明 |
| **M7 浏览器与外部接入** | `browserbridge` + 扩展 + `hive-browser` + 浏览器工具；Channels（stdio + Python 桥 + wxbot）；Queen Mail（点对点/分组）；Claude Code Queens；ACP（选配）；MCP Apps | 真实 Chrome e2e；渠道协议测试；真实 Queen Mail/Claude 验证；MCP Apps 检查器 |
| **M8 云与运维** | `go-hive-cloud`（auth/global-db/inbox/crm/messages/deploy）、janitor、资源健康、诊断包、备份演练 | L1/L2 证据；部署脚本演练；Janitor 测试 |
| **M9 CLI/SDK/分发** | CLI 全命令树（help 对等）、`hive-cred`、`hive-browser`、SDK 外观、release.sh 六平台归档 + SHA256SUMS + install.sh + 许可文件 | CLI 双跑；归档校验；安装/升级/回滚演练；`hive --version` |
| **M10 收尾与发布** | `make ci` 全绿；`qc_check --full --smoke`；发布说明/CHANGELOG/支持矩阵/缺口台账；独立验证 | 门禁退出码 0 + 可复现证据 |

> 实施原则：先用真实测试钉住上游可观察行为，再改实现；不允许“改测试让实现变绿”。每个里程碑更新契约与不变量，未验证项必须显式写“未验证”，不得以门禁全绿冒充行为对齐。

### 10.4 契约冻结清单（复刻前先读/先建）

| 文件 | 作用 |
| --- | --- |
| `contracts/openapi.json` | HTTP API 路径/方法/字段/状态码（181 路径/226 操作） |
| `contracts/api-routes.json`、`api-proto-check.json` | 路由对照与漂移 |
| `contracts/asyncapi.json`、`event-taxonomy/` | SSE/事件与 Go 扩展允许清单 |
| `contracts/tool-definitions.json`、`tool-capture-meta.json`、`tool-types.proto` | 工具 name/description/schema 逐字 |
| `contracts/config-keys.json`、`env-vars.json`、`env-parse-vectors.json` | 配置键/环境变量/解析向量 |
| `contracts/storage-fields.json`、`queen-profile.schema.json`、`worker-profile.schema.json`、`worker.schema.json` | 磁盘字段与档案 schema |
| `contracts/cli-surface.json` | CLI 命令树/help/退出码/defaults |
| `contracts/module-inventory.json` | 273 条模块覆盖登记 |
| `contracts/invariants.json` | 对外不变量（surface/level/status/evidence/check） |
| `contracts/channel-plugin-protocol.json` | 渠道插件协议 |
| `architecture/model.yaml`、`graph.json`、`ontology.json` | 架构/依赖/能力模型（可由脚本重建并 `--check`） |
| `go-hive-cloud/contracts/cloud-surface.json` | 云端点/SSE/WS 契约 |
| `formal/MCPAppsHost.tla` + `.cfg` | MCP Apps 宿主形式化不变量 |

### 10.5 验收测试清单（复刻完成的“硬证据”）

1. **静态与依赖**：`gofmt -l .` 无输出；`go vet ./...`；`CGO_ENABLED=0`；`import "C"` 计数 0；离线构建成功。
2. **单测/门禁**：`make ci` 退出码 0；`make race`（非必须但交付前建议）；`make cross` 六平台。
3. **Parity**：`make parity && make parity-targets` 退出码 0；无未注解测试；引用 0 missing。
4. **契约**：`make compat-check` 全过；`gen_* --check` 无漂移；`contracts/invariants.json` 无未登记差异。
5. **冒烟**：`scripts/smoke.sh` 13/13（真二进制 + 真 HTTP）；`qc_check.py --full --smoke` 9/9。
6. **核心场景 e2e**：create session → chat → transcript 落盘 → 再 chat → SSE 帧；无 key 503；run_worker 派工→`[WORKER_REPORT]`；doom-loop 升级→reply→报告；playbook Python/JSON 收敛+死信；trigger 唤醒/恢复；Sentinel 分类与升级；凭证 collect→表单→恢复 turn；附件图片/PDF 真模型（若可用）；stall-check 真假分支；配置热切换。
7. **浏览器**：真实 Chrome + 1.7.4 扩展：`hive-browser status/open/page text/evaluate/interact/snapshot/screenshot/tab`；无扩展时退出 2；control RPC 14831；空闲退出行为。
8. **渠道**：假插件协议测试；wxbot `--version` 与 `--help`/`login --json`（无 token 泄露）；Python 桥梁发现与握手。
9. **迁移**：旧 v1/v2 `HIVE_HOME` 与 Go 双跑文件数/SQLite/探针零差异；凭据双向互读；回滚 0 删除/0 覆盖；升级后健康检查 200。
10. **发布**：`release.sh` 六平台归档；`shasum -c` 全 OK；解压后 `hive --version`/`hive-cred --help`/`/`/`/api/health`/assets 200；安装脚本负向篡改拒装。
11. **云**：`hive-cloud` L1 golden 回放；L2 真客户端（globaldb/inbox/streamToken/Anthropic/CRM）；部署备份恢复升级演练；`gen_cloud_surface.py --check`。
12. **安全**：路径穿越/符号链接/附件逃逸/导入解包/报告脱敏/Tracker SQL denylist/netguard/DNS rebinding/凭据不回显 测试全绿；`govulncheck` 0 OSV（或显式 UNVERIFIED）。
13. **文档一致性**：README/支持矩阵/发布说明/CHANGELOG 与实现一致；未验证项显式标注；架构生成物与源码一致。

---

## 11. 已知差异、未完成项与风险登记

> 复刻者必须把本节当作交付清单的一部分：任何“门禁全绿”都不等于这些行已对齐。每条在目标仓库里都要有对应的台账/说明。

### 11.1 已知差异与缺口（来源：`DELIVERY.md`、`docs/support-matrix.md`、`REMAINING_MODULES.md`、设计文档）

| 项 | 状态 | 影响/处理 |
| --- | --- | --- |
| 第三方凭据类集成工具的**真实厂商调用** | 未验证（81 个需凭据模块；仅 26 个免凭据模块离线验证） | 以支持矩阵“未验证”声明为准；不得写成可用；R10 阶段不阻塞但必须显式 |
| `csv_sql` / `excel_sql` | 有意不移植（DuckDB 原生依赖） | 明确返回未知 action，不做 stub |
| `account` 别名参数在部分模块 | 保留但不生效（单凭据运行时） | 已登记；多账号依赖 Worker Profile/显式绑定 |
| 六个网络扫描器与 `risk_score` | 默认注册 | 会向模型指定目标发探测流量；调用方只能扫描已授权目标 |
| `attach_file` 多模态 | Go 已实现图片/PDF 内容块；历史差异（仅文本）已由后续版本补齐 | 仍需真实视觉模型读图与 >5MB 缩放验证 |
| MiniMax 流式 | 明确 unsupported 并回退非流式（上游 chunk 限制） | 不伪造逐 token 流 |
| Queen 与 overseer 的 conversation 存储 | 历史上是两份存储（pending/park 与 transcript 可见性已补） | 保持事件与转录一致性测试 |
| 首次进入 onboarding 弹层 | 历史上会拦截点击（需先 Begin） | 若沿用前端需回归测试 |
| `HIVE_HOME` 的 `exports/` 基准 | Python=CWD，Go=`$HIVE_HOME/exports`（D2-A 已拍板保持 Go） | 迁移文档显式声明；不静默改 |
| 图执行器（`orchestrator`） | 保留但不在 Colony 主路径 | 用于独立 Agent/旧 `agent.json` 格式；不要误当编排引擎 |
| Playbook Python 沙箱 | 不是沙箱（外部 python3 全权限；Go 原生 JSON 同步执行） | 安全声明与权限最小化；重启丢失运行中循环需按名重跑 |
| Trigger 错过的 tick | 不自动补跑，需 `resolve_missed` 决策（上游同样） | 前端握手/端点存在；产品需明示 |
| Sentinel 真实投递 | 单测注入 HTTP 覆盖；真实 Telegram/Slack 凭据未验证 | 支持矩阵标注；token 校验与状态持久化已实现 |
| Browser 工具 | 22 个 active 工具已实现并通过协议/真实 Chrome 验证；11 个 legacy 上游未注册工具不作为回退 | 逐条看 `browserbridge/PARITY.md`；未移植≠可用 |
| 渠道真实微信登录 | `wxbot_channel` 协议与 CLI 就绪；真实账号登录/长期运行验证有限 | 需真实微信 iLink 环境验证 |
| Claude Code Queen | 运行器 + 真实 `claude -p` 验证；真实模型主动 `message_queen` 联调与配置仅启动时读取为残余 | 配置改动需重启；订阅合规风险需声明 |
| ACP client / agent runner | 设计定稿并实现中（提交 WIP：acp runners）；**不在 parity 声明内** | 作为 Go 扩展选配；不得提前宣称 ACP 支持；需假 agent 测试 + 至少一个真实 adapter e2e |
| MCP Apps 宿主 | 设计定稿 + 规范检查器/形式化模型 + 路由/工具/前端组件已落地 | 按 `docs/2026-12-18-mcp-apps-host-design.md` 验收；明确不做项（externalUrl/domain/多 View 通信等） |
| 群聊（Group Chat） | 仅设计定稿，未实施 | 设计 AC1–AC6；不改动 Queen DM/Colony；复用 ChannelBackend 接缝 |
| MySQL/SQLite 集成、astanalyze roots | WIP（提交 `b0b3a906`） | 不纳入当前完成度声称；按测试与台账确认 |
| 云中继 L3 | 真实云双跑阻塞（需真实登录态） | 只声称客户端契约兼容的私有化替代；不声称内部语义一致 |
| Cloud CRM schema/claim/release、模型路由/计费/图片后端 | unknown/planned，未注册 | 不实现、不假绿；保持 `contracts/cloud-surface.json` 一致 |
| 在线 CVE 扫描 | `govulncheck` 离线时退出码 3=UNVERIFIED（不冒充通过）；1.0.27 快照 0 OSV（go1.26.11） | 有网环境复跑 |
| 代码签名/公证 | macOS notarization、Windows Authenticode 未做（需证书） | 发布说明声明 |
| 文档计数漂移 | 仓库根 `00`/`11`/`14`/`15`、`STATUS.md`、`DELIVERY.md` 为历史快照 | 以当前 `contracts/*`、`docs/support-matrix.md`、实测 `make ci` 为准；复刻时统一刷新 |

### 11.2 主要产品/技术风险

| 风险 | 说明 | 缓解 |
| --- | --- | --- |
| 提示注入导致高权限操作 | 网页、外部聊天、MCP 工具结果都可能驱动工具调用 | 渠道/人限制、技能信任门禁、工具白名单、Worker Profile 隔离、人工审批点；不宣称 OS 沙箱 |
| 能力=用户权限 | 终端工具、Playbook、浏览器桥、渠道可执行本机操作 | 独立账户/容器/最小权限运行；敏感环境隔离 |
| 权限边界依赖本地绑定 | OSS 模式无认证 | 默认 127.0.0.1；对外必须反代+认证；桌面 token 仅 HTTP |
| 提醒机制依赖提示遵从度 | 多源同点叠加可能膨胀提示，难以端到端断言 | 冷却/上限、fail-open 过滤、渲染结果测试；将提醒措辞视作契约 |
| Worker 漏写 Tracker | 写入是 Worker 自愿行为 | 报告+Tracker 双证据；Playbook converge 检查剩余行；证据追踪设计 |
| 单进程多会话资源竞争 | 大上下文、长流、多 Worker | 预算/看门狗/连接池/并发上限/请求执行器限流；超时与背压 |
| 迁移与双跑兼容 | Python↔Go 交替读写同一 home | 原子写、只增不删迁移、回滚演练、Fernet 互读、契约门禁 |
| 依赖与构建环境漂移 | 离线 module cache、Go 版本、前端构建工具 | 固定 `go.mod`/lockfile、离线 env、`release.sh` 现场构建、`--no-embed` 降级 |
| 事件/SSE 部分未接 | 不变量快照：77/77 事件但部分 emitter/frontend handler 缺失（历史快照 65 ported / 11 partial / 11 emitter missing / 2 frontend missing） | 以 `coverage-registry` 与 `sse-payload-parity` 复核，缺口登记 |

### 11.3 复刻前“不要宣称”清单

- 不要宣称“完整复刻交付”仅因 `make ci` 全绿：门禁测代码质量与移植完整性，不测每个概念机制生产可达。
- 不要宣称未验证的第三方集成/渠道/云内部语义可用。
- 不要用“事件类型存在”充当“事件已接线”；不要用单测充当真实端到端。
- 不要把 Go 扩展（ACP、Queen Mail 分组、MCP Apps、隐藏 CLI、额外路由）写成上游 parity；统一登记为 `go_extension`。
- 不要把订阅式 LLM 账号用于无人值守自动化而不提示条款/合规风险。

---

## 12. 交付形态与发布检查单

### 12.1 发布物

- 六平台归档：`hive-<version>-<os>-<arch>.tar.gz`（darwin/linux）/ `.zip`（windows），每包含 `hive`、`hive-cred`、`hive-browser`、`browserbridge`、`LICENSE`、`NOTICE`、`THIRD_PARTY_NOTICES.md`、`README.md`、`SHA256SUMS`。
- `SHA256SUMS` 覆盖归档内所有二进制与关键文件；`install.sh` 校验后安装到同一 bin 目录。
- 相关独立模块：`go-hive-cloud`（部署件：systemd/launchd/docker compose + 备份恢复升级脚本）、`browserbridge`（扩展打包脚本）、`wxbot_channel`。
- 文档集：README、支持矩阵、配置说明、CHANGELOG、发布说明、安全/隐私说明、迁移指南、缺口台账、本 PRD。

### 12.2 发布前检查单（R1–R10 口径）

| 项 | 判据 |
| --- | --- |
| R1 功能完整 | 核心概念/机制生产可达（有 e2e 或明确缺口登记），不只看编译 |
| R2 分发形态 | 六平台归档 + SHA256SUMS + 安装脚本，解压即用 |
| R3 用户文档 | 快速开始/配置/支持矩阵（未验证项显式） |
| R4 许可 | Apache-2.0 LICENSE + NOTICE + 第三方清单 |
| R5 安全 | 已知漏洞修复、govulncheck 0 OSV 或显式 UNVERIFIED；路径/网络/凭据测试 |
| R6 可靠性 | `-race` 通过、故障注入/并发修复、恢复演练 |
| R7 可观测 | 会话事件链、SSE、/stats、health/resources、诊断包 |
| R8 质量证据 | `make ci` 17 门禁、QC 9/9、冒烟 13/13、跨平台归档校验 |
| R9 发布流程 | 版本号、CHANGELOG、发布说明、tag、归档、可回滚 |
| R10 真实第三方 | 本阶段可以“未验证声明”替代；必须明示不得写成可用 |

---

## 附录 A：API 路由族索引（详细字段以 `contracts/openapi.json` 为准）

快照：181 路径 / 226 操作。按前缀分布：`/api/sessions` 47、`/api/queen` 25、`/api/colonies` 18、`/api/config` 12、`/api/credentials` 9、`/api/crm` 9、`/api/global` 7、`/api/mcp` 7、`/api/browser` 6、`/api/memories` 5、`/api/skills` 5、`/api/models` 4、`/api/sentinel` 4、`/api/colony` 3、`/api/agents` 2、`/api/claude-code-queens` 2、`/api/health` 2、`/api/maintenance` 2、`/api/messages` 2、`/api/prompts` 2、`/api/queen-mail` 2、其余单条（`/`、`/api/channels`、`/api/discover`、`/api/events`、`/api/runtime-logs`、`/api/startup-status`）。

| 族 | 代表端点（省略公共前缀 `/api`） |
| --- | --- |
| 健康/首页 | `GET /`、`GET /health`、`GET /health/resources`、`GET /startup-status`、`GET /runtime-logs` |
| 会话 | `GET/POST /sessions`、`GET /sessions/history`、`GET/PATCH/DELETE /sessions/{sid}`、`GET /sessions/{sid}/{stats,snapshot,live_tools,events,events/history}`、`POST /sessions/{sid}/chat`、`POST /sessions/{sid}/{fork,compact-and-fork,cancel-queen,presence,queen-context,record-message,reveal,report-bundle,upload-attachment}`、`DELETE/POST /sessions/{sid}/colony`、`POST /sessions/{sid}/colony/resolve_missed`、`GET /sessions/{sid}/colony/{skills,tools}`、`GET/DELETE /sessions/{sid}/reminders` |
| 会话子资源 | `GET /sessions/{sid}/tasks`（+clear-completed/unarchive）、`GET/POST /sessions/{sid}/triggers`（+`{tid}` PATCH、`run`、`activate`、`deactivate`）、`GET /sessions/{sid}/workers`（+`{wid}`、`conversation`、`reap-timeline`、`stop`、`stream`、`stop-all`）、`GET/POST /sessions/{sid}/skill-installs`（+`{req}`）、`GET /sessions/{sid}/attachment/{filename}`、`GET /sessions/{sid}/{first}/{second}`（DELETE 兼容） |
| Queen | `GET /queen/profiles`、`POST /queen/create`、`GET/POST/DELETE /queen/{qid}/avatar`、`GET/PUT /queen/{qid}/{llm,persona,soul}`、`GET/PATCH /queen/{qid}/profile`、`GET /queen/{qid}/overview`、`POST /queen/{qid}/remove` / `restore`、`POST /queen/{qid}/session`（`/new` / `/select`）、`GET/POST /queen/{qid}/skills`、`POST /queen/{qid}/skills/reload`、`PATCH/DELETE /queen/{qid}/skills/{name}`、`GET/PUT /queen/{qid}/skills/{name}/body`、`POST /queen/{qid}/skills/{name}/rename`、`POST /queen/{qid}/soul/{reflect,rollback,proposals/{pid}/decide,proposals/{pid}/probe}`、`GET/PATCH/DELETE /queen/{qid}/tools`、`GET /queen/removed` |
| Colony | `POST /colonies/{cid}/scaffold` / `rename` / `reveal`、`DELETE /colonies/{cid}`、`GET /colonies/{cid}/{active-session,sessions}`、`GET/POST/DELETE /colonies/{cid}/worker_profiles`、`GET/PATCH /colony/{cid}/tools`、`GET/PUT/POST /colony/{cid}/notifications(/test)`、`GET /colonies/{cid}/data/{tables,changes}`、`GET/PATCH /colonies/{cid}/data/tables/{table}/rows`、`GET /colonies/tools-index` |
| 导入 | `POST /colonies/import/init` / `finalize/{id}`、`PUT /colonies/import/chunk/{id}`、`GET /colonies/import/status/{id}`、`DELETE /colonies/import/{id}`、`POST /colonies/import` |
| 配置/模型 | `GET/PUT /config/{sentinel,features,memory,llm-sections,llm,provider-library,rate-limits,profile,external-skills}`、`POST /config/provider-library/apply`、`GET/POST /config/profile/avatar`、`GET /config/models`、`GET /models/overview`、`GET/PUT/DELETE /models/endpoints/{name}`（+`/models`）、`GET/PUT/DELETE /models/slots/{slot}` |
| 凭据 | `GET/POST /credentials`、`GET/DELETE /credentials/{id}`、`GET /credentials/specs`、`GET /credentials/oauth-status`、`POST /credentials/{check-agent,resync,validate-key,local}`、`DELETE /credentials/local/{id}/{alias}` |
| MCP/技能 | `GET/POST /mcp/servers`、`DELETE /mcp/servers/{name}`、`POST /mcp/servers/{name}/{disable,enable,health,mode}`、`POST /mcp/reload`、`GET /skills`、`GET /skills/scopes`、`GET /skills/{name}`、`POST /skills/{reload,upload}` |
| 记忆/Prompt/消息 | `GET /memories`、`GET/POST/PUT/DELETE /memories/file`、`GET /memories/history`、`POST /memories/restore`、`GET /memories/retired`、`GET/POST /prompts`、`DELETE/PATCH /prompts/{id}`、`POST /messages/classify` / `classify-colony` |
| Sentinel/QueenMail/Channels | `GET /sentinel/credentials`、`POST /sentinel/{slack/validate,telegram/validate,telegram/detect-chat}`、`POST /queen-mail/letters`、`GET /queen-mail/queens`、`GET /channels` |
| 事件/维护/浏览器/Agents | `GET /events/global`、`POST /crm/changed`、`POST /maintenance/janitor/run`、`GET /maintenance/janitor/report`、`GET /browser/{status,status/stream,tabs,contexts}`、`POST /browser/{tab/reveal,contexts/close}`、`GET /discover`、`DELETE /agents`、`PATCH /agents/metadata` |
| 全局数据/CRM | `GET /global/crm/status`、`GET /global/data/{tables,changes,foreign-keys}`、`POST/GET/PATCH/DELETE /global/data/tables/{table}/...`、`GET /crm/grid/schema`、`POST/GET/PATCH/DELETE /crm/grid/{entity}...`、`POST /crm/{claim,release,changed}` |
| 外部 Queen | `GET /claude-code-queens`、`GET /claude-code-queens/{qid}/conversations/{sid}`、`GET /agent-queens`、`GET /agent-queens/{kind}/{qid}/conversations/{cid}` |

**错误模型**：除 SSE/文件下载外，响应统一 JSON；错误体 `{"error":"..."}`（部分附带 `recoverable`、`code`、`required[]` 等扩展字段）；chat 不阻塞返回 200 后通过 SSE 推送输出。

## 附录 B：CLI 命令面索引

| 命令 | 子命令/参数 |
| --- | --- |
| `hive` | `serve [-h --host --port/-p --colony/-c --model/-m --open --verbose/-v --debug]`、`open`、`queen {list,show,sessions}`、`colony {list,info,delete}`、`session {list,stop}`、`chat <session_id> <message> [--server URL]`、`skill {list,install,remove,info,init,validate,doctor,update,search,fork,test,trust}`、`debugger [--session --port --logs-dir --limit-files --output --no-open --include-tests]`、`mcp {install,add,mode,run,remove,enable,disable,list,info,config,search,health,init,update}`、`janitor {run,status}`；全局 `--version`、`--model`；隐藏内部命令（如 `queen-mail-mcp`） |
| `hive-cred` | `token` / `browse` / `inspect`（`--json`、`--account alias`、`--key name`） |
| `hive-browser` | `setup / status / stop / open / navigate / reload / interact --action click/type/key/scroll/drag/screenshot/zoom/wait / select / upload / screenshot / evaluate / script / tab {list,close,activate} / page {html,snapshot,text,shadow-query,console,resize} / dialog respond / help`（全部支持 `--json`；legacy 5 动词隐藏可用） |
| `hive-longmemeval` | LongMemEval 评测入口（数据加载/切分/运行/判分，`HIVE_LME_*` 配置） |
| `hive-cloud` | `serve` / `token` / `version` / `help` |
| `browserbridge` | 常驻桥进程（`start/stop` 子命令、signals、legacy toggle）；`cmd/chromeloader` 为真实 Chrome 验证辅助 |
| `python -m wxbot_channel` | `login`（QR/HTML/URL、`--cred-path`、`--qr-output`、`--json`、`--force`、`--timeout`）、`--version` 等 |

**默认值契约**（`contracts/cli-surface.json` 快照）：`--host 127.0.0.1`、`--port 8787`、`--timeout-ms` 为签名/符号默认（Python 多处覆盖）；usage 错误统一退出码 2；详细命令/flag help 与上游 74/74 路径对齐，Go-only 扩展隐藏并登记。

## 附录 C：事件类型清单（77 个，`internal/eventbus/event_type.go`）

`client_credential_form_requested`, `client_input_committed`, `client_input_received`, `client_input_requested`, `client_output_delta`, `client_reasoning`, `colony_created`, `colony_suggestion_requested`, `constraint_violation`, `context_compacted`, `context_compaction_started`, `context_usage_updated`, `credential_provider_connected`, `credential_provider_disconnected`, `credentials_required`, `crm_changed`, `custom`, `escalation_requested`, `execution_completed`, `execution_failed`, `execution_paused`, `execution_resumed`, `execution_resurrected`, `execution_started`, `goal_achieved`, `goal_progress`, `judge_verdict`, `llm_reasoning_delta`, `llm_text_delta`, `llm_turn_complete`, `loop_state_changed`, `missed_triggers`, `node_input_blocked`, `node_internal_output`, `node_loop_completed`, `node_loop_iteration`, `node_loop_started`, `node_retry`, `node_stalled`, `node_tool_doom_loop`, `payment_required`, `queen_identity_selected`, `queen_phase_changed`, `reminder_injected`, `session_forked`, `session_snapshot`, `session_title_updated`, `skill_install_decided`, `skill_install_requested`, `state_changed`, `state_conflict`, `stream_inactive`, `stream_nudge_sent`, `stream_started`, `stream_stopped`, `stream_ttft_exceeded`, `subagent_report`, `task_created`, `task_deleted`, `task_list_reattach_mismatch`, `task_list_reset`, `task_updated`, `tool_call_completed`, `tool_call_replay_detected`, `tool_call_started`, `tool_catalog_refreshed`, `tools_config_changed`, `trigger_activated`, `trigger_available`, `trigger_deactivated`, `trigger_fired`, `trigger_removed`, `trigger_updated`, `webhook_received`, `worker_colony_loaded`, `worker_completed`, `worker_failed`。

**事件信封**：`{type, stream_id, node_id, execution_id, data, timestamp, correlation_id, colony_id, seq, run_id?}`；`stream_id` 为 `queen` 或 `worker:<id>`；写盘剥除 `data.full_request`。SSE 只对 `queen` stream 视作 client-facing；新增事件必须同步常量与 `AllEventTypes`，并按需登记前端 handler/emitter 覆盖。

## 附录 D：配置 section 与关键文件索引

- 配置 section（21）：`channels`、`judge`、`llm`、`loop`、`memory_recall`、`memory_reflection`、`model_endpoints`、`pipeline`、`provider_library`、`queen_llm`、`queen_mail`、`queen_tools`、`retention`、`sentinel`、`soul`、顶层键、`turn_context`、`user_profile`、`vision_fallback`、`worker_llm`、`worker_tools`。逐键默认值/覆盖规则见 `contracts/config-keys.json` 与 `contracts/config-support-ledger.json`。
- 环境变量（133）：见 `contracts/env-vars.json`；解析语义向量见 `contracts/env-parse-vectors.json`。
- 磁盘文件（共享 29 / Python-only 10 / Go-only 13 快照）：`configuration.json`、`meta.json`、`metadata.json`、`state.json`、`summary.json`、`result.json`、`cursor.json`、`agent.json`、`worker.json`、`colony.db`、`tracker/tracker.db`、`compaction_status.json`、`custom_prompts.json`、`events.jsonl`、`index.json`、`mcp_registry.json`、`reminder_state.json`、`skill_index.json`、`skill_installs.json`、`skills_overrides.json`、`tasks.json`、`timeline.jsonl`、`timeline_meta.json`、`tool_tiers.json`、`tools.json`、`triggers.json`、`trusted_repos.json`、`parts/<seq>.json`、`0000000000.json` 等；对照 `contracts/storage-fields.json`。
- 冻结 schema：`queen-profile.schema.json`、`worker-profile.schema.json`、`worker.schema.json`、`tool-types.proto`、`channel-plugin-protocol.json`、`api.proto`、`asyncapi.json`、`invariants.json`。

## 附录 E：源文档地图（复刻时的深挖入口）

| 主题 | 上游语义（Python 调研） | Go 实现/证据 |
| --- | --- | --- |
| 产品定位/架构 | `hive_docs/01-product-and-positioning.md`、`02-architecture.md` | `00-product-goals.md`、`architecture/model.yaml`、`README.md` |
| 执行内核 | `hive_docs/03-agent-loop.md`、`16-lifecycles-and-sequences.md`、`18-restart-recovery.md`、`20-reminder-mechanism.md`、`21-prompts-and-context.md` | `internal/agentloop/`、`11-product-requirements.md`、`12-design.md` |
| 组织/状态 | `hive_docs/04-colony-queen-worker.md`、`05-state-and-coordination.md`、`19-tracker-db.md` | `internal/colony`、`internal/host`、`internal/tracker`、`internal/eventbus`、`docs/` e2e 资产 |
| 记忆/Soul/技能 | `hive_docs/06-memory-and-soul.md`、`07-skills-and-playbooks.md`、`17-filesystem-and-persistence.md` | `internal/memory`、`internal/soul`、`internal/skills`、`internal/playbook` |
| 自治/入口 | `hive_docs/08-autonomy-and-ingress.md` | `internal/triggers`、`internal/sentinel`、`internal/channels`、`internal/queenmail`、`internal/claudecode`、`internal/acp` |
| 工具/MCP/浏览器/凭据 | `hive_docs/09-tools-mcp-browser.md`、`10-models-and-credentials.md`、`C-*.html`、`B-*.html` | `internal/tools`、`internal/mcpregistry`、`browserbridge/`（`PARITY.md`）、`internal/credentials`、`internal/llm` |
| 服务端/前端/配置/质量 | `hive_docs/11-server-api-frontend.md`、`12-configuration-and-limits.md`、`13-quality-engineering.md`、`G-*.html` | `contracts/*`、`internal/server`、`frontend/`、`internal/cli`、`Makefile`、`scripts/` |
| 交付与缺口 | `hive_docs/14-assessment-and-recommendations.md`、`15-source-map.md` | `DELIVERY.md`、`docs/support-matrix.md`、`REMAINING_MODULES.md`、`docs/CHANGELOG.md` |
| 云 | — | `go-hive-cloud/README.md`、`docs/m1-notes.md`…`m7-notes.md`、`go-hive-cloud/contracts/cloud-surface.json`、`evidence/*` |
| 新特性设计 | — | `docs/2026-12-04-queen-mail-groups-design.md`、`docs/2026-12-11-group-chat-design.md`、`docs/2026-12-18-mcp-apps-host-design.md`、`docs/acp-client-design.html`、`formal/` |

---

## 附录 F：复刻的最小可判定清单（可直接当票拆）

- [ ] 建立模块与 `HIVE_HOME` 布局（含 0700 敏感目录、原子写、配置加载与默认值）。
- [ ] 冻结 `contracts`（至少 openapi、tool-definitions、config-keys、env-vars、storage-fields、cli-surface、events、invariants）。
- [ ] 实现存储迁移链 v2→v3→colony_sessions→tracker bootstrap，幂等且可回滚。
- [ ] 实现凭据加密存储（Fernet 互读）、`hive-cred`、凭据工具/表单/预检。
- [ ] 实现 LLM Provider（OpenAI-compatible + Anthropic Messages + 流事件 + 重试/看门狗/成本/槽位/目录）。
- [ ] 实现 AgentLoop（turn、注入队列、工具批处理、预算五层、压缩、停泊/恢复、judge、ReminderHub、doom loop、stop 语义）。
- [ ] 实现工具注册表/分层/执行器与内置工具（终端沙箱、文件、http/netguard、代码智能、charts、附件/PDF/CSV、senders）。
- [ ] 实现 103 集成模块/863 action 的注册与目录测试（排除 DuckDB 两 action 并登记）。
- [ ] 实现 MCP 注册表/传输/连接池/两种模式/别名/热重载；实现 MCP Apps 宿主（按设计验收）。
- [ ] 实现浏览器桥（WS/HTTP/control、22 active 工具、上下文注册表、真实 Chrome e2e）与 `hive-browser`。
- [ ] 实现技能（六作用域、内置 12+8、信任、覆盖、热重载、write_skill、CLI）与注册表。
- [ ] 实现记忆（三作用域、反思、变更日志、召回三模式、BM25、时间线）与 Soul（证据约束、审阅、回滚、探针）。
- [ ] 实现 Colony/Worker（spawn、并发队列、报告、超时、恢复、自适应预算、Profiles、建群/锁定/fork）与 Playbook（Go/JSON + Python/stdio）。
- [ ] 实现 Tracker（schema v3、四工具、护栏、变更日志）与 Tasks/Plan。
- [ ] 实现 EventBus（77 类型、信封、日志、全局事件、SSE 契约）与 ReminderHub（9 点/15 源）。
- [ ] 实现 Trigger（timer/webhook/持久化/resolve_missed）与 Sentinel（分类、升级、三渠道、sentinel_setup）。
- [ ] 实现 Queen 档案（13）、阶段/提示/工具面；实现 Queen Mail（点对点/分组/限额/审计）与 Claude Code Queens；评估 ACP 选配。
- [ ] 实现 Channels 宿主（stdio 协议、Python 桥、wxbot）与 Turn Context。
- [ ] 实现服务端全部路由族（181 路径/226 操作）、ChatRuntime、SSE、webhook、导入导出、报告包、诊断。
- [ ] 实现 React Dashboard 全部页面 + 实时事件 + 移动端适配 + 单二进制嵌入。
- [ ] 实现 CLI（`hive`/`hive-cred`/`hive-browser`/`hive-longmemeval`）与 help/退出码对等。
- [ ] 实现 `go-hive-cloud`（auth/global-db/inbox/crm/messages/deploy）与契约自检。
- [ ] 实现 Janitor、日志三级、health/resources、runtime-logs、审计与脱敏。
- [ ] 建立 17 道 CI 门禁、parity 注解门禁、双跑/e2e 证据与 QC/冒烟/发布脚本。
- [ ] 完成六平台归档、SHA256SUMS、install.sh、许可与发布说明；演练迁移/升级/回滚。
- [ ] 登记所有已知差异与未验证项，更新支持矩阵与不变量注册表，完成独立复核。

> 本文档结束。复刻过程中若与 `contracts/*.json` 或 `architecture/model.yaml` 冲突，以当前源码 + 冻结契约 + `make ci` 实测为准，并同步修订本文。
