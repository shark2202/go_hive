
### 21.4 准入闸门：凭据决定工具可见性

`loader/tool_registry.py` 有 1,837 行，`ToolRegistry` 定义在 93 行，`CONTEXT_PARAMS` 在 125 行。MCP 工具并非「加载了就全部可见」，中间有一道 `_build_mcp_admission_gate`（tool_registry.py:1303）。

它返回三元组 `(admit, library_admit, tool_provider_map)`：第一个判定「这个工具此刻是否可见」，第二个判定「是否来自技能库」，第三个记录工具到凭据提供方的映射。闸门的输入是凭据快照，824 行在整批加载前算一次，1285 行给出 `(工具到提供方映射, 在线提供方集合)`。

关键在使用方式：955 到 960 行整批 `load_registry_servers` 只算一次快照，227 行的注释明确说明这是为了避免闸门在中途反复重算。代价是同一批里新增的工具不会立刻被刚加载的凭据放行，需要下一轮重同步。这是快照一致性的取舍，不是缺陷。

### 21.5 凭据文件变化后的重同步

`resync_mcp_servers_if_needed`（tool_registry.py:1527）比较当前凭据目录与首次加载时的快照，发现新文件就断开全部 MCP 客户端并重新加载，让新的子进程读到新凭据。

`force=True`（tool_registry.py:1536）跳过 diff 直接重建，理由写在注释里：重新授权同一个 provider 会原地覆盖同一个凭据文件而不改变 mtime，靠 mtime 或目录差集都发现不了，所以凭据保存处理器必须带 force 调用它。

这也是 `loader` 与 `credentials` 的耦合点。credentials 只负责写文件，loader 靠显式 force 或目录快照感知变化，两者之间没有事件通知。任何「授权成功但工具仍然看不到、重启才好」的现象，根因就在这个缺口。
