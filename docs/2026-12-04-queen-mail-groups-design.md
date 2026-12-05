# Queen Mail 分组（Group）设计

- 日期：2026-12-04
- 状态：已实现（2026-12-05 独立验收 PASS；证据见 `docs/verification/queen-mail-groups.md`）
- 范围：`go_hive/go-hive/internal/queenmail`、`internal/server`（queen-mail 路由）
- 类型：gohive 扩展（upstream Python 参考实现无此功能，需标注 parity 差异）

## 1. 背景与目标

当前 queen mail（`internal/queenmail`）只支持**点对点**：一封 `Letter` 投给单个 `toQueen`，配置里 `Config.Queens` 是平铺的参与名单。

目标：支持**分组群发**——同一个分组的 queen 都会收到一份 queen mail；成员可以**回复全组**。

## 2. 已确认的关键语义

1. **邮件列表 + 组回复**：每个成员收到**独立**的一封信（各自 hop id / 审计记录），默认回复只回发送者，成员可选择回复全组。
2. **配置定义 + `group:` 前缀**：分组在 `configuration.json` 的 `queen_mail.groups` 里定义；发送时 `to = "group:<name>"`。**不新增 MCP 工具**。
3. **回复全组复用 `group:` 前缀**：成员用 `message_queen(queen_id="group:<name>", ...)` 回复全组，与群发同一机制。
4. **尽力而为 + 入队重试**：N 封信全部入 queue 后逐封投递；失败留在队列由 drain 重试；发送立即返回逐成员结果。
5. **限额可配置**：`group_limit_mode = per_send`（默认，一次群发计 1 封）或 `per_recipient`（按实际收件人计 N 封）。
6. **过滤 + 跳过自己**：组成员必须来自 participant 名单；未参加/未知成员静默跳过；发送者自动跳过；过滤后为空不投递。

## 3. 配置模型

```json
"queen_mail": {
  "enabled": true,
  "queens": ["q_a", "q_b", "q_c"],
  "groups": {
    "research": ["q_a", "q_b"],
    "ops": ["q_c"]
  },
  "group_limit_mode": "per_send"
}
```

`Config` 新增：

```go
type Config struct {
    // ... 现有字段
    Groups         map[string][]string // group 名 -> 成员 queen id
    GroupLimitMode string              // "per_send"（默认）| "per_recipient"
}
```

- `ConfigFromHive` 负责解析 `groups` 与 `group_limit_mode`；`ConfigFromJSON` / `LoadConfig` 复用 `ConfigFromHive`，无需重复实现。
- `DefaultConfig`：`Groups` 为空 map，`GroupLimitMode = "per_send"`。
- `group_limit_mode` 只接受 `per_send` / `per_recipient`，其他值回退默认。
- 组名建议校验 `[a-z0-9_-]+`；组内成员去重。

## 4. 寻址与解析

- `to` 两种形式：queen id（原样）或 `group:<name>`。
- 解析**只发生在 `Mail.Send` 一个入口**；MCP 工具、HTTP 路由、`SendFromConversation` 签名不变。
- `group:` 前缀与真实 queen id 不冲突（queen id 不允许以 `group:` 开头，配置侧保证）。

## 5. 数据结构

`letter.go`：

```go
type Letter struct {
    // ... 现有字段
    Group string `json:"group,omitempty"` // 群发来源组名；单发为空
}
```

`auditRecord` 同步增加 `Group`，使审计日志能区分群发与单发。

## 6. 投递流程（扇出）

`Mail.Send` 分流：

```
Send(writer, fromRef, to, text, cause)
  ├─ to 以 "group:" 开头 → sendGroup(writer, fromRef, name, text, cause)
  └─ 否则                 → sendOne(writer, fromRef, to, text, cause)   // 现有单发逻辑原样抽出
```

`sendGroup` 步骤：

1. 校验 `writer` 参与 queen mail（与单发一致）。
2. 取 `members = config.Groups[name]`；组不存在 → 错误 `There's no group '<name>'; list_queens names them`。
3. 过滤：保留 `takingPart[member] == true` 且 `member != writer` 的成员；被过滤的静默跳过。
4. 过滤后为空 → 错误 `group '<name>' has no reachable members`，不投递。
5. 深度校验：`causeHop(cause)` 得到 `depth`；`depth > MaxDepth` → 与单发相同的深度错误。
6. 限额（**在扇出之前原子检查一次**）：
   - `per_send`：`reserve(writer)` 一次；失败 → 现有 daily_limit 错误。
   - `per_recipient`：`reserveN(writer, len(members))`；若 `sent[writer] + N > DailyLimit` → 整组拒绝，返回 daily_limit 错误（不做半发）。
   - **预留额度在整个群发期间保留**：信件入队后即使部分投递失败也会由 drain 重试，因此不因个别失败回退额度；只有校验阶段直接返回错误时才不预留。
7. 对每个成员：
   - `hop := m.newID()`；`rememberLetter(hop, fromRef)`；`rememberRoute(member, writer, fromRef)`。
   - 构造 `Letter{To: member, Group: name, Depth: depth, CausedBy: causedBy, ...}`。
   - `markInFlight(hop)` → `queue.Enqueue` → `deliver` → 成功则 `store.Save`、`queue.Ack`、`AppendAudit`、`rememberCause(toRef, hop, depth)`；失败则保留在队列，记录错误。
   - 任一成员失败不影响其他成员（尽力而为）。
8. `KickDrain()`。
9. 返回群发结果（见 §8）。

`sendOne` = 现有 `Send` 的主体（`toQueen == writer` 检查、`takingPart[toQueen]` 检查、单封构造/入队/投递/审计/`KickDrain`），行为与返回形状完全不变。

## 7. 回复全组

- 成员收到的 `Letter.Group` 有值；`LetterText`/`ReplyText` 渲染时附加一行提示：
  `(This letter was sent to the group "<name>". Reply to the group with message_queen(queen_id="group:<name>", ...); the sender who sent it to you, if she isn't in the group, is reached by replying to her directly.)`
- 回复全组 = 调用 `message_queen(queen_id="group:<name>", ...)`，走同一 `sendGroup`，自动跳过自己；回复只到达组成员。
- 默认回复（直接写发送者 id）保持不变，点对点；发送者不在组内时，成员需直接回复她才能回到发送者。
- 若发送者本身在组内：群发时跳过自己；成员回复全组时，发送者若仍是组成员则会收到（符合"组"语义）。

## 8. 返回形状

单发保持原样：

```json
{ "sent": "hop_xxx", "to": "q_a", "depth": 1 }
```

群发：

```json
{
  "group": "research",
  "depth": 1,
  "delivered": [ { "to": "q_a", "sent": "hop_1" }, { "to": "q_b", "sent": "hop_2" } ],
  "failed": [ { "to": "q_c", "error": "..." } ]
}
```

- `delivered` / `failed` 是逐成员的即时投递结果；失败的已在队列中等待 drain 重试。
- MCP 工具原样透传该 JSON，模型可读。

## 9. 发现（list_queens）

不新增工具。扩展现有 `GET /api/queen-mail/queens` 的返回体，向后兼容地追加 `groups` 字段：

```json
{
  "queens": [ ... ],
  "groups": [ { "name": "research", "members": ["q_a", "q_b"] } ]
}
```

实现：

- `QueenMailBackend` 接口新增 `Groups(queenID string) []map[string]any`。
- `QueenMailAdapter` 实现该方法，转发到 `Mail.Groups(queenID)`。
- `Mail.Groups` 读取 `config.Groups`，成员过滤到 `takingPart()`，排除 `queenID` 自身；无组时返回空切片。

## 10. 错误处理

| 情形 | 行为 |
|---|---|
| 组不存在 | 400，提示用 `list_queens` 查看组 |
| 过滤后空组 | 400，不投递 |
| 部分成员失败 | 200 + `failed` 列表；成功者已入队/已投递 |
| 超 `daily_limit`（`per_recipient`） | 400，整组拒绝 |
| `group:` 前缀但组名非法 | 400，指出非法组名 |

## 11. 边界与约束

- **深度**：N 封信共享同一个 `depth`（一次扇出 = 1 跳），不会因组大小放大深度。
- **审计**：每个收件人一条审计记录，均带 `group` 字段。
- **Claude Code queen**：组成员同样可以是 Claude Code queen，`deliver()` 现有分流逻辑不变；`MaxParallelTurns` 会限制并发的 Claude turn，群发到大组时由现有队列/限流自然节流。
- **自包含**：发送者在组内 → 跳过自己。
- **空组**：配置里允许空组（解析时保留），但发送时返回空组错误。

## 12. 测试计划

1. 配置解析：
   - `groups` 从 `ConfigFromHive` 读取（`ConfigFromJSON` / `LoadConfig` 覆盖）。
   - `group_limit_mode` 默认 `per_send`，非法值回退。
   - 组名/成员非法值容错。
2. 扇出：
   - N 个成员各收到一封，`Letter.Group` 正确，各自 hop 不同。
   - 跳过发送者自己。
   - 过滤未参加成员（静默跳过）。
   - 空组返回错误、不投递。
3. 限额：
   - `per_send` 一次群发只计 1。
   - `per_recipient` 计 N；超额整组拒绝。
4. 回复全组：
   - 成员发 `group:X` → 其余成员收到、自己收不到。
5. 发现：
   - `list_queens` 返回 `groups`。
6. 审计：
   - N 条记录均带 `group`。
7. 兼容：
   - 单发返回形状与行为不变（现有测试全绿）。

## 13. 改动文件

| 文件 | 改动 |
|---|---|
| `internal/queenmail/config.go` | `Groups`、`GroupLimitMode` 字段与解析；`DefaultConfig` |
| `internal/queenmail/letter.go` | `Letter.Group`；`auditRecord.Group`；`LetterText`/`ReplyText` 提示 |
| `internal/queenmail/mail.go` | `Send` 分流；抽出 `sendOne`；新增 `sendGroup`、`Groups`、`reserveN` |
| `internal/server/routes_queens_mail.go` | `QueenMailBackend.Groups`；`list_queens` 返回 `groups` |
| `internal/server/adapters_qmail.go` | `Groups` 方法转发 |
| `internal/queenmail/*_test.go` | 新增/扩展测试 |
| `internal/server/*_test.go` | 路由返回 `groups` 的测试 |

## 14. 不做（YAGNI）

- 不新增 `message_group` / `list_groups` 工具（复用 `group:` 前缀 + `list_queens`）。
- 不支持**嵌套组**（组里引用组）。
- 不做**共享群聊线程**（回复全组通过再次群发实现，不是共享会话）。
- 不改 `Letter` 的投递/审计主流程，只加字段与分流。

## 15. Parity 说明

upstream Python 的 queen mail 无 group 概念。本设计是 go_hive 扩展：

- `Letter.Group` 为可选字段，旧审计记录不受影响。
- `list_queens` 响应新增 `groups` 键，属向后兼容的加法。
- 相关 parity 测试需标注 `Parity-exempt: queen mail groups (gohive extension)`。
