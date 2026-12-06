# Playbook 传输层（stdio）协议与业务流程设计

> **双形态说明（2026-12-06）**：本文是人类可读的叙事草稿。**canonical 源**是生成器 `go_hive/scripts/gen_playbook_transport_design.py`；它同时产出：
> - **面向 agent 的结构化存储**：`go_hive/docs/playbook-transport-stdio-design.json`（`go-hive-ontology/1` 领域切片，parent 为 `go_hive/architecture/ontology.json`）
> - **面向人类的可视化展示**：`go_hive/docs/playbook-transport-stdio-design.html`
>
> 以 JSON/HTML 为准；本文只保留叙述性上下文，字段级事实、不变量、状态机、过程目录与验收链均在生成器中。漂移检查：`uv run --no-project python go_hive/scripts/gen_playbook_transport_design.py --check`。

> 状态：**design（模型设计，未实现）**。本文定义 stdio 传输层的静态本体与动态过程本体，作为 Python/Node 桥与后续 HTTP 传输的共同基线。
> 范围：`Host（Go） ↔ Runner（外部解释器）` 的进程内传输；不改变既有 Python `.play.py` 行为。
> 关联：
> - [`playbook-python.md`](./playbook-python.md)（Python 桥契约与证据）
> - [`playbook-node-design.md`](./playbook-node-design.md)（Node 外部桥需求-设计链）
> - 机器可读：`playbook-node-design.json`（`go-hive-ontology/1` 特化切片）；可视化：`playbook-node-design.html`
> - [`playbook-primitives.html`](./playbook-primitives.html)（8 个运行时原语）
> - [`runner-workstreams.html`](./runner-workstreams.html)（Provider / Transport / Addressing 三轴）
> 口径：**as-built** 标记现有代码事实；**proposed** 标记本次设计新增/建议项。

---

## 00 设计目标

1. 用**本体论**（实体、属性、关系、不变量、状态）精确描述 stdio 传输“有什么”。
2. 用**过程本体论**（过程、事件、前置/后置、时序、并发、超时）精确描述“怎么发生”。
3. 让 Python 与 Node 的 bootstrap **共享同一套消息目录与状态机**，只替换解释器与语言适配。
4. 为后续 HTTP 传输预留**同构映射**：HTTP 只是把 Frame 换成请求/事件流，业务过程不变。
5. 不引入新语义：所有原语仍来自上游 `PlaybookRun`；只有 `dispatch_one` / `query_rows` 跨进程。

**非目标**：不设计 HTTP 拓扑（第二个方向，已调研未确认）；不新增语言原语；不改变工具载荷。

---

## 01 分层模型

```text
L5  Host Adapter      RunPlaybook / dispatchOne / queryRowsForBinding（Go，colony 绑定）
L4  Business Runtime  PlaybookRun：converge / worker / lane / deadletter / log / phase
L3  Session           Runner 生命周期、load/run、超时、取消、静默守护
L2  Protocol          Message 目录：init/run/loaded/load_error/result/run_error/fatal/protocol_error
L1  Framing           行式 JSON（UTF-8，一行一个对象，LF 分隔，≤ 32 MiB）
L0  OS                exec、stdin/stdout 管道、进程组、SIGTERM/SIGKILL、临时目录
```

**分层纪律**：
- L1 只负责“一行一对象”，不解释语义。
- L2 只负责“消息类型 + id 关联”，不持有业务状态。
- L3 只负责“生命周期 + 预算 + 取消”，不实现 converge。
- L4 只负责“业务原语”，不直接读写管道。
- L5 只做“colony 绑定 + 工具载荷”，不感知传输细节。

---

# 第一部分：静态结构建模（本体论）

## 02 实体目录（Entity Catalog）

### 2.1 传输层实体（L0–L2）

| 实体 | 定义 | 身份 | 关键属性 | 关系 | 生命周期 |
| --- | --- | --- | --- | --- | --- |
| **Host** | Go 侧执行器（`RunPlaybook` / `playbookRuntime`） | 进程 + `run_id` | binding、runID | 拥有 1 个 Runner | 一次 run |
| **Runner** | 外部解释器进程（Python/Node） | `pid` | interpreter、version、language | 承载 1 个 Run | 进程 |
| **Bridge** | stdin/stdout 管道 + 行协议 | `(stdin, stdout)` | maxLineBytes=32MiB | 连接 Host↔Runner | 进程 |
| **Frame** | 一行 UTF-8 JSON | 行序号 | bytes、raw | 含 1 个 Message | 瞬时 |
| **Message** | Frame 解析后的对象 | `(type)` 或 `(id)` | type、id、method、params、result、error | Request / Response / Event | 瞬时 |
| **Request** | Runner→Host 调用 | `id`（int64，run 内单调） | method、params | 恰好 1 个 Response | 未应答 |
| **Response** | Host→Runner 应答 | `id` | result 或 error | 应答 1 个 Request | 瞬时 |
| **Event** | Runner→Host 控制/终态 | `type` | type、meta、result、error | 可能终态 | 瞬时 |
| **Error** | 类型化失败 | kind | kind、message、concise、traceback | 可嵌入 Event | 瞬时 |
| **Timeout** | 预算 | 名称 | load=120s、worker=600s、stall=900s、grace=1.5s、kill=2s | 守护 Run | run |
| **Cancellation** | 取消信号 | ctx | reason | 终止 Runner | run |

### 2.2 业务层实体（L3–L5）

| 实体 | 定义 | 身份 | 关键属性 | 关系 | 生命周期 |
| --- | --- | --- | --- | --- | --- |
| **Run** | 一次 playbook 执行 | `run_id` | status、dispatched、deadletter | 1 Script、1 Meta、0..N Lane、0..N Dispatch、1 DeadLetter、1 Log、0..1 Phase | 到终态 |
| **Script** | playbook 源码 | `(source_path, run_id)` | text、language | 定义 Meta、run() | run |
| **Meta** | 脚本元数据 | `name` | name、description、concurrency | 约束 Run | run |
| **Dispatch** | 一次 worker 派发 | `(run_id, seq)` | task、opts | 产生 1 Worker、1 Report | attempt |
| **Worker** | colony worker | `worker_id` | status、report | 属于 1 Dispatch | worker |
| **Report** | worker 终态报告 | `worker_id` | status、data、error | 应答 1 Dispatch | 瞬时 |
| **Lane** | 并发/速率车道 | `(run_id, name)` | concurrency、rate_per_min | 门控 Dispatch | run |
| **DeadLetter** | 未解决行 | `run_id` | items | 收集剩余行 | run |
| **Log** | 日志行 | `(run_id, index)` | text | — | run |
| **Phase** | 当前阶段 | `run_id` | title | — | run |
| **Tracker** | 事实源 DB | `binding` | tracker.db | 应答 query_rows | colony |
| **PlaybookRunRow** | 运行记录 | `run_id` | status、result_json、logs_json | 持久化 Run | 永久 |

## 03 关系模型（Relationships）

```text
Host 1 ─── 1 Runner 1 ─── 1 Run
Run 1 ─── 1 Script
Run 1 ─── 1 Meta
Run 1 ─── 0..N Lane
Run 1 ─── 0..N Dispatch
Dispatch 1 ─── 1 Worker
Dispatch 1 ─── 1 Report
Run 1 ─── 1 DeadLetter
Run 1 ─── 1 Log
Run 0..1 ─── 1 Phase

Request 1 ─── 1 Response        (按 id 关联)
Frame 1 ─── 1 Message
Lane 1 ─── 0..N Dispatch        (门控)
Tracker 1 ─── 0..N query_rows
```

**基数与所有权**：
- Host 对 Runner 是**一次性**所有权：每次工具调用 = 一次 `python3`/`node` 子进程。
- Runner 对 Run 是**1:1**：bootstrap 只加载一个脚本、只执行一个 `run()`。
- Dispatch 对 Worker 是**1:1**：playbook 派发是 size-1 batch，`batch_index=1`，用 `WorkerSeq` 区分 peer。
- Request 对 Response 是**1:1**：每个 id 恰好一个应答；重复应答视为协议错误。
- DeadLetter 对剩余行是**1:N**：`converge` 结束后统一收集。

## 04 类型系统（Type System）

### 4.1 标量类型

| 类型 | 定义 | 约束 |
| --- | --- | --- |
| `Id` | `int64` | 正整数，run 内单调；从 1 开始 |
| `Method` | 枚举 | `"query_rows"` \| `"dispatch_one"` |
| `EventType` | 枚举 | `"loaded"` \| `"load_error"` \| `"result"` \| `"run_error"` \| `"fatal"` \| `"protocol_error"` |
| `RunStatus` | 枚举 | `"completed"` \| `"failed"` \| `"started"` \| `"stopped"` \| `"unsupported"` |
| `WorkerStatus` | 枚举 | `"success"` \| `"partial"` \| `"failed"` \| `"timeout"` \| `"stopped"` |
| `Language` | 枚举（proposed） | `"python"` \| `"node"` |
| `Protocol` | 字符串（proposed） | `"hive-playbook/1"` |

### 4.2 复合类型（Go as-built）

```go
type bridgeMessage struct {
    ID            int64           `json:"id"`
    Type          string          `json:"type"`
    Method        string          `json:"method"`
    Params        json.RawMessage `json:"params"`
    Result        json.RawMessage `json:"result"`
    Error         json.RawMessage `json:"error"`
    Meta          map[string]any  `json:"meta"`
    PythonVersion string          `json:"python_version"`
}

type bridgeEvent struct {
    Type          string
    Meta          map[string]any
    PythonVersion string
    Result        json.RawMessage
    Error         pythonWireError
    Err           string
    Line          string
}

type pythonWireError struct {
    Kind      string `json:"kind"`
    Message   string `json:"message"`
    Concise   string `json:"concise"`
    Traceback string `json:"traceback"`
}
```

> 位置：`internal/playbook/python.go:239-265`。Node/HTTP 必须复用同一 JSON 形状；`python_version` 建议在 v1 中作为 `runtime_version` 的别名保留。

### 4.3 JS/TS 类型（proposed）

```ts
export type Id = number;
export type Method = "query_rows" | "dispatch_one";
export type EventType = "loaded" | "load_error" | "result" | "run_error" | "fatal" | "protocol_error";

export interface WireError {
  kind: string;
  message: string;
  concise: string;
  traceback: string;
}

export interface HostRequest {
  id: Id;
  method: Method;
  params: Record<string, unknown>;
}

export interface HostResponse {
  id: Id;
  result?: unknown;
  error?: string;
}

export interface RunEnvelope {
  meta: Record<string, unknown>;
  result: unknown;
  logs: string[];
  deadletter: Array<{ row: Record<string, unknown>; reason: string }>;
  dispatched: number;
}
```

## 05 不变量（Invariants）

> 每条不变量都必须有一条可执行的验收（见 §13）。违反即为协议错误，**不得静默继续**。

| # | 不变量 | 依据 | 违反后果 |
| --- | --- | --- | --- |
| I1 | **stdout 只承载协议**；脚本 `print()`/`console.log()` 走 stderr | bootstrap 重定向 | 非 JSON 行 → `protocol_error` |
| I2 | **先登记后发送**：请求 id 必须在写请求前进入 pending | `_rpc_sync` / `_rpc_async` | 回复被丢弃 → 永久等待（历史 P0） |
| I3 | **每个 Request 恰好一个 Response** | 协议定义 | 重复/缺失 → `protocol_error` / 停摆 |
| I4 | **`loaded` 先于 `run`** | bootstrap `main()` | 顺序错 → `fatal` |
| I5 | **每个 Run 恰好一个终态** | `Execute` 事件循环 | 无终态 → 静默守护兜底 |
| I6 | **终态后无消息** | `Execute` 返回 | 迟到消息被忽略或报错 |
| I7 | **只有 `dispatch_one` / `query_rows` 跨进程** | `handleRequest` 默认分支 | 未知 method → `error` |
| I8 | **子进程独立进程组**，终止先 SIGTERM 后 SIGKILL | `python_process_unix.go` | 孤儿进程 |
| I9 | **子进程只拿最小环境**，不继承 `HIVE_*`/密钥 | `pythonChildEnv` | 凭据泄漏 |
| I10 | **load 同步且有界**（120s） | `pythonLoadTimeout` | 模块级死循环挂死 |
| I11 | **run 无总时限**，但有静默守护（默认 900s） | `DefaultStallTimeout` | 桥死锁永久挂起 |
| I12 | **worker 重试只覆盖生命周期失败** | `Worker()` | 重复副作用 |
| I13 | **永久失败只死信一次** | `Converge()` 末尾 | 重复死信 |
| I14 | **run 恰好记录一次**到 `playbook_runs` | `recordPlaybookRun` | 重复行/丢失行 |
| I15 | **cap 抬升后必恢复**：`max(original, concurrency)` | `runPythonPlaybook` | 并发泄漏 |
| I16 | **单行 ≤ 32 MiB**，stderr 尾 ≤ 64 KiB | `handleLine` / `pythonTailBuffer` | 内存膨胀 |
| I17 | **缺解释器 → `unsupported` + 0 派发** | `ResolvePythonInterpreter` | 假成功 |
| I18 | **`playbook_name` 解析确定**：`.play.json` → `.play.py` → `.play.js` → `.play.ts` | `resolvePlaybookScript` | 静默改变入口 |

## 06 状态模型（State Machines）

### 6.1 Runner 生命周期

```text
Created
  │ exec.Start
  ▼
Spawned ── init 写失败 ──► BridgeError
  │ init 已发送
  ▼
Loading ── load_error ──► LoadFailed
  │ loaded
  ▼
Loaded ── run 写失败 ──► BridgeError
  │ run 已发送
  ▼
Running
  ├─ result ────────────► Completed
  ├─ run_error ─────────► Failed
  ├─ fatal ─────────────► Fatal
  ├─ protocol_error ────► ProtocolError
  ├─ ctx 取消 ──────────► Cancelled
  ├─ 静默超预算 ────────► Stalled
  └─ 子进程退出 ────────► Exited
        │
        ▼
      Closed（Close：SIGTERM→SIGKILL→Wait→删临时目录）
```

**约束**：
- `Completed` / `Failed` / `Fatal` / `ProtocolError` / `Cancelled` / `Stalled` / `Exited` 都是终态；终态后 `Close` 必须幂等。
- `LoadFailed` 在工具层映射为 `status="failed"` + `playbook did not start — …`。
- `Cancelled` 在工具层映射为 `status="stopped"`（女王主动停止不是失败）。

### 6.2 Request 生命周期

```text
Registered ── send ──► Sent ── host 应答 ──► Answered
     │                   │
     │                   ├─ error ─────────► Failed
     │                   └─ 父侧静默 ──────► TimedOut
     └─ 发送前取消 ────────────────────────► Dropped
```

**约束**：`Registered` 必须先于 `Sent`（I2）；`Answered`/`Failed`/`TimedOut` 都只发生一次。

### 6.3 Worker 派发生命周期

```text
Pending
  │ lane gate + rate gate
  ▼
Spawned
  │ worker 运行
  ▼
Running
  ├─ report status=success ──► Done
  ├─ report status=partial ──► Done（receipt 携带）
  ├─ report status=failed ───► Failed
  ├─ report status=timeout ──► Failed
  ├─ report status=stopped ──► Failed
  └─ 无报告 ─────────────────► Failed("no report from worker")
        │
        ├─ attempt < attempts ──► Retry（backoff）
        └─ converge 结束 ───────► DeadLetter（若仍 pending）
```

### 6.4 Run 结果状态

```text
Running
  ├─ 正常返回 ─────────────► Completed
  ├─ load 失败 ────────────► Failed（playbook did not start）
  ├─ run 异常 ─────────────► Failed（playbook failed）
  ├─ 并发超限 ─────────────► Failed（meta['concurrency']=N exceeds …）
  ├─ stop 取消 ────────────► Stopped
  ├─ 无解释器 ─────────────► Unsupported
  ├─ ctx 取消 ─────────────► Cancelled
  └─ 静默超预算 ───────────► Stalled
```

---

# 第二部分：动态行为建模（过程本体论）

## 07 过程目录（Process Catalog）

| # | 过程 | 触发 | 输入 | 输出 | 前置 | 后置 | 并发 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1 | **SpawnRunner** | `RunPlaybook` | interpreter、script、run_id | Runner | binding 有效 | 进程组、临时目录、最小 env | 1 |
| P2 | **Init** | P1 | script、run_id、timeouts、cap | `init` frame | — | 写成功或 `BridgeError` | 1 |
| P3 | **Load** | P2 | script | `loaded` / `load_error` | reader 线程已启动 | meta/run 校验 | 1 |
| P4 | **SendRun** | P3 `loaded` | args、cap | `run` frame | meta 有效 | 写成功或超时 | 1 |
| P5 | **DispatchOne** | `worker()` | task、opts | report | lane gate 通过 | worker 派发、等报告 | N |
| P6 | **QueryRows** | `tracker_query()` | sql | rows | — | ≤ 100k 行；错误→空 | 1（Python 同步）/ async（Node） |
| P7 | **ConvergeRound** | `converge()` | pending、dispatch | results | — | chunk 并发、round 日志 | 1 轮内 N |
| P8 | **WorkerAttempt** | P5 | task | result | — | `dispatched++` | N |
| P9 | **Backoff** | 重试 | backoff、attempt | sleep | — | exp/linear ≤ 30s | N |
| P10 | **LaneAcquire** | P5 | lane | slot | lane 已声明 | 并发 + 速率门 | N |
| P11 | **DeadLetter** | converge 结束 | remaining | deadletter | — | 每行一次 | 1 |
| P12 | **Finish** | 终态 | out/err | payload | — | 记录 run、恢复 cap、通知 | 1 |
| P13 | **Cancel** | ctx / stop | run_id | terminated | — | SIGTERM→SIGKILL | 1 |
| P14 | **StallGuard** | 无活动 | budget | error | — | 杀进程组、返回诊断 | 1 |
| P15 | **Close** | Finish | — | — | — | 删临时目录；幂等 | 1 |
| P16 | **RecordRun** | Finish | out/err | row | — | 恰好一次 | 1 |
| P17 | **NotifyComplete** | 后台完成 | notice | bus event | — | 逐字 `[PLAYBOOK_COMPLETE]` | 1 |

## 08 消息目录（Message Catalog）

| 消息 | 方向 | 时机 | 载荷 | 终态 | 关联 |
| --- | --- | --- | --- | --- | --- |
| `init` | Host→Runner | 启动 | `script`, `run_id`, `default_timeout`, `concurrency_cap`, `protocol?` | 否 | — |
| `run` | Host→Runner | `loaded` 后 | `args`, `concurrency_cap` | 否 | — |
| `loaded` | Runner→Host | load 成功 | `meta`, `python_version` | 否 | — |
| `load_error` | Runner→Host | load 失败 | `error{kind,message,concise,traceback}` | 是 | — |
| `query_rows` | Runner→Host | `tracker_query` | `sql` | 否 | `id` |
| `dispatch_one` | Runner→Host | `worker` | `task, data, profile, timeout, schema, goal` | 否 | `id` |
| `result` | Host→Runner | 应答 | `result` | 否 | `id` |
| `error` | Host→Runner | 应答失败 | `error` | 否 | `id` |
| `result` | Runner→Host | run 成功 | `{meta,result,logs,deadletter,dispatched}` | 是 | — |
| `run_error` | Runner→Host | run 异常 | `error{...}` + logs/dispatched/deadletter | 是 | — |
| `fatal` | Runner→Host | 版本/协议 | `error{...}` | 是 | — |
| `protocol_error` | Runner→Host | 畸形输入 | `error` / `line` | 是 | — |
| `eof` | 内部 | reader EOF | — | 是 | — |

> **命名冲突注意**：`result` 同时用于“Host 应答”和“Runner 终态”。在静态类型里建议区分为 `Response.result` 与 `Event.result`；线协议保持现状（as-built），由 `type`/`id` 二选一判定（I3）。

## 09 时序模型（Sequence）

### 9.1 快乐路径

```text
Host                                   Runner
  │ exec(node/python bootstrap)          │
  │ ── init{script,run_id,timeout} ────►│
  │                                      │ compile + exec + validate meta/run
  │ ◄────────────── loaded{meta} ───────│
  │ ── run{args,concurrency_cap} ──────►│
  │                                      │ run(args)
  │ ◄────────── query_rows{sql} ─────────│  (id=1)
  │ ── result{rows} ────────────────────►│
  │                                      │ converge → worker()
  │ ◄──────── dispatch_one{task,...} ────│  (id=2..N)
  │ ── result{report} ───────────────────►│
  │                                      │ (repeat rounds)
  │ ◄──────────── result{envelope} ──────│
  │ Close()                              │
```

### 9.2 加载失败

```text
Host                                   Runner
  │ ── init ───────────────────────────►│
  │                                      │ compile/exec 抛异常
  │ ◄──────── load_error{error} ─────────│
  │ Close()                              │
```

工具层：`status="failed"`、`error="playbook did not start — <concise>"`、`traceback` 完整；**零 worker 派发**。

### 9.3 运行失败

```text
Host                                   Runner
  │ ── run ────────────────────────────►│
  │                                      │ run() 抛异常
  │ ◄──────── run_error{error,logs,...} ─│
  │ Close()                              │
```

工具层：`status="failed"`、`error="playbook failed — <concise>"`。

### 9.4 重试 + 退避

```text
worker(task, retries=1, backoff="exp")
  ├─ attempt 1 → dispatch_one → report{failed/timeout}
  ├─ backoff exp(1) = 2s
  └─ attempt 2 → dispatch_one → report{success}
```

每次 attempt 都 `dispatched++`；只有生命周期失败重试。

### 9.5 取消 / 停止

```text
Host                                   Runner
  │ ctx cancel / action=stop            │
  │ ── SIGTERM(process group) ─────────►│
  │ ── 2s 后 SIGKILL ──────────────────►│
  │ Wait()                               │
  │ 记录 playbook_runs(status=error, error="stopped by stop_playbook") │
```

工具层：`status="stopped"`；已 done 的行保留，重跑即续跑。

### 9.6 静默停摆

```text
Host                                   Runner
  │ 连续 900s 无任何行输出              │
  │ ── SIGTERM(process group) ─────────►│
  │ ── 2s 后 SIGKILL ──────────────────►│
  │ 返回 BridgeError:                    │
  │   no bridge activity for 900s;       │
  │   served=N; in-flight=[id:method]    │
  │   stderr: <tail>                     │
```

任何一行桥输出都重置预算（`touchActivity`）。

### 9.7 协议错误

```text
Runner → Host 非 JSON 行 / 超长行 / 无 type 无 id
  │
  ▼
Host 返回 protocol_error
  │ 工具层 status="failed"
  ▼
不静默跳过
```

### 9.8 后台完成（fast-grace）

```text
RunPlaybook
  ├─ 启动 Execute goroutine
  ├─ 等待 1.5s（HIVE_PLAYBOOK_FAST_GRACE）
  │    ├─ 窗口内完成 → 返回真实 payload（completed/failed）
  │    └─ 超窗 → 返回 started + run_id
  └─ 后台 finisher：
       ├─ 记录 playbook_runs
       ├─ 恢复 cap
       ├─ 发布 [PLAYBOOK_COMPLETE]
       └─ Close
```

## 10 并发模型（Concurrency）

| 维度 | 语义 | 实现 |
| --- | --- | --- |
| 请求并发 | 多个 `dispatch_one` 可同时在飞 | Host 每个请求一个 goroutine；Node `Promise.allSettled` |
| 关联 | 按 `id` 关联；无全局顺序 | `_pending` map + `id` |
| `query_rows` | Python 同步；Node async | 同步阻塞脚本线程 / `await` |
| `converge` | 一轮内 chunk 并发 | `chunk` 信号量 |
| lane | 并发 + 启动速率 | `Semaphore` + `_RateGate` |
| 事件通道 | 有界（8） | `p.events` |
| stderr | 有界（64 KiB 尾部） | `pythonTailBuffer` |
| 单行 | 有界（32 MiB） | `handleLine` |
| 背压 | 管道写有界；事件通道阻塞 reader | `sendWithin` / `emitEvent` |

**不变量**：
- 不同 `id` 的应答不得串线（I3）。
- 一个 lane 的并发不得超过声明值；rate gate 只限制启动间隔，不限制并行。
- 静默预算只由“桥输出”重置，不由 worker 运行状态重置。

## 11 超时与生命周期

| 预算 | 默认 | 来源 | 作用 |
| --- | --- | --- | --- |
| `loadTimeout` | 120s | `pythonLoadTimeout` | 模块级死循环兜底 |
| `defaultTimeout` | 600s | `pythonDefaultTimeout` | 单个 worker 默认超时 |
| `stallTimeout` | 900s | `DefaultStallTimeout()` = 600 + 300 | 桥连续静默预算 |
| `fastGrace` | 1.5s | `HIVE_PLAYBOOK_FAST_GRACE` | 快速结果窗口 |
| `killGrace` | 2s | `pythonKillGrace` | SIGTERM → SIGKILL |
| `writeTimeout` | 同静默预算 | `sendWithin` | 管道写不阻塞调用方 |

**生命周期规则**：
- `load` 同步完成；`run` 异步（工具层可后台完成）。
- 终态后必须 `Close`（幂等）。
- `stop` 是结果不是失败；记录 `stopped by stop_playbook`。

## 12 错误本体（Error Ontology）

| 错误类 | 阶段 | 工具层映射 | 是否终态 |
| --- | --- | --- | --- |
| `PlaybookScriptError`（load） | load | `failed` + `playbook did not start — …` | 是 |
| `PlaybookScriptError`（run） | run | `failed` + `playbook failed — …` | 是 |
| `PythonUnavailableError` | spawn | `unsupported` + `dispatched=0` | 是 |
| `PythonBridgeError`（协议） | 任意 | `failed` + `cannot parse interpreter output` | 是 |
| `PythonBridgeError`（停摆） | run | `failed` + `no bridge activity for Ns` | 是 |
| `PythonBridgeError`（退出） | 任意 | `failed` + `exited before producing a result (exit code N)` | 是 |
| `context.Canceled` | 任意 | `stopped`（stop）或 `failed`（外部取消） | 是 |

**错误载荷**：`kind / message / concise / traceback`；`concise` 带 root cause + `(playbook line N)`；`traceback` 是完整栈。

## 13 业务过程模型（Business Process）

### 13.1 Converge 循环

```text
converge(pending, dispatch, max_rounds, circuit_breaker, chunk):
  chunk = chunk ?? concurrency_cap
  warn if chunk > cap or lane_total > cap
  rounds = 0
  for round in 1..max_rounds:
      rows = pending()
      if rows empty: break
      rounds++
      results = parallel(dispatch(row, i) for row in rows, limit=chunk)
      log("round N: X dispatched, Y ok, Z failed")
      if circuit_breaker and failed/len(rows) > breaker: break
  remaining = pending()
  deadletter.add({row, reason: "unresolved after N round(s)"}) for each remaining
  return {rounds, converged, remaining, dead_lettered}
```

### 13.2 Worker 重试

```text
worker(task, retries, backoff, timeout, ...):
  attempts = max(1, retries + 1)
  for attempt in 1..attempts:
      report = dispatch_one(task, ...)
      dispatched++
      if report.status == "success": return done
      last_error = report.error || "worker status=" + status
      if attempt < attempts: backoff(backoff, attempt)
  return {status: "failed", error: last_error, attempts}
```

### 13.3 Lane / RateGate

```text
lane(name, concurrency, rate_per_min):
  semaphore[name] = Semaphore(max(1, concurrency))
  rate_gate[name] = RateGate(60 / rate_per_min) if rate_per_min > 0

dispatch_guarded(task, lane):
  if gate = rate_gate[lane]: await gate.acquire()
  if sem = semaphore[lane]: async with sem: await rpc("dispatch_one", ...)
  else: warn "lane not declared"; await rpc(...)
```

### 13.4 DeadLetter

```text
converge 结束后：
  remaining = pending()
  for row in remaining:
      deadletter.add({row, reason: "unresolved after N round(s)"})
```

### 13.5 Resume

```text
run_playbook(playbook_name="x")
  → 解析 playbooks/x.play.py（或 .play.js/.ts）
  → 加载执行
  → pending() 只返回未 done 行
  → 已完成行天然跳过
```

**无 checkpoint**：Tracker 是唯一事实源。

### 13.6 Cap 抬升/恢复

```text
original = colony.max_concurrent_workers
raised = max(original, meta.concurrency)
colony.max_concurrent_workers = raised
run...
finally: colony.max_concurrent_workers = original
```

### 13.7 Fast-grace 与后台完成

见 §9.8。

---

## 14 跨层映射

| 业务原语 | 传输消息 | 位置 |
| --- | --- | --- |
| `worker()` | `dispatch_one` | `python_bootstrap.py:491` / `python.go:820` |
| `tracker_query()` | `query_rows` | `python_bootstrap.py:406` / `python.go:805` |
| `converge / retry / lane / deadletter / log / phase` | 进程内 | bootstrap |

| Run 状态 | 工具 payload |
| --- | --- |
| `completed` | `{status:"completed", run_id, concurrency, dispatched, dead_lettered, result, log_db, playbook_name, playbook_path}` |
| `failed`（load） | `{status:"failed", run_id, error:"playbook did not start — …", traceback}` |
| `failed`（run） | `{status:"failed", run_id, error:"playbook failed — …", traceback, log_db}` |
| `started` | `{status:"started", run_id, concurrency, log_db, playbook_name, playbook_path, message}` |
| `stopped` | `{status:"stopped", run_id, playbook_name, playbook_path, dispatched}` |
| `unsupported` | `{status:"unsupported", error:"…", dispatched:0, …}` |

| 状态 | `playbook_runs` 行 |
| --- | --- |
| 成功 | `status="done"`、`name=meta.name`、`result_json`、`logs_json` |
| 失败/停止 | `status="error"`、`name=NULL`、`error=full traceback` |

---

## 15 协议版本与演进（proposed）

### 15.1 版本字段

在 `init` 中新增（additive，Python bootstrap 可忽略）：

```json
{
  "type": "init",
  "protocol": "hive-playbook/1",
  "language": "python",
  "script": "...",
  "run_id": "pb_...",
  "default_timeout": 600.0,
  "concurrency_cap": 8
}
```

- 缺省 `protocol` 视为 `"hive-playbook/1"`（向后兼容）。
- 未知版本 → `fatal` + `error.kind="ProtocolVersionError"`，fail closed。
- `language` 仅用于诊断；不改变脚本契约。

### 15.2 演进规则

| 变更 | 兼容性 |
| --- | --- |
| 新增可选字段 | 向后兼容 |
| 新增消息类型 | 需要版本提升；旧 runner 返回 `protocol_error` |
| 改变既有字段语义 | 必须提升 major |
| 删除字段 | 必须提升 major |

### 15.3 HTTP 同构（第二个方向，未确认）

HTTP 传输只替换 L1/L2：

- `init`/`run` → `POST /v1/runs` + 事件流；
- `loaded`/`result`/`run_error` → SSE/NDJSON 事件；
- `query_rows`/`dispatch_one` → 回调 `POST /v1/callbacks/*`；
- 业务过程（L4）与不变量（I1–I15）不变；
- 新增：`heartbeat`、`cancel`、`lost_lease`（HTTP 特有）。

---

## 16 验收判据（模型级）

| # | 判据 | 对应不变量 |
| --- | --- | --- |
| V1 | 非 JSON 行 → `protocol_error`，不静默跳过 | I1 |
| V2 | 确定性探针：回复早于登记时旧实现必挂、新实现必过 | I2 |
| V3 | 每个 id 恰好一个应答；重复应答报错 | I3 |
| V4 | `loaded` 前发 `run` → `fatal` | I4 |
| V5 | 终态后无消息；无终态由静默守护兜底 | I5, I6 |
| V6 | 未知 method → `error`，不执行 | I7 |
| V7 | 取消后进程组被回收 | I8 |
| V8 | 子进程 env 不含 `HIVE_*`/密钥 | I9 |
| V9 | 模块级死循环在 120s 内被终止 | I10 |
| V10 | 静默 900s 被杀；任何行输出重置预算 | I11 |
| V11 | 重试只覆盖生命周期失败 | I12 |
| V12 | 永久失败只死信一次 | I13 |
| V13 | `playbook_runs` 恰好一行 | I14 |
| V14 | cap 抬升后恢复原值 | I15 |
| V15 | 超长行/大 stderr 被截断 | I16 |
| V16 | 无解释器 → `unsupported`、0 派发 | I17 |
| V17 | 同名多格式解析确定 | I18 |

**回归命令**：

```bash
cd go_hive/go-hive
go test ./internal/playbook -run 'TestPython|TestResolvePython|TestDefaultStall' -v -count=1
go test ./internal/colony -run 'TestRunPlaybook|TestPlaybook|TestPythonBridge|TestNotifyPlaybookComplete' -v -count=1
```

---

## 17 待拍板问题

1. **是否现在引入 `protocol` 版本字段**？建议是（additive，Python 可忽略）。
2. **是否允许模块级 `tracker_query`**？当前 Python 可行；Node 的 async 语义会让模块级 `await` 不可用。建议文档明确“模块级只允许 `lane()` 等同步原语”。
3. **`query_rows` 的同步/异步差异**：Node 必须 async；是否在 JS 契约里把它命名为 `tracker_query_async` 以显式区分？建议保留 `tracker_query` + 类型标注 `Promise`。
4. **是否支持 per-request 取消**？当前只有 run 级取消；HTTP 传输可能需要。建议 v1 不做。
5. **错误类型命名**：`PythonBridgeError` 是否泛化为 `BridgeError`？建议在抽 `Bridge` 接口时统一。
6. **是否把 `language` 写入 `playbook_runs`**？当前 schema 没有；建议只用于诊断，不改表。

---

## 18 代码锚点索引

| 主题 | 文件:行 |
| --- | --- |
| 桥消息类型 | `internal/playbook/python.go:239-265` |
| 启动/握手 | `internal/playbook/python.go:299-466` |
| 执行/终态 | `internal/playbook/python.go:471-557` |
| 请求分发 | `internal/playbook/python.go:801-855` |
| 静默守护 | `internal/playbook/python.go:915-984` |
| 子进程环境 | `internal/playbook/python.go:1040-1058` |
| 进程组 | `internal/playbook/python_process_unix.go`、`python_process_windows.go` |
| bootstrap 协议 | `internal/playbook/python_bootstrap.py:20-39` |
| RPC 先登记后发送 | `internal/playbook/python_bootstrap.py:311-347` |
| PlaybookRun | `internal/playbook/python_bootstrap.py:355-614` |
| converge | `internal/playbook/python_bootstrap.py:505-547` |
| main 握手 | `internal/playbook/python_bootstrap.py:638-757` |
| Go runner（native） | `internal/playbook/runner.go:167-655` |
| 工具入口 | `internal/colony/playbook_tools.go:193-354` |
| Python 运行路径 | `internal/colony/playbook_tools.go:378-557` |
| dispatch_one | `internal/colony/playbook_tools.go:799-833` |
| query_rows | `internal/colony/playbook_tools.go:839-867` |
| fast grace | `internal/playbook/grace.go:33` |
| 持久化 | `internal/colony/colony_db.go:19-138` |
| 完成通知 | `internal/colony/playbook_notify.go:32` |

---

**一句话**：stdio 传输的本体是“一个 Host、一个一次性 Runner、一个 Run、若干 Dispatch 与 Request/Response”；过程本体是“init → load → run → converge → dispatch/query 循环 → 终态 → close”。**Python 与 Node 共享这套本体，HTTP 只替换 L1/L2，不改变 L3/L4。**
