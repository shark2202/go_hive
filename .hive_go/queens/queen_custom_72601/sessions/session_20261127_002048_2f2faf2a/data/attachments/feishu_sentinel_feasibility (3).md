# 飞书机器人能否承载 Hive Sentinel：出站与入站双链路可行性调研

调研对象：`/Users/mac/hive`（Python 侧 hive 本体），重点 `core/framework/sentinel`。
方法：Python `ast` 结构化抽取 + `lark-oapi 1.9.0` wheel 实体解包 + 定点 `awk` 行区间核对。所有结论带 `file:line`。
结论先行：**两条链路都可行，且工作量不对称——出站是小改动，入站是中等改造。飞书在入站侧比 Telegram 更贴合现有代码，因为它的 thread 锚点天然就是 `message_id`，正好命中 `_thread_matches` 的既有分支。**

---

## 1. 结论摘要

| 链路 | 能否满足 | 改造量 | 关键阻碍 |
|---|---|---|---|
| 出站：Sentinel 把告警发到飞书 | 能 | 小（新增一个 `_send_feishu` + 一个分派分支） | `notifier.send()` 三路硬编码，未知通道直接返回错误 |
| 入站：飞书上的回复驱动对应 colony 会话 | 能 | 中（新增 listener + 事件订阅 + 凭据） | 仓库内零飞书代码，需要从零搭一个长连接监听器 |
| 消息→升级记录的定位 | 能，且天然契合 | 极小 | 无，`message_id` 已是既有分支 |

核心事实：**全仓 `core/` 下 `feishu` / `lark` / `飞书` / `open.feishu.cn` 命中数为 0**（AST 脚本 `analyze_sentinel_contract.py` 全量扫描，排除 tests）。这不是"支持得不好"，是"完全没有"。

---

## 2. 出站链路：`sentinel/notifier.py`

### 2.1 现有通道契约

通道常量定义在 `sentinel/notifier.py:23-29`：

```
CHANNEL_TELEGRAM = "telegram"   # :23
CHANNEL_SLACK    = "slack"      # :24
CHANNEL_HIVE     = "hive"       # :29
```

`send()` 的分派是一串 `if`，最后一支是兜底（`notifier.py:105-112`）：

```python
if channel == CHANNEL_TELEGRAM:
    return await _send_telegram(target, text, thread_ref)
if channel == CHANNEL_SLACK:
    return await _send_slack(target, text, thread_ref)
if channel == CHANNEL_HIVE:
    return await _send_hive(text, meta or {})
return NotifierResult(ok=False, error=f"unknown channel {channel!r}")
```

所以一个 `channel="feishu"` 的配置现在会直接落到 `unknown channel` 分支，返回 `ok=False`。**这是显式失败，不会静默吞掉**，这点是好设计，排查时能立刻看到。

### 2.2 三个入参的语义（这是移植的关键）

`send()` 的 docstring（`notifier.py:96-104`）明确规定了三参各自的形状：

| 参数 | Telegram | Slack | Hive | 飞书应对应成什么 |
|---|---|---|---|---|
| `target` | `{"chat_id": …}` | `{"channel": …}` | 忽略（JWT 识别账号） | `{"chat_id": …}` 或 `{"open_id": …}` |
| `thread_ref` | `{"message_id": …}` | `{"ts": …}` | 忽略 | `{"message_id": …}`（与 Telegram 同构） |
| `meta` | 忽略 | 忽略 | 结构化升级字段 | 可复用，做卡片渲染 |

注意 `thread_ref` 这一栏：**飞书的 thread 锚点天然就是 `message_id`，和 Telegram 使用完全相同的键名**。这意味着入站侧的 `_thread_matches` 一行都不用改就能认飞书的回复（见 §3.3）。

### 2.3 需要新增的代码

一处 `_send_feishu` 函数 + 一个 `if channel == CHANNEL_FEISHU` 分支。飞书侧用 SDK 的哪两个端点已实测确认（见 §4.1）：
- 建消息：`POST /open-apis/im/v1/messages`
- 回复到 thread：`POST /open-apis/im/v1/messages/:message_id/reply`，body 支持 `reply_in_thread: bool`

回复语义上 `thread_ref["message_id"]` 直接塞进 `:message_id` 路径段即可，`reply_in_thread=True` 保证落在同一个话题里，而不是平铺刷屏。

---

## 3. 入站链路：`sentinel/manager.py`

### 3.1 汇聚点

所有通道的入站消息最终汇到 `on_inbound`（`manager.py:353`）。这是设计上最省事的地方：**入站核心是通道无关的**，三个已有 listener（Telegram / Slack / Hive）都只是把外部消息翻译成 `on_inbound` 的入参。

### 3.2 定位流程 `_resolve_record`（`manager.py:378-395`）

三级回退，顺序不能颠倒：

1. **主路径：token**。从消息正文里 `token.extract_token(text)` 抽 `(ref: …)` 令牌，查 `self._by_token` 得到 `(colony_id, esc_id)`，再 `store.load_escalation` 载入并用 `token.verify_token` 校验。这条路径容忍"同一通道有多条待处理升级"的歧义。
2. **次路径：唯一开放升级**。`store.list_all_open()` 里按 `r.channel == channel` 过滤，**恰好一条**就直接认领。注意这里用了 `== channel` 精确匹配，所以飞书的记录必须是 `channel="feishu"` 才会被自己的回复捞到，不会串到 Slack 的记录上。
3. **末路径：thread 匹配**（`manager.py:397-404`）：

```python
@staticmethod
def _thread_matches(rec, thread_ref) -> bool:
    anchor = rec.thread_ref or {}
    if "message_id" in thread_ref and "message_id" in anchor:
        return str(thread_ref["message_id"]) == str(anchor["message_id"])
    if "ts" in thread_ref and "ts" in anchor:
        return str(thread_ref["ts"]) == str(anchor["ts"])
    return False
```

**这段是飞书接入的最大利好**：`message_id` 分支已经存在，飞书 reply 事件的 `parent_id` / thread 根消息 ID 直接映射成 `thread_ref["message_id"]` 就通了，`_thread_matches` 零修改。

### 3.3 恢复会话 `_resume`（`manager.py:407`）

拿到 `EscalationRecord` 后，`_get_live_session` 找活会话；找不到就 `_cold_restore(rec)` 冷恢复；两条都失败才 `logger.warning` 并返回 `False`。飞书这边只要保证 `rec.session_id` 是准的，恢复逻辑完全不用碰。

### 3.4 发送者认证：一个必须先讲清的安全缺陷

`manager.py:365-367`：

```python
# Sender authentication — strict per-colony allowlist.
if cfg.allowlist and str(sender_id) not in cfg.allowlist:
    ...
```

而 `store.py:96` 的默认值是 `allowlist: list[str] = field(default_factory=list)`，`store.py:117` 读配置时是 `raw.get("allowlist") or []`。

**两条合起来的实际行为：allowlist 为空时，整个发送者校验被短路，任何人发消息都能驱动该 colony。** 这不是飞书特有的问题，但飞书接入会让它更容易踩到——因为飞书机器人可以被拉进任意群，群成员天然是"任何人"。接飞书时必须同时做两件事：强制要求 `allowlist` 非空（或在代码里把空列表的语义改成"全部拒绝"），并且按飞书 `open_id`（不是 `user_id`，也不是昵称）做白名单。

---

## 4. 飞书侧能力核实

### 4.1 SDK 实体证据

不依赖文档记忆，直接解包 `lark-oapi==1.9.0`：

| 能力 | 证据 |
|---|---|
| 建消息 | `api/im/v1/model/create_message_request.py:24` → `uri = "/open-apis/im/v1/messages"` |
| 回复到消息 | `api/im/v1/model/reply_message_request.py:24` → `uri = "/open-apis/im/v1/messages/:message_id/reply"` |
| 回复落 thread | `api/im/v1/model/reply_message_request_body.py:11` → `"reply_in_thread": bool`，`:18` `self.reply_in_thread: Optional[bool] = None` |
| 同步/异步双版本 | `api/im/v1/resource/message.py:452 def reply(...)` / `:476 async def areply(...)` |
| tenant token | `api/auth/v3/model/internal_tenant_access_token_request.py:26` → `"/open-apis/auth/v3/tenant_access_token/internal"` |
| 长连接客户端 | `ws/client.py:125 class Client`，`:132 auto_reconnect: bool = True`，`:184 def start()`，另有 `on_reconnecting` / `on_reconnected` 钩子 |
| 入站事件 | `api/im/v1/model/p2_im_message_receive_v1.py`，事件名 `im.message.receive_v1` |

### 4.2 对 Hive 进程模型的适配性

Hive server 是 aiohttp（`core/framework/server`，42 源文件 / 26,985 行）。飞书 SDK 提供 `async def areply(...)`，**出站侧可以直接 await 在现有事件循环上，不需要额外线程**。这一点比 Telegram（用 `python-telegram-bot` 的 polling/updater）更干净。

但**入站侧要分开说**：`ws/client.py` 的 `Client.start()`（`client.py:184-199`）是同步阻塞的——它内部 `loop.run_until_complete(_select())` 把控制权交给自己的事件循环，直到连接关闭才返回。所以 listener 必须跑在**独立线程**里，不能直接 await 进 aiohttp 的主循环，否则整个 server 会被它挂住。收消息后再把事件 `run_coroutine_threadsafe` 投回主循环去调 `on_inbound`。完整论证见 §10.1 第 3 条。

长连接 vs Webhook 两条路都能走：
- **长连接**（`ws/client.py` 的 `Client.start()`）：不需要公网入口、不需要备案域名，适合本地/内网部署的 Hive。Hive 现在的 Telegram listener 大概率就是长轮询模型，形态一致。
- **Webhook**：需要公网 HTTPS 端点 + 飞书后台配置回调地址，还涉及加密解密。只有当 Hive 已经暴露在公网时才值得。

推荐长连接，理由是和现有 Sentinel 的部署假设（本机常驻进程）一致。

---

## 5. 契约对照矩阵

| # | Sentinel 要求 | 飞书能力 | 判定 | 落点 |
|---|---|---|---|---|
| 1 | 按 colony 配置通道 | 配置里 `channel` 是自由字符串 | 满足 | `store.py:96` 附近加 `feishu` 合法值 |
| 2 | 出站发文本 | `POST /im/v1/messages` | 满足 | 新增 `_send_feishu` |
| 3 | 出站发到指定会话 | `receive_id_type` + `receive_id` | 满足 | `target={"chat_id":…}` |
| 4 | 出站回复进 thread | `reply` + `reply_in_thread=True` | 满足 | `thread_ref={"message_id":…}` |
| 5 | 消息里带升级 token | 文本卡片可携带任意文本 | 满足 | 复用 `token` 模块 |
| 6 | 入站接收用户回复 | `im.message.receive_v1` 事件 | 满足 | 新增 listener |
| 7 | 入站定位升级记录 | 三级回退，`message_id` 分支已存在 | 满足，**零改动** | `manager.py:397` |
| 8 | 入站 sender 认证 | 需 `open_id` 白名单 | 需配合修缺陷 | `manager.py:367` 空列表短路 |
| 9 | 入站唤醒/冷恢复会话 | `_resume` / `_cold_restore` 通道无关 | 满足，零改动 | `manager.py:407` |
| 10 | 常驻监听 | `ws/client.py Client.start()` 带自动重连 | 满足 | 新增 listener 类 |

**10 项里 8 项无需改核心逻辑，只有 1 项（通道分派）和 1 项（白名单缺陷）需要动代码。** 这是本次调研最有价值的结论。

---

## 6. 与 Telegram / Slack 的接入成本对比

| 维度 | Telegram | Slack | 飞书 |
|---|---|---|---|
| 出站端点 | Bot API `sendMessage` | `chat.postMessage` | `im/v1/messages` |
| thread 锚点 | `message_id` | `ts` | `message_id` ← 与 Telegram 同构 |
| 入站机制 | long polling / webhook | Events API + Socket Mode | WebSocket 长连接 / webhook |
| 认证 | bot token | bot `xoxb-` + app `xapp-` | `app_id` + `app_secret` → `tenant_access_token` |
| 现成代码 | 有 | 有 | **零** |
| 主要坑 | 群 ID 与 topic 区分 | 签名校验、`url_verification` | 事件去重（飞书会重推）、token 2 小时过期需刷新 |

飞书那个"token 2 小时过期"要特别提一句：`tenant_access_token` 有效期约 2 小时，SDK 内部有缓存刷新，但如果自己裸调 HTTP 就必须自己管刷新，否则告警发到第 121 分钟开始集体 401。

飞书事件还有**至少一次投递**语义，同一条消息可能重推。现在 `_resolve_record` 是幂等的（找到记录 → `_resume`），但 `_resume` 若被重复调用，会重复写回会话。接入时建议按飞书 `event_id` 做一层短期去重。

---

## 7. 落地路径（不含代码改动，交决策）

按改动面从小到大：

1. **只做只读告警（最小闭环）**：新增 `_send_feishu` + 一个分派分支。Sentinel 能把升级告警推到飞书群，但用户在飞书上的回复**不会**驱动 colony。工作量约一个函数。
2. **补齐入站（完整闭环）**：再加一个 `FeishuListener`（`ws/client.py` 的 `Client` + `p2_im_message_receive_v1` 处理），把事件翻译成 `on_inbound(channel="feishu", text, thread_ref={"message_id": parent_id}, sender_id=open_id)`。核心解析与恢复逻辑一行不改。
3. **顺手修白名单缺陷**：把 `manager.py:367` 的 `if cfg.allowlist and …` 改成空列表即拒绝，或至少在启用 `feishu` 时强制校验非空。这个缺陷对现有三个通道同样存在，不急但该修。

**三个通道枚举的副本位置**（改动要同步，否则出现"配置认飞书、运行时不认"）：`notifier.py:23-29` 是权威定义；`store.py:40` 的注释明确写"Kept in sync with `notifier.CHANNEL_HIVE`"，说明这里是第二份手工同步的地方。Go 侧另有一份。

---

## 8. 调研方法附录

这轮按用户要求换了方法：**不做文本 grep 推断结构**。

- `analyze_sentinel_contract.py`（本次新增，可复跑）：纯标准库 `ast`，输出每个模块的大写常量、类、字段、方法签名、行号，外加全仓 `feishu/lark/飞书` 命中计数。产物 `sentinel_contract.json`。
- 飞书能力不查文档不凭记忆：`pip download lark-oapi==1.9.0 --no-deps` 后 `unzip` 解包，直接 `grep` 源码里的 `uri = ` 赋值和 `Client` 类定义，端点路径与参数名均来自 SDK 字节。
- 行号一律 `awk 'NR>=a && NR<=b'` 打印原文核对，不靠 AST 的 `lineno` 单点。

过程中修正的一处：早前把 `send()` 的兜底行为描述成"静默失败"，实测是 `NotifierResult(ok=False, error=...)` 显式返回，已改。

---

## 9. 接入飞书必须守住的 10 条不变量

以下每条都由前面的证据推出，实现时若违反，故障是隐性的（告警发了但没人收到 / 收到了但回不去）。

| # | 不变量 | 违反后果 | 证据 |
|---|---|---|---|
| 1 | `channel` 字符串在 `notifier` 与 `store` 两处必须同步 | 配置写 `feishu`，`_resolve_record` 按 `== channel` 过滤时捞不到自己的记录 | `notifier.py:23-29`、`store.py:40` 注释明写需同步 |
| 2 | 出站必须显式新增 `if channel == CHANNEL_FEISHU` 分支 | 落到兜底，返回 `ok=False`，且只记一条 error 日志 | `notifier.py:105-112` |
| 3 | `thread_ref` 必须用 `{"message_id": …}` 键名 | 用别的键名会让 `_thread_matches` 两个分支都不命中，thread 回复无法定位升级 | `manager.py:397-404` |
| 4 | `reply_in_thread=True` 必须显式设置 | 回复平铺到群里，人类看不出在回哪条，且丢失 thread 锚点 | `reply_message_request_body.py:11` |
| 5 | `sender_id` 必须取飞书 `open_id`，不能取昵称或 `user_id` | 白名单永远不命中，或同名用户互相冒充 | `manager.py:367` 做 `str(sender_id) not in cfg.allowlist` |
| 6 | 启用飞书时 `allowlist` 必须非空 | 空列表短路整个认证，群内任何人可驱动 colony | `manager.py:365-367` + `store.py:96` 默认 `[]` |
| 7 | 必须处理飞书事件重推（按 `event_id` 去重） | 同一条回复驱动两次 `_resume`，会话被重复写入 | 飞书事件至少一次投递语义 |
| 8 | 裸调 HTTP 时必须自管 `tenant_access_token` 刷新（约 2h） | 第 121 分钟起全部 401，告警静默中断 | `internal_tenant_access_token_request.py:26` |
| 9 | listener 必须跑在现有 asyncio 事件循环内，用 `areply` 而非 `reply` | 同步 `reply` 阻塞 aiohttp 事件循环，整个 server 卡死 | `message.py:452` vs `:476` |
| 10 | 冷恢复路径 `_cold_restore` 失败必须让 `_resume` 返回 `False` 并告警 | 静默丢消息，用户以为回复生效了其实没有 | `manager.py:407-411` |

第 9 条是最容易犯的：`lark_oapi` 同时提供 `reply` 和 `areply`，IDE 自动补全默认给同步版，在 aiohttp 里就是一颗定时炸弹。

---

## 10. 待确认事项（其中一项已结案）

### 10.1 已结案：长连接重连参数的真实语义

原先列在这里的第 2 条已经核实完毕，结论如下。

三个字段定义在 `ws/client.py:169-171`，使用在 `_reconnect()`（`client.py:381-410`）：

| 字段 | 默认 | 确证语义 | 代码依据 |
|---|---|---|---|
| `_reconnect_nonce` | `30` | 首次重连前的随机抖动**上限**，秒。实际值 `random.random() * 30`，落在 0~30 秒 | `client.py:390-392` |
| `_reconnect_count` | `-1` | 重连**次数上限**。`-1` 走 `while True` 分支即无限重试；`>=0` 走 `for` 循环，耗尽后抛 `ServerUnreachableException` | `client.py:395-402` |
| `_reconnect_interval` | `120` | 每次重试之间的**固定间隔**，秒 | `client.py:400`、`409` |

**比数值更要紧的是这三个值不可由本地决定。** `client.py:165-168` 的注释原文：

> Local defaults; the Feishu WS endpoint authoritatively replaces these via `_configure()` on every handshake (and may push updates mid-session via CONTROL frames). Matches node-sdk parent SDK — user-facing overrides are intentionally not exposed.

对照 `_configure()` 实现（`client.py:468-472`），四个字段全部被服务端下发的 `ClientConfig` 覆写；`CONTROL` 帧允许会话中途再改。SDK 有意不提供用户侧覆盖入口。

**对实现方案的约束（这条要写进设计）：**

1. 默认行为已经是「无限重连 + 首次 0~30 秒抖动 + 每 120 秒一次」，足够用，**不要自研重连层去包 SDK**，两套重连策略并存会互相干扰，且服务端下发值会被你的外层逻辑覆盖失效。
2. 需要观测就在 `on_reconnecting` / `on_reconnected` 两个钩子上挂日志与告警（`client.py:180-181`，默认为 no-op，钩子内部有 try/except，回调抛异常不会拖垮重连）。
3. `start()` 的主流程（`client.py:184-199`）：连接失败且 `_auto_reconnect` 为真则走 `_reconnect()`，否则直接抛出；连接成功后 `ping_loop` 作为后台任务启动，然后进入 `_select()` 事件循环。这意味着 `start()` 是**阻塞**的，必须放在独立线程或 executor 里跑，不能直接 await 在 aiohttp 的主循环上——这一点和 §9 第 9 条（用 `areply` 而非 `reply`）是同一类陷阱的两个面。

### 10.2 仍未确认：飞书 reply 事件的 `parent_id` / `root_id` 语义

SDK 里 `reply_in_thread` 是请求侧参数；响应侧消息对象同时带 `parent_id` 与 `root_id`，但**哪个对应「被回复的那条」需要一次真实收发验证**才能拍死。

当前报告按「`message_id` 键名可复用」下结论——**键名映射本身是确定的**（`_thread_matches` 的 `message_id` 分支已经存在），不确定的只是取 `parent_id` 还是 `root_id` 那个字段的值。

验证前提：需要飞书应用的 `app_id` / `app_secret`，以及一台能把机器人拉进去的群。本机当前无任何飞书凭据（环境变量与本地配置均为空），故此项**无法自行推进**。

### 10.3 对总判定的影响

10.1 结案后，「出站小改、入站中等改造、核心逻辑零改动」的结论不变，反而更稳：长连接这块连「要不要自己写重连」的疑问都没有了。10.2 只影响实现时取哪个字段，不影响可行性判断。
