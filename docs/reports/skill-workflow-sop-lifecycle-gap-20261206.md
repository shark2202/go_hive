# Workflow/SOP 沉淀与 Skill 生命周期缺口报告

- 日期：2026-12-06
- 范围：go_hive 本地运行时（`go-hive/`）、Skill / Playbook / Colony Worker 相关代码与文档
- 性质：**只读评审报告**。未修改任何代码、配置、测试或既有文档，未扩展功能。
- 结论：**“安装/生成/使用”已具备；“生产—评审—版本—弃用—归档—度量”的生命周期治理未闭环。**

---

## 1. 结论摘要

当前 Skill 体系已经覆盖：

1. **安装**：CLI / UI / 全局安装审批；
2. **生成/创建**：Queen `write_skill` 与人类 UI 创建；
3. **校验/测试/信任**：`hive skill validate`、`hive skill test`、`hive skill trust`；
4. **使用**：Skill catalog、`skill_view` / `list_skills`、`allowed_tools`、trust；
5. **停用/删除**：`enabled=false`、`all_defaults_disabled`、DELETE 路由、`hive skill remove`。

缺口不在“有没有入口”，而在“生命周期是否闭合”：

- 没有 Skill 版本号、diff、历史、回滚；
- queen/colony 级没有评审/批准记录；只有 global 安装需要人批准；
- 没有 `deprecated` 状态、弃用原因、替代 Skill、宽限期；
- 删除是物理删除/停用，没有归档/恢复/保留历史；
- 没有使用度量（加载次数、成功率、失败原因、被哪些 Worker/会话使用）；
- 没有从 pilot / Tracker 成功证据自动生成 SOP 草稿的流程；
- 没有正式的 promote/demote（queen/colony ↔ global）。

一句话：**“能不能用”已经具备；“怎么治理地生产、演进、下架”还没有闭环。**

---

## 2. 当前已有能力（代码事实）

### 2.1 安装

| 入口 | 行为 | 代码锚点 |
| --- | --- | --- |
| `hive skill install <name>` | 从已安装/注册技能安装 | `internal/cli/skill.go` |
| `hive skill install --from <git-url>` | 从 git URL 安装 | 同上 |
| `hive skill install --pack <pack>` | 从 pack 安装 | 同上 |
| UI 上传 | 上传 `SKILL.md` 及文件 | `internal/server/routesskills/routes_skills_upload.go` |
| `global` scope 安装请求 | Queen 提案 → 用户批准/拒绝 → 安装 | `internal/skills/install_requests.go`、`routes_skills_installs.go` |

`global` 安装不会直接写共享目录，而是生成持久化请求，用户批准后才写入；关闭对话框不等于拒绝。

### 2.2 生成/创建

| 入口 | 行为 | 代码锚点 |
| --- | --- | --- |
| Queen `write_skill(scope=queen)` | 写 Queen 自己的技能目录 | `internal/skills/agent_tools.go` |
| Queen `write_skill(scope=colony)` | 写 Colony 技能目录，后续 Worker 可见 | 同上 |
| Queen `write_skill(scope=global)` | 生成安装请求，等待人工批准 | 同上 |
| 人类 UI 创建 | `POST /api/queen/{id}/skills` | `internal/server/routesskills/routes_skills.go` |
| 人类编辑/改名 | `PATCH` body / rename | 同上 |

约束：

- Queen 不能覆盖用户手写的技能（user-created provenance 不可替换）；
- `write_skill` 支持 inline 与 `source_path` 两种模式；
- 创建时记录 provenance（framework / preset / user_ui_created / queen_created / learned / dropped 等）。

### 2.3 校验/测试/信任

| 入口 | 用途 |
| --- | --- |
| `hive skill validate` | 校验 `SKILL.md` 格式/字段 |
| `hive skill test` | 技能测试 |
| `hive skill trust` | 项目技能信任仓库 |
| UI 信任门控 | 不受信 project 技能不进入系统提示 |

注意：这些是**可用工具**，但没有被强制串成 `write_skill` 的前置门禁；Queen 可以先写后测，也可以不测。

### 2.4 使用

- Skill catalog 进入 Queen/Worker 的 `<available_skills>`；
- `skill_view` / `list_skills` 读取；
- `allowed_tools` 与工具类别门控；
- trust 门控；
- Colony/Queen/global 作用域按覆盖顺序加载。

### 2.5 停用/删除

| 入口 | 行为 | 代码锚点 |
| --- | --- | --- |
| `enabled=false` override | 停用技能 | `internal/skills/overrides.go`、`routes_skills.go` |
| `all_defaults_disabled` | 关闭全部默认技能 | 同上 |
| `DELETE /api/queen/{id}/skills/{name}` | 删除可编辑技能 | `routes_skills.go` |
| `hive skill remove` | CLI 移除 | `internal/cli/skill.go` |

限制：只对 editable provenance（user_ui_created / queen_created / learned）可编辑/删除；framework/preset 等不可直接改。

---

## 3. 当前生命周期（实际）

```mermaid
flowchart LR
  A[人类安装 / Queen 生成] --> B[写入 skill 目录或生成 global 请求]
  B --> C{global?}
  C -- 是 --> D[用户批准/拒绝]
  C -- 否 --> E[立即可见]
  D -- 批准 --> E
  E --> F[Catalog / skill_view / list_skills]
  F --> G[使用]
  G --> H{需要调整?}
  H -- 是 --> I[覆盖/PATCH/rename]
  H -- 否 --> J[停用/删除]
  I --> E
  J --> K[结束]
```

缺失的阶段：

- 没有 Draft → Review → Approve → Publish 的明确状态；
- 没有 Version → Diff → Rollback；
- 没有 Deprecated → Superseded → Retire/Archive；
- 没有 Usage/Effectiveness 反馈回路。

---

## 4. 缺口清单

### 4.1 版本与历史

- `OverrideEntry` 只有 `Enabled`、`Provenance`、`Trust`、`ParamOverrides`、`Notes`、`CreatedAt/By`；
- **没有** `version`、`history`、`diff`、`rollback`；
- `write_skill` 的 `replace_existing` 是覆盖，不是新版本；
- 与 Soul 的 `history/v{n}.json` 形成对比：Soul 有版本/回滚，Skill 没有。

### 4.2 评审与批准

- `global` 安装有用户批准；
- `queen` / `colony` 级没有 review/approve 记录；
- 没有“谁在什么证据下批准/拒绝了哪个版本”的审计模型；
- 没有把 `hive skill validate/test` 作为发布门禁。

### 4.3 弃用与归档

- 只有 `enabled=false` / `all_defaults_disabled` / 删除；
- 没有 `deprecated` 状态、弃用原因、替代技能（`superseded_by`）、宽限期；
- 没有归档/恢复；删除后没有历史保留（除非外部备份）；
- 没有“下架但仍可审计/可恢复”的中间态。

### 4.4 使用度量

- 没有记录 Skill 被加载/使用的次数；
- 没有按 Skill 统计成功/失败/错误；
- 没有“这个 SOP 是否仍然有效”的数据依据；
- 无法自动发现“长期未被使用/高失败率”的 Skill。

### 4.5 自动生成

- Queen 可以在 pilot 后自行调用 `write_skill`；
- 但没有“从 Tracker 成功行 / 会话证据自动生成 SOP 草稿”的流水线；
- 生成质量依赖 Queen 的推理与提示，不是可复现的流程；
- 没有“草稿 → 人工确认 → 发布”的默认路径。

### 4.6 推广/降级

- 有 `global` 安装审批（promote 的一种）；
- 没有 demote（global → queen/colony）；
- 没有 owner 转移、作用域迁移、跨 Colony 复制；
- 没有“组织级 SOP 目录”的治理视图。

### 4.7 Playbook 侧

- 有 `run_playbook` 的 run/status/stop/list；
- Playbook 可保存到 Colony `playbooks/`，可重跑；
- 但没有 Playbook 的版本、弃用、归档、使用度量；
- Playbook 与 Skill 的关系是“方法 vs 批量重放”，但两者没有统一的 SOP 生命周期。

---

## 5. 谁在操作

| 动作 | Queen | 人类 |
| --- | --- | --- |
| 生成 Skill | ✅ `write_skill`（queen/colony/global） | ✅ UI create / CLI install |
| 校验/测试 | 间接（可调用工具） | ✅ `hive skill validate/test` |
| 批准 global | ❌（只能提案） | ✅ UI 批准/拒绝 |
| 使用 | ✅ catalog 自动加载 | ✅ UI 查看/编辑 |
| 停用 | ❌（没有专用工具；写入时可能间接） | ✅ PATCH `enabled=false` / all_defaults_disabled |
| 删除 | ❌（没有 delete skill 工具） | ✅ DELETE 路由 / `hive skill remove` |
| 版本/回滚 | ❌ | ❌（无实现） |
| 弃用/归档 | ❌ | ❌（无实现） |
| 使用度量 | ❌ | ❌（无实现） |

结论：**创建和使用是“Queen + 人类”双通道；治理动作（批准 global、停用、删除、信任）主要靠人类；版本/弃用/归档/度量没有实现。**

---

## 6. 建议的最小生命周期（仅建议，未实施）

### 6.1 状态模型

```
draft → validated → approved → active → deprecated → retired
                         ↑            │
                         └── revise ──┘
```

### 6.2 最小数据字段

给 `OverrideEntry` 或 sidecar `skill_history.json` 增加：

- `version`：单调递增；
- `status`：`draft|validated|approved|active|deprecated|retired`；
- `superseded_by`：替代 Skill 名；
- `evidence`：pilot/Tracker/会话引用；
- `usage`：加载次数、成功/失败次数、最近使用时间；
- `review`：批准人/时间/理由（global 必填）。

### 6.3 最小流程

1. **Draft**：Queen 从 pilot/Tracker 证据生成草稿（或人类创建）；
2. **Validate**：强制 `hive skill validate/test`；
3. **Approve**：queen/colony owner 确认；global 人工批准；
4. **Publish**：写 scope，记录 version；
5. **Use/Measure**：记录加载/成功/失败；
6. **Revise**：新版本 + diff/rollback，不覆盖旧版本；
7. **Deprecate**：状态置 deprecated，记录原因/替代/宽限期；
8. **Retire/Archive**：归档可恢复；删除需显式；
9. **Promote/Demote**：作用域晋级/降级。

### 6.4 验收判据（建议）

- 任意 Skill 可追溯到版本、创建者、证据、批准记录；
- 覆盖/修改产生新版本，旧版本可回滚；
- `deprecated` Skill 仍可读但默认不加载；
- 归档 Skill 可恢复；
- 能按 Skill 统计使用次数/成功率；
- global 安装/升级/降级均有审批记录。

---

## 7. 当前未做

- 未修改 `OverrideEntry` 或任何 Skill/Playbook 代码；
- 未新增 API/UI/CLI 命令；
- 未修改 `architecture/ontology.json` 或本仓库既有文档；
- 本报告是唯一新增文件。

---

## 8. 证据索引

| 主题 | 代码/文档 |
| --- | --- |
| `write_skill` | `internal/skills/agent_tools.go` |
| Skill 写入/删除原语 | `internal/skills/skill_writer.go`（`WriteSkill`、`RemoveSkill`、`BuildSkillDraft`） |
| OverrideEntry | `internal/skills/overrides.go` |
| UI 创建/编辑/删除/改名 | `internal/server/routesskills/routes_skills.go` |
| 全局安装审批 | `internal/server/routesskills/routes_skills_installs.go`、`internal/skills/install_requests.go` |
| CLI 安装/校验/测试/信任/移除 | `internal/cli/skill.go` |
| Trust | `internal/skills/trust.go` |
| Playbook run/status/stop/list | `internal/colony/playbook_tools.go`、`internal/playbook/runner.go` |
| Skill/Playbook 说明 | `docs/07-memory-and-skills.md`、`docs/04-colony-runtime.md` |

---

**报告结论：当前 Skill/Playbook 的“安装/生成/使用/停用/删除”原语齐全，但缺少版本、评审、弃用、归档、使用度量与自动草稿生成，SOP 生命周期尚未闭合。**
