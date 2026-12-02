---
name: hive-orchestrator-node-types
description: v0.5 之后 Hive orchestrator 只剩一种有效节点类型 event_loop；另外五个名字都在 REMOVED_NODE_TYPES 里并直接抛错
type: environment
author: reflection
learned: 2026-11-27
confirmed: 2026-11-27
---

2026-11 核对 Python hive（`core/framework/orchestrator`）：

- 有效节点类型只有 `event_loop` 一种。
- 其余五个历史节点类型名都在 `REMOVED_NODE_TYPES` 里，指向 `event_loop` 并**直接抛错**，不是兼容别名。
- 因此任何"四类节点协议 / 多种节点类型"描述的文档或旧稿都是错的，必须更正后重写，不能只补一句注释。
