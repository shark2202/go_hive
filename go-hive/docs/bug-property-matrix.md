# 历史 bug → 属性测试映射表

> 目的：**每一类历史缺陷都必须有一条「随机输入也成立」的性质测试**，而不只是一个固定的
> 回归用例。固定用例只证明"这个输入被修了"，属性测试证明"这一类输入都不会再犯"。
>
> 引擎：`internal/proptest`（零依赖、确定性种子、对抗性生成器、自动收缩）。
> 本文是缺陷与属性测试之间的唯一对照表；修新 bug 时**先在这里登记，再补属性**。

## 怎么用

| 场景 | 命令 |
|------|------|
| 日常回归 | `go test ./...`（每条属性默认跑 100 个生成输入，已进 `make ci-mirror`） |
| 深挖（发布前 / 夜间） | `make proptest`（每条属性 2000 个输入） |
| 单条属性加大样本 | `HIVE_PROPTEST_ITERS=10000 go test ./internal/server -run TestPropertyDotSegment` |
| 复现一次失败 | 报告里给出 `reproduce: HIVE_PROPTEST_SEED=<n>`，`HIVE_PROPTEST_SEED=<n> go test <包> -run <测试名>` 即在第 0 次迭代复现 |

失败报告会**自动收缩到最小反例**（例如 `..`、`%2E%2E`、第 5 个字节），并打印每个生成值，
所以修复时不需要在几百个随机字符里找原因。

写一条属性测试的最小形态（属性体内用 `g.Fatalf` / `g.Errorf` 报告违规，不要用 `t.Fatalf`）：

```go
// Parity-exempt: 属性测试，由历史缺陷 <编号>（<一句话>）推导——<不变量>。
func TestPropertyXxx(t *testing.T) {
    proptest.ForAll(t, func(g *proptest.Gen) {
        id := g.OneOf(g.Path(), g.String())          // 对抗性输入
        if !ValidSegment(id) {
            return
        }
        if !inside(root, filepath.Join(root, id)) {   // 不变量
            g.Fatalf("accepted id %q escapes %q", id, root)
        }
    })
}
```

生成器一览：`String()`（ASCII + 路径/shell 元字符 + 控制字符 + NUL + 非 ASCII + emoji + 随机码点）、
`Path()`（前缀/点段/分隔符/`%2e%2e` 组合）、`StringOf(charset, max)`、`Strings(n)`、`Bytes(max)`、
`Int()`、`IntRange(lo, hi)`、`Bool()`、`OneOf(...)`（第一个值是收缩目标）、`Shuffle(n, swap)`。

## 一、安全缺陷（SECURITY_REVIEW.md「已修复缺陷」）

| 缺陷 | 原问题 | 不变量（性质） | 属性测试 |
|------|--------|----------------|----------|
| W5-SEC-01 自定义 `session_id` 路径穿越 | body 里的 `../../..`、`a/b`、NUL 直接 `filepath.Join` 成运行时根目录 | 被 `ValidSegment` 接受的 ID 拼进任意根目录仍是**直接子节点**且 `Store.Dir` 一致；分隔符 / NUL / 点段 / 空 / 超长一律拒绝 | `internal/session/segment_property_test.go`：`TestPropertyValidSegmentConfinesAcceptedIDs`、`TestPropertyValidSegmentRejectsEveryTraversalShape` |
| W5-SEC-02 report-bundle 归档前缀与符号链接 | `sessionID` 直接做 tar 成员前缀（tar-slip）；`os.Stat` 跟随符号链接把外部文件打进包 | 归档前缀 ID 与 SEC-01 同规则；`collectSessionFiles` 只收会话目录内的**普通文件**（lstat 语义），永不收符号链接 | `internal/sessionreport/session_report_property_test.go`：`TestPropertyCollectedFilesAreRegularAndInsideTheSessionDir` |
| W5-SEC-03 skills 安装/删除/分叉 | `--name ../../victim`、`--subdir ../../etc`、`git clone` 无 `--` 可注入 `--upload-pack` | 技能名同 SEC-01 规则；任意 URL/ref 以 `-` 开头或含 NUL 必拒，否则 argv 以 `-- <url> <target>` 结尾且 url/target 各占一个参数；任意子目录 + 随机符号链接解析后仍在 clone 根内 | `internal/skills/installer_property_test.go`：`TestPropertySkillNamesAndGitArgvStaySafe`、`TestPropertyInstallSubdirectoryStaysInsideClone` |
| W5-SEC-04 Sentinel `colony_id` 穿越 | `colony_id` 直接拼 `notifications.json` 路径 | 合法 slug 的配置/升级目录恰为 `ColoniesDir/<id>/...`；非法 ID 一律改道 `colonies/__invalid__`，永不落到 colonies 根之外 | `internal/sentinel/store_property_test.go`：`TestPropertyColonyStorePathsStayInsideColoniesDir` |
| W5-SEC-05 Queen 档案/头像穿越 | `queen_id` 直接拼 `queens/<id>` | 合法 ID 的档案路径恰为 `queens/<id>/profile.yaml`；非法 ID 被 `ValidQueenID` / `LoadQueenProfile` / `QueenHasAvatar` 一致拒绝，读不到 queens 根之外的档案 | `internal/queen/profiles_property_test.go`：`TestPropertyQueenIDsStayInsideQueensDir` |
| W5-SEC-06 qmail 信件 ID 穿越 | `id + ".json"` 直接拼路径 | 合法 ID 的 `Save` 落在 `letters/<id>.json` 且可 `Load`；非法 ID 被 `Save`/`Load` 拒绝且不留文件 | `internal/queenmail/store_property_test.go`：`TestPropertyLetterIDsStayInsideLettersDir` |
| W5-SEC-07 会话目录解析缺统一校验 | `FindQueenSessionDir` 不校验，附件路由把空串当目录 | `validSessionDirID` 与 SEC-01 同规则：接受 ⇒ 直接子节点；遍历形态 ⇒ 拒绝 | `internal/server/id_and_limits_property_test.go`：`TestPropertyValidSessionDirIDConfinesAcceptedIDs` |
| W5-SEC-08 密钥/凭据落盘权限 | 目录 0755、索引 0644、`O_TRUNC` 写穿符号链接 | 权限位是确定性的，不适合随机化；由 `TestEncryptedStorageUsesPrivateModes`、`TestSecretFileIsPrivateAndRefusesSymlink` 等固定用例钉住 | —（示例回归已足够） |
| W5-SEC-09 日志/错误泄漏密钥 | access log 记录完整 `RequestURI`；`*url.Error` 带出 `bot<TOKEN>` | 任意查询串：敏感键（含 `*_token`/`*_secret`/`*_key`/`*-token` 等后缀）值恒为 `REDACTED`、非敏感值原样保留、路径不变、**重复键的个数不变**；任意 token 经 `redactSecret` 后在文本与 `url.Error` 中零残留 | `internal/server/id_and_limits_property_test.go`：`TestPropertyAccessLogRedactsSensitiveQueryValues`；`internal/sentinel/notifier_property_test.go`：`TestPropertyRedactSecretRemovesEveryOccurrence`、`TestPropertyURLerrorNeverLeaksTokenAfterRedaction` |
| W5-SEC-10 HTTP 输入长度/超时 | `io.ReadAll` 无上限 | 任意 limit 与任意体积：`≤ limit` 原样返回，`> limit` 一字节即 `errBodyTooLarge` 且不返回半截数据；任务路由读取器只拒绝超限体 | `internal/server/id_and_limits_property_test.go`：`TestPropertyLimitedBodyReaderIsExactAtTheBoundary`、`TestPropertyTaskBodyReaderRejectsOnlyOversizedBodies` |
| W5-SEC-11 附件读写符号链接逃逸 | 读用 `os.Stat` 跟随链接；写用 `os.Create` 跟随预置链接 | 同 SEC-02 的"只收普通文件"性质；HTTP 侧由 `TestSessionAttachmentDoesNotFollowSymlink`、`TestUploadAttachmentDoesNotFollowSymlink` 钉住 | 见 SEC-02 |
| W5-SEC-12 PDF/抓取 SSRF | 仅字符串 deny-list，不解析 DNS、不查重定向 | 整个 IPv4/IPv6 空间：`IsInternalIP` 恰在特殊用途网段为真；每个网段首尾为真、紧邻外侧为假（防掩码错位）；字面 IP 主机的 `BlockReason` 与分类完全一致 | `internal/netguard/netguard_property_test.go`：`TestPropertyInternalIPClassificationMatchesSpecialRanges`、`TestPropertyInternalIPBoundariesAreExact` |
| W5-SEC-13 history 删除/打开 fallback 绕过 | `FindQueenSessionDir` 报错后回退到未校验的原始拼接 | 入口校验与 SEC-07 同性质；`RemoveAll`/`MkdirAll` 副作用由 `TestDeleteHistorySessionRejectsTraversalID`、`TestRevealSessionRejectsTraversalID` 钉住 | 见 SEC-07 |
| W5-SEC-14 `colony_id` / `source_session_id` | body 值直接进入 `Session.ColonyID` 与 colony 元数据路径 | colony 名字三处校验（段校验、路由校验、包内包装）对任意输入给出**相同**判定且与 `[a-z0-9_]+` 规范一致，长度上限 64 | `internal/server/id_and_limits_property_test.go`：`TestPropertyColonyNameValidatorsAgreeWithSlugSpec` |
| 既有防护 #1 colony import tar | 解压成员 `..`/绝对路径/链接 | 任意成员组合（安全文件 + 穿越名 / 绝对路径 / 符号链接 / 硬链接 / FIFO 成员）：解压后目标目录之外**不得出现或改动任何文件**；无恶意成员时全部成功落盘且内容一致；`secureTarget` 对任意成员路径要么拒绝、要么真实路径仍在根内 | `internal/server/routescoloniesimport/archive_property_test.go`：`TestPropertySafeExtractArchiveNeverWritesOutsideDestination`、`TestPropertySecureTargetStaysInsideBase`、`TestPropertyPathWithinMatchesRelativeSemantics` |
| 既有防护 #3 run/summary 存储 key | key 进入 `filepath.Join` | `ValidateKey` 接受的 key 拼进任意根目录仍是直接子节点；分隔符 / NUL / shell 元字符 / 前导点 / `..` / 盘符形态一律拒绝 | `internal/storage/key_property_test.go`：`TestPropertyValidateKeyAcceptsOnlyConfinedKeys` |

## 二、可靠性缺陷（RELIABILITY_REPORT.md「修复的真实缺陷」）

| # | 原问题 | 不变量 | 属性测试 |
|---|--------|--------|----------|
| 1 | credentials index 损坏被当成空，下一次 `Save` 抹掉其余条目 | 任意凭据集合落盘后，`index.json` 被任意字节破坏再重开：`ListAll` 恰好重建全部 ID，再 `Save` 不丢旧条目 | `internal/credentials/index_property_test.go`：`TestPropertyCorruptIndexIsRebuiltFromEncryptedFiles` |
| 2 | index 无锁读-改-写，并发 `Save` 丢条目 | 任意数量（1–24）并发写者保存互不相同的 ID 后，索引恰为全部 ID | `internal/credentials/index_property_test.go`：`TestPropertyConcurrentSavesKeepEveryEntry` |
| 3 | index 写失败被吞（`Save`/`Delete` 返回 nil） | 需要只读目录注入，确定性用例 `TestCredentialsSaveReportsIndexWriteFailure` 已覆盖 | — |
| 4 | checkpoint index 损坏返回 nil | 同 #1 的"从数据文件重建"性质，由 `TestCheckpointIndexWriteFailureIsExplicit` 等用例覆盖；checkpoint 索引重建的随机化版本待补（见「待补」） | —（待补） |
| 5 | `NextSeq` 用 `len(parts)`，压缩/坏 part 后复用序号 | 任意稀疏、含垃圾文件/目录、经压缩删除的 parts 目录：`NextSeq == 最大序号 + 1`，按它写入的新 part 绝不覆盖既有文件 | `internal/session/segment_property_test.go`：`TestPropertyNextSeqNeverReusesASequenceOnDisk` |
| 6 | 派生 JSON 读取过严，坏 `cursor.json` 让 `ReadCursor` 报错 | 任意字节写入派生状态文件：读取永不报错；能解码则与直接 `json.Unmarshal` 一致，不能解码按缺失处理 | `internal/session/segment_property_test.go`：`TestPropertyCorruptDerivedStateReadsAsAbsent` |
| 7 | `RestoreConversation` 盲信 cursor | 任意 parts / partials / cursor（数值、字符串、缺失）组合：恢复后 `next_seq` = max(cursor, 最大 part + 1, 存活 partial + 1)，追加消息不覆盖任何既有 part | `internal/agentloop/restore_property_test.go`：`TestPropertyRestoreNeverHandsOutAnExistingSeq` |
| 8 | 路由层 `handleRecordUserMessage` 盲信 cursor | 同 #7；由 server 侧固定用例覆盖 | 见 #7 |
| 9 | `ExecuteTool` 超时不取消执行器，占住池位 | 任意超时 × 任意工具耗时：工具先完成则结果正常；超时先到则标记错误、执行器 ctx 被取消、池位立即可被下一次调用取得 | `internal/tools/timeout_property_test.go`：`TestPropertyExecuteToolTimeoutCancelsAndFreesThePool` |
| 10 | 进程组杀不死"先退出的 shell + 后台子进程" | 进程语义，确定性用例已覆盖 | — |
| 11 | LLM 重试在 ctx 取消后仍睡眠退避 | 任意应答脚本（429/5xx/成功）× 任意取消时机 × 任意重试预算：取消后不再调用传输层、不再睡眠；调用数 ≤ 预算 + 1；预先取消直接返回 `context.Canceled` | `internal/llm/retry_property_test.go`：`TestPropertyRetryLoopStopsAtCancellation` |

## 三、git 历史中的 fix 提交

| 提交 | 原问题 | 不变量 | 属性测试 |
|------|--------|--------|----------|
| f91e99a3 | `/api` 路径含 `..` 被 ServeMux 清理后 307 跳出 API 面 | 任意 `/api/` 路径只要含点段（明文或**任意大小写** `%2e` 编码）必须在路由前得到 JSON 400，绝不 30x；不含点段的路径不被误伤 | `internal/server/id_and_limits_property_test.go`：`TestPropertyDotSegmentAPIPathsAreRejectedBeforeRouting`、`TestPropertyRegisteredAPIRoutesAreNotCaughtByDotSegmentGuard` |
| ae8141e3 / 877f04da | `/api/*` 未命中路由与 SPA 回退的边界 | 按上游契约：带前端时安全的未注册 `/api/` 路径回退 index.html（200 + `no-store`）；**任何**带点段的 `/api/` 路径绝不能拿到 index.html，也不得被重定向 | `internal/server/id_and_limits_property_test.go`：`TestPropertySPAFallbackNeverAnswersTraversalShapedAPIPaths` |
| 80368aa9 | 任务路由请求体无上限 | 见 SEC-10 | `TestPropertyTaskBodyReaderRejectsOnlyOversizedBodies` |
| 7ecd0a24 | 任务 `blocks`/`blocked_by` 空值序列化为 `null` | 任意任务记录：两字段永远是 JSON 数组（nil 也为 `[]`），元素逐一相同，metadata 深拷贝可往返 | `internal/tasks/serialize_property_test.go`：`TestPropertySerializeRecordNeverEmitsNullSlices` |
| 8703f98f | `/stats` 整体替换丢键、非 colony 会话回空对象 | 任意 colony 统计叠加到基线：colony 键逐字段胜出、基线独有键保留、嵌套对象按键合并、结果不含两侧都没有的键 | `internal/server/id_and_limits_property_test.go`：`TestPropertySessionStatsOverlayNeverDropsKeys` |
| 2f73da94 | `colony_id` 校验的 400 分支 | 见 SEC-14 | `TestPropertyColonyNameValidatorsAgreeWithSlugSpec` |
| 4a2025c8 | shell 元字符经 `ShellJoin` 后必须仍作为数据 | 任意 argv（引号、反引号、`$()`、换行、通配符、前导 `-`、非 ASCII）经 `ShellJoin` 后交由**真实 bash** 分词，得到逐字相同的参数；`ShellSplit` 结果一致 | `internal/mcpregistry/shelljoin_property_test.go`：`TestPropertyShellJoinRoundTripsThroughBash` |
| ecab69e3 | SSE data 行被 payload 换行拆帧 | 任意 payload（CR/LF、`\r\n\r\n`、NUL、emoji、随机码点）经两种 SSE 写入器恰产生一帧，data 行与 `json.Marshal` 逐字节一致 | `internal/server/sse_property_test.go`：`TestPropertySSEPayloadNeverSplitsTheFrame` |
| 98fa2b01 | 附件读写限定在 HIVE_HOME 会话树内 | 与既有防护 #1 同一机制：候选目录 `EvalSymlinks` 后必须仍在根内（`secureTarget` 的随机符号链接性质覆盖同一不变量） | 见既有防护 #1 |
| 18f938fb / 1312aaa9 | worker 声明的工具集与 MCP allowlist 未生效 | 任意工具定义 × 任意 MCP 名全集 × 任意启用集：结果按原序保留全部非 MCP 工具与已启用 MCP 工具；显式空启用集剔除全部 MCP 工具；allowlist 为 nil 时原样放行 | `internal/colony/allowlist_property_test.go`：`TestPropertyToolAllowlistGatesExactlyTheDisabledMCPTools` |
| 64994789 / 8fad303d | watchdog bash 变量未加花括号，`set -u` 下 unbound variable 崩溃 | 静态性质：脚本里不得有未加花括号的 `$name` 紧跟非 ASCII 字符——watchdog 脚本在仓库根 `scripts/`，不在 Go 模块内，由 `bash -n` 与脚本自测覆盖 | —（非 Go 代码） |
| 16a231b8 / cad9e713 / 5cdc1f1e / 47771ba9 / e49dd789 / 7093f09f / 7c292a7b / a428ac61 | 中继、凭据表单、skills 目录透传、colony 宿主停止、reminder 释放等**接线**缺陷 | 接线是"存在性"而非"任意输入"性质，由 `wiring_check.py` 与各自的 server/colony 固定用例钉住 | —（接线门禁） |
| e33ae342 | 会话目录未按 queen 作用域落盘 | 目录布局是确定性函数，固定用例覆盖 | — |
| 5997f63f | `pty_run` 未校验 expect 正则 | 校验为 `regexp.Compile` 直通，固定用例覆盖 | — |
| b6dbe2fa / 0723ba0b / fec15241 / d25c3dce | 配置回退、适配器鸭子类型、compact-and-fork 503、反射调度器收敛 | 均为装配/并发生命周期性质，由各自固定用例与 `-race` 覆盖 | — |
| a979fc67 | Linux 默认 home、`created_at` 残留空串 | 单一常量解析，固定用例覆盖 | — |
| 1f623ccd / b37dc9f7 | 测试自身的竞态与时钟脆弱性 | 测试卫生，不适用属性测试 | — |

## 四、属性测试新发现并已修复的缺陷

| 发现者 | 缺陷 | 修复 |
|--------|------|------|
| `TestPropertyDotSegmentAPIPathsAreRejectedBeforeRouting` | `containsDotSegment` 先 `ReplaceAll("%2e")` 再 `ToLower`，**大写 `%2E%2E` 绕过点段守卫**，`/api//%2E%2E` 被 ServeMux 307 重定向 | `internal/server/app.go`：先小写再替换 |
| `TestPropertyAccessLogRedactsSensitiveQueryValues` | `url.Values.Set` 把重复敏感键（`?code=a&code=b`）折叠成一个值，日志丢失请求形状 | `internal/server/app.go`：逐值替换 |

## 五、待补（已登记，尚未随机化）

- checkpoint index（RELIABILITY #4）的"损坏后从 checkpoint 文件重建"随机化版本。
- 附件上传（SEC-11）在随机目录树（预置普通文件 / 目录 / 悬空链接 / 指向外部的链接）下的 HTTP 级性质。
- `colony import` 多根导入的 colony/queen/session 名称校验（`validateColonySessionSegment`）与 SEC-14 同性质的随机化版本。

## 六、维护规则

1. 修复任何 bug 时，先问"这类输入的不变量是什么"，在对应包加一条 `TestProperty…`，并在本表登记。
2. 属性测试必须带 `// Parity-exempt:` 注解（`scripts/check_parity.sh` 门禁），并在注释里引用缺陷编号。
3. 生成器不够用时先扩 `internal/proptest`（它自身有覆盖测试 `TestGeneratorsCoverAdversarialShapes`），不要在测试里手写 `rand`。
4. `make ci-mirror` 已包含全部属性测试（每条 100 次迭代）；发布前再跑一次 `make proptest`。
