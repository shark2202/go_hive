
### 17.4 包的真实重心：一半代码在 queen 生命周期

十一个生产文件 7,213 行，`queen_lifecycle_tools.py` 一个文件就占 4,000 行（55%）。其余按用途切分：

| 文件 | 行数 | 职责 |
|---|---|---|
| `queen_lifecycle_tools.py` | 4,000 | queen 的 spawn / 状态 / 阶段门控等全部生命周期工具 |
| `tracker_tools.py` | 980 | 任务与 tracker 的读写工具 |
| `playbook_tools.py` | 931 | playbook 编排工具 |
| `tool_tiers.py` | 424 | eager / searchable 分层引擎，`search_tools` 的实现本体 |
| `harness_tools.py` | 374 | harness 装配与调用 |
| `worker_monitoring_tools.py` | 227 | worker 监控 |
| `browser_tools.py` | 122 | 浏览器工具封装 |
| `queen_mail_tools.py` | 93 | queen 间消息 |
| `queen_lifecycle/`（子包） | 62 | `context.py` 52 加 `__init__.py` 10 |

值得强调的分层事实仍然是：`ToolRegistry` 不在这个包里，而在 `loader/tool_registry.py`（见 §21）。`tools` 只负责「实现与元数据」，注册、准入、schema 生成都在 loader 侧。所以 `tools` 里没有任何一处做权限判断，所有门控逻辑都在 `tool_tiers.py` 与 `queen_lifecycle_tools.py` 的状态对象里。

### 17.5 分层引擎的三条语义契约

`tool_tiers.py` 的模块文档写得很清楚，它是从 queen 专用机制里抽出来的通用件，目的是让 **worker 也能跑同一套分层**：一小批 always-enabled 工具的全量 schema 随每次请求下发，其余工具只在 `<searchable_tools>` 清单里占一行，直到 agent 用 `search_tools` 显式加载。

`ToolTierState`（tool_tiers.py:114）是单池实现，字段直接对应语义：`pool`（可用全集）、`always_enabled_names`（常驻）、`gateable_names`（可被延后的名字集合）、`enabled_allowlist`（成员白名单，`None` 表示全允许）、`loaded_tool_names`（已晋升，保序）、`persist_path`（sidecar 文件）。

三条契约必须一起读，它们是这个模块的设计核心：

1. **空集即关闭**。`always_enabled_names` 为空时分层整体失效，全部工具 eager。这是 fail-open：启动时展开常驻集失败，也绝不会把工具藏起来。
2. **列表对象恒定**。`get_current_tools()` 在无变更时返回同一个 list 对象，保证发给 LLM 的工具 JSON 逐字节一致，提示词缓存不会因为重建列表而失效。`rebuild` 里的记忆化就是为了这个，代价是改池子后必须显式 `rebuild()`。
3. **晋升保序且持久化**。`loaded_tool_names` 保序并写 sidecar（`{"loaded_tools": [...]}`），会话恢复时按原序重建 eager schema，避免恢复后提示词缓存全冷。

`gateable_names` 的边界很重要：不在这个集合里的名字（合成工具、结构性框架工具）永远 eager 且永远允许，所以一份过期的保留集不可能把它们禁用。

### 17.6 search_tools 的检索与清单

`build_search_tools` 只需要一个五方法的 provider 协议：`get_searchable_tools`、`get_current_tools`、`unregistered_allowlisted_names`、`promote_searched_tools`、`tool_inventory`。`QueenPhaseState` 与 `ToolTierState` 都满足，所以 queen 与 worker 共用同一份 `search_tools` 实现。

检索规则有两条：查询以 `select:` 开头时按名字精确选取，逗号分隔；否则按非字母数字切词，在「名字加描述」里数命中词数打分。清单里只放一行的原因写在 `_first_line`（tool_tiers.py:45）：描述可能是多段，清单只要一句摘要，超过 160 字符截断加省略号。

`tool_inventory()` 返回四个桶（tool_tiers.py:211 到 214）：`loaded`、`searchable`、`disabled`、`unavailable`。后两个的区别是「被白名单挡住」与「在白名单里但没注册」，这个区分在排查「工具明明配了却调不到」时直接决定往哪边查。

`rebuild` 还带一条防御性告警（tool_tiers.py:170 附近）：白名单非空但 `gateable_names` 为空时打 warning，因为此时白名单无法生效，配置显然是错的。
