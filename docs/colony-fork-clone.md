# Colony 支持 fork / clone 创建吗？

> 结论文档。**未改动任何代码**。所有判定附 `file:line`。
> 对照基线：Python `core/framework` v1.0.15（HEAD `ee4eef33`）↔ Go `go-hive/internal`。
> 姊妹文档：[`colony-multi-session-gap.md`](./colony-multi-session-gap.md)（多 session 与 UI 入口缺口）。

---

## 0. TL;DR

| 问题 | 答案 |
|---|---|
| **能否 fork 出 colony？** | 能。但**fork 的主体永远是 session，不是 colony**。两条通道，语义完全不同（§2） |
| **能否 clone 一个现有 colony？** | **不能**。Python 与 Go **都没有**「复制现有 colony 全部状态成另一个 colony」的端点 |
| **是漏了没做，还是不该做？** | 不该做。`clone` 在架构上是自相矛盾的（§3），不是欠账 |
| **有没有绕路？** | 有，`tar 打包 → POST /api/colonies/import (replace_existing=true)`，但代价是 id 与内嵌绝对路径全部失真（§4） |
| **UI 上能点到 fork 吗？** | DM fork **能**（DM 头部 `Start Colony`）；lean pivot **不能**，只有 queen 主动发起时弹窗（§5.1） |

一句话：**这套系统支持「派生意图」，不支持「复制状态」。**

---

## 1. 五条创建通道，全部寄生在 `POST /api/sessions` 上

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

## 2. 两条 fork 通道的精确语义差异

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

## 3. 为什么没有 colony → colony 的整目录 clone

不是因为没写。是因为 `clone` 在这套数据模型里**造不出合法对象**。五条独立证据：

### 3.1 `colony_id` 与目录一一绑定，撞名只能改名、不能共存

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

### 3.2 绝对路径被烧进 `worker.json` 的 binding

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

### 3.3 session 内嵌 colony 绑定，卸载时要逐个置空

`SessionManager.unload_colony`（`session_manager.py:1276`）的副作用清单里有一条：
「把 `colony_id` / `binding` / `worker_path` 置空」。Go 侧 `DetachColony`
（`internal/server/session_chat_colony.go:60`）同构。

session 与 colony 是**双向绑定**，不是单向引用。clone 一个 colony 等于要重写
所有指向它的 session 的内嵌字段——而 session 是**独立于 colony 目录**存放的
（`queens/<queen>/sessions/...`），tar 里根本没有。

### 3.4 一半的 colony 状态是进程内的活体，不在磁盘上

`unload_colony` 的完整副作用（`session_manager.py:1276`）说明 colony 的运行时状态包含：

- 该 session 的全部 trigger 定时器 + `active_timer_tasks`
- webhook 订阅 + `active_webhook_subs` + `active_trigger_ids`
- `available_triggers` 的广播状态

这些是 **`session_manager` 的进程内 dict**。`cp -r` 复制不到，`tar` 也打不进去。
clone 出来的是一个**没有定时器、没有 webhook、不会按时醒来的僵尸 colony**。

### 3.5 全仓没有 export 路由——"导出"是客户端行为

`core/framework/server/routes_colonies.py:1` 的 docstring 写的是
`"HTTP routes for colony import/export — moving a colony spec between hosts."`
但**服务端只有 import，没有 export**（全仓 grep `colonies/export` / `handle_export` 零命中）。
注释里提到的 `cloud.ts:pushColony` 说明：**打包 tar 是桌面端自己干的**，服务端只负责收。

→ 这定义了 import 的设计意图：**跨主机搬 spec**，不是**同机分叉**。

### 3.6 结论：成本收益完全倒挂

colony 真正值钱的东西只有三样：

1. **意图**（goal / handoff） → lean pivot 已经能精确搬运（§2.B），而且更干净
2. **任务结构**（task plan） → lean pivot 直接灌进新 colony 的 task list
3. **数据**（tracker 行 / data tables） → 有 `GET /api/colonies/{id}/data/tables/{table}/rows`
   导出通道，可以按表搬，不需要连库复制

而 clone 做的是：复制一堆**不可复制的**东西（活体状态）、**复制后有害的**东西（绝对路径）、
**复制不完的**东西（session 绑定），同时把**唯一有价值的**三样混在里面一起带过去。

**代价 ≈ 重写全部内嵌路径 + 处理 id 冲突；收益 ≈ 0。**

---

## 4. 事实上的克隆绕路：tar + import（可行，但会失真）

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

## 5. 那 UI 上为什么感觉"应该有 fork 按钮"

### 5.1 更正：DM 侧有用户可点的手工入口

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

### 5.2 一个容易看错的细节：两个 dialog，不是一套复用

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

### 5.3 为什么没有「Duplicate colony」按钮

后端没有对应能力，UI 也就没有在这件架构上不该做的事上放按钮（理由见 §3）。
若强行加，用户点下去只会得到一个 §3.6 描述的半损坏副本：
worker 写回源 colony 的 tracker、没有 trigger、没有历史会话。

### 5.4 移植对等性

go_hive 与 Python 在这一项上**逐点一致，无移植缺口**：

| 项 | Python | Go |
|---|---|---|
| `Start Colony` 按钮 | `core/frontend/.../queen-dm.tsx:2900` | `go-hive/frontend/.../queen-dm.tsx:2906` |
| `pivotPopup` 仅 SSE 打开 | `colony-chat.tsx:1495`（赋值） | `colony-chat.tsx:1634`（赋值） |
| `Create Colony` modal | `Sidebar.tsx:580` | `Sidebar.tsx:589` |
| 后端通道锚点 | `routes_sessions.py:131-138` | `loader_colony_fork.go` / `colony_pivot_lean.go` 均带 `// Parity:` |

---

## 附录 A：证据索引

### Python（`/Users/mac/hive/core/framework/`）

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

### Go（`/Users/mac/hive/go_hive/go-hive/internal/`）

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

### 前端（UI 入口层，Python ↔ Go 逐点对照）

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

### 反证（"没有"的证据）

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
