# 核心存储与 Skill 目录规范一致性审计

- 时间：2026-11-25
- 基线：HEAD `f293fa108`；Python `core/framework/**`（1.0.15）↔ Go `go_hive/go-hive/internal/**`
- 范围：`queens/`、`colonies/`、sessions、`tracker.db`、`colony.db`、`memories/`、skills、清理/保留、迁移、原子写
- 已有证据沿用：`docs/storage-contract-diff.md`、`contracts/storage-fields.json`、`docs/storage-compat/*`；本文只补“创建/使用/清理/生命周期”与 skill 扫描面。
- 标记：✅ 一致；◐ 有已登记/低风险差异；⚠ 未闭环差异。

## 0. 结论

**数据面（字段、SQLite schema/行、迁移、跨实现互读）是可信的**：v1/v2/colony-fork 三组双跑文件数与内容一致，JSON 字段差 0，SQLite schema/行差 0，凭据 `.enc` 双向可读。

**生命周期面不完全一致，主要是“何时创建、创建成什么形态、临时目录怎么收”**：

| 面 | 判定 | 主要差异 |
|---|---|---|
| 迁移与字段 | ✅ | v2/v3/colony_sessions 双跑一致；启动链已接 |
| queens 目录 | ◐ | 默认 queen profile 的**懒创建写非原子**（Python 原子） |
| colonies 目录 | ✅ | scaffold 只写 metadata+worker；软删/清空/vacate/清理一致 |
| session 目录 | ◐ | Go 创建时预建 5 个空子目录，Python 首次写入才建 |
| tracker.db | ✅ | v3 DDL/触发器/PRAGMA/行一致；随 colony purge 删除 |
| colony.db | ✅ | `playbook_runs` schema/行一致；首次记录时创建 |
| memories | ✅ | 作用域目录、`log.jsonl`、retire/restore、200 文件/4KB 一致 |
| skills 扫描 | ◐ | 扫描根/顺序/限制一致；**内置 skill 的 location 是随机临时目录**，且无机器契约 |
| 清理/保留 | ✅ | 三档、墓碑、归档、锁、空会话清理一致（已登记例外） |
| 原子写 | ◐ | `atomicfs` 与 `atomic_write` 等价；有一处孤例未用原子写 |

## 1. 目录与文件生命周期

### 1.1 `$HIVE_HOME` 顶层

| 项 | Python | Go | 判定 |
|---|---|---|---|
| 目录创建 | 按功能懒创建 | `hivehome.EnsureDirs` 启动预建 10 个目录（queens/colonies/memories/credentials/mcp_registry/secrets/cache/event_logs/tool-artifacts） | ◐ 空目录差异 |
| serve 启动新增文件 | `logs/hive-server.log`、`secrets/credential_key`、`credentials/metadata/index.json`、`maintenance/server.lock` | `mcp_registry/config.json`、`maintenance/server.lock`；前三个懒创建 | ◐ 见 F3 |
| `failed_requests/` | 常量存在，扫描未见生产写入 | 未建；retention 视为可清理目录 | 低 |
| `registry_cache/` | skills registry 懒建 | skills registry 懒建 | ✅ |
| `llm_logs/`、`compaction_log/`、`tool-artifacts/` | 懒建 | 懒建（EnsureDirs 只建 tool-artifacts） | ✅ |

### 1.2 `queens/<queen_id>/`

| 项 | 一致性 | 说明 |
|---|---|---|
| 目录创建 | ✅ | 懒创建；`profile.yaml` 首次加载时 materialize |
| `profile.yaml` | ◐ | 字段/内容一致；**Go 懒创建用 `os.WriteFile` 非原子**，Python 用 tempfile+fsync+replace |
| `catalog.json`（removed 列表） | ✅ | 两侧同名同语义；移除只打标记，保留文件 |
| `sessions/<sid>/` | ✅ | DM 会话；布局同 session |
| `skills/`（queen_ui） | ✅ | 扫描根一致 |
| `skills_overrides.json` | ✅ | 每 queen 的覆盖/墓碑；API 双跑覆盖 |
| `soul/`（soul.json/history/proposals/log.jsonl） | ✅ | 路径与文件集一致 |

### 1.3 `colonies/<name>/`

| 文件/目录 | 何时创建 | 两侧一致 | 说明 |
|---|---|---|---|
| `metadata.json` | scaffold | ✅ | Go 原子写 0600；Python 直写 0644（登记 SC-04） |
| `worker.json` | scaffold | ✅ | 同上 |
| `tools.json` | 保存工具配置时 | ✅ | API 写-读-再写双跑 0 字段差 |
| `triggers.json` | 创建触发器时 | ✅ | 同上 |
| `skills_overrides.json` | UI 覆盖时 | ✅ | |
| `skills/` | 首个 colony skill 写入时 | ✅ | 不再由 scaffold 预建（A17 已闭） |
| `tracker/tracker.db` | `ensure_tracker_db` / 首次读 | ✅ | v3 schema/触发器一致；`data/` 旧路径已迁移 |
| `colony.db` | 首次 `record_playbook_run` | ✅ | `playbook_runs` 表一致 |
| `playbooks/` | 首次写 playbook | ✅ | Go 写 `.play.json`，同时读 Python `.play.py`；Python 不读 `.play.json`（单向，登记） |
| `seed_conversation/` | fork 时 | ✅ | fork 快照；迁移产物一致 |
| `queens/<q>/sessions/<sid>/` | colony queen 会话 | ✅ | 迁移与运行期一致 |
| `workers/<session_id>/` | worker 启动 | ✅ | 含 `result.json` 墓碑、`meta/tasks` 保留 |
| `legacy_fork_snapshots/` | 迁移 | ✅ | 双跑文件集一致 |
| `runs/` | — | ✅ | Go 旧 scaffold 已移除 |

**清理**：软删只写 `metadata.deleted=true`；`vacate_soft_deleted_colony` 把 `colonies/<id>` 与 `agents/<id>` 改名为 `<id>.deleted.N`；`?purge=true` 才 rmtree 两个目录（含 tracker/colony.db）。两侧逐项一致。

### 1.4 会话目录

两侧统一形态：

```
<session>/
├── state.json
├── conversations/{meta.json,cursor.json,parts/0000000000.json,partials/}
├── artifacts/
├── checkpoints/{index.json,cp_*.json}
└── logs/{summary.json,details.jsonl,tool_logs.jsonl}
```

| 项 | 一致性 | 说明 |
|---|---|---|
| 目录/文件名/part 命名 | ✅ | `session_YYYYMMDD_HHMMSS_<8hex>`，`%010d.json` |
| state/cursor/meta 字段 | ✅ | 字段级双跑 0 差异（`is_skill_content` 已双向补齐） |
| 预创建空目录 | ◐ | Go `session.Store.Create` 预建 parts/partials/artifacts/checkpoints/logs；Python 首次写入才建（F4） |
| 清理 | ✅ | stop；history delete 停止后 rmtree；空会话清理；retention tier 3 |
| 符号链接删除防护 | ✅ | 两侧均拒绝 rmtree symlink（Go 显式 Lstat） |

### 1.5 `memories/`

| 作用域 | 路径 | 一致性 |
|---|---|---|
| global | `memories/global/` | ✅ |
| colony | `memories/colonies/<colony_id>/` | ✅ |
| queen | `memories/agents/queens/<queen_id>/` | ✅ |
| worker/agent | `memories/agents/<agent_name>/` | ✅ |

- 每作用域 `log.jsonl`、`timeline.jsonl`、`timeline_meta.json`；文件名 slug、frontmatter（name/description/type/author/learned/confirmed）、200 文件/4KB 上限一致。
- 清理：`retire` 删除正文并追加 `log.jsonl`；`restore` 从 log 恢复；两侧一致。

## 2. Skill 目录规范与扫描面

### 2.1 扫描的目录（低 → 高优先级，后者覆盖前者）

| 优先级 | scope | 扫描根 | 说明 |
|---:|---|---|---|
| 0 | framework | Python：`core/framework/skills/_default_skills/`；Go：嵌入的 `_default_skills` 展开到 `$TMPDIR/hive-sk-*/_default_skills/` | 随包内置、常开 |
| 1 | preset | 同上 `_preset_skills/` | 默认关闭；按 queen profile / colony 内存启用 |
| 2 | user | `~/.agents/skills/` → 每个 `external_skills` 条目 → `$HIVE_HOME/skills/` | 同一 scope 内 Hive 专属路径最后扫、覆盖 cross-client |
| 3 | queen_ui | `queens/<queen_id>/skills/` | 每 queen UI 技能 |
| 4 | colony_ui | `colonies/<colony_id>/skills/`、`colonies/<colony_id>/.hive/skills/`（legacy） | colony 覆盖 queen |
| 5 | project | `<project>/.agents/skills/`、`<project>/.hive/skills/` | 最高 |

扫描规则（两侧一致）：
- 递归深度 ≤ 4；每 scope 最多 2000 个技能目录；目录项按名称排序。
- 跳过 `.git`、`node_modules`、`__pycache__`、`.venv`、`venv`、`.mypy_cache`、`.pytest_cache`、`.ruff_cache`。
- 一个目录若有 `SKILL.md` 即为技能，不再向下递归；符号链接目录会被跟随（`~/.agents/skills/ego-browser -> ...` 可被发现）。
- 同名冲突**后扫描者胜出**；`queens/<id>/skills_overrides.json` 是覆盖/墓碑存储，不是扫描根。

### 2.2 差异

**F1（中高）：内置 skill 的 `location` 是随机临时路径。**
- Go `internal/skills/discovery.go:54-98` 用 `//go:embed` + `os.MkdirTemp("", "hive-sk-")`，每次进程启动生成新的随机根。
- `skill.Location` 会进入：系统提示的 `<available_skills><location>`（`internal/skills/catalog.go:118-133`）、`/api/skills`（`routes_skills.go:320,566,830,899`）、`hive skill list`（`cli/skill.go:299,327`）。
- Python 扫描包目录（`core/framework/skills/discovery.py:114-127`），`location` 是稳定包路径（`catalog.py:155` 渲染）。
- 后果：模型看到的 skill 位置每次启动都变；与 Python 不一致；TMPDIR 下每个 Go 进程留一个 `hive-sk-*`，进程不清理。
- 建议：把嵌入资源展开到稳定目录（如 `$HIVE_HOME/cache/skills/<bundle-hash>/`，版本变化时替换并清理旧版），或对内置 skill 渲染逻辑位置（如 `bundled://_default_skills/<name>`），真实路径只用于内部读取；补一条 catalog golden 断言内置 location 稳定。

**F8（中）：没有机器可读的 skill-discovery 契约。**
- `docs/skill-discovery.html` 已指出：没有 `contracts/skill-discovery.json`，也没有测试断言文档/常量与 `discover()` 一致。
- 现状靠两侧代码各自维护；新增 scope 或改优先级不会触发门禁。
- 建议：新增契约（scopes/roots/priority/limits/skip_dirs/last_wins），两侧各一条对位测试。

## 3. 清理、保留与锁

| 对象 | 创建 | 清理/生命周期 | 一致性 |
|---|---|---|---|
| queen | 懒 materialize profile | 移除只打 `catalog.json` removed 标记，文件保留 | ✅（写原子性见 F2） |
| colony | scaffold | 软删 → vacate `.deleted.N` → purge rmtree | ✅ |
| DM/colony session | state + 会话树 | stop；history delete rmtree；空会话清理；retention tier 3 | ✅（预建空目录见 F4） |
| worker session | `workers/<sid>` | retention tier 2：先写 `result.json` 墓碑（含 `_janitor`），再删 transcript/归档；保留 meta/tasks | ✅ |
| memory | 懒建 | retire 删正文+log；restore 从 log 回放；只读历史 | ✅ |
| 调试日志 | 懒建 | tier 1 直接删；打开句柄保护 | ✅ |
| 迁移标记 | `.migrated-v2`、`.migrated-v3`、`colonies/.migrations/colony_sessions_v1` | 幂等；持久保留 | ✅ |
| 锁 | `maintenance/server.lock`、`janitor.lock`、session lock | TTL；只清自己 pid；离线在线互斥 | ✅ |

已登记例外：权限（Go 更严）、时间戳 `+00:00` vs `Z`、JSON 排版/键序、`provider_id` null vs `""`、三级运行日志的 5 条形态差。

## 4. 其他未闭环/单向项

| # | 项 | 影响 | 状态 |
|---|---|---|---|
| F2 | Go 懒创建默认 queen `profile.yaml` 用 `os.WriteFile`（`internal/queen/profiles.go:354-365`），Python 原子写 | 崩溃可能留下截断 profile；Python 注释明确防这一点 | 未修 |
| F3 | 启动创建面不同（Go 预建 10 目录；Python serve 写 log/key/index；Go serve 写 mcp_registry/config.json） | 新 home 树不同；空目录；无数据丢失 | 未登记为生命周期差异 |
| F4 | Go 新会话预建 5 个空子目录，Python 懒建 | 目录树差异；扫描/大小统计可见 | 未登记 |
| F5 | `$HIVE_HOME/sessions/<sid>/attached_credentials.json` 仅 Python 写（`credential_tool.py:311`），Go 无读写 | 切换运行时时 attached credential 状态丢失 | 已登记（SC-08 不兼容） |
| F6 | `.play.json` Go 写、Python 不读；`runs.jsonl` Python 写、Go 只读 | 切回 Python 后 Go playbook 不可见；Go 不写 run 记录 | 已登记（SC-08 单向） |
| F7 | `08-storage-and-data.md` 把 `tools.json`/`triggers.json`/`playbooks/`/`seed_conversation/` 画在 colony 树里，易被读成 scaffold 全建；`queens/<id>/skills`、`memories/agents/...`、Python 的 `$HIVE_HOME/sessions/` 未画 | 维护者误判创建时机 | 文档漂移 |

## 5. 建议优先级

1. **F1**：内置 skill 稳定 location + 清理临时根；补 catalog 断言。这是唯一“模型可见且每次启动都变”的项。
2. **F2**：默认 queen profile 改用 `atomicfs.WriteFile`。
3. **F8**：补 `contracts/skill-discovery.json` 与两侧对位测试。
4. **F3/F4**：明确“启动预建 vs 懒建”口径；要么对齐目录集，要么在 08 文档标注“按需创建”。
5. **F5/F6**：决定 attached credentials 是否移植；为 `.play.json` 提供导出/转换或明确单向。
6. **F7**：把 08 的 colony 树拆成“scaffold 必建 / 功能按需建”两栏，并补 queen_ui、memory、Python `sessions/` 路径。

## 6. 验证边界

- 复用既有双跑证据（迁移/字段/SQLite/凭据/权限/API 级 sidecar），本轮补的是代码级创建/清理路径与 skill 扫描面。
- 未运行：真实磁盘故障注入、跨进程并发写、Windows 权限、真实 TMPDIR 清理行为、前端对 `location` 的展示回归。
