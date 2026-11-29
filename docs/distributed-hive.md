# go_hive 并联 / 串联设计（草案）：从单机 runtime 到可组合 runtime

> 状态：**设计草案，未改动任何代码。**
> 日期：2026-11-29
> 对象：`go_hive/go-hive/internal`（Go 实现）↔ `core/framework`（Python 参考）
> 口径：现状判定一律附 `file:line`；标注「建议」「目标」的内容是设计意图，不代表已实现。
> 姊妹文档：[`agent-runner-protocol.html`](./agent-runner-protocol.html)（Runner 接口草案）、[`bridge-mode-assessment.md`](./bridge-mode-assessment.md)（远程驾驶本地 CLI 的同类问题）、[`colony-worker-construction.html`](./colony-worker-construction.html)（worker 构造路径）。

---

## 0. TL;DR

| 问题 | 结论 |
|---|---|
| go_hive 现在是单机吗？ | **是，而且比 Python 版更"硬"**：除了进程内内存，还有一份跨进程可见的 home 存活标记（`maintenance/server.lock`）。但它是**标记，不是锁**，不阻止第二个 runtime。 |
| 要做并联，第一步是什么？ | 新增 **per-colony 租约**。`server.lock` 只能回答「这个 home 有没有 live runtime」，回答不了「谁拥有哪个 colony」，也无法阻止双写。 |
| 要做串联，需要工作流引擎吗？ | **不需要。** 用 tracker 的 handoff 表 + playbook 推进；控制面用 queenmail。引入 DAG 违背 Hive「no graph, no edges」的设计。 |
| 最小可行的并联是什么？ | **远程 worker**：queen 与 colony pin 在 owner 节点，worker 跑在别的机器。worker 无记忆、短命、只写 tracker，迁移代价最低。 |
| 最小可行的串联是什么？ | **两个 colony + 一张 handoff 表**：上一段写 `pending` 行，下一段 playbook 捞 `pending` 行。崩溃后从表恢复，不重跑。 |
| 最不该先做的是什么？ | colony 跨机迁移。queen 带着 memory / skills / soul 本地状态，贵且收益低。 |
| 最大阻碍是什么？ | 三处「单机假设」同时是安全机制：home 存活标记的语义边界、`HIVE_DESKTOP_TOKEN` 守卫、`netguard` 内网拦截。不先处理，并联会同时破坏安全和一致性。 |

---

## 1. 术语与边界

本文把「并联 / 串联」限定在两个可判定的问题上：

| 词 | 定义 | 核心难点 |
|---|---|---|
| **并联（横向）** | N 个 runtime 同时处理更大体量的工作：可以是 N 个 colony 分片，也可以是一个 colony 把 worker 分出去。 | 共享状态、调度、**归属**（谁拥有这个 colony、谁在写 tracker） |
| **串联（纵向）** | A 的产出成为 B 的输入：stage1 → stage2 → …，每段可以是独立 colony。 | 交接契约、幂等、可追溯、上下文转移 |

明确**不在**本文范围：

- 中心化 DAG / workflow engine —— 与 `runtime_spine.md` 的 "No graph, no edges" 直接冲突；
- 多租户公网 SaaS 的完整控制面（只给安全边界与最小协议）；
- 让 worker 之间互相通信 —— 这是核心不变量，串联也必须经 tracker / queen 中转。

---

## 2. 现状：go_hive 的单机耦合点

### 2.1 总表

| 耦合点 | 代码事实 | 跨机后果 |
|---|---|---|
| **home 级存活标记** | `maintenance.ServerMarkerFilename = "server.lock"`（`internal/maintenance/janitor.go:25`）；`WriteServerMarker`（`:90`）；janitor 在 marker 存活时拒绝破坏性 tier（`:302`）；`runtimeOwnerPID()` 读 `HIVE_DESKTOP_PARENT_PID`（`internal/cli/loader.go:1020-1030`） | **它不是锁**：第二个 runtime 照常启动并覆盖 marker；marker 也表达不了 colony 归属 |
| **worker = goroutine** | `spawnBatchOn` 每任务一个 goroutine（`internal/colony/runtime_worker_lifecycle.go:19`）；`startWorker` 里 `go func(){ runGatedWorker }`（`:98`）；准入是内存态 `workerSlotGate`（`internal/colony/worker_slots.go`） | 进程即失败域：`r.wg` / `runCtx` 一取消，所有 in-flight worker 一起消失 |
| **事件总线进程内** | `EventBus` 是 mutex + map + `seqCounter int`（`internal/eventbus/bus.go:72-78`）；全局单例 `GetGlobalEventBus`（`internal/eventbus/global.go:12-23`） | 跨进程收不到 `SUBAGENT_REPORT`；seq 跨节点重号会打断前端去重/回放 |
| **tracker 本地 SQLite** | WAL + `busy_timeout=5000`（`internal/tracker/tracker.go:59-62`）；`sql.Open("sqlite", path)`（`:117`）；行级变更靠 SQLite 触发器写 `_tracker_changes`（`:161-164`） | 单写者；WAL 不能跑网络文件系统；换后端时触发器要重写 |
| **session 在内存** | `SessionManager.sessions map[string]*Session`（`internal/server/session.go:478`） | 同一 session 不能两个进程同时 live |
| **监听默认 loopback** | `--host` 默认 `127.0.0.1`、`--port` 默认 `8787`（`internal/cli/loader.go:74-75`、`:89-92`）；`net.Listen`（`:371`） | 没有节点间寻址 |
| **非 loopback 守卫失效** | `requiresDesktopToken` 分支只打印拒绝信息，**`return 1` 被注释掉**（`internal/cli/loader.go:279-284`） | 暴露到网络时没有强制 token，并联前必须先修 |
| **每个进程一份 MCP** | `serve` 启动时连接 MCP，之后每个 catalogue 都带已连接工具（`internal/cli/loader.go:298-300`） | 远程 runner 不能继承，要按 profile 重新装配 |
| **浏览器绑定本机 Chrome** | Worker 带 `BrowserProfile`（`internal/colony/runtime.go` 的 `WorkerBuildOptions`）；bridge 探测 `127.0.0.1`（`internal/server/queen_lifecycle_workers.go:393-394`） | 远程 worker 没有浏览器；需要浏览器的任务必须 pin 在有浏览器的节点 |

### 2.2 已经存在的跨进程例外（可复用）

| 机制 | 证据 | 可复用什么 |
|---|---|---|
| Claude Code queen runner | 子进程 `claude -p`；回合环境注入 `HIVE_QUEEN_MAIL_URL`（`internal/claudecode/claude_runner_turn.go:325-335`）；MCP 配置每回合生成 | 「把 agent 放到另一个进程，再通过 HTTP 回调」的完整样板 |
| queenmail 队列 | `Queue` + `Store`（`internal/queenmail/queue.go`）；未投递保留、flush 重试、每信只投一次（`internal/queenmail/mail.go`，测试 `internal/queenmail/mail_test.go:216`） | **至少一次 + 去重**的投递语义 |
| 事件持久化 | `EventLogFile` 以 `O_APPEND` 写 JSONL 并 `Sync`（`internal/eventbus/event_log.go`） | 事件回放与断线补发的基础 |
| 远程 HTTP 面 | `hive serve` 已支持非 loopback + `HIVE_DESKTOP_TOKEN`；`internal/nativehttp` 有完整出站客户端 | 节点间 RPC 的传输层 |
| 总装配点 | `internal/host/seams.go` 把 runtime 能力以接口形式暴露给 server | 新 seam 的落点，不需要改路由层 |

---

## 3. 先把三处「安全即单机假设」处理掉

并联不是加一个调度器就完事；这三处不先处理，会同时破坏安全和一致性。

### 3.1 `server.lock`：home 存活标记 → colony 租约

先澄清一个容易误读的点：**`server.lock` 不是 go_hive 自创，也不是互斥锁。** 它是 Python 上游就有的 PID 存活标记，Go 侧按 parity 移植：

| 侧 | 证据 |
|---|---|
| Python | `_SERVER_MARKER_FILENAME = "server.lock"`（`core/framework/maintenance/janitor.py:33`）；`write_server_marker`（`:64`）、`clear_server_marker`（`:79`）、`live_server_owns_hive_home`（`:88`）；`serve` 启动/关闭时挂到 `app.on_startup/on_shutdown`（`core/framework/server/app.py:1159-1170`） |
| Go | `// Parity: framework/maintenance/janitor.py`（`internal/maintenance/janitor.go:3`）；`ServerMarkerFilename = "server.lock"`（`:25`）；`WriteServerMarker`（`:90`）、`ClearServerMarker`（`:116`）、`LiveServerOwnsHiveHome` |

文件内容是 `{pid, port, started_at}`。它只回答一个问题：**这个 home 现在有没有一个还活着的 runtime**。用途是让**离线 CLI janitor** 在端口探测不到（桌面端用临时端口 + 认证）时，仍能识别「有 live runtime 拥有这个 home」，从而拒绝执行破坏性 tier 2/3（Python `janitor.py:238`；Go `janitor.go:302`）。

它**不是**锁，因此：

- 不阻止第二个 `hive serve` 用同一个 home 启动；
- 第二个 runtime 会直接覆盖 marker；
- 退出时只删 pid 匹配的 marker（Python `janitor.py:79-83`；Go `janitor.go:116-129`），所以先退出的进程可能删掉后写者的标记，或反过来留下陈旧标记；
- 它完全不参与 colony 的路由、写入或冲突判定。

一处刻意的 Go/Python 差异：Python 在 `on_startup` 写 marker；Go 在 listener `bind` 成功后才写（`internal/cli/loader.go:376-383`），失败绑定不留标记。

结论：**保留 marker（语义不变），另外新增 colony 级租约**——因为单机假设真正的问题不是「marker 阻止了谁」，而是**没有任何跨进程机制回答「谁拥有哪个 colony」**。

目标：拆成两层。

| 层 | 粒度 | 用途 |
|---|---|---|
| **home marker**（保留） | 一个 home | 只回答「这个 home 有没有活的 runtime」；不回答「谁能写哪个 colony」（它从来没有这个能力） |
| **colony lease**（新增） | 一个 colony | 回答「谁是这个 colony 的 owner、epoch 多少、何时过期」 |

```go
// internal/lease/lease.go（建议新增）
type Lease struct {
    ColonyID string
    NodeID   string
    Epoch    uint64
    Expires  time.Time
}

type Store interface {
    Acquire(ctx context.Context, colonyID, nodeID string, ttl time.Duration) (Lease, error)
    Renew(ctx context.Context, lease Lease) error
    Release(ctx context.Context, lease Lease) error
    Owner(ctx context.Context, colonyID string) (Lease, bool, error)
}
```

单机多进程：`Store` 用 `$HIVE_HOME/maintenance/leases.db`（SQLite，单表，短事务）。
跨机：`Store` 换 Postgres / Redis，接口不变。

**必须一起改的语义**：所有写路径在写之前校验 `lease.Epoch`，防止旧 owner 复活后继续写（fencing token）。没有 epoch 的租约在跨机场景等于没有租约。

### 3.2 `HIVE_DESKTOP_TOKEN` 守卫：先恢复 `return 1`

`internal/cli/loader.go:279-284`：

```go
if requiresDesktopToken(host) && strings.TrimSpace(os.Getenv("HIVE_DESKTOP_TOKEN")) == "" {
    fmt.Fprintln(r.Stdout, "Refusing to bind a non-loopback host without HIVE_DESKTOP_TOKEN. ...")
    // return 1
}
```

这段守卫现在是**只警告不退出**。并联必然要绑定非 loopback，必须先恢复退出语义，并把 `HIVE_DESKTOP_TOKEN` 从「全 API 共享密钥」升级为「节点身份」（见 §7.2）。

### 3.3 `netguard`：内网拦截要 allowlist，不能关

`internal/netguard` 是 dial-time SSRF 防护，默认拦截 loopback / 10.x / 192.168 / 100.64 等地址；`internal/nativehttp` 的出站客户端走这套策略（`internal/nativehttp/client.go:18,38,45`）。

远程 runner 在 LAN 上，天然命中拦截。目标：

```go
// 建议：在 runner 客户端上显式放行目标，而不是全局关闭策略
policy := netguard.Policy{
    AllowHosts: []string{"runner-a.internal:9443"},
    // 其余规则不变
}
```

原则：**allowlist 只对 runner 端点生效，不降低用户自发 HTTP 工具的防护。**

---

## 4. 目标架构：四个 seam，不引入编排层

```text
                 ┌──────────────────────────────┐
                 │  Queen / ColonyRuntime       │
                 │  （始终 pin 在 owner 节点）  │
                 └──────┬───────────┬───────────┘
                        │           │
        ┌───────────────▼──┐   ┌────▼─────────────────┐
        │ Runner           │   │ TrackerStore         │
        │ local | http     │   │ sqlite | postgres|rpc│
        └───────┬──────────┘   └────┬─────────────────┘
                │                   │
        ┌───────▼──────────┐   ┌────▼─────────────────┐
        │ EventSink/Source │   │ ColonyLease          │
        │ local | broker   │   │ file | postgres|redis│
        └──────────────────┘   └──────────────────────┘
```

### 4.1 抽在哪一层：dispatch，不是 Worker 对象

**关键设计约束**：不能把 seam 抽在 `Worker` 对象上。`internal/host/seams.go` 的 `GetWorker(id) *colony.Worker`、`WorkerToolTiering()` 这些接口依赖**活对象**，远程 worker 没有活对象。

正确的抽法是：

| 面 | 保留 | 抽成接口 |
|---|---|---|
| 派发 / 停止 | `run_worker`、playbook 的 batch | `Runner` |
| 状态读取 | UI 的 live-workers 路由 | `Directory`（本地 registry ∪ 远程状态行） |
| 结果回流 | `SUBAGENT_REPORT` | `EventSink` + owner 的 **event ingress** |
| 共享账本 | `tracker_*` 工具 | `TrackerStore` |

```go
// internal/runner/runner.go（建议新增）
type Spec struct {
    ColonyID string
    WorkerID string
    BatchID  string
    Task     string
    Input    map[string]any
    Profile  string
    Binding  tracker.Binding // 指向 owner 的 tracker 端点，而不是本地路径
}

type Runner interface {
    Spawn(ctx context.Context, spec Spec) error
    Stop(ctx context.Context, workerID string) error
    Close() error
}

// internal/runner/directory.go
type WorkerRow struct {
    WorkerID string
    Status   string
    BatchID  string
    NodeID   string
    Updated  time.Time
}

type Directory interface {
    List(colonyID string) []WorkerRow
    Get(colonyID, workerID string) (WorkerRow, bool)
    Stop(colonyID, workerID string) error
}
```

本地实现 = 现有 `ColonyRuntime` 的薄包装，行为不变；远程实现 = HTTP / 消息队列。**先做到「换实现不改调用方」，再谈跨机。**

### 4.2 事件：owner 是唯一的聚合点

远程 worker 的 `SUBAGENT_REPORT` 不直接进 queen 的内存 bus，而是：

```text
remote worker ──POST /internal/colony/{id}/events──► owner node
                                                      │
                                       校验 lease epoch + runner 身份
                                                      │
                                       发布到 owner 的 EventBus（同一 stream）
```

这样 queen 侧只认识一个 `EventBus`，前端 SSE 也不用改。注意 `seqCounter` 必须由 owner 分配（`internal/eventbus/bus.go:174-175`），远程事件携带 `event_id` 用于去重，不能自带 seq。

### 4.3 Tracker：接口不变，后端可换

`tracker_sql` / `tracker_upsert` / `tracker_query` 的工具名与语义**保持原样**（parity 约束）。只把存储实现抽成接口：

```go
// internal/tracker/store.go（建议）
type Store interface {
    Execute(ctx context.Context, colonyID, sql string, args ...any) (Rows, error)
    Upsert(ctx context.Context, colonyID, table string, key, cols map[string]any) (RowID, error)
    Query(ctx context.Context, colonyID, sql string) (Rows, error)
}
```

实现差异必须显式记录：

| 后端 | 差异 |
|---|---|
| SQLite（现状） | `_tracker_changes` 由 **触发器**维护（`internal/tracker/tracker.go:161-164`）；`PRAGMA` denylist 语义 |
| Postgres | 触发器要重写成 plpgsql 或应用层写变更日志；`PRAGMA` 类语句要映射为 no-op / 拒绝；`busy_timeout` 换成锁等待 |
| RPC | 只暴露最小面；不要让远程 worker 直接拿 SQL 连接串 |

---

## 5. 并联路线

### P0：修洞 + 定契约（无行为变化）

1. 恢复 `internal/cli/loader.go:283` 的 `return 1`；
2. 新增 `contracts/runner.schema.json`、`contracts/lease.schema.json`、`contracts/handoff.schema.json`；
3. 在 `internal/runner` 里落 `Runner` 接口 + `localRunner`（包装现有 `spawnBatchOn`），先保证 **行为零变化**；
4. 加一组 parity-exempt 测试，锁定「本地 runner 与旧路径事件序列一致」。

验收：全部现有门禁（`fmt-check` / `vet` / `test` / `cross` / `parity` / `parity-targets` / `wiring-check`）保持退出码 0。

### P1：同机多进程分片

目标：N 个 `hive serve`，每个只 load 自己那批 colony。

- **推荐做法**：一节点一 `HIVE_HOME`，前面挂按 `colony_id` 路由的反代。这样 `server.lock` 语义不用改，风险最低。
- **共享 home 的做法**（不推荐先做）：保留 `server.lock` 作为 home 存活标记（语义不变），新增 per-colony lease（§3.1）；janitor 的破坏性操作改为「向 coordinator 申请全局静默」。
- tracker 仍是 SQLite，但**一个 colony 同一时刻只有一个 writer**（WAL 的安全边界）。

验收：
- 两个进程各自 load 不同 colony，互不阻塞；
- 停掉一个进程，另一个进程的 colony 不受影响；
- 同一 colony 被两个进程同时 load 时，第二个被 lease 明确拒绝（而不是静默双写）。

### P2：跨机 worker（推荐先做这个，而不是 colony 迁移）

目标：queen 与 colony 留在 owner 节点，worker 跑在 runner 节点。

```text
owner node                                  runner node
──────────                                  ───────────
run_worker
  └─ Runner.Spawn(spec) ──队列/HTTP──►  hive runner 守护进程
                                          ├─ 拉取 spec
                                          ├─ 构建 AgentLoop（profile/budget）
                                          ├─ 调 tracker RPC（带幂等键）
                                          └─ POST 报告/事件回 owner
  ◄── event ingress ─────────────────────────┘
```

必须定义的协议字段（写进 `contracts/runner.schema.json`）：

| 字段 | 作用 |
|---|---|
| `dispatch_id` | 幂等键：同一任务重复投递只执行一次 |
| `colony_id` / `worker_id` / `batch_id` | 路由与关联 |
| `lease_epoch` | 防止旧 owner 派发的任务在租约失效后继续写 |
| `deadline` / `soft_timeout` | 与现有的软/硬超时语义对齐 |
| `profile` / `budget` | runner 侧必须能独立构建 worker，不依赖 owner 内存 |
| `binding` | tracker 的 RPC 端点 + 认证 scope，**不传本地文件路径** |
| `tools_allowlist` | runner 侧强制过滤，不能只依赖 owner 的 spawn 过滤 |

失败语义：

- **至少一次**：报告可能重复，owner 侧必须按 `(worker_id, batch_id, seq)` 去重；
- **进程崩溃**：runner 重启后从队列重新领取；已执行未确认的任务靠 `dispatch_id` 去重；
- **owner 崩溃**：runner 停止领取新任务；已发出的报告进入 durable queue（复用 queenmail `Queue` 的语义）等 owner 回来；
- **租约失效**：owner 不再接受该 `lease_epoch` 的事件与 tracker 写入。

UI 兼容：

- `LiveWorker` / `ListWorkers` 由 `Directory` 合并「本地活 worker」与「远程状态行」；
- 远程行没有 `*colony.Worker`，因此 `GetWorker()` 返回 nil 是**预期行为**，路由层要按接口降级，而不是 500。

### P3：colony 可迁移（最后做，可能永远不需要）

前置条件全部满足才考虑：

1. `ColonyLease` 跨机可用且带 fencing；
2. tracker 换成网络可达的后端（Postgres / tracker service）；
3. 事件日志、memory、skills、soul 外置或可复制；
4. 会话上下文可转移（`internal/session/fork.go` 是现成的搬运原语，但它搬的是 session，不是 colony 的运行态）。

**建议**：把 P3 定义为「非目标」，直到出现明确的跨机 failover 需求。

---

## 6. 串联路线：tracker 当集成总线

### 6.1 交接表契约

不引入新编排器。stage 之间只通过 tracker 的行交接：

```sql
CREATE TABLE handoff__<stage>__to__<next> (
    id            TEXT PRIMARY KEY,      -- 幂等键（上游行 id 或内容哈希）
    payload       TEXT NOT NULL,         -- JSON：下游需要的最小输入
    status        TEXT NOT NULL,         -- pending | claimed | done | failed
    claimed_by    TEXT,
    claimed_at    TEXT,
    attempts      INTEGER NOT NULL DEFAULT 0,
    last_error    TEXT,
    created_at    TEXT NOT NULL
);
```

规则：

1. **上一段只写 `pending`**，不直接调用下一段；
2. **下一段 playbook 只捞 `pending`**，`UPDATE ... WHERE status='pending'` 原子领取；
3. **幂等键 = 上游行 id**：重复投递不会产生第二行；
4. **状态永远是查询出来的**，不是内存态——崩溃后从表恢复；
5. **交接内容最小化**：只传下游需要的字段 + 引用（artifact 路径 / tracker 行 id），不传整段上下文。

这与现有 playbook 的 `rows` / `grace` / `stall budget` 语义天然对齐（`internal/playbook/runner.go`、`rows.go`、`grace.go`），不需要新的调度原语。

### 6.2 控制面串联：queenmail

需要「A 对 B 说话、等回复」时，用 queenmail，而不是自建 RPC：

- 已有 hop / depth / `reply_to` 语义，可防止无限回声；
- 已有持久队列与重试（`internal/queenmail/queue.go`）；
- 已有 HTTP 回调：Claude Code queen 的回合通过 `HIVE_QUEEN_MAIL_URL` 回写（`internal/claudecode/claude_runner_turn.go:325-335`）。

建议扩展（不改现有字段）：

| 字段 | 用途 |
|---|---|
| `correlation_id` | 贯穿 stage1 → stage2 → … 的追踪 id |
| `artifact_refs` | tracker 行 id / 文件引用，避免把大 payload 塞进信里 |
| `deadline` | 下游超时后回一条明确的失败信，而不是无限等 |

### 6.3 上下文转移

- **默认**：不转移。stage 是独立 colony，靠 handoff 的 `payload` 拿最小输入。
- **需要对话上下文时**：显式用 `internal/session/fork.go`（parity `framework/server/session_fork.py`）搬运；它已经定义了什么带、什么不带（`notCarried` 表：`tasks.json`、`summary.json`、`reminder_state.json`、timeline）。
- **禁止**：让两个进程同时 live 同一个 session（`internal/server/session.go:478` 的内存态会分叉）。

---

## 7. 横切问题

### 7.1 幂等与顺序

| 对象 | 键 | 规则 |
|---|---|---|
| 派发 | `dispatch_id` | 同一 id 只执行一次；重投返回已有结果 |
| 报告 | `(worker_id, batch_id, seq)` | 重复报告丢弃；`seq` 由 owner 分配 |
| tracker 写 | `(colony_id, table, key)` | 沿用现有 `tracker_upsert` 的 key 语义 |
| 交接 | handoff `id` | `INSERT ... ON CONFLICT DO NOTHING` |
| 事件 | `event_id` | owner 侧去重，防止重放造成前端重复 pill |

### 7.2 身份与凭证

- **节点身份**：不要继续用共享的 `HIVE_DESKTOP_TOKEN` 作为跨机凭据。建议 mTLS，或 audience=runner 的短时 JWT，scope 限定 `colony:<id>`。
- **凭证隔离**：远程 runner **不继承** `HIVE_CREDENTIAL_KEY` 与 provider key。直接复用 Claude Code runner 的环境白名单 + 独立 `config_dir` 模式（`internal/claudecode/claude_runner_turn.go`）。
- **工具 allowlist**：在 runner 侧再执行一次，不能只信 owner 的 spawn 过滤。
- **审计**：每次派发、每次 tracker 写、每次 lease 变更都带 `node_id` + `epoch`，否则事后无法判断是谁写的。

### 7.3 预算与背压

- `MaxConcurrentWorkers` 是每进程的（`internal/colony/runtime_capacity.go`）；N 个节点会变成 N 倍。
- 需要**全局配额**：按 colony 或按 provider 的 token bucket，放在 lease store 同一层。
- 队列 depth、lease 等待时间、tracker `busy` 错误率要作为背压信号暴露给 queen，否则她只会继续 `run_worker`。

### 7.4 可观测性

最小字段集：

```text
correlation_id = <colony_id>/<batch_id>/<stage>
node_id, lease_epoch, dispatch_id
worker_id, batch_id, worker_seq
tracker_table, tracker_row_id
```

指标建议：派发延迟、队列深度、报告去重命中、租约过期次数、tracker busy 次数、跨节点 RTT。

### 7.5 与 Python 的 parity 约束

这个仓库的 parity 是**双向契约**，不是单侧自由：

- 新增 wire 字段必须先写 `contracts/*.schema.json`，再让 Python / Go 同步实现；
- 新增工具名要么两侧都注册，要么显式 `// Parity-exempt: 理由`；
- 现有门禁：`gen_package_parity.py`、`check_parity.sh`、`check_parity_targets.sh`、`*_parity_test.go`。任何协议变更都要跑完整 `make ci`。

结论：**先定义 schema，再写实现，最后补测试**——反过来会反复返工。

---

## 8. 安全边界（不可省）

| 面 | 风险 | 要求 |
|---|---|---|
| 监听地址 | 非 loopback 暴露 | 先恢复 `return 1`；默认仍 loopback；显式 `--host` + 节点身份 |
| 节点间 RPC | 伪造 owner / 重放 | mTLS 或短时 JWT；`lease_epoch` fencing；事件去重 |
| tracker RPC | 越权写别的 colony | scope 到 `colony:<id>`；服务端二次校验 |
| runner 凭证 | 泄漏用户 key | 不继承环境；独立配置目录；按需注入短时 token |
| 出站 HTTP | SSRF | `netguard` allowlist 只对 runner 端点放行（§3.3） |
| 浏览器 | 远程节点无本机 Chrome | 需要浏览器的任务 pin 到有 bridge 的节点；远程浏览器是独立项目 |
| 管理面 | janitor 在多节点误判 | 破坏性操作改为 coordinator 统一决策 |

---

## 9. 最小验证实验

按顺序做，每个实验都有明确的「通过」标准。

### E1：同 home 第二进程（验证 lock 冲突）

- 步骤：同一 `HIVE_HOME` 起两个 `hive serve`，load 不同 colony。
- 预期：第二个能启动（marker 不是锁），但会覆盖 marker；先退出的进程只删 pid 匹配的 marker，留下错误状态。同时观察同一 colony 是否可能被两个进程同时 load。
- 通过标准：能明确复现，并据此决定「一节点一 home」还是「先做 colony lease」。

### E2：远程 worker 回显任务

- 步骤：owner 派一个不需要外部工具的 worker；runner 在另一进程执行，写 tracker，回报告。
- 观察：派发延迟、报告端到端延迟、tracker busy 次数。
- 通过标准：报告在 owner 侧只出现一次；tracker 行正确；kill runner 后任务可从队列重新领取。

### E3：runner 中途崩溃

- 步骤：worker 执行到一半 kill runner。
- 通过标准：owner 在 deadline 内收到失败/超时报告；`dispatch_id` 重投不会产生第二份结果；tracker 行可从 `state.json` 恢复（`internal/colony/worker_state.go` 的 `inFlightWorkerRunStates()`）。

### E4：串联崩溃恢复

- 步骤：stage1 写 100 行 handoff，stage2 处理到第 40 行时 kill。
- 通过标准：重启后只处理剩余 60 行；不重复处理前 40 行；`attempts` / `last_error` 可查。

### E5：netguard allowlist

- 步骤：runner 在 `10.x` 地址；owner 用带 allowlist 的客户端访问。
- 通过标准：runner 端点可达；用户自发 HTTP 工具访问同一内网仍被拦截。

---

## 10. 落地顺序与依赖

| 阶段 | 内容 | 依赖 | 建议 |
|---|---|---|---|
| **P0** | 修守卫、定 schema、`Runner` 接口 + local 实现 | 无 | 先做，风险最低，收益是后续所有阶段的契约基础 |
| **P1** | 同机多进程分片 | P0 | 推荐「一节点一 home」，把 colony lease 留到 P2 前 |
| **P2** | 跨机 worker + event ingress + tracker RPC | P0、P1、lease | **推荐优先于 colony 迁移** |
| **P2.5** | 串联 handoff + queenmail 扩展 | P0、tracker 稳定 | 可与 P2 并行，互不阻塞 |
| **P3** | colony 跨机迁移 / failover | P2 全部 | 非目标，除非出现明确需求 |

---

## 11. 风险登记

| 风险 | 触发条件 | 缓解 |
|---|---|---|
| 双写 tracker | 两个 owner 同时认为自己是 owner | 租约 + epoch fencing；写前校验 |
| 报告重复 | 网络重试 / runner 重启 | `(worker_id, batch_id, seq)` 去重 |
| 事件乱序 | 多节点各自发 seq | seq 只由 owner 分配；远程事件带 `event_id` |
| 额度打穿 | N 节点 × 每节点并发上限 | 全局 token bucket |
| 安全回退 | 为联调临时关掉 netguard / token 守卫 | 守卫必须保留，只加 allowlist；PR 检查清单 |
| parity 失控 | 只改 Go 侧协议 | 先 schema 后实现；`make ci` 必须绿 |
| 浏览器任务失败 | worker 被派到无 Chrome 的节点 | profile 里声明 `requires_browser`，调度器只投放到符合条件的节点 |
| 迁移成本失控 | 过早做 colony 迁移 | 把 P3 写成非目标，直到 E2/E3 证明需要 |

---

## 12. 待决问题（需要产品 / 架构拍板）

1. **同一 `HIVE_HOME` 是否允许多 runtime？**
   建议：不允许。用「一节点一 home」换简单性；共享 home 只在明确需要时做 lease。
2. **colony 的 owner 粒度是什么？**
   建议：一个 colony 一个 owner；queen 与它的 tracker 同节点，worker 可以出去。
3. **队列选型**：Redis Streams / NATS / 纯 HTTP 长轮询？
   建议：先用 HTTP + durable queue（复用 queenmail `Queue` 文件语义），证明语义后再换 broker。
4. **tracker 后端是否需要 Postgres？**
   建议：只要「一 colony 一 writer」成立，SQLite 就够；跨机 failover 才需要 Postgres。
5. **串联的交接介质**：tracker 表 vs 对象存储 + 引用？
   建议：tracker 表存状态与最小 payload，大文件放 artifact store 并只传引用。
6. **节点身份**：mTLS 还是 JWT？
   建议：内部集群 mTLS；跨组织 / 跨云用短时 JWT。
7. **浏览器任务**：pin 节点，还是做独立 browser runner？
   建议：先 pin；独立 browser runner 单独立项。

---

## 13. 附录：建议新增的包与契约

```text
internal/
  runner/            Runner 接口、localRunner、httpRunner、Directory
  lease/             Store 接口、fileStore、pgStore/redisStore
  tracker/store.go   Store 接口（sqlite 实现保留现有代码）
  eventbus/ingress.go  owner 侧事件入口（鉴权 + epoch 校验 + 去重）

contracts/
  runner.schema.json   Spawn/Stop/Report/Heartbeat 的 wire 形状
  lease.schema.json    Acquire/Renew/Release/Owner 的 wire 形状
  handoff.schema.json  handoff 行的字段与状态机
```

设计原则一句话：

> **不要给 Hive 加一个调度中心；把 Hive 已有的四个基底（执行、状态、信号、生命周期）各自的实现换成本地/远程可插拔，然后让 tracker 继续当唯一共享事实。**

---

## 14. 一句话结论

**go_hive 的并联/串联不是「把单机程序改成分布式程序」，而是「把四个 substrate 的单机实现换成可插拔实现」。**
先修三处安全守卫、定三份契约、抽四个接口；并联先做远程 worker，串联先用 handoff 表。colony 跨机迁移留到最后，且默认不做。
