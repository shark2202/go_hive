# fork / clone 的 UI 入口核实（四层逐层对照）

> 结论文档。**未改动任何代码**。所有判定附 `file:line`。
> 更正对象：`docs/colony-fork-clone.md` §5 把两条 fork 通道的 UI 一律记为
> 「模型弹窗驱动」——**这一条不准确**，DM 侧存在用户可点的手工入口。
> 姊妹文档：`colony-fork-clone.md`（通道语义）、`colony-multi-session-gap.md`（多 session）。

---

## 0. TL;DR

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

## 1. 判定方法

按四层逐个核对，任何一层断开即记为缺口：

1. **路由层** — `internal/server/*.go` 里有没有 handler
2. **API 封装层** — `frontend/src/api/*.ts` 里有没有对应函数
3. **UI 入口层** — 有没有**用户能点**的控件（区别于模型/SSE 驱动的弹窗）
4. **测试层** — 后端 `*_test.go` / 前端 `*.test.tsx` 是否覆盖

"模型驱动"不算用户入口：弹窗要等 queen 主动调用工具才出现，用户无法主动发起。

---

## 2. 五条创建通道 × 四层矩阵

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

## 3. UI 入口逐条定位

### 3.1 侧边栏 `+`：空蜂群（通道 #5）

- 控件：`components/Sidebar.tsx:496-503`，`title={t("Create colony")}`
- 表单：`Sidebar.tsx:588-640`（选 Queen / 填 slug / 可选 Goal）
- 提交：`Sidebar.tsx:241` `handleCreateColony` → `sessionsApi.create({ colonyId, colonyGoal, queenName, initialPhase: "colony" })`
- **无 `sourceSessionId`** → 落到最小 bootstrap 分支，**不搬对话**，新 queen 直接进 colony 相位。

这是最容易被忽略的一条：**用户从来就能凭空开一个蜂群**，只是它不带任何历史。

### 3.2 DM 头部 `Start Colony`：搬对话开蜂群（通道 #3）—— 此前文档漏记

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

### 3.3 colony 页 pivot 弹窗：兄弟 colony（通道 #4）—— 真正的入口缺口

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

### 3.4 消息级分支按钮：会话分叉（不建 colony）

- 回复气泡：`ChatPanel.tsx:304-309`，`title="Branch from here — continue in a new session that ends at this reply"`，`<GitBranch/>` 图标
- 用户消息：`ChatPanel.tsx:2428-2436`，`title="Edit in a new branch — continue from just before this message"`
- 提交：`queen-dm.tsx:1481` `sessionsApi.fork(sessionId, before)` → `POST /api/sessions/{id}/fork`
- 产物是**同 queen 的新 DM 会话**，不产生 colony。用户侧表现为"从这条消息重开一个分支"。

### 3.5 锁定态 `Compact & start new session`

- `ChatPanel.tsx:4493` `{colonySpawned ? (…) : (…)}`，按钮在 `:4509`。
- 只有 `colonySpawned === true`（DM 已经孵过 colony）时才出现，用来给被锁死的
  DM 一条"压缩后重开"的出路。
- 普通会话里没有这个按钮，因此 `compact-and-fork` 作为独立能力**没有常规入口**。

### 3.6 侧边栏蜂群菜单：只有改名和删除

`components/SidebarColonyItem.tsx`：`Rename`（`:253`）、`Delete colony`（`:260`）。
没有 Duplicate / Clone / Copy。这与 `colony-fork-clone.md` §3 的架构结论一致
（整目录复制会带坏绝对路径 binding），属于**有意不做**而非漏做。

---

## 4. 死代码与未接线清单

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

## 5. 测试层：前端是空的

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

## 6. 若要补入口，缺的具体是三处（仅供决策，未实施）

| 目标 | 需要动的地方 | 规模 |
|---|---|---|
| colony 页能主动派生兄弟 colony | `colony-chat.tsx` 加 `headerAction` + 按钮打开 `pivotPopup`；但 lean pivot 依赖 `session.pending_colony_pivot`，**后端必须先支持无 pivot 的手工派生**（当前无 pending 会 409） | 后端 + 前端 |
| 常规会话能压缩分叉 | 去掉 `ChatPanel.tsx:4493` 的 `colonySpawned` 门禁，或复制一个常驻按钮 | 纯前端 |
| 侧边栏能复制蜂群 | 需要后端新增语义（且要先解决 binding 绝对路径重写），`colony-fork-clone.md` §3 论证了不建议做 | 后端为主 |

第二条成本最低（纯前端），但要注意 `compactingAndForking`、`superseded_by` 锁、
导航到新会话这三块状态是跟 `colonySpawned` 场景绑着写的，得一起看。

---

## 附录：本轮核实命令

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
