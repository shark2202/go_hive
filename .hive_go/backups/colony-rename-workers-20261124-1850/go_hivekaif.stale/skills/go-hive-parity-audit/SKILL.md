---
name: go-hive-parity-audit
description: 对 go_hive 与 Python hive 做逐包语义对照审计的协议：证据化（file:line）、grep 驱动全仓确认、固定裁决分类法，结果写入 analysis_units 表
---

# go_hive 一致性审计协议

你在审计一个**复刻项目**：`/Users/mac/hive/go_hive`（Go 实现）声称复刻 `/Users/mac/hive`（Python 原版，主体在 `core/framework`）。你的任务是判定**你负责的那一个包/模块**两侧是否语义等价，并把结论写进追踪表。

**只读。不要修改任何源码，不要跑全量测试，不要 git commit。**

## 核心纪律：证据

这条审计唯一的产出价值在于**每条结论都能被追溯**。所以：

- 任何"Python 有 X / Go 没有 X"的断言，必须给两边路径 + 行号：`core/framework/agent_loop/agent_loop.py:412` 对 `internal/agentloop/loop.go:238`。
- 只说"看起来/大概/应该"的结论不要写。找不到证据就写 `unverified` 并在 gaps 里注明查了什么、没查到什么。
- **不要复述文件里的注释或文档当作事实**。注释说"等价于 X"不算证据，代码路径才算。

## 省 token 的读法（重要）

你负责的包可能上万行。**不要从头读到尾**，按这个顺序：

1. **先摸骨架**：`ls` 目录 + `grep -n "^func \|^type \|^class \|^async def \|^def "` 抓公开面。
2. **再定位热路径**：用 `grep -rn "<关键概念>"` 找到真正被调用的实现（注意区分定义处和调用处，`grep -rn "funcName(" | grep -v "^.*func "`）。
3. **只精读有差异嫌疑的文件**。一旦确认某块无差异，一句话带过，不要贴代码。
4. 需要看调用关系时 `grep -rn "import.*<pkg>"` 或 Go 侧 `grep -rn "internal/<pkg>\"" --include=*.go`，判断这个包到底被谁用（**死码判定靠这个**）。

单行数：抓公开面 + 精读差异点，控制在 60-120 次工具调用内的 grep/read 量级。

## 先读这里：现成的对拍产物，别重新发明

**这一节是省下最多时间的地方。动手提取任何东西之前，先看 `contracts/` 下有没有现成的。**

| 你要对拍的东西 | 直接读这个文件 | 不要这样做 |
|---|---|---|
| HTTP 路由 | `contracts/api-routes.json` | 不要自己写正则抓路由 |
| CLI 命令 | `contracts/cli-surface.json` | — |
| 工具定义 | `contracts/tool-definitions.json` | — |
| 配置键 | `contracts/config-keys.json` | — |
| 环境变量 | `contracts/env-vars.json` | — |
| 模块登记 | `contracts/module-inventory.json`（**顶层 key 是 `files` 不是 `modules`**） | — |

`api-routes.json` 的 `summary` 字段已经给全了：`python_routes` / `go_routes` / `missing_in_target_effective` / `extra_in_target` / `method_mismatch`。**差集是现成的**，你的工作是解释差集里每一条的语义，不是重算差集。

重新生成用 `scripts/export_api_routes.py`。**改完路由后重跑它，`method_mismatch` 应该降到 0。**

### 陷阱：Python 是 aiohttp 命令式注册，不是 FastAPI 装饰器

**Python 侧路由全部是 `app.router.add_get(...)` / `add_post(...)` 这种命令式调用。** 用 `@app.get(...)` / `@router.post(...)` 这类装饰器正则去抓，**必然返回 0 条**，然后你会误以为"Python 没有任何路由"——这不是你没有能力，是指令给错了。

正确的抓法：

```bash
grep -rn "app\.router\.add_" /Users/mac/hive/core/framework/server/*.py
# 单行统计（会漏多行调用，仅作量级参考）：
grep -rhoE "app\.router\.add_(get|post|put|patch|delete|route|static)\(" /Users/mac/hive/core/framework/server/*.py | sort | uniq -c | sort -rn
```

已知量级（2026-11-24 实测，单行计）：get 85 / post 78 / delete 18 / put 17 / patch 10 = **208 条**（多行 `add_post(\n  "path",` 会漏，真实数略高，以 `api-routes.json` 的 `python_routes` 为准）。

**另一个坑**：`core/framework/server/` 里混着大量非 HTTP 逻辑（`chat_runtime`、`queen_lifecycle`、`sentinel_runtime`、`judge`），路由审计容易被这些文件污染。只 grep `app.router.add_` 的命中行，不要按包整体算。

## 判定顺序（固定四步）

**第 1 步 · 公开面清单**
列出两侧这个包对外暴露的东西：HTTP 路由 / CLI 命令 / 导出函数与类型 / 配置键 / 工具名。做成两个集合，算出差集。

> **⚠ 差集必须全仓确认，不能只看自己包的目录。** 入口经常落在别的包里：CLI 子命令可能在 `internal/cli`，HTTP 路由在 `internal/server`，工具注册在 `internal/tools`。所以发现"Go 缺某能力"时，必须先跑一次针对性的全仓 grep 再下结论：
> ```
> grep -rn "<能力名>" --include=*.go /Users/mac/hive/go_hive/go-hive | grep -v _test.go
> ```
> 反向同理（Go 独有能力要在 Python 侧全仓 grep）。**没做这一步就写 `missing`，是一类必须避免的误报。**

**第 2 步 · 语义对照**
针对差集和 focus 里点名的疑点，逐个比行为。重点看这几类**最容易悄悄漂移**的地方：
- 默认值与缺省分支（`if x is None` vs `if x == ""`；可选参数的零值语义差异）
- 重试与退避次数、超时（**注意分层**：connect 超时 vs 总超时 vs 单次响应超时）
- **HTTP/网络客户端配置**：代理（Go 的 `http.Transport.Proxy` 默认 nil 会忽略 `HTTP_PROXY`/`HTTPS_PROXY`，而 Python `httpx`/`requests` 默认 `trust_env=True` 会读）、TLS 校验、重定向策略、连接复用。这一类在移植里几乎必漏。
- 错误路径：抛错还是静默返回半成品
- 并发与顺序保证（锁的作用域、是否在持锁时做阻塞 IO）
- 状态机：允许的迁移、终态判定

**第 3 步 · 死码与膨胀判定**
Go 侧体量明显大于 Python 的（比如 11 倍、7.6 倍），必须回答：多出来的部分是**拆包/生成/重复实现/无人调用的脚手架**中的哪一种？用"有没有生产调用方"来定论（`grep -rn` 该包的 import，排除 `_test.go`）。

**第 4 步 · 落库**
最后一步 `tracker_upsert`，见下。

## verdict 取值（只能选一个）

| 值 | 含义 |
|---|---|
| `equivalent` | 公开面一致，热路径语义一致，无实质差异 |
| `partial` | 主功能对得上，但有明确的次要能力缺口（列出即可） |
| `divergent` | 有会让调用方观察到不同结果的实质差异（必须写清触发条件） |
| `reimplemented` | 两侧机制不同但对外效果等价（说明各自的实现路径） |
| `go_only` | Go 侧独有，Python 无对应能力 |
| `missing` | Python 有、Go 侧全仓确认无等价物 |

`confidence` 取 `high` / `medium` / `low`。**没有读够证据就必须写 low，不许硬写 high。**

## 写库格式

最后一步必做，否则这一行会被重新派发：

```
tracker_upsert(table="analysis_units", row={
  "unit": "<你的 unit，例如 U03_agent_loop>",
  "verdict": "divergent",
  "confidence": "high",
  "summary": "3-6 句中文。第一句给裁决，之后给最关键的两三条证据（带 file:line）。不要铺垫。",
  "gaps": "<JSON 字符串数组>",
  "done_at": "2026-11-24"
})
```

`gaps` 是 JSON **字符串**（不是对象），每项：

```json
{"severity":"P0","what":"缺 Level 2 implicit judge：输出缺 output key 时不重试","python":"core/framework/server/judge.py:88","go":"internal/agentloop/loop.go:512","impact":"调用方拿到半成品且无信号"}
```

severity 只用 `P0`（会产生错误结果或数据损坏）/ `P1`（能力缺失但有替代路径）/ `P2`（整洁度、体量、命名）。没有实质 gap 时写 `[]`。

## summary 的写法

给的是**能直接进决策文档的结论**，不是过程记录。禁止"我查看了…然后发现…"。直接说：
- 这个包复刻到什么程度
- 最要紧的一条差异是什么、什么条件下会咬人
- Go 侧有没有该删的东西

不要贴大段代码到 summary。不要下"整体良好"这种没有信息量的话。

## playbook harness 契约（踩过的坑）

`worker()` 的可用关键字参数只有这些：`task, profile, lane, skill, retries, backoff, timeout, schema, phase, data, goal`。

**没有** `max_iterations`、**没有** `tool_call_lifetime_budget`。传了会在 dispatch 里抛 TypeError，而 `converge` 用 `asyncio.gather(return_exceptions=True)` 把异常当失败计数——表现是「每轮 N dispatched, 0 ok, N failed」，且运行记录里 `dispatched: 0`（因为计数器在 RPC 返回后才自增）。

排查特征：失败极快、workers/ 目录没有新增 worker、colony.db 的 `dispatched` 为 0 但日志说 dispatched N。看到这组迹象先查 kwarg 拼写，别怀疑模型或追踪库。

单 worker 的迭代/预算上限由 colony 的 `loop_config` 决定（`max_iterations`、`tool_call_lifetime_budget`），playbook 不能逐 worker 覆盖。要控制成本就靠任务措辞（「约 50 次工具调用内收敛」）。

### ⚠ 致命陷阱：worker 默认只有 3 个 inner turn

**`run_worker` 的框架默认 `max_iterations` 是 3（3 工作轮 + 1 收尾轮），而本协议需要 60–120 次工具调用。两者差一个数量级。**

实际表现：worker 打完 8–9 次工具调用就被 `agent loop: exceeded 3 inner turns` 掐死，或者被迫在只读完骨架时落一条 `partial/low` 占位行。

**2026-11-24 实测**：7 个 unit 用默认预算派出去，4 个 crashed、3 个被迫写占位——预算全浪费在重开上下文上，比串行还慢。

派发前必须：
- 用 `run_worker(max_iterations=60~80, timeout=1800, tool_call_lifetime_budget=150)`，**不要吃 playbook 默认值**。`run_worker` 接受这三个参数，playbook 的 `worker()` 不接受（见上一节）。
- 任务措辞里写的「你有约 50 次工具调用」**不构成任何约束**，真正的闸门是 `max_iterations`。两者必须一起给，否则任务描述会骗人。
- 一个 unit 预计超过 80 轮，说明切得太大，应该拆 unit，而不是加大预算。
- colony 并发上限 4，排队中的 worker 也会占 soft timeout 窗口。一次别派超过 2 倍并发数的 worker。

### 落库纪律：先写占位，但**绝不允许覆盖已有内容**

不要攒到最后一次 `tracker_upsert`。读完公开面就先写一条 `verdict=partial, confidence=low` 的占位行，之后每确认一项就 upsert 更新。中途被掐死也留下可用线索。

**但 `tracker_upsert` 是全字段覆盖，不是追加。** 2026-11-24 实测事故：4 个 worker 各自用占位行 upsert，把上一批留下的 1157 字符有效结论覆盖成 156 字符的「正在审计中」，**证据永久丢失、DB 里无法回滚**。

写入前必须做一次读：
```
跟踪表里已有本 unit 的行？→ 读出来 → 新 summary = 原文 + "\n\n[本轮进展] " + 你的内容
没有该 unit 的行？→ 直接写
```
`gaps` 同理，不要写 `[]` 覆盖掉已有的缺口清单。占位行只在「该 unit 从未有人写过」时才允许写。

## 本协议的价值校准

2026-11-24 那批 18 个 unit 有 16 条 `partial/low`，其中大半是占位值——**一堆 partial 等于没有结论**。

落库前自检：
1. **要写 `partial`，必须先说得出「具体缺哪一项能力、什么条件下会咬到用户」。** 说不出来就是 `unverified`，不是 `partial`。
2. **`low` confidence 的行不该超过 unit 数一半。** 超了就是预算不足或单元切太大，该上报而不是硬写。
3. **`done_at` 必须写真实时间。** 不要编造——2026-11-24 那批出现过 `2025-06-09`、`2026-08-13` 这类未来/过去的假时间戳。
