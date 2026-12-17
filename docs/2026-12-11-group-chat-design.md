# 群聊（Group Chat）设计：以 queen DM session 为基础单位

- 日期：2026-12-11
- 状态：**设计（未实施）**
- 类型：新增功能模块（`internal/groupchat` + 前端群聊页），**不修改 queen dm / colony**
- 前序文档：`docs/2026-12-04-queen-mail-groups-design.md`（group queen mail，已实现）
- 结论摘要：**可行**。现有 `ChannelBackend`（open_session/send/subscribe/set_title）就是为"IM 表面 ↔ queen DM session"造的接缝，群聊是它的第二个消费者；四个缺口都是**加法**，不动既有语义。

---

## 1. 需求（原文 5 条）

| # | 需求 | 我的解读 |
|---|---|---|
| R1 | 初始建群 queen 的 session 还未创建，一旦触发了就绑定具体的 session，走默认的 queen dm session 创建流程 | 建群**不创建任何 session**；群被首次触发（第一条消息）时才为**每个成员**绑定/创建她的群线程 session，走的是既有「创建独立 session + claim」流程 |
| R2 | 群里面当前设计是人类 + 多个 queen，都可以发消息到群 | 成员 = 1 个人类 + N 个 queen；双方都能产生群消息 |
| R3 | 没有具体指向的消息，默认发给所有的 queen session | 无 @ 的消息扇出到**全部** queen 成员的群线程 session |
| R4 | 支持通过 `@queen-name` 这样的形式发送给指定的 queen session | 消息内解析 @，命中则**只**投给被 @ 的成员 |
| R5 | 不修改现有的 queen dm / colony，创造新的功能模块，尽量复用已有的机制：queen dm session, queen mail, group queen mail | 新模块；复用上述三者；对既有代码只做**向后兼容的加法**（见 §15） |

### 1.1 验收判据（可判定）

- **AC1**：`POST /api/groups` 创建群后，`GET /api/sessions` **不新增任何 session**。
- **AC2**：群里第一条消息发出后，每个 queen 成员恰好有 **1 个** `channel="group_chat"` 的 session，其 `meta.group_id` 指向该群。
- **AC3**：该群线程 session **不**被 `/api/queens/{id}/session` 当作她的 DM（`queenLiveDM` 为 false）。
- **AC4**：`@name` 消息只落到被 @ 成员的 session；其余成员 session 的事件日志**没有新增**该消息。
- **AC5**：无 @ 消息落到**全部** queen 成员 session，各一份。
- **AC6**：同一群消息在群记录里**只有一条**（不是 N 条副本）。
- **AC7**：人类发的消息在群记录里标 `author.kind="human"`；queen 的在她的 session 里能读到、在群记录里标 `author.kind="queen"`。

---

## 2. 现状调研（能力盘点）

### 2.1 queen DM session：创建 / 恢复 / claim

`internal/server/adapters_channels.go:76` `ChannelBackend.OpenSession(ctx, queenID, sessionID, title)`：

1. `queen.LoadQueenProfile` 校验 queen 存在（不存在 → `KindNoQueen`）；
2. `sessionID` 非空 → `resumeSession`，成功则 `followSessionID`（fork 跟随）+ `claim`；
3. 否则 `create(queenID, "", "independent")` —— **这就是"默认的 queen DM session 创建流程"**；
4. `claim(session)`：`session.SetChannel(名字)` + `MergeSessionMeta(meta.json, {"channel": ...})`。

→ **R1 直接命中第 3 步**：群线程 session 的创建不需要新代码，只需要调用方。

### 2.2 消息注入与回读

- 注入：`ChannelBackend.Send(ctx, sessionID, text, images, displayText, correlationID)`（`adapters_channels.go:116`）→ `publishChannelClientInputReceived` + `Chat.DeliverClientInputWithImages`。**人类在群里说话 = 对每个目标 session 调一次 Send**。
- 回读：`ChannelBackend.Subscribe(sessionID, fn(Output))`（`:178`）→ `Output{Kind: message|question|error|files|idle, Text, Questions, Files}`，每 session 一条有序投递 goroutine，支持 fork 后跟随新 session id。
- 锁定：session 若已 spawn colony（`ColonySpawned || ColonyID != ""`）→ `KindSessionLocked`，拒绝注入。

### 2.3 queen mail（点对点）

| 机制 | 位置 | 群聊能否复用 |
|---|---|---|
| `Letter{ID, At, From, To, FromSession, ToSession, CausedBy, Depth, Group, Batch, State, Text}` | `queenmail/letter.go` | ✅ 直接当群消息的投递载体 |
| 线程 = (toQueen, writer)，`meta{channel, peer, reply_to, queen_id}` | `adapters_qmail.go:356 threadOf` / `:407 markThread` | ⚠️ 需要换成 (queen, **group**) 的键 |
| 持久队列 `queens/mail/queue.jsonl` + drain 重试 | `queenmail/queue.go` / `store.go` | ✅ 群消息的"尽力而为 + 重试" |
| `MaxDepth=8`（链式跳数）、`DailyLimit=100`、`MaxParallelTurns=2` | `queenmail/config.go:26-30` | ✅ 循环/成本控制直接借用 |
| 回复捕获：订阅线程 session 的 `client_output_delta`/`llm_turn_complete` → `deliverQueenReply` | `adapters_qmail.go:490 subscribeReplies` | ✅ 群消息的"她说的话 → 群记录" |
| `ReplyTarget` 只回给 **writer 一个人** | `mail.go:1011` | ❌ 群聊必须回给**群**（见 §4 决策） |

### 2.4 group queen mail（扇出）

`sendGroup`（`mail.go:532`）：`config.Groups[name]` 静态成员 → 过滤参与者/跳过自己 → 一次 `reserveN` → 每成员一封信（各自 hop id）→ 队列入队 → 尽力投递 → 返回 `{group, depth, delivered[], failed[]}`。

**关键限制（前序设计明确写下）**：`docs/2026-12-04-queen-mail-groups-design.md` §14 不做 ——「**不做共享群聊线程**（回复全组通过再次群发实现，不是共享会话）」「不新增 `message_group` / `list_groups` 工具」「不支持嵌套组」。

→ 本设计**正是**那个被 YAGNI 掉的"共享群聊线程"。差别一句话：**群消息有唯一归属（群），成员 session 是投递目标，不是消息本体**。

### 2.5 colony session：已有的"单会话多 agent"先例

colony 里 queen + workers 共享**一个** session，靠 `stream_id`/`node_id` 区分发言者（`frontend/src/lib/chat-helpers.ts:105 sseEventToChatMessage` 支持按事件传 `agentDisplayName`）。

**为什么群聊不能照抄 colony**：colony 的 N 个 agent 跑在**同一个** AgentLoop 里；N 个 queen 是 N 个独立 AgentLoop/LLM 对话，**一个 session 装不下**。所以群聊 = **N 个 session 之上的扇入/扇出中枢 + 一份共享记录**。

### 2.6 前端可复用面

| 资产 | 位置 | 复用方式 |
|---|---|---|
| `ChatMessage`（含 `agent/agentColor/role/thread/streamId/nodeId/createdAt/type`） | `components/ChatPanel.tsx:792` | 群记录 1:1 映射成它 |
| `ChatPanel` 受控组件：`messages` + `onSend(message, thread, …)` | `ChatPanel.tsx:860` | 群聊页直接挂载，`onSend` 里做 @ 路由 |
| `sseEventToChatMessage` / `replayEvent` / `replayEventsToMessages` | `lib/chat-helpers.ts` | 群事件 → 气泡 |
| `subscribeSse(path, handlers)`（路径通用） | `hooks/use-sse.ts` | 新 SSE 路径零改造 |
| 侧栏只列 **queens + colonies**（不列原始 session） | `context/ColonyContext.tsx:329-350` | 群线程 session **不会**污染侧栏；只让女王显示"在线" |
| `queenLiveDM` 排除 channel session | `routes_queens_sessions.go:36` | 群线程**不会**被当成她的 DM |

---

## 3. 缺口（四条，全部是加法）

| # | 缺口 | 性质 |
|---|---|---|
| G1 | 没有"群"这个实体：`queen_mail.groups` 是**静态配置**，全仓无任何代码写它 | 新存储 |
| G2 | 没有"群线程"的会话键：mail 的线程是 (queen, writer)，群需要 (queen, group) | 新键 + 新 claim 名 |
| G3 | 群消息没有归属：N 个 session 各有一份副本，没有"这一条" | 新记录 + 新事件 |
| G4 | 前端没有群数据源：`/api/queen-mail/*` 要 per-conversation token，浏览器拿不到 | 新只读路由 |

---

## 4. 会话模型：两个候选，选 A

| | **A：专用群线程 session**（推荐） | B：绑定 queen 的 DM session |
|---|---|---|
| 一个 queen 有几个 session | 每组一个 `(group, queen)` | 1 个 |
| 两个群 | 天然隔离 | **串台，不可行** |
| 人类 DM 与群 | 干净分离 | 群消息混进 DM 历史 |
| `queenLiveDM` | 不受影响（channel 已排除） | 会成为"她的 DM"，`/session/new` 语义被破坏 |
| 既有先例 | ✅ 与 queen mail 线程完全同构 | 无 |
| 女王记忆 | 群内记忆独立（与 mail 线程同代价） | 共享 |

**选 A**。理由：R5 要求不动 queen dm；B 会同时破坏"DM 唯一性"与"多群隔离"。

**代价（必须写进产品口径）**：女王对"群里的你"和"DM 里的你"记忆不共享。这与现有 queen mail 线程一致，不是新债务。

---

## 5. 领域模型

```go
// Group 是群本身；成员是 queen 的 id 列表 + 人类（隐式 1 个）。
type Group struct {
    ID        string   // slug ^[a-z0-9_]+$（复用 colonySlugPattern）
    Name      string   // 显示名，可含中文
    Members   []string // queen id，有序；人类不在此列
    CreatedBy Author   // {Kind: "queen"|"human", QueenID, SessionID}
    CreatedAt time.Time
    Archived  bool
}

// Author 是群消息的作者。人类没有 session。
type Author struct {
    Kind      string // "human" | "queen"
    QueenID   string
    SessionID string // queen 的群线程 session（发送时解析）
}

// Message 是群记录里的一条，唯一。
type Message struct {
    ID        string    // 单调：<epoch_ms>-<seq>（见 §10）
    GroupID   string
    Author    Author
    Text      string
    Mentions  []string  // 解析后的 queen id（空 = 广播给全部 queen 成员）
    Images    []string  // 附件路径
    CreatedAt time.Time
    // 投递回执：每个目标 session 一格，失败可重试
    Deliveries map[string]Delivery // key = queen id
}

type Delivery struct {
    SessionID string
    LetterID  string // 复用 mail 的 hop id
    State     string // pending | delivered | failed
    Error     string
}
```

不引入的东西：嵌套组、群管理员、群公告、已读回执（见 §19）。

---

## 6. 生命周期

```
建群（不建 session）
  └─ POST /api/groups  |  queen 工具 create_group
        └─ 写 groups/<gid>/group.json（members, created_by）
        └─ 写 groups/<gid>/messages.jsonl（空）           ← AC1

首次触发（第一条消息）
  ├─ 解析 @ → 目标成员集合 T（空则 T = 全部 queen 成员）   ← R3/R4
  ├─ 追加一条群消息（唯一）                                ← AC6
  └─ for queen in T（并发，每 queen 一把锁）:
        ├─ 找群线程 session: meta{channel:"group_chat", group_id, queen_id}
        │    ├─ 命中 live → 用
        │    ├─ 命中磁盘 → ChannelBackend.OpenSession(queen, sid) 恢复
        │    └─ 未命中  → ChannelBackend.OpenSession(queen, "", "")  ← 走默认 DM 创建流程（R1）
        ├─ 首次绑定额外 MergeSessionMeta(group_id, peer="group:<gid>")
        ├─ Subscribe(session) → 捕获她的输出 → 追加为群消息（§8）
        └─ Send(session, 渲染文本)  ← 带群上下文前缀

女王在群线程里说话
  └─ Subscribe 回调 → 群消息（author=queen, 该 session）
        └─ 按 §9 的策略决定是否继续扇出

解散/归档
  └─ Archived=true：停止扇出，保留记录与 session（不删她的会话）
```

---

## 7. 寻址与路由

规则（只在**群模块的发送路径**里解析，不改 queen mail）：

1. `@name` 词法：`@` + 非空白 + 非标点；大小写不敏感；尾部标点剥离。
2. 解析域 = **该群成员**（不是全仓 queen），避免同名跨群误投。
3. 命中 0 个 → 视为无指向（广播）；**不报错**（IM 里 @ 一个不认识的人不阻塞发送），但在响应里带 `unknown_mentions`。
4. 命中 ≥2 个（群内重名）→ **400 拒绝**，返回候选 `[{id, name, title}]`，让人补全 id（`@name(id)` 或 `@id`）。
5. 成员被移出群后：消息不再投给她；她已有的群线程 session 保留（可读历史，不再收新消息）。
6. `@all` / `@全体`：**不支持**（等价于无 @，不必新增语义）。

---

## 8. 投递机制：GroupHost

新增 `internal/groupchat`，它是 **`channels.SessionBackend` 的第一个 Go 内建消费者**（今天的消费者只有 Python/stdio 插件）。

```
GroupHost
  ├─ backend channels.SessionBackend   // 复用，不重写
  ├─ store   *Store                    // groups/<gid>/{group.json,messages.jsonl}
  ├─ bus     map[gid]*eventbus.EventBus// 每群一条，SSE 用（见 §11）
  └─ limiter *queenmail.TurnLimiter    // 复用并发闸门
```

投递载体二选一：

- **A（推荐）**：直接复用 `queenmail.Mail.Send`，把 `writer` 扩展为 `"group:<gid>"` 这种**合成 writer**。
  - 收益：队列、重试、`depth`、`daily_limit`、审计、`delivered/failed` 返回形状**全部白拿**。
  - 代价：`Mail.Send` 现在要求 `takingPart[writer]`（`mail.go:429`），合成 writer 需要 queenmail 加一条白名单（**加法**，见 §15）。
  - 线程键：`threadOf(toQueen, writer)` 天然得到 (queen, group) 的键 —— **G2 自动闭合**。
- B：群模块自建投递（复制 queue/drain/limit）→ 明确否决：这就是"重新实现一遍 queen mail"。

选 A。**这是本设计最关键的复用判断**：把"群"当成一个**合成的通信方（writer）**，而不是一个新协议。

回复捕获复用 `subscribeReplies` 的同一形状：订阅群线程 session，`client_output_delta` + `llm_turn_complete` 拼接她这一轮说的话 → 追加一条群消息（author=queen）。

---

## 9. 循环与成本：必须显式定策略

风险算术：3 个女王 + 人类，若女王之间互相扇出，一条人类消息可能触发 8 hops × 2 女王 = 16 次 LLM 调用（`MaxDepth=8`）。这是**唯一**可能让群聊变成烧钱机器的点，必须在设计里定死。

| 策略 | 语义 | 成本 | 讨论感 |
|---|---|---|---|
| **P1 只广播人类消息** | 人类消息 → 全部/被 @ 的女王；女王消息只入记录，**不再触发**其他女王（除非她 @ 了谁） | 1 轮 | 弱：女王之间不对话 |
| **P2 广播 + depth 预算** | 群消息一律扇出，`depth = cause.depth + 1`，`> MaxDepth(8)` 拒绝 | 可控但上限高 | 强 |
| **P3 对称广播 + 轮次上限**（推荐） | **人类与女王同权**：任何消息未 @ 就投给全部成员，@ 了只投给目标。人类每条消息开一个"纪元"，纪元内最多 R 轮扇出（默认 **2**），超出的入记录不投递。配 `[PASS]` 让女王能选择不说话 | 可控且可算（见下表） | 强：女王之间能真正对话 |

> **两次修正**：① 原稿按"纪元内女王消息总数 ≤ 3"算，3 个女王同时回答就吃光预算，第 2 轮发不出来 → 改为按**轮次**计；② 原稿把"谁能触发下一轮"绑在 `@` 上（女王不 @ 就不再扇出），这会让女王之间无法自由对话 → 改为**对称广播**，靠轮次 + `[PASS]` 终止。

**推荐 P3 对称广播 + P2 的 depth 作为双保险**（轮次管宽度，`MaxDepth` 管链长）。参数进 `configuration.json`：

```json
"group_chat": {
  "enabled": true,
  "max_rounds_per_epoch": 2,
  "max_members": 8,
  "pass_token": "[PASS]"
}
```

轮次语义的四条硬规则：

1. **对称广播（人类与女王同权）**：任何一条消息，未 `@` 就投给**全部**成员，`@` 了只投给目标。人类与女王走**同一个解析器、同一套规则** —— 女王之间可以直接互相发消息，不需要人类转达。
2. **人类开纪元**：人类每条消息开一个新纪元（轮次归零）；女王不能开纪元，只能推进轮次。
3. **轮次上限兜底**：`max_rounds_per_epoch`（默认 2）之后的消息**入记录但不扇出**，UI 标"未触发（轮次已满）"，人类可手动"继续这一轮"。
4. **女王可以说"不说话"**：注入文本里带一句"没有新信息就只回 `[PASS]`"，`pass_token` 命中的回复**不入群记录**。这是对称广播能跑起来的**前提** —— 没有它，N 个女王每轮必定全量回复，等于把轮次上限当唯一刹车，而刹车片是 LLM 的礼貌。

### 对称广播的成本（一次扇出 = 每人一次 LLM 调用）

| 女王数 N | R=1 | R=2（默认） | R=3 |
|---|---|---|---|
| 2 | 2 | 4 | 6 |
| 3 | 3 | 9 | 21 |
| 5 | 5 | 25 | 105 |
| 8 | 8 | 64 | 456 |

（`S(R) = Σ_{k=1..R} N·(N-1)^(k-1)`，不含 `[PASS]` 省下的。）

→ **N ≤ 4 用 R=2；N > 4 默认降到 R=1**（`max_rounds_per_epoch` 按 `max_members` 自动取，或由人类在群设置里改）。这是本设计里**唯一**必须按规模调参的地方：8 个女王 R=2 就是一条人类消息 64 次 LLM 调用。


### 9.1 三个机制问答

**Q：拉群就触发 queen DM session 创建吗？**
**不。** 建群只写 `groups/<gid>/group.json`（AC1），**一个 session 都不建**。session 在"该成员第一次被投递"时才创建，走 `ChannelBackend.OpenSession(queen, "", "")` 的默认 DM 创建流程（§2.1 第 3 步）。由此有两个必然推论，必须写进产品口径：

- **群成员"按需上线"**：建了一个 5 人群、只 @ 了 Ivy 一句，那只有 Ivy 的群线程 session 存在，另外 4 个 queen 在磁盘上没有任何群 session。
- **不发言的成员不消耗任何资源**（无 session、无 LLM 调用、无 token）。

**Q：人类能 @queen-name 指定投给某个 queen session；那一个女王在群里怎么给指定的 queen 发消息？**
**可以，而且和人类完全同权。** 女王的发言被捕获成群消息后（§8），群模块对她的文本跑与人类消息**完全相同**的 @ 解析（§7）：`@` 了就只投给目标，没 `@` 就投给**全部**成员 —— 她可以直接跟另一个女王对话，不需要人类转达。

终止靠三件事（§9），不是靠限制她：轮次上限、`depth` 上限、以及她能回 `[PASS]` 选择不说话。

两个配套设计（否则她无法 @）：

- 注入她的群线程 session 的文本里**必须带成员名单**：`(群 "research" 的成员：Ava(queen_ava)、Ivy(queen_ivy)、Nova(queen_nova)。要只对某人说话就 @她。)` —— 形状复用 `queenmail.LetterTextFor` 的前缀手法（`letter.go:154`），名单来源是群成员表而不是全仓 queen。
- **她不需要新工具**：在她的群线程里说话 = 发到群里（§8 自动捕获）。`post_to_group` 只在"她不在群线程里（比如在她的 DM）却要往群里发"时才用，且在她的群线程里调用必须拒绝（否则同一段话入群两次）。
- **边界**：群里 @ 是**群内路由**；她要对另一个女王**私聊**，走的是 queen mail 的 `message_queen`，与本模块无关、不共享会话。

**Q：queen DM session 如何"回复"消息到群里？**
**没有"回复"这个动作。** 她在群线程 session 里说的话**本身就是**群消息 —— 这是与 queen mail 最本质的区别（mail 需要"回信"，群聊不需要）。

机制：`Subscribe(她的群线程 session)` → 拿 `client_output_delta` 快照 + `llm_turn_complete` 收口（与 `adapters_qmail.go:490 subscribeReplies` 同一手法）→ 拼成她这一轮的话 → 追加**一条**群消息（`author.kind="queen"`）→ 按 §9 轮次规则决定是否扇出。

三个由此推出的行为：

- **她"回复"的粒度 = 她这一轮的输出**（不是每条 delta），所以群里看到的是一个完整气泡，不是流式碎片。
- **她问问题（`ask_user`）也在群里**：`Output.Kind == "question"` → 群里渲染成问题卡片，人类的**回答写回她的 session**（`POST /api/sessions/{sid}/chat`），不落到群里 —— 否则其他女王会看到一堆不属于她们的答案。
- **她不需要知道"群"这个 API 存在**：她只看到"你（群）说的话"，她的回复自动回到群里。这是复用 `Send` + `Subscribe` 之后白拿的性质，也是本设计最省的地方。

---

## 10. 持久化

```
HIVE_HOME/
  groups/
    <gid>/
      group.json        # Group（原子写，atomicfs）
      messages.jsonl    # 追加写，一行一条 Message（含 deliveries 的最终态）
      .log              # 可选：投递失败明细（诊断用）
  queens/<queen>/sessions/<sid>/meta.json   # 群线程 session：channel=group_chat, group_id, queen_id
```

- **消息 ID**：`<unix_ms>-<counter>`，进程内单调；跨重启靠 ms 兜底。同一个 ID 在 `messages.jsonl` 只出现一次（AC6）。
- **投递回执**：`deliveries` 就地更新不现实（JSONL 只追加）→ 采用 **事件追加**：`message_created` / `delivery_updated` 两类行，读取时折叠。与 `event_logs` 同一手法。
- 重启恢复：`m.Allowlist`… 不适用；群模块启动时扫描 `groups/*/group.json`，**不主动创建 session**（懒绑定，R1）。

---

## 11. API 契约（全部为新增）

### HTTP

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/groups` | 群列表（id, name, members, 未读数、最后一条摘要） |
| `POST` | `/api/groups` | 建群 `{name, members[]}`；**不建 session** |
| `GET` | `/api/groups/{gid}` | 群详情 + 成员（queen 的 name/avatar/在线态） |
| `PATCH` | `/api/groups/{gid}` | 改名 / 加成员 / 移成员 / 归档 |
| `DELETE` | `/api/groups/{gid}` | 归档（不删 queen session） |
| `GET` | `/api/groups/{gid}/messages?before=&limit=` | 历史（游标翻页，形状对齐 `events/history`） |
| `POST` | `/api/groups/{gid}/messages` | 人类发言 `{text, images[]}`；返回 `{message, deliveries[], unknown_mentions[]}` |
| `GET` | `/api/groups/{gid}/events` | SSE：`group_message_created` / `group_delivery_updated` / `group_member_typing` |

### 事件（新增类型，只发在**群自己的** EventBus 上）

> 明确**不用** `/api/events/global`：那条通道的注释写着"Global events are infrequent"，且满队列直接断开客户端（`routes_events.go:88`）。群聊是高频流量，必须独立。

```json
{"type":"group_message_created","group_id":"g1","data":{"message":{...}}}
{"type":"group_delivery_updated","group_id":"g1","data":{"message_id":"...","queen_id":"q_a","state":"delivered"}}
```

### 女王工具（新增，沿用 `session_tools_queen_mail.go` 的注册方式）

| 工具 | 参数 | 说明 |
|---|---|---|
| `list_groups` | — | 她能看到的群 + 成员（id/name/title） |
| `create_group` | `name, members[]` | 建群（R1 的"初始建群 queen"） |
| `post_to_group` | `group_id, message, mentions?[]` | 从任意 session 发到群；在她的群线程里**不需要**（输出自动捕获） |

`post_to_group` 在她的群线程 session 里调用时**必须**报错或 no-op（否则同一段话会入群两次）——判据：`session.meta.group_id == 入参 group_id` 时拒绝。

---

## 12. UI 设计

路由：`/groups/:gid`（新页面 `pages/group-chat.tsx`）。

```
┌─────────────────────────────────────────────────┬──────────────┐
│ 群名 · 4 成员                        [设置] [i] │ 成员          │
├─────────────────────────────────────────────────┤ ● 你（人类）  │
│  ── 今天 ──                                      │ ● Ava 女王    │
│  Ava 女王  10:02                                 │ ○ Ivy 女王    │
│  ┌──────────────────────┐                        │ ○ Nova 女王   │
│  │ 早上的构建我修好了    │                        │              │
│  └──────────────────────┘                        │ 未投递 1 条  │
│                   ┌──────────────────────┐       │              │
│  你  10:03        │ @Ivy 看一下测试覆盖率 │       │              │
│                   └──────────────────────┘       │              │
│  Ivy 女王 正在输入…                              │              │
├─────────────────────────────────────────────────┤              │
│ [ 输入 @ 提及成员… ]                     [发送] │              │
└─────────────────────────────────────────────────┴──────────────┘
```

复用（不改 `ChatPanel`）：
- 群记录 → `ChatMessage[]`（`type: "agent"|"user"`，`agent` = 女王名，`agentColor` = 群成员色板，`role` = `queen`/`user`）；**`ChatPanel` 直接作为受控组件挂载**，`onSend` 走 §7 的 @ 解析。
- 输入框 @ 自动补全：输入 `@` 弹成员列表（数据来自 `GET /api/groups/{gid}`）。
- `ask_user` 问题：`Output.Kind == "question"` → 群消息里渲染成一张卡片（复用现有 `QuestionWidget`），**回答写回她的 session**（`POST /api/sessions/{sid}/chat`），不是发到群。
- 每成员投递状态：气泡右下角一个小徽标（`delivered` / `待重试`），来自 `group_delivery_updated`。
- 不做：已读回执、正在输入的多方指示（除"正在输入"一行）、表情回复。

---

## 13. 并发与顺序

| 竞争 | 处置 |
|---|---|
| 同一 (group, queen) 两次首条消息 | 每 (group, queen) 一把进程内锁（对齐 `adapters_qmail.go:279` 的 `a.locks.lock(queenMailThreadKey(...))`），否则会开两个 session |
| 群消息全局顺序 | 群记录单写者（`GroupHost` 的写锁）+ 单调 ID；SSE 按 ID 推 |
| 女王并发 | 复用 `queenmail.TurnLimiter`（`max_parallel_turns`，默认 2） |
| 客户端断线重连 | SSE 只做 tail；重连后按 `message_id` 游标拉 `/messages` 补页（`has_more` 形状对齐 `events/history`） |
| 投递失败 | 留在 mail 队列，drain 重试；群记录里 `delivery.state="failed"` + 手动重试按钮 |

---

## 14. 安全与权限

- **建群**：任何人类（单用户本地产品，无账号体系，`frontend/src/lib/me.ts` 确认 OSS 无 account）；女王需 `list_groups` 可见的成员。
- **加成员**：只有人类（女王不能把人拉进人类不在的群？——**未决 Q2**）。
- **@ 越权**：@ 一个非成员 = 无指向（不报错、不投递）。
- **注入面**：群消息文本在注入女王 session 时**必须**加群上下文前缀（复用 `queenmail.LetterTextFor` 的形状），否则女王分不清"群里的你"和"DM 里的你"。
- **跨群隔离**：`group_id` 只从 session meta 与请求路径取，**绝不**从消息正文推断。

---

## 15. 与既有机制的边界（"不修改"的精确含义）

### 不修改（语义不变）

`queen DM session`（`/api/sessions` 的创建/恢复/`queenLiveDM` 判定）、`colony`（含 `queenMailLocked` 的 colony 锁）、`queenmail` 的单发/群发/审计/队列/限额语义。

### 需要加法（向后兼容，逐条列清）

| 文件 | 加法 | 风险 |
|---|---|---|
| `internal/queenmail/mail.go` | `takingPart` 接受合成 writer `"group:<gid>"` | 低：仅多一个白名单分支；需回归单发/群发全部测试 |
| `internal/queenmail/mail.go` | `ReplyTarget` 对合成 writer 返回群 ref | 低：`routes` 已有该键的形状 |
| `internal/hivehome/home.go` | `GroupsDir()` | 无 |
| `internal/server/app.go` | 挂载 `/api/groups/*` + 启动 `GroupHost` | 低：新增模块，不碰既有路由 |
| `internal/eventbus` | 新增 3 个事件类型常量 | 无（类型枚举是加法） |
| `internal/cli/loader_*.go` | 注册 3 个女王工具 | 低 |
| 前端 `api/groups.ts` + `pages/group-chat.tsx` + 路由 | 新增 | 无 |

**如果这条白名单也不想动**（更严格的"零改动"），退路是：群模块自己调 `Mail` 的**一次一发**（每成员 `Send(writer=群主 queen, ...)`）——但这会让"群"的线程键退化成"群主 queen"，语义错，**不推荐**。

---

## 16. 测试计划

**L1（单元，`internal/groupchat`）**
- 建群不创建 session（AC1）
- 懒绑定：首条消息后每成员恰好 1 个 group_chat session（AC2）
- @ 解析：命中 / 未命中 / 重名 / 尾部标点
- 消息唯一性：一条群消息 → 1 条记录 + N 个 deliveries（AC6）
- 纪元预算：第 4 条女王消息被拒（P3）

**L2（接线，`internal/server`）**
- 路由 → GroupHost → `ChannelBackend` → 真实 SessionManager（fake queen node，照 `adapters_qmail_group_test.go` 的写法）
- `queenLiveDM` 对群线程返回 false（AC3）
- 群线程 session 的 `meta{channel, group_id, queen_id}` 落盘

**L3（端到端）**
- 起真 serve，2 个女王 profile，人类发 1 条 → 观察 2 个 session 各收 1 条、群记录 1 条、SSE 顺序正确
- 断线重连：游标补页不丢不重
- 失败注入：一个女王 session 不可用 → 另一个仍投递成功 + `failed` 可见 + drain 重试

**必须能红的自检**（防止假绿）：
- 把 `queenLiveDM` 的 `session.Channel() == ""` 去掉 → AC3 用例必须失败
- 把 @ 解析短路成广播 → AC4 用例必须失败

---

## 17. 分期落地

| 期 | 范围 | 判据 |
|---|---|---|
| **M1** | 建群/群列表/群聊页 + 人类发言广播 + 女王消息捕获 + 群记录 | AC1–AC3、AC5–AC7 |
| **M2** | @mention 解析 + 重名拒绝 + 输入框补全 | AC4 |
| **M3** | 女王工具（`list_groups` / `create_group` / `post_to_group`）+ 纪元预算 | P3 用例 |
| **M4** | 失败重试 UI、归档、成员变更 | — |

M1 就能给出"能用的群聊"，M3 才有"女王主动发起"。

---

## 18. 未决问题（需要拍板，各给默认）

| # | 问题 | 我的建议 |
|---|---|---|
| **Q1** | 群成员规模与轮次的默认组合（已定对称广播） | N ≤ 4 → `max_rounds_per_epoch=2`；N > 4 → `1`（成本见 §9 表） |
| **Q2** | 女王能否把别的女王拉进群（无人参与时）？ | 不能。只有人类能改成员（可审计、可解释） |
| **Q3** | 群线程 session 是否出现在"该女王的会话历史"里？ | 出现，但标 `群聊 · <群名>`，且不进 DM 的"继续对话"入口 |
| **Q4** | 人类消息是否需要"@ 才触发"模式（免打扰群）？ | M4 再加，M1 一律广播 |

---

## 19. YAGNI / 明确不做

- 嵌套组（组里放组）、跨 Hive 实例的群、群公告/置顶、已读回执、表情回复、消息编辑/撤回、群内文件共享（图片除外）、群主转让、`@all`。
- 不新增第二套投递机制（否决 §8-B）。
- 不改 `ChatPanel`（只做受控消费）。
- 不改 colony 的任何语义（colony 的"多 agent 单会话"与群的"N 会话"是两套模型，不要合并）。

---

## 20. Parity 说明

upstream Python 无群聊概念。本设计是 go_hive 扩展：

- 新增包 `internal/groupchat`（无 parity 对应物）；
- 新增 HTTP/SSE 路由与 3 个女王工具，均标注 `Parity-exempt: group chat (gohive extension)`；
- 对 `queenmail` 的改动是**向后兼容的加法**，单发/群发返回形状与错误文本不得变化（回归判据：现有 `internal/queenmail/*_test.go` 与 `internal/server/adapters_qmail*_test.go` 全绿）。
