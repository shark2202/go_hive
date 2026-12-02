
### 22.4 三个存储后端与三个构建器

`credentials/store.py` 里 `CredentialStore`（store.py:35）有三十多个方法，但结构是「一个门面加三个构建器」：

| 工厂方法 | 位置 | 后端 |
|---|---|---|
| `with_encrypted_storage` | store.py:662 | 加密文件，Fernet 对称加密 |
| `with_env_storage` | store.py:688 | 环境变量 |
| `with_aden_sync` / `enable_aden_sync` | store.py:712 / 827 | 远端同步层 |

需要看清的一点：`aden` 是同步层而不是存储层。`_build_aden_backend`（store.py:780）负责把它接到本地后端之上，本地仍是权威副本，Aden 只负责跨机器对齐。所以「Aden 挂了」应当降级为「只有本机能用」，而不是「没有凭据」。

`with_env_storage` 的存在意味着生产环境可以完全不走文件：密钥由部署注入，Store 退化成读环境变量的薄包装。这让同一套调用代码能同时覆盖本机开发与容器部署。

### 22.5 读路径与缓存的四段式

读取序列固定为「查缓存、判断是否该刷新、刷新、回写缓存」四段：

- 入口三粒度：`get_credential`（store.py:175）、`get_key`（store.py:219）、`get`（store.py:242）。
- 缓存层：`_get_from_cache`（store.py:594）与 `clear_cache`（store.py:616）。缓存里存的是已解密的 `CredentialObject`，因此 `clear_cache` 同时承担「刷新后失效」与「切换身份后清空」两个职责。
- 判定：`_should_refresh`（store.py:518）决定是否进入刷新窗口。
- 执行：`_refresh_credential`（store.py:532）内部做刷新，`refresh_credential`（store.py:573）是公开入口，返回刷新后的对象或 `None`。

注意 `refresh_credential` 返回 `None` 而不是抛异常，这意味着调用方必须判空。漏判的表现是「拿到了空 key 继续拼请求」，最终在远端表现为 401，而不是在本地表现为刷新失败。这是排查凭据问题时最容易走错的一步。

### 22.6 模板展开层：密钥不进提示词

`resolve`（store.py:268）、`resolve_headers`（store.py:284）、`resolve_params`（store.py:302）、`resolve_for_usage`（store.py:314）是四个展开入口：

- `resolve` 处理单个模板字符串。
- `resolve_headers` 与 `resolve_params` 分别面向 HTTP 头与请求参数，逐值替换。
- `resolve_for_usage` 按「用途」取凭据，适合一个 provider 有多种用途（例如读与写用不同 scope）的场景。

这一层的设计意图是：工具与 MCP 配置里只写占位符，真实密钥在调用前一刻才被替换进来，因此密钥永远不进入提示词、不进入工具 schema、不进入任何会被模型看到的地方。这也是 §21 准入闸门能够只凭「工具到提供方的映射」判断可见性的前提。

### 22.7 provider 抽象与两套具体实现

`provider.py` 的 `CredentialProvider`（provider.py:23）是 ABC，抽象成员覆盖完整生命周期：`provider_id`、`supported_types`、`refresh`、`validate`、`should_refresh`、`revoke`、`can_handle`。其中 `revoke` 是可选能力，注释写明「optional」，因此对不支持撤销的凭据，删除只能靠本地移除。

两个内置实现分工明确：`StaticProvider`（provider.py:166）是不可刷新的静态密钥，`BearerTokenProvider`（provider.py:221）按 token 过期刷新。自定义提供方只需实现这几个方法即可接入，类文档里给了一个完整示例。

OAuth2 家族在 `oauth2/` 子包：`base_provider.py` 479 行是通用授权码流程，`lifecycle.py` 361 行管 token 生命周期（何时刷新、如何重试），`provider.py` 213 行是适配器，另有 `zoho_provider.py` 196 与 `hubspot_provider.py` 112 两个厂商特例。`aden/` 子包下 `client.py` 431、`provider.py` 454、`storage.py` 449 构成远端同步的完整一套。

分层结论可以直接当排障顺序用：`store` 管「存哪、怎么取」，`provider` 管「怎么续期」，`oauth2` 与 `aden` 是两套具体的续期与同步实现。凭据读不到时按这三层逐段缩小，而不是从头猜。
