---
name: hive-sentinel-channels-and-auth
description: Hive Sentinel's actual channel set (telegram/slack/hive, no Feishu) — outbound send() contract, the three inbound listeners converging on on_inbound(), where the channel enum is hardcoded (two copies), and that an empty allowlist means no auth at all
type: environment
author: reflection
learned: 2026-11-27
confirmed: 2026-11-27
---

被问"Sentinel 支不支持某个 IM / 能不能根据消息回复"时的底稿（2026-11-27 实测，Python 侧）。

## 通道
- 只有三条：`telegram`、`slack`、`hive`（自有 Inbox，靠云 JWT 定身份，无独立 token）。定义在 `sentinel/notifier.py`。
- **飞书 / Lark 零代码**。全仓搜索的命中全是假阳性：`PersonaPillars.tsx` 里的 `Pillar`、svg 里的 base64 串（`lark` 四个字母都在 base64 字符集内）。下"零支持"结论前必须用词边界重筛一遍命中。
- 出站单一入口 `send(channel, target, text, thread_ref, meta) -> NotifierResult`，按 channel 分发；未知值返回 `ok=False, error="unknown channel 'xxx'"`，不会静默失败。`target` / `thread_ref` 形状各通道自定。

## 入站回环（"根据消息回复"）
- 三条 listener 各拉一条**出站长连接**（运行时在 localhost，只能出站），全部归一到一个 `on_inbound(channel, sender_id, text, thread_ref, source)` —— 这是干净的扩展点。
- 所以"加一个 IM"= 加一个传输适配器 + 在这条归一入口挂上，不需要动核心循环。

## 改动面：通道枚举有两处硬编码副本
同一行常量在 Python 基线里复制了两份：`agent_loop/internals/sentinel_tool.py` 的 `_VALID_CHANNELS` 与 `server/routes_sentinel.py` 的集合白名单。**报"硬编码点只有一处"之前必须把所有副本数完**（另见 `user-wants-verified-claims`）。
- 配置面：`NotificationConfig.channel` 不是 Literal 枚举；路由层健康检查只覆盖 telegram/slack 两项，`hive` 通道不在健康表里（小疏漏）。

## allowlist 默认为空 = 完全不设防
- `sentinel/store.py`：`field(default_factory=list)`，读取时 `raw.get("allowlist") or []` 兜底 → 没配过就是 `[]`。
- 工具层 `agent_loop/internals/sentinel_tool.py` 的 `_configure` 只做 `isinstance(allow, list)` 类型校验，空列表放行；SKILL.md 里"配 allowlist"是建议而非约束。
- 于是 `manager.py` 里 `if cfg.allowlist and ...` 的短路生效：**任何人往那个群/会话里回复都能驱动 colony**。这是默认值 + 鉴权写法的叠加口子，安全优先级高于加飞书。
