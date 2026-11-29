# Colony 多会话能力与 UI 入口缺口

> 结论日期：2026-11-24 · 参照基线 Python `1.0.15`（`ee4eef33`）· go_hive HEAD
> 本文只陈述事实与列举方案，**未改动任何代码**。
> 相关既有文档：`docs/session-create.md`（`POST /api/sessions` 的 `colony_id` 语义）
> 姊妹文档：[`colony-fork-clone.md`](./colony-fork-clone.md)（colony 派生通道与为何没有 clone）、
> [`colony-fork-ui-entry-audit.md`](./colony-fork-ui-entry-audit.md)（fork/clone 的四层 UI 入口对照）

---

## 0. TL;DR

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

## 1. 数据模型：结构上允许一个 colony 有 N 个 session

### 1.1 目录布局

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

### 1.2 列表端点返回的是数组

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

### 1.3 多 session 是怎么产生的

| 来源 | 机制 |
|---|---|
| fork | `POST /api/sessions/{session_id}/fork` → `routes_sessions.py:641` 在目标 meta 打 `colony_fork: True`（注释：`exclude from queen DM history`） |
| 冷恢复 / 重启 | 运行时丢失 session 后前端用 `queen_resume_from` 重新 `create`，同 id 归位；失败时 `session_manager.py:977-983` 会 fallback 成 queen-only 会话，**留下一条新目录** |
| 换 queen | 同一 colony 用不同 `queen_name` 打开，落在 `colonies/<cid>/queens/<另一个 q>/sessions/` 下 |

`_summarize_session_dir(..., skip_colony_fork=...)` 的语义差异也印证这一点：
- queen DM 历史 `list_cold_sessions()` 传 `True`（`:2202`），过滤掉 `colony_fork`
- colony 历史 `list_colony_sessions()` 传 `False`（`:2249`），**把这些 fork 会话当作 colony 自己的对话保留**

### 1.4 实测分布（本机 `.hive_go`）

```
colonies/go_hive/         -> 1 session dir   (queen_custom_72601/sessions/session_20261124_161037_...)
colonies/go_hive_product/ -> 1 session dir   (queen_custom_72601/sessions/session_20261124_170044_...)
colonies/go_hivekaif/     -> 0 session dirs
queens/ (DM 树)           -> 11 session dirs
```

产品实际使用形状很清楚：**queen DM 累积 11 条，colony 各自只有 1 条**。数据结构允许 N 条，但没有任何用户行为在产生第 2 条。

---

## 2. 语义层：没有「当前会话」指针，只有派生

### 2.1 active-session 是算出来的，不是选出来的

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

### 2.2 既没有排他约束，也没有会话配额

在 `session_manager.py` 里搜 「already / exclusive / one session / 409」只有两处相关：

- `:579` `raise ValueError(f"Session '{resolved_id}' already exists")` —— session id 冲突，与 colony 无关
- `:1028` `raise ValueError(f"Session '{session.id}' already has colony '{session.colony_id}'")` —— **方向是「一个 session 不能绑两个 colony」**，反向不成立。一个 colony 不禁止多个 session。

- `:933-938` 的「If this colony's live session already exists (user navigated back), return it directly」**是幂等复用，不是排他**：只在 `queen_resume_from` 命中且 `worker_path` 相同时直接返回已有对象。

### 2.3 结构上不禁止并存，但共享状态只有一份

- Python 的会话表 `_sessions: dict[str, Session]`（`session_manager.py:420`）**只按 session_id 建键**；全仓没有任何 `colony_id → live session` 的索引或反查函数（写入只有 `:593`，读取只有 `:937`）。
- 两侧都没有 colony 级锁。唯一的 `.lock` 是 `session_manager.py:1563` 的 `queen_dir / ".janitor.lock"`（压缩守护用），与 colony 绑定无关。
- 结论：**「一个 colony 同时挂两个 live session」在数据层是被允许的**，没有代码会拒绝。

但共享资源只有一份，见 §6.2。

---

## 3. UI 层：缺口精确定位

### 3.1 前端 API 层是齐全的

`frontend/src/api/sessions.ts:226-240`：

```ts
export const colonySessionsApi = {
  list: ...    // GET /api/colonies/{name}/sessions
  active: ...  // GET /api/colonies/{name}/active-session
};
```

### 3.2 但 `active()` 全仓零调用

```
$ grep -rn "activeSession\|active-session\|\.active(" frontend/src
./api/sessions.ts:238:      `/colonies/${...}/active-session`,
```

只有定义，**没有任何组件调用**。Python 侧前端同样：`core/frontend/src/api/sessions.ts:238` 定义，全局无调用。这是一个两侧共有的死 API。

### 3.3 colony 页只恢复「一条」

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

### 3.4 会话切换 UI 只存在于 queen DM

`frontend/src/components/QueenSessionSwitcher.tsx` 有完整的切换器 + `New Session` 按钮（`:110`、`:122`），但它**只被 `queen-dm.tsx` 挂载**：

```
$ grep -rn "QueenSessionSwitcher" frontend/src | grep -v components/QueenSessionSwitcher.tsx
./pages/queen-dm.tsx:12:import QueenSessionSwitcher ...
./pages/queen-dm.tsx:2878:              <QueenSessionSwitcher
```

colony-chat.tsx 里没有任何等价组件。`SessionReportAction` 是「导出报告」动作，不是切换。

### 3.5 能力矩阵

| 能力 | 数据层 | HTTP | Python UI | Go UI |
|---|---|---|---|---|
| 一个 colony 下存多条 session | ✅ | ✅ 列表端点 | — | — |
| 列出某 colony 的全部 session | ✅ | ✅ `GET .../sessions` | ⚠️ 仅内部挑一条 | ⚠️ 仅内部挑一条 |
| 查询「当前」session | ✅ 派生 | ✅ `GET .../active-session` | ❌ 死代码 | ❌ 死代码 |
| 在 colony 页切换历史 session | — | ✅（可用 list + resume 组合） | ❌ 无入口 | ❌ 无入口 |
| 在 colony 内新建第二条 session | — | ⚠️ 无显式端点，只能靠再次 `POST /api/sessions{colony_id}` | ❌ 无按钮 | ❌ 无按钮 |

### 3.6 为什么"感觉应该有入口"——UI 其实已经在显示会话数量

colony 的 sidebar 数据里带着会话数，并在两处被渲染：

- `frontend/src/components/ColonySettingsModal.tsx:185` — `<DetailRow label={t("Sessions")} value={colony.sessionCount.toLocaleString()} />`
- `frontend/src/pages/org-chart.tsx:244` — `{colony.sessionCount}`

Python 侧完全同构（`ColonySettingsModal.tsx:183`、`org-chart.tsx:240`）。

也就是说 UI **已经知道**一个 colony 有几条 session，把它当统计数字展示，却不提供点进去看的路径。这就是"入口缺失"最容易被感知到的形态：数字摆在眼前、点不动。两侧一致，仍不是 Go 的缺口。

---

## 4. 这不是 Go 的移植缺口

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

## 5. 若要支持 colony 多会话，需要补什么（仅供决策，未实施）

### L0 — 纯前端（0 行后端改动）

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

### L1 — 后端小改：让「当前会话」变成可指定

现在是派生值，改成持久化：

- 落盘 `colonies/<colony_id>/active-session.json`（或 colony metadata 里加一个字段）
- `GET /api/colonies/{id}/active-session` 改为读该文件，文件缺失时回退到现有的「最新有消息」派生逻辑（保持向后兼容）
- 新增 `PUT /api/colonies/{id}/active-session`，前端切换时写入

改动面：`session_manager.get_colony_active_session`、`cold.go:25`、`routes_session_history.go:122`、`app.py` 注册段、`contracts/api-routes.json`（需同步再生）。

### L2 — 产品语义定义（前置条件，不是代码）

L0 的新结论（每 session 一份运行时，无 colony 单例）已经把「**能不能**并发 live」这一问答了：**能**。所以 L2 收窄成：

**同一 colony 多个 session 并发 live 时，共享状态归谁？** 具体三问：

1. `colony.db` 的 `playbook_runs` —— 一条 run 记不记 `session_id`？两个 session 同时跑 playbook 谁赢？
2. colony 工作目录 / 产物 —— 两个 agent loop 并发写同一棵树，还是按 session 隔离子目录？
3. trigger / webhook 事件 —— 按 session 分发（现状），还是收进一个 colony 级队列？

这三问两侧都没有代码给出答案，`_load_worker_core` 只保证「一个 session 只属于一个 colony」（`:1028`），没有反向约束。**注意：这不是「Go 少做了」，Python 一样没有。**

---

## 6. 核实进度：初版 4 条「未验证」现在是什么状态

初版留了 4 条未知。本轮把其中 3 条坐实、第 4 条收窄成一个纯产品问题。**下面 §6.1 的已是结论，不要再当未知引用。**

### 6.1 已核实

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

### 6.2 仍未解决（是产品语义，不是代码缺陷）

**同 colony 两个 session 并存时，colony 的共享状态归谁？** ⚠️

数据层允许，但共享资源只有一份：

| 共享物 | 位置 | 两 session 并存时会怎样 |
|---|---|---|
| `colony.db` | `colonies/<id>/colony.db`（`internal/colony/colony_db.go:33`） | 两个 runtime 都往 `playbook_runs` 写；「这个 run 属于哪个 session」无定义 |
| triggers / webhook | 按 session 持有（`Session.StopAllTriggers`） | 各自独立，但事件都打到同一 colony 事件流 |
| colony 工作目录 / 产物 | `colonies/<id>/` | 两个 agent loop 并发写同一棵树 |

**代码里找不到答案**：两侧都对「同一 colony 允许多少个 live session 的**共享状态**」没有任何表态。`_load_worker_core` 只保证**一个 session 只属于一个 colony**（`:1028` 抛 `already has colony`），反向不约束。这不是漏了实现，是**从来没人定义过这个语义** —— 也正是 §5 L2 之所以被列为「前置条件，不是代码」的原因。

### 6.3 顺带发现：`colony.db` 是全仓唯一没设 `busy_timeout` 的 sqlite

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

## 附录 A：证据索引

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
