# ADR-0003 状态在磁盘：每 part 一文件 + 原子写游标

- 状态：Accepted
- 日期：2026-12-18

## Context

Agent 回合可能持续数分钟，期间模型调用、工具执行、压缩都会改变对话。进程随时可能被杀
（用户 Ctrl-C、升级、OOM）。若只把状态留在内存，重启就得从头再来；若把整个会话写进单个
JSON，那么每次追加消息都要重写全文件，且半写会毁掉整段历史。

## Decision

对话按消息拆分为独立 part 文件（`%010d.json`），每条消息只追加自己那个文件；
游标（迭代计数、doom-loop 指纹窗口、停顿相似度窗口、pending input）写 `cursor.json`。
所有写入走 `atomicfs`（同目录临时文件 → fsync → rename），因此单文件要么是旧版本、
要么是新版本，不存在半写。

游标在 `ExecuteTurn` 的 `defer` 中写入，覆盖**每一条返回路径**：正常回答、错误、park、取消。

## Consequences

收益：重启后能精确恢复到中断的那一轮，包括死循环指纹与停顿窗口这类「不该重置」的状态；
历史损坏时只丢单个 part，不会丢整段对话。

代价：大量小文件（一次长会话可达上千个 part），目录遍历与冷加载需要索引配合；
跨文件的一致性（part 与 cursor）不是原子的，读取侧必须容忍「cursor 指向的 part 还没写完」。

## Evidence

- `internal/agentloop/store.go`（`FileConversationStore`、`MutateCursor`）
- `internal/agentloop/loop.go`（`ExecuteTurn` 的 deferred `PersistCursorStateFor`）
- `internal/atomicfs/`
