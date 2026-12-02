
### 18.4 节点类型已经收敛为一类（更正前一稿）

前一稿写「四类节点协议」，实测结论与此不同，这里更正：`orchestrator.py` 的 `VALID_NODE_TYPES`（orchestrator.py:695）只有一个成员，`event_loop`。

```
VALID_NODE_TYPES = {"event_loop"}
```

五种旧类型被显式登记在 `REMOVED_NODE_TYPES`（orchestrator.py:699），且每一种都映射到 `event_loop`，注释写明是 v0.5 的移除：

| 已移除类型 | 迁移目标 |
|---|---|
| `function` | `event_loop` |
| `llm_tool_use` | `event_loop` |
| `llm_generate` | `event_loop` |
| `router` | `event_loop`（注释：未被使用的理论基础设施） |
| `human_input` | `event_loop`（改用 queen 交互或升级机制） |

失败路径分两级，且都抛 `RuntimeError` 而不是警告：旧类型在 `_get_node_implementation`（orchestrator.py:707）里先被 `REMOVED_NODE_TYPES` 拦下并附迁移指引（orchestrator.py:720 到 724，错误信息里带 issue 链接），未知类型才落到「Must be one of」那条（orchestrator.py:729 到 733）。

这对读代码的直接影响是：图的能力不再来自「节点类型多」，而来自 `event_loop` 节点内部的 `AgentLoop` 与 `LoopConfig`。`_get_node_implementation` 在 735 行之后按需构造 `AgentLoop`，并用 `_storage_path` 拼出 `FileConversationStore`（`conversations` 子目录）。所以理解 orchestrator 的关键不在节点协议表，而在「一套 event_loop 节点 + 边条件 + 数据缓冲」这三件套。

### 18.5 五类边条件与判定顺序

`EdgeCondition`（edge.py:40）是 `StrEnum`，五个成员：`ALWAYS`、`ON_SUCCESS`、`ON_FAILURE`、`CONDITIONAL`、`LLM_DECIDE`。判定逻辑集中在 `EdgeSpec`（edge.py:50）里，按固定顺序短路（edge.py:133 到 145）：

1. `ALWAYS` 直接通过，不看上游结果。
2. `ON_SUCCESS` 只看上游是否成功。
3. `ON_FAILURE` 只看上游是否失败。
4. `CONDITIONAL` 走表达式判定（配合 `safe_eval.py` 的 361 行沙箱求值）。
5. `LLM_DECIDE` 交给模型决定，是唯一会额外产生一次 LLM 调用的边。

`GraphSpec`（edge.py:304）在 429 行还会对出边做一致性检查，把 `ON_SUCCESS` 边单独挑出来核对，防止一个节点只有成功出口而失败时无处可去。

### 18.6 文件构成与职责边界

十三个生产文件 5,751 行，主体是 `orchestrator.py` 1,740 行，其余按职责切得很干净：

| 文件 | 行数 | 职责 |
|---|---|---|
| `orchestrator.py` | 1,740 | 图执行主循环、节点注册表、类型校验 |
| `node_worker.py` | 812 | 节点级 worker，`is_event_loop` 分流（140、576 行） |
| `node.py` | 675 | 节点协议与实现 |
| `edge.py` | 564 | 边条件、`EdgeSpec`、`GraphSpec` 校验 |
| `prompting.py` | 473 | 按节点类型拼提示词，`event_loop` 特判在 322 行 |
| `safe_eval.py` | 361 | 条件表达式的沙箱求值 |
| `context.py` | 350 | 执行上下文传递 |
| `validator.py` | 243 | 图结构与语义校验 |
| `conversation_judge.py` | 201 | 会话判定 |
| `goal.py` | 189 | 目标定义 |
| `checkpoint_config.py` | 81 | 检查点配置 |

注意 `orchestrator` 是全仓少数零测试文件的包之一（见 0.4），而它恰好承载图执行的并发与重试，所以上面这三个小节其实可以直接当补测试清单用：节点类型迁移、五类边的短路顺序、成功边缺失的一致性检查。
