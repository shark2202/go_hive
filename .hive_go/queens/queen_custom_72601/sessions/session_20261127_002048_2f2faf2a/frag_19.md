
### 19.4 包的真实构成：提示词占四成

十九个生产文件合计 6,993 行，其中 `prompts/` 十五个文件合计 2,944 行，占 42%。也就是说 `agents` 首先是提示词资产库，其次才是运行时。真正的运行时逻辑只有四块：

| 文件 | 行数 | 角色 |
|---|---|---|
| `queen/reflection_agent.py` | 1,035 | 反思循环，单锁串行 |
| `queen/nodes/__init__.py` | 793 | 提示词节点装配 |
| `main_agent.py` | 752 | 主子代理 |
| `queen/soul_reflection.py` | 683 | 对 soul 的修改提案 |

其余是外围件：`queen/reflection_nodes.py` 457、`queen/subagent_tools.py` 450、`queen/queen_orchestrator.py` 423（另有一个 208 行入口）、`queen/prompt_builder.py` 345、`queen/dream_collector.py` 274、`queen/recall_selector.py` 273、`queen/event_hooks.py` 166、`queen/dream_agent.py` 120、`queen/start_prompt.py` 120、`cloud_coding_agent.py` 96、`default_coding_agent.py` 75、`without_agent_framework.py` 12。

### 19.5 反思循环的三个边界

`queen/reflection_agent.py` 的 1,035 行是 `agents` 里唯一带并发约束的模块，它守三条边界。

第一，单锁串行。同一时刻只允许一次反思在跑，第二次触发排队而不是并发。反思要读写 soul 文件，并发会互相覆盖版本，回滚点也会错乱。

第二，失败落盘。异常不向上抛，而是写 `.reflection_error.txt`。反思是旁路行为，它的失败不能打断主会话。

第三，触发订阅制。`queen/event_hooks.py` 的 166 行把「何时该反思」从反思逻辑里拆出来，订阅事件而不是轮询。这样加入新的触发条件不需要改反思主循环。

### 19.6 召回选择器的降级路径

`queen/recall_selector.py` 的 273 行是记忆召回的打分器，设计成在没有模型参与时也能工作：按关键词与时间衰减打分，模型可用时才做语义重排。

这一点解释了 §13 `storage/session_summary.py` 的惰性重建为什么安全。即使摘要缺失或过期，召回侧仍有兜底打分层，不会直接空手返回，所以「读侧兜底、写侧不主动」是完整设计而不是缺陷。

需要区分两个易混文件：`queen/soul_reflection.py` 683 行产出的是对 soul 的修改提案，`soul.py` 326 行定义的是 soul 的版本化模型与回滚机制。前者是流程，后者是数据结构。
