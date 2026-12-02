
### 16.4 重试配额的四条独立通道（逐常量核对）

`llm/litellm.py` 顶部的常量把「重试」拆成四种互不相同的失败语义，各自拥有独立计数器，互不占用配额：

| 失败语义 | 常量 | 取值 | 位置 |
|---|---|---|---|
| 限流（429） | `RATE_LIMIT_MAX_RETRIES` / `RATE_LIMIT_BACKOFF_BASE` / `RATE_LIMIT_MAX_DELAY` | 10 次 / 2s 起 / 封顶 120s | litellm.py:351-353 |
| 非流式空响应 | `EMPTY_RESPONSE_MAX_RETRIES` | 3 次 | litellm.py:361 |
| 流式空响应 | `EMPTY_STREAM_MAX_RETRIES` / `EMPTY_STREAM_RETRY_DELAY` | 3 次 / 每次间隔 1.0s | litellm.py:573-574 |
| 流中断（transient） | `STREAM_TRANSIENT_MAX_RETRIES` | 3 次 | litellm.py:590 |

退避按 2 的幂增长并封顶：2、4、8 一直到 120 秒。十次重试在理论上可覆盖约八分钟的服务端限流窗口，这正是「429 换 key」之外的第二道保险：换 key 是在密钥池内横向漂移，退避是在单个 key 上纵向等待，两者叠加使用。

两个容易漏读的阈值决定了「要不要等」：

- `_SHORT_RETRY_AFTER_THRESHOLD = 5.0`（litellm.py:1209）。服务端 `Retry-After` 不超过五秒时原地等待，超过五秒才认定这个 key 短期不可用并转去找下一个。它把「等一会儿」和「换一个」的分界量化成了五秒。
- `_BACKPRESSURE_RETRY_FLOOR = 1.0`（litellm.py:1204）。背压类重试的最小间隔，防止上游连续拒绝时被打成忙等。

### 16.5 厂商伪装与工具兼容的常量层

`CLAUDE_CODE_VERSION = "2.1.76"`（litellm.py:531）与 `_CLAUDE_CODE_BILLING_SALT`（litellm.py:533）说明存在一条专用通道：把请求伪装成官方 Claude Code 客户端，User-Agent 由版本号拼出，以复用本机订阅额度。这与 §21 `agent_loader` 复用 keychain 凭据是同一条链的两端。

OpenRouter 的工具调用是另一套补丁。`OPENROUTER_TOOL_COMPAT_ERROR_SNIPPETS`（litellm.py:575）匹配上游的工具格式报错，`OPENROUTER_TOOL_CALL_RE`（litellm.py:580）从正文里捞出被塞进来的工具调用，`OPENROUTER_TOOL_COMPAT_CACHE_TTL_SECONDS = 3600`（litellm.py:584）把「该模型需要兼容层」这个判断缓存一小时，避免每次请求都试错一遍。

`MAX_FAILED_REQUEST_DUMPS = 50`（litellm.py:658）是排障侧的上限：失败请求的完整载荷最多落五十份，超出后不再写盘，防止一次故障把磁盘写满。

三个 base URL 常量（`MINIMAX_API_BASE` 362、`OPENROUTER_API_BASE` 363、`KIMI_API_BASE` 527）表明 provider 层并非「一个 base 加参数」，而是按厂商硬编码入口。

### 16.6 降级路径的完整判定顺序

一次调用失败后的判定链如下。先看是否 429，是则按 `Retry-After` 与五秒阈值决定等待还是换 key；再看是否空响应或流中断，按对应的三次配额重试；`finish_reason=length` 不重试，直接把截断结果交回上层，由 `agent_loop` 决定是否续写。

这条链解释了配额为什么不对称：限流是外部可恢复的、值得等，所以给十次；空响应与流中断大概率是模型侧异常，多试无益，所以只给三次。
