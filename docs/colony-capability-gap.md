# Colony 能力缺口总说明：多会话 · UI 入口 · fork/clone · pivot 门禁 · suggestion 派发

> 结论文档，**未改动任何代码**。所有判定附 `file:line`。
> 对照基线：Python `core/framework` v1.0.15（HEAD `ee4eef33`）↔ Go `go-hive/internal`。
> 本文是下列五份分册的**合并权威版**，证据一条不删：
>
> | 分册 | 行数 | 主题 |
> |---|---|---|
> | [`colony-multi-session-gap.md`](./colony-multi-session-gap.md) | 372 | 多 session 能力与 UI 入口缺口（Part I） |
> | [`colony-fork-clone.md`](./colony-fork-clone.md) | 361 | 五条创建通道、为何没有 clone（Part II） |
> | [`colony-fork-ui-entry-audit.md`](./colony-fork-ui-entry-audit.md) | 214 | fork/clone 的四层 UI 入口逐层对照（Part III） |
> | [`colony-pivot-gating-gap.md`](./colony-pivot-gating-gap.md) | 98 | `task_create(new_colony=true)` 三层门禁（Part IV） |
> | [`colony-suggestion-dispatch.md`](./colony-suggestion-dispatch.md) | 160 | `suggest_colony` 派发链与错误文本（Part V） |
>
> 合计 **1,205 行 / 71,619 字节 / 211 条 `file:line` 锚点**。

---

## 0. 一句话结论

**这套系统支持「派生意图」，不支持「复制状态」。**

用户感到「找不到入口」，不是 Go 少移植了东西，而是三件不同的事被混成了同一件：

1. **上游产品设计如此**——Python 前端与 Go 前端在 colony 会话恢复逻辑上逐行同构，都没有会话切换器（Part I §3、§4）；
2. **入口存在但只有模型能触发**——colony → 兄弟 colony 的 pivot 弹窗没有用户可点的控件（Part III §3.3）；
3. **路由层压根不存在**——「clone 一个 colony」不是漏做，是架构上自相矛盾（Part II §3）。

把这三条分开看，整改结论会完全不同：只有第 2 条是「补一个控件」，第 3 条补了会坏，第 1 条是产品决策而非 parity bug。

---

## 1. 五个问题 × 一句话答案

| # | 问题 | 答案 | 缺口性质 | 详见 |
|---|---|---|---|---|
| 1 | colony 支持多个 session 吗？ | **结构上支持**：一个 colony 下可有 N 个 session 目录，两侧运行时都是「每 session 一份」，无 colony 级单例。但「当前会话」是**派生值**（最新且有消息），不是可指定的指针 | 不是能力缺失，是**语义缺失** | Part I §1–§2 |
| 2 | 那为什么 UI 侧没看到入口？ | 前端 `colonySessionsApi.active()` **全仓零调用**；colony 页永远只恢复最新有消息的那一条；无列表、无切换器、无「新建本 colony 会话」。**后端 API（列表 + 当前会话）两侧都已实现** | **上游产品设计**（两侧同构），不是 Go 移植缺口；L0 可纯前端补 | Part I §3、Part III |
| 3 | colony 支持 fork/clone 来创建吗？ | **fork 能，但主体永远是 session，不是 colony**（两条通道语义不同）；**clone 不能**，Python 与 Go 都没有「复制现有 colony 全部状态」的端点 | clone 是**架构自相矛盾**，不是欠账 | Part II、Part III |
| 4 | colony 里 `task_create(new_colony=true)` 什么时候可以触发？ | **三层门禁全过才弹窗**：① 相位暴露了 `new_colony` 字段 → ② 运行时 queen-only + 相位必须是 `colony` + `goal`/`handoff`/非空 `tasks` 齐全 → ③ host 侧 park 并广播 | **机制已实现**；Go 的 pivot sink 缺**状态级否决** | Part IV |
| 5 | `suggest_colony` 是怎么派发的？ | 独立（DM）相位 queen-only，slug 须匹配 `^[a-z0-9_]+$`；循环拦截 → 合成结果回模型 → `TurnResult.PendingColonySuggestion` → park on `colony_suggestion` → 广播 `COLONY_SUGGESTION_REQUESTED` | **已实现，测试齐全**（Part V §6 列 21 个测试） | Part V |

---

## 2. 只有合并后才看得见的三条结论

### 2.1 不存在「新建 colony」端点

`POST /api/colonies` **两侧都没有**。colony 的诞生全部从 **session 创建路径** 分叉出去，`POST /api/sessions` 的 `create_session` 是唯一入口，共**五条**通道（Part II §1）。任何试图「给 colony 加一个创建按钮」的想法，前提就是错的——按钮该加在 session 创建上。

### 2.2 「没有入口」有三种不同成因，混为一谈会得出错误结论

| 成因 | 案例 | 正确整改 |
|---|---|---|
| 路由层不存在 | clone 一个 colony | **什么都不做**（架构矛盾，Part II §3） |
| 入口层缺失（模型能触发、用户不能） | colony → 兄弟 colony（lean pivot） | 补一个用户可点的控件（Part III §6） |
| 入口条件过窄 | 压缩后开新会话（`compact-and-fork` 仅锁定态出现） | 放宽触发条件（Part III §3.5） |
| 上游就没做 | colony 会话切换器 / 列表 | 产品决策，不是 parity（Part I §4） |

### 2.3 真正卡住的不是能力，是语义

多 session **能不能同时跑**：代码给了肯定答案（每 session 一份运行时，`session_manager.py:239`/`:1654`、`internal/server/session.go:49`）。
**并存时 colony 的共享状态归谁**（`colony.db` 里 playbook 的归属、工作目录并发写）：**两侧都没有定义**。这不是移植缺口，是产品语义待定（Part I §2.3、§5 L2）。

---

## 3. 整改优先级（全部未实施）

| 层 | 动作 | 后端改动 | 阻塞原因 |
|---|---|---|---|
| **L0** | colony 会话切换器 / 列表（纯前端） | 0 行 | 无阻塞，随时可做（Part I §5 L0） |
| **L1** | 让「当前会话」从派生值变成可指定指针 | 小改 | 依赖 L2 的语义决定（Part I §5 L1） |
| **L2** | 定义并存时共享状态归属（playbook 归属、并发写） | — | **产品语义，不是代码**（Part I §5 L2） |
| **代码缺陷 1** | Go 的 pivot sink 缺状态级否决 | 小改 | Part IV §4 |
| **代码缺陷 2** | `colony.db` 是全仓唯一没设 `busy_timeout` 的 sqlite | 1 行 | Part I §6.3 |

---

## 4. 阅读顺序建议

- 只想回答「为什么 UI 没入口」→ Part I §0 TL;DR + §3 + §4。
- 想决定「要不要做 colony 复制」→ Part II §3（六条反对理由）+ §4（tar 绕路的失真代价）。
- 想补 UI 控件 → Part III §2 矩阵 + §6（缺的具体三处）。
- 想查 pivot 触发条件 → Part IV §2 三层门禁表。
- 想查错误文本 / 测试锚点 → Part V §2、§6。

---

## 5. 未覆盖范围

1. 本文**不含任何代码改动建议的实现细节**（只给方向），也**未提交 patch**。
2. Python 侧只覆盖 `core/framework`，`core/frontend/` 仅作为「上游行为」对照读取，未做完整前端审计。
3. 五份分册里的「未验证」标记一律原样保留——合并**不提升**任何结论的置信度。
4. 工具契约漂移、OAuth2、DecisionTracker、`internal/orchestrator` 死码等横向议题属另一条线，见 `docs/migration-known-gaps.md`，本文不重复。

---

# 分册正文

> 以下五个 Part 为分册原文，仅做标题降级（`#` → `##`）与交叉链接，**正文与代码块逐字未改**，各自的「附录：证据索引」全部保留。

---

## Part I — 多会话能力与 UI 入口缺口

> 分册原文完整收录：[`colony-multi-session-gap.md`](./colony-multi-session-gap.md)（标题降一级，正文与代码块逐字未改）

> 结论日期：2026-11-24 · 参照基线 Python `1.0.15`（`ee4eef33`）· go_hive HEAD
> 本文只陈述事实与列举方案，**未改动任何代码**。
> 相关既有文档：`docs/session-create.md`（`POST /api/sessions` 的 `colony_id` 语义）
> 姊妹文档：[`colony-fork-clone.md`](./colony-fork-clone.md)（colony 派生通道与为何没有 clone）、
> [`colony-fork-ui-entry-audit.md`](./colony-fork-ui-entry-audit.md)（fork/clone 的四层 UI 入口对照）

---

### 0. TL;DR

提问是「colony 是否支持多个 session，但 UI 侧没有看到入口」。答案是**分层的**，三层结论各不相同：

| 层 | 支持多 session 吗 | 证据 |
|---|---|---|
| 磁盘 / 数据模型 | **支持**。一个 colony 下可以有 N 个 session 目录 | `session_manager.py:2217` `list_colony_sessions` 返回 **list**，newest-first |
| HTTP API | **支持**。列表 + 当前会话两个端点都在，Go 侧也已实现 | `GET /api/colonies/{id}/sessions`、`GET /api/colonies/{id}/active-session` |
| 运行时语义 | **不承诺**。「当前会话」是**派生值**（最新且有消息），不是可指定的指针 | `routes_sessions.py:2368-2379`、`cold.go:25-32` |
| UI 入口 | **没有**。colony 页永远自动恢复同一条（最新有消息的），无列表、无切换器、无「新建本 colony 会话」 | `colony-chat.tsx` 恢复逻辑 `find(has_messages)` |
| 运行时能否并存 | **能**。两侧运行时都是「每 session 一份」，均无 colony 级单例或注册表 | `session_manager.py:239`/`:1654`、`internal/server/session.go:49` |

**最重要的一条**：UI 没有入口**不是 Go 的移植缺口**。Python 原版前端（`core/frontend/`）的行为与 Go 前端（`go-hive/frontend/`）逐行同构——同一段恢复逻辑、同样只渲染一个会话、同样存在一个定义了却从不调用的 `colonySessionsApi.active`。这是**上游产品设计**，不是 parity bug。

**第二重要的一条**：多 session **能不能同时跑**，代码给了肯定答案（每 session 一份运行时）；但**并存时 colony 的共享状态归谁**（`colony.db` 里的 playbook 归属、工作目录并发写），两侧都没有定义。这才是真正卡住的地方——不是能力缺失，是语义缺失。附带一个可独立修的实际缺陷：`colony.db` 是全仓唯一没设 `busy_timeout` 的 sqlite（§6.3）。

---

### 1. 数据模型：结构上允许一个 colony 有 N 个 session

#### 1.1 目录布局

colony 绑定的 session 落在 colony 自己的树里，和 queen DM 树分开：

```
<HIVE_HOME>/colonies/<colony_id>/queens/<queen_name>/sessions/<session_id>/
<HIVE_HOME>/queens/<queen_name>/sessions/<session_id>/           ← queen DM 树
```

绑定动作发生在 `session_manager.py`：

- `:24` `from framework.host.colony_binding import ColonyBinding`
- `:44` `create_session(..., colony_id: str | None = None, ...)`
- `:59-60` `if colony_id: return colony_queen_session_dir(colony_id, queen_name, session_id)`
- `:1020`（`_load_worker_core`）解析 `agent_path = COLONIES_DIR / colony_id` 并写入 session 的 `colony_id` / `binding` / `worker_path`

#### 1.2 列表端点返回的是数组

`session_manager.py:2217` 的 docstring 原文：

> `Return per-colony overseer session metadata, newest first. Walks colonies/<colony_id>/queens/<q>/sessions/<sid>/ — the canonical home for colony queen-overseer sessions. The legacy colony_fork filter is intentionally NOT applied here because these are the colony's own chats.`

`routes_sessions.py:2333` `handle_list_colony_sessions` 对应 `GET /api/colonies/{colony_id}/sessions`，**注册点在 `routes_sessions.py:3234`**：

```python
app.router.add_get("/api/colonies/{colony_id}/sessions", handle_list_colony_sessions)   # :3234
app.router.add_get("/api/colonies/{colony_id}/active-session",                           # :3236
                   handle_get_active_colony_session)
```

> 勘误：初版写「注册在 `app.py:3205` 附近」是错的。`app.py` 里 grep 不到这两条路由 —— 该文件只管 `app.router` 的组装，各 routes 模块自己在 `register_*` 函数里注册。这也是审计 worker 反复在 Python 侧"提取不到路由"的同一个坑：路由是命令式集中注册，但**分散在每个 `routes_*.py` 的注册函数里，不在 `app.py`**。

**返回 list 且 newest-first**，本身就是「一个 colony 可以有多个 session」的直接证据；否则排序无意义。

#### 1.3 多 session 是怎么产生的

| 来源 | 机制 |
|---|---|
| fork | `POST /api/sessions/{session_id}/fork` → `routes_sessions.py:641` 在目标 meta 打 `colony_fork: True`（注释：`exclude from queen DM history`） |
| 冷恢复 / 重启 | 运行时丢失 session 后前端用 `queen_resume_from` 重新 `create`，同 id 归位；失败时 `session_manager.py:977-983` 会 fallback 成 queen-only 会话，**留下一条新目录** |
| 换 queen | 同一 colony 用不同 `queen_name` 打开，落在 `colonies/<cid>/queens/<另一个 q>/sessions/` 下 |

`_summarize_session_dir(..., skip_colony_fork=...)` 的语义差异也印证这一点：
- queen DM 历史 `list_cold_sessions()` 传 `True`（`:2202`），过滤掉 `colony_fork`
- colony 历史 `list_colony_sessions()` 传 `False`（`:2249`），**把这些 fork 会话当作 colony 自己的对话保留**

#### 1.4 实测分布（本机 `.hive_go`）

```
colonies/go_hive/         -> 1 session dir   (queen_custom_72601/sessions/session_20261124_161037_...)
colonies/go_hive_product/ -> 1 session dir   (queen_custom_72601/sessions/session_20261124_170044_...)
colonies/go_hivekaif/     -> 0 session dirs
queens/ (DM 树)           -> 11 session dirs
```

产品实际使用形状很清楚：**queen DM 累积 11 条，colony 各自只有 1 条**。数据结构允许 N 条，但没有任何用户行为在产生第 2 条。

---

### 2. 语义层：没有「当前会话」指针，只有派生

#### 2.1 active-session 是算出来的，不是选出来的

`routes_sessions.py:2368-2379`：

```python
async def handle_get_active_colony_session(request: web.Request) -> web.Response:
    """GET /api/colonies/{colony_id}/active-session — newest overseer
    session with messages, or ``{"session": null}`` when none exists."""
    ...
    entry = SessionManager.get_colony_active_session(colony_id)
    return web.json_response({"session": entry})
```

Go 侧完全等价，`go-hive/internal/session/cold.go:25-32`：

```go
// Parity: framework/server/session_manager.py::SessionManager.get_colony_active_session
func ColonyActiveSession(queensRoot string) map[string]any {
	for _, entry := range ListColonySessions(queensRoot) {
		if coldTruthy(entry["has_messages"]) {
			return entry
		}
	}
	return nil
}
```

**没有 active-session 落盘文件，没有写入端，没有 PUT/PATCH。** 「active」= 磁盘上最新的、有消息的那一条。用户无法指定「我要切到第 2 条」。

#### 2.2 既没有排他约束，也没有会话配额

在 `session_manager.py` 里搜 「already / exclusive / one session / 409」只有两处相关：

- `:579` `raise ValueError(f"Session '{resolved_id}' already exists")` —— session id 冲突，与 colony 无关
- `:1028` `raise ValueError(f"Session '{session.id}' already has colony '{session.colony_id}'")` —— **方向是「一个 session 不能绑两个 colony」**，反向不成立。一个 colony 不禁止多个 session。

- `:933-938` 的「If this colony's live session already exists (user navigated back), return it directly」**是幂等复用，不是排他**：只在 `queen_resume_from` 命中且 `worker_path` 相同时直接返回已有对象。

#### 2.3 结构上不禁止并存，但共享状态只有一份

- Python 的会话表 `_sessions: dict[str, Session]`（`session_manager.py:420`）**只按 session_id 建键**；全仓没有任何 `colony_id → live session` 的索引或反查函数（写入只有 `:593`，读取只有 `:937`）。
- 两侧都没有 colony 级锁。唯一的 `.lock` 是 `session_manager.py:1563` 的 `queen_dir / ".janitor.lock"`（压缩守护用），与 colony 绑定无关。
- 结论：**「一个 colony 同时挂两个 live session」在数据层是被允许的**，没有代码会拒绝。

但共享资源只有一份，见 §6.2。

---

### 3. UI 层：缺口精确定位

#### 3.1 前端 API 层是齐全的

`frontend/src/api/sessions.ts:226-240`：

```ts
export const colonySessionsApi = {
  list: ...    // GET /api/colonies/{name}/sessions
  active: ...  // GET /api/colonies/{name}/active-session
};
```

#### 3.2 但 `active()` 全仓零调用

```
$ grep -rn "activeSession\|active-session\|\.active(" frontend/src
./api/sessions.ts:238:      `/colonies/${...}/active-session`,
```

只有定义，**没有任何组件调用**。Python 侧前端同样：`core/frontend/src/api/sessions.ts:238` 定义，全局无调用。这是一个两侧共有的死 API。

#### 3.3 colony 页只恢复「一条」

`go-hive/frontend/src/pages/colony-chat.tsx:763-800`（Python 侧 `core/frontend/src/pages/colony-chat.tsx:691-730`，逻辑一致）：

```tsx
// 1) 先看有没有 live session，按 agent_path 匹配
const { sessions: allLive } = await sessionsApi.list();
const existing = allLive.find((s) => s.agent_path.endsWith(agentSlug(agentPath)));

// 2) 没有 live 就查 colony 冷历史，取第一条有消息的
const { sessions } = await colonySessionsApi.list(colonyDiskName);
// list_colony_sessions sorts newest-first; pick the first
// session that actually has messages.
const newest = sessions.find((s) => s.has_messages);
if (newest) { coldRestoreId = newest.session_id; ... }
```

关键点：`find(...)` 返回**单个**，且注释明说「pick the first session that actually has messages」。**列表被用来「挑一条」，不是「展示多条」**。UI 从来没有把 `sessions` 数组渲染成任何可选列表。

#### 3.4 会话切换 UI 只存在于 queen DM

`frontend/src/components/QueenSessionSwitcher.tsx` 有完整的切换器 + `New Session` 按钮（`:110`、`:122`），但它**只被 `queen-dm.tsx` 挂载**：

```
$ grep -rn "QueenSessionSwitcher" frontend/src | grep -v components/QueenSessionSwitcher.tsx
./pages/queen-dm.tsx:12:import QueenSessionSwitcher ...
./pages/queen-dm.tsx:2878:              <QueenSessionSwitcher
```

colony-chat.tsx 里没有任何等价组件。`SessionReportAction` 是「导出报告」动作，不是切换。

#### 3.5 能力矩阵

| 能力 | 数据层 | HTTP | Python UI | Go UI |
|---|---|---|---|---|
| 一个 colony 下存多条 session | ✅ | ✅ 列表端点 | — | — |
| 列出某 colony 的全部 session | ✅ | ✅ `GET .../sessions` | ⚠️ 仅内部挑一条 | ⚠️ 仅内部挑一条 |
| 查询「当前」session | ✅ 派生 | ✅ `GET .../active-session` | ❌ 死代码 | ❌ 死代码 |
| 在 colony 页切换历史 session | — | ✅（可用 list + resume 组合） | ❌ 无入口 | ❌ 无入口 |
| 在 colony 内新建第二条 session | — | ⚠️ 无显式端点，只能靠再次 `POST /api/sessions{colony_id}` | ❌ 无按钮 | ❌ 无按钮 |

#### 3.6 为什么"感觉应该有入口"——UI 其实已经在显示会话数量

colony 的 sidebar 数据里带着会话数，并在两处被渲染：

- `frontend/src/components/ColonySettingsModal.tsx:185` — `<DetailRow label={t("Sessions")} value={colony.sessionCount.toLocaleString()} />`
- `frontend/src/pages/org-chart.tsx:244` — `{colony.sessionCount}`

Python 侧完全同构（`ColonySettingsModal.tsx:183`、`org-chart.tsx:240`）。

也就是说 UI **已经知道**一个 colony 有几条 session，把它当统计数字展示，却不提供点进去看的路径。这就是"入口缺失"最容易被感知到的形态：数字摆在眼前、点不动。两侧一致，仍不是 Go 的缺口。

---

### 4. 这不是 Go 的移植缺口

逐点对照两侧前端：

| 关注点 | Python `core/frontend` | Go `go-hive/frontend` | 一致？ |
|---|---|---|---|
| `colonySessionsApi` 定义 | `api/sessions.ts:226` | `api/sessions.ts:226` | ✅ |
| `active()` 是否被调用 | 否 | 否 | ✅（同样死） |
| colony 冷历史恢复逻辑 | `colony-chat.tsx:715-721` `find(has_messages)` | `colony-chat.tsx:787-793` `find(has_messages)` | ✅ |
| queen DM 历史兜底分支 | `colony-chat.tsx:727` | `colony-chat.tsx:804` | ✅ |
| colony 页是否有切换器 | 无 | 无 | ✅ |
| `QueenSessionSwitcher` 挂载点 | 仅 `queen-dm.tsx:2867` | 仅 `queen-dm.tsx:2878` | ✅ |
| `colonySessionsApi.list` 调用点 | 1 处（`colony-chat.tsx:715`） | **2 处**（`colony-chat.tsx:787` + `ColonyContext.tsx:258`） | ⚠️ Go 多一处 |
| `sessionCount` 渲染位置 | `ColonySettingsModal.tsx:183`、`org-chart.tsx:240` | `ColonySettingsModal.tsx:185`、`org-chart.tsx:244` | ✅ |

Go 侧唯一的新增是 `ColonyContext.tsx:250-270` 的 `coldColonyQueenMap`：对每个冷 colony 拉一次 `colonySessionsApi.list`，取 `find((s) => s.has_messages && s.queen_id)`，把 queen_id 回填进 sidebar 的 `queenProfileId`（`:308` 附近消费）。

注释原文说明了动机：cold colony 没有 live session 可以告诉它 queen 是谁，而 `metadata.queen_name` 会滞后于改名，缺了这步 sidebar/header 会退回通用 persona（"Queen"/"Head of Growth"），但对话其实是自定义 queen 的。

要点：
- 它同样是 `find(...)` **只取一条**，不是列表渲染 —— 语义与 colony 页的恢复逻辑一致。
- 方向是**修正一个 persona 显示缺陷**，不是新增能力入口。

结论：两侧前端能力面**同构**；Go 只多了一处冷 colony 的 queen_id 回填。**若目标只是「复刻 hive」，Go 侧无需为多会话入口补任何东西。**

结论：**若目标只是「复刻 hive」，Go 侧无需为这件事补任何东西。** 若要补，那是产品增强，两侧都缺。

---

### 5. 若要支持 colony 多会话，需要补什么（仅供决策，未实施）

#### L0 — 纯前端（0 行后端改动）

用现成的 `GET /api/colonies/{id}/sessions` 在 colony 页头部渲染一个下拉/侧栏，选中后用现有的 resume 组合打开：

```
POST /api/sessions { colony_id, queen_resume_from: <sid>, queen_name: <sid 所属 queen> }
```

这个组合已被 `colony-chat.tsx:893-905` 的冷恢复路径验证可用，且失败时有明确错误（`created.session_id !== coldRestoreId` 抛错而不是静默新建）。

**前提已核实（原为猜测，本轮坐实）：两侧的 colony 运行时都是「每 session 一份」，没有 colony 级单例。**

| 侧 | 持有形态 | 构造点 |
|---|---|---|
| Python | `session.colony: Any \| None  # ColonyRuntime` —— **Session 的字段** | `_start_unified_colony_runtime(session, queen_dir)`（`session_manager.py:1654`，由 `:1640` 调用） |
| Go | `Session.Colony ColonyRuntime` —— **Session 的字段**（`internal/server/session.go:49`） | 注入自 `deps.Colony`（`app.go:207`）；`DetachColony` 只是置 `nil`（`session_chat_colony.go:64`、`session.go:702`） |

两侧均**无 colony-keyed 注册表**（Go 的 `colonyMu` 保护的是「session → colony 绑定」这个字段本身，`chat_runtime_colony.go:74`/`:155`，不是全局 colony 表；Python 无对应全局表）。所以：

- **同 colony 的两个 session 可以同时 live**，各自持有一份 runtime，指向同一个 colony 目录。
- 因此 L0 是**「切换」还是「并存」都能做** —— 但并存会直接踩上 §6.3 的 `busy_timeout` 缺失，两个 runtime 同时写 `colony.db` 会 `SQLITE_BUSY`。
- 也就是说：**L0 想做成「并存」，§6.3 那 3 行必须先补。**

#### L1 — 后端小改：让「当前会话」变成可指定

现在是派生值，改成持久化：

- 落盘 `colonies/<colony_id>/active-session.json`（或 colony metadata 里加一个字段）
- `GET /api/colonies/{id}/active-session` 改为读该文件，文件缺失时回退到现有的「最新有消息」派生逻辑（保持向后兼容）
- 新增 `PUT /api/colonies/{id}/active-session`，前端切换时写入

改动面：`session_manager.get_colony_active_session`、`cold.go:25`、`routes_session_history.go:122`、`app.py` 注册段、`contracts/api-routes.json`（需同步再生）。

#### L2 — 产品语义定义（前置条件，不是代码）

L0 的新结论（每 session 一份运行时，无 colony 单例）已经把「**能不能**并发 live」这一问答了：**能**。所以 L2 收窄成：

**同一 colony 多个 session 并发 live 时，共享状态归谁？** 具体三问：

1. `colony.db` 的 `playbook_runs` —— 一条 run 记不记 `session_id`？两个 session 同时跑 playbook 谁赢？
2. colony 工作目录 / 产物 —— 两个 agent loop 并发写同一棵树，还是按 session 隔离子目录？
3. trigger / webhook 事件 —— 按 session 分发（现状），还是收进一个 colony 级队列？

这三问两侧都没有代码给出答案，`_load_worker_core` 只保证「一个 session 只属于一个 colony」（`:1028`），没有反向约束。**注意：这不是「Go 少做了」，Python 一样没有。**

---

### 6. 核实进度：初版 4 条「未验证」现在是什么状态

初版留了 4 条未知。本轮把其中 3 条坐实、第 4 条收窄成一个纯产品问题。**下面 §6.1 的已是结论，不要再当未知引用。**

#### 6.1 已核实

**(原第 3 条) `has_messages` 两侧严格等价** ✅

| 侧 | 位置 | 表达式 |
|---|---|---|
| Python | `session_manager.py:2165`（`_summarize_session_dir`，定义在 `:2081`） | `convs_dir.exists() and message_count > 0` |
| Go | `internal/session/cold.go:152` | `convsExists && messageCount > 0` |

逐字等价。**注意别弄混**：Python 另有 `:2026-2072` 一处同名计算，属于 `get_cold_session_info`（`:2013`），**不参与** colony 列表。

**(原第 2 条) fork 会继承 `colony_id`** ✅

- `session_fork.py:26`：`_SOURCE_ONLY_META = ("colony_spawned", "spawned_colony_id", "superseded_by", "colony_fork")` —— **不含 `colony_id`**，因此不会被剥掉。
- `colony_id` 由 `session_manager.py:1862` 写入 session meta。
- 推论：在 colony 会话里 fork 出来的新会话**仍属于同一个 colony**，且因为 `list_colony_sessions` 传 `skip_colony_fork=False`（`:2249`），它会出现在列表里。这顺带答了原第 4 条：**colony 页的 `find(has_messages)` 完全可能恢复到一个 fork 出来的会话**。这是既有行为、不是 bug，但意味着「colony 页显示的那条」与「用户上次真在聊的那条」可能不是同一条。

**(原第 1 条的数据层部分) 结构上不禁止同 colony 多 session 并存** ✅

见 §2.3：`_sessions` 只按 session_id 建键、无 colony 维索引、无 colony 级锁。数据层没有任何拒绝路径。

#### 6.2 仍未解决（是产品语义，不是代码缺陷）

**同 colony 两个 session 并存时，colony 的共享状态归谁？** ⚠️

数据层允许，但共享资源只有一份：

| 共享物 | 位置 | 两 session 并存时会怎样 |
|---|---|---|
| `colony.db` | `colonies/<id>/colony.db`（`internal/colony/colony_db.go:33`） | 两个 runtime 都往 `playbook_runs` 写；「这个 run 属于哪个 session」无定义 |
| triggers / webhook | 按 session 持有（`Session.StopAllTriggers`） | 各自独立，但事件都打到同一 colony 事件流 |
| colony 工作目录 / 产物 | `colonies/<id>/` | 两个 agent loop 并发写同一棵树 |

**代码里找不到答案**：两侧都对「同一 colony 允许多少个 live session 的**共享状态**」没有任何表态。`_load_worker_core` 只保证**一个 session 只属于一个 colony**（`:1028` 抛 `already has colony`），反向不约束。这不是漏了实现，是**从来没人定义过这个语义** —— 也正是 §5 L2 之所以被列为「前置条件，不是代码」的原因。

#### 6.3 顺带发现：`colony.db` 是全仓唯一没设 `busy_timeout` 的 sqlite

独立于多 session 也存在，且是 §6.2 风险的实际放大器：

| 消费者 | `busy_timeout` | `SetMaxOpenConns(1)` |
|---|---|---|
| `internal/tracker/tracker.go` | ✅ 5000（`:62`） | ✅（`:121`） |
| `internal/ratelimit/rate_limiter.go` | ✅ 5000（`:390`） | ✅（`:387`） |
| `internal/server/routes_colony_workers_data.go` | ✅ 5000（`:470`） | ✅（`:153`） |
| **`internal/colony/colony_db.go`（colony.db）** | ❌ **无** | ❌ **无** |

`colony_db.go:62-66` 的 `connect()` 只设了 `PRAGMA journal_mode = WAL`。WAL 保证不损坏，但 sqlite 默认 `busy_timeout = 0`：并发写会**立即**返回 `SQLITE_BUSY`，`RecordPlaybookRun` 把错误直接抛给调用方，没有重试。

单 session 下几乎碰不到；一旦同 colony 两 session 并存、playbook 同时跑，就会踩。**若要动 §5 的 L0/L1，这条应作为前置修复 —— 3 行。**

---

### 附录 A：证据索引

| 结论 | 位置 |
|---|---|
| colony 绑定 session 的目录解析 | `core/framework/server/session_manager.py:59-60` |
| 列表端点（返回数组，newest-first） | `core/framework/server/session_manager.py:2217`、`routes_sessions.py:2333` |
| active-session 是派生 | `routes_sessions.py:2368-2379` |
| Go active-session 等价实现 | `go-hive/internal/session/cold.go:25-32` |
| Go 列表路由 | `go-hive/internal/server/routes_sessions.go:153-156`、`routes_session_history.go:98-122` |
| 无排他约束 | `session_manager.py:579`、`:1028`、`:933-938` |
| colony_fork 标记 | `routes_sessions.py:641`、`session_fork.py:26`、`session_manager.py:2117/2202/2249` |
| 前端 colony 列表 API | `frontend/src/api/sessions.ts:226-240` |
| 前端恢复逻辑（只取一条） | `go-hive/frontend/src/pages/colony-chat.tsx:787-793`、`core/frontend/src/pages/colony-chat.tsx:715-721` |
| 切换器只挂在 queen DM | `frontend/src/pages/queen-dm.tsx:2878`、`core/frontend/src/pages/queen-dm.tsx:2867` |
| 实测 colony session 分布 | `.hive_go/colonies/*/queens/*/sessions/`（1/1/0），`.hive_go/queens/*/sessions/`（11） |
| 路由注册点（勘误后的正确位置） | `core/framework/server/routes_sessions.py:3234`、`:3236` |
| `has_messages` 两侧等价 | `session_manager.py:2165` ↔ `internal/session/cold.go:152` |
| fork 不剥 `colony_id` | `session_fork.py:26`、`session_manager.py:1862` |
| 无 colony 维索引 / 无 colony 锁 | `session_manager.py:420`、`:593`、`:937`、`:1563` |
| colony 运行时是每 session 一份（无 colony 单例） | `session_manager.py:239`/`:1654`、`internal/server/session.go:49` |
| colony.db 缺 `busy_timeout` | `internal/colony/colony_db.go:62-66`（对照 `tracker.go:62`、`rate_limiter.go:390`） |
| `sessionCount` 渲染（两侧一致） | `ColonySettingsModal.tsx:185`/`:183`、`org-chart.tsx:244`/`:240` |
| Go 独有的冷 colony queen 回填 | `frontend/src/context/ColonyContext.tsx:250-270`、`:308` |

---

## Part II — fork / clone：五条创建通道，以及为什么没有 colony 复制

> 分册原文完整收录：[`colony-fork-clone.md`](./colony-fork-clone.md)（标题降一级，正文与代码块逐字未改）

> 结论文档。**未改动任何代码**。所有判定附 `file:line`。
> 对照基线：Python `core/framework` v1.0.15（HEAD `ee4eef33`）↔ Go `go-hive/internal`。
> 姊妹文档：[`colony-multi-session-gap.md`](./colony-multi-session-gap.md)（多 session 与 UI 入口缺口）。

---

### 0. TL;DR

| 问题 | 答案 |
|---|---|
| **能否 fork 出 colony？** | 能。但**fork 的主体永远是 session，不是 colony**。两条通道，语义完全不同（§2） |
| **能否 clone 一个现有 colony？** | **不能**。Python 与 Go **都没有**「复制现有 colony 全部状态成另一个 colony」的端点 |
| **是漏了没做，还是不该做？** | 不该做。`clone` 在架构上是自相矛盾的（§3），不是欠账 |
| **有没有绕路？** | 有，`tar 打包 → POST /api/colonies/import (replace_existing=true)`，但代价是 id 与内嵌绝对路径全部失真（§4） |
| **UI 上能点到 fork 吗？** | DM fork **能**（DM 头部 `Start Colony`）；lean pivot **不能**，只有 queen 主动发起时弹窗（§5.1） |

一句话：**这套系统支持「派生意图」，不支持「复制状态」。**

---

### 1. 五条创建通道，全部寄生在 `POST /api/sessions` 上

先纠正一个常见误解：**不存在 `POST /api/colonies` 这个"新建 colony"端点**。
两侧都没有。colony 的诞生全部从 **session 创建路径** 分叉出去。

`core/framework/server/routes_sessions.py:131-138` 的 docstring 就是这张分流表，原文：

```
Colony dispatch (all routed through ``create_session``):

- **colony_id + dir exists**            -> open existing colony (full AgentLoader)
- **colony_id + dir missing + source_session_id** -> fork-into-new-colony
                                           (the "Create Colony popup" path;
                                            source session compacted + locked)
- **colony_id + dir missing**           -> bootstrap minimal colony, queen in colony phase
- **no colony_id**                      -> queen-only DM session
```

清点全仓，创建 colony 的通道共有 **五条**：

| # | 通道 | HTTP | Python 锚点 | Go 锚点 | 携带什么 | UI 入口 |
|---|---|---|---|---|---|---|
| 1 | 空壳 scaffold（无 queen） | `POST /api/colonies/{id}/scaffold` | `routes_colonies.py:1521` | `routes_colonies.go:60` | 只有目录 + `scaffolded:true` | 无 |
| 2 | tar 导入（跨机搬运） | `POST /api/colonies/import` + `init/chunk/status/finalize` | `routes_colonies.py:445-484` | `routes_colonies.go:42-57` | 外部 tar 包全部内容 | 桌面端推送 |
| 3 | **DM fork**（session→colony） | `POST /api/sessions` `{colony_id, source_session_id}` | `routes_sessions.py:180-217`, `:282-411` | `loader_colony_fork.go:24` | **整段对话 transcript** + 任务重推 | "Create Colony" popup（`suggest_colony` 驱动） |
| 4 | **lean pivot**（colony→兄弟 colony） | `POST /api/sessions` `{colony_id}` + pending pivot | `routes_sessions.py:328-340`, `:766-790` | `colony_pivot_lean.go:1-15` | **只有 goal / handoff / task plan** | `task_create(new_colony=true)` 的 popup |
| 5 | 最小 bootstrap | `POST /api/sessions` `{colony_id}` 无 source | `session_manager.py:342` `_ensure_minimal_colony` | 同路径 | 空目录 + 最小 worker.json，queen 直接进 colony 相位 | 无 |

**这张表本身就是答案的形状**：两条 fork 通道（#3 #4）都叫 fork，但一个搬对话、一个搬任务，
**没有一条通道叫"复制 colony"**。

---

### 2. 两条 fork 通道的精确语义差异

这是整个问题的核心。两者都从 `POST /api/sessions` 进去，由**源 session 的相位**分流
（`loader_colony_fork.go:57-72`，Python 对应 `routes_sessions.py:328-340`）：

```go
// loader_colony_fork.go:57-64
phase := hiveserver.SessionPhaseLabel(source)
if phase == hiveserver.QueenPhaseColony {
    pending := source.PendingColonyPivot()
    // → createSiblingColonyFromColony（兄弟 colony，lean）
}
if phase != hiveserver.QueenPhaseIndependent {
    return nil, &hiveserver.ColonyForkError{...}   // 其它相位一律拒绝
}
// → writeColonyFromSession（DM fork，重）
```

| 维度 | **A. DM fork**（session→colony） | **B. lean pivot**（colony→兄弟 colony） |
|---|---|---|
| 源相位 | `independent` | `colony` |
| 先决条件 | 源 queen loop 必须活着（`colonyForkRequireLiveQueen`，`loader_colony_fork.go:75-79`） | 源 queen 必须仍在执行（她的 `task_create` 正阻塞等这次 fork 解锁，`colony_pivot_lean.go:59-64`） |
| **复制对话历史** | **是**。`prepareColonyForkSeed` 复制源 queen session 整棵树（`loader_colony_fork.go:130-135`） | **否**。新 colony 的 queen 在 seq 0 只收到一条 handoff brief（`colony_pivot_lean.go:7`） |
| **compaction** | **是**。复制后立刻标记 in-progress + 后台 finalizer，session 必须等它完成才打开（`loader_colony_fork.go:136-146`） | **无**。没有 transcript 要压 |
| **搬任务** | 否。新 colony 从复制来的对话自己重推计划 | **是**。`parseSiblingPivot` 取出 goal/handoff/tasks，**在 session 上线前**直接写进她的 task list（`colony_pivot_lean.go:177-190`） |
| **搬数据** | 否 | 否。走 `tracker.BindingForColonyDir(colonyPath, colonyID)` **新建**一份 tracker（`colony_pivot_lean.go:82`） |
| **源是否被锁** | **是**。`source.ColonySpawned` 置位后**永不能再 fork**（`loader_colony_fork.go:73-79`，Python `routes_sessions.py:357`） | **否**。源 colony 保持存活、不加锁，queen 结束本轮等用户下一条消息（`colony_pivot_lean.go:10-13`） |
| 失败回滚 | 删掉半成品目录，5xx 不留残骸（`loader_colony_fork.go:118-124`） | 同（`colony_pivot_lean.go:71-78` `defer` + `committed`） |

**设计哲学直接写在源码注释里**（`colony_pivot_lean.go:5-13`）：

> Confirming the popup spawns a SIBLING colony: **nothing from the source conversation is copied or compacted**.
> The new colony's queen opens on the handoff brief alone (seq 0) … the source colony stays alive and **unlocked**.

也就是说：

- **A 通道传"上下文"**：把一整段探索过程搬过去，让新 queen 继承思考轨迹。**一次性**，因为搬完源就被锁死。
- **B 通道传"意图"**：只给新 queen 一份任务交接书，让她干净开局。**可重复**，因为源不受损。

这两条合起来已经覆盖了"我想从一个东西长出新东西"的全部真实需求。剩下的"我要一个一模一样的副本"
——**没人需要**，理由见下节。

---

### 3. 为什么没有 colony → colony 的整目录 clone

不是因为没写。是因为 `clone` 在这套数据模型里**造不出合法对象**。五条独立证据：

#### 3.1 `colony_id` 与目录一一绑定，撞名只能改名、不能共存

`core/framework/server/session_manager.py:323-339`：

```python
def _deduplicate_colony_id(colony_id: str) -> str:
    """Return a colony_id that doesn't collide with an existing colony on disk.
    If ``colony_id`` is free, returns it unchanged. Otherwise appends
    ``_2``, ``_3``, … until an unused slug is found."""
    if not (COLONIES_DIR / colony_id / "metadata.json").exists():
        return colony_id
    ...
    while (COLONIES_DIR / f"{base}_{n}" / "metadata.json").exists():
        n += 1
    return f"{base}_{n}"
```

**这段代码就是"clone 不可行"的官方承认**：两个 colony 的 id 相同时，框架唯一能做的就是改名。
`foo` 和 `foo_2` 是**两个不同的 colony**，不是同一个的两个副本。id 唯一性是硬约束，不是建议。

Go 侧同构（`colony_pivot_lean.go:213-222` `reserveSiblingColonyDir`）：
`worker.json` 或 `metadata.json` 存在 → 409「colony already exists — pick a different slug」。

#### 3.2 绝对路径被烧进 `worker.json` 的 binding

`core/framework/agents/queen/worker_definition.py:245+` `build_input_data`：

```python
``AgentLoop._build_initial_message`` so the worker can write tracker
rows (tracker.db) without deriving paths from layout assumptions.
...
data: dict[str, Any] = {"binding": binding.to_dict()}
```

注释把设计意图讲得很直白：worker **不靠"猜布局"推导路径**，而是从 binding 里读**绝对路径**。
Go 侧每条派生通道都**为新目录重新生成** binding（`colony_pivot_lean.go:80-84`
"tracker.db before worker.json, so its absolute path can be threaded into the worker's input_data binding"）。

→ 后果：把 `colonies/foo/` 整个 `cp -r` 成 `colonies/bar/`，里面每个 `worker.json`
的 binding 仍指向 `colonies/foo/`。**每个 worker 都会去写源 colony 的 tracker**——
这不是"复制得不完整"，这是**数据损坏**。

#### 3.3 session 内嵌 colony 绑定，卸载时要逐个置空

`SessionManager.unload_colony`（`session_manager.py:1276`）的副作用清单里有一条：
「把 `colony_id` / `binding` / `worker_path` 置空」。Go 侧 `DetachColony`
（`internal/server/session_chat_colony.go:60`）同构。

session 与 colony 是**双向绑定**，不是单向引用。clone 一个 colony 等于要重写
所有指向它的 session 的内嵌字段——而 session 是**独立于 colony 目录**存放的
（`queens/<queen>/sessions/...`），tar 里根本没有。

#### 3.4 一半的 colony 状态是进程内的活体，不在磁盘上

`unload_colony` 的完整副作用（`session_manager.py:1276`）说明 colony 的运行时状态包含：

- 该 session 的全部 trigger 定时器 + `active_timer_tasks`
- webhook 订阅 + `active_webhook_subs` + `active_trigger_ids`
- `available_triggers` 的广播状态

这些是 **`session_manager` 的进程内 dict**。`cp -r` 复制不到，`tar` 也打不进去。
clone 出来的是一个**没有定时器、没有 webhook、不会按时醒来的僵尸 colony**。

#### 3.5 全仓没有 export 路由——"导出"是客户端行为

`core/framework/server/routes_colonies.py:1` 的 docstring 写的是
`"HTTP routes for colony import/export — moving a colony spec between hosts."`
但**服务端只有 import，没有 export**（全仓 grep `colonies/export` / `handle_export` 零命中）。
注释里提到的 `cloud.ts:pushColony` 说明：**打包 tar 是桌面端自己干的**，服务端只负责收。

→ 这定义了 import 的设计意图：**跨主机搬 spec**，不是**同机分叉**。

#### 3.6 结论：成本收益完全倒挂

colony 真正值钱的东西只有三样：

1. **意图**（goal / handoff） → lean pivot 已经能精确搬运（§2.B），而且更干净
2. **任务结构**（task plan） → lean pivot 直接灌进新 colony 的 task list
3. **数据**（tracker 行 / data tables） → 有 `GET /api/colonies/{id}/data/tables/{table}/rows`
   导出通道，可以按表搬，不需要连库复制

而 clone 做的是：复制一堆**不可复制的**东西（活体状态）、**复制后有害的**东西（绝对路径）、
**复制不完的**东西（session 绑定），同时把**唯一有价值的**三样混在里面一起带过去。

**代价 ≈ 重写全部内嵌路径 + 处理 id 冲突；收益 ≈ 0。**

---

### 4. 事实上的克隆绕路：tar + import（可行，但会失真）

如果一定要副本，能走通的路是：

```bash
# 客户端侧打包（服务端无 export 端点）
tar -cf foo.tar -C ~/.hive/colonies foo

# 推给服务端，强制覆盖同名/改名
POST /api/colonies/import       # multipart, 含 name 字段可改名
  或
POST /api/colonies/import/init  # 分块，{filename, total_bytes, sha256, replace_existing?, name?}
```

`routes_colonies.py:1013-1030` 的既有逻辑：

```python
colony_id = name_override or top
target = COLONIES_DIR / colony_id
if target.exists():
    if not replace_existing:
        return web.json_response({"error": "colony already exists",
                                  "hint": "set replace_existing=true to overwrite"}, status=409)
    shutil.rmtree(target)
```

**代价清单**（这是"为什么它不算 clone"的实操版）：

| 失真项 | 后果 |
|---|---|
| `name_override` 改名 | `metadata.json` 里的 colony_id 与目录名可能不一致，靠后续 rename 逻辑兜 |
| `worker.json` 的 binding 绝对路径 | 仍指向**源** colony 的 tracker.db → worker 写错库（除非整套 `$HOME` 一起搬） |
| session 目录 | 不在 tar 里（在 `queens/<queen>/sessions/`），新 colony 无历史会话 |
| trigger / webhook | 进程内状态，不在 tar 里，全部丢失 |
| `replace_existing=true` | 是**覆盖**，不是**衍生**——源没了 |

所以这条路**只在换机器时成立**（`$HOME` 一致的前提下），**同机分叉实验会污染源**。

---

### 5. 那 UI 上为什么感觉"应该有 fork 按钮"

#### 5.1 更正：DM 侧有用户可点的手工入口

本节初版写成「两条通道都是模型弹窗驱动」——**这一条不准确**，已核实更正。
四层（路由 / API 封装 / UI 入口 / 测试）的完整对照见
[`colony-fork-ui-entry-audit.md`](./colony-fork-ui-entry-audit.md)，此处只留结论：

| 通道 | 用户能否主动点到 | 入口在哪 |
|---|---|---|
| #5 最小 bootstrap（空蜂群） | ✅ | 侧边栏 `+` → 「Create Colony」modal（`Sidebar.tsx:589`，提交 `sessionsApi.create` 无 `sourceSessionId`，`:247`） |
| #3 DM fork（搬对话） | ✅ | **DM 头部「Start Colony」按钮**（`queen-dm.tsx:2906`，`disabled={!sessionId}`），发 `{colonyId, colonyGoal, sourceSessionId}` |
| #4 lean pivot（搬意图） | ❌ **仅模型触发** | colony 页 `pivotPopup` 的全部赋值只有 SSE 一处（`colony-chat.tsx:1634`），其余三处都是清空（`:1081/:2346/:2389`），**没有任何按钮能打开它** |
| colony 复制 | ❌ | 路由层就不存在 |
| 分叉当前会话（不建 colony） | ✅ | 消息级 `GitBranch` 按钮 → `POST /sessions/{id}/fork` |
| 压缩后开新会话 | ⚠️ | `compact-and-fork` 仅在锁定时出现，入口条件过窄 |

#### 5.2 一个容易看错的细节：两个 dialog，不是一套复用

DM 页的 `cloneDialog`（`queen-dm.tsx:2942-3060`）是**超集**，按 `cloneSuggestion.sourcePhase`
分两支（`:2644` `isPivot`）：

- `sourcePhase === "colony"` → 只发 `colonyId + sourceSessionId`，goal/handoff **只读展示**
  （由 queen 写、存在 `session.pending_colony_pivot`）→ 走 **lean pivot**
- 否则 → 用户在输入框里自己写 goal + handover，拼进 `initialPrompt` → 走 **DM fork**

而 colony 页的 `pivotPopup`（`colony-chat.tsx:2436`）是**独立实现、只认 pivot 分支**
（`:1633` `if (data.source_phase !== "colony") break;`），且**只能由 SSE 打开**。

所以准确说法是：

- **DM 页**：手动「Start Colony」永远产出 **DM fork**；只有 queen 主动发 `suggest_colony`
  且 `source_phase="colony"` 时，同一个 dialog 才切到 pivot 语义。
- **colony 页**：pivot 弹窗是 queen 被 `new_colony` 拦截后**唯一的唤醒方式**——
  源码注释写明（`colony-chat.tsx:1615-1619`）："the queen is parked on `_input_ready`
  after a synthetic intercept; surfacing the popup is what gives the user a way to wake her"。
  它必须存在，否则 queen 会永远挂住；但它是**响应式**的，不是用户可主动发起的。

#### 5.3 为什么没有「Duplicate colony」按钮

后端没有对应能力，UI 也就没有在这件架构上不该做的事上放按钮（理由见 §3）。
若强行加，用户点下去只会得到一个 §3.6 描述的半损坏副本：
worker 写回源 colony 的 tracker、没有 trigger、没有历史会话。

#### 5.4 移植对等性

go_hive 与 Python 在这一项上**逐点一致，无移植缺口**：

| 项 | Python | Go |
|---|---|---|
| `Start Colony` 按钮 | `core/frontend/.../queen-dm.tsx:2900` | `go-hive/frontend/.../queen-dm.tsx:2906` |
| `pivotPopup` 仅 SSE 打开 | `colony-chat.tsx:1495`（赋值） | `colony-chat.tsx:1634`（赋值） |
| `Create Colony` modal | `Sidebar.tsx:580` | `Sidebar.tsx:589` |
| 后端通道锚点 | `routes_sessions.py:131-138` | `loader_colony_fork.go` / `colony_pivot_lean.go` 均带 `// Parity:` |

---

### 附录 A：证据索引

#### Python（`/Users/mac/hive/core/framework/`）

| 事实 | 锚点 |
|---|---|
| 四条 dispatch 分支原文 | `server/routes_sessions.py:131-138` |
| DM fork 分支 | `server/routes_sessions.py:180-217` |
| `_create_colony_from_source` | `server/routes_sessions.py:282-411` |
| 「已孵过 colony 不能再 fork」 | `server/routes_sessions.py:357` |
| 「源相位必须 independent/colony」 | `server/routes_sessions.py:351` |
| `_ColonyForkError` | `server/routes_sessions.py:254` |
| pending pivot 校验 | `server/routes_sessions.py:328-340` |
| pivot 清理 + 确认注入 | `server/routes_sessions.py:766-790`, `:793-831` |
| `fork_session_into_colony` 本体 | `server/routes_execution.py:1804` |
| `_deduplicate_colony_id` | `server/session_manager.py:323-339` |
| `_ensure_minimal_colony` | `server/session_manager.py:342` |
| `unload_colony` 副作用全表 | `server/session_manager.py:1276` |
| import/export docstring（只搬 spec 跨机） | `server/routes_colonies.py:1` |
| 分块上传协议 | `server/routes_colonies.py:445-484` |
| legacy tar 路径 + `replace_existing` | `server/routes_colonies.py:1000-1030` |
| scaffold = 无 queen 空壳 | `server/routes_colonies.py:1521-1556` |
| `build_input_data` 烧绝对路径 | `agents/queen/worker_definition.py:245-260` |

#### Go（`/Users/mac/hive/go_hive/go-hive/internal/`）

| 事实 | 锚点 |
|---|---|
| `CreateColonyFromSource` | `cli/loader_colony_fork.go:24` |
| 相位分流（colony→pivot / independent→DM fork） | `cli/loader_colony_fork.go:57-72` |
| `ColonySpawned` 一次性锁 | `cli/loader_colony_fork.go:73-79` |
| 源 queen loop 存活校验 | `cli/loader_colony_fork.go:75-79` |
| queen session 复制 | `cli/loader_colony_fork.go:130-135` |
| compaction 时序 | `cli/loader_colony_fork.go:136-146` |
| `createSiblingColonyFromColony` | `cli/colony_pivot_lean.go:45` |
| lean pivot 设计意图原文 | `cli/colony_pivot_lean.go:5-13` |
| `parseSiblingPivot`（只取三样） | `cli/colony_pivot_lean.go:177-190` |
| 新 colony 新建 binding | `cli/colony_pivot_lean.go:80-84` |
| `reserveSiblingColonyDir` 撞名 409 | `cli/colony_pivot_lean.go:213-222` |
| `POST /api/sessions` 调 fork 分支 | `server/routes_session_create.go:240-246` |
| session fork 本体 | `server/session/fork.go:143` |
| colony 路由全表（import/scaffold/rename/...） | `server/routes_colonies.go:42-78` |
| `DetachColony`（清 colony 绑定） | `server/session_chat_colony.go:60` |

#### 前端（UI 入口层，Python ↔ Go 逐点对照）

| 事实 | Python `core/frontend/src/` | Go `go-hive/frontend/src/` |
|---|---|---|
| DM 头部 `Start Colony` 按钮（手动 DM fork） | `pages/queen-dm.tsx:2900` | `pages/queen-dm.tsx:2906`（`disabled={!sessionId}`） |
| 同一 dialog 按 `sourcePhase` 分两支 | — | `pages/queen-dm.tsx:2644` `const isPivot = cloneSuggestion?.sourcePhase === "colony"` |
| pivot 分支只发 `colonyId + sourceSessionId` | — | `pages/queen-dm.tsx:2661-2672` |
| DM fork 分支拼 `initialPrompt` | — | `pages/queen-dm.tsx:2647-2655` |
| `suggest_colony` SSE 设 `cloneSuggestion` 并开弹窗 | `pages/queen-dm.tsx`（同构） | `pages/queen-dm.tsx:2117-2132` |
| colony 页 `pivotPopup` **仅 SSE 可打开** | `pages/colony-chat.tsx:1495`（唯一赋值） | `pages/colony-chat.tsx:1634`（唯一赋值）；`:1081/:2346/:2389` 全为清空 |
| pivot popup 拒绝 DM 变体 | — | `pages/colony-chat.tsx:1633` `if (data.source_phase !== "colony") break;` |
| 「必须弹」的原因（queen 被 park） | — | `pages/colony-chat.tsx:1615-1619` 注释原文 |
| `Create Colony` modal（通道 #5） | `components/Sidebar.tsx:580-586` | `components/Sidebar.tsx:589`；提交 `handleCreateColony` `:241` → `sessionsApi.create` `:247` |

#### 反证（"没有"的证据）

```bash
# 全局无 export 端点
$ grep -rn 'colonies/export\|handle_export' core/framework/ --include=*.py
（零命中）

# 全局无 colony clone/duplicate 语义
$ grep -rniE "colony[_-]?(fork|clone|duplicate|copy)" core/framework/ --include=*.py
→ 只命中 fork_session_into_colony 系列（session fork），无 colony→colony

# 两侧都没有 POST /api/colonies
$ grep -rn 'POST /api/colonies"' core/framework/server/*.py go-hive/internal/server/*.go
（零命中）
```

---

## Part III — fork / clone 的四层 UI 入口核实

> 分册原文完整收录：[`colony-fork-ui-entry-audit.md`](./colony-fork-ui-entry-audit.md)（标题降一级，正文与代码块逐字未改）

> 结论文档。**未改动任何代码**。所有判定附 `file:line`。
> 更正对象：`docs/colony-fork-clone.md` §5 把两条 fork 通道的 UI 一律记为
> 「模型弹窗驱动」——**这一条不准确**，DM 侧存在用户可点的手工入口。
> 姊妹文档：`colony-fork-clone.md`（通道语义）、`colony-multi-session-gap.md`（多 session）。

---

### 0. TL;DR

| 用户想做的事 | 后端通道 | 用户能否点到 | 缺在哪一层 |
|---|---|---|---|
| 从侧边栏开一个空蜂群 | #5 最小 bootstrap | ✅ 侧边栏 `+` | 无缺口 |
| 从一个 DM 对话开蜂群（搬对话） | #3 DM fork | ✅ DM 头部 `Start Colony` + 消息级分支 | 无缺口（此前文档误判） |
| 从 colony 开兄弟 colony（搬意图） | #4 lean pivot | ❌ 仅模型触发 | **UI 入口层** |
| 复制一个现有 colony | **不存在** | ❌ | 路由层即不存在 |
| 分叉当前会话（不建 colony） | `POST /sessions/{id}/fork` | ✅ 消息级 `GitBranch` 按钮 | 无缺口 |
| 压缩后开新会话 | `POST /sessions/{id}/compact-and-fork` | ⚠️ 仅锁定时出现 | 入口条件过窄 |

一句话：**「clone 一个 colony」三层全缺（路由/封装/UI），但「从 DM 开 colony」和
「会话分叉」都是有手工入口的。** 用户感到"没有入口"，最可能撞的是
**colony → 兄弟 colony**（只有模型能触发）和 **colony 复制**（压根没有）。

---

### 1. 判定方法

按四层逐个核对，任何一层断开即记为缺口：

1. **路由层** — `internal/server/*.go` 里有没有 handler
2. **API 封装层** — `frontend/src/api/*.ts` 里有没有对应函数
3. **UI 入口层** — 有没有**用户能点**的控件（区别于模型/SSE 驱动的弹窗）
4. **测试层** — 后端 `*_test.go` / 前端 `*.test.tsx` 是否覆盖

"模型驱动"不算用户入口：弹窗要等 queen 主动调用工具才出现，用户无法主动发起。

---

### 2. 五条创建通道 × 四层矩阵

| # | 通道 | 路由层 | API 封装 | UI 入口（用户可点？） | 测试 |
|---|---|---|---|---|---|
| 1 | 空壳 scaffold | ✅ `routes_colonies.go:60` | ✅ `colonies.ts:36` `scaffold()` | ❌ **零调用点** | 后端 ✅ / 前端 — |
| 2 | tar 导入 | ✅ `routes_colonies.go:42-57` | ❌ **无封装** | ❌ 无任何控件 | 后端 ✅ / 前端 — |
| 3 | DM fork | ✅ `routes_session_create.go:240-246` | ✅ `sessions.ts:42` `create()` | ✅ **两处手工入口** | 后端 ✅ / 前端 ❌ |
| 4 | lean pivot（兄弟 colony） | ✅ 同 #3 分支 | ✅ 同上 | ❌ **仅 SSE 弹窗** | 后端 ✅ / 前端 ❌ |
| 5 | 最小 bootstrap | ✅ 同 #3 无 source 分支 | ✅ 同上 | ✅ 侧边栏 `+` | 后端 ✅ / 前端 ❌ |

另有两条**不建 colony 的会话分叉**，容易与上面混淆：

| 通道 | 路由层 | API 封装 | UI 入口 | 产物 |
|---|---|---|---|---|
| session fork | ✅ `routes_session_fork.go` | ✅ `sessions.ts:208` `fork()` | ✅ 消息级分支按钮 | 同 queen 的新 DM 会话 |
| compact-and-fork | ✅ `routes_execution.go:64` | ✅ `execution.ts:84` | ⚠️ 仅锁定态 | 同 queen 的新 DM 会话 |

---

### 3. UI 入口逐条定位

#### 3.1 侧边栏 `+`：空蜂群（通道 #5）

- 控件：`components/Sidebar.tsx:496-503`，`title={t("Create colony")}`
- 表单：`Sidebar.tsx:588-640`（选 Queen / 填 slug / 可选 Goal）
- 提交：`Sidebar.tsx:241` `handleCreateColony` → `sessionsApi.create({ colonyId, colonyGoal, queenName, initialPhase: "colony" })`
- **无 `sourceSessionId`** → 落到最小 bootstrap 分支，**不搬对话**，新 queen 直接进 colony 相位。

这是最容易被忽略的一条：**用户从来就能凭空开一个蜂群**，只是它不带任何历史。

#### 3.2 DM 头部 `Start Colony`：搬对话开蜂群（通道 #3）—— 此前文档漏记

- 控件：`pages/queen-dm.tsx:2903-2912`
  ```tsx
  <button onClick={() => setCloneDialogOpen(true)} disabled={!sessionId}>
    <Plus /> {t("Start Colony")}
  </button>
  ```
- 它挂在 `ChatPanel` 的 `headerAction` 上（`queen-dm.tsx:2878`），而 `headerAction`
  在 `ChatPanel.tsx:4117` 无条件渲染 → **任何 DM 会话都看得到，不等模型**。
- 点开后 `cloneSuggestion` 为 `null`，弹窗走第三个文案分支
  `"Set Up a Colony"`（`queen-dm.tsx:2955-2959`），此时界面让你填
  Colony name + 可选 brief（`queen-dm.tsx:2988-2995`、`:3004`）。
- 提交 `handleColonySpawn`（`queen-dm.tsx:2617`）：
  ```tsx
  const live = await sessionsApi.create({
    colonyId: colony, colonyGoal: initialPrompt || undefined,
    sourceSessionId: sessionId, queenName: queenId || undefined,
    initialPhase: "colony",
  });
  ```
  → 通道 #3：复制 + 压缩源对话，并把源 DM 标记 `ColonySpawned` **永久锁死**。

所以 `colony-fork-clone.md` §5 那张表写「Create Colony popup（`suggest_colony` 驱动）」
**只描述了其中一条来路**。同样一个弹窗有两种开启方式：

| 开启方式 | 触发者 | `cloneSuggestion` | 弹窗标题 |
|---|---|---|---|
| SSE 事件（queen 调 `suggest_colony`） | 模型 | 有值 | `Create colony '{name}'?` |
| 点 `Start Colony` 按钮 | **用户** | `null` | `Set Up a Colony` |

对应的 i18n 也在：`i18n/zh/pages.ts:209`「Start Colony」→「创建蜂群」、
`:212`「Set Up a Colony」→「设置蜂群」。

#### 3.3 colony 页 pivot 弹窗：兄弟 colony（通道 #4）—— 真正的入口缺口

- 唯一触发点：`pages/colony-chat.tsx:1634`，在 SSE 事件处理里
  ```tsx
  if (data.source_phase !== "colony") break;
  setPivotPopup({ goal, handoff, taskCount });
  ```
- `setPivotPopup` 全仓只有这一处调用（其余 `:1081`、`:2346`、`:2389` 都是置 `null`）。
- `colony-chat.tsx` **完全没有 `headerAction`**，也没有任何按钮能打开这个弹窗
  （`grep "Start Colony\|New Colony"` 零命中）。
- 结论：**用户无法主动从当前 colony 派生兄弟 colony**，只能等 queen 自己判断
  该工作是 off-goal 并调用 `task_create(new_colony=true)`。

这就是"功能上没有入口"最典型的形态：能力完整、弹窗代码就位、只是没有触发按钮。

#### 3.4 消息级分支按钮：会话分叉（不建 colony）

- 回复气泡：`ChatPanel.tsx:304-309`，`title="Branch from here — continue in a new session that ends at this reply"`，`<GitBranch/>` 图标
- 用户消息：`ChatPanel.tsx:2428-2436`，`title="Edit in a new branch — continue from just before this message"`
- 提交：`queen-dm.tsx:1481` `sessionsApi.fork(sessionId, before)` → `POST /api/sessions/{id}/fork`
- 产物是**同 queen 的新 DM 会话**，不产生 colony。用户侧表现为"从这条消息重开一个分支"。

#### 3.5 锁定态 `Compact & start new session`

- `ChatPanel.tsx:4493` `{colonySpawned ? (…) : (…)}`，按钮在 `:4509`。
- 只有 `colonySpawned === true`（DM 已经孵过 colony）时才出现，用来给被锁死的
  DM 一条"压缩后重开"的出路。
- 普通会话里没有这个按钮，因此 `compact-and-fork` 作为独立能力**没有常规入口**。

#### 3.6 侧边栏蜂群菜单：只有改名和删除

`components/SidebarColonyItem.tsx`：`Rename`（`:253`）、`Delete colony`（`:260`）。
没有 Duplicate / Clone / Copy。这与 `colony-fork-clone.md` §3 的架构结论一致
（整目录复制会带坏绝对路径 binding），属于**有意不做**而非漏做。

---

### 4. 死代码与未接线清单

| 项 | 位置 | 状态 |
|---|---|---|
| `coloniesApi.scaffold()` | `api/colonies.ts:36` | 全仓**零调用点** |
| `POST /api/colonies/import*`（6 条路由） | `routes_colonies_import.go:705+` | 前端**无 API 封装、无 UI** |
| `colonySessionsApi.active()` | `api/sessions.ts:236` | 零调用（详见姊妹文档 §3.2） |
| colony clone / duplicate | — | 路由层不存在 |

`scaffold` 零调用值得单独提一句：`Sidebar.tsx:241` 那条手工建群走的是
`sessionsApi.create`（会 bootstrap 出最小 worker），而不是 `scaffold`。
两条路径在磁盘上的产物接近，`scaffold` 是给"先落盘、暂不启动 queen"的场景
（免费用户流程）准备的，但当前 UI 没有用它。

---

### 5. 测试层：前端是空的

后端齐备（本轮实测 `go test` 全绿）：

- `internal/server`：19 条 fork/superseded 相关用例通过，含
  `TestCreateSessionForkBranch`、`TestCompactAndForkCompactsIntoFreshSession`、
  `TestForkQueenSessionWithHandoffSeedsSuccessor`、`TestChatRejectsSupersededSession`
- `internal/cli`：5 条 colony fork 用例通过，含
  `TestColonyForkCompactionSummarizesInheritedTranscript`、
  `TestColonyForkFailsSoftWhenCompactionUnavailable`

前端：

```
$ grep -rln "Start Colony|onBranch|Edit in a new branch|compactAndFork" \
    frontend/src --include=*.test.tsx
（零命中）
```

**没有任何前端测试覆盖这三个入口。** 也就是说 `Start Colony` 按钮、消息级分支、
锁定态压缩按钮目前都是"改坏了没人知道"的状态。

---

### 6. 若要补入口，缺的具体是三处（仅供决策，未实施）

| 目标 | 需要动的地方 | 规模 |
|---|---|---|
| colony 页能主动派生兄弟 colony | `colony-chat.tsx` 加 `headerAction` + 按钮打开 `pivotPopup`；但 lean pivot 依赖 `session.pending_colony_pivot`，**后端必须先支持无 pivot 的手工派生**（当前无 pending 会 409） | 后端 + 前端 |
| 常规会话能压缩分叉 | 去掉 `ChatPanel.tsx:4493` 的 `colonySpawned` 门禁，或复制一个常驻按钮 | 纯前端 |
| 侧边栏能复制蜂群 | 需要后端新增语义（且要先解决 binding 绝对路径重写），`colony-fork-clone.md` §3 论证了不建议做 | 后端为主 |

第二条成本最低（纯前端），但要注意 `compactingAndForking`、`superseded_by` 锁、
导航到新会话这三块状态是跟 `colonySpawned` 场景绑着写的，得一起看。

---

### 附录：本轮核实命令

```bash
# 路由层
python3 -c "import json;d=json.load(open('contracts/api-routes.json'));..."   # 冻结路由表
grep -rn 'sessions/{session_id}/fork' go-hive/internal --include=*.go

# API 封装层
grep -n "^  [a-zA-Z]*:" go-hive/frontend/src/api/sessions.ts
grep -n "^  [a-zA-Z]*:" go-hive/frontend/src/api/colonies.ts

# UI 入口层
grep -rn "sessionsApi.create" go-hive/frontend/src --include=*.tsx
grep -rn "setCloneDialogOpen(true)\|setPivotPopup" go-hive/frontend/src
grep -rn "coloniesApi\." go-hive/frontend/src --include=*.tsx

# 测试层
go test ./internal/server -run 'Fork|Superseded|CompactAndFork' -count=1
go test ./internal/cli -run 'ColonyFork|ColonyPivot' -count=1
grep -rln "Start Colony\|onBranch" go-hive/frontend/src --include=*.test.tsx
```

---

## Part IV — task_create(new_colony=true) 的触发门禁

> 分册原文完整收录：[`colony-pivot-gating-gap.md`](./colony-pivot-gating-gap.md)（标题降一级，正文与代码块逐字未改）

范围：only 结论与证据，不含代码改动。仓库根 `go_hive`（Go）/ `hive`（Python）。

### 1. 它不是工具，是合成拦截

两侧都在 executor 之前拦下这次调用，payload 走 `TurnResult`：

- Go：`internal/agentloop/colony_dispatch.go:111-119` `interceptColonyDispatch`
- Python：`core/framework/agent_loop/agent_loop.py:5178` `elif tc.tool_name == "task_create" and tc.tool_input.get("new_colony") is True:`

因此「能否触发」要分三层看，三层全过才弹 Create Colony 弹窗。

### 2. 三层门禁

#### 2.1 模型可见性（相位决定字段）

`internal/cli/session_tools_task_pivot.go:43-59`：`record.ColonyID == ""` → `enableTaskPivot`（`new_session`）；否则 → `enableColonyTaskPivot`（`new_colony`）。同一相位只暴露一个 pivot 字段。

#### 2.2 运行时门禁（顺序）

`internal/agentloop/colony_dispatch.go:195-260` `interceptNewColonyPivot`：

| # | 条件 | 失败表现 |
|---|---|---|
| 1 | `agentCtx.StreamID == "queen"` | `ColonyPivotQueenOnlyError` |
| 2 | live phase 为空或 `colony` | `ColonyPivotPhaseErrorFormat`（带当前相位） |
| 3 | `goal` 非空 | `ColonyPivotGoalError` |
| 4 | `handoff` 非空 | `ColonyPivotHandoffError` |
| 5 | `tasks` 非空数组 | `ColonyPivotTasksError` |
| 6 | sink 不否决 | sink 返回的文本作 `ERROR: ...` |

参数类型：Go `:114` 断言 `.(bool)`，Python `is True` 身份比较 —— 传 `"true"` / `1` 两侧都不认（一致）。

#### 2.3 host 侧兑现

- park 时挂 `pending_colony_pivot`：`internal/server/chat_colony_dispatch.go:35-42`
- accept 路由查 `HasPendingColonyPivot()`：`internal/server/routes_session_colony.go:218`
- colony 相位无 pending pivot → 409：`internal/cli/colonyfork/loader_fork.go:53-63`
- 源 queen executor 不在 / 正在初始化 → 503：`internal/cli/colonyfork/pivot_lean.go:161` `validateSiblingSourceQueen`
- 新建成功置 `ForkKickoffPending = true`：`colony_pivot_lean.go:134`

### 3. 为什么这么设计（代码注释给出的理由）

- **拦截而非执行器**：弹窗等用户可达数分钟，`tool_call_timeout_seconds` 为 60s，放执行器里会被 `asyncio.wait_for` 取消并向 queen 报工具超时。Python 注释记录现场：`agent_loop.py:5182-5194`，linkedin_4 session 20260519，queen 转而自己做越界工作。
- **queen-only**：worker 不产 colony。
- **colony-only**：DM 相位已有 `new_session` 与 `suggest_colony`，同相位不应有两个 pivot。
- **goal/handoff/tasks 必填**：新 colony 不继承任何东西；无 handoff 的新 queen 无从开始，`tasks` 是 `seedSiblingTaskPlan` 灌入的计划。

### 4. 缺口：Go 的 pivot sink 没有状态级否决

Python `core/framework/server/queen_orchestrator.py:50-64` 的 sink 有两个否决：

1. `session.fork_kickoff_pending` 为真 → 拒绝 pivot（防止 A→B→C 链式分叉，handoff 里的分歧检测可能在新 colony 的合成 kickoff 轮再次触发）
2. `session.pending_colony_pivot` 已存在 → 拒绝再开弹窗（一个 session 同时只允许一个）

Go 对应实现 `internal/server/chat_colony_dispatch.go:20-31` `sinkColonyPivot` 无条件 `return ""`，注释自陈「this runtime has no fork-kickoff guard to apply」。

但字段本身在 Go 是存在的，且被完整地设置与清除，只是**从未被读作否决条件**：

- 定义：`internal/server/session.go:82-87`
- 置 true：`internal/cli/colonyfork/pivot_lean.go:134`、`internal/server/session_fork_handoff.go:209`
- 置 false：`internal/server/chat_routes.go:98-99`、`internal/server/adapters_channels.go:143`
- 读作门禁：**无**

#### 覆盖精确定位（避免误判为「机制坏了」）

机制本身是通的，且有用例：

- `internal/agentloop/colony_dispatch_test.go:340` `TestTaskCreateNewColonySinkVetoSkipsThePopup` —— 注入一个返回否决文本的 sink，断言弹窗不弹、`PendingColonyPivot` 为空、模型收到 `ERROR: ...`。**机制已测。**
- `internal/agentloop/colony_dispatch_test.go:199/249` —— 五道运行时门禁均已覆盖（`queen_only`、`colony_phase_only`、`goal`、`handoff`、`tasks`、`empty_tasks`）。

缺的是**生产侧接线**，不在机制：

- `sinkColonyPivot` 在全部 `*_test.go` 中零引用（`grep -rn "sinkColonyPivot" --include=*_test.go` 无输出）。
- `ForkKickoffPending` 的用例只覆盖「清除」（`internal/server/chat_routes_supersession_test.go:44` `TestChatClearsForkKickoffPending`、`:22` 被 superseded 时不得清除），无一条覆盖「被 fork 的 colony 上 pivot 应被否决」。

即：通道建好了，夹具证明通道能用，但真正插进去的那个函数返回恒空。

#### 后果

- 刚 fork 出的 colony 在合成 kickoff 轮可再次 pivot → 链式分叉，Python 侧被明确挡住。
- 同 session 连续两次调用会静默覆盖 stash（`rememberPendingColonyPivot` 直接赋值），而不是告知模型「弹窗已开着等用户」，模型会以为自己成功了。

#### 修复方向（未实施）

让 `sinkColonyPivot` 读 `r.deps.Session.ForkKickoffPending` 与 `HasPendingColonyPivot()`，按 Python 两段文案否决。两处状态均已在结构体内，不涉及跨包类型变更（`PivotPayloadSink` 当前是 `any`，`colonyPivotSinkVeto` 已支持 `func(map[string]any) string` 形状）。同时补一条 pinning test，锚点 `framework/server/queen_orchestrator.py::_make_pivot_payload_sink`。

### 5. 复现验证

```
go test ./internal/agentloop/ -run 'TestTaskCreateNewColony|TestSuggestColony' -v
go test ./internal/server/  -run 'ForkKickoff|Supersession'
```

实测结果（2026-11-24）：agentloop 10 个用例全 PASS；server 侧 PASS。说明缺口是**未被实现的行为**，不是实现错误 —— 现有断言全绿，因为它们从未断言过 Python 的那两条否决。

注意：用 `-run ColonyDispatch` 会得到 `[no tests to run]`，用例名里没有这个词干，不要据此判断用例通过。

---

## Part V — suggest_colony 的派发链与错误文本

> 分册原文完整收录：[`colony-suggestion-dispatch.md`](./colony-suggestion-dispatch.md)（标题降一级，正文与代码块逐字未改）

> Lane: `colony-suggestion-dispatch`. Two queen tool calls open the "Create
> Colony" popup. Both are **framework-level** intercepts in the agent loop:
> the registered executor never runs, the loop returns a synthetic result to
> the model, and the host parks the turn (`colony_suggestion`) after emitting
> `COLONY_SUGGESTION_REQUESTED`.
>
> Python reference: `core/framework/agent_loop/agent_loop.py:5076-5175`
> (`suggest_colony`) and `:5178-5260` (`task_create(new_colony=true)`).

### 1. Dispatch chains

#### 1.1 DM `suggest_colony` (independent phase)

1. The queen calls `suggest_colony(colony_id, reason?)`.
2. `internal/agentloop/colony_dispatch.go` intercepts it before
   `executeToolBatch`:
   - non-queen stream → queen-only error (ordinary tool error; turn goes on);
   - phase provider says anything but `independent` → phase error;
   - slug must match `^[a-z0-9_]+$` (after trimming);
   - success → synthetic "popup opened" tool result, `TurnResult.PendingColonySuggestion`
     carries `{colony_id, reason}`, and the turn ends after the batch.
3. `ChatRuntime.runTurn` stores the payload, parks on
   `agentloop.ParkReasonColonySuggestion`, and publishes
   `colony_suggestion_requested` (DM variant) before `execution_completed`.
4. The cursor's `pending_input` carries `colony_suggestion`, so a restarted
   runtime re-announces the popup.
5. Accept: the frontend POSTs `/api/sessions` with `colony_id` +
   `source_session_id`; the backend forks (DM path). Dismiss: the frontend
   injects a normal chat message ("Dismissed colony suggestion…").

#### 1.2 Colony `task_create(new_colony=true)` (colony phase)

1. The queen calls `task_create(new_colony=true, goal, handoff, tasks)`.
2. The loop intercepts:
   - non-queen → queen-only error;
   - phase must be `colony` (when a phase provider exists);
   - `goal`, `handoff`, and a non-empty `tasks` array are required, each with
     the upstream error text;
   - the optional `PivotPayloadSink` runs first (it can veto with an error
     string); on success it stashes the payload on
     `session.pending_colony_pivot` while the call is still in flight;
   - success → synthetic "popup opened" tool result,
     `TurnResult.PendingColonyPivot` carries
     `{goal, handoff, tasks, source_phase:"colony"}`, turn ends after the batch.
3. `ChatRuntime.runTurn` parks on `colony_suggestion` and emits the colony
   variant (`colony_id=""`, `source_phase="colony"`, `goal`, `handoff`,
   `task_count`).
4. Dismiss: `POST /api/sessions/{id}/dismiss-colony-pivot` injects
   `colonyPivotDismissMessage` (`routes_session_colony.go`) and clears the
   pivot, waking the parked turn.
5. Accept: the frontend POSTs `/api/sessions` with `colony_id` +
   `source_session_id`; see §5 (Colony pivot accept) for the lean-handoff path.

### 2. Error texts (byte-exact)

| Case | Python | Go constant | Text |
|---|---|---|---|
| suggest, non-queen | `agent_loop.py:5083-5096` | `ColonySuggestionQueenOnlyError` | `ERROR: suggest_colony is queen-only. Workers fan out via run_worker inside an existing colony.` |
| suggest, wrong phase | `agent_loop.py:5100-5133` | `ColonySuggestionPhaseError` | `ERROR: suggest_colony is only available in the independent (DM) phase. You are already inside a colony — fan out with run_worker, schedule recurring runs with set_trigger, or share protocol with workers via write_skill.` |
| suggest, bad slug | `agent_loop.py:5135-5147` | `ColonySuggestionSlugError` | `ERROR: colony_id must be lowercase alphanumeric with underscores (e.g. 'morning_hn_digest'). The popup is pre-filled with this slug, so make it user-friendly.` |
| pivot, non-queen | `agent_loop.py:5198-5208` | `ColonyPivotQueenOnlyError` | `ERROR: task_create(new_colony=true) is queen-only. Workers don't spawn colonies.` |
| pivot, wrong phase | `agent_loop.py:5210-5226` | `ColonyPivotPhaseErrorFormat` | `ERROR: task_create(new_colony=true) is colony-only (currently '<phase>'). In DM, use new_session for unrelated work, or suggest_colony to spawn the first colony.` |
| pivot, no goal | `agent_loop.py:5228-5238` | `ColonyPivotGoalError` | <code>ERROR: task_create(new_colony=true) requires a `goal` — state the new colony's purpose in one sentence, in the user's terms. The new colony anchors on this.</code> |
| pivot, no handoff | `agent_loop.py:5240-5250` | `ColonyPivotHandoffError` | <code>ERROR: task_create(new_colony=true) requires a `handoff`. The new colony inherits NOTHING from this conversation; without a handoff its queen starts blind. Write a complete, objective brief: user goal in their terms, concrete data (names, URLs, IDs, file paths, account to use, exact requirements), decisions made and options ruled out, constraints, what 'done' looks like.</code> |
| pivot, no tasks | `agent_loop.py:5252-5260` | `ColonyPivotTasksError` | <code>ERROR: task_create(new_colony=true) requires a non-empty `tasks` array — the plan that gets seeded into the new colony.</code> |

Success results (model-visible, synthetic):

- suggest: `Colony creation popup opened with colony_id='<slug>'. Waiting for the user to confirm or dismiss. …`
- pivot: `Colony pivot popup opened (goal: <goal[:80]>). Waiting for the user to confirm a slug and create the new colony, or dismiss. …`

### 3. Payload fields

`COLONY_SUGGESTION_REQUESTED` (`eventbus.EmitColonySuggestionRequested`):

| Field | DM variant | Colony pivot variant |
|---|---|---|
| `colony_id` | queen-proposed slug | `""` (user fills it) |
| `reason` | optional queen rationale | absent |
| `source_session_id` | source session id | source session id |
| `source_phase` | absent | `"colony"` |
| `goal` | absent | queen-authored goal |
| `handoff` | absent | queen-authored brief |
| `task_count` | absent | `len(tasks)` |

Stashed payloads:

| Where | DM | Colony |
|---|---|---|
| `TurnResult` | `PendingColonySuggestion` `{colony_id, reason}` | `PendingColonyPivot` `{goal, handoff, tasks, source_phase}` |
| `ChatRuntime` | `pendingColonySuggestion` | `pendingColonyPivot` |
| `Session` | — | `session.pending_colony_pivot` (same map) |
| cursor `pending_input` | `colony_suggestion` | `colony_pivot` |
| park reason | `colony_suggestion` | `colony_suggestion` |

### 4. Phase tool surface

- `suggest_colony` is advertised in the independent phase only:
  `ChatRuntime.toolsForTurn` → `filterToolsForPhase` (adds the synthetic
  builder when the catalogue lacks it, drops it in colony), and
  `PhaseToolSurface.GetCurrentTools` mirrors the same gate for
  `/api/sessions/{id}/live_tools`.
- Colony-phase `task_create` exposes `new_colony` + `handoff`
  (`enableColonyTaskPivot`, wired for created and preloaded colony sessions).
  The handler is a defensive stub: if it ever runs, the intercept failed and
  the model gets a wiring-bug error. Limitation: a session created as DM and
  later attached to a colony via `POST /api/sessions/{id}/colony` keeps the
  `new_session` schema for the rest of its life (the catalogue is built once
  at create time); only sessions created/preloaded with a colony get
  `new_colony`.
- DM-phase `task_create` keeps `new_session` + `handoff` (existing wiring).

### 5. Accept/dismiss paths

| Path | Status |
|---|---|
| DM dismiss (normal chat message) | works |
| Colony pivot dismiss route | works (`handleDismissColonyPivot`, pending pivot cleared) |
| DM accept fork (`POST /api/sessions` + `source_session_id`) | fork exists; wake-up injection and `COLONY_CREATED` added here |
| DM accept: compact source transcript into the queen seed | **implemented** — `colony_fork_seed.go` copytree-merges the source queen session, rewrites `meta.json`, schedules a bounded background compaction into the colony's `seed_conversation`, and awaits the marker before opening the session; fail-soft to the raw copied transcript (`gap:dm_fork_seed_compaction` fixed, commit `2f73bbfd`) |
| Colony pivot accept (lean handoff: sibling colony seeded from `goal`/`handoff`/`tasks`, no compaction, no spawn lock) | **implemented** — `colony_pivot_lean.go` creates the sibling colony, seeds the handoff-only queen transcript and the task plan, leaves the source colony live and unlocked, and wakes the source queen (`gap:colony_pivot_lean_handoff` fixed, commit `96e64c62`) |

> 2026-11-24 更新：上述残余已在 `de827224` 修复。DM fork 的 `worker.json` 通过 `colony.BuildMeta` 继承 live queen 的 tool snapshot、phase-filtered skills catalog、protocols、skill dirs、loop_config、queen phase/id、tracker binding、searchable_tools 与 spawned_from/at；源会话 meta 写入 `agent_path`/`agent_name` 和 source binding/ColonyID；没有 live queen 时在创建 colony 目录前返回 503。`gap:dm_fork_worker_surface` 已标 fixed。

### 6. Tests

| Test | Parity |
|---|---|
| `agentloop/TestSuggestColonyIsQueenOnly` | `agent_loop.py:5083-5096` |
| `agentloop/TestSuggestColonyRejectsColonyPhase` | `agent_loop.py:5100-5133` |
| `agentloop/TestSuggestColonyRejectsInvalidSlug` | `agent_loop.py:5135-5147` |
| `agentloop/TestSuggestColonySuccessParksWithPayload` | `agent_loop.py:5150-5175` |
| `agentloop/TestSuggestColonyWithoutPhaseProviderSkipsPhaseGate` | `agent_loop.py:5100-5106` |
| `agentloop/TestTaskCreateNewColonyGates` | `agent_loop.py:5178-5226` |
| `agentloop/TestTaskCreateNewColonyRequiresGoalHandoffAndTasks` | `agent_loop.py:5228-5260` |
| `agentloop/TestTaskCreateNewColonySuccessParksWithPayload` | `agent_loop.py:5270-5330` |
| `agentloop/TestTaskCreateNewColonySinkVetoSkipsThePopup` | `agent_loop.py:5272-5295` |
| `agentloop/TestTaskCreateWithoutNewColonyStillExecutes` | intercept boundary |
| `server/TestSuggestColonyParksAndEmitsDMVariant` | `_await_user_input` DM event |
| `server/TestTaskCreateNewColonyParksStashesPivotAndEmitsColonyVariant` | `_await_user_input` colony event |
| `server/TestColonyPivotParkPersistsCursorPayloadAndDismissWakes` | cursor persistence + dismiss route |
| `server/TestRestoredColonySuggestionReannouncesAfterRestart` | restored-wait re-announce |
| `server/TestToolsForTurnAdvertisesSuggestColonyOnlyInIndependentPhase` | `_phase_tools` |
| `cli/TestEnableColonyTaskPivotAdvertisesNewColonyAndStubRefusesExecution` | `_request_new_colony_with_plan`, `PivotHandler` |
| `cli/TestCreateColonyFromSourceWakesSourceQueenAndPublishesColonyCreated` | `_inject_colony_confirmation`, `COLONY_CREATED` |
| `cli/TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta` | `fork_session_into_colony` (copytree + meta) |
| `cli/TestCreateColonyFromSourceAwaitsCompactionBeforeInitialPrompt` | `fork_session_into_colony` (compaction await) |
| `cli/TestCreateColonyFromSourceSpawnsLeanHandoffSibling` | `_create_sibling_colony_from_colony` (lean handoff) |

### 7. Gates

```
gofmt -l internal/ cmd/            # empty
go vet ./...
go test ./internal/agentloop ./internal/server ./internal/tasks ./internal/cli -count=1
make parity
bash scripts/merge_postcheck.sh    # exit 0
```
